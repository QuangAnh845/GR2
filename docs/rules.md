# Chỉ báo và tín hiệu BTCUSDT

## Mốc dữ liệu

`open_time` là nhãn **đầu** nến UTC. Chỉ dùng giá trị sau khi nến đóng.
Ví dụ nến ngày 20/12 có thể tạo quyết định để khớp sớm nhất tại giá mở cửa
ngày 21/12. Cửa sổ thiếu dù chỉ một phút bị loại. Mã tính theo thứ tự
tăng dần của các nến hoàn tất trong cùng khung 1h hoặc 1d. Spark đọc lịch
sử từ đầu để dựng lại trạng thái đệ quy, rồi ghi lại từ ngày bị ảnh hưởng.
Một khoảng thiếu không được tự điền. Kiểm tra audit trước khi diễn giải kết quả.

## Công thức

| Giá trị | Cách tính và mốc bắt đầu |
|---|---|
| EMA(N) | Trung bình cộng N giá đóng đầu tiên, sau đó EMA trước + 2/(N+1) × (giá mới − EMA trước). Dùng N = 20, 50, 200. |
| RSI(14) | Trung bình Wilder của phần tăng và độ lớn phần giảm trong 14 biến động. Khởi tạo bằng SMA, sau đó hệ số 1/14. Từ nến 15, RSI = 100 × tăng / (tăng + giảm), bằng 50 nếu cả hai bằng 0. |
| MACD | EMA12 − EMA26 từ nến 26. Đường tín hiệu là EMA9 của các MACD hợp lệ từ nến 34. Histogram bằng MACD trừ đường tín hiệu. |
| Bollinger | SMA20 ± 2 độ lệch chuẩn tổng thể của 20 giá đóng, chia phương sai cho 20. |
| ATR(14) | Wilder 14 trên true range. Nến đầu dùng high − low. Sau đó lấy max(high − low, abs(high − close trước), abs(low − close trước)). |
| Volume SMA20 | Trung bình khối lượng BTC của 20 nến gần nhất, gồm nến đang xét. |

Giá trị số chưa đủ mẫu là NULL. Xu hướng tăng đòi hỏi close > EMA50 > EMA200
và EMA50 tăng **hơn** 0,1% so với 5 nến trước. Xu hướng giảm đảo cả hai
điều kiện. Còn lại là SIDEWAYS, kể cả khi chưa đủ lịch sử.

Đỉnh và đáy phải cao hoặc thấp hơn hẳn ba nến mỗi bên. Chỉ công bố tại
lúc đóng nến thứ ba bên phải. Trong 200 nến xác nhận gần nhất, gom các
mức theo giá tăng dần trong phạm vi 0,5% so với mức thấp nhất mỗi nhóm.
Lấy trung bình từng nhóm và chọn tối đa ba nhóm mỗi phía theo số lần xuất
hiện, ưu tiên giá thấp hơn nếu bằng nhau.

## Quy tắc v1-T3

Mặc định chạy trên nến ngày. Mỗi hàng trong bảng bỏ một phiếu. Khi thiếu
đầu vào bắt buộc, quy tắc không cộng điểm và không tính vào tử số đồng thuận.

| Quy tắc | +1 | −1 | 0 |
|---|---|---|---|
| EMA20 và EMA50 | EMA20 cao hơn | EMA20 thấp hơn | Hai đường bằng nhau |
| Giá đóng và EMA200 | Giá ở trên | Giá ở dưới | Bằng nhau |
| RSI | RSI tăng và vẫn dưới 30 | RSI giảm và vẫn trên 70 | Các trường hợp khác, gồm đúng 30 hoặc 70 |
| Histogram MACD | Dương và tăng | Âm và giảm | Các trường hợp khác |
| Bollinger | Vượt dải trên khi tăng | Thủng dải dưới khi giảm | Trong dải, chạm dải hoặc thiếu xác nhận xu hướng |

Nếu hai EMA đổi thứ tự kể từ nến trước (kể cả từ bằng nhau), lý do ghi
nhận giao cắt mới. Không cộng thêm phiếu. Khi tổng điểm khác 0, khối lượng
vượt SMA20 xác nhận chiều của tổng điểm và chỉ thêm lời giải thích.

Với ngưỡng T từ 1 đến 5, tổng ≥ T cho BUY, tổng ≤ −T cho SELL, còn lại
HOLD. Mặc định T = 3. Đồng thuận là số phiếu khớp quyết định (+1, −1
hoặc 0 tương ứng) trên 5. Không diễn giải con số này thành xác suất sinh lời.

Đối chiếu [mã tính](../src/analytics/indicators.py), [quy tắc](../src/analytics/signals.py)
và [kiểm tra cắt lịch sử](../tests/test_history_cutoff.py). Test so sánh toàn
bộ chỉ báo, xu hướng, nhãn, điểm, số phiếu, lý do và phiên bản tại chín
mốc, bao gồm giai đoạn khởi tạo EMA200. Phạm vi kiểm tra là chuỗi hàm Python.
