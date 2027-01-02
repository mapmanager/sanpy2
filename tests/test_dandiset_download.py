"""Check whole-Dandiset downloads and restored provenance without network access."""

import hashlib
from io import BytesIO, StringIO
import json
from pathlib import Path, PurePosixPath
from uuid import UUID

import pytest
import yaml

from sanpy2.collection import RecordingCollection
from sanpy2.loaders import dandi
from sanpy2.loaders.dandi import RemoteDandiset

VERSION = "0.250917.2023"
URL = f"https://dandiarchive.org/dandiset/001261/{VERSION}"
LISTING = f"https://api.dandiarchive.org/api/dandisets/001261/versions/{VERSION}/assets/"
MANIFESTS = f"https://dandiarchive.s3.amazonaws.com/dandisets/001261/{VERSION}/"
PATHS = ("sub-a/one.nwb", "sub-b/two.nwb")


class Archive:
    """Serve an editable Dandiset in memory and record the requested URLs."""

    def __init__(self, content: bytes) -> None:
        self.requests: list[str] = []
        self.downloads = [f"{LISTING}{UUID(int=i + 1)}/download/" for i in range(len(PATHS))]
        assets = [{"identifier": str(UUID(int=i + 1)), "path": path, "contentSize": len(content),
                   "digest": {"dandi:sha2-256": hashlib.sha256(content).hexdigest()}}
                  for i, path in enumerate(PATHS)]
        listing = [{"asset_id": a["identifier"], "path": a["path"], "size": a["contentSize"]} for a in assets]
        self.pages = {
            LISTING: json.dumps({"results": listing, "next": None}).encode(),
            f"{MANIFESTS}assets.yaml": yaml.safe_dump(assets).encode(),
            f"{MANIFESTS}dandiset.yaml": yaml.safe_dump(
                {"identifier": "DANDI:001261", "version": VERSION}).encode(),
            **dict.fromkeys(self.downloads, content),
        }

    def open(self, url: str, timeout: int) -> BytesIO:
        """Return one in-memory response."""
        assert timeout > 0
        self.requests.append(url)
        return BytesIO(self.pages[url])


@pytest.fixture
def archive(write_test_nwb, tmp_path: Path, monkeypatch) -> Archive:
    """Replace DANDI with two assets sharing one generated NWB."""
    sample = tmp_path / "sample.nwb"
    write_test_nwb(sample)
    served = Archive(sample.read_bytes())
    monkeypatch.setattr(dandi, "urlopen", served.open)
    return served


def _files(root: Path) -> set[str]:
    return {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}


def test_download_layout_and_restored_provenance(archive: Archive, tmp_path: Path) -> None:
    """Write the published layout and match the provenance of remote ingest."""
    result = RemoteDandiset.from_url(URL).download_all(tmp_path / "data")
    assert result.root == (tmp_path / "data/001261").resolve()
    assert (result.downloaded, result.reused) == (2, 0)
    assert _files(result.root) == {*PATHS, "assets.yaml", "dandiset.yaml"}
    local = RecordingCollection.from_source(result.root)
    remote = RecordingCollection.from_source(URL, cache_root=tmp_path / "cache")
    for index, (here, there) in enumerate(zip(local, remote, strict=True)):
        assert here.source.locator == there.source.locator == archive.downloads[index]
        assert here.source.dandi == there.source.dandi
        assert local.read_recording(local.filenames[index]).source.dandi == here.source.dandi


def test_saved_collection_refers_to_archive(archive: Archive, tmp_path: Path) -> None:
    """Persist DANDI URLs instead of the local development copy."""
    root = RemoteDandiset.from_url(URL).download_all(tmp_path / "data").root
    saved = RecordingCollection.from_local_dandiset(root).save(tmp_path / "export", waveform_backend="zarr")
    assert saved.get_collection_df().source.tolist() == archive.downloads
    for path in (tmp_path / "export").rglob("*"):
        assert not path.is_file() or str(tmp_path).encode() not in path.read_bytes(), path


def test_resume_after_failed_transfer(archive: Archive, tmp_path: Path) -> None:
    """Keep verified files, leave no partial file and fetch only the rest."""
    good = archive.pages[archive.downloads[1]]
    archive.pages[archive.downloads[1]] = good[:-1] + bytes([good[-1] ^ 1])
    catalog = RemoteDandiset.from_url(URL)
    with pytest.raises(OSError, match="checksum"):
        catalog.download_all(tmp_path, workers=1)
    assert _files(tmp_path / "001261") == {PATHS[0], "assets.yaml"}
    archive.pages[archive.downloads[1]] = good
    result = catalog.download_all(tmp_path)
    assert (result.downloaded, result.reused) == (1, 1)
    assert archive.requests.count(archive.downloads[0]) == 1
    result = catalog.download_all(tmp_path)
    assert (result.downloaded, result.reused) == (0, 2)


