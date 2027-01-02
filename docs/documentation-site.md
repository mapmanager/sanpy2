# Run the documentation site

Run these commands from the `sanpy2` folder. Each one installs what it needs,
then serves the site at <http://127.0.0.1:8000/sanpy2/>. Pages reload when you save a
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
- Link to files as usual. [docs_hooks.py](../scripts/docs/docs_hooks.py) points links
  to files outside `docs/` at their page, or at GitHub when they have none.

## Show tables from the source code

The [detection parameters](detection-parameters.md), [issue codes](native-issues.md) and
[schema reference](schema-reference.md) show class docstrings and tables that are
written during the build. To change one, edit the class in `src/`, then restart
`mkdocs serve`. To add one, put a marker on its own line, as described in
[reference_tables.py](../scripts/docs/reference_tables.py).

## Read the footer

Every page shows the SanPy2 version, commit and US Eastern time of the build. A local build
also says when the checkout has uncommitted changes.

## Publish

Pushing to GitHub does not change the public site. When the documentation is
ready, push it, then build and publish `main`:

```sh
gh workflow run docs.yml -R mapmanager/sanpy2
```

Or open [the workflow](https://github.com/mapmanager/sanpy2/actions/workflows/docs.yml)
and choose **Run workflow**. It takes about two minutes. If a notebook or link is
broken, the build stops and the current site stays online.

Keep `docs/google594259156aa87bf1.html`. Google Search Console uses it to confirm who
owns the site.
