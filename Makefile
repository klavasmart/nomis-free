.PHONY: up down health logs deps fmt init-blueprint test e2e docker-build docker-up docker-down docker-logs docker-health test-health test-health-asgi test-health-import itest itest-quick docs-check docs-check-lite

_docs_py := scripts/readme_check.py

up: deps
	./bin/nomis-up

down:
	./bin/nomis-down

health:
	./bin/test-health

logs:
	./bin/nomis-logs

deps:
	./bin/env-sync

fmt:
	ruff check --fix apps/api || true

test:
	python3 -m pytest -q apps/api/tests
	ruff check apps/api

itest:
	python3 -m pytest -q apps/api/tests/integration

itest-quick:
	python3 -m pytest -q apps/api/tests/integration/test_messages_sync.py

docs-check docs-check-lite:
	python3 $(_docs_py)

test-health:
	pytest apps/api/tests/test_health_import.py apps/api/tests/test_health_call.py apps/api/tests/test_health_asgi.py

test-health-asgi:
	pytest apps/api/tests/test_health_asgi.py

test-health-import:
	pytest apps/api/tests/test_health_import.py apps/api/tests/test_health_call.py

e2e:
	cd apps/web && npm ci && npm run lint


DOCKER_COMPOSE ?= docker-compose
DOCKER_BUILD_FLAGS ?=

docker-build:
	$(DOCKER_COMPOSE) build $(DOCKER_BUILD_FLAGS)

docker-up:
	$(DOCKER_COMPOSE) up -d

docker-down:
	$(DOCKER_COMPOSE) down

docker-logs:
	$(DOCKER_COMPOSE) logs -f --tail=200

docker-health:
	curl -fsS http://localhost:8081/api/health/ready | jq . && \
	curl -fsS http://localhost:8081/api/health/upstream | jq .

init-blueprint:
	bash init-blueprint.sh

.PHONY: release-tag release-notes

release-tag:
	@[ -f VERSION ] || (echo 'VERSION missing' && exit 1)
	git tag -a v$(shell cat VERSION) -m "release v$(shell cat VERSION)"
	git push origin --tags

release-notes:
	@git log --pretty=format:'* %s (%h)' $$(git describe --tags --abbrev=0 --tags --match "v*" --always 2>/dev/null)..HEAD > RELEASE_NOTES.md || true
