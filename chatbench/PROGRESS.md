# Nhật ký ChatBench

## 08/12/2026 — Bước 1: database và schema

- Handoff được điều chỉnh: VM 4 vCPU, 8 GiB RAM. Phạm vi hiện tại chỉ tạo database và schema.
- Kết nối từ host tới PostgreSQL VM `192.168.123.10:5432`, user `bench_admin`; server PostgreSQL 17.12.
- Kiểm tra trước: database `chatbench` chưa tồn tại. Chọn database và schema đều tên `chatbench`, tách khỏi database `csdl_bench` có dữ liệu pgbench trước đó.
- Tiến hành tạo database, ba bảng và chỉ mục nền theo phương án A; chưa tạo chỉ mục B và chưa nạp dữ liệu.
- Hoàn tất: database `chatbench` do `bench_admin` sở hữu; schema `chatbench` gồm `users`, `conversations`, `messages`. Đã kiểm tra khóa chính, hai khóa ngoại, CHECK của role và bốn chỉ mục (ba PK cùng chỉ mục danh sách hội thoại). DDL: `sql/schema.sql`.
- Bước tiếp theo: thiết kế bộ dữ liệu nhỏ tái lập và manifest; chưa thực hiện benchmark ChatBench.

## Điều chỉnh theo yêu cầu

- Chốt dùng database có sẵn `csdl_bench`, schema `chatbench`.
- Đã kiểm tra database `chatbench` vừa tạo không có dữ liệu hoặc kết nối, tạo lại schema trong `csdl_bench` và xóa database `chatbench` rỗng. Các bảng pgbench có sẵn được giữ nguyên.

## Seed dữ liệu mẫu

- Script `seed.py` dùng Python standard library và `psql COPY` trong một transaction; chỉ chạy trên ba bảng trống. Seed cố định `20261208`.
- Đã nạp 100 users, 500 conversations, 51.814 messages. Hội thoại ID 1–10 là tập nóng dành cho workload sau này; các hội thoại còn lại có 1–180 tin, tập nóng 500–800 tin. Hai tin liên tiếp chia sẻ timestamp; nội dung lấy ngẫu nhiên 5, 25 hoặc 100 từ.
- Đã đồng bộ identity sequence và ANALYZE. Chưa chạy workload ChatBench. Chạy lại bằng `python3 exam-csdl/chatbench/seed.py` sau khi chủ động làm trống ba bảng; script không tự xóa dữ liệu.

## 08/12/2026 — Tạo lại dữ liệu quy mô lớn

- Theo yêu cầu, xóa riêng schema `chatbench` và dữ liệu seed cũ; tạo lại schema bằng `sql/schema.sql`. Database `csdl_bench` được giữ lại.
- Cập nhật seed cố định 20261208: 1.000 users, 5.000 conversations; mỗi hội thoại có 150–300 messages, riêng 10 hội thoại nóng có 500–800 messages. Như vậy đảm bảo ít nhất 1 triệu messages; không tạo index lịch sử.
- Nạp và kiểm tra thành công: 1.000 users, 5.000 conversations, 1.127.354 messages; conversation ngắn nhất 150 tin, dài nhất 726 tin. Bảng messages chỉ có index khóa chính; sequence đã đồng bộ và ANALYZE đã chạy.
- Lưu ý bộ này không có conversation dưới 100 tin; nếu cần kiểm thử phân trang cho hội thoại ngắn theo handoff thì cần bổ sung sau.

## Bổ sung hội thoại ngắn

- Đã chọn conversation ID 50, 392, 553, 757, 814 (mỗi hội thoại ban đầu 150 tin), giữ 90 tin mới nhất và xóa 60 tin cũ của mỗi hội thoại.
- Tổng còn 1.127.054 messages; đã chạy ANALYZE. Đây là điều chỉnh thủ công sau seed; chạy lại `seed.py` không tự tái tạo điều chỉnh này.
- Bộ dữ liệu hiện dùng tạm để tiếp tục, chưa chốt là bộ chính thức cho benchmark.

