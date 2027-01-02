"""MkDocs hooks that publish repository files as documentation pages.

The home page is README.md and the notebooks live in examples/notebooks. Their
links, and links from docs/ to other files, work on GitHub. These hooks point
the same links at the matching page of the site, or at GitHub when there is none.
They also write the tables that come from the source code, and mark every page
with the version it was built from.
"""

from collections.abc import Container
from datetime import datetime
from importlib.metadata import version
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tempfile
from zoneinfo import ZoneInfo

from mkdocs.config.defaults import MkDocsConfig
from mkdocs.structure.files import File, Files
from mkdocs.structure.pages import Page

from reference_tables import insert_tables

from sanpy2._provenance import git_commit

ROOT = Path(__file__).resolve().parents[2]
NOTEBOOKS = "notebooks"
LINK = re.compile(r"\]\((?!https?:|mailto:|#)([^)#\s]+)(#[^)\s]*)?\)")

# README.md links to this site in a badge and a sentence, which the home page does not need.
SELF_LINK = re.compile(r"^(?:\*\*\[Read the documentation\]\(.*\n\n|\[!\[Docs\]\(.*\n)", re.MULTILINE)

# Saved widget state, and scripts that Jupyter needs to draw it or typeset Plotly labels.
UNUSED_SCRIPTS = re.compile(
    r'<script type="application/vnd\.jupyter\.widget-state\+json">.*?</script>'
    r'|<script[^>]*>(?:(?!</script>).)*?html-manager(?:(?!</script>).)*</script>'
    r'|<script type="module">\s*import "https://cdn\.plot\.ly/[^"]*"\s*;?\s*</script>'
    r'|<script src="https://cdnjs\.cloudflare\.com/ajax/libs/mathjax/[^"]*"></script>', re.DOTALL)


def site_link(target: str, source: Path, page: str, repo_url: str, pages: Container[str]) -> str:
    """Return the address of a repository file as seen from a site page.

    Args:
        target: Relative link as written in the source file.
        source: Repository file containing the link.
        page: Path of its page among the site sources.
        repo_url: Repository address without a trailing slash.
        pages: Paths of the files on the site, among the site sources.

    Returns:
        A link relative to the page, a GitHub address for a file without a
        page, or the target unchanged when no such file exists.
    """
    path = (source.parent / target).resolve()
    if not path.exists() or not path.is_relative_to(ROOT):
        return target
    name = path.relative_to(ROOT).as_posix()
    for folder, mount in {"docs/": "", "examples/notebooks/": f"{NOTEBOOKS}/"}.items():
        published = mount + name.removeprefix(folder)
        if name.startswith(folder) and published in pages:
            return PurePosixPath(os.path.relpath(published, PurePosixPath(page).parent)).as_posix()
    return f"{repo_url}/blob/main/{name}"


def on_startup(**_: object) -> None:
    """Prepare the kernels that run the notebooks."""
    # Draw Plotly figures as HTML, with one shared copy of its library.
    os.environ.setdefault("PLOTLY_RENDERER", "notebook_connected")
    os.environ.setdefault("PYTHONWARNINGS", "ignore:Date is missing timezone information")


def build_info(repo_url: str) -> str:
    """Return the SanPy2 version, commit and US Eastern build time as HTML.

    Args:
        repo_url: Repository address without a trailing slash.

    Returns:
        One line that links to the commit, and says when the checkout had
        uncommitted changes. The commit is left out when Git is unavailable.
    """
    parts = [f"SanPy2 {version('sanpy2')}"]
    if commit := git_commit():
        changes = subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True)
        parts.append(f'commit <a href="{repo_url}/commit/{commit}">{commit[:7]}</a>'
                     + (" with uncommitted changes" if changes else ""))
    parts.append(f"built {datetime.now(ZoneInfo('America/New_York')):%Y-%m-%d %H:%M %Z}")
    return " · ".join(parts)


def on_config(config: MkDocsConfig) -> MkDocsConfig:
    """Show the build details in the footer of every page."""
    config.copyright = build_info(config.repo_url.rstrip("/"))
    return config


def on_files(files: Files, config: MkDocsConfig) -> Files:
    """Add README.md as the home page."""
    files.append(File.generated(config, "index.md", abs_src_path=str(ROOT / "README.md")))
    return files


def on_page_markdown(markdown: str, page: Page, config: MkDocsConfig, files: Files) -> str:
    """Insert generated tables, repair links, and drop the home page's link to itself."""
    if page.file.src_uri == "index.md":
        markdown = SELF_LINK.sub("", markdown)
    markdown = insert_tables(markdown)
    source = Path(page.file.abs_src_path)
    repo_url = config.repo_url.rstrip("/")
    pages = {file.src_uri for file in files if file.inclusion.is_included()}
    return LINK.sub(lambda match: "](" + site_link(match[1], source, page.file.src_uri, repo_url, pages)
                    + (match[2] or "") + ")", markdown)


def clean_output(html: str) -> str:
    """Remove unused notebook scripts, and folder names of this computer from printed paths."""
    html = UNUSED_SCRIPTS.sub("", html)
    temporary = tempfile.gettempdir()
    for folder, shown in ((str(ROOT), "sanpy2"), (os.path.realpath(temporary), "/tmp"), (temporary, "/tmp"),
                          (str(Path.home()), "~")):
        html = html.replace(folder, shown)
    return html


def on_page_content(html: str, page: Page, **_: object) -> str:
    """Tidy the output of the notebooks."""
    return clean_output(html) if page.file.src_uri.endswith(".ipynb") else html
