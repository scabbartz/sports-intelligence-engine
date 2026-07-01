# SIE Backend Makefile
# Python 3.11 venv lives on Linux-native filesystem for I/O speed
VENV = /home/scab/sie-venv311
PIP  = $(VENV)/bin/pip
PY   = $(VENV)/bin/python
ALEM = $(VENV)/bin/alembic
UVI  = $(VENV)/bin/uvicorn
CEL  = $(VENV)/bin/celery

.PHONY: install test run db-up db-down db-migrate db-seed lint celery

install:
	cd backend && $(PIP) install -e ".[dev]"
	# Verify freemocap imports
	$(PY) -c "import freemocap; print('freemocap', freemocap.__version__)"

db-up:
	docker compose -f infrastructure/docker-compose.yml up -d

db-down:
	docker compose -f infrastructure/docker-compose.yml down

db-migrate:
	cd backend && $(ALEM) upgrade head

db-seed:
	cd backend && $(PY) -c "import asyncio; from app.db.session import async_session_factory; from alembic.seeds.seed_registry_data import seed_all_from_factory; asyncio.run(seed_all_from_factory(async_session_factory))"

run:
	cd backend && $(UVI) app.main:app --reload --host 0.0.0.0 --port 8000

test:
	cd backend && $(PY) -m pytest -v

lint:
	cd backend && $(PY) -m ruff check app/

celery:
	cd backend && $(CEL) -A app.celery_app worker --loglevel=info

verify:
	$(PY) -c "import numpy; print('numpy', numpy.__version__)"
	$(PY) -c "import cv2; print('opencv', cv2.__version__)"
	$(PY) -c "import mediapipe; print('mediapipe', mediapipe.__version__)"
	$(PY) -c "import freemocap; print('freemocap ok')"
	$(PY) -c "import fastapi; print('fastapi', fastapi.__version__)"
	$(PY) -c "import sqlalchemy; print('sqlalchemy', sqlalchemy.__version__)"
