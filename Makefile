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

# --- Seguridad (E11 §5.2, T-054) ----------------------------------------------------------------
# Cada analisis deja su informe crudo en docs/evidencias/seguridad/ y no falla por si solo:
# `seguridad-umbral` decide con todos los informes (alto o critico sin excepcion justificada en
# excepciones.toml = falla). Asi un hallazgo de una herramienta no impide ver los de las demas.
# Las herramientas sin paquete en el sistema corren en sus imagenes oficiales, con version fija.
.PHONY: seguridad seguridad-secretos seguridad-sast seguridad-sca seguridad-imagenes \
	seguridad-dast seguridad-umbral
EVID_SEG := docs/evidencias/seguridad
SEMGREP_IMG := semgrep/semgrep:1.131.0
TRIVY_IMG := aquasec/trivy:0.65.0
ZAP_IMG := zaproxy/zap-stable:2.16.1
IMAGENES := kuntur-servidor:local kuntur-worker:local kuntur-simulador:local
# Solo archivos versionados: lo que no esta en git no llega a la imagen ni a la integracion continua.
FUENTES_PY = $$(git ls-files 'servidor/kuntur/*.py' 'simulador/simulador/*.py' 'guiones/*.py')

# En orden y de a uno aunque make corra con -j: el umbral necesita todos los informes, y semgrep,
# trivy y ZAP juntos agotan la memoria de una PC de laboratorio.
.NOTPARALLEL: seguridad
seguridad: seguridad-secretos seguridad-sast seguridad-sca seguridad-imagenes seguridad-dast seguridad-umbral ## Los cinco analisis de E11 §5.2 (DAST contra el entorno levantado)

seguridad-secretos: ## gitleaks sobre todo el historial
	@mkdir -p $(EVID_SEG)
	gitleaks git --no-banner --redact --report-format json --report-path $(EVID_SEG)/gitleaks.json . || true

seguridad-sast: ## semgrep (Python, TypeScript, OWASP) y bandit
	@mkdir -p $(EVID_SEG)
	docker run --rm --user "$$(id -u):$$(id -g)" -e HOME=/tmp -v "$$PWD:/src:ro" -v "$$PWD/$(EVID_SEG):/out" \
		-w /src $(SEMGREP_IMG) semgrep scan --metrics=off --quiet --json -o /out/semgrep.json \
		--config p/python --config p/typescript --config p/owasp-top-ten --config p/react \
		$$(git ls-files servidor/kuntur simulador/simulador guiones web/src infra)
	uv run --project $(SRV) --group seguridad bandit -q -f json -o $(EVID_SEG)/bandit.json $(FUENTES_PY) || true

seguridad-sca: ## pip-audit (servidor, simulador) y pnpm audit (web)
	@mkdir -p $(EVID_SEG)
	for p in $(SRV) $(SIM); do \
		req=$$(mktemp); \
		(cd $$p && uv export --frozen --no-emit-project --all-extras --all-groups --format requirements-txt -q) > $$req; \
		uv run --project $(SRV) --group seguridad pip-audit -r $$req --disable-pip --require-hashes \
			--progress-spinner off -f json -o $(EVID_SEG)/pip-audit-$$p.json || true; \
		rm -f $$req; \
	done
	cd $(WEB) && pnpm audit --json > ../$(EVID_SEG)/pnpm-audit.json || true

seguridad-imagenes: ## trivy sobre las imagenes construidas (make levantar)
	@mkdir -p $(EVID_SEG) $(HOME)/.cache/trivy-kuntur
	for i in $(IMAGENES); do \
		n=$${i%%:*}; n=$${n#kuntur-}; \
		docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v $(HOME)/.cache/trivy-kuntur:/root/.cache/trivy \
			$(TRIVY_IMG) image --quiet --scanners vuln --severity HIGH,CRITICAL --format json $$i \
			| jq 'del(.Metadata)' > $(EVID_SEG)/trivy-$$n.json; \
	done
	@# Metadata trae la configuracion de la imagen, con sus variables de entorno: no es evidencia
	@# y gitleaks la confunde con secretos (p. ej. la huella GPG publica de la imagen de Python).

seguridad-dast: ## OWASP ZAP baseline contra $(URL) (entorno levantado)
	@mkdir -p $(EVID_SEG)
	@# ZAP corre como su usuario `zap` (necesita su HOME); la carpeta de salida debe aceptar su escritura.
	@# -I: los avisos no cortan el paso; el umbral lo aplica seguridad-umbral con el JSON.
	chmod a+w $(EVID_SEG)
	docker run --rm --network host -v "$$PWD/$(EVID_SEG):/zap/wrk:rw" $(ZAP_IMG) \
		zap-baseline.py -t $(URL) -J zap.json -r zap.html -I

seguridad-umbral: ## Falla si queda un hallazgo alto o critico sin excepcion justificada
	uv run --project $(SRV) python guiones/umbral_seguridad.py $(EVID_SEG)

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

# --- Observabilidad (T-052): perfil `obs` de docker-compose.yml (E11 §2.1) ------------------------
# Grafana http://localhost:3000 (usuario admin, clave KC_GRAFANA_CLAVE de .env), Prometheus 9090 y
# Tempo 3200, solo en 127.0.0.1. Sin este objetivo (make levantar) nada se exporta.
.PHONY: levantar-obs bajar-obs

levantar-obs: web-compilar ## Entorno local + Grafana, Prometheus, Tempo y Loki (perfil obs; mucha memoria)
	./guiones/generar_llaves.sh
	$(COMPOSE) build api-1 worker simulador
	KC_OTEL_ENDPOINT_OBS=http://observabilidad:4318 $(COMPOSE) --profile obs up -d --wait
	$(COMPOSE) restart proxy
	@echo "Listo: $(URL)/api/v1/salud/vivo · Grafana http://localhost:3000 · Prometheus http://localhost:9090 · Tempo http://localhost:3200"

bajar-obs: ## Apaga solo el perfil obs; make levantar deja api y worker sin exportar
	$(COMPOSE) --profile obs stop observabilidad
