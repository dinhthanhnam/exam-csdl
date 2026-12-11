# Dữ liệu benchmark công khai

[20261208_230238_day_mixed_heavy](20261208_230238_day_mixed_heavy/) là lượt A/B chính thức với body 8 KiB.

- `manifest.csv` ghi cấu hình và lịch tải đã khóa.
- `day_intervals.csv` chứa 48 dòng kết quả và số liệu Prometheus theo interval.
- `day_summary.csv` chứa P95 toàn lượt tính từ giao dịch thành công, tách đọc và ghi.

Notebook [mô phỏng 24 giờ](../notebooks/mo_phong_24_gio.ipynb) đọc trực tiếp các CSV này. Xem [phương pháp đo](../DAY_RUN.md) để diễn giải số liệu.

[Lượt chỉ INSERT A/B](20261209_000609_write_cost/) chứa CSV tổng hợp, log pgbench và counter WAL. Xem [mục 3.5](../reports/WRITE_COST.md).

Execution plan của truy vấn đọc 100 tin mới nhất cho hội thoại 1, thu ngoài thời gian đo tải: [A – Parallel Seq Scan](20261208_230238_day_mixed_heavy/A/plan.txt) và [B – Index Scan](20261208_230238_day_mixed_heavy/B/plan.txt).
