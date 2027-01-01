PYTHON ?= python3

.PHONY: setup ingest test

setup:
	$(PYTHON) -m venv .venv
	.venv/bin/python -m pip install -r requirements.txt
	mkdir -p data/raw data/clean

ingest:
	.venv/bin/python -m pipeline.ingest > data/clean/run_log.txt
	cat data/clean/run_log.txt
	.venv/bin/python -m pipeline.privacy

test:
	.venv/bin/python -m pytest
