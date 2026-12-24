.PHONY: check check-simulator check-backend check-evaluation check-frontend test-browser test-live evaluate evaluate-llm final verify-results serve web

check: check-simulator check-backend check-evaluation check-frontend

check-simulator check-backend check-evaluation: check-%:
	cd $* && uv run ruff check -q . && uv run ruff format -q --check . && uv run pytest -q

check-frontend:
	npm --prefix frontend run lint
	npm --prefix e2e run lint

test-browser:
	npm --prefix e2e test

test-live:
	cd e2e && LIVE_URL=https://invoicematch-beige.vercel.app npx playwright test --config live.config.ts

evaluate:
	cd evaluation && uv run python -m evaluation --split development --save

evaluate-llm:
	cd evaluation && uv run python -m evaluation --split development --measure mapping --save
	cd evaluation && uv run python -m evaluation --split development --measure writing --save

final:
	cd evaluation && uv run python -m evaluation --split test --save
	cd evaluation && uv run python -m evaluation --split test --measure mapping --save

verify-results:
	cd evaluation && uv run python -m evaluation --split development --check
	cd evaluation && uv run python -m evaluation --split development --measure mapping --check
	cd evaluation && uv run python -m evaluation --split test --check
	cd evaluation && uv run python -m evaluation --split test --measure mapping --check

serve:
	mkdir -p data
	cd backend && uv run alembic upgrade head
	cd backend && COOKIE_SECURE=false uv run uvicorn --factory invoicematch.api.app:create_app

web:
	cd frontend && npm run dev
