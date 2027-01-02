# Analysis

Analyze one recording and get the results as tables. To analyze many recordings,
see [CollectionAnalyzer](collections.md#sanpy2.analysis.batch.CollectionAnalyzer).

| To | Use |
| --- | --- |
| Make every measurement once | [analyze](#sanpy2.native_analysis.analyzer.analyze) |
| Choose which measurements to make | [AnalysisSettings](#sanpy2.native_analysis.settings.AnalysisSettings) |
| Get the results | [AnalysisRun](#sanpy2.native_analysis.run.AnalysisRun) and [AnalysisTables](#sanpy2.native_analysis.tables.AnalysisTables) |
| Try different settings, one step at a time | [AnalysisSession](#sanpy2.native_analysis.analyzer.AnalysisSession) |

[Settings](../settings.md) lists what you can change for each measurement, and
[How each is calculated](../native-analysis.md) defines the results.

::: sanpy2.native_analysis.analyzer.analyze

::: sanpy2.native_analysis.settings.AnalysisSettings
    options:
      members: [all_steps]

<!-- generated: fields sanpy2.native_analysis.settings.AnalysisSettings -->

::: sanpy2.native_analysis.run.AnalysisRun
    options:
      members: [to_tables, get_sweep]

::: sanpy2.native_analysis.tables.AnalysisTables
    options:
      members: false

::: sanpy2.native_analysis.analyzer.AnalysisSession
    options:
      members: [analyze_spikes, analyze_fi, analyze_passive, analyze_qc, analyze_firing, update_metadata]
