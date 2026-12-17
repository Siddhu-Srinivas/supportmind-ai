.PHONY: install seed run test lint eval clean

PYTHON := .venv/Scripts/python.exe
ifeq ($(OS),)
	PYTHON := .venv/bin/python
endif

install:
	$(PYTHON) -m pip install -e ".[dev]"

smoke:
	$(PYTHON) scripts/smoke_test_hindsight.py

seed:
	$(PYTHON) scripts/generate_seed.py
	$(PYTHON) scripts/seed.py

run:
	$(PYTHON) -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload

test:
	$(PYTHON) -m pytest -v

lint:
	$(PYTHON) -m ruff check .

eval:
	$(PYTHON) scripts/eval.py

clean:
	rm -rf .pytest_cache .ruff_cache __pycache__