## Yêu cầu đo bổ sung

- Đã ghi kế hoạch A/B cùng tải và bằng chứng cần thu thập tại `MEASUREMENT.md`.
- Kịch bản tăng tải chỉ chuẩn bị; chưa được chạy cho đến khi Nam duyệt và phần cơ bản ổn.

## Thiết kế kịch bản pgbench

- Đã tạo script đọc trang đầu, ghi, trang kế tiếp và danh sách hội thoại; runner hỗ trợ đọc, ghi, hỗn hợp 80/20, lựa chọn uniform/hot và `-R`, lưu metadata cùng raw log. Hướng dẫn và giới hạn hiện tại tại `WORKLOADS.md`.
- Smoke test A chỉ đọc: 1 client, 2 TPS mục tiêu, 3 giây, 6 transaction, không lỗi. Đây là kiểm tra kỹ thuật, không phải kết quả so sánh.
- Thử một câu ghi với ROLLBACK: thành công; sequence PostgreSQL vẫn tăng một giá trị vì sequence không rollback, không thêm dòng. Với conversation 1, trang kế có đủ 100 ID tương ứng thứ tự 101–200; conversation 50 có 90 tin.
- Chưa tạo index B, chưa chạy pilot A/B, chưa có snapshot/restore baseline hoặc pipeline thống kê/WAL/Prometheus. Phần quá tải vẫn chờ duyệt.

## Chạy thử đọc A và lấy Prometheus

- Run `20261208_152651_A_read`, 08:26:51–08:27:21 UTC ngày 08/12/2026: đọc đều, 5 TPS mục tiêu, 2 client, 30 giây, latency limit 2.000 ms. 142 giao dịch thành công, 0 lỗi, 0 bị bỏ, 4,734 TPS, latency trung bình 93,800 ms; p95 nearest-rank 175,048 ms trên 142 mẫu thành công, bao gồm schedule lag.
- Prometheus target `exam-csdl-db` UP; thu 7 điểm mỗi metric, bước 5 giây, trong đúng khoảng start/end ở metadata. CPU trung bình 15,27%, cao nhất 28,41%; RAM khả dụng trung bình khoảng 7,05 GiB; vda đọc trung bình 0 B/s, ghi trung bình khoảng 4.002 B/s. CPU/I/O dùng rate cửa sổ 30 giây nên các điểm đầu có thể bao gồm thời gian trước lượt chạy.
- Lưu `p95.csv`: lấy trường latency (microsecond) của 142 dòng thành công `script_no=0`, sắp tăng, chọn hạng ceil(0,95 × 142) = 135; giá trị 175.048 microsecond = 175,048 ms. Với `-R`, số này bao gồm schedule lag.
- Đã chuyển log transaction sang `transactions.csv` bằng `log_to_csv.py`: 142 dòng dữ liệu. Runner sẽ tự chuyển đổi cho lượt sau; log gốc `transactions.*` giữ lại để đối chiếu.
- Lưu metadata, summary, raw log, `prometheus.json`, `prometheus.csv` trong `runs/20261208_152651_A_read`; `fetch_prometheus.py` dùng lại được với run_id. Đây là kiểm tra kỹ thuật, chưa phải so sánh A/B. Chưa chạy tải ghi/hỗn hợp vì chưa có baseline/restore.

## Baseline A

- Đã chụp schema `chatbench` bằng pg_dump 17.12 custom format vào `backups/baseline_A.dump`, kèm SHA256. Trước dump xác nhận 1.000 users, 5.000 conversations, 1.127.054 messages. Lượt chạy vừa rồi chỉ đọc, không thay đổi dữ liệu. Backup giữ cả sequence và index hiện tại.
- Đã kiểm tra archive bằng pg_restore xuất SQL vào /dev/null, chưa thử restore thực tế. `restore-baseline.sh` khôi phục riêng schema chatbench; phải dừng writer trước khi chạy. Đây là khôi phục logic, không khôi phục cache hay trạng thái vật lý VM.

## Chạy thử đọc B

