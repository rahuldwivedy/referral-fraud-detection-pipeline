# Springer Capital – Referral Program Data Pipeline

## Overview

This project processes referral program data to:

1. **Profile** all source tables (null counts, distinct values, data types, min/max).
2. **Clean & transform** the raw CSV data (type casting, timestamp localisation, string normalisation).
3. **Apply business logic** to flag each referral reward as valid or potentially fraudulent.
4. **Export** a final report (`output/referral_report.csv`) with 46 rows and an `is_business_logic_valid` column.

---

## Project Structure

```
springer_referral/
├── data/                        # Source CSV files (place your CSVs here)
│   ├── lead_log.csv
│   ├── paid_transactions.csv
│   ├── referral_rewards.csv
│   ├── user_logs.csv
│   ├── user_referral_logs.csv
│   ├── user_referral_statuses.csv
│   └── user_referrals.csv
├── output/                      # Generated reports (created automatically)
│   ├── referral_report.csv
│   └── data_profiling_report.csv
├── docs/
│   └── data_dictionary.xlsx     # Business-friendly data dictionary
├── pipeline.py                  # Main ETL + fraud-detection script
├── profiling.py                 # Data profiling script
├── requirements.txt
├── Dockerfile
└── README.md
```

---

## Option A – Run Locally (Python)

### Prerequisites

- Python 3.9+
- pip

### Setup

```bash
# 1. Clone / download this repository
cd springer_referral

# 2. (Optional) create a virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run data profiling
python profiling.py

# 5. Run the main pipeline
python pipeline.py
```

Reports are written to the `output/` directory.

---

## Option B – Run with Docker

### Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop) installed and running.

### Build the Image

```bash
docker build -t springer-referral .
```

### Run and Export the Report

The command below mounts a local `output/` folder so the CSV reports are saved **outside** the container on your machine.

**macOS / Linux:**
```bash
mkdir -p output
docker run --rm \
  -v "$(pwd)/output:/app/output" \
  springer-referral
```

**Windows (PowerShell):**
```powershell
New-Item -ItemType Directory -Force output
docker run --rm `
  -v "${PWD}/output:/app/output" `
  springer-referral
```

After the container finishes, you will find:

| File | Description |
|---|---|
| `output/referral_report.csv` | Final 46-row fraud-flagged report |
| `output/data_profiling_report.csv` | Column-level profiling of all source tables |

---

## Business Logic Summary

The `is_business_logic_valid` flag is `True` when a referral reward is considered **legitimate** and `False` when a potential fraud or data issue is detected.

### VALID conditions
| # | Condition |
|---|---|
| V1 | Reward > 0 AND status = "Berhasil" AND transaction exists AND status = PAID AND type = NEW AND transaction occurred after referral AND same month AND referrer membership active AND referrer not deleted AND reward granted |
| V2 | Status is "Menunggu" or "Tidak Berhasil" AND no reward assigned |

### INVALID conditions
| # | Condition |
|---|---|
| I1 | Reward > 0 but referral status is not "Berhasil" |
| I2 | Reward > 0 but no transaction linked |
| I3 | No reward but transaction exists, is PAID, and occurred after referral |
| I4 | Status "Berhasil" but reward is null or 0 |
| I5 | Transaction date is before the referral creation date |

---

## Output Columns

See `docs/data_dictionary.xlsx` for full column descriptions intended for business users.

| Column | Type | Description |
|---|---|---|
| referral_details_id | INTEGER | Sequential row identifier |
| referral_id | STRING | Unique referral identifier |
| referral_source | STRING | How the referral was initiated |
| referral_source_category | STRING | Online / Offline |
| referral_at | DATETIME | When the referral was created (local time) |
| referrer_id | STRING | ID of the referring user |
| referrer_name | STRING | Name of the referring user |
| referrer_phone_number | STRING | Phone number of the referrer |
| referrer_homeclub | STRING | Home club of the referrer |
| referee_id | STRING | ID of the referred user |
| referee_name | STRING | Name of the referred user |
| referee_phone | STRING | Phone number of the referred user |
| referral_status | STRING | Berhasil / Menunggu / Tidak Berhasil |
| num_reward_days | FLOAT | Number of reward days offered |
| transaction_id | STRING | Linked transaction ID |
| transaction_status | STRING | PAID / etc. |
| transaction_at | DATETIME | Transaction timestamp (local time) |
| transaction_location | STRING | Location of the transaction |
| transaction_type | STRING | NEW / RENEWAL |
| updated_at | DATETIME | Last update to the referral (local time) |
| reward_granted_at | DATETIME | When the reward was granted (local time) |
| is_business_logic_valid | BOOLEAN | TRUE = legitimate, FALSE = potential fraud |

---

## Notes

- All timestamps in source files are **UTC**. The pipeline converts them to the relevant local timezone before output.
- `homeclub` and `transaction_location` values are **not** title-cased (kept as-is per business requirement).
- No credentials are embedded in the code. If you plan to load data from cloud storage (S3, GCS, etc.), set the appropriate environment variables (`AWS_ACCESS_KEY_ID`, `GOOGLE_APPLICATION_CREDENTIALS`, etc.) and pass them to Docker via `--env-file`.
