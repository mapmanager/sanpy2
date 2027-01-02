# Schema reference

SanPy2 describes its data with Pydantic models. This page lists every public field,
with its type, default and units. Use it to look up a column in a result table, or to
read a saved collection from other software. For the settings you are most likely to
change, see [Settings](settings.md).

Axis label, category and visible by default are hints for viewers. They never change
a measurement or what is saved.

<!-- generated: version -->

## Result tables

The tables returned by `run.to_tables()` and saved with each recording.

<!-- generated: schema sanpy2.native_analysis.tables -->

## Settings

The choices that control an analysis.

<!-- generated: schema sanpy2.native_analysis.settings -->

<!-- generated: schema sanpy2.native_analysis.parameters -->

<!-- generated: schema sanpy2.native_analysis.filtering -->

## Results in Python

The objects inside an analysis run, before they become tables.

<!-- generated: schema sanpy2.native_analysis.run -->

<!-- generated: schema sanpy2.native_analysis.models -->

<!-- generated: schema sanpy2.native_analysis.passive -->

<!-- generated: schema sanpy2.native_analysis.fi -->

<!-- generated: schema sanpy2.native_analysis.qc -->

<!-- generated: schema sanpy2.native_analysis.issues -->

## Recordings

What SanPy2 knows about a recording, its sweeps and their source.

<!-- generated: schema sanpy2.recording -->

<!-- generated: schema sanpy2.epochs -->

## Saved collections

The files that let a viewer find everything in a saved collection.

<!-- generated: schema sanpy2.discovery -->

## Dandiset export

The details needed to create a Dandiset.

<!-- generated: schema sanpy2.exporters.dandiset -->
