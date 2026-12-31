"""Check catalog annotation propagation and local Dandiset publishing without network access."""

from datetime import UTC, datetime
from pathlib import Path
import subprocess

import numpy as np
from pynwb import NWBHDF5IO
import pytest
import yaml

from sanpy2.analysis.batch import CollectionAnalyzer
from sanpy2.collection import RecordingCollection
from sanpy2.exporters import dandiset
from sanpy2.exporters.dandiset import DandisetExportConfig, export_dandiset
from sanpy2.exporters.nwb import write_nwb
from sanpy2.recording import ExperimentalMetadata, Recording, SourceProvenance, Sweep, SweepAcquisition, Trace


@pytest.fixture
def catalog(tmp_path: Path) -> RecordingCollection:
    source = tmp_path / "source"
    source.mkdir()
    (source / "dandiset.yaml").write_text("identifier: DANDI:001261\nversion: draft\n")
    t = np.arange(2000) / 20000
    recording = Recording(
        SourceProvenance(locator="fixture", format="synthetic", loader_version="test"),
        (Sweep(1, Trace(t, np.full_like(t, -65)), Trace(t, np.zeros_like(t)), acquisition=SweepAcquisition(origin_s=0)),),
    ).update_acquisition(session_start_time=datetime(2023, 1, 1, tzinfo=UTC))
    write_nwb(recording.update_metadata(sex="F", age="P3W", animal_id="original"), source / "a.nwb")
    return RecordingCollection.from_local_dandiset(source)


CONFIG = DandisetExportConfig(name="Test", description="Current clamp", license="spdx:CC0-1.0",
                               species="Mus musculus")


def test_edits_before_analysis(catalog, tmp_path):
    edited = catalog.update_metadata("R000001", animal_id="001", treatment="Drug")
    assert edited.animal_id == "001"
    assert catalog.open(catalog.entries[0]).metadata == edited
    assert catalog.get_collection_df().treatment.tolist() == ["Drug"]
    with pytest.raises(ValueError):
        catalog.update_metadata("R000001", unknown="no")
    for key in ("R000000", "R000001G2", "garbage", "R000002"):
        with pytest.raises(KeyError):
            catalog.update_metadata(key, treatment="bad")
    results = CollectionAnalyzer().collect(catalog, workers=2)
    catalog.update_metadata("R000001", treatment=None)
    assert results.get_pooled_tables().file.treatment.tolist() == ["Drug"]
    assert catalog.open_groups(catalog.entries[0])[0].metadata.treatment is None
    saved = catalog.save(tmp_path / "native")
    assert saved.get_collection_df().animal_id.tolist() == ["001"]
    assert RecordingCollection.from_local_dandiset(catalog.root).get_collection_df().animal_id.tolist() == ["original"]


@pytest.mark.parametrize("native", [False, True])
def test_local_export(catalog, tmp_path, native, monkeypatch):
    catalog.update_metadata("R000001", animal_id="001")
    if native:
        catalog = catalog.save(tmp_path / "native", waveform_backend="nwb")
    monkeypatch.setattr(dandiset, "_dandi", lambda *args: pytest.fail("Unexpected CLI invocation"))
    root = tmp_path / "local"
    report = export_dandiset(catalog, root, CONFIG, validate=False)
    assert report.asset_validation_passed is None and report.identifier is None
    metadata = yaml.safe_load((root / "dandiset.yaml").read_text())
    assert "identifier" not in metadata
    assert metadata["relatedResource"][0]["url"].endswith("/001261/draft")
    asset, = report.assets
    assert asset.parent == root / "sub-001"
    with NWBHDF5IO(asset, "r") as io:
        nwb = io.read()
        assert not nwb.scratch and not nwb.analysis
        assert nwb.subject.species == "Mus musculus"
    reopened, = RecordingCollection.from_local_dandiset(root)
    assert reopened.metadata.animal_id == "001"
    assert reopened.source.dandi.dandiset_id is None
    np.testing.assert_allclose(reopened.sweeps[0].voltage.values, -65)
    with pytest.raises(FileExistsError):
        export_dandiset(catalog, root, CONFIG)


def test_incomplete_export_not_published(catalog, tmp_path):
    target = tmp_path / "out"
    with pytest.raises(ValueError, match="source"):
        export_dandiset(catalog, target, CONFIG.model_copy(update={"identifier": "001261"}))
    catalog.update_metadata("R000001", age=None)
    with pytest.raises(ValueError, match="age"):
        export_dandiset(catalog, target, CONFIG)
    assert not target.exists()


