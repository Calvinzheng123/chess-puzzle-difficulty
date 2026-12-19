PY = .venv/bin/python
CONFIG ?= configs/development.json
CSV ?= data/lichess_sample_50000.csv
export MPLCONFIGDIR := $(CURDIR)/artifacts/mpl
.PHONY: install data simulate train evaluate study benchmark report test lint api frontend demo browser
install:
	python3 -m venv .venv
	$(PY) -m pip install -r requirements-dev.txt
	npm ci --prefix frontend
data simulate:
	$(PY) -m src.prepare $@ --config $(CONFIG) --csv $(CSV)
train:
	$(PY) -m src.solve_model
evaluate:
	$(PY) -m src.policy_eval
	$(PY) -m src.ablate
	$(MAKE) report
study:
	$(PY) -m src.study
	$(MAKE) report
benchmark:
	$(PY) -m src.catalog $(CSV) artifacts/benchmark.parquet --size 10000
	$(PY) -m src.benchmark --catalog artifacts/benchmark.parquet
report:
	$(PY) -m src.report
test:
	$(PY) -m pytest -q
	npm run build --prefix frontend
browser:
	PATH="$(CURDIR)/.venv/bin:$$PATH" npm test --prefix frontend
lint:
	.venv/bin/ruff check src app tests run_experiment.py
	.venv/bin/ruff format --check src app tests run_experiment.py
api:
	$(PY) -m uvicorn app.api:create_app --factory --no-access-log --host 127.0.0.1 --port 8000
frontend:
	npm run dev --prefix frontend -- --host 127.0.0.1
demo:
	npm run build --prefix frontend
	$(PY) -m uvicorn app.demo:create_demo --factory --no-access-log --host 127.0.0.1 --port 5173

.PHONY: validate-local validate-public
validate-local:
	npm run build --prefix frontend
	mkdir -p artifacts
	CHESS_DB=$$(mktemp -d artifacts/validation.XXXXXX)/validation.sqlite $(PY) -m uvicorn app.demo:create_demo --factory --no-access-log --host 127.0.0.1 --port 5173
validate-public:
	$(PY) -m src.public_check --public