- Tạo `messages_history_idx`, ANALYZE; plan đại diện `runs/20261208_154839_B_read/plan_conversation_1.txt` xác nhận Index Scan. Trước chạy kiểm tra 1.127.054 messages.
- Run `20261208_154839_B_read`: cùng A, 5 TPS mục tiêu, 2 client, 30 giây, phân bố uniform, ngưỡng 2.000 ms. Thành công 143, lỗi 0, bỏ 0; trung bình 1,516 ms, p95 nearest-rank 1,863 ms. A trước đó trung bình 93,800 ms, p95 175,048 ms (142 mẫu).
- Đã lưu log gốc, transactions.csv, p95.csv và Prometheus JSON/CSV trong thư mục run B. Một cặp chạy ngắn chưa kiểm soát cache/warmup, thứ tự hay nhiễu; không coi là kết luận hiệu năng chính thức. Hiện index B vẫn tồn tại.

## Trực quan hóa thử nghiệm

- Tạo `visualize.py` dùng pandas/matplotlib; xuất CSV tổng hợp, CSV cửa sổ và PNG/SVG cho cặp A/B đọc trong `reports/read_pilot/`.
- Thử cửa sổ 10 giây, tối thiểu 20 mẫu p95; giữ giống A/B. Cửa sổ thiếu mẫu để trống, WAL chưa có để trống. Chi tiết cách chạy và giới hạn trong `reports/README.md`.
- Rà soát I/O sau phản hồi: B có spike ghi vda khoảng 7,92 MiB/s lúc 08:48:40 UTC, `rate[30s]` làm spike hiện gần 1,59 MiB/s qua nhiều điểm. Chưa xác định nguồn ghi; đây là toàn VM, không gán cho truy vấn. Đổi biểu đồ RAM sang % không sẵn có, I/O sang KiB/s và so p95 bằng trục log.

## Chạy lại đọc A/B

- Warmup 15 giây mỗi bên, đo 60 giây, cùng 5 TPS, 2 client, uniform, timeout 2.000 ms. Sau khi tạo index B chờ 35 giây trước warmup. Plan A parallel sequential scan; B index scan.
- A: 295 thành công, 0 lỗi/bỏ, trung bình 100,452 ms, p95 190,194 ms. B: 295 thành công, 0 lỗi/bỏ, trung bình 1,491 ms, p95 1,933 ms. Một cặp pilot, chưa đủ để kết luận chính thức.
- Run ID theo timestamp giờ Bangkok, phương án và workload. `run.sh auto ...` tự tạo ID. Raw log và Prometheus giữ theo từng run; biểu đồ so sánh mới trong `reports/20261208_161147_A_read__20261208_161348_B_read/`.
- Đã tạo và chạy notebook `notebooks/so_sanh_doc_ab.ipynb` từ dữ liệu hai run; lưu sẵn bảng và biểu đồ trong notebook. Kernel sử dụng `.venv` của chatbench.
- Chuẩn bị notebook Plotly tương tác và đề xuất kịch bản 5 phút trong `SCENARIOS.md`: đọc đều, đọc tập trung, ghi và hỗn hợp. Đây là phương án pilot đề xuất; chưa chạy mới, chưa xác nhận restore và WAL.
- Theo yêu cầu, đã xóa log ba lượt thử cũ 15:23, 15:26 và 15:48 cùng notebook matplotlib cũ. Những kết quả lịch sử ghi phía trên được giữ trong nhật ký nhưng không còn file run tương ứng. Giữ cặp đo 16:11/16:13 và hai lượt warmup liên quan.

## Mô phỏng 24 giờ

