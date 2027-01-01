"""Load the monthly files and account for every row.

Run with: make ingest
Reads data/raw/*.csv, and writes to data/loaded/ and data/clean/.
The raw files are never changed.
"""
import hashlib
import sys
from pathlib import Path

import pandas as pd
import pandera.pandas as pa

RAW = Path("data/raw")
LOADED = Path("data/loaded")
CLEAN = Path("data/clean")
MONTHS = 12

DATE_FORMATS = ["%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y", "%d-%b-%y"]
TEST_NAMES = ["test", "demo", "test entry"]

TYPES = {
    "PUR": "purchase", "Purchase": "purchase", "Kharidi": "purchase",
    "Meal Sale": "meal sale", "Oil Sale": "oil sale",
    "Sale": "sale, product not stated",
}
VARIETIES = {
    "Yellow": "yellow", "Soybean Yellow": "yellow", "Soyabean": "yellow",
    "SOYA": "yellow", "JS-9560": "yellow",
    "Black": "black", "Kali soya": "black",
}
MARKETS = {
    "Plant gate": "gate", "Indore mandi": "indore mandi", "Dewas mandi": "dewas mandi",
    "": "not recorded",
    # These four are only used on sales.
    "Own plant": "own plant", "Indore": "indore", "Direct": "direct", "Export": "export",
}
GRADES = ["A", "B", "FAQ", "Good", "Below FAQ", "Damaged", "Kachra"]
QUINTALS = {"Qtl": 1, "Bag": 0.6, "Kg": 0.01}  # a bag is 60 kg, a quintal is 100 kg
WET_MOISTURE = 14
HIGH_FOREIGN_MATTER = 3


class CheckFailed(Exception):
    """A check found a problem, so the run stops."""


def text(pattern):
    return pa.Column(str, pa.Check.str_matches(pattern))


NUMBER = r"^\d+(\.\d+)?$"

# What each column may look like in the files.
RAW_CHECKS = pa.DataFrameSchema({
    "TXN_NO": text(r"^[A-Z]{2}\d{5}$"),
    "TXN_DATE": text(r"\d"),
    "TYPE": pa.Column(str, pa.Check.isin(TYPES)),
    "PARTY_CODE": text(r"^([A-Z]\d+)?$"),
    "PARTY_NAME": text(r"\S"),
    "MOBILE": text(r"^(\d{10})?$"),
    "VILLAGE": pa.Column(str),
    "VARIETY": pa.Column(str, pa.Check.isin(VARIETIES)),
    "GRADE": pa.Column(str, pa.Check.isin(GRADES)),
    "QTY": text(NUMBER),
    "UNIT": pa.Column(str, pa.Check.isin(QUINTALS)),
    "RATE": text(NUMBER),
    "AMOUNT": text(NUMBER),
    "MARKET": pa.Column(str, pa.Check.isin(MARKETS)),
    "PAY_DATE": pa.Column(str),
    "REMARKS": pa.Column(str),
    "MOISTURE": text(r"^(\d+(\.\d+)?%?|wet)?$"),
    "FOREIGN_MATTER": text(r"^(\d+(\.\d+)?%?|high)?$"),
    "file": pa.Column(str),
    "line": pa.Column(int),
}, strict=True)

# What the loaded rows must look like after the corrections.
CLEAN_CHECKS = pa.DataFrameSchema({
    "txn_no": pa.Column(str, unique=True),
    "party_code": text(r"^([A-Z]\d+|Unknown)$"),
    "quintals": pa.Column(float, pa.Check.gt(0)),
    "rate_per_quintal": pa.Column(float, pa.Check.in_range(2000, 10000)),
    "moisture": pa.Column(float, pa.Check.in_range(0, 30), nullable=True),
    "foreign_matter": pa.Column(float, pa.Check.in_range(0, 30), nullable=True),
})


