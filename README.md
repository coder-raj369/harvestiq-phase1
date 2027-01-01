# HarvestIQ Phase 1

Data foundation and market analytics: load a year of purchase files, check every row, compare with public market prices, and show the result in a dashboard.

## Set up (Python 3.11 or newer)

Mac or Linux:

```bash
git clone https://github.com/coder-raj369/harvestiq-phase1.git
cd harvestiq-phase1
make setup
make test
```

Windows (PowerShell), after cloning:

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pytest
```

## Load the files

Put the twelve monthly CSV files in `data/raw/`, then run:

```bash
make ingest
```

It checks every column, applies the agreed corrections, and prints how many rows were loaded or set aside for each file. If a check fails, the run stops and says which column. It also confirms that the raw files did not change.

The results go to `data/clean/`:

| File | What it holds |
|---|---|
| `transactions.parquet` | The loaded rows, with codes only (no names, phones or villages) |
| `row_audit.parquet` | What happened to every row, and why |
| `load_log.csv` | The row counts and checksums of each file |
| `run_log.txt` | What the run printed |

At the end, the run searches the results and the repository for names, phone numbers and villages. The rules are in [docs/units_and_codes.md](docs/units_and_codes.md).

The rows as received are kept in `data/loaded/raw_table.parquet`. That file has names and phone numbers, so it stays on your computer, like everything in `data/`.

## Folders

| Folder | What goes in it |
|---|---|
| `pipeline/` | Loading and checking the files |
| `sql/` | SQL that builds the clean tables |
| `metrics/` | Each measure, defined once |
| `notebooks/` | Exploration only |
| `dashboard/` | Streamlit app |
| `tests/` | Automatic tests |
| `data/raw/`, `data/clean/` | Data on your own computer only, never in Git |

## Team rules

1. Never commit straight to `main`. Make a branch for each task, for example `task/load-files`.
2. Open a pull request and ask one teammate to review it before merging.
3. Commit your own work from your own GitHub account.
4. Never commit data files, names, phone numbers, passwords or keys. Clear notebook outputs first.
