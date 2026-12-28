PYTHON ?= python3

.PHONY: setup ingest test

setup:
	$(PYTHON) -m venv .venv
	.venv/bin/python -m pip install -r requirements.txt
	mkdir -p data/raw data/clean

ingest:
	.venv/bin/python -m pipeline.ingest

test:
	.venv/bin/python -m pytest
