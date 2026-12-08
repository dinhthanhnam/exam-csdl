# Kịch bản pgbench

Chạy từ `exam-csdl/chatbench`. `run.sh` lưu metadata, tóm tắt và log từng transaction trong `runs/<run_id>/`. Mỗi script tương ứng một transaction pgbench; mixed chọn script đọc/ghi theo trọng số 80/20. Phân bố `uniform` chọn đều ID 1–5000; `hot` chọn đều trong 10 ID 1–10. Hai phân bố cần được so sánh riêng và giữ cùng phân bố trong mỗi cặp A/B.

```bash
./run.sh pilot_A_read A read 2 1 30 2000 1 uniform
./run.sh pilot_A_write A write 2 1 30 2000 1 uniform
./run.sh pilot_A_mixed A mixed 2 1 30 2000 1 uniform
```

Tham số lần lượt: ID duy nhất, A/B, tải, `-R`, clients, giây, ngưỡng trễ ms, lần lặp, phân bố. Các con số trên chỉ là ví dụ pilot, không phải mức đo chính thức. Runner dùng 1 thread, prepared protocol và random seed cố định. Theo thứ tự `-f`, `script_no` cho mixed là 0 đọc, 1 ghi; các lượt đơn có script_no 0. `-L` cùng `-R` cho phép pgbench bỏ giao dịch đã quá hạn trước khi gửi; độ trễ bao gồm thời gian chờ theo lịch. Không tính các dòng bị bỏ hoặc lỗi là mẫu thành công.

`workloads/read.sql` đọc trang đầu; `write.sql` chèn một tin bằng ID hội thoại có sẵn. `conversations.sql` là truy vấn độc lập, chưa nằm trong ba tải chính. `next_page.sql` yêu cầu con trỏ hợp lệ lấy từ baseline, truyền bằng `-D conversation_id=... -D cursor_epoch=... -D cursor_id=...`; cursor_epoch chỉ hỗ trợ timestamp nguyên giây trong bộ seed hiện tại. Không tính thời gian tìm con trỏ vào độ trễ trang tiếp theo.

Phương án A hiện hành không có index lịch sử. Tạo B bằng `psql -f sql/index_b.sql` với cùng cấu hình kết nối; quay về A bằng `DROP INDEX chatbench.messages_history_idx`. Runner kiểm tra tên index, chưa xác minh định nghĩa index hay baseline. Trước mọi cặp A/B cần tự kiểm tra định nghĩa và khôi phục cùng snapshot, nhất là sau lượt ghi và làm nóng có ghi. Seed hiện tại không tái tạo năm hội thoại đã được sửa thủ công: cần dump/restore baseline trước khi chạy so sánh, chưa có script tự động khôi phục.

Sau lượt chạy, lấy dữ liệu VM theo thời gian của metadata bằng `python3 fetch_prometheus.py RUN_ID`. File `prometheus.json` giữ câu PromQL và phản hồi gốc; `prometheus.csv` gồm run_id, metric, timestamp và giá trị. `rate` CPU/I/O dùng cửa sổ 30 giây, vì vậy các điểm đầu có thể bao gồm thời gian trước lượt đo.

Runner thu raw log và metadata; chưa tự thu pg_stat_statements, WAL, EXPLAIN, p95 hay biểu đồ. Chưa chạy pilot so sánh A/B hoặc kịch bản quá tải. Cần bổ sung và xác minh các phần này trước khi kết luận hiệu năng. Tránh xóa log; mỗi run_id chỉ dùng một lần.
