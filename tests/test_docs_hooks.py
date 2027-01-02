"""Check the links, notebook output and footer of the documentation site."""

from importlib.metadata import version
from pathlib import Path
import sys

import pytest

pytest.importorskip("mkdocs")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/docs"))

from docs_hooks import SELF_LINK, build_info, clean_output, site_link  # noqa: E402

REPO = "https://github.com/mapmanager/sanpy2"
PAGES = {"get-started.md", "native-issues.md", "notebooks/README.md", "notebooks/plotting.ipynb"}


@pytest.mark.parametrize(("source", "page", "target", "expected"), [
    ("README.md", "index.md", "docs/get-started.md", "get-started.md"),
    ("README.md", "index.md", "examples/notebooks/README.md", "notebooks/README.md"),
    ("README.md", "index.md", "CHANGELOG.md", f"{REPO}/blob/main/CHANGELOG.md"),
    ("docs/detection-parameters.md", "detection-parameters.md", "native-issues.md", "native-issues.md"),
    ("docs/detection-parameters.md", "detection-parameters.md", "backend-design.md", f"{REPO}/blob/main/docs/backend-design.md"),
    ("docs/native-analysis.md", "native-analysis.md", "../examples/notebooks/plotting.ipynb",
     "notebooks/plotting.ipynb"),
    ("docs/native-analysis.md", "native-analysis.md", "missing.md", "missing.md"),
])
def test_site_link(source: str, page: str, target: str, expected: str) -> None:
    """Follow a repository link to its page, or to GitHub when it has none."""
    assert site_link(target, ROOT / source, page, REPO, PAGES) == expected


def test_clean_output() -> None:
    """Hide local folders and drop widget scripts, but keep the plots."""
    plot = '<script charset="utf-8" src="https://cdn.plot.ly/plotly-4.min.js"></script>'
    unused = ('<script type="application/vnd.jupyter.widget-state+json">{"a": "<script>x<\\/script>"}</script>'
              '<script type="module">import "https://cdn.plot.ly/plotly-4.min"</script>')
    assert clean_output(f"{plot}{unused}<pre>{ROOT}/tests/a.nwb</pre>") == f"{plot}<pre>sanpy2/tests/a.nwb</pre>"


def test_self_link() -> None:
    """Remove the README's badge and sentence about this site from the home page."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    home, count = SELF_LINK.subn("", readme)
    assert count == 2
    assert "](https://mapmanager.github.io/sanpy2/)" not in home
    assert home.count("\n") == readme.count("\n") - 3


def test_build_info() -> None:
    """Name the version and time, and link to the commit when there is one."""
    from sanpy2._provenance import git_commit

    text = build_info(REPO)
    assert text.startswith(f"SanPy2 {version('sanpy2')} · ") and text.endswith((" EST", " EDT"))
    if commit := git_commit():
        assert f'<a href="{REPO}/commit/{commit}">{commit[:7]}</a>' in text
