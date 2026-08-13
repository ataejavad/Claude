.DEFAULT_GOAL := help
PY := .venv/bin

.PHONY: help install fmt lint test test-db check run migrate revision up down reset

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

install: ## Create the venv and install dependencies
	uv venv
	uv pip install -e ".[dev]"

fmt: ## Format the code
	$(PY)/ruff format .
	$(PY)/ruff check --fix .

lint: ## Lint and type-check
	$(PY)/ruff check .
	$(PY)/ruff format --check .
	$(PY)/mypy

test: ## Run the test suite
	$(PY)/pytest

test-db: ## Run the suite including the tests that need PostgreSQL
	GOS_TEST_DATABASE_URL=postgresql+asyncpg://gos:gos@localhost:5432/gos $(PY)/pytest

check: lint test ## Everything CI runs

run: ## Start the API with reload
	$(PY)/uvicorn gos.main:app --reload --port 8000

migrate: ## Apply migrations
	$(PY)/alembic upgrade head

revision: ## Autogenerate a migration: make revision m="add users table"
	$(PY)/alembic revision --autogenerate -m "$(m)"

up: ## Start the local infrastructure
	docker compose up -d

down: ## Stop the local infrastructure
	docker compose down

reset: ## Drop the local database and re-migrate — destroys local data
	docker compose down -v
	docker compose up -d postgres
	@until docker compose exec -T postgres pg_isready -U gos -d gos >/dev/null 2>&1; do sleep 1; done
	$(PY)/alembic upgrade head
