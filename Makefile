.PHONY: check check-simulator check-backend check-evaluation evaluate

check: check-simulator check-backend check-evaluation

check-simulator check-backend check-evaluation: check-%:
	cd $* && uv run ruff check -q . && uv run ruff format -q --check . && uv run pytest -q

evaluate:
	cd evaluation && uv run python -m evaluation --split development --save
