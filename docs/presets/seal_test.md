| parameter | units | default v1 | description |
| --- | --- | --- | --- |
| filter_method |  | none | Voltage preprocessing for both detection and measurement. |
| median_filter_points | samples | 3 | Odd median window length. |
| lowpass_hz | Hz | 3000 | Second-order Butterworth cutoff before forward-backward filtering. |
| role |  | seal_test | Pulse role resolved on each sweep. |
| pulse_start_s | s | None | Optional pulse onset to disambiguate repeated roles. |
| baseline_window_ms | ms | 20 | Final part of the preceding baseline. |
| steady_fraction |  | 0.2 | Final fraction of the pulse for the steady mean. |
| tau_start_ms | ms | 1 | Start of the fit after pulse onset. |
| tau_stop_ms | ms | 80 | Exclusive fit limit after onset, bounded by pulse end. |
