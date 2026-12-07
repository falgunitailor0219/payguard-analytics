# PayGuard pipeline. Run `make all` after `docker compose up -d postgres` (or any local Postgres).
PY      ?= python
N       ?= 200000
export PYTHONPATH := src:.
DBT      = cd dbt && dbt --no-use-colors

.PHONY: help install up data load spark dbt model experiment test lint dashboard all clean docs

help:            ## show targets
	@grep -E '^[a-z]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

install:         ## install python dependencies
	$(PY) -m pip install -r requirements.txt

up:              ## start Postgres in Docker
	docker compose up -d postgres

data:            ## generate synthetic raw extracts (N=200000)
	$(PY) -m payguard.generate --n-transactions $(N) --out data/raw

load:            ## bulk-load raw extracts into Postgres
	$(PY) -m payguard.load --src data/raw

spark:           ## PySpark merchant risk signals
	$(PY) spark/merchant_risk_signals.py --src data/raw --out data/features --load

dbt:             ## seed, run and test all dbt models
	$(DBT) build --profiles-dir .

model:           ## train + evaluate fraud model, write scores
	$(PY) -m payguard.fraud_model --report-dir reports

experiment:      ## champion/challenger statistical readout
	$(PY) -m payguard.experiment --report-dir reports

test:            ## python unit + integration tests
	$(PY) -m pytest -q

lint:            ## ruff
	ruff check src spark dashboard airflow tests

dashboard:       ## launch Streamlit dashboard on :8501
	streamlit run dashboard/app.py

docs:            ## dbt docs site with lineage graph on :8080
	$(DBT) docs generate --profiles-dir . && $(DBT) docs serve --profiles-dir . --port 8080

all: data load spark dbt model experiment test   ## full pipeline end to end

clean:
	rm -rf data dbt/target spark-warehouse
