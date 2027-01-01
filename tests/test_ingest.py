"""Tests for the loader. Every row here is made up."""
import pandas as pd
import pytest

from pipeline import ingest as loader

GOOD_ROW = {
    "TXN_NO": "AB10001", "TXN_DATE": "2026-01-05", "TYPE": "PUR", "PARTY_CODE": "F1",
    "PARTY_NAME": "Made Up", "MOBILE": "9000000001", "VILLAGE": "Somewhere",
    "VARIETY": "Yellow", "GRADE": "FAQ", "QTY": "10", "UNIT": "Qtl", "RATE": "4000",
    "AMOUNT": "40000", "MARKET": "Plant gate", "PAY_DATE": "2026-01-07", "REMARKS": "",
    "MOISTURE": "10", "FOREIGN_MATTER": "2",
}


def load(tmp_path, *changes, name="sample_2026_01.csv"):
    """Write one row per set of changes, then load the file."""
    rows = [{**GOOD_ROW, "TXN_NO": f"AB{10001 + i}", **c} for i, c in enumerate(changes)]
    pd.DataFrame(rows).to_csv(tmp_path / name, index=False)
    return loader.process(loader.read_files(tmp_path))


def test_good_row_is_loaded_as_it_is(tmp_path):
    clean, _, audit = load(tmp_path, {})

    assert audit["outcome"].tolist() == ["loaded as it is"]
    assert clean.loc[0, "quintals"] == 10
    assert clean.loc[0, "buy_point"] == "gate"


def test_copies_and_test_rows_are_set_aside(tmp_path):
    clean, _, audit = load(
        tmp_path, {}, {"TXN_NO": "AB10001"}, {"TXN_NO": "AB10001", "PARTY_NAME": "TEST"})

    assert audit["reason"].tolist() == ["", "exact copy of an earlier row", "test row"]
    assert audit["line"].tolist() == [2, 3, 4]
    assert len(clean) == 1


@pytest.mark.parametrize("qty, unit, quintals", [("50", "Bag", 30), ("9000", "Kg", 90)])
def test_units_become_quintals(tmp_path, qty, unit, quintals):
    clean, _, audit = load(tmp_path, {"QTY": qty, "UNIT": unit})

    assert clean.loc[0, "quintals"] == pytest.approx(quintals)
    assert audit.loc[0, "outcome"] == "loaded with a correction"


def test_rate_under_100_is_per_kg(tmp_path):
    clean, _, _ = load(tmp_path, {"RATE": "39.58"}, {"RATE": "4000"})

    assert clean["rate_per_quintal"].tolist() == [3958, 4000]


def test_wet_high_percent_and_blank(tmp_path):
    clean, _, _ = load(
        tmp_path,
        {"MOISTURE": "wet", "FOREIGN_MATTER": "high"},
        {"MOISTURE": "13%", "FOREIGN_MATTER": ""})

    assert clean["moisture"].tolist() == [14, 13]
    assert clean["wet_flag"].tolist() == [True, False]
    assert clean.loc[0, "foreign_matter"] == 3
    assert clean.loc[0, "high_flag"]
    assert pd.isna(clean.loc[1, "foreign_matter"])


@pytest.mark.parametrize("date", ["2026-01-05", "05-01-2026", "05/01/26", "5-Jan-26"])
def test_all_date_formats_are_read_day_first(tmp_path, date):
    clean, _, _ = load(tmp_path, {"TXN_DATE": date})

    assert clean.loc[0, "txn_date"] == pd.Timestamp(2026, 1, 5)


def test_blank_code_is_found_by_phone_or_marked_unknown(tmp_path):
    clean, _, _ = load(
        tmp_path, {}, {"PARTY_CODE": ""}, {"PARTY_CODE": "", "MOBILE": ""})

    assert clean["party_code"].tolist() == ["F1", "F1", "Unknown"]


def test_amount_that_does_not_match_is_flagged(tmp_path):
    clean, _, _ = load(tmp_path, {}, {"AMOUNT": "4000"})

    assert clean["amount_mismatch"].tolist() == [False, True]


@pytest.mark.parametrize("bad", [
    {"TXN_NO": "10001"}, {"TYPE": "Gift"}, {"PARTY_CODE": "??"}, {"PARTY_NAME": ""},
    {"VARIETY": "Green"}, {"GRADE": "Z"}, {"QTY": "-5"}, {"QTY": "0"}, {"UNIT": "Truck"},
    {"RATE": "abc"}, {"RATE": "400"}, {"AMOUNT": ""}, {"MARKET": "Moon"},
    {"MOISTURE": "damp"}, {"MOISTURE": "90"}, {"FOREIGN_MATTER": "low"},
    {"TXN_DATE": "2026.01.05"}, {"TXN_DATE": "2026-02-05"}, {"PAY_DATE": "soon"},
])
def test_unexpected_value_stops_the_run(tmp_path, bad):
    with pytest.raises(loader.CheckFailed):
        load(tmp_path, bad)


def test_repeated_transaction_number_stops_the_run(tmp_path):
    with pytest.raises(loader.CheckFailed, match="txn_no"):
        load(tmp_path, {}, {"TXN_NO": "AB10001", "QTY": "20"})


def test_error_message_does_not_show_a_phone_number(tmp_path):
    with pytest.raises(loader.CheckFailed) as error:
        load(tmp_path, {"MOBILE": "90000000019"})

    assert "MOBILE" in str(error.value)
    assert "9000000001" not in str(error.value)


def test_no_personal_data_in_the_results(tmp_path):
    clean, _, audit = load(tmp_path, {})

    for table in (clean, audit):
        shown = table.to_csv()
        for secret in ("Made Up", "9000000001", "Somewhere"):
            assert secret not in shown


def test_load_log_shows_every_row(tmp_path):
    _, _, audit = load(tmp_path, {}, {"QTY": "5", "UNIT": "Bag"}, {"PARTY_NAME": "Demo"})

    log = loader.make_load_log(tmp_path, loader.read_files(tmp_path), audit)

    assert log.iloc[0].to_dict() == {
        "rows in file": 3, "rows in raw table": 3, "loaded as it is": 1,
        "loaded with a correction": 1, "set aside": 1, "difference": 0}


def test_run_stops_when_a_row_is_lost(tmp_path):
    _, _, audit = load(tmp_path, {}, {})
    raw = loader.read_files(tmp_path)
    log = loader.make_load_log(tmp_path, raw, audit.iloc[:1])

    with pytest.raises(loader.CheckFailed, match="counts do not match"):
        loader.check_load_log(log, {}, {})


def test_run_stops_when_a_raw_file_changes(tmp_path):
    _, _, audit = load(tmp_path, {})
    log = loader.make_load_log(tmp_path, loader.read_files(tmp_path), audit)
    before = loader.checksums(tmp_path)
    loader.check_load_log(log, before, loader.checksums(tmp_path))

    with open(tmp_path / "sample_2026_01.csv", "a") as file:
        file.write(" ")

    with pytest.raises(loader.CheckFailed, match="changed"):
        loader.check_load_log(log, before, loader.checksums(tmp_path))
