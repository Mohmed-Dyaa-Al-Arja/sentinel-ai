"""Locate security-tools/ (Person 1) and make its modules importable."""
import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("SECURITY_TOOLS_DIR") or Path(__file__).resolve().parents[2] / "security-tools")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
