"""Stage a local Dandiset from current recordings, independently of archive access.

PyNWB validates every waveform file. The optional DANDI CLI runs in a separate
uvx environment and owns standard naming and local compliance diagnostics.
No registration, credential handling, upload or analysis export occurs here.
"""

from collections.abc import Iterator
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from pydantic import AnyHttpUrl, ConfigDict
import yaml

from sanpy2.analysis.pooling import item_key
from sanpy2.collection import RecordingCollection, SavedCollection
from sanpy2.exporters.nwb import CURRENT_CORRECTION, corrected_sweeps, write_nwb
from sanpy2.recording import Recording
from sanpy2.schema import Model, field_info


DANDI_TOOL = "dandi==0.86.0"


class Contributor(Model):
    """Credit one person or organization in an exported Dandiset.

    Additional DANDI fields, such as affiliations, are kept as supplied.
    """

    model_config = ConfigDict(extra="allow")
    name: str = field_info("Person or organization credited.", "Attribution", pattern=r"\S")
    schemaKey: str = field_info("Person or Organization.", "Attribution", default="Person")
    roleName: tuple[str, ...] = field_info("DataCite roles for this derivative.", "Attribution", default=())
    email: str | None = field_info("Required for the designated contact.", "Attribution", default=None)
    identifier: str | None = field_info("Contributor identifier such as ORCID.", "Attribution", default=None)


class DandisetExportConfig(Model):
    """Describe a Dandiset to create from your recordings.

    Supply the title, license and credits that the investigators approved.
    SanPy2 writes them to the exported dataset but does not upload anything.

    Each recording supplies its own subject fields and acquisition time. A shared
    species may fill missing experimental metadata without changing the recording.
    Leave identifier unset for a new dataset, even when the source has an ID.
    """

    name: str = field_info("Dataset title.", "Dataset", pattern=r"\S")
    description: str = field_info("Dataset description.", "Dataset", pattern=r"\S")
    license: str = field_info("Explicit license, e.g. spdx:CC0-1.0.", "Dataset", pattern=r"^spdx:\S+$")
    identifier: str | None = field_info("Existing target DANDI identifier, six digits.", "Dataset",
                                         default=None, pattern=r"^[0-9]{6}$")
    keywords: tuple[str, ...] = field_info("Search keywords.", "Dataset", default=())
    study_target: tuple[str, ...] = field_info("Study objectives.", "Dataset", default=())
    acknowledgement: str | None = field_info("Funding and other credit.", "Attribution", default=None)
    protocol: tuple[str, ...] = field_info("Protocol links.", "Dataset", default=())
    ethics_approval: tuple[dict, ...] = field_info("Source ethics approvals to review.", "Dataset", default=())
    related_resources: tuple[dict, ...] = field_info("Publication and other resource links.", "Attribution", default=())
    contributors: tuple[Contributor, ...] = field_info("People and organizations to credit.", "Attribution", default=())
    source_urls: tuple[AnyHttpUrl, ...] = field_info("Additional source dataset or DOI links.", "Attribution", default=())
    species: str | None = field_info("Species for recordings missing it.", "Subject", default=None, pattern=r"\S")

    @classmethod
    def from_source(cls, path: str | Path) -> "DandisetExportConfig":
        """Prepare a candidate from a local Dandiset directory or YAML file.

        Review applicability, attribution and rights before exporting a subset.
        Choose the new contact explicitly. No source emails or target IDs are assigned.
        """
        path = Path(path)
        source = yaml.safe_load((path / "dandiset.yaml" if path.is_dir() else path).read_bytes())
        people = source.get("contributor", [])
        for person in people:
            person.pop("email", None)
            person["roleName"] = [r for r in person.get("roleName") or [] if r != "dcite:ContactPerson"]
        url = "https://doi.org/" + source["doi"] if source.get("doi") else source.get("url")
        license_, = source["license"]
        return cls(name=source["name"], description=source["description"], license=license_,
                   contributors=people, keywords=source.get("keywords", []),
                   acknowledgement=source.get("acknowledgement"), protocol=source.get("protocol", []),
                   study_target=source.get("studyTarget", []), ethics_approval=source.get("ethicsApproval", []),
                   related_resources=source.get("relatedResource", []), source_urls=[url] if url else [])

    def with_contact(self, name: str, email: str, *, include_in_citation: bool = False) -> "DandisetExportConfig":
        """Return a new configuration with a derivative contact.

        Args:
            name: Person in Family, Given format. Matches existing people by name.
            email: Contact address for the exported metadata.
            include_in_citation: Credit a new contact in the citation. Existing
                contributors retain their citation setting unless opting in.

        Returns:
            Updated configuration preserving other roles, contacts and affiliations.

        Raises:
            ValueError: Invalid name or address, or ambiguous contributor name.
        """
        name, email = name.strip(), email.strip()
        if not re.fullmatch(r"[^,]+,\s*[^,]+", name):
            raise ValueError("Expected contact name in Family, Given format")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("Invalid contact email")
        people = list(self.contributors)
        matches = [i for i, person in enumerate(people)
                   if person.schemaKey == "Person" and person.name.strip().casefold() == name.casefold()]
        if len(matches) > 1:
            raise ValueError("Ambiguous contributor name")
        if not matches:
            people.append(Contributor(name=name, includeInCitation=include_in_citation))
        index = matches[0] if matches else -1
        person = people[index]
        values = person.model_dump()
        values["email"] = email
        if include_in_citation:
            values["includeInCitation"] = True
        if "dcite:ContactPerson" not in person.roleName:
            values["roleName"] = (*person.roleName, "dcite:ContactPerson")
        people[index] = Contributor.model_validate(values)
        return self.model_copy(update={"contributors": tuple(people)})

    def yaml_metadata(self, sources: set[str]) -> dict:
        """Combine explicit metadata with distinct source links from recording provenance."""
        data = {"name": self.name, "description": self.description, "license": [self.license]}
        if self.identifier:
            data["identifier"] = f"DANDI:{self.identifier}"
        if self.contributors:
            data["contributor"] = [p.model_dump(mode="json", exclude_none=True) for p in self.contributors]
        for key, value in (("keywords", self.keywords), ("studyTarget", self.study_target),
                           ("protocol", self.protocol), ("ethicsApproval", self.ethics_approval)):
            if value:
                data[key] = list(value)
        if self.acknowledgement:
            data["acknowledgement"] = self.acknowledgement
        urls = sources.union(map(str, self.source_urls))
        if urls or self.related_resources:
            data["relatedResource"] = list(self.related_resources) + [
                {"schemaKey": "Resource", "relation": "dcite:IsDerivedFrom", "url": url}
                for url in sorted(urls)
            ]
        return data


