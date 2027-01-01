# Run the documentation site

Run these commands from the `sanpy2` folder. Each one installs what it needs,
then serves the site at <http://127.0.0.1:8000>. Pages reload when you save a
file. Press Ctrl+C to stop.

## Edit text

Skip the notebooks. The site starts in seconds, and notebook pages show their
code without tables or plots.

```sh
RUN_NOTEBOOKS=false uv run --locked --extra gui --extra ipfx --group docs mkdocs serve
```

## Edit notebooks

Keep finished notebooks. The first start runs them all and takes about a
minute. After that, including the next time you start the site, only the
notebooks you edit run again.

```sh
NOTEBOOK_CACHE=true uv run --locked --extra gui --extra ipfx --group docs mkdocs serve
```

Kept notebooks do not notice changes to SanPy2 itself. Delete `.cache/` after
changing its code.

## Check the complete site

Run every notebook again and write the site to `site/`, as GitHub does before
publishing. A failing notebook or a broken link stops the build.

```sh
uv run --locked --extra gui --extra ipfx --group docs mkdocs build --strict
```

## Add a page

- Add the file to `nav` in `mkdocs.yml`. The home page is `README.md`.
- Give a notebook cell that opens an interactive browser the `browser` tag. Its
  buttons need a running Python, so the site shows only its code.
- Link to files as usual. [docs_hooks.py](../scripts/docs_hooks.py) points links
  to files outside `docs/` at their page, or at GitHub when they have none.

## Publish

The [workflow](../.github/workflows/docs.yml) builds the site on every push and
publishes it from `main`. The repository's **Settings → Pages → Source** must be
set to **GitHub Actions** once, before the first publication.