def run_checks(schema, rows):
    try:
        schema.validate(rows, lazy=True)
    except pa.errors.SchemaErrors as error:
        # Name the column and the check only. The value could be a name or a phone number.
        failed = error.failure_cases[["column", "check"]].drop_duplicates()
        problems = "; ".join(f"{c}: {k}" for c, k in failed.itertuples(index=False))
        raise CheckFailed(f"Check failed. {problems}") from None


def read_files(folder):
    """Read every file as text, and remember the file and line of each row."""
    parts = []
    for path in sorted(Path(folder).glob("*.csv")):
        part = pd.read_csv(path, dtype=str, keep_default_na=False)
        part["file"] = path.name
        part["line"] = range(2, len(part) + 2)  # line 1 is the heading
        parts.append(part)
    if not parts:
        raise CheckFailed(f"No CSV files found in {folder}")
    return pd.concat(parts, ignore_index=True)


def set_aside_reason(raw):
    """Say why a row is set aside. Blank means the row is loaded."""
    client_columns = [c for c in raw.columns if c not in ("file", "line")]
    reason = pd.Series("", index=raw.index)
    reason[raw["PARTY_NAME"].str.strip().str.lower().isin(TEST_NAMES)] = "test row"
    reason[raw.duplicated(client_columns)] = "exact copy of an earlier row"
    return reason


def read_dates(column):
    """Try each known format. Stop if a date fits none of them."""
    dates = pd.Series(pd.NaT, index=column.index, dtype="datetime64[ns]")
    for date_format in DATE_FORMATS:
        dates = dates.fillna(pd.to_datetime(column, format=date_format, errors="coerce"))
    if (dates.isna() & (column != "")).any():
        raise CheckFailed(f"Check failed. {column.name}: unknown date format")
    return dates


def find_party_codes(raw):
    """Fill a blank code when the phone number belongs to exactly one known code."""
    known = raw[(raw["PARTY_CODE"] != "") & (raw["MOBILE"] != "")]
    codes = known.groupby("MOBILE")["PARTY_CODE"].agg(["first", "nunique"])
    codes = codes.loc[codes["nunique"] == 1, "first"]
    found = raw["MOBILE"].map(codes).fillna("Unknown")
    return raw["PARTY_CODE"].where(raw["PARTY_CODE"] != "", found)


def clean_rows(raw):
    """Apply the agreed corrections. Names, phones and villages are left behind here."""
    rate = raw["RATE"].astype(float)
    per_kg = rate < 100
    wet = raw["MOISTURE"] == "wet"
    high = raw["FOREIGN_MATTER"] == "high"

    clean = pd.DataFrame({
        "txn_no": raw["TXN_NO"],
        "txn_date": read_dates(raw["TXN_DATE"]),
        "type": raw["TYPE"].map(TYPES),
        "party_code": find_party_codes(raw),
        "variety": raw["VARIETY"].map(VARIETIES),
        "grade": raw["GRADE"],
        "quintals": raw["QTY"].astype(float) * raw["UNIT"].map(QUINTALS),
        "rate_per_quintal": rate.where(~per_kg, rate * 100).round(2),
        "amount": raw["AMOUNT"].astype(float),
        "buy_point": raw["MARKET"].map(MARKETS),
        "pay_date": read_dates(raw["PAY_DATE"]),
        "moisture": pd.to_numeric(
            raw["MOISTURE"].str.rstrip("%").replace("wet", str(WET_MOISTURE))).astype(float),
        "foreign_matter": pd.to_numeric(
            raw["FOREIGN_MATTER"].str.rstrip("%").replace("high", str(HIGH_FOREIGN_MATTER))).astype(float),
        "wet_flag": wet,
        "high_flag": high,
        "file": raw["file"],
        "line": raw["line"],
    })
    expected = clean["quintals"] * clean["rate_per_quintal"]
    clean["amount_mismatch"] = (clean["amount"] / expected - 1).abs() > 0.01

    corrections = pd.DataFrame({
        "bags to quintals": raw["UNIT"] == "Bag",
        "kg to quintals": raw["UNIT"] == "Kg",
        "rate per kg to per quintal": per_kg,
        "wet counted as 14": wet,
        "high counted as 3": high,
    })
    return clean, corrections


