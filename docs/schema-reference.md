# Schema reference

SanPy2 describes its data with Pydantic models. This page lists every public field,
with its type, default and units. Use it to look up a column in a result table, or to
read a saved collection from other software. For spike detection, see
[Detection parameters](detection-parameters.md).

The Axis label, Category and Visible by default columns are hints for viewers. They never change
a measurement or what is saved.

## Result tables

The tables returned by `run.to_tables()` and saved with each recording.

<!-- generated: schema sanpy2.native_analysis.tables -->

## DetectionParameters and AnalysisSettings

The values that control each analysis step.

<!-- generated: schema sanpy2.native_analysis.settings -->

<!-- generated: schema sanpy2.native_analysis.parameters -->

<!-- generated: schema sanpy2.native_analysis.filtering -->

## AnalysisRun

The objects inside an AnalysisRun, before they become tables.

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

The metadata needed to create a Dandiset.

<!-- generated: schema sanpy2.exporters.dandiset -->
