# Phương pháp kiểm thử lịch sử

## Khớp lệnh

[Job Spark](../src/spark_jobs/run_backtest.py) ghép giá ngày và tín hiệu
1d theo `open_time`. Mỗi ngày đã đóng phải có đúng một tín hiệu, cùng phiên
bản trên cả chuỗi, không trùng hay đứt ngày. Lần chạy tuần giới hạn đến hết
Chủ nhật theo UTC. [Bộ mô phỏng](../src/analytics/backtest.py) dùng các mặc định sau.

| Tham số | Giá trị |
|---|---|
| Vốn ban đầu | 10.000 USDT |
| Phí mỗi chiều f | 0,001 (0,1%) |
| Trễ | 1 ngày, tối thiểu 1 |
| Train | 70% đầu theo thời gian, làm tròn xuống |
| Vị thế | Một vị thế mua, toàn bộ tiền, không vay |

Quyết định khi đóng nến t chỉ có thể khớp tại giá mở cửa t+1 hoặc muộn hơn
theo cấu hình. Khi đang giữ tiền, BUY mua số BTC bằng tiền / (giá mở × (1+f)).
Khi đang giữ BTC, SELL thu về số BTC × giá mở × (1−f). HOLD và các lệnh
trùng trạng thái không phát sinh giao dịch. Mọi lệnh khớp ngoài kỳ đều bị bỏ.
Cuối kỳ, vị thế còn mở được thanh lý theo giá đóng cuối sau phí (FINAL_CLOSE).
Mua và nắm giữ mua ngay tại giá mở đầu kỳ và bán ở giá đóng cuối kỳ, cùng phí.

## Cách đọc kết quả

- Vốn cuối ngày là tiền mặt hoặc số BTC × giá đóng. Phí thoát được trừ
  khi bán. Sụt giảm tối đa là max(1 − vốn / đỉnh vốn tính đến ngày đó),
  gồm cả vốn ban đầu. Không đo sụt giảm nội ngày.
- Lợi nhuận r = vốn cuối / vốn đầu − 1. Quy năm theo (1+r)^(365/số ngày) − 1.
  Lãi trung bình mỗi giao dịch là trung bình cộng của các tỷ suất ròng.
- Mỗi cặp mua và bán hoàn tất tính một giao dịch. Tỷ lệ thắng đếm lãi ròng
  dương chia số giao dịch. Profit factor bằng tổng lãi chia độ lớn tổng lỗ,
  để NULL khi không có lỗ. Nếu không giao dịch, tỷ lệ thắng và lãi trung bình
  cũng để NULL.
- Chạy riêng toàn kỳ, train và test. Mỗi đoạn khởi động với tiền mặt,
  không chuyển lệnh hay vị thế qua ranh giới. Chỉ báo vẫn dùng quá khứ sẵn có.
  Do đó không cộng số giao dịch hoặc lợi nhuận hai đoạn để suy ra toàn kỳ.
  Khi chiến lược kém mua và nắm giữ, trường `note` ghi rõ.

## Kết quả thực đo đến Chủ nhật 20/12/2026

Dùng v1-T3 và các mặc định trên, không tìm kiếm tham số. Mỗi dòng độc lập.

| Đoạn | Từ – đến (UTC) | Ngày | Giao dịch | Lợi nhuận | Mua và giữ | Sụt giảm tối đa |
|---|---|---:|---:|---:|---:|---:|
| all | 21/11/2025 – 20/12/2026 | 395 | 1 | +3,98% | −46,50% | 12,25% |
| train | 21/11/2025 – 23/08/2026 | 276 | 1 | +6,23% | −10,46% | 1,61% |
| test | 24/08/2026 – 20/12/2026 | 119 | 1 | −3,87% | −40,37% | 12,25% |

Đoạn test lỗ. Chỉ một giao dịch toàn kỳ nên không thể suy ra độ tin cậy
từ tỷ lệ thắng 100%. Mô hình giả định khớp toàn bộ ở giá niêm yết, bỏ qua
trượt giá, spread, thanh khoản và độ trễ xử lý. Xem [giới hạn](limitations.md).
Đây không phải lời khuyên đầu tư.
