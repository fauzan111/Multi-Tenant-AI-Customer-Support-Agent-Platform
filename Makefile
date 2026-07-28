.PHONY: install test lint run up down demo loadtest

install:
	pip install -r requirements-dev.txt

lint:
	ruff check app workers tests scripts

test:
	pytest tests/unit -q

# Run offline with the local embedder + no LLM key (extractive fallback).
run:
	DATABASE_URL=sqlite+pysqlite:///./dev.sqlite EMBEDDING_PROVIDER=local \
	uvicorn app.main:app --reload

up:
	docker compose up --build

down:
	docker compose down -v

# Seed a demo e-commerce tenant and show the answer + escalate paths.
# Requires the server running (make run, or docker compose up).
demo:
	python scripts/seed_demo.py --base-url http://localhost:8000

# Prove tenant isolation holds under concurrent load (3 tenants, interleaved).
loadtest:
	python scripts/load_test.py --base-url http://localhost:8000 --rounds 30
