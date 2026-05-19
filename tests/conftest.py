from __future__ import annotations

import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


SAMPLE_RELEASE = PROJECT_ROOT / "samples" / "sample_release_export.json"
SAMPLE_BATCH = PROJECT_ROOT / "samples" / "sample_batch.csv"

