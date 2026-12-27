# GR2 · BitScope

BitScope phân tích BTCUSDT giao ngay trên Binance. Airflow nạp nến phút
vào MinIO, Spark tổng hợp trong Iceberg và xuất dữ liệu cho FastAPI.
Dashboard tiếng Việt hiển thị giá đóng, xu hướng, tín hiệu theo quy tắc,
kiểm thử lịch sử và báo cáo HTML.

**Dữ liệu cập nhật theo ngày UTC.** Đây không phải lời khuyên đầu tư.
Kết quả quá khứ không đảm bảo hiệu quả trong tương lai.

## Khởi động từ bản clone mới

Cần Git, Docker với Compose v2, kết nối đến Binance và các nguồn tải
image. Lần kiểm tra dùng Docker Desktop trên Windows, khoảng 7,65 GiB RAM
cho Docker. Các lệnh sau dùng Bash. Trên PowerShell có thể dùng
`Copy-Item .env.example .env` thay cho `cp`.

```bash
git clone --branch ui https://github.com/QuangAnh845/GR2.git
cd GR2
cp .env.example .env
docker compose up -d
docker compose ps -a
```

Chờ 7 dịch vụ báo healthy và 2 container init thoát mã 0. Sau đó tạo bảng.

```bash
docker compose exec -T spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 --conf spark.driver.host=spark-master --conf spark.driver.bindAddress=0.0.0.0 /opt/spark/scripts/create_tables.py
docker compose exec -T airflow-scheduler airflow dags list
```

Nếu có GNU Make, `make create-tables` gọi cùng lệnh Spark. Khi cập nhật
image cũ, dùng `docker compose up -d --build`. Đổi cổng trong `.env` nếu
có xung đột. Các tài khoản mặc định chỉ dùng cho máy cá nhân.

## Sử dụng

1. Vào [Airflow](http://localhost:18080) với tài khoản mặc định
   `airflow` và mật khẩu `airflow`. DAG `bitcoin_daily_pipeline` chạy
   lúc 00:10 UTC để xử lý ngày vừa đóng. Chờ lần chạy tự động kết thúc.
2. Chọn **bitcoin_backfill → Trigger DAG**. Điền `start_date` và
   `end_date` theo YYYY-MM-DD, tính cả hai đầu. Chọn 400 ngày liên tục
   trước ngày mới nhất. Ví dụ đã kiểm tra là 2025-11-21 đến 2026-12-25.
   Theo dõi trạng thái trong Grid. Không bật catchup cho cùng khoảng.
3. Chạy DAG ngày của Chủ nhật gần nhất trong chuỗi để có kiểm thử tuần.
   Chạy lại ngày mới nhất bằng **Clear** toàn bộ task trong đúng lần chạy.
   [Runbook](docs/runbook.md) có lệnh, cách xem log và kiểm tra số dòng.
4. Mở [BitScope](http://localhost:18084). Chọn khung 1 giờ hoặc 1 ngày,
   xem lý do của tín hiệu và mở tab Kiểm thử hoặc Báo cáo. Kiểm tra
   [ngày dữ liệu](http://localhost:18084/api/summary) nếu web đã kết nối
   nhưng thiếu dữ liệu. Xem các tệp trong [MinIO](http://localhost:19001).

`docker compose down` dừng hệ thống và giữ volume. `make clean` xóa cả
volume chứa dữ liệu và metadata.

## Ảnh chụp từ dữ liệu thật

![Dashboard ngày 26/12/2026 với nến ngày, EMA, RSI, MACD và tín hiệu](docs/images/dashboard.png)

![So sánh chiến lược và mua rồi nắm giữ đến ngày 20/12/2026](docs/images/backtest.png)

## Kết quả kiểm tra ngày 27/12/2026

| Hạng mục | Đã xác minh | Chưa xác minh hoặc giới hạn |
|---|---|---|
| Clone, Compose và DDL | Bản clone nhánh ui, volume riêng, 7 dịch vụ healthy, 12 bảng | Có cache image và đổi cổng host để tránh trùng với GR2 đang chạy |
| Backfill | 400 ngày thực, 576.000 phút, đủ 400 audit PASS | Gọi trực tiếp các bước của pipeline, chưa chạy trọn 400 ngày bằng một lần trigger bitcoin_backfill |
| DAG ngày 26/12/2026 | Scheduler chạy hai lần sau backfill, mỗi lần 8 task thành công, 1 skipped đúng lịch | Thứ Bảy không chạy nhánh Chủ nhật. Job tuần chạy riêng |
| Idempotency | Số dòng cả 12 bảng giữ nguyên. Đủ 401 ngày, 577.440 phút riêng biệt | Không so sánh từng byte của các snapshot |
| Tính nhân quả | Tính lại chỉ báo và tín hiệu với lịch sử cắt tại 9 mốc, kết quả giống hệt | Kiểm tra hàm Python trên fixture, chưa kiểm chứng mọi nguồn dữ liệu ngoài hệ thống |
| Web và báo cáo | Chrome, 7 yêu cầu API trả 200, 401 báo cáo HTML và 5 JSON đúng schema | Chưa kiểm thử trình duyệt khác hoặc tải đồng thời nhiều người |
| Backtest | 395 ngày, một giao dịch, +3,98% toàn kỳ, −3,87% ở đoạn test | Không đủ giao dịch để kết luận về hiệu quả. Chưa mô phỏng trượt giá |
| Test | 46 test đạt trên máy. Ba nhóm cần container chạy riêng đạt 5 test Airflow và 2 test Spark | Còn cảnh báo thư viện, xem biên bản |

[Biên bản tích hợp](docs/integration.md) có số đếm từng bảng, lỗi đã sửa,
lỗi còn lại và khác biệt giữa cấu hình mặc định với lần chạy thực tế.

## Chạy test

Trong môi trường Python riêng, cài các phụ thuộc và chạy pytest. Chạy
ba nhóm cần Airflow hoặc Spark trong container tương ứng.

```bash
python -m pip install -r src/ingest/requirements.txt -r src/reports/requirements.txt -r src/web/requirements.txt pytest httpx
python -m pytest -q -rs tests
docker compose exec -T airflow-scheduler python /opt/spark/tests/test_bitcoin_dags.py
docker compose exec -T spark-master /opt/spark/bin/spark-submit --master 'local[2]' /opt/spark/tests/test_iceberg.py
docker compose exec -T spark-master /opt/spark/bin/spark-submit --master 'local[2]' /opt/spark/tests/test_ohlc.py
```

## Tài liệu

- [Kiến trúc và dịch vụ](docs/architecture.md) · [Mô hình dữ liệu](docs/data_model.md)
- [Vận hành](docs/runbook.md) · [Schema JSON và API](docs/api_schema.md)
- [Chỉ báo và quy tắc](docs/rules.md) · [Phương pháp backtest](docs/backtest.md)
- [Giới hạn đã biết](docs/limitations.md) · [Kết quả tích hợp](docs/integration.md)
