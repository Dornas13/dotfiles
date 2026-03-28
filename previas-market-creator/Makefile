.PHONY: install install-dev generate submit inspect test lint

install:
	pip install -e .
	playwright install chromium --with-deps

install-dev:
	pip install -e ".[dev]"
	playwright install chromium --with-deps

generate:
	python -m src.main_generate

submit:
	python -m src.main_submit

inspect:
	python scripts/inspect_form.py

test:
	pytest tests/ -v

lint:
	ruff check src/ tests/
	ruff format --check src/ tests/
