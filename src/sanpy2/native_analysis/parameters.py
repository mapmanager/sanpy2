"""Native spike settings retain the flat filter controls used by scripts."""

from sanpy2.native_analysis.filtering import FilterSettings
from sanpy2.native_analysis.schema import feature_info as info


class DetectionParameters(FilterSettings):
    """Configure spike detection and waveform measurements for one pass.

    Detection and feature extraction share the same analysis voltage.
    The derivative crossing and peak criteria select events. The fast AHP
    windows bound later measurements relative to each peak. AnalysisSettings
    retains these parameters separately from passive filter settings.
    """

    dvdt_threshold: float = info(
        "Positive derivative crossing defining onset.", "detection", "mV/ms", default=10, gt=0, title="dV/dt threshold")
    peak_window_ms: float = info(
        "Maximum time from crossing to peak.", "detection", "ms", default=5, gt=0)
    min_peak_mv: float = info("Minimum peak voltage.", "detection", "mV", default=-20, title="Minimum peak voltage")
    min_height_mv: float = info(
        "Minimum peak minus onset voltage.", "detection", "mV", default=10, ge=0, title="Minimum spike height")
    refractory_ms: float = info(
        "Minimum time between accepted onsets.", "detection", "ms", default=2, ge=0, title="Refractory period")

    trough_window_ms: float = info(
        "Maximum search time after the peak for the general minimum.", "trough", "ms", default=50, gt=0)
    fast_ahp_window_ms: float = info(
        "Search for a confirmed trough through this time after peak.", "fast_ahp", "ms", default=10, gt=0)
    fast_ahp_recovery_window_ms: float = info(
        "Search for half recovery through this time after peak.", "fast_ahp", "ms", default=20, gt=0)
