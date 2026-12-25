.PHONY: check
check:
	python3 scripts/check.py
	bash -n scripts/github.sh
	bash -n scripts/push-branch.sh
	git diff --check
	git diff --cached --check
	python3 -m compileall -q scripts apps/api/app apps/api/migrations apps/api/tests tests
	POSTGRES_PASSWORD=config-only docker compose --env-file .env.example --profile test config --quiet

.PHONY: init up down migrate smoke test contract types
init:
	python3 scripts/init_env.py

up: init
	docker compose up --build --wait --wait-timeout 120
	$(MAKE) smoke

down:
	docker compose down

migrate: init
	docker compose run --rm --build migrate

smoke:
	python3 scripts/smoke.py
	docker compose exec -T postgres psql -U cu -d cu -Atc 'SELECT version_num FROM alembic_version' | grep -Fx 0004_discovery

types: TYPE_ARGS=--write
contract types:
	docker compose exec -T api python -c 'from app.main import app; import json; print(json.dumps(app.openapi()))' | python3 scripts/check_contract.py $(TYPE_ARGS)

test: check up
	$(MAKE) contract
	docker compose run --build --rm --no-deps api-test
	cd apps/web && npm ci && npm run lint && npm run typecheck && npm test && npm run build

.PHONY: seed
seed:
	docker compose exec -T api python -m app.seed
