# Kịch bản pilot dài hơn

Các thông số sau là đề xuất để kiểm tra, chưa phải thông số chính thức và không phải thử quá tải.

| Kịch bản | Workload | Truy cập | Mục tiêu ban đầu |
|---|---|---|---|
| Đọc đều | Đọc 100 tin mới nhất | uniform 1–5000 | `-R 5`, 2 clients |
| Đọc tập trung | Đọc 100 tin mới nhất | hot 1–10 | `-R 5`, 2 clients |
| Chỉ ghi | Một INSERT | uniform 1–5000 | `-R 5`, 2 clients |
| Hỗn hợp | 80% đọc, 20% ghi theo trọng số | uniform 1–5000 | `-R 5`, 2 clients |

Mỗi lượt đo dự kiến 5 phút, warmup 30 giây, ngưỡng `-L 2000` ms, 3 lần lặp, luân phiên AB/BA. Từng cặp A/B giữ cùng `-R`, client, thời lượng, tỷ lệ, baseline và cách warmup. Prometheus scrape 5 giây; thử cửa sổ biểu đồ 30 giây, tối thiểu 20 mẫu thành công cho p95 mỗi loại. Xác nhận từ pilot rồi mới chốt; số lượng thực tế trong hỗn hợp có thể khác tỷ lệ đặt.

Trước các lượt ghi và hỗn hợp, restore cùng snapshot trước từng lượt. Nếu warmup có ghi, restore lại sau warmup rồi áp dụng cùng quy trình warmup không ghi trước đo, hoặc chọn một quy trình khác và cố định cho cả cặp; không để dữ liệu đầu lượt bị cộng thêm lượng ghi không kiểm soát. Script restore hiện chưa được kiểm tra restore thực tế và xóa schema trước khi restore, nên phải kiểm tra trên database thử riêng trước khi dùng cho pilot.

Tải 5 TPS là mức thử thận trọng kế thừa pilot đọc, chưa xác nhận phù hợp cho ghi/hỗn hợp. Cần pilot nhỏ, kiểm tra host pgbench không nghẽn, thống nhất mức tải rồi mới chạy các lượt dài. Thu log, p95 riêng đọc/ghi, lỗi/bỏ/trễ, Prometheus, plan A/B và WAL qua pg_stat_statements; phần WAL hiện chưa được triển khai. Không chạy bài tăng tải quá tải khi chưa được Nam duyệt.
