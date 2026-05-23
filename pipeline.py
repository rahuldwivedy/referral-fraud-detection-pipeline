"""
Springer Capital - Referral Program Data Pipeline
==================================================
Loads, cleans, processes, and validates referral data.
Outputs a final report (output/referral_report.csv) with fraud detection flags.
"""

import pandas as pd
import numpy as np
from pathlib import Path
import pytz
from datetime import datetime

# ─────────────────────────────────────────────
# 0. Config
# ─────────────────────────────────────────────
DATA_DIR  = Path(__file__).parent / "data"
OUT_DIR   = Path(__file__).parent / "output"
OUT_DIR.mkdir(exist_ok=True)

# ─────────────────────────────────────────────
# 1. Data Loading
# ─────────────────────────────────────────────
print("── Loading data ──────────────────────────────")

lead_logs             = pd.read_csv(DATA_DIR / "lead_log.csv")
paid_transactions     = pd.read_csv(DATA_DIR / "paid_transactions.csv")
referral_rewards      = pd.read_csv(DATA_DIR / "referral_rewards.csv")
user_logs             = pd.read_csv(DATA_DIR / "user_logs.csv")
user_referral_logs    = pd.read_csv(DATA_DIR / "user_referral_logs.csv")
user_referral_statuses= pd.read_csv(DATA_DIR / "user_referral_statuses.csv")
user_referrals        = pd.read_csv(DATA_DIR / "user_referrals.csv")

print("  All files loaded.")

# ─────────────────────────────────────────────
# 2. Data Cleaning  –  types & nulls
# ─────────────────────────────────────────────
print("── Cleaning data ─────────────────────────────")

# --- timestamp columns ---
ts_cols = {
    "lead_logs":              ["created_at"],
    "paid_transactions":      ["transaction_at"],
    "referral_rewards":       ["created_at"],
    "user_referral_logs":     ["created_at"],
    "user_referral_statuses": ["created_at"],
    "user_referrals":         ["referral_at", "updated_at"],
}

def parse_ts(df, cols):
    for c in cols:
        df[c] = pd.to_datetime(df[c], utc=True)
    return df

lead_logs             = parse_ts(lead_logs,             ts_cols["lead_logs"])
paid_transactions     = parse_ts(paid_transactions,     ts_cols["paid_transactions"])
referral_rewards      = parse_ts(referral_rewards,      ts_cols["referral_rewards"])
user_referral_logs    = parse_ts(user_referral_logs,    ts_cols["user_referral_logs"])
user_referral_statuses= parse_ts(user_referral_statuses,ts_cols["user_referral_statuses"])
user_referrals        = parse_ts(user_referrals,        ts_cols["user_referrals"])

# user_logs membership_expired_date (date only, no tz)
user_logs["membership_expired_date"] = pd.to_datetime(
    user_logs["membership_expired_date"], errors="coerce"
)

# boolean
user_logs["is_deleted"] = user_logs["is_deleted"].astype(bool)
user_referral_logs["is_reward_granted"] = user_referral_logs["is_reward_granted"].astype(bool)

# reward_value: strip " days" and convert to int
referral_rewards["reward_value"] = (
    referral_rewards["reward_value"]
    .astype(str)
    .str.replace(r"\s*days?\s*", "", regex=True)
    .astype(float)
)

# referral_reward_id in user_referrals: nullable int
user_referrals["referral_reward_id"] = pd.to_numeric(
    user_referrals["referral_reward_id"], errors="coerce"
)

print("  Cleaning done.")

# ─────────────────────────────────────────────
# 3. Helper – convert UTC timestamp to local time
# ─────────────────────────────────────────────

def to_local(ts_series: pd.Series, tz_series: pd.Series) -> pd.Series:
    """Convert a UTC-aware Series row-by-row to local time using the tz_series."""
    results = []
    for ts, tz_str in zip(ts_series, tz_series):
        if pd.isna(ts) or pd.isna(tz_str):
            results.append(pd.NaT)
        else:
            try:
                local = ts.tz_convert(tz_str).tz_localize(None)
            except Exception:
                local = ts.tz_localize(None)
            results.append(local)
    return pd.Series(results, index=ts_series.index)

# ─────────────────────────────────────────────
# 4. Data Processing
# ─────────────────────────────────────────────
print("── Processing data ───────────────────────────")

# ── 4a. Deduplicate user_logs (same user_id appears multiple times)
# Keep the row with the latest (most recent) record per user_id
user_logs_dedup = (
    user_logs
    .sort_values("id")
    .drop_duplicates(subset="user_id", keep="last")
    .reset_index(drop=True)
)

