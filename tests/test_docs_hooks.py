"""Check the links and notebook output of the documentation site."""

from pathlib import Path
import sys

import pytest

pytest.importorskip("mkdocs")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from docs_hooks import SELF_LINK, clean_output, site_link  # noqa: E402

REPO = "https://github.com/mapmanager/sanpy2"


@pytest.mark.parametrize(("source", "page", "target", "expected"), [
    ("README.md", "index.md", "docs/analysis-guide.md", "analysis-guide.md"),
    ("README.md", "index.md", "examples/notebooks/README.md", "notebooks/README.md"),
    ("README.md", "index.md", "CHANGELOG.md", f"{REPO}/blob/main/CHANGELOG.md"),
    ("docs/presets/qc.md", "presets/qc.md", "../native-issues.md", "../native-issues.md"),
    ("docs/native-analysis.md", "native-analysis.md", "../examples/notebooks/plotting.ipynb",
     "notebooks/plotting.ipynb"),
    ("docs/native-analysis.md", "native-analysis.md", "missing.md", "missing.md"),
])
def test_site_link(source: str, page: str, target: str, expected: str) -> None:
    """Follow a repository link to its page, or to GitHub when it has none."""
    assert site_link(target, ROOT / source, page, REPO) == expected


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
