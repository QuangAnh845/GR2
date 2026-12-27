# Vận hành pipeline Bitcoin

Chạy các lệnh PowerShell từ thư mục gốc GR2. Mọi mốc thời gian đều theo UTC.
DAG `bitcoin_daily_pipeline` chạy lúc 00:10 ngày hôm sau. Ví dụ, lần chạy
theo lịch lúc 00:10 ngày 01/02 xử lý nến ngày 31/01. DAG lấy ngày từ
`ds` (logical date), không lấy ngày hiện tại của máy chạy task.

## Khởi động

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up -d
docker compose ps -a
docker compose exec -T spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 --conf spark.driver.host=spark-master --conf spark.driver.bindAddress=0.0.0.0 /opt/spark/scripts/create_tables.py
docker compose exec -T airflow-scheduler airflow dags list
docker compose exec -T airflow-scheduler airflow dags list-import-errors
```

Chờ bảy dịch vụ dài hạn healthy và hai job init thoát mã 0 trước khi
gửi lệnh Spark hoặc Airflow. Nếu đã có image cũ, chạy `docker compose up -d --build`.
Địa chỉ giao diện và tài khoản cục bộ nằm trong
[architecture.md](architecture.md). Kiểm tra DAG đã bật trên giao diện.
Mặc định `BITCOIN_CATCHUP=false`. Để chạy bù toàn bộ lịch từ 01/01/2024,
đặt `BITCOIN_CATCHUP=true` trong `.env`, sau đó chạy lại lệnh
`docker compose up -d airflow-scheduler airflow-webserver`. Để nạp một
khoảng cụ thể, dùng DAG backfill bên dưới. Mỗi DAG cho phép một lần chạy
đang hoạt động. Tránh chạy hai DAG cùng lúc trên các ngày chồng lấn.

## Kích hoạt một ngày

Chọn ngày đã đóng nến. Truyền logical date rõ ràng, vì thao tác Trigger
mặc định dùng thời điểm hiện tại. Nếu đã có lần chạy với cùng logical date,
hãy dùng Clear thay vì tạo lần chạy mới.

```powershell
docker compose exec -T airflow-scheduler airflow dags trigger bitcoin_daily_pipeline --exec-date 2025-01-31T00:10:00+00:00
```

Luồng xử lý tải dữ liệu Binance, đọc lại Parquet để kiểm tra 1.440 phút,
nạp Iceberg, tính OHLC và chỉ báo, tạo tín hiệu ngày, xuất JSON và tạo báo cáo.
Nếu ngày dữ liệu là Chủ nhật, DAG chạy thêm backtest trước khi tạo báo cáo.
Backtest chỉ đọc đến hết Chủ nhật đó và cần lịch sử liên tục. Ngày khác,
trạng thái `skipped` của `run_backtest` là bình thường.

## Nạp lịch sử

Trong Airflow, chọn **bitcoin_backfill → Trigger DAG**, điền `start_date`
và `end_date` theo định dạng YYYY-MM-DD. Hai đầu mút đều được tính.
Ví dụ dưới đây dùng cú pháp truyền JSON của Windows PowerShell 5.1.

```powershell
docker compose exec -T airflow-scheduler airflow dags trigger bitcoin_backfill --conf '{\"start_date\":\"2025-01-31\",\"end_date\":\"2025-02-01\"}'
```

Với PowerShell 7.3 trở lên ở chế độ truyền đối số chuẩn, dùng
`--conf '{"start_date":"2025-01-31","end_date":"2025-02-01"}'`.
Nên chia lịch sử dài thành từng đợt nhỏ, từ cũ đến mới. DAG kiểm tra cả
đợt trước khi nạp và tính lại chỉ báo, tín hiệu từ ngày đầu bị ảnh hưởng.
Chỉ xuất JSON cho các ngày được yêu cầu. Khi sửa lịch sử, mở rộng
`end_date` đến ngày cuối cần xuất lại. Backfill không chạy backtest tuần.
Muốn cập nhật kết quả tuần, chạy lại DAG ngày cho Chủ nhật tương ứng.

Khi mới khởi động, scheduler có thể chạy ngày gần nhất trước khi nạp
lịch sử. Chờ lần chạy đó kết thúc. Ví dụ để tái hiện đợt kiểm tra, chọn
`2025-11-21` đến `2026-12-25` trong bitcoin_backfill. Khi đã đủ lịch sử,
chạy DAG ngày cho Chủ nhật 20/12 rồi chạy lại ngày 26/12. Nếu ngày mới
nhất của hệ thống khác ví dụ trên, hãy chọn khoảng liên tục đến hôm qua
UTC. Tránh khoảng trống giữa lịch sử và ngày mới nhất.

### Bảng tạo trước bản sửa lỗi bộ nhớ

`CREATE TABLE IF NOT EXISTS` giữ thuộc tính cũ. Nếu executor thoát mã 52
với `FanoutWriter` và `Java heap space`, đợi job dừng, rồi chạy đoạn sau
một lần cho các bảng phân vùng hiện có. Bảng tạo mới đã tắt fanout.

```powershell
@'
import sys
sys.path.insert(0, "/opt/spark/scripts")
from create_tables import SCHEMAS
from pyspark.sql import SparkSession
spark = SparkSession.builder.master("local[2]").getOrCreate()
for table, (_, partition) in SCHEMAS.items():
    if partition:
        spark.sql(f"ALTER TABLE crypto.{table} SET TBLPROPERTIES ('write.spark.fanout.enabled'='false')")
