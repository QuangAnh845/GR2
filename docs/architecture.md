# Local data platform architecture

## Overview

```mermaid
flowchart LR
    Binance[Binance Spot REST] -->|BTCUSDT 1m| Scheduler
    Scheduler -->|Parquet and validation| Raw
    Scheduler -->|JSON and HTML| Serving
    Serving --> API[FastAPI and static files]
    API -->|HTTP :18084| Browser[BitScope]
    User[Developer] -->|UI :18080| Web[Airflow webserver]
    User -->|smoke_test.sh / spark-submit| Master[Spark master]
    Scheduler[Airflow scheduler] -->|SparkSubmitOperator| Master
    Web --> DB[(PostgreSQL metadata DB)]
    Scheduler --> DB
    Master --> Worker[Spark worker]
    Worker -->|catalog commits| DB
    Worker -->|Iceberg S3FileIO| MinIO[(MinIO)]
    Scheduler -->|client-mode Spark driver| MinIO
    Init[MinIO one-shot init] -->|creates raw, warehouse, serving| MinIO
    MinIO --> Raw[(raw bucket)]
    MinIO --> Warehouse[(warehouse bucket)]
    MinIO --> Serving[(serving bucket)]
```

Every container is attached to the `gr2-network` bridge network. MinIO data,
Airflow metadata, and Airflow logs use named volumes so a
normal `docker compose down` does not discard state.

## Luồng dữ liệu

1. Lúc 00:10 UTC, Airflow lấy ngày của logical date. Mỗi trang Binance
   tối đa 1.000 nến. Tác vụ kiểm tra đủ 1.440 phút trước khi ghi
   `raw/binance/BTCUSDT/1m/date=YYYY-MM-DD/part-0.parquet`, rồi đọc lại.
2. Driver Spark chạy trong container gửi job. S3A đọc Parquet của ngày
   yêu cầu. Iceberg ghi các bảng `lakehouse.crypto` bằng S3FileIO. PostgreSQL
   lưu con trỏ metadata riêng với cơ sở dữ liệu lịch của Airflow.
3. Spark tạo nến 5m, 1h, 1d, chỉ báo, mức giá và tín hiệu. Mỗi lần xuất
   kiểm tra [hợp đồng JSON](api_schema.md) trước khi ghi năm tệp phục vụ web.
   Nhánh Chủ nhật chạy backtest rồi cập nhật lại kết quả trước khi tạo HTML.
4. FastAPI chỉ đọc bucket `serving`. Trình duyệt lấy HTML, JS, SVG và
   API từ cùng nguồn. Dashboard không kết nối trực tiếp với Spark hoặc MinIO.
   `/api/health` kiểm tra quyền truy cập bucket, có thể trả 200 trước khi
   có bản xuất hợp lệ. Kiểm tra thêm `/api/summary` và ngày của báo cáo.

## Decisions

Spark uses one standalone master and one worker. This adds only one small
service beyond a job-container setup, but it also exercises the same remote
submission path that Airflow uses and gives useful master/worker UIs for a
student project.

The `lakehouse` catalog is an Iceberg JDBC catalog stored in the same PostgreSQL
instance as Airflow (in a separate `iceberg` database/user), while its warehouse is
`s3://warehouse/iceberg` in MinIO. This is the smallest reliable choice for an
object-store warehouse because PostgreSQL transactions provide atomic catalog
commits; the trade-off is one more dependency and less interoperability than a
dedicated REST catalog. A Hadoop catalog was rejected because Iceberg warns
that concurrent writes are unsafe on S3, which lacks atomic rename. Iceberg
`S3FileIO` avoids Hadoop AWS SDK dependency coupling and is the recommended S3
implementation.

Airflow runs with `LocalExecutor`, a webserver, a scheduler, and PostgreSQL for
metadata. The example DAG uses `SparkSubmitOperator` in client deploy mode
against `spark://spark-master:7077`; this is the provider-native mechanism,
tracks the application in the Airflow task log, and does not require the
security-sensitive Docker socket inside Airflow.

## Endpoints and credentials

Copy `.env.example` to `.env` to override defaults. The checked-in values are
development-only.

