# 3.5. Chi phí ghi của index lịch sử

Thí nghiệm này dùng tải chỉ INSERT. Hai phương án dùng overlay riêng từ cùng snapshot `heavy-baseline-a`. A giữ các index nền. B thêm `messages_history_idx` trên `(conversation_id, created_at DESC, message_id DESC)`.

Mỗi bên dùng body 8 KiB, hai client, một thread, 10 TPS mục tiêu, 10 giây warmup và 60 giây đo. Cả hai bắt đầu đo với 1.127.155 dòng sau warmup. Dung lượng index được lấy ở cùng mốc 1.127.054 dòng, trước warmup. Chạy CHECKPOINT sau warmup và lấy counter sau checkpoint. Counter checkpoint và mốc reset giữ nguyên trong cửa sổ đo của mỗi bên.

| Chỉ số | A | B | B − A |
|---|---:|---:|---:|
| INSERT thành công | 570 | 570 | 0 |
| TPS do pgbench báo | 9,527 | 9,527 | −0,001 |
| P50 ghi (ms) | 2,952 | 3,203 | +0,251 |
| P95 ghi (ms) | 6,801 | 7,089 | +0,288 |
| Lỗi / bị bỏ | 0 / 0 | 0 / 0 | 0 / 0 |
| WAL câu INSERT (byte/INSERT) | 11.011,31 | 18.061,13 | +7.049,82 |
| WAL full-page images trong lượt | 154 | 692 | +538 |
| Dung lượng index lịch sử (byte) | 0 | 45.760.512 | +45.760.512 |
| Tổng dung lượng các index trên messages (byte) | 50.651.136 | 96.411.648 | +45.760.512 |

WAL/INSERT = Δwal_bytes / Δcalls của đúng câu INSERT trong pg_stat_statements. Cả hai có Δcalls = Δrows = số INSERT thành công = 570 và số dòng tăng 570. Số liệu tách riêng WAL của câu INSERT với WAL của commit và các hoạt động khác. P50/P95 dùng nearest-rank trên giao dịch thành công từ log pgbench, gồm thời gian chờ theo lịch do dùng -R.

Trong cặp này, thêm index tăng 64,0% WAL của câu INSERT và thêm 43,64 MiB index. B cũng ghi thêm 538 full-page images. Mức tăng quan sát được gắn với lượt đo sau checkpoint và cần lặp lại để đánh giá biến thiên. Các số này tách khỏi P95 ghi của tải mixed.

Lệnh tái lập là `./run_write_cost.sh` từ `chatbench/`. [CSV A/B](../public/20261209_000609_write_cost/write_cost.csv), log thô và counter trước/sau nằm trong [thư mục dữ liệu công khai](../public/20261209_000609_write_cost/). Phép đo đã hoàn tất khi extension nằm trong schema benchmark_stats trên cả hai overlay. Sau khi lưu số liệu, extension được chuyển về chatbench trên overlay hiện hành và runner được cập nhật để dùng chatbench cho lần sau.

Nguồn phương pháp: [pg_stat_statements trên PostgreSQL 17](https://www.postgresql.org/docs/17/pgstatstatements.html) và [pgbench trên PostgreSQL 16](https://www.postgresql.org/docs/16/pgbench.html).
