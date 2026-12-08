# Cặp đo đọc chuẩn bị lại

- Mục đích: kiểm tra pipeline và so sánh ở cùng tải, không tìm giới hạn hệ thống.
- A: chỉ mục nền; B: thêm `messages_history_idx`. Cùng dữ liệu 1.127.054 messages, workload chỉ đọc.
- Mỗi lượt: uniform 1–5000, 5 transaction/giây mục tiêu, 2 clients, 60 giây, ngưỡng 2.000 ms, prepared protocol; trước đó warmup 15 giây cùng cấu hình. Plan đại diện lấy ngoài lượt đo.
- A chạy trước B; B được tạo index trước warmup. Đây vẫn chỉ là một cặp pilot, chưa có lặp AB/BA. CPU/I/O đo toàn VM và rate 30 giây, không quy cho riêng PostgreSQL; không diễn giải spike là chi phí câu đọc.
