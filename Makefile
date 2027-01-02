.DEFAULT_GOAL := help

.PHONY: help venv install hooks lint lint-fix format test digest sync-ibkr sync-portfolio precommit ci clean

DIGEST_HOURS ?= 24

help:
	@echo "Targets:"
	@echo "  make venv        - Create .venv using uv"
	@echo "  make install     - Install dev deps into .venv"
	@echo "  make hooks       - Install pre-commit git hooks"
	@echo "  make lint        - Run ruff checks"
	@echo "  make lint-fix    - Run ruff with auto-fix"
	@echo "  make format      - Run black formatter"
	@echo "  make test        - Run pytest"
	@echo "  make digest      - Run one-off daily digest locally"
	@echo "                     Usage: make digest DIGEST_HOURS=24"
	@echo "  make sync-portfolio - Sync portfolio from all configured brokers"
	@echo "  make sync-ibkr   - Sync portfolio positions from IBKR Flex only"
	@echo "  make precommit   - Run all pre-commit hooks"
	@echo "  make ci          - Lint + test"
	@echo "  make clean       - Remove local build artifacts"

venv:
	uv venv

install: venv
	uv pip install -e ".[dev]"

hooks: install
	uv run pre-commit install

lint: install
	uv run ruff check .

lint-fix: install
	uv run ruff check --fix .

format: install
	uv run black .

test: install
	uv run pytest

digest: install
	./scripts/run_daily_digest.sh "$(DIGEST_HOURS)"

sync-ibkr: install
	./scripts/run_ibkr_sync.sh

sync-portfolio: install
	./scripts/run_portfolio_sync.sh

precommit: install
	uv run pre-commit run --all-files

ci: lint test

clean:
	rm -rf .pytest_cache .ruff_cache build dist *.egg-info
