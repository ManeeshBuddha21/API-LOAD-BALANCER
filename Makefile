
.DEFAULT_GOAL := help

help:
	@echo "make up        - build and run all services"
	@echo "make down      - stop and remove containers"
	@echo "make logs      - tail docker compose logs"
	@echo "make seed      - seed control-plane default config"
	@echo "make fmt       - format gateway/control code"
	@echo "make test      - run unit tests"
	@echo "make rebuild   - rebuild images"

up:
	docker compose up --build -d

down:
	docker compose down -v

logs:
	docker compose logs -f --tail=200

seed:
	docker compose exec control python -m control.seed

fmt:
	docker compose exec gateway black . && docker compose exec control black .

test:
	docker compose exec gateway pytest -q && docker compose exec control pytest -q

rebuild:
	docker compose build --no-cache
