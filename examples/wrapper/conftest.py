"""The example is its own package: put its directory on the path so ``dockerish`` is importable.

It is not installed during the framework's own test run (nothing is), and an
example that is only runnable after ``pip install -e .`` is an example that goes
untested.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
