# NWB and Dandisets

Share recordings in a standard format, or download published ones.

[Neurodata Without Borders](https://www.nwb.org) (NWB) is a file format for
neurophysiology. A Dandiset is a dataset of NWB files on the
[DANDI Archive](https://dandiarchive.org).

| To | Use |
| --- | --- |
| Save one recording as an NWB file | [write_nwb](#sanpy2.exporters.nwb.write_nwb) |
| Save a group of recordings as a Dandiset | [export_dandiset](#sanpy2.exporters.dandiset.export_dandiset) |
| Download a published Dandiset | [RemoteDandiset](#sanpy2.loaders.dandi.RemoteDandiset) |

::: sanpy2.exporters.nwb.write_nwb

::: sanpy2.exporters.dandiset.export_dandiset

::: sanpy2.exporters.dandiset.DandisetExportConfig
    options:
      members: [from_source, with_contact]

<!-- generated: fields sanpy2.exporters.dandiset.DandisetExportConfig -->

::: sanpy2.exporters.dandiset.DandisetExportReport
    options:
      members: false

::: sanpy2.loaders.dandi.RemoteDandiset
    options:
      members: [from_url, download_all]

::: sanpy2.loaders.dandi.DandisetDownload
    options:
      members: false