def check_months(clean):
    """The date of each row must be in the month in its file name, such as 2026_01."""
    months = clean["file"].str.extract(r"(\d{4}_\d{2})\.csv$")[0]
    if (clean["txn_date"].dt.strftime("%Y_%m") != months).any():
        raise CheckFailed("Check failed. TXN_DATE: a date is outside the month of its file")


def process(raw):
    """Check the rows, set some aside, and correct the rest."""
    run_checks(RAW_CHECKS, raw)

    reason = set_aside_reason(raw)
    clean, corrections = clean_rows(raw[reason == ""])
    run_checks(CLEAN_CHECKS, clean)
    check_months(clean)

    # One line in the audit for every row we received.
    audit = raw[["file", "line"]].copy()
    audit["outcome"] = "set aside"
    audit["reason"] = reason
    names = corrections.apply(lambda row: ", ".join(corrections.columns[row]), axis=1)
    audit.loc[names.index, "reason"] = names
    audit.loc[names.index, "outcome"] = names.map(
        lambda name: "loaded with a correction" if name else "loaded as it is")

    return clean, corrections, audit


def checksums(folder):
    """A fingerprint of each file. If one character changes, the fingerprint changes."""
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(Path(folder).glob("*.csv"))}


def count_lines(path):
    """Count the rows in a file without pandas. The heading is not a row."""
    with open(path, encoding="utf-8") as file:
        return sum(1 for line in file if line.strip()) - 1


def make_load_log(folder, raw, audit):
    """One line for each file: rows in the file, in the raw table, and what became of them."""
    log = pd.crosstab(audit["file"], audit["outcome"]).reindex(
        columns=["loaded as it is", "loaded with a correction", "set aside"], fill_value=0)
    log.insert(0, "rows in file", [count_lines(Path(folder) / name) for name in log.index])
    log.insert(1, "rows in raw table", raw.groupby("file").size())
    log["difference"] = log["rows in file"] - (
        log["loaded as it is"] + log["loaded with a correction"] + log["set aside"])
    return log


def check_load_log(log, before, after):
    """Stop if a row is missing or a raw file changed."""
    if (log["difference"] != 0).any() or (log["rows in file"] != log["rows in raw table"]).any():
        raise CheckFailed("The row counts do not match:\n" + log.to_string())
    if before != after:
        raise CheckFailed("A raw file changed while it was being loaded")


def main():
    before = checksums(RAW)
    if len(before) != MONTHS:
        raise CheckFailed(f"Expected {MONTHS} files in {RAW}, found {len(before)}")

    raw = read_files(RAW)
    clean, corrections, audit = process(raw)
    log = make_load_log(RAW, raw, audit)
    after = checksums(RAW)
    check_load_log(log, before, after)

    LOADED.mkdir(parents=True, exist_ok=True)
    CLEAN.mkdir(parents=True, exist_ok=True)
    raw.to_parquet(LOADED / "raw_table.parquet", index=False)  # has names and phones: never share
    clean.to_parquet(CLEAN / "transactions.parquet", index=False)
    audit.to_parquet(CLEAN / "row_audit.parquet", index=False)
    log.assign(checksum_before=pd.Series(before), checksum_after=pd.Series(after)).to_csv(
        CLEAN / "load_log.csv")

    log.loc["Total"] = log.sum()
    print(log.to_string())
    print("\nSet aside:")
    print(audit.loc[audit["outcome"] == "set aside", "reason"].value_counts().to_string())
    print("\nCorrections (a row can have more than one):")
    print(corrections.sum().to_string())
    print("\nEvery row is accounted for, and the raw files are unchanged.")


if __name__ == "__main__":
    try:
        main()
    except CheckFailed as problem:
        sys.exit(str(problem))
