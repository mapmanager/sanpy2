"""Sample selection shared by native voltage measurements."""

import numpy as np
from numpy.typing import NDArray


def window_slice(t: NDArray, left: float, right: float) -> slice:
    """Convert half-open seconds to indices, tolerating clock roundoff."""
    return slice(*t.searchsorted(np.array([left, right]) - 1e-12))
