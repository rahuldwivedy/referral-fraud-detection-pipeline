"""
Springer Capital – Data Profiling Script
=========================================
Generates a profiling report for all source tables.
Outputs: output/data_profiling_report.csv
"""

import pandas as pd
import numpy as np
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
OUT_DIR  = Path(__file__).parent / "output"
OUT_DIR.mkdir(exist_ok=True)

FILES = {
    "lead_logs":              "lead_log.csv",
    "paid_transactions":      "paid_transactions.csv",
    "referral_rewards":       "referral_rewards.csv",
    "user_logs":              "user_logs.csv",
    "user_referral_logs":     "user_referral_logs.csv",
    "user_referral_statuses": "user_referral_statuses.csv",
    "user_referrals":         "user_referrals.csv",
}

records = []

for table_name, filename in FILES.items():
    df = pd.read_csv(DATA_DIR / filename)
    total_rows = len(df)
    print(f"\n── {table_name} ({total_rows} rows) ─────────────────")

    for col in df.columns:
        series = df[col]
        null_count      = int(series.isna().sum())
        null_pct        = round(null_count / total_rows * 100, 2) if total_rows else 0
        distinct_count  = int(series.nunique(dropna=True))
        data_type       = str(series.dtype)

        # Min / Max (only for non-all-null columns)
        try:
            min_val = str(series.dropna().min()) if null_count < total_rows else "N/A"
            max_val = str(series.dropna().max()) if null_count < total_rows else "N/A"
        except Exception:
            min_val = max_val = "N/A"

        # Most common value
        try:
            most_common = str(series.value_counts().idxmax()) if null_count < total_rows else "N/A"
            most_common_freq = int(series.value_counts().max()) if null_count < total_rows else 0
        except Exception:
            most_common, most_common_freq = "N/A", 0

        record = {
            "table_name":        table_name,
            "column_name":       col,
            "data_type":         data_type,
            "total_rows":        total_rows,
            "null_count":        null_count,
            "null_pct":          null_pct,
            "populated_pct":     round(100 - null_pct, 2),
            "distinct_count":    distinct_count,
            "min_value":         min_val,
            "max_value":         max_val,
            "most_common_value": most_common,
            "most_common_freq":  most_common_freq,
        }
        records.append(record)

        print(
            f"  {col:35s} | nulls={null_count:3d} ({null_pct:5.1f}%) | "
            f"distinct={distinct_count:5d} | dtype={data_type}"
        )

profile_df = pd.DataFrame(records)
out_path = OUT_DIR / "data_profiling_report.csv"
profile_df.to_csv(out_path, index=False)
print(f"\n✓ Profiling report saved → {out_path}")
