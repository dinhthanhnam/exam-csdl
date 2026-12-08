# Mô phỏng tải 24 giờ

Chạy từ thư mục chatbench. Runner thay thế schema chatbench từ baseline trước từng phương án. Dừng các client ghi khác trước khi chạy. Các run được khóa bằng flock và lưu trong runs theo timestamp giờ Bangkok.

```bash
./run_day.sh smoke 5
./run_day.sh pilot 5
./run_day.sh day 5
python3 day_report.py runs/<tên-thư-mục>
```

Tham số tiếp theo là thời lượng (mặc định 20 giây) và workload (mixed, read hoặc write). Smoke dùng hai giờ 00/11, mỗi giờ 5 giây. Đọc và ghi chọn hội thoại uniform, mix đặt 40/60. Warmup đọc 10 giây mỗi bên trước khi đo.

Tổng trọng số 114, nên số lượt kỳ vọng bằng 228 × peak_tps khi dùng 20 giây. TPS trên biểu đồ là số thành công chia độ dài slot thực. Cột pgbench_tps giữ tốc độ do pgbench báo và có thể dùng mẫu số ngắn hơn khi tiến trình thoát sớm. P95 nearest-rank tính trên log thành công và gồm schedule lag. P95 từng giờ hiển thị khi có ít nhất một mẫu thành công và báo kèm số mẫu. P95 toàn ngày gộp mẫu thô từ các interval hợp lệ, số interval được báo kèm.

Prometheus truy vấn range vector qua instant API để lấy timestamp scrape gốc, sau đó lọc trong UTC của tiến trình. Mốc tiến trình bao gồm kết nối và phần kết thúc của pgbench. CPU và I/O lấy delta counter trên khoảng mẫu quan sát. RAM trung bình phần không khả dụng. Tối thiểu 3 mẫu trải trên xấp xỉ 10 giây, có dung sai 250 ms cho jitter. Khoảng cách mẫu lớn hơn 7,5 giây hoặc reset làm số liệu bị bỏ trống. Các chỉ số này đo toàn VM.

Mở notebooks/mo_phong_24_gio.ipynb bằng kernel .venv để xem báo cáo. Các thư mục run lưu cả stdout/stderr và log thô.

Các cột thời gian: `start_utc` và `end_utc` bao quanh slot. `process_end_utc` là lúc pgbench thoát. Nếu pgbench kết thúc sớm vì không còn lượt được lên lịch, runner đợi đến hết slot bằng đồng hồ monotonic. Nếu tiến trình chạy quá mốc, runner đợi tiến trình kết thúc rồi mới chuyển giờ. `transition_s` là khoảng từ cuối slot đến đầu slot kế. Tốc độ ghi vào manifest giữ một chữ số thập phân.

Nguồn: [PostgreSQL 16 pgbench](https://www.postgresql.org/docs/16/pgbench.html), [Prometheus range vectors](https://prometheus.io/docs/prometheus/latest/querying/basics/#range-vector-selectors), [Prometheus rate và ngoại suy](https://prometheus.io/docs/prometheus/latest/querying/functions/#rate).

## Pilot với payload lớn

`./run_day.sh pilot 10 45 mixed heavy` áp dụng cùng bộ dữ liệu nặng cho A/B và đo một slot cao điểm với tải cố định 10 TPS trong 45 giây. Mỗi body dài 8 KiB, gồm dữ liệu có sẵn và dữ liệu chèn. Profile dùng nội dung tổng hợp và TOAST EXTERNAL để tránh nén nội dung lặp. Một truy vấn trả đủ 100 tin sẽ gửi 800 KiB body, chưa tính cột khác và giao thức. Profile chuẩn vẫn là mặc định. Chạy report với thư mục pilot in ra ở đầu lệnh.

Tải lớn hơn tăng chi phí truyền dữ liệu, CPU và footprint trên đĩa. Counter đọc vda còn phụ thuộc cache. Đối chiếu TPS, lượt trễ/bỏ, CPU và counter trước khi chọn peak cho ngày 24 slot.

## Quy tắc ngẫu nhiên của lượt mixed

- Trong cả 20 giây của slot, mỗi lượt pgbench chọn một trong hai script theo trọng số `read.sql@40` và `write_heavy.sql@60`. Tỷ lệ chọn kỳ vọng là 40% đọc và 60% ghi. Hai client có thể thực hiện đọc và ghi đồng thời; số lượt mỗi loại lấy từ log theo `script_no` (0 đọc, 1 ghi).
- Hai script chọn `conversation_id` đồng đều trong 1–5000 qua `random(1, 5000)`. Profile giờ chỉ đổi tốc độ tổng `-R`; không thay đổi phân bố chọn hội thoại hay mix. Script ghi cũng lấy một ID ngẫu nhiên để sinh body tổng hợp 8 KiB.
- Lịch đến của `-R` do pgbench tạo theo phân bố Poisson. Seed đo là `20261208 + giờ_mô_phỏng`, cùng seed và các tham số pgbench cho A/B. Seed kiểm soát bộ sinh ngẫu nhiên, còn thời gian thực thi và số giao dịch hoàn tất có thể khác.
- Xem [tài liệu PostgreSQL 16 về pgbench](https://www.postgresql.org/docs/16/pgbench.html) cho các tùy chọn `-f`, `-R`, `--random-seed` và hàm `random`.

## Lượt chính từ snapshot

```bash
./run_day.sh day 10 20 mixed heavy_snapshot
python3 day_report.py runs/<run_id>
```

Profile `heavy_snapshot` khởi động A và B bằng hai overlay riêng, cùng dựa trên đĩa đã đóng băng của snapshot `heavy-baseline-a`. Nó xác minh số dòng, sequence, kích thước body mẫu và việc chưa có index lịch sử trước mỗi bên. B tạo index sau kiểm tra. Mỗi bên reboot VM trước warmup. Chế độ này cần quyền quản lý libvirt, ngắt kết nối tới VM trong lúc đổi overlay, giữ lại các overlay cũ và không dựng lại body. Chỉ dùng khi đã dừng client ghi ngoài benchmark. Libvirt trên host từ chối revert trực tiếp snapshot chỉ có đĩa.
