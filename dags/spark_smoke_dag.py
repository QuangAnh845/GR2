from datetime import datetime

from airflow import DAG
from airflow.providers.apache.spark.operators.spark_submit import SparkSubmitOperator


with DAG(
    dag_id="spark_iceberg_smoke_test",
    description="Submit the infrastructure smoke test to the standalone Spark cluster.",
    start_date=datetime(2024, 1, 1),
    schedule=None,
    catchup=False,
    tags=["infrastructure", "spark", "iceberg"],
) as dag:
    SparkSubmitOperator(
        task_id="run_smoke_test",
        conn_id="spark_default",
        application="/opt/spark/jobs/smoke_test.py",
        name="airflow-iceberg-smoke-test",
        conf={
            "spark.driver.host": "airflow-scheduler",
            "spark.driver.bindAddress": "0.0.0.0",
            "spark.cores.max": "2",
        },
        verbose=False,
    )