def test_existing_files_are_preserved(archive: Archive, tmp_path: Path) -> None:
    """Stop before any transfer when local content conflicts."""
    root = tmp_path / "001261"
    edited = root / PATHS[0]
    edited.parent.mkdir(parents=True)
    edited.write_bytes(b"edited")
    catalog = RemoteDandiset.from_url(URL)
    with pytest.raises(FileExistsError, match="one.nwb"):
        catalog.download_all(tmp_path)
    assert edited.read_bytes() == b"edited"
    edited.rename(root / "extra.nwb")
    with pytest.raises(ValueError, match="extra.nwb"):
        catalog.download_all(tmp_path)
    (root / "extra.nwb").unlink()
    (root / "dandiset.yaml").write_text("identifier: DANDI:001261\nversion: draft\n")
    with pytest.raises(ValueError, match="draft"):
        catalog.download_all(tmp_path)
    assert not set(archive.downloads) & set(archive.requests)


def test_manifest_must_match_catalog(archive: Archive, tmp_path: Path) -> None:
    """Reject invalid worker counts, malformed manifests and mismatched assets."""
    catalog = RemoteDandiset.from_url(URL)
    with pytest.raises(ValueError, match="workers"):
        catalog.download_all(tmp_path, workers=0)
    archive.pages[f"{MANIFESTS}assets.yaml"] = b"[]"
    with pytest.raises(ValueError, match="differs from the catalog"):
        catalog.download_all(tmp_path)
    archive.pages[f"{MANIFESTS}assets.yaml"] = b"- path: sub-a/one.nwb"
    with pytest.raises(ValueError, match="Invalid DANDI asset manifest"):
        catalog.download_all(tmp_path)
    assert not (tmp_path / "001261").exists()


def test_modified_or_draft_copy_keeps_local_source(archive: Archive, tmp_path: Path, caplog) -> None:
    """Claim an archive URL only for a release whose file size matches."""
    root = RemoteDandiset.from_url(URL).download_all(tmp_path).root
    path = root / PATHS[0]
    path.write_bytes(path.read_bytes() + b"0")
    source = next(iter(RecordingCollection.from_local_dandiset(root))).source
    assert source.locator == str(path)
    assert source.dandi.asset_id is None
    assert "size differs" in caplog.text
    (root / "dandiset.yaml").write_text("identifier: DANDI:001261\nversion: draft\n")
    recordings = RecordingCollection.from_local_dandiset(root)
    assert recordings.read_recording(PATHS[1]).source.locator == str(root / PATHS[1])


@pytest.mark.parametrize("reference", [
    "001261", " DANDI:001261 ", "dandi:001261/0.250917.2023", "001261/0.250917.2023",
    "https://dandiarchive.org/dandiset/001261", "https://dandiarchive.org/dandiset/001261/0.250917.2023/",
    "https://dandiarchive.org/dandiset/001261/0.250917.2023/files?location=",
])
def test_reference_forms_resolve_one_release(reference: str) -> None:
    """List the same release from every reference form through a supplied reader."""
    requests = []

    def open_url(url: str) -> StringIO:
        requests.append(url)
        if url.endswith("/001261/"):
            return StringIO(json.dumps({"most_recent_published_version": {"version": "0.250917.2023"}}))
        return StringIO(json.dumps({"results": [], "next": None}))

    remote = RemoteDandiset.from_url(reference, open_url=open_url)
    assert (remote.dandiset_id, remote.version) == ("001261", "0.250917.2023")
    assert len(requests) == (1 if "0.250917.2023" in reference else 2)


@pytest.mark.parametrize("reference", ["", "1261", "001261/draft", "https://example.org/dandiset/001261",
                                       "http://dandiarchive.org/dandiset/001261"])
def test_invalid_references_make_no_request(reference: str) -> None:
    """Reject unsupported references and mutable drafts before any request."""
    with pytest.raises(ValueError, match="Dandiset"):
        RemoteDandiset.from_url(reference, open_url=lambda url: pytest.fail(url))


def test_unpublished_dandiset_is_rejected() -> None:
    """Explain that a Dandiset holding only a draft cannot be opened."""
    with pytest.raises(ValueError, match="no published version"):
        RemoteDandiset.from_url("001261", open_url=lambda url: StringIO('{"most_recent_published_version": null}'))


def test_externally_transferred_file_opens_without_a_download(tmp_path: Path, write_test_nwb, monkeypatch) -> None:
    """Open a file that the caller placed at the located cache path."""
    monkeypatch.setattr(dandi, "urlopen", lambda *args, **kwargs: pytest.fail("Unexpected download"))
    nwb = tmp_path / "sample.nwb"
    write_test_nwb(nwb)
    content = nwb.read_bytes()
    asset = dandi.DandiAsset(UUID(int=1), PurePosixPath("sub-a/a.nwb"), len(content))
    collection = RecordingCollection.from_dandiset(
        RemoteDandiset("001261", "0.250917.2023", (asset,)), tmp_path / "cache")
    entry, = collection.entries
    located = collection.locate_remote(entry)
    assert not located.cache_hit and located.size == len(content)
    located.local_path.parent.mkdir(parents=True)
    located.local_path.write_bytes(content)
    assert collection.locate_remote(entry).cache_hit
    assert collection.read_recording(entry).source.locator == located.download_url
    assert RecordingCollection.from_folder(tmp_path).locate_remote(entry) is None
