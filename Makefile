# =============================
# NOMIS SYSTEM — CORE MAKEFILE
# =============================
SHELL := /bin/bash
ROOT := $(shell pwd)
PYTHON ?= .venv/bin/python
export PATH := $(ROOT)/.venv/bin:$(PATH)

.PHONY: all up down deps health doctor clean status logs fmt test itest itest-quick docs-check docs-check-lite e2e docker-build docker-up docker-down docker-logs docker-health init-blueprint release-tag release-notes

# Default
all: up

# =============================
# Environment / Dependencies
# =============================
deps:
	@echo "[make] Syncing Python environment..."
	@$(ROOT)/bin/env-sync
	@echo "[make] ✅ Dependencies ready."

# =============================
# Lifecycle
# =============================
up:
	@echo "[make] 🜂 Starting Nomis System..."
	@echo "[make] 🐍 Using $(PYTHON)"
	@echo "[make] → bin/env-sync"
	@$(ROOT)/bin/env-sync
	@echo "[make] → bin/nomis-up"
	@$(ROOT)/bin/nomis-up || echo "[make] ⚠️ nomis-up exited with warning (ignored)"
	@echo "[make] → bin/api-up"
	@$(ROOT)/bin/api-up || { echo "[make] ❌ api-up failed!"; exit 1; }
	@echo "[make] → bin/web-up"
	@$(ROOT)/bin/web-up || echo "[make] ⚠️ web-up exited with warning (ignored)"
	@echo "[make] ✅ Nomis System is up."

down:
	@echo "[make] 🜃 Stopping Nomis System..."
	@echo "[make] 🐍 Using $(PYTHON)"
	@echo "[make] → bin/nomis-down"
	@$(ROOT)/bin/nomis-down || { echo "[make] ❌ nomis-down failed!"; exit 1; }
	@echo "[make] → Cleaning run state..."
	@rm -f $(ROOT)/.run/*.pid 2>/dev/null || true
	@rm -f $(ROOT)/.run/*.log 2>/dev/null || true
	@echo "[make] ✅ Nomis System is down."

status:
	@$(ROOT)/bin/nomis-status

logs:
	@$(ROOT)/bin/nomis-logs

fmt:
	ruff check --fix apps/api || true

# =============================
# Health & Diagnostics
# =============================
health:
	@echo "[make] Running Nomis health checks..."
	@$(ROOT)/bin/test-health

doctor:
	@echo "[make] Running Nomis Doctor (deep diagnostics)..."
	@$(PYTHON) scripts/house_selftest.py || true
	@$(ROOT)/bin/diag-runtime.sh || true
	@echo "[make] ✅ Doctor finished."

# =============================
# Testing
# =============================
test:
	python3 -m pytest -q apps/api/tests
	ruff check apps/api

itest:
	python3 -m pytest -q apps/api/tests/integration

itest-quick:
	python3 -m pytest -q apps/api/tests/integration/test_messages_sync.py

docs-check docs-check-lite:
	python3 scripts/readme_check.py

e2e:
	cd apps/web && npm ci && npm run lint

# =============================
# Docker helpers
# =============================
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

# =============================
# Maintenance
# =============================
clean:
	@echo "[make] Cleaning cache and temporary files..."
	@rm -rf $(ROOT)/.run/*
	@rm -rf $(ROOT)/logs/*
	@find $(ROOT) -name "__pycache__" -type d -exec rm -rf {} +
	@echo "[make] ✅ Clean complete."

init-blueprint:
	bash init-blueprint.sh

release-tag:
	@[ -f VERSION ] || (echo 'VERSION missing' && exit 1)
	git tag -a v$(shell cat VERSION) -m "release v$(shell cat VERSION)"
	git push origin --tags

release-notes:
	@git log --pretty=format:'* %s (%h)' $$(git describe --tags --abbrev=0 --tags --match "v*" --always 2>/dev/null)..HEAD > RELEASE_NOTES.md || true
