.PHONY: check check-simulator check-backend check-evaluation evaluate evaluate-llm serve web

check: check-simulator check-backend check-evaluation

check-simulator check-backend check-evaluation: check-%:
	cd $* && uv run ruff check -q . && uv run ruff format -q --check . && uv run pytest -q

evaluate:
	cd evaluation && uv run python -m evaluation --split development --save

evaluate-llm:
	cd evaluation && uv run python -m evaluation --split development --measure mapping --save
	cd evaluation && uv run python -m evaluation --split development --measure writing --save

serve:
	mkdir -p data
	cd backend && uv run alembic upgrade head
	cd backend && COOKIE_SECURE=false uv run uvicorn --factory invoicematch.api.app:create_app

web:
	cd frontend && npm run dev
