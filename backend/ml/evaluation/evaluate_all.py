"""Load persisted Phase 10 benchmark evaluation reports and artifact status."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from ..config import EXPERIMENTS_DIR
from ..inference.predictor import verify_artifact_inventory

LATEST_REPORT_PATH = EXPERIMENTS_DIR / "latest_benchmark_report.json"


def load_latest_benchmark_report(report_path: Path = LATEST_REPORT_PATH) -> Optional[dict]:
    if not report_path.exists():
        return None
    data = json.loads(report_path.read_text(encoding="utf-8"))
    data["artifacts_inventory"] = verify_artifact_inventory()
    return data
