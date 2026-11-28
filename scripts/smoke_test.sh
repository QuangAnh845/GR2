#!/usr/bin/env sh
set -eu

REPO_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$REPO_ROOT"

# Prevent Git Bash/MSYS on Windows from rewriting container paths.
export MSYS_NO_PATHCONV=1

echo "Waiting for the Compose services to be healthy..."
docker compose up -d --wait

echo "Submitting the Iceberg smoke test to spark://spark-master:7077..."
docker compose exec -T spark-master \
  /opt/spark/bin/spark-submit \
  --master spark://spark-master:7077 \
  --deploy-mode client \
  --conf spark.driver.host=spark-master \
  --conf spark.driver.bindAddress=0.0.0.0 \
  --conf spark.cores.max=2 \
  /opt/spark/jobs/smoke_test.py