# ── 4b. Deduplicate user_referral_logs per user_referral_id
# Keep the last log entry for each referral (latest state)
url_dedup = (
    user_referral_logs
    .sort_values("id")
    .drop_duplicates(subset="user_referral_id", keep="last")
    .reset_index(drop=True)
)

# ── 4c. Build lead lookup  lead_id → source_category
lead_lookup = lead_logs[["lead_id", "source_category"]].drop_duplicates(subset="lead_id")

# ── 4d. Join user_referrals → referral status description
ur = user_referrals.merge(
    user_referral_statuses[["id", "description"]].rename(columns={"id": "user_referral_status_id", "description": "referral_status"}),
    on="user_referral_status_id",
    how="left"
)

# ── 4e. Join → referral rewards (reward_value, reward_type)
ur = ur.merge(
    referral_rewards[["id", "reward_value", "reward_type"]].rename(columns={"id": "referral_reward_id"}),
    on="referral_reward_id",
    how="left"
)

# ── 4f. Join → paid_transactions
ur = ur.merge(
    paid_transactions.rename(columns={"transaction_id": "transaction_id"}),
    on="transaction_id",
    how="left"
)

# ── 4g. Join → referrer info from user_logs
ur = ur.merge(
    user_logs_dedup[["user_id", "name", "phone_number", "homeclub", "timezone_homeclub", "membership_expired_date", "is_deleted"]]
    .rename(columns={
        "user_id":   "referrer_id",
        "name":      "referrer_name",
        "phone_number": "referrer_phone_number",
        "homeclub":  "referrer_homeclub",
        "timezone_homeclub": "referrer_timezone",
        "membership_expired_date": "referrer_membership_expired",
        "is_deleted": "referrer_is_deleted",
    }),
    on="referrer_id",
    how="left"
)

# ── 4h. Join → user_referral_logs (is_reward_granted, reward_granted_at)
ur = ur.merge(
    url_dedup[["user_referral_id", "source_transaction_id", "created_at", "is_reward_granted"]]
    .rename(columns={
        "user_referral_id": "referral_id",
        "created_at": "reward_granted_at",
    }),
    on="referral_id",
    how="left"
)

# ── 4i. source_category for Lead referrals
ur = ur.merge(
    lead_lookup.rename(columns={"lead_id": "referee_id", "source_category": "lead_source_category"}),
    on="referee_id",
    how="left"
)

# Determine referral_source_category
def get_source_category(row):
    src = row["referral_source"]
    if src == "User Sign Up":
        return "Online"
    elif src == "Draft Transaction":
        return "Offline"
    elif src == "Lead":
        return row["lead_source_category"] if pd.notna(row["lead_source_category"]) else None
    return None

ur["referral_source_category"] = ur.apply(get_source_category, axis=1)

# ── 4j. Time adjustment – convert UTC timestamps to local time
# referral_at → use referrer_timezone (homeclub timezone)
# For rows where referrer_timezone is null, fall back to transaction timezone
tz_for_referral = ur["referrer_timezone"].fillna(ur.get("timezone_transaction", pd.Series(["UTC"]*len(ur), index=ur.index)))

ur["referral_at_local"]     = to_local(ur["referral_at"],      tz_for_referral)
ur["updated_at_local"]      = to_local(ur["updated_at"],       tz_for_referral)
ur["transaction_at_local"]  = to_local(ur["transaction_at"],   ur.get("timezone_transaction", pd.Series(["UTC"]*len(ur), index=ur.index)))
ur["reward_granted_at_local"]= to_local(ur["reward_granted_at"], tz_for_referral)

# ── 4k. String: InitCap on string columns (except club/location names)
def initcap_series(s: pd.Series) -> pd.Series:
    return s.where(s.isna(), s.astype(str).str.title())

ur["referral_status"]            = initcap_series(ur["referral_status"])
ur["referral_source"]            = initcap_series(ur["referral_source"])
ur["referral_source_category"]   = initcap_series(ur["referral_source_category"])
ur["transaction_status"]         = initcap_series(ur["transaction_status"])
ur["transaction_type"]           = initcap_series(ur["transaction_type"])
ur["referee_name"]               = initcap_series(ur["referee_name"])
ur["referrer_name"]              = initcap_series(ur["referrer_name"])

# num_reward_days = reward_value (already numeric)
ur["num_reward_days"] = ur["reward_value"]

print("  Processing done.")

# ─────────────────────────────────────────────
# 5. Business Logic – Fraud Detection
# ─────────────────────────────────────────────
print("── Applying business logic ───────────────────")

