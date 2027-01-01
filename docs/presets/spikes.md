| parameter | units | default v2 | slow v1 | description |
| --- | --- | --- | --- | --- |
| filter_method |  | none | butterworth | Voltage preprocessing for both detection and measurement. |
| median_filter_points | samples | 3 | 3 | Odd median window length. |
| lowpass_hz | Hz | 3000 | 500.0 | Second-order Butterworth cutoff before forward-backward filtering. |
| dvdt_threshold | mV/ms | 10 | 3.0 | Positive derivative crossing defining onset. |
| peak_window_ms | ms | 5 | 15.0 | Maximum time from crossing to peak. |
| min_peak_mv | mV | -20 | 0.0 | Minimum peak voltage. |
| min_height_mv | mV | 10 | 30.0 | Minimum peak minus onset voltage. |
| refractory_ms | ms | 2 | 50.0 | Minimum time between accepted onsets. |
| trough_window_ms | ms | 50 | 50 | Maximum search time after the peak for the general minimum. |
| fast_ahp_window_ms | ms | 10 | 5.0 | Search for a confirmed trough through this time after peak. |
| fast_ahp_recovery_window_ms | ms | 20 | 20 | Search for half recovery through this time after peak. |
