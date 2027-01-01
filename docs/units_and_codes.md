# Units and party codes

## One unit: the quintal

The client works in quintals. 1 quintal is 100 kg. The clean table has one quantity column, `quintals`, and one rate column, `rate_per_quintal`.

| Unit in the files | What we do with the quantity | Why |
|---|---|---|
| `Qtl` | Keep it | It is already in quintals |
| `Bag` | Multiply by 0.6 | A bag is 60 kg |
| `Kg` | Divide by 100 | A quintal is 100 kg |

A rate below 100 is a rate per kg, so we multiply it by 100. Any other unit stops the run.

The rule is in `pipeline/ingest.py`: `QUINTALS` has the three units, and `clean_rows` uses them. Every converted row is marked in `row_audit.parquet`.

## Codes instead of names

The clean table has `party_code`, such as `F1001`. Names, phone numbers, villages and remarks are left out.

When the code is blank in the files:

1. If the row has a phone number that belongs to exactly one known code, we use that code.
2. If not, the code is `Unknown`. We do not guess from the name, because different farmers can have the same name.

Every code must be a letter with a number, or `Unknown`. Anything else stops the run.

## The search for personal data

`make ingest` ends with a search (`pipeline/privacy.py`). It takes every name, phone number and village from the raw data and looks for them in:

- every file in `data/clean/`, including the run log
- every file in this repository

If it finds one, the run fails. It shows the file and the count, never the name or the number. The raw data itself is not searched. It stays on your computer and never goes into Git.
