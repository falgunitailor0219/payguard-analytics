"""Daily PayGuard pipeline.

extract -> load raw -> spark signals -> dbt seed/run/test -> ML scoring -> experiment readout

dbt tests gate everything downstream: if a data-quality test fails, no scores or
reports are published from bad data.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta

from airflow.operators.bash import BashOperator

from airflow import DAG

PROJECT_DIR = os.environ.get("PAYGUARD_HOME", "/opt/payguard")
DBT = f"cd {PROJECT_DIR}/dbt && dbt --no-use-colors"
PY = f"cd {PROJECT_DIR} && PYTHONPATH=src python"
N_TXNS = os.environ.get("PAYGUARD_N_TRANSACTIONS", "200000")

default_args = {
    "owner": "fraud-analytics",
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "email_on_failure": False,
}

with DAG(
    dag_id="payguard_daily",
    description="Payments fraud & settlement analytics pipeline",
    start_date=datetime(2026, 1, 1),
    schedule="0 6 * * *",
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["fraud", "settlement", "dbt"],
) as dag:

    extract = BashOperator(
        task_id="extract_raw_files",
        bash_command=f"{PY} -m payguard.generate --n-transactions {N_TXNS} --out data/raw",
    )

    load_raw = BashOperator(
        task_id="load_raw_to_postgres",
        bash_command=f"{PY} -m payguard.load --src data/raw",
    )

    spark_signals = BashOperator(
        task_id="spark_merchant_risk_signals",
        bash_command=f"{PY} spark/merchant_risk_signals.py --src data/raw --out data/features --load",
    )

    source_freshness = BashOperator(
        task_id="dbt_source_freshness",
        bash_command=f"{DBT} source freshness --profiles-dir .",
    )

    dbt_seed = BashOperator(task_id="dbt_seed", bash_command=f"{DBT} seed --profiles-dir .")

    dbt_staging = BashOperator(
        task_id="dbt_build_staging",
        bash_command=f"{DBT} build --profiles-dir . --select staging",
    )

    dbt_marts = BashOperator(
        task_id="dbt_build_marts",
        bash_command=f"{DBT} build --profiles-dir . --exclude staging resource_type:seed",
    )

    score = BashOperator(
        task_id="train_and_score_fraud_model",
        bash_command=f"{PY} -m payguard.fraud_model --report-dir reports",
    )

    readout = BashOperator(
        task_id="experiment_readout",
        bash_command=f"{PY} -m payguard.experiment --report-dir reports",
    )

    extract >> load_raw >> [spark_signals, source_freshness]
    source_freshness >> dbt_seed >> dbt_staging >> dbt_marts
    [dbt_marts, spark_signals] >> score
    dbt_marts >> readout
