# Giới hạn đã biết

- **Độ trễ.** DAG khởi chạy lúc 00:10 UTC sau khi ngày đóng, cộng thời gian
  tải, tính và thử lại. Biểu đồ giờ cũng làm mới theo lịch ngày. Đèn kết nối
  phản ánh truy cập dịch vụ. Hãy đọc ngày dữ liệu để đánh giá độ mới.
- **Phạm vi.** Chỉ Binance Spot BTCUSDT. Quy tắc cố định, không huấn luyện ML.
  Thiếu lịch sử làm các chỉ báo để trống và xu hướng mặc định SIDEWAYS.
  Đồng thuận không đo xác suất sinh lời. Các mức hỗ trợ và kháng cự là
  cụm cực trị lịch sử, có thể đã bị giá vượt qua.
- **Khớp lệnh.** Phí mặc định 0,1% mỗi chiều. Không mô phỏng spread,
  trượt giá, khớp từng phần, hạn mức lệnh hay tác động thị trường. Giá mở
  UTC hôm sau xuất hiện trước khi lịch 00:10 chạy. Kết quả giả định có
  thể khớp ở giá đó, không chứng minh khả năng giao dịch thật.
- **Mẫu.** Kết quả tuần dừng ở Chủ nhật gần nhất. Chỉ một giao dịch toàn kỳ
  trong lần đo, đoạn test âm. Tách thời gian không loại bỏ rủi ro chọn
  quy tắc. Không có kiểm chứng trên tài sản khác hoặc thị trường khác.
- **Vận hành.** Mỗi DAG có giới hạn riêng. Không cho hai DAG sửa cùng dữ
  liệu đồng thời. Mỗi bảng và mỗi tệp JSON được cập nhật riêng. Nếu job
  lỗi giữa chừng, API có thể thấy dữ liệu thuộc hai lần xuất. Chạy lại
  từ bước lỗi và kiểm tra ngày trong summary, báo cáo và audit.
- **Quy mô.** Driver thu lịch sử 1h/1d vào bộ nhớ. Chia đợt nếu lịch sử dài.
  Mỗi lần MERGE có thể tạo snapshot mới dù số dòng không đổi. Chưa kiểm
  thử dung lượng dài hạn, khôi phục sau mất ổ hoặc triển khai nhiều máy.
- **Môi trường.** Thông tin đăng nhập mẫu chỉ dùng cục bộ. Không công khai
  các cổng Compose với cấu hình mặc định. Trong lần đo vẫn có cảnh báo
  `Unclosed S3FileIO instance` ở Iceberg. Chưa xác nhận ảnh hưởng dài hạn.
