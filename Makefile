# Comandos unicos del proyecto (E04 §3).
SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := ayuda

SRV := servidor
SIM := simulador
WEB := web
COMPOSE := docker compose
URL ?= https://localhost:8443

# pytest devuelve 5 cuando no encuentra pruebas; en un nivel aun vacio eso no es un fallo.
define pytest_tolerante
	rc=0; $(1) || rc=$$?; \
	if [[ $$rc -eq 5 ]]; then echo "(sin pruebas en este nivel todavia)"; elif [[ $$rc -ne 0 ]]; then exit $$rc; fi
endef

.PHONY: ayuda preparar levantar bajar migrar sembrar revisar probar-unitarias \
	probar-integracion probar-aceptacion probar-e2e probar-mutacion probar-todo \
	openapi invariantes web-compilar

ayuda:
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | sed 's/:.*## /\t/' | sort

preparar: ## Dependencias, llaves locales y .env
	cd $(SRV) && uv sync --frozen
	cd $(SIM) && uv sync --frozen
	cd $(WEB) && pnpm install --frozen-lockfile
	./guiones/generar_llaves.sh

web-compilar:
	cd $(WEB) && pnpm build

levantar: web-compilar ## Entorno local completo en https://localhost:8443
	@# api-1 y api-2 comparten imagen: construirla una vez evita que ambas la creen a la vez.
	$(COMPOSE) build api-1 worker simulador
	$(COMPOSE) up -d --wait
	@# Nginx resuelve api-1 y api-2 al arrancar: si se recrearon con otra IP, la vieja queda en el
	@# upstream y esa replica no recibe trafico (Connection refused). Reiniciarlo la vuelve a leer.
	$(COMPOSE) restart proxy
	@echo "Listo: $(URL)/api/v1/salud/vivo"

bajar: ## Detiene y borra contenedores y volumenes
	$(COMPOSE) down -v --remove-orphans

migrar: ## Aplica migraciones de Alembic
	$(COMPOSE) run --rm migrar

sembrar: ## Carga los datos semilla
	@echo "En local y prueba la semilla la carga POST /api/prueba/reinicio (V03 §2); la de demo llega con T-055." >&2; exit 1

revisar: ## ruff, mypy, import-linter, ESLint, tsc
	cd $(SRV) && uv run ruff check . ../guiones
	cd $(SRV) && uv run ruff format --check . ../guiones
	cd $(SRV) && uv run mypy
	cd $(SRV) && PYTHONPATH=../guiones uv run lint-imports
	cd $(SIM) && uv run ruff check . && uv run ruff format --check . && uv run mypy
	cd $(WEB) && pnpm lint
	cd $(WEB) && pnpm tipos

probar-unitarias: ## Unitarias del servidor y de la web
	cd $(SRV) && $(call pytest_tolerante,uv run pytest -q pruebas/unitarias)
	cd $(SIM) && uv run pytest -q pruebas/unitarias
	cd $(WEB) && pnpm test

probar-integracion: ## Integracion con PostgreSQL y Redis reales (testcontainers)
	cd $(SRV) && $(call pytest_tolerante,uv run pytest -q pruebas/integracion)
	cd $(SIM) && uv run pytest -q pruebas/integracion

probar-aceptacion: ## Caja negra (pruebas/aceptacion) contra el entorno levantado
	@if [[ -d pruebas/aceptacion ]]; then \
		cd pruebas && KC_URL_PUBLICA=$(URL) uv run pytest -q aceptacion; \
	else echo "(la IA verificadora aun no escribio pruebas/aceptacion)"; fi

probar-e2e: ## Playwright
	@if [[ -d pruebas/e2e ]]; then \
		cd pruebas/e2e && pnpm exec playwright test; \
	else echo "(la IA verificadora aun no escribio pruebas/e2e)"; fi

probar-mutacion: ## mutmut sobre precios/dominio.py; falla bajo 80 % (informe en docs/evidencias/mutacion/)
	cd $(SRV) && rm -rf mutants && uv run mutmut run
	cd $(SRV) && uv run mutmut results > ../docs/evidencias/mutacion/sobrevivientes.txt
	cd $(SRV) && uv run python ../guiones/puntaje_mutacion.py | tee ../docs/evidencias/mutacion/puntaje.txt

probar-todo: probar-unitarias probar-integracion probar-aceptacion probar-e2e ## Todo menos mutacion

carga-%: ## Prueba de carga de V01 §4
	@echo "Pendiente: las pruebas de carga llegan con T-029 y T-053." >&2; exit 1

openapi: ## Regenera docs/api/openapi.json y el cliente tipado de la web
	cd $(SRV) && uv run python ../guiones/exportar_openapi.py ../docs/api/openapi.json
	cd $(WEB) && pnpm api

invariantes: ## Consultas de pruebas/invariantes: fallan si devuelven filas
	@shopt -s nullglob; archivos=(pruebas/invariantes/*.sql); \
	if [[ $${#archivos[@]} -eq 0 ]]; then echo "(sin consultas en pruebas/invariantes todavia)"; exit 0; fi; \
	fallo=0; for f in "$${archivos[@]}"; do \
		filas=$$($(COMPOSE) exec -T db psql -U kuntur -d kuntur -At -v ON_ERROR_STOP=1 < "$$f"); \
		if [[ -n "$$filas" ]]; then echo "FALLA $$f"; echo "$$filas" | head -20; fallo=1; else echo "ok    $$f"; fi; \
	done; exit $$fallo
