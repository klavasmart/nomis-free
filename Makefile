.PHONY: init-blueprint
init-blueprint:
	bash init-blueprint.sh


# --- Nomis memory helpers ---
memory-api:
	@echo "Starting Nomis API (uvicorn app:app --reload --port 8000)"
	@cd $(ROOT) && uvicorn app:app --reload --port 8000

test-memory:
	@echo "Testing memory CLI and wrapper"
	@$(ROOT)/cli/nomisctl add "Тестовая запись make test-memory"
	@$(ROOT)/cli/nomisctl semantic "Тестовая"