| Service | URL | Default login |
|---|---|---|
| BitScope | <http://localhost:18084> | none, bound to loopback |
| Airflow | <http://localhost:18080> | `airflow` / `airflow` |
| MinIO API | <http://localhost:19000> | `minioadmin` / `minioadmin123` |
| MinIO console | <http://localhost:19001> | `minioadmin` / `minioadmin123` |
| Spark master UI | <http://localhost:18082> | none |
| Spark worker UI | <http://localhost:18083> | none |

## Version compatibility and evidence

| Component | Pinned version | Compatibility reason and evidence |
|---|---:|---|
| Spark | 3.5.9, Scala 2.12, Java 17, Python 3 | The official Spark image publishes this exact Scala/Java/Python combination. Spark 3.5 documents Java 8/11/17 and Python 3.8+ support. [Spark image tags](https://hub.docker.com/_/spark), [Spark 3.5 documentation](https://spark.apache.org/docs/3.5.7/) |
| Iceberg | 1.12.0 | Iceberg 1.12.0 explicitly supports Spark 3.5 and publishes `iceberg-spark-runtime-3.5_2.12`; the matching AWS bundle supplies `S3FileIO`. [Iceberg releases](https://iceberg.apache.org/releases/), [Iceberg 1.12 release notes](https://iceberg.apache.org/blog/apache-iceberg-1.12.0-release/) |
| Object-store I/O | Iceberg `S3FileIO` to MinIO | Iceberg recommends `S3FileIO` over Hadoop `S3A` for S3 use cases. Path-style access makes AWS SDK requests compatible with the local MinIO endpoint. [Iceberg AWS documentation](https://iceberg.apache.org/docs/latest/aws/) |
| Iceberg catalog | JDBC catalog on PostgreSQL | Iceberg's JDBC catalog uses database transactions for atomic commits; Iceberg explicitly says Hadoop catalogs are unsafe for concurrent writes on S3. [Iceberg JDBC documentation](https://iceberg.apache.org/docs/latest/jdbc/), [Iceberg Java quickstart](https://iceberg.apache.org/docs/latest/java-api-quickstart/) |
| Airflow | 2.10.5 on Python 3.10 | The official 2.10.5 Compose guide defines the webserver, scheduler, and PostgreSQL pattern used here and recommends a custom image for extra providers. [Airflow 2.10.5 Compose guide](https://airflow.apache.org/docs/apache-airflow/2.10.5/howto/docker-compose/index.html) |
| Airflow Spark provider | 4.11.3 | Provider 4.11.3 supports Airflow 2.8+ and its `SparkSubmitOperator` wraps the required `spark-submit` binary. [Provider changelog](https://airflow.apache.org/docs/apache-airflow-providers-apache-spark/stable/changelog.html), [4.11.3 operator API](https://airflow.apache.org/docs/apache-airflow-providers-apache-spark/4.11.3/_api/airflow/providers/apache/spark/operators/spark_submit/index.html) |
| PostgreSQL | 16.11 | PostgreSQL is Airflow's metadata database; Airflow documents PostgreSQL setup and PostgreSQL 15+ schema grants. [Airflow database setup](https://airflow.apache.org/docs/apache-airflow/2.10.5/howto/set-up-database.html) |
| PostgreSQL JDBC | 42.7.14 | The current Java 8+ driver supports the Java 17 runtime and PostgreSQL 16 server used here. [pgJDBC download](https://jdbc.postgresql.org/download/) |
| MinIO | RELEASE.2025-04-22 | A pinned S3-compatible MinIO release keeps local behavior reproducible. Its image is built from the signed source tag because MinIO no longer publishes community binaries/images. [MinIO release](https://github.com/minio/minio/releases/tag/RELEASE.2025-04-22T22-12-26Z), [community build notice](https://github.com/minio/minio) |

The Spark 3.5 line is used instead of Spark 4 because it has a mature Iceberg
runtime and remains compatible with Airflow 2.10's Python 3.10 image.

## Usage

```sh
cp .env.example .env
make up
docker compose ps
make create-tables
```

The separate smoke test creates/replaces `crypto.smoke_test`, reads it back through the
Iceberg catalog, prints `SMOKE_TEST_ROW_COUNT=3`, and exits non-zero if the
count differs. Triggering the same job from Airflow is available through the
manually scheduled `spark_iceberg_smoke_test` DAG.

`make clean` removes containers and all named volumes, including MinIO objects
and the Airflow metadata database.
