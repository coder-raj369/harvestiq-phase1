"""Search our files for farmers' names, phone numbers and villages.

Runs at the end of: make ingest
It searches everything in data/clean/, including the run log, and every file in Git.
The raw data in data/raw/ and data/loaded/ is not searched: it has names, and stays out of Git.
"""
import re
import subprocess
import sys
from pathlib import Path

import pandas as pd

from pipeline.ingest import CLEAN, LOADED, TEST_NAMES

# Words that are in the personal columns but do not point to a person.
# Dewas is a village in the files, and also the name of a mandi.
NOT_PERSONAL = {*TEST_NAMES, "dewas"}


def personal_words(raw):
    """List every name, phone number and village in the raw table."""
    words = set()
    for column in ["PARTY_NAME", "MOBILE", "VILLAGE"]:
        words.update(raw[column].str.strip().str.lower())
    return words - NOT_PERSONAL - {""}


def read_text(path):
    """Read a file as text. Parquet files are turned into text first."""
    if path.suffix == ".parquet":
        return pd.read_parquet(path).to_csv()
    return path.read_text(encoding="utf-8", errors="ignore")


def search(words, paths):
    """Count the personal words in each file. Files with none are left out."""
    pattern = re.compile(r"\b(" + "|".join(re.escape(word) for word in words) + r")\b", re.I)
    counts = {str(path): len(pattern.findall(read_text(path))) for path in paths}
    return {path: count for path, count in counts.items() if count}


def main():
    words = personal_words(pd.read_parquet(LOADED / "raw_table.parquet"))
    in_git = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True, check=True).stdout.splitlines()
    paths = [path for path in [*CLEAN.iterdir(), *map(Path, in_git)] if path.is_file()]

    found = search(words, paths)
    if found:
        # Show the file and the count only, never the name or the number.
        sys.exit("Personal data found: " + ", ".join(f"{p} ({n})" for p, n in found.items()))
    print(f"\nSearched {len(paths)} files for {len(words)} names, phone numbers and villages. "
          "None found.")


if __name__ == "__main__":
    main()
