# ChatBench

- `sql/`: DDL schema và index cho phương án B.
- `workloads/`: các câu SQL cho pgbench.
- `run.sh`: chạy tải; xem tham số tại [WORKLOADS.md](WORKLOADS.md).
- `seed.py`: sinh dữ liệu vào schema trống.
- `fetch_prometheus.py`, `log_to_csv.py`: lấy metrics và chuyển log.
- `runs/`: kết quả từng lượt, gồm metadata, log, CSV và plan liên quan.
- `backups/`: baseline A; `restore-baseline.sh` dùng để khôi phục schema.
- `reports/`: CSV và biểu đồ từ `visualize.py`, có hướng dẫn chạy lại.
- `notebooks/`: notebook phân tích và trực quan A/B.
- [MEASUREMENT.md](MEASUREMENT.md): yêu cầu đo; [PROGRESS.md](PROGRESS.md): nhật ký thực hiện.

Database: `csdl_bench`; schema: `chatbench`. Thư mục backup, run và thông tin kết nối cục bộ được loại khỏi Git.

Hướng dẫn chạy mô phỏng 24 giờ: [DAY_RUN.md](DAY_RUN.md).

Dữ liệu lượt A/B chính thức được lưu trong [public/](public/README.md) và có thể mở trực tiếp bằng [notebook](notebooks/mo_phong_24_gio.ipynb).

- [Mục 3.5: chi phí ghi của index](reports/WRITE_COST.md).
