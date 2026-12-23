"""Checks that the tools work and that no data file is in Git."""
import subprocess
import sys

import duckdb
import pandas as pd
import pandera.pandas as pa
import pytest

DATA_FILES = (".csv", ".xls", ".xlsx", ".zip", ".parquet", ".duckdb")


def test_python_is_3_11_or_newer():
    assert sys.version_info >= (3, 11)


def test_duckdb_reads_a_parquet_file(tmp_path):
    file = tmp_path / "sample.parquet"
    pd.DataFrame({"qty": [10, 20]}).to_parquet(file)

    rows = duckdb.sql(f"SELECT SUM(qty) FROM '{file}'").fetchall()

    assert rows == [(30,)]


def test_pandera_stops_a_bad_value():
    schema = pa.DataFrameSchema({"qty": pa.Column(int, pa.Check.gt(0))})

    schema.validate(pd.DataFrame({"qty": [10]}))
    with pytest.raises(pa.errors.SchemaError):
        schema.validate(pd.DataFrame({"qty": [-5]}))


def test_no_data_files_in_git():
    files = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True, check=True
    ).stdout.splitlines()

    assert [f for f in files if f.lower().endswith(DATA_FILES)] == []
