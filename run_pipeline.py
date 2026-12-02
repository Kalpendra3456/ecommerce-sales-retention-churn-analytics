"""One-command runner for the full end-to-end E-Commerce Analytics pipeline."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
STEPS = [
    ("1/4 Generating raw messy datasets", ROOT / "src" / "generate_data.py"),
    ("2/4 Running ETL, Data Quality Audit & Star Schema", ROOT / "src" / "etl_pipeline.py"),
    ("3/4 Executing SQL Analytics Suite", ROOT / "src" / "run_sql_checks.py"),
    ("4/4 Running EDA, RFM, Cohort & Churn Modeling", ROOT / "src" / "analysis_and_churn.py"),
]


def main() -> None:
    for label, script in STEPS:
        print(f"\n>>> {label} ({script.name})")
        subprocess.run([sys.executable, str(script)], check=True)
    print("\nAll pipeline stages completed successfully.")


if __name__ == "__main__":
    main()

