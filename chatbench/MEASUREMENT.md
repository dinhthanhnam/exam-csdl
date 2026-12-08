# Yêu cầu đo A/B PostgreSQL

## Phạm vi

PostgreSQL và Node Exporter chạy trong VM lab 4 vCPU, 8 GiB RAM. Host chạy pgbench tạo tải và Prometheus thu thập số liệu. Python chỉ tổng hợp log/CSV và vẽ biểu đồ; không dựng API hoặc Python worker tạo tải. Không thay đổi dịch vụ ngoài lab.

## Phần cơ bản — thực hiện trước

- A giữ schema và các chỉ mục nền. B giống A, chỉ thêm B-tree trên `chatbench.messages (conversation_id, created_at DESC, message_id DESC)`.
- Đo ba loại tải: chỉ đọc 100 tin mới nhất của một hội thoại; chỉ ghi một tin nhắn; đọc/ghi hỗn hợp với tỷ lệ cố định.
- Trong mỗi cặp A/B, dùng cùng tốc độ đầu vào mục tiêu `pgbench -R`, số client, thời lượng, dữ liệu đầu lượt và quy trình làm nóng. Không giảm hoặc chỉnh `-R` riêng cho bên chậm hơn.
- Chạy pilot nhẹ để chọn mức tải và xác minh plan B bằng truy vấn đại diện. Lượt có ghi phải khôi phục về cùng baseline trước khi so sánh. Luân phiên thứ tự AB/BA giữa các lần lặp.
- Mục tiêu là đo tác động của chỉ mục ở cùng tải, không phải tìm công suất tối đa của VM.

## Phần mở rộng — chỉ chạy sau khi Nam duyệt và phần cơ bản ổn

- Với từng loại tải, tăng `-R` theo cùng danh sách nấc cho A và B. Chốt trước thời lượng mỗi nấc, độ trễ mục tiêu, tỷ lệ hoàn thành đúng hạn và điều kiện dừng. So sánh tại cùng nấc; lặp quanh ngưỡng nếu cần.
- Không giả định B luôn tốt hơn: đo riêng đọc, ghi và hỗn hợp. Phân biệt không theo kịp tải (trễ, lỗi, bị bỏ) với PostgreSQL thực sự dừng hoặc restart. Không cần làm sập VM.
- Kiểm tra pgbench trên host có phải điểm nghẽn trước khi quy nguyên nhân cho PostgreSQL. Nếu cả hai còn đạt tại nấc cao nhất, báo «chưa quan sát thấy ngưỡng quá tải».

## Bằng chứng và đầu ra

- Mỗi lượt ghi `run_id`, A/B, loại tải, `-R`, số client, tỷ lệ đọc/ghi, lần lặp và thời gian bắt đầu/kết thúc. Giữ log thô pgbench; tách p95 đọc/ghi, kèm số mẫu thành công, thông lượng, lỗi, lượt trễ và bị bỏ. Với tải hỗn hợp, báo cả tỷ lệ thực tế. P95 là độ trễ cả script nhìn từ client.
- Đo WAL trên mỗi lượt ghi thành công, đối chiếu số INSERT với số lượt ghi thành công trước khi tính. Lưu EXPLAIN (ANALYZE, BUFFERS) riêng ngoài lượt đo, dùng cùng truy vấn và tham số đại diện. Chụp `pg_stat_statements` trước/sau để tính chênh lệch calls, block và WAL; đo dung lượng index cùng mốc dữ liệu. WAL toàn instance, nếu thu thập, phải ghi rõ phạm vi riêng.
- Lấy CPU/RAM/I/O VM từ Prometheus theo instance và cửa sổ bắt đầu/kết thúc, gắn `run_id` vào CSV. Ghi nhận nhiễu từ host nếu có bằng chứng.
- Vẽ p95 theo cửa sổ thời gian nếu đủ mẫu; cửa sổ không có lượt thành công để trống, không ghi 0.
- Bàn giao script và lệnh tái lập, baseline/khôi phục, log thô, CSV, biểu đồ và kết luận; tách phần cơ bản với phần mở rộng. Phân biệt kết quả kiểm tra kỹ thuật với tham số đề xuất đo chính thức.
