"""One-command runner for the full end-to-end E-Commerce Analytics pipeline."""

from __future__ import annotations

import subprocess
import sys
import os
os.environ.update(PYTHONUTF8="1", MPLBACKEND="Agg", OMP_NUM_THREADS="2")
from pathlib import Path


ROOT = Path(__file__).resolve().parent
STEPS = [
    ("1/5 Generating raw messy datasets", ROOT / "src" / "generate_data.py"),
    ("2/5 Running ETL, Data Quality Audit & Star Schema", ROOT / "src" / "etl_pipeline.py"),
    ("3/5 Executing SQL Analytics Suite", ROOT / "src" / "run_sql_checks.py"),
    ("4/5 Running EDA, RFM, Cohort & Churn Modeling", ROOT / "src" / "analysis_and_churn.py"),
    ("5/5 Validation, scoring and Excel", ROOT / "src" / "advanced.py"),
]


def main() -> None:
    for label, script in STEPS if "--regenerate" in sys.argv else STEPS[1:]:
        print(f"\n>>> {label} ({script.name})")
        subprocess.run([sys.executable, str(script)], check=True)
    print("\nAll pipeline stages completed successfully.")


if __name__ == "__main__":
    main()

