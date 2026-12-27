PYTHON ?= python3

.PHONY: setup test

setup:
	$(PYTHON) -m venv .venv
	.venv/bin/python -m pip install -r requirements.txt
	mkdir -p data/raw data/clean

test:
	.venv/bin/python -m pytest
