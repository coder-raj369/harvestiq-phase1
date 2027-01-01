"""Tests for the search for personal data. Every person here is made up."""
import pandas as pd
import pytest

from pipeline import privacy

RAW = pd.DataFrame({
    "PARTY_NAME": ["Made Up", "TEST"],
    "MOBILE": ["9000000001", ""],
    "VILLAGE": ["Somewhere", "Dewas"],
})


def test_personal_words_leave_out_test_rows_blanks_and_dewas():
    assert privacy.personal_words(RAW) == {"made up", "9000000001", "somewhere"}


@pytest.mark.parametrize("secret", ["MADE UP", "9000000001", "Somewhere"])
def test_search_finds_personal_data(tmp_path, secret):
    log = tmp_path / "log.txt"
    log.write_text(f"Loaded a row from {secret}.")
    table = tmp_path / "table.parquet"
    pd.DataFrame({"party": [secret]}).to_parquet(table)

    found = privacy.search(privacy.personal_words(RAW), [log, table])

    assert found == {str(log): 1, str(table): 1}


def test_search_passes_codes(tmp_path):
    table = tmp_path / "table.parquet"
    pd.DataFrame({"party_code": ["F1", "Unknown"], "buy_point": ["gate", "dewas mandi"]}).to_parquet(table)

    assert privacy.search(privacy.personal_words(RAW), [table]) == {}
