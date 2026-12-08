# Báo cáo

Báo cáo pilot mới nằm trong `20261208_161147_A_read__20261208_161348_B_read/`. Tạo lại từ thư mục chatbench:

```bash
.venv/bin/python report_read.py 20261208_161147_A_read 20261208_161348_B_read
```

P95 tính nearest-rank trên transaction thành công và gồm schedule lag. Mỗi bên warmup 15 giây, đo 60 giây ở cùng 5 TPS, 2 client. Đây là một cặp pilot, chưa lặp AB/BA; cache và tác vụ nền có thể khác nhau. Dữ liệu Prometheus thô lưu trong từng run, là số liệu toàn VM, không quy trực tiếp cho PostgreSQL.