spark.stop()
'@ | docker compose exec -T airflow-scheduler python -
```

## Xem lỗi và chạy lại

Mở **Grid → lần chạy → task → Logs**. Tìm `bitcoin_task_failed` để lấy
DAG, task, run_id, khoảng ngày, số lần thử và thông báo lỗi dạng JSON.
Các lỗi tạm thời được thử lại tối đa ba lần, thời gian chờ tăng dần
từ mức cơ sở hai phút, tối đa 30 phút. Dữ liệu sai dừng ngay. Xem
`s3://raw/binance/BTCUSDT/1m/date=YYYY-MM-DD/_validation.json`, đặc biệt
là `errors` và `missing_minutes`. Không tự điền phút thiếu.

```powershell
docker compose exec -T airflow-scheduler airflow dags list-runs -d bitcoin_daily_pipeline
docker compose exec -T airflow-scheduler airflow tasks states-for-dag-run bitcoin_daily_pipeline 2025-01-31T00:10:00+00:00
docker compose logs --tail 100 airflow-scheduler
```

Log chi tiết từng task nằm trong volume `airflow-logs`, dưới
`/opt/airflow/logs/dag_id=<dag>/run_id=<run>/task_id=<task>/attempt=<n>.log`.
Sau khi khắc phục, chọn task lỗi, **Clear → Downstream** trong đúng lần
chạy. Nếu Parquet hỏng, chọn từ `fetch_and_write_raw` để tải lại.
Có thể chạy lại toàn bộ một ngày bằng lệnh sau. Kiểm tra danh sách task
trước khi xác nhận.

```powershell
docker compose exec -T airflow-scheduler airflow tasks clear bitcoin_daily_pipeline -s 2025-01-31T00:10:00+00:00 -e 2025-01-31T00:10:00+00:00
```

Kiểm tra `crypto.pipeline_audit` và các tệp trong bucket `serving`:
`daily/YYYY-MM-DD.json`, `reports/YYYY-MM-DD.json` và
`backtests/weekly-YYYY-MM-DD/summary.json`. Chạy lại cùng ngày dùng lại
các khóa này. Nếu dữ liệu giống hệt, giữ nguyên thời điểm nạp ban đầu.

## Đối soát sau khi DAG thành công

Chạy cùng truy vấn trước và sau khi Clear đúng ngày. Đối chiếu cả số lượng
bảng và số dòng. Chạy loader độc lập sẽ ghi thêm lịch sử audit. Để đo tính
lặp lại của DAG cần chạy lại qua Airflow. Xem [lần đo thực tế](integration.md).

```powershell
@'
from pyspark.sql import SparkSession
spark = SparkSession.builder.master("local[2]").getOrCreate()
spark.conf.set("spark.sql.session.timeZone", "UTC")
for t in sorted(r.tableName for r in spark.sql("SHOW TABLES IN crypto").collect() if not r.isTemporary):
    print(t, spark.table("crypto." + t).count())
spark.sql("SELECT status,count(*),min(rows),max(rows) FROM crypto.pipeline_audit GROUP BY status").show()
spark.sql("SELECT count(*),count(DISTINCT open_time) FROM crypto.bitcoin").show()
spark.stop()
'@ | docker compose exec -T airflow-scheduler python -
```

Vào BitScope, đối chiếu ngày với `/api/summary`, kiểm tra hai khung nến
và mở báo cáo ngày mới nhất. Nếu API trả 404, kiểm tra log `export_serving`
và `generate_report`. Health chỉ kiểm tra khả năng đọc bucket.

## Kiểm tra không cần bật lịch

Lệnh `dags test` thực thi task thật và ghi vào MinIO, Iceberg. Không chạy
đồng thời với lịch tự động trên cùng dữ liệu.

```powershell
docker compose up -d --wait spark-worker
docker compose run --rm --no-deps -T airflow-scheduler python /opt/spark/tests/test_bitcoin_dags.py
docker compose run --rm --no-deps -T airflow-scheduler airflow dags test bitcoin_daily_pipeline 2025-01-31T00:10:00+00:00
```
