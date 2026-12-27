.PHONY: setup dev test backtest research review migrate docker-build docker-up docker-down docker-logs docker-ps docker-doctor
setup:
	python3 -m venv .venv
	.venv/bin/pip install -e '.[dev,groww]'
	cd apps/web && npm install
migrate:
	.venv/bin/python -m maximum_delta.cli migrate
dev:
	./scripts/dev.sh
test:
	.venv/bin/python -m pytest -q
	cd apps/web && npm run typecheck && npm run test
backtest:
	.venv/bin/python -m maximum_delta.cli backtest $(ARGS)
research:
	.venv/bin/python -m maximum_delta.cli research $(ARGS)
review:
	.venv/bin/python -m maximum_delta.cli review

doctor:
	.venv/bin/python -m maximum_delta.cli doctor

docker-build:
	docker compose build

docker-up:
	docker compose up -d --build

docker-down:
	docker compose down

docker-logs:
	docker compose logs -f

docker-ps:
	docker compose ps

docker-doctor:
	docker compose exec -T api python -m maximum_delta.cli doctor
