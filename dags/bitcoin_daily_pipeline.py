"""UTC Bitcoin pipeline. Keep storage, HTTP and Spark imports out of DAG parsing."""
import json
import logging
import os
from datetime import date, timedelta

import pendulum
from airflow import DAG
from airflow.exceptions import AirflowFailException
from airflow.models.param import Param
from airflow.operators.python import BranchPythonOperator, PythonOperator
from airflow.providers.apache.spark.operators.spark_submit import SparkSubmitOperator
from airflow.utils.trigger_rule import TriggerRule


def failure_summary(context):
    ti = context["ti"]
    logging.error(json.dumps({
        "event": "bitcoin_task_failed", "dag_id": ti.dag_id, "task_id": ti.task_id,
        "run_id": ti.run_id, "logical_date": context["logical_date"].isoformat(),
        "attempt": ti.try_number, "error": str(context.get("exception")),
        "start": context["params"].get("start_date") or context["ds"],
        "end": context["params"].get("end_date") or context["ds"],
    }, ensure_ascii=False))


def raw_stage(stage, start, end):
    from src.ingest.pipeline import fetch, validate

    try:
        (fetch if stage == "fetch_and_write_raw" else validate)(start, end)
    except ValueError as exc:
        raise AirflowFailException(f"{stage} validation failed for {start}..{end}: {exc}") from exc


def weekly_branch(day):
    return "run_backtest" if date.fromisoformat(day).weekday() == 6 else "generate_report"


def generate_report(start, end, backfill):
    from src.ingest.pipeline import report

    report(start, end, weekly=not backfill and weekly_branch(end) == "run_backtest")


def pipeline(backfill=False):
    bounds = (["{{ params.start_date }}", "{{ params.end_date }}"] if backfill
              else ["{{ ds }}", "{{ ds }}"])
    with DAG(
        dag_id="bitcoin_backfill" if backfill else "bitcoin_daily_pipeline",
        start_date=pendulum.datetime(2024, 1, 1, 0, 10, tz="UTC"),
        schedule=None if backfill else "10 0 * * *",
        catchup=not backfill and os.getenv("BITCOIN_CATCHUP", "false").lower() == "true",
        max_active_runs=1,
        params={key: Param(type="string", format="date") for key in
                ("start_date", "end_date")} if backfill else {},
        default_args=dict(retries=3, retry_delay=timedelta(minutes=2),
                          retry_exponential_backoff=True, max_retry_delay=timedelta(minutes=30),
                          on_failure_callback=failure_summary),
        tags=["bitcoin", "iceberg"],
    ) as dag:
        def submit(name):
            return SparkSubmitOperator(
                task_id=name, conn_id="spark_default", name=name,
                application="/opt/spark/src/spark_jobs/pipeline.py",
                application_args=[name, *bounds],
                conf={"spark.cores.max": "2", "spark.sql.shuffle.partitions": "4",
                      "spark.driver.bindAddress": "0.0.0.0"},
            )

        fetch = PythonOperator(task_id="fetch_and_write_raw", python_callable=raw_stage,
                               op_args=["fetch_and_write_raw", *bounds])
        validate = PythonOperator(task_id="validate_raw", python_callable=raw_stage,
                                  op_args=["validate_raw", *bounds])
        export = submit("export_serving")
        (fetch >> validate >> submit("load_raw_to_iceberg") >> submit("build_ohlc_indicators")
         >> submit("build_signals") >> export)
        report = PythonOperator(
            task_id="generate_report", python_callable=generate_report,
            op_args=[*bounds, backfill], trigger_rule=TriggerRule.NONE_FAILED_MIN_ONE_SUCCESS)
        if backfill:
            export >> report
        else:
            branch = BranchPythonOperator(task_id="weekly_branch", python_callable=weekly_branch,
                                          op_args=[bounds[0]])
            export >> branch >> report
            branch >> submit("run_backtest") >> report
    return dag


bitcoin_daily_pipeline = pipeline()
bitcoin_backfill = pipeline(backfill=True)
