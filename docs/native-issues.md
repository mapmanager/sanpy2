| code | definition | typical_cause | consequence |
| --- | --- | --- | --- |
| missing_rising_crossing | No rising crossing | The waveform never brackets the level on the rising side. | The rising time and dependent width are unavailable. |
| missing_falling_crossing | No falling crossing | Recovery does not reach the level before the boundary. | The falling time and dependent width are unavailable. |
| missing_dependency | Missing prerequisite | A required measurement is unavailable. | The dependent feature remains null. See the dependency field. |
| empty_measurement_window | Empty interval | Boundaries leave no samples for the search. | The requested measurement is unavailable. |
| window_outside_coverage | Incomplete window coverage | The requested duration or offset exceeds the available interval. | The affected window is skipped without shortening it. |
| window_edge | Feature at a boundary | The search ends at a measured extremum or crossing. | Review the endpoint and adjacent samples. |
| command_transition | Command transition | Injected current changed during the post-peak minimum search. | Review the waveform and command together. Available measurements are retained. |
| missing_fast_ahp | No fast AHP minimum | The search cannot locate a minimum after the peak. | Fast AHP measurements requiring that minimum are unavailable. |
| unconfirmed_fast_ahp | Unconfirmed fast AHP minimum | No subsequent sample rises above the candidate minimum. | The candidate cannot establish a completed trough. |
| missing_downstroke | Missing downstroke | No qualifying repolarization follows the peak in the interval. | Downstroke measurements are unavailable. |
| truncated_voltage_response | Incomplete voltage response | Trailing missing samples shortened the recorded response. | The sweep remains viewable and is excluded from analysis. |
| detection_failed | Spike detection failed | The detector could not process the voltage trace. | Spike count is unknown. Independent measurements may remain available. |
| missing_baseline | Missing baseline | The required adjacent or boundary baseline is absent. | Measurements requiring that baseline are unavailable. |
| missing_command | Missing current information | A holding or pulse current is unavailable. | The current increment and resistance cannot be calculated. |
| zero_current_step | Zero current increment | The command remains at the holding level. | Resistance and charging tau are unavailable. Voltage statistics remain available. |
| nonzero_holding_current | Nonzero holding current | The baseline includes injected current. | Baseline voltage is retained without labeling it resting voltage. |
| insufficient_samples | Insufficient samples | The interval contains too few observations. | The affected statistic or fit is unavailable. |
| fit_failed | Numerical fit failed | The solver failed or returned nonfinite coefficients. | Fit measurements are unavailable. Independent statistics are retained. |
| minimum_in_steady_window | Minimum within steady window | The lowest voltage lies in the final averaging interval. | Sag remains available for review. |
| zero_denominator | Undefined ratio | The denominator is zero. | The ratio is unavailable. Its components are retained. |
| ambiguous_epoch | Ambiguous pulse selection | Several epochs match the requested role and timing. | Choose a unique pulse before measuring. |
| insufficient_spikes | Too few spikes | The stimulus contains fewer spikes than a timing statistic requires. | Keep the count, rate and available intervals. |
| no_evoked_spikes | No observed positive-step firing | No measured positive increment produced a spike. | Observed rheobase and its default fit range are unavailable. |
| zero_current_firing | Firing without a current increment | Spikes occurred during a zero step. | Retain the rate and review the positive-current rheobase. |
| insufficient_fit_levels | Too few distinct currents | The selected FI range has fewer levels than requested. | The regression is unavailable. Keep the measured points. |
| nonmonotonic_fi | Decreasing mean rate | A higher current level has a lower mean firing rate. | Retain the measurements and review the regression range. |
| zero_fit_slope | Horizontal fitted line | The measured FI slope is zero. | No unique current-axis intercept exists. |
| inconsistent_stimulus_duration | Different stimulus lengths | Selected pulses differ in duration. | Compare rates using each pulse duration and review the protocol. |
| filter_failed | Filtering failed | The requested filter cannot process this trace. | Measurements requiring the filtered signal are unavailable. |
| unsupported_waveform | Unsupported command shape | The selected waveform is incompatible with the requested measurement. | The affected measurement is skipped. |
