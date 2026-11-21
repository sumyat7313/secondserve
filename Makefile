.PHONY: setup-backend generate-data backend test frontend

setup-backend:
	python -m venv .venv
	. .venv/bin/activate && python -m pip install -r backend/requirements.txt

generate-data:
	python -m backend.scripts.generate_synthetic_data --days 120 --seed 42

backend:
	uvicorn backend.app.main:app --reload --port 8000

test:
	python -m pytest backend/tests -q

frontend:
	cd frontend && npm run dev
