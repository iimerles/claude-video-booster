"""Expose existing acceptance checks to unittest discovery.

The cases live in check.py. This module only re-exports them so
`python -m unittest discover -s bench` collects the same tests once.

When discovery starts inside bench/, bench.py can shadow the bench
package. Put the project root first and drop that shadow before import.
"""
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_BENCH = Path(__file__).resolve().parent

sys.path = [
    p for p in sys.path
    if Path(p or ".").resolve() != _BENCH
]
if str(_ROOT) in sys.path:
    sys.path.remove(str(_ROOT))
sys.path.insert(0, str(_ROOT))

_loaded = sys.modules.get("bench")
if _loaded is not None and not hasattr(_loaded, "__path__"):
    del sys.modules["bench"]

from bench.check import Acceptance

__all__ = ["Acceptance"]