def is_valid(row) -> bool:
    """
    Returns True if the referral reward is considered VALID per business rules.
    Returns False if any INVALID condition is triggered.
    """
    has_reward       = pd.notna(row["reward_value"]) and row["reward_value"] > 0
    status           = str(row["referral_status"]).strip() if pd.notna(row["referral_status"]) else ""
    berhasil         = status == "Berhasil"
    menunggu_failed  = status in ("Menunggu", "Tidak Berhasil")
    has_txn          = pd.notna(row["transaction_id"])
    txn_paid         = str(row["transaction_status"]).strip().upper() == "PAID"   if has_txn else False
    txn_new          = str(row["transaction_type"]).strip().upper()  == "NEW"     if has_txn else False
    reward_granted   = row["is_reward_granted"] is True or row["is_reward_granted"] == True

    # Referral and transaction timestamps (UTC for comparison)
    referral_at = row["referral_at"]  # UTC-aware
    txn_at      = row["transaction_at"]  # UTC-aware

    txn_after_referral  = (pd.notna(txn_at) and pd.notna(referral_at) and txn_at > referral_at)
    same_month          = (
        pd.notna(txn_at) and pd.notna(referral_at) and
        txn_at.year == referral_at.year and txn_at.month == referral_at.month
    )

    # Referrer membership/account
    membership_expired = row.get("referrer_membership_expired")
    referral_at_naive  = referral_at.tz_localize(None) if referral_at.tzinfo else referral_at
    membership_ok      = (
        pd.notna(membership_expired) and
        membership_expired >= referral_at_naive
    )
    referrer_active = not row.get("referrer_is_deleted", True)

    # ── VALID Condition 1 ──────────────────────────────────
    if (
        has_reward and
        berhasil and
        has_txn and
        txn_paid and
        txn_new and
        txn_after_referral and
        same_month and
        membership_ok and
        referrer_active and
        reward_granted
    ):
        return True

    # ── VALID Condition 2 ──────────────────────────────────
    if menunggu_failed and not has_reward:
        return True

    # ── INVALID Conditions ─────────────────────────────────
    # Invalid C1: reward > 0 but status != Berhasil
    if has_reward and not berhasil:
        return False

    # Invalid C2: reward > 0 but no transaction
    if has_reward and not has_txn:
        return False

    # Invalid C3: no reward, but txn exists, PAID, and after referral
    if not has_reward and has_txn and txn_paid and txn_after_referral:
        return False

    # Invalid C4: status Berhasil but reward is null or 0
    if berhasil and not has_reward:
        return False

    # Invalid C5: transaction occurred BEFORE referral was created
    if has_txn and pd.notna(txn_at) and pd.notna(referral_at) and txn_at <= referral_at:
        return False

    # Default: treat as valid (edge cases that don't match any condition)
    return True

ur["is_business_logic_valid"] = ur.apply(is_valid, axis=1)

print("  Business logic applied.")

# ─────────────────────────────────────────────
# 6. Build Final Report
# ─────────────────────────────────────────────
print("── Building final report ─────────────────────")

# Add a sequential id
ur = ur.reset_index(drop=True)
ur.insert(0, "referral_details_id", ur.index + 101)

# Select and rename output columns per spec
report = ur[[
    "referral_details_id",
    "referral_id",
    "referral_source",
    "referral_source_category",
    "referral_at_local",
    "referrer_id",
    "referrer_name",
    "referrer_phone_number",
    "referrer_homeclub",
    "referee_id",
    "referee_name",
    "referee_phone",
    "referral_status",
    "num_reward_days",
    "transaction_id",
    "transaction_status",
    "transaction_at_local",
    "transaction_location",
    "transaction_type",
    "updated_at_local",
    "reward_granted_at_local",
    "is_business_logic_valid",
]].rename(columns={
    "referral_at_local":      "referral_at",
    "transaction_at_local":   "transaction_at",
    "updated_at_local":       "updated_at",
    "reward_granted_at_local":"reward_granted_at",
})

# Format datetimes
for col in ["referral_at", "transaction_at", "updated_at", "reward_granted_at"]:
    report[col] = report[col].apply(
        lambda x: x.strftime("%Y-%m-%d %H:%M:%S") if pd.notna(x) else None
    )

out_path = OUT_DIR / "referral_report.csv"
report.to_csv(out_path, index=False)

print(f"  Report saved → {out_path}")
print(f"  Total rows: {len(report)}")
print(f"  Valid rows: {report['is_business_logic_valid'].sum()}")
print(f"  Invalid rows: {(~report['is_business_logic_valid']).sum()}")
print("── Done ──────────────────────────────────────")
