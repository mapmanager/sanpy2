"""Verify the native workflow in a fresh interpreter with Allen IPFX blocked."""

import subprocess
import sys


def test_optional_ipfx_boundary() -> None:
    """Ensure core workflows and plotting never request the optional comparison package."""
    subprocess.run([sys.executable, "-c", """
import sys

class BlockIpfx:
    "Simulate a missing top-level package during import resolution."

    def find_spec(self, fullname, path, target=None):
        if fullname == "ipfx":
            raise AssertionError("Production code imported IPFX")

sys.meta_path.insert(0, BlockIpfx())
from sanpy2.analysis.batch import CollectionAnalyzer
from sanpy2.native import NativeStore
from sanpy2.native_analysis.analyzer import AnalysisSession
from sanpy2.gui.sweep_viewer import sweep_browser
from sanpy2.plotting import matplotlib, plotly
"""], check=True)
