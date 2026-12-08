# CSDL benchmark VM

Tài liệu và kết quả thí nghiệm: [chatbench/README.md](chatbench/README.md).

## Cấu hình

- VM `exam-csdl-db`: Ubuntu Server 24.04, KVM, 4 vCPU, 8 GiB RAM, đĩa 40 GiB.
- Pin vCPU lên CPU host `2,6,3,7` (hai nhân vật lý cùng bốn luồng).
  Pinning giới hạn nơi VM chạy; host vẫn có thể dùng các CPU này. Chưa thiết lập
  CPU isolation độc quyền trên host.
- Mạng NAT libvirt `exam-csdl`, bridge `virbr-exam`, host `192.168.123.1`,
  VM `192.168.123.10`, MAC `52:54:00:ce:cd:10`.
- PostgreSQL 17 chạy Docker trong VM, publish `192.168.123.10:5432`.
  Database `csdl_bench`, user `bench_admin`. HBA chỉ cho phép host bridge và localhost.
- TCP proxy HAProxy chạy Docker trên host: `127.0.0.1:5000` và Tailscale
  `100.98.160.116:5000` chuyển tới
  `192.168.123.10:5432`. Cấu hình trong `postgres-proxy/`; tự chạy lại cùng Docker.
  Máy khác trong tailnet có quyền truy cập có thể kết nối qua địa chỉ Tailscale.
- Node exporter chạy systemd trong VM, `192.168.123.10:9100/metrics`.
- Prometheus chạy Docker Compose trên host, `http://127.0.0.1:9090`, scrape mỗi 5s,
  giữ dữ liệu tối đa 7 ngày hoặc khoảng 3 GB.
- pgbench 16 chạy trực tiếp trên host, kết nối PostgreSQL 17 qua giao thức PostgreSQL.
  Binary được trích từ package Ubuntu chính thức; không cài PostgreSQL server trên host.

## Triển khai

```bash
cd /home/emnamit/HVNH-Master/exam-csdl
sudo bash setup-host.sh
./deploy.py
```

`setup-host.sh` chỉ dùng repository Ubuntu có chữ ký, không thay đổi các nguồn APT
bên thứ ba đang cấu hình. Script thêm user vào nhóm `libvirt` và `kvm`;
`deploy.py` sử dụng `sg libvirt` nên không cần đăng xuất để tạo VM.

Image Ubuntu được tải qua HTTPS và đối chiếu SHA256 từ cùng nguồn chính thức.
VM và mạng tự khởi động cùng host. PostgreSQL và Prometheus có restart policy;
node exporter chạy bằng systemd. Cấu hình cloud-init chỉ chạy lần đầu của VM.

File chứa mật khẩu: `vm/.env`, `vm/.pgpass`; SSH key riêng và known_hosts trong
`.state/`. Các file này được bỏ qua bởi Git; không chia sẻ thư mục `.state` hoặc
`vm/cloud-init` vì seed cloud-init cũng chứa mật khẩu.

## Kiểm tra và benchmark

```bash
./benchmark.sh check
./benchmark.sh init 10
./benchmark.sh run 4 2 30
PGHOST=127.0.0.1 PGPORT=5000 ./benchmark.sh check
PGHOST=100.98.160.116 PGPORT=5000 ./benchmark.sh check
curl -fsS http://192.168.123.10:9100/metrics
curl -fsS http://127.0.0.1:9090/api/v1/targets
```

`init` tạo lại bảng pgbench trong database benchmark; không dùng với database khác.
Scale 10 tạo khoảng một triệu dòng accounts. Kết quả tải thực tế còn phụ thuộc
CPU/disk và các dịch vụ khác trên cùng host.

SSH vào VM:

```bash
ssh -i .state/id_ed25519 -o UserKnownHostsFile=.state/known_hosts lab@192.168.123.10
sudo docker compose --project-directory /opt/exam-csdl ps
sudo cloud-init status --long
```

Quản lý từ host:

```bash
sg libvirt -c 'virsh -c qemu:///system dominfo exam-csdl-db'
sg libvirt -c 'virsh -c qemu:///system shutdown exam-csdl-db'
sg libvirt -c 'virsh -c qemu:///system start exam-csdl-db'
docker compose -f prometheus/docker-compose.yml ps
docker compose -f postgres-proxy/docker-compose.yml ps
```

Node exporter cung cấp số liệu hệ điều hành của VM. Muốn theo dõi chỉ số nội bộ
PostgreSQL cần bổ sung postgres exporter.

## Kết quả xác minh ngày 08/12/2026

- VM chạy KVM, 4 vCPU/8 GiB; PostgreSQL 17.12 healthy.
- Host kết nối và truy vấn PostgreSQL thành công; target Prometheus `exam-csdl-vm` UP.
- Đã khởi tạo pgbench scale 10 (1.000.000 accounts).
- Chạy thử 10 giây, 4 client/2 thread: 9.270 transaction, 0 lỗi,
  khoảng 930 TPS, latency trung bình 4,3 ms. Đây chỉ là kiểm tra nhanh.
- Đã reboot VM, xác nhận boot ID thay đổi và các dịch vụ tự hoạt động lại.
