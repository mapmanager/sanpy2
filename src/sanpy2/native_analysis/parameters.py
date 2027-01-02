"""Detection parameters, including the filter applied before spike detection."""

from sanpy2.native_analysis.filtering import FilterSettings
from sanpy2.native_analysis.schema import feature_info as info


class DetectionParameters(FilterSettings):
    """The detection parameters: what counts as a spike and how far to search for its features.

    SanPy2 looks for a fast rise in voltage (dV/dt), then accepts the event if
    its peak is high enough, tall enough and not too close to another spike.
    Change these detection parameters when real spikes are missed or noise is accepted.

    The filter of FilterSettings is applied first and affects both detection and
    measurements. The trough and fast AHP windows set how far after the peak to search.
    They do not change which spikes are accepted.

    Pass DetectionParameters to AnalysisSession.analyze_spikes(), or as detection in
    AnalysisSettings. Results appear in the spikes table. FI and the passive analysis of
    stim epochs depend on the detected spikes.
    """

    dvdt_threshold: float = info(
        "Positive derivative crossing defining threshold.", "detection", "mV/ms", default=10, gt=0, title="dV/dt threshold")
    peak_window_ms: float = info(
        "Maximum time from the dV/dt crossing to the peak.", "detection", "ms", default=5, gt=0)
    min_peak_mv: float = info("Minimum peak voltage.", "detection", "mV", default=-20, title="Minimum peak voltage")
    min_height_mv: float = info(
        "Minimum peak minus threshold voltage.", "detection", "mV", default=10, ge=0, title="Minimum spike height")
    refractory_ms: float = info(
        "Minimum time between accepted thresholds.", "detection", "ms", default=2, ge=0, title="Refractory period")

    trough_window_ms: float = info(
        "Maximum search time after the peak for the general minimum.", "trough", "ms", default=50, gt=0)
    fast_ahp_window_ms: float = info(
        "Search for a confirmed trough through this time after peak.", "fast_ahp", "ms", default=10, gt=0)
    fast_ahp_recovery_window_ms: float = info(
        "Search for half recovery through this time after peak.", "fast_ahp", "ms", default=20, gt=0)