- Đã thêm `run_day.sh`, `day_report.py` và notebook Plotly. Smoke A/B giờ 00 và 11, mỗi interval 5 giây, cả bốn interval hợp lệ. Baseline được khôi phục nguyên tử trước mỗi phương án.
- Smoke cho thấy pgbench có thể thoát sớm khi lịch không còn lượt gửi. Runner chính giữ nhịp theo đồng hồ monotonic và lưu riêng thời điểm pgbench thoát. Công thức và lệnh tái lập tại `DAY_RUN.md`.
- Pilot 20 giây tại 5 TPS đạt A 4,858 TPS, B 4,880 TPS, không lỗi hoặc bỏ. Khóa peak 5 TPS cho cặp `20261208_173510_day_mixed`. Kiểm tra nhánh báo lỗi/thiếu bằng bản sao log smoke.
- Cặp `20261208_173510_day_mixed` hoàn tất 24/24 mỗi bên, 48/48 interval khớp log và có Prometheus hợp lệ. Mỗi bên 483 đọc và 736 ghi thành công, không lỗi hoặc bỏ. B có 1 lượt thành công trễ. P95 đọc A/B 118,544/3,860 ms, ghi 8,670/6,089 ms. Đây là một cặp ở tải đã chọn, chưa lặp BA hoặc tách WAL câu ghi. Đã chạy notebook và lưu output.

- Đã rà và render lại bảy biểu đồ notebook 24 giờ. P95 đọc/ghi dùng trục log, đủ 24 điểm mỗi đường. Đối chiếu 96 giá trị P95 theo giờ với log gốc.

## Pilot payload lớn

- Bắt đầu pilot 10 TPS, mixed 40/60, 45 giây mỗi bên với body 8 KiB và baseline giống nhau. Giữ bộ kết quả 5 TPS để đối chiếu.
- Pilot nặng A đo 45 giây: 461 giao dịch thành công, 10,24 TPS theo slot, 0 lỗi/trễ/bỏ. CPU VM 34,87%, đọc vda 1.501 KiB/s và ghi 223,3 KiB/s trong 40 giây giữa 9 mẫu. Body 8.192 byte, quan hệ 9.623 MB. Đây là số đo A; B được dựng riêng từ cùng baseline.
- Pilot nặng hoàn tất cả A/B. B: 461 giao dịch, 10,24 TPS, CPU VM 4,20%, đọc vda 1.635,5 KiB/s, ghi 425,1 KiB/s, P95 đọc 61,823 ms, P95 ghi 6,509 ms. A: P95 đọc 186,396 ms, P95 ghi 69,446 ms. Mỗi bên 218 đọc và 243 ghi, không lỗi/trễ/bỏ. Cả hai có 9 mẫu Prometheus phủ 40 giây. Dừng sau pilot theo yêu cầu.

- Snapshot VM sau pilot B: `heavy-post-pilot-b-20261208-222246`, external qcow2, disk-only quiesced. Chưa đo restore.

- Snapshot `heavy-baseline-a`: xóa 243 dòng pilot B, đưa identity về ID kế tiếp 1127356 và bỏ index lịch sử. Kiểm tra còn 1.127.054 messages. Chưa thử restore.

- Đã dọn tám thư mục kết quả cũ theo yêu cầu. Lượt đầy đủ tiếp theo sẽ là bộ số liệu chính. Snapshot và baseline được giữ.

## Lượt chính heavy từ snapshot

- Run `20261208_230238_day_mixed_heavy`: 24/24 mỗi bên, cùng lịch 1–10 TPS, 20 giây/slot, hai client. A và B dùng overlay riêng từ mốc `heavy-baseline-a`, không dựng lại body. Lịch ngẫu nhiên và seed ghi trong `DAY_RUN.md`.
- Mỗi bên 2.318 thành công gồm 921 đọc và 1.397 ghi. Không lỗi, trễ hay bỏ. Prometheus hợp lệ 24/24 mỗi bên. P95 đọc A/B 181,619/63,916 ms, ghi 38,308/8,386 ms. Từ đầu slot A đến hết slot B khoảng 17 phút. Notebook render từ số đo gốc.

- Hoàn tất cặp chỉ INSERT 8 KiB tại 10 TPS, 570 INSERT mỗi bên. WAL đúng câu INSERT từ pg_stat_statements và kết quả tại `reports/WRITE_COST.md`. Đã chuyển extension về schema chatbench sau đo.
