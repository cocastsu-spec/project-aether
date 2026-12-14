# Aether RC2 · bộ xét cấp tài nguyên (thử nghiệm)

**Đã kiểm** logic xét cấp đồng thời trong một tiến trình điều phối, dùng số liệu RC1 của ứng dụng Qt offline 1024 × 640. **Chưa nối vào Fleet, UI hoặc bộ phục hồi**; đây không phải quota của hệ điều hành, không buộc ứng dụng tuân thủ mức đã tính, không chứng minh số desktop tối đa. Không áp dụng cho Firefox, desktop tùy ý hay tác vụ không tin cậy. Không thay đổi host, không có daemon.

## Chạy độc lập

Trong thư mục này, trên Linux có Python 3.10+ và procfs:

```sh
/usr/bin/python3 -B -m unittest test_admission -v
/usr/bin/python3 -B demo.py
```

12 kiểm thử dùng ngân sách giả lập và nhiều luồng đồng bộ. Demo đọc thông tin host, mô phỏng một lần xét cấp rồi in JSON. Nếu tài nguyên không đủ, việc từ chối là bình thường. Không có ứng dụng thật nào được demo khởi chạy. Mức cao nhất **đã thử trong benchmark RC1** là 4 tiến trình ứng dụng ở chế độ không quay; không phải giới hạn hay công suất ổn định. Cảnh 26 mục chỉ kiểm sổ kế toán bằng dữ liệu giả.

## Hiệu chuẩn

Dữ liệu gọn `rc1.json` đã kèm sẵn, không cần tải RC1. Nếu muốn đối chiếu với ZIP RC1 gốc:

```sh
/usr/bin/python3 -B calibrate.py /path/to/Aether-Linux-Preview-RC1.zip | cmp - rc1.json
```

Bộ tính từ chối ZIP không đúng SHA-256 đã ghim, kiểm tra 8 báo cáo gốc, nguồn trước/sau, cấu hình, backend và trạng thái. Đơn vị: MiB và phần nghìn lõi CPU (1000 mCPU = 1 lõi). Đây là **trọng số lập kế hoạch**, không phải số đo công suất hay bảo đảm:

| Trạng thái | MiB | mCPU | Tiến trình ước tính | Bề mặt | Bộ mã hóa |
|---|---:|---:|---:|---:|---:|
| Khởi động | 84 | 1198 | 6 | 1 | 0 |
| Đã sẵn sàng | 84 | 48 | 6 | 1 | 0 |
| Quay 10 fps, cộng thêm | 44 | 314 | 2 | 0 | 1 |

RAM: gấp đôi mức lớn hơn giữa mức tăng PSS theo từng lần khởi động và PSS tổng chia N ở các mốc workload không quay. CPU khởi động: 1,25 lần tỉ lệ CPU-thời gian lớn nhất giữa hai mốc khởi động. CPU đang dùng: gấp đôi mức trung bình ngắn cao nhất chia N. Video: gấp đôi chênh lệch giữa cực đại có quay và cực tiểu không quay sau quy đổi từng box. Quá trình làm tròn chi tiết ở `calibrate.py`. Có thể bỏ sót đỉnh tải giữa các mốc; chưa hiệu chuẩn tốc độ khác, kích cỡ khác hoặc khởi động hàng loạt thực. Dung lượng tệp do bên điều phối dự toán, không suy đoán từ video ngắn.

## Hợp đồng tích hợp

1. Chỉ một supervisor tạo `Ledger(fleet_limit)`. Dùng giới hạn theo chính sách, không dùng số máy cố định. Mỗi lần xét cấp đưa vào `Reading` mới gồm đồng hồ đơn điệu, phần tài nguyên còn trống sau khi giữ dự phòng, mức sử dụng của từng box, cờ áp lực và các chiều chưa biết. Các số liệu phải do supervisor thu thập, không nhận từ worker. Thiếu số liệu tin cậy cho một box thì bỏ mục quan sát tương ứng để trừ toàn bộ dự trù. Không cộng trùng PID, CPU, RAM dùng chung hoặc video vào nhiều box. Mẫu không đồng bộ với số liệu headroom không được ghi có.
2. Gọi `begin(box, generation, reading, disk_mib=...)` trước khi khởi chạy. Sau khi có frame đầu hợp lệ, gọi `ready(ticket)`. Ước lượng theo từng chiều: tổng max(dự trù, thực dùng) không vượt chính sách; tổng max(0, dự trù − thực dùng) không vượt phần trống đã trừ thực dùng. Không nhận số đo đã lỗi thời, số đo lệch thế hệ hay yêu cầu bảo đảm CPU/GPU. Khi ngân sách co lại, hoãn việc mới chứ không tự ý hủy box đang chạy. Từ chối `Denied` trả các lý do ở `reasons`.
3. Trước khi quay, gọi `start_video(ticket, reading, disk_mib=...)` và giữ **phiếu video mới**. Chỉ giải phóng bộ mã hóa bằng `finish_video(video_ticket, finalized=True)` sau khi đã xác nhận kết thúc. Giữ dự trù dung lượng bản quay đến khi box được thu hồi (hoặc chuyển tệp sang phần lưu trữ riêng đã có kế toán). Khi chưa xác nhận, dùng `finalized=False`.
4. Khi dừng, chỉ dùng `retire(ticket, scope_empty=True)` sau xác nhận tiến trình, hồ sơ và hiện vật đã được dọn hoặc chuyển sang ngân sách lưu trữ. Nếu chưa rõ, gọi với `False`: sổ giữ phần dự trù và báo `CLEANUP_PENDING`. Thử lại xác nhận an toàn; phiếu cũ không được thu hồi thế hệ mới. Giữ khóa trong thao tác kế toán, không gọi GUI, I/O hay đợi tiến trình dưới khóa.
5. Sổ nằm trong RAM, không chống nhiều broker hay tự khôi phục nếu broker chết. Khi khởi động lại cần đối chiếu và phục hồi phần đã giữ trước khi nhận yêu cầu mới. Không dùng phiếu ngẫu nhiên thay phân quyền chủ sở hữu. Chưa kết nối `rc2-recovery`.

Demo dùng mức CPU nghỉ quan sát trong khoảng 100 ms, trừ dự phòng, xét giới hạn cgroup hữu hạn nếu thấy, dùng dung lượng trống phân vùng hiện tại. Không thấy controller PID thì ghi UNKNOWN, ngân sách số tiến trình chỉ là chính sách. Số bề mặt và bộ mã hóa là trọng số phần mềm, không phải GPU. Không có cgroup được tạo, không có cam kết quota cứng hay dự báo tải lâu dài.