@dataclass(frozen=True)
class DandisetExportReport:
    """Published NWB paths and local asset validation, independent of registration.

    asset_validation_passed is the DANDI CLI outcome or None when skipped. It does
    not certify archive metadata. Diagnostics contains the CLI findings.
    """

    output_dir: Path
    assets: tuple[Path, ...]
    identifier: str | None
    asset_validation_passed: bool | None
    diagnostics: str
    metadata_validation_errors: tuple[str, ...]
    archive_metadata_errors: tuple[str, ...]

    @property
    def metadata_validation_passed(self) -> bool | None:
        """Report complete draft schema compliance, including archive fields."""
        if self.asset_validation_passed is None:
            return None
        return not (self.metadata_validation_errors or self.archive_metadata_errors)


_ARCHIVE_FIELDS = {"id", "identifier", "citation", "assetsSummary", "manifestLocation", "version"}


def _validate_metadata(metadata: dict) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Run the official draft model outside the SanPy2 dependency environment."""
    result = subprocess.run(
        ["uv", "run", "--isolated", "--no-project", "--with", "dandischema==0.14.0",
         "python", "-I", str(Path(__file__).with_name("_validate_dandiset.py"))],
        input=json.dumps(metadata), capture_output=True, text=True,
    )
    if result.returncode:
        raise RuntimeError(f"Dandiset schema check failed: {result.stderr}")
    local, archive = [], []
    for path, message in json.loads(result.stdout):
        bucket = archive if path.split(".")[0] in _ARCHIVE_FIELDS else local
        bucket.append(f"{path}: {message}")
    return tuple(local), tuple(archive)


def _recordings(collection: RecordingCollection | SavedCollection) -> Iterator[tuple[str, Recording]]:
    if isinstance(collection, SavedCollection):
        for row in collection.to_table().rows:
            yield row.item_id, collection.read_recording(row.recording_id)
    else:
        for i, entry in enumerate(collection.entries):
            for group, recording in enumerate(collection.open_groups(entry)):
                yield item_key(i, group), recording


def _dandi(*args: str) -> subprocess.CompletedProcess[str]:
    """Run the pinned CLI without adding dependencies to the SanPy2 environment."""
    try:
        return subprocess.run(
            ["uvx", "--from", DANDI_TOOL, "dandi", *args],
            capture_output=True, text=True, env={**os.environ, "DANDI_NO_ET": "1", "NO_ET": "1"},
        )
    except FileNotFoundError as exc:
        raise RuntimeError("Install uvx or pass validate=False for a local PyNWB-only export") from exc


def export_dandiset(collection: RecordingCollection | SavedCollection, output_dir: str | Path,
                    config: DandisetExportConfig, *, validate: bool = True) -> DandisetExportReport:
    """Write a new local directory and validate it before returning.

    Args:
        collection: A source catalog with current edits or a saved native collection.
        output_dir: New directory under an existing parent.
        config: Dataset-level metadata, independent of original source identity.
        validate: Use isolated DANDI organization and validation. False uses
            local item-based names and still validates each NWB with PyNWB.

    Returns:
        Published asset paths and local validation outcome. Validation findings
        leave the organized files available for inspection.

    Raises:
        FileExistsError: The destination exists.
        ValueError: Empty collection, missing subject data or invalid NWB.
        RuntimeError: The organizer failed or did not preserve every recording.
    """
    target = Path(output_dir).absolute()
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    with TemporaryDirectory(dir=target.parent) as tmp:
        root = Path(tmp) / "dataset"
        root.mkdir()
        raw = Path(tmp) / "inputs"
        raw.mkdir()
        sources = set()
        count = corrected = 0
        for key, recording in _recordings(collection):
            if not re.fullmatch(r"R[0-9]+(?:G[0-9]+)?", key or ""):
                raise ValueError("Invalid collection item ID")
            if not recording.metadata.species and config.species:
                recording = recording.update_metadata(species=config.species)
            meta = recording.metadata
            subject = meta.animal_id or ""
            if not re.fullmatch(r"[A-Za-z0-9_-]+", subject):
                raise ValueError(f"{key}: supply a path-safe animal_id")
            if not (meta.species and meta.sex and
                    (meta.age or recording.acquisition.date_of_birth)):
                raise ValueError(f"{key}: provide species, sex and age or date_of_birth")
            source = recording.source.dandi
            if source and source.dandiset_id:
                if source.dandiset_id == config.identifier:
                    raise ValueError("A derivative cannot reuse its source Dandiset identifier")
                url = f"https://dandiarchive.org/dandiset/{source.dandiset_id}"
                sources.add(f"{url}/{source.version}" if source.version else url)
            folder = raw if validate else root / f"sub-{subject}"
            folder.mkdir(exist_ok=True)
            write_nwb(recording, folder / f"sub-{subject}_obj-{key}_icephys.nwb")
            count += 1
            corrected += len(corrected_sweeps(recording))
        if not count:
            raise ValueError("Cannot export an empty collection")
        metadata = config.yaml_metadata(sources)
        metadata["description"] += "\n\nSanPy2 normalized and re-exported the selected current-clamp recordings as new NWB files."
        if corrected:
            metadata["description"] += f" {CURRENT_CORRECTION} Affected sweeps: {corrected}. See individual NWB notes."
        (root / "dandiset.yaml").write_text(yaml.safe_dump(metadata, sort_keys=False), encoding="utf-8")
        if yaml.safe_load((root / "dandiset.yaml").read_bytes()) != metadata:
            raise ValueError("Dandiset metadata did not round-trip through YAML")
        if validate:
            organized = _dandi("organize", "-d", str(root), "-f", "move", str(raw))
            if organized.returncode:
                raise RuntimeError(f"DANDI organization failed: {organized.stderr or organized.stdout}")
        assets = tuple(sorted(path.relative_to(root) for path in root.glob("sub-*/*.nwb")))
        if len(assets) != count:
            raise RuntimeError(f"Expected {count} organized assets, found {len(assets)}")
        local, archive = (), ()
        passed, diagnostics = None, ""
        if validate:
            local, archive = _validate_metadata(metadata)
            result = _dandi("validate", "--format", "json", str(root))
            passed = result.returncode == 0
            diagnostics = result.stdout.strip()
            if not passed:
                diagnostics += "\n" + result.stderr.strip()
            diagnostics = diagnostics.replace(str(root), str(target))
        root.rename(target)
    return DandisetExportReport(target, tuple(target / p for p in assets), config.identifier, passed, diagnostics, local, archive)
