# StepFlow

AI-enhanced analysis of flat foot biomechanical data. Capstone Project Part 2, Sunway University (BSc (Hons) Computer Science).

StepFlow is a web application built with Streamlit. A participant uploads their walking-pressure CSV files and gets a screening estimate (Normal, Unilateral flat foot or Bilateral flat foot) with a plain-language explanation. An administrator can explore the cohort, upload and validate new recordings, view reports, manage users and check the model results.

This is a research screening tool. It is not a medical diagnosis.

## Folder structure

| Path | Purpose |
|---|---|
| `main.py` | Starts the app and shows the pages for the signed-in role |
| `config.py` | File paths, thresholds, colours and fixed texts |
| `backend/db.py` | SQLite database (`stepflow.db`), tables and loading |
| `backend/auth.py` | Sign-up, login, lockout, password reset, staff code |
| `backend/extractor.py` | Reads the raw CSV files and extracts the pressure features |
| `backend/ingest.py` | Validates an uploaded set of files and saves the record |
| `backend/model.py` | Feature tables, the four classifiers and nested cross-validation |
| `backend/train.py` | Trains and evaluates the models and saves `models/final_model.joblib` |
| `backend/analysis.py`, `backend/data.py`, `backend/recordings.py`, `backend/mailer.py` | Calculations, cached data access, saved results, reset-code email |
| `ui/` | Streamlit pages and components (login, participant, admin, styling) |
| `participants.csv`, `labels.csv`, `timelines.csv` | Cohort data (52 participants) used to fill the database on first start |
| `models/final_model.joblib` | Final Random Forest used for uploaded recordings |

## Run it

Requires Python 3.12 or later.

```bash
python -m pip install -r requirements.txt
python -m streamlit run main.py
```

Open the address that Streamlit prints (usually http://localhost:8501).

1. Click **Create An Account**. Leave the staff code empty for a participant account.
2. To create an administrator, enter the staff code `STEPFLOW-STAFF` when signing up (change it with the `STEPFLOW_STAFF_CODE` environment variable).
3. Participants upload their three CSV files (left walk, right walk, standing scan) on **My Result**.

Password-reset emails need an email (SMTP) account. Without one, the reset code is shown on screen.

## Retrain the models

```bash
python -m backend.train
```

This runs nested cross-validation (5 folds x 5 repeats) for four classifiers on two feature sets, stores the results in the `evaluations` table and saves the final model.

## Data

Arch Index labels come from the data collection and processing done with Fair. Each participant has an anonymous number. Please keep this repository private, because the data come from a study with ethics approval 2026/REC/FET-SEC 0015.
