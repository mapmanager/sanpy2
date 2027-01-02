"""Discover public DANDI assets and open selected NWB files through PyNWB."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
import hashlib
import json
import logging
from pathlib import Path, PurePosixPath
import re
import shutil
from tempfile import NamedTemporaryFile
from typing import IO
from urllib.parse import urljoin, urlsplit
from urllib.request import urlopen
from uuid import UUID

import yaml

from sanpy2.loaders.nwb import NwbLoader
from sanpy2.recording import DandiSource, Recording

logger = logging.getLogger(__name__)

_API = "https://api.dandiarchive.org"
_MANIFESTS = "https://dandiarchive.s3.amazonaws.com/dandisets"
_RELEASE = re.compile(r"\d+\.\d+\.\d+")
_WEB_PATH = re.compile(r"/dandiset/(\d{6})(?:/([^/]+))?(?:/files)?/?")
_IDENTIFIER = re.compile(r"(?:DANDI:)?(\d{6})(?:/([^/]+))?", re.IGNORECASE)

UrlOpener = Callable[[str], IO]


def _open_url(url: str) -> IO:
    return urlopen(url, timeout=30)


def _parse_reference(reference: str) -> tuple[str, str | None]:
    """Split a DANDI identifier or web URL into its identifier and optional version."""
    text = reference.strip()
    parsed = urlsplit(text)
    if parsed.scheme == "https" and parsed.netloc == "dandiarchive.org":
        match = _WEB_PATH.fullmatch(parsed.path)
    else:
        match = _IDENTIFIER.fullmatch(text)
    if not match:
        raise ValueError("Use a Dandiset such as 001261, DANDI:001261/0.250917.2023 "
                         "or https://dandiarchive.org/dandiset/001261/0.250917.2023")
    identifier, version = match.groups()
    if version is not None and not is_release(version):
        raise ValueError(f"A published Dandiset version is required, not {version!r}")
    return identifier, version


def _assets_url(dandiset_id: str, version: str) -> str:
    return f"{_API}/api/dandisets/{dandiset_id}/versions/{version}/assets/"


def _nwb_path(raw_path: str) -> PurePosixPath | None:
    """Return a safe relative NWB path, or None for other asset types."""
    path = PurePosixPath(raw_path)
    if path.suffix.lower() != ".nwb":
        return None
    if path.is_absolute() or ".." in path.parts or path.as_posix() != raw_path:
        raise ValueError(f"Invalid DANDI asset path: {raw_path!r}")
    return path


def _fetch(url: str, destination: Path, size: int, sha256: str | None = None) -> None:
    """Stage a download beside its destination and publish it once verified."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, delete=False) as staged:
        temporary = Path(staged.name)
        try:
            with _open_url(url) as response:
                shutil.copyfileobj(response, staged)
            staged.flush()
            if staged.tell() != size:
                raise OSError(f"DANDI asset byte count differs from the catalog: {url}")
            staged.close()
            if sha256 is not None and _sha256(temporary) != sha256:
                raise OSError(f"DANDI asset checksum differs from the manifest: {url}")
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@dataclass(frozen=True)
class DandiAsset:
    """Describe one remotely downloadable NWB asset."""

    asset_id: UUID
    path: PurePosixPath
    size: int


@dataclass(frozen=True)
class ManifestAsset:
    """Describe one published NWB asset listed in a Dandiset's assets.yaml."""

    asset: DandiAsset
    sha256: str