def test_validation_findings_keep_assets(catalog, tmp_path, monkeypatch):
    def run(*args):
        if args[0] == "organize":
            folder = Path(args[2]) / "sub-original"
            folder.mkdir()
            asset, = Path(args[-1]).glob("*.nwb")
            asset.rename(folder / asset.name)
            return subprocess.CompletedProcess(args, 0, "", "")
        assert args[0] == "validate"
        return subprocess.CompletedProcess(args, 1, '[{"message":"invalid age"}]', "")

    monkeypatch.setattr(dandiset, "_validate_metadata", lambda data: (("contributor",), ("id",)))
    monkeypatch.setattr(dandiset, "_dandi", run)
    report = export_dandiset(catalog, tmp_path / "out", CONFIG)
    assert report.asset_validation_passed is False and "invalid age" in report.diagnostics
    assert report.assets[0].exists()
    assert report.metadata_validation_passed is False


def test_organization_error_leaves_no_partial_dataset(catalog, tmp_path, monkeypatch):
    monkeypatch.setattr(dandiset, "_dandi", lambda *args: subprocess.CompletedProcess(args, 1, "", "bad layout"))
    target = tmp_path / "failed"
    with pytest.raises(RuntimeError, match="bad layout"):
        export_dandiset(catalog, target, CONFIG)
    assert not target.exists()


def test_source_review(tmp_path):
    """Source credit is independent of a derivative contact and archive identity."""
    source = dict(name="Source", description="Research", license=["spdx:CC0-1.0"],
                  identifier="DANDI:001261", version="draft", doi="10.1234/test",
                  keywords=["patch clamp"], studyTarget=["excitability"],
                  contributor=[dict(name="Example, Test", email="test@example.org",
                                    roleName=["dcite:ContactPerson", "dcite:Author"])])
    (tmp_path / "dandiset.yaml").write_text(yaml.safe_dump(source))
    config = DandisetExportConfig.from_source(tmp_path)
    meta = config.yaml_metadata(set())
    assert not {"version", "identifier", "doi"} & meta.keys()
    assert meta["contributor"][0]["roleName"] == ["dcite:Author"]
    assert "email" not in meta["contributor"][0]
    assert meta["studyTarget"] == source["studyTarget"]
    assert meta["relatedResource"][0]["url"] == "https://doi.org/10.1234/test"


def test_schema_errors_separate(monkeypatch):
    def validate(args, **kwargs):
        return subprocess.CompletedProcess(args, 0, '[["contributor.0.email","missing"],["version","missing"]]', "")
    monkeypatch.setattr(subprocess, "run", validate)
    assert dandiset._validate_metadata({}) == (("contributor.0.email: missing",), ("version: missing",))


def test_contact_is_independent_of_citation():
    config = CONFIG.with_contact("Cudmore, Robert", "robert.cudmore@example.org")
    assert CONFIG.contributors == ()
    updated = config.with_contact("Cudmore, Robert", "updated@example.org")
    person, = updated.yaml_metadata(set())["contributor"]
    assert person["roleName"] == ["dcite:ContactPerson"]
    assert person["email"] == "updated@example.org"
    assert person["includeInCitation"] is False
    with pytest.raises(ValueError, match="email"):
        config.with_contact("Cudmore, Robert", "bad")


def test_contact_preserves_existing_credit():
    author = dandiset.Contributor(name="Example, Test", includeInCitation=True,
                                  roleName=("dcite:Author",), affiliation=[{"name": "Lab"}])
    config = CONFIG.model_copy(update={"contributors": (author,)})
    person, = config.with_contact(author.name, "test@example.org").contributors
    assert person.roleName == ("dcite:Author", "dcite:ContactPerson")
    assert person.includeInCitation and person.affiliation == author.affiliation
    with pytest.raises(ValueError, match="Ambiguous"):
        config.model_copy(update={"contributors": (author, author)}).with_contact(author.name, "test@example.org")


def test_clear_metadata(catalog, tmp_path, monkeypatch):
    """Clear loader values and earlier edits in memory without reading the file."""
    catalog.update_metadata("R000001", treatment="Drug", accept=False)
    with monkeypatch.context() as patch:
        patch.setattr(RecordingCollection, "open_groups", lambda *args: pytest.fail("Unexpected file read"))
        catalog.clear_metadata("R000001")
        for key in ("R000000", "garbage", "R000002"):
            with pytest.raises(KeyError):
                catalog.clear_metadata(key)
    with pytest.raises(KeyError):
        catalog.clear_metadata("R000001G2")  # valid key, but the file has one group
    assert catalog.open(catalog.entries[0]).metadata == ExperimentalMetadata()
    edited = catalog.update_metadata("R000001", animal_id="001", accept=False)
    assert edited == ExperimentalMetadata(animal_id="001", accept=False)
    row, = catalog.save(tmp_path / "native").to_table().rows
    assert row.animal_id == "001" and row.accept is False
    assert row.age is row.sex is row.treatment is None
