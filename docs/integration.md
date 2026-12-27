# Biên bản tích hợp ngày 27/12/2026

## Môi trường và trình tự thực tế

Windows, PowerShell, Docker Desktop Linux (16 CPU, khoảng 7,65 GiB RAM cho
Docker). Bắt đầu bằng `git clone --single-branch -b ui` từ GitHub tại
`00a6a79`. `git status` sạch. Nhánh mặc định main chưa có toàn bộ pipeline.
Đã sửa mã trong bản clone khi kiểm tra, không chạy lại từ một máy trắng
sau commit cuối.

| Bước | Kết quả quan sát |
|---|---|
| Sao chép .env.example thành .env và chạy docker compose up -d | Mã thoát 0. Cả 7 dịch vụ healthy. minio-init và airflow-init cùng thoát 0. Có dùng cache image cục bộ. |
| Khởi tạo | spark-submit chạy scripts/create_tables.py trên master standalone, mã 0. SHOW TABLES trả 12 bảng crypto. |
| Scheduler lúc khởi động | Tự chạy ngày 26/12/2026 trước backfill. DAG thành công. Không dùng lần này làm mốc đối chiếu. |
| Backfill BTCUSDT 1m | 21/11/2025 – 25/12/2026, đủ 400 ngày. Binance trả 576.000 nến. Không dùng dữ liệu giả. Đọc lại Parquet và ghi audit PASS 400/400. |
| Tổng hợp | Trong khoảng backfill có 115.200 nến 5m, 9.600 nến 1h và 400 nến 1d. Tính lại chỉ báo và tín hiệu đến ngày gần nhất đã nạp. |
| Kiểm thử tuần | Chạy job run_backtest riêng cho Chủ nhật 20/12. Có 3 đoạn trong backtest_results. [Kết quả và giới hạn](backtest.md). |
| DAG ngày mới nhất | Clear toàn bộ task hai lần liên tiếp cho cùng logical date 2026-12-26T00:10:00Z. Đợi lần thứ nhất thành công, đếm dòng rồi mới Clear lần hai. |
| MinIO và web | 401 Parquet, 401 JSON kiểm định hợp lệ và 401 HTML theo ngày. Cả 5 JSON gốc đúng schema. Hai bản latest.html trùng từng byte với báo cáo 26/12. |
| Chrome | Trang tổng quan, 1h, 1d, backtest, danh sách và báo cáo 26/12 mở được. Bảy yêu cầu API trả 200. Giá đóng 49.345,75 USDT, HOLD, điểm −1, đồng thuận 2/5. |

Để tránh ghi đè GR2 đang chạy, dùng project Compose `gr2audit00a6` và
volume mới. Chỉ đổi tên project và cổng host bằng biến môi trường. MinIO
API/console dùng 29000/29001, Spark master/worker 28082/28083, Airflow
28080 và web 28084. Giữ nguyên thông tin đăng nhập trong cấu hình mẫu.

Đợt lịch sử dùng sáu luồng gọi `ingest_day(..., preserve_unchanged=True)`
rồi gọi `validate`, chạy tuần tự các stage của `src/spark_jobs/pipeline.py`
qua spark-submit từ airflow-scheduler và gọi `report`. Hai đầu khoảng được
tính. Chưa đo một lần chạy duy nhất của DAG bitcoin_backfill cho cả 400 ngày.
DAG ngày được thực thi bởi scheduler thật. Các job đọc mã từ bind mount.

## Đối soát ngày 26/12

Run ID `scheduled__2026-12-26T00:10:00+00:00`. Ngày chạy thực tế 27/12 UTC.
Lần A từ 13:44:46 đến 13:46:42, lần B từ 13:47:10 đến 13:49:11.
Cả hai có 8 task thành công. Task run_backtest bị bỏ qua đúng lịch thứ Bảy.
Đối chiếu bằng SHOW TABLES và COUNT trên từng bảng, loại view tạm.

| Bảng crypto | A | B | Chênh lệch |
|---|---:|---:|---:|
| bitcoin | 577440 | 577440 | 0 |
| bitcoin_ohlc_5m | 115488 | 115488 | 0 |
| bitcoin_ohlc_1h | 9624 | 9624 | 0 |
| bitcoin_ohlc_1d | 401 | 401 | 0 |
| bitcoin_indicators | 10025 | 10025 | 0 |
| bitcoin_levels | 10025 | 10025 | 0 |
| bitcoin_signals | 401 | 401 | 0 |
| pipeline_audit | 401 | 401 | 0 |
| backtest_results | 3 | 3 | 0 |
| indicators | 0 | 0 | 0 |
| signals | 0 | 0 | 0 |
| backtest | 0 | 0 | 0 |

Ba bảng cuối thuộc schema cũ. Kiểm tra thêm 577.440 open_time riêng biệt,
từ 00:00 ngày 21/11/2025 đến 23:59 ngày 26/12/2026. Tất cả 401 dòng audit
đều PASS, min và max cùng bằng 1.440. Audit ngày cuối giữ checked_at
`2026-12-27 13:38:04.674236 UTC` sau cả hai lần. Có 7 BUY, 27 SELL và
367 HOLD. Phép đo kiểm tra số dòng và các thống kê trên, không chứng nhận
mọi trường hay mọi snapshot giống nhau ở cấp byte.

## Lỗi đã sửa và cách kiểm chứng

- Bước nạp quét toàn bảng tìm trùng sau từng ngày. Gom MERGE và audit theo
  đợt, vẫn kiểm tra nhãn ngày của từng đường dẫn, phút bị thiếu và trùng
  toàn bảng. Test Iceberg nạp chồng hai ngày qua ranh giới tháng hai lần,
  sau đó xóa một phút và xác nhận đúng mốc thiếu 12:34.
- Hai executor hết Java heap khi Iceberg FanoutWriter mở nhiều bộ ghi
  Parquet. Spark tự khôi phục lần đầu. Tắt fanout trong DDL và áp dụng cho
  catalog kiểm tra. Nạp lại 576.000 phút và dựng OHLC, chỉ báo, mức giá
  trong catalog Hadoop tạm ở local[2], heap 1 GiB. Đúng số dòng, không
  hết heap. Chưa lặp lại lần ghi 400 ngày vào catalog JDBC hoàn toàn trống.
- Biểu đồ 200 nến ngày có nhãn giá che vạch chia và ký hiệu tín hiệu chồng
  lên nhau. Đổi hình ký hiệu, giãn theo chiều dọc và ẩn nhãn trục xung đột.
  Chrome xác nhận đủ 34 dấu, không chồng nhau ở 320, 390 và 1440 px.
- File .env xuất hiện trong git status sau bước setup. Đã thêm vào .gitignore
  và xác nhận bằng git check-ignore. Bổ sung hướng dẫn setup và đối soát còn thiếu.

## Vấn đề còn lại

- Spark vẫn cảnh báo `Unclosed S3FileIO instance` và test local có cảnh báo
  socket. Chưa xác định nguyên nhân hay ảnh hưởng trong nhiều tuần vận hành.
- Starlette TestClient phát cảnh báo API AnyIO cũ. Chưa thay bộ phiên bản.
- Scheduler có thể xuất bản kết quả ít lịch sử trong lần khởi động đầu.
  Cần nạp lịch sử và chạy lại ngày mới nhất theo [runbook](runbook.md).
- Xem [các giới hạn](limitations.md) về khớp lệnh và cập nhật từng tệp.
