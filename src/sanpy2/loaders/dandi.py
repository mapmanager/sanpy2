"""Discover public DANDI assets and open selected NWB files through PyNWB."""

from dataclasses import dataclass, replace
import json
from pathlib import Path, PurePosixPath
import re
import shutil
from tempfile import NamedTemporaryFile
from urllib.parse import urljoin, urlsplit
from urllib.request import urlopen
from uuid import UUID

from sanpy2.loaders.nwb import NwbLoader
from sanpy2.recording import DandiSource, Recording

_API = "https://api.dandiarchive.org"
_RELEASE = re.compile(r"\d+\.\d+\.\d+")
_WEB_PATH = re.compile(r"/dandiset/(\d{6})/([\d.]+)/?")


@dataclass(frozen=True)
class DandiAsset:
    """Describe one remotely downloadable NWB asset."""

    asset_id: UUID
    path: PurePosixPath
    size: int


@dataclass(frozen=True)
class CachedDandiAsset:
    """Expose the local file, cache hit status, and original archive identity."""

    local_path: Path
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
    """Catalog a published Dandiset and cache files only when opened."""

    dandiset_id: str
    version: str
    assets: tuple[DandiAsset, ...]

    @property
    def _assets_url(self) -> str:
        return f"{_API}/api/dandisets/{self.dandiset_id}/versions/{self.version}/assets/"

    @classmethod
    def from_url(cls, url: str) -> "RemoteDandiset":
        """List NWB assets from a versioned public DANDI Archive URL.

        Args:
            url: Public DANDI Archive URL containing a released version.

        Returns:
            Catalog sorted by Dandiset-relative asset path.

        Raises:
            ValueError: If the URL or a catalog page is invalid.
        """
        parsed = urlsplit(url)
        match = _WEB_PATH.fullmatch(parsed.path)
        if parsed.scheme != "https" or parsed.netloc != "dandiarchive.org" or not match:
            raise ValueError("Use a versioned URL such as https://dandiarchive.org/dandiset/001261/0.250917.2023")
        identifier, version = match.groups()
        if not _RELEASE.fullmatch(version):
            raise ValueError("A published Dandiset version is required")
        catalog = cls(identifier, version, ())
        assets = []
        seen = set()
        page_url = catalog._assets_url
        while page_url:
            parsed_page = urlsplit(page_url)
            if parsed_page._replace(query="", fragment="").geturl() != catalog._assets_url or page_url in seen:
                raise ValueError("Invalid DANDI catalog pagination")
            seen.add(page_url)
            with urlopen(page_url, timeout=30) as response:
                page = json.load(response)
            for item in page["results"]:
                raw_path = item["path"]
                path = PurePosixPath(raw_path)
                if path.suffix.lower() != ".nwb":
                    continue
                if path.is_absolute() or ".." in path.parts or path.as_posix() != raw_path:
                    raise ValueError(f"Invalid DANDI asset path: {raw_path!r}")
                size = item["size"]
                if type(size) is not int or size <= 0:
                    raise ValueError(f"Invalid DANDI asset size: {size!r}")
                assets.append(DandiAsset(UUID(item["asset_id"]), path, size))
            page_url = urljoin(page_url, page["next"]) if page["next"] else ""
        if len({asset.path for asset in assets}) != len(assets):
            raise ValueError("DANDI catalog contains duplicate asset paths")
        return replace(catalog, assets=tuple(sorted(assets, key=lambda asset: asset.path)))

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
        asset = next((asset for asset in self.assets if asset.path == asset_path), None)
        if asset is None:
            raise KeyError(asset_path)
        download_url = f"{self._assets_url}{asset.asset_id}/download/"
        destination = Path(cache_root).resolve() / self.dandiset_id / self.version / f"{asset.asset_id}.nwb"
        cache_hit = destination.is_file() and destination.stat().st_size == asset.size
        if not cache_hit:
            destination.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=destination.parent, delete=False) as staged:
                temporary = Path(staged.name)
                try:
                    with urlopen(download_url, timeout=30) as response:
                        shutil.copyfileobj(response, staged)
                    staged.flush()
                    if staged.tell() != asset.size:
                        raise OSError(f"DANDI asset byte count differs from the catalog: {asset.path}")
                    staged.close()
                    temporary.replace(destination)
                finally:
                    temporary.unlink(missing_ok=True)
        dandi = DandiSource(
            dandiset_id=self.dandiset_id, version=self.version, asset_path=asset.path.as_posix(),
            asset_id=str(asset.asset_id),
        )
        return CachedDandiAsset(destination, cache_hit, download_url, dandi)

    def open(self, asset_path: PurePosixPath, cache_root: Path) -> Recording:
        """Download or reuse one asset, then open the local NWB file."""
        return self.download(asset_path, cache_root).open()
