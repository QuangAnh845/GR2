"""Run with the Airflow image and the mounted dags directory."""
import unittest
from datetime import timedelta
from unittest.mock import patch

try:
    from airflow.models import DagBag
except ModuleNotFoundError as exc:
    if exc.name != "airflow":
        raise
    raise unittest.SkipTest("Run in the Airflow image") from exc


class PipelineDags(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bag = DagBag(dag_folder="/opt/airflow/dags", include_examples=False)

    def test_import(self):
        self.assertEqual(self.bag.import_errors, {})
        self.assertTrue({"bitcoin_daily_pipeline", "bitcoin_backfill"} <= self.bag.dags.keys())

    def test_dependencies(self):
        order = ["fetch_and_write_raw", "validate_raw", "load_raw_to_iceberg",
                 "build_ohlc_indicators", "build_signals", "export_serving"]
        for name in ("bitcoin_daily_pipeline", "bitcoin_backfill"):
            dag = self.bag.dags[name]
            self.assertEqual(dag.max_active_runs, 1)
            for before, after in zip(order, order[1:]):
                self.assertEqual(dag.get_task(before).downstream_task_ids, {after})
            for task in dag.tasks:
                self.assertTrue(task.retry_exponential_backoff)
                self.assertGreater(task.retries, 0)
                self.assertIsNotNone(task.on_failure_callback)
            expected = "generate_report" if name == "bitcoin_backfill" else "weekly_branch"
            self.assertEqual(dag.get_task("export_serving").downstream_task_ids, {expected})
            self.assertEqual([task.task_id for task in dag.leaves], ["generate_report"])

    def test_weekly_join_and_logical_date(self):
        daily = self.bag.dags["bitcoin_daily_pipeline"]
        branch = daily.get_task("weekly_branch")
        self.assertEqual(branch.python_callable("2025-02-02"), "run_backtest")
        self.assertEqual(branch.python_callable("2025-01-31"), "generate_report")
        self.assertEqual(branch.downstream_task_ids, {"run_backtest", "generate_report"})
        report = daily.get_task("generate_report")
        self.assertEqual(report.upstream_task_ids, {"run_backtest", "weekly_branch"})
        self.assertEqual(report.trigger_rule, "none_failed_min_one_success")
        info = daily.next_dagrun_info(None)
        self.assertEqual(info.run_after - info.logical_date, timedelta(days=1))
        self.assertEqual((info.run_after.hour, info.run_after.minute), (0, 10))
        self.assertEqual(str(daily.timezone), "UTC")
        self.assertEqual(daily.get_task("load_raw_to_iceberg").application_args[1:],
                         ["{{ ds }}", "{{ ds }}"])

    def test_backfill_parameters(self):
        dag = self.bag.dags["bitcoin_backfill"]
        self.assertEqual(set(dag.params), {"start_date", "end_date"})
        self.assertIsNone(dag.schedule_interval)
        self.assertEqual(dag.get_task("fetch_and_write_raw").op_args[1:],
                         ["{{ params.start_date }}", "{{ params.end_date }}"])

    def test_invalid_data_stops_without_retry(self):
        from airflow.exceptions import AirflowFailException

        dag = self.bag.dags["bitcoin_daily_pipeline"]
        validate = dag.get_task("validate_raw")
        with patch("src.ingest.pipeline.validate", side_effect=ValueError("missing 12:34")):
            with self.assertRaisesRegex(AirflowFailException, "missing 12:34"):
                validate.python_callable("validate_raw", "2025-01-31", "2025-01-31")
        self.assertEqual(dag.get_task("load_raw_to_iceberg").trigger_rule, "all_success")


if __name__ == "__main__":
    unittest.main()