def parse_manifest(content: bytes) -> dict[PurePosixPath, ManifestAsset]:
    """Index the NWB assets of an assets.yaml document by relative path.

    Args:
        content: Raw YAML published by DANDI or written by its client.

    Returns:
        Published identity, size and SHA-256 for each NWB asset.

    Raises:
        ValueError: If the document is not a valid asset manifest.
    """
    # The C parser is much faster but absent from some PyYAML builds.
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    try:
        assets = {}
        for item in yaml.load(content, Loader=loader):
            path = _nwb_path(item["path"])
            if path is None:
                continue
            if path in assets:
                raise ValueError(f"duplicate path {path}")
            asset = DandiAsset(UUID(item["identifier"]), path, int(item["contentSize"]))
            assets[path] = ManifestAsset(asset, item["digest"]["dandi:sha2-256"])
    except (yaml.YAMLError, KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid DANDI asset manifest: {exc}") from exc
    return assets


def published_source(dandiset_id: str, version: str, asset: DandiAsset) -> tuple[str, DandiSource]:
    """Return the stable download URL and archive identity of a published asset.

    Args:
        dandiset_id: Six-digit Dandiset identifier.
        version: Released version.
        asset: Asset belonging to that version.

    Returns:
        Download URL and provenance, independent of any local copy.
    """
    return f"{_assets_url(dandiset_id, version)}{asset.asset_id}/download/", DandiSource(
        dandiset_id=dandiset_id, version=version, asset_path=asset.path.as_posix(),
        asset_id=str(asset.asset_id),
    )


def is_release(version: str | None) -> bool:
    """Return whether a version names an immutable published release."""
    return version is not None and _RELEASE.fullmatch(version) is not None


@dataclass(frozen=True)
class DandisetDownload:
    """Where a Dandiset was downloaded, and how many files were needed.

    Attributes:
        root: Folder of the Dandiset.
        downloaded: How many files were downloaded.
        reused: How many files were already there.
    """

    root: Path
    downloaded: int
    reused: int


@dataclass(frozen=True)
class CachedDandiAsset:
    """Expose the local file, cache hit status, and original archive identity."""

    local_path: Path
    size: int
    cache_hit: bool
    download_url: str
    source: DandiSource

    def open(self) -> Recording:
        """Open the cached NWB through PyNWB with original remote provenance."""
        recording = NwbLoader().open(self.local_path)
        return self._with_provenance(recording)

    def open_recordings(self) -> tuple[Recording, ...]:
        """Open every electrode group and attach the original archive identity."""
        return tuple(map(self._with_provenance, NwbLoader().open_recordings(self.local_path)))

    def _with_provenance(self, recording: Recording) -> Recording:
        return replace(recording, source=recording.source.model_copy(
            update={"locator": self.download_url, "dandi": self.source},
        ))


@dataclass(frozen=True)
class RemoteDandiset:
    """A published Dandiset on the DANDI Archive.

    Use this to download a whole Dandiset:

    ```python
    dandiset = RemoteDandiset.from_url("https://dandiarchive.org/dandiset/001261")
    download = dandiset.download_all("downloads")
    collection = RecordingCollection.from_local_dandiset(download.root)
    ```

    To download only the recordings you open, use
    RecordingCollection.from_source() instead.

    Attributes:
        dandiset_id: Six-digit identifier of the Dandiset.
        version: Published version.
        assets: The NWB files in the Dandiset. Each has a path and a size in
            bytes.
    """

    dandiset_id: str
    version: str
    assets: tuple[DandiAsset, ...]

    @property
    def _assets_url(self) -> str:
        return _assets_url(self.dandiset_id, self.version)

    @classmethod
    def from_url(cls, url: str, *, open_url: UrlOpener = _open_url) -> "RemoteDandiset":
        """Find a published Dandiset and list its NWB files.

        Args:
            url: Web address or identifier of the Dandiset, such as
                `"https://dandiarchive.org/dandiset/001261"` or `"001261"`. Add a
                version, as in `"DANDI:001261/0.250917.2023"`, or leave it out for
                the latest.
            open_url: Function that opens a web address. The default works
                everywhere except inside a web browser.

        Returns:
            The Dandiset. No recordings are downloaded yet.

        Raises:
            ValueError: The address is invalid, or the Dandiset has no published
                version.
        """
        identifier, version = _parse_reference(url)
        if version is None:
            with open_url(f"{_API}/api/dandisets/{identifier}/") as response:
                latest = json.load(response).get("most_recent_published_version")
            if not latest or not is_release(latest["version"]):
                raise ValueError(f"Dandiset {identifier} has no published version")
            version = latest["version"]
        catalog = cls(identifier, version, ())
        assets = []
        seen = set()
        page_url = catalog._assets_url
        while page_url:
            parsed_page = urlsplit(page_url)
            if parsed_page._replace(query="", fragment="").geturl() != catalog._assets_url or page_url in seen:
                raise ValueError("Invalid DANDI catalog pagination")
            seen.add(page_url)
            with open_url(page_url) as response:
                page = json.load(response)
            for item in page["results"]:
                path = _nwb_path(item["path"])
                if path is None:
                    continue
                size = item["size"]
                if type(size) is not int or size <= 0:
                    raise ValueError(f"Invalid DANDI asset size: {size!r}")
                assets.append(DandiAsset(UUID(item["asset_id"]), path, size))
            page_url = urljoin(page_url, page["next"]) if page["next"] else ""
        if len({asset.path for asset in assets}) != len(assets):
            raise ValueError("DANDI catalog contains duplicate asset paths")
        return replace(catalog, assets=tuple(sorted(assets, key=lambda asset: asset.path)))

    def locate(self, asset_path: PurePosixPath, cache_root: Path) -> CachedDandiAsset:
        """Describe one asset's cache location without downloading it.

        A caller may transfer the file itself. Once a file of the published size
        is at local_path, download() and open() use it.

        Args:
            asset_path: Exact Dandiset-relative path from this catalog.
            cache_root: Directory for downloaded files.

        Returns:
            Cache location, expected size, hit status and remote provenance.

        Raises:
            KeyError: If the asset path is absent.
        """
        asset = next((asset for asset in self.assets if asset.path == asset_path), None)
        if asset is None:
            raise KeyError(asset_path)
        download_url, dandi = published_source(self.dandiset_id, self.version, asset)
        destination = Path(cache_root).resolve() / self.dandiset_id / self.version / f"{asset.asset_id}.nwb"
        cache_hit = destination.is_file() and destination.stat().st_size == asset.size
        return CachedDandiAsset(destination, asset.size, cache_hit, download_url, dandi)

    def download(self, asset_path: PurePosixPath, cache_root: Path) -> CachedDandiAsset:
        """Download one published asset or reuse its complete cached file.

        Args:
            asset_path: Exact Dandiset-relative path from this catalog.
            cache_root: Directory for downloaded files.

        Returns:
            Local cache location, hit status, and original remote provenance.

        Raises:
            KeyError: If the asset path is absent.
            OSError: If downloading fails or returns a different byte count.
        """
        asset = self.locate(asset_path, cache_root)
        if not asset.cache_hit:
            _fetch(asset.download_url, asset.local_path, asset.size)
        return asset

    def download_all(self, data_dir: str | Path, *, workers: int = 4) -> DandisetDownload:
        """Download every NWB file and check that each one is complete.

        If the download is interrupted, run it again. Files that are already complete
        are kept.

        Args:
            data_dir: Folder to download to. The Dandiset goes in a folder inside it
                that is named by its identifier, such as 001261.
            workers: How many files to download at the same time.

        Returns:
            Where the files are, as a
            [DandisetDownload][sanpy2.loaders.dandi.DandisetDownload].

        Raises:
            FileExistsError: A file on your computer differs from the published one.
                It is not replaced.
            OSError: A download failed.
            ValueError: The folder contains another version or other NWB files, or
                workers is less than 1.
        """
        if workers < 1:
            raise ValueError("workers must be at least one")
        root = Path(data_dir).expanduser().resolve() / self.dandiset_id
        metadata, manifest_content = self._metadata("dandiset.yaml"), self._metadata("assets.yaml")
        self._check_version(metadata)
        manifest = parse_manifest(manifest_content)
        if {item.asset for item in manifest.values()} != set(self.assets):
            raise ValueError("DANDI asset manifest differs from the catalog")

        if (root / "dandiset.yaml").exists():
            self._check_version((root / "dandiset.yaml").read_bytes())
        if (root / "assets.yaml").exists() and parse_manifest((root / "assets.yaml").read_bytes()) != manifest:
            raise ValueError(f"{root} holds a different asset manifest")
        local = {PurePosixPath(path.relative_to(root)) for path in root.rglob("*")
                 if path.suffix.lower() == ".nwb"}
        if unlisted := sorted(local - manifest.keys()):
            raise ValueError(f"{root} holds NWB files absent from this version, such as {unlisted[0]}")

        with ThreadPoolExecutor(max_workers=workers) as pool:
            matches = pool.map(lambda path: self._matches(root / path, manifest[path]), sorted(local))
            for path, matched in zip(sorted(local), matches):
                if not matched:
                    raise FileExistsError(f"Local file differs from the published asset: {root / path}")

        root.mkdir(parents=True, exist_ok=True)
        self._write_new(root / "assets.yaml", manifest_content)
        missing = [item for path, item in manifest.items() if path not in local]
        pool = ThreadPoolExecutor(max_workers=workers)
        try:
            for count, path in enumerate(pool.map(lambda item: self._fetch_asset(root, item), missing), start=1):
                logger.info("Downloaded %d of %d: %s", count, len(missing), path)
        finally:
            # A failed transfer stops the queue. Completed files remain reusable.
            pool.shutdown(cancel_futures=True)
        self._write_new(root / "dandiset.yaml", metadata)
        return DandisetDownload(root, len(missing), len(local))

    def _metadata(self, name: str) -> bytes:
        with _open_url(f"{_MANIFESTS}/{self.dandiset_id}/{self.version}/{name}") as response:
            return response.read()

    def _check_version(self, content: bytes) -> None:
        metadata = yaml.safe_load(content)
        found = (metadata.get("identifier"), metadata.get("version")) if isinstance(metadata, dict) else None
        if found != (f"DANDI:{self.dandiset_id}", self.version):
            raise ValueError(f"Expected metadata for Dandiset {self.dandiset_id}/{self.version}, found {found}")

    @staticmethod
    def _matches(path: Path, item: ManifestAsset) -> bool:
        return path.is_file() and path.stat().st_size == item.asset.size and _sha256(path) == item.sha256

    def _fetch_asset(self, root: Path, item: ManifestAsset) -> PurePosixPath:
        url, _ = published_source(self.dandiset_id, self.version, item.asset)
        _fetch(url, root / item.asset.path, item.asset.size, item.sha256)
        return item.asset.path

    @staticmethod
    def _write_new(path: Path, content: bytes) -> None:
        """Publish a metadata file atomically, keeping a verified existing copy."""
        if path.exists():
            return
        with NamedTemporaryFile(dir=path.parent, delete=False) as staged:
            temporary = Path(staged.name)
            try:
                staged.write(content)
                staged.close()
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)

    def open(self, asset_path: PurePosixPath, cache_root: Path) -> Recording:
        """Download or reuse one asset, then open the local NWB file."""
        return self.download(asset_path, cache_root).open()
