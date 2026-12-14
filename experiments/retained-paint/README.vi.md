# Aether • E: vẽ lại đúng vùng thay đổi trên Qt Notes

**Chưa đạt trần 10 ms.** So với A, E giảm số lần quá 10 ms từ 238 xuống 72 trên 812 chuỗi nhưng ca xấu nhất tăng từ 83,87 lên 130,48 ms. Chỉ kiểm thử app Notes Qt ẩn, một client lập trình sẵn, không phải máy tính hay desktop độc lập. Không sửa sản phẩm.

## Thay đổi

- Nguồn: Aether-Tail10-ABCD.zip (SHA-256 7f22398311c965b6ed8fe55477684c6bfce5796955258edb7eb20c2f87d666a3). Ba đầu vào giữ nguyên: instrumented.py, bench.py và original_hashes.json. make.py kiểm mã băm rồi sinh retained.py, run.py. Mẫu gốc OneApp100: b58135383568aa8f6e0d30c2d67db74d18a924356176f3f971c355c3de39d359.
- A vẽ lại toàn bộ QWidget. E lưu đúng một ảnh màn hình chào trắng nội dung 1024×640, 2.621.440 byte. Mỗi Open vẫn tạo ngay toàn bộ cây điều khiển, khóa, thế hệ và trạng thái; chép ảnh trắng, vẽ mới tiêu đề. Không dựng trước 100 phiên, không hoãn tạo điều khiển sang click đầu. Khi thao tác tiếp trên cùng view/đời, Qt vẽ các điều khiển liên quan và xóa vết con trỏ cũ trước khi vẽ con trỏ mới. Khi chuyển giữa các phiên đã mở, đọc lại hoặc mất dấu, dùng toàn khung. Không dùng bộ ảnh chuẩn để tạo ảnh.
- Chỉ đúng với cây Qt tĩnh này. Không hỗ trợ tự cập nhật nền, animation, đổi cỡ/DPI/theme, cửa sổ nổi, bất kỳ app tùy ý. Khi thêm loại thay đổi mới phải hủy cache hoặc vẽ toàn bộ. Giao thức chỉ có một thao tác đang xử lý, một canvas chung không được cấp cho từng client. Đây không phải ranh giới bảo mật.

## Chứng cứ

Linux x86-64, Python 3.13.5, Qt 5.15.15 offscreen, DejaVu Sans, Fusion. Một tiến trình ứng dụng thực cùng một client kiểm thử qua stdio. Mỗi lượt tích lũy 100 view, tương tác từng view, ba thanh kéo giữ xen kẽ, tái mở một view, trả lại hết tài nguyên thuộc phiên và đợi tiến trình thoát. Ghi tệp bằng write_bytes rồi client đọc lại đúng từng byte UTF-8 trước click tiếp; không kiểm độ bền mất điện/fsync. Không có vòng suy luận mô hình.

1. S0 chạy riêng không đo tốc độ: 641/641 khung đúng cả bản render đầy đủ mới tại chỗ lẫn SHA-256 chuẩn. 101 lần dựng từ nền, 406 vẽ vùng, 134 dự phòng toàn khung. edges.py chạy riêng A và E trên chuỗi bổ sung 50 thao tác (18 lần di chuyển liên tiếp không đổi phiên, Unicode, giới hạn 64 đơn vị, tái mở), giống nhau cả 50. E so thêm với ảnh mới trong app.
2. Đo theo thứ tự A1, E1, E2, A2. Mỗi lần khởi động mới, kiểm băm toàn bộ 2.621.440 byte ở mỗi lệnh trước khi gửi tiếp, không đo lại bản render bóng. Hai bên tổng 2.564 khung, 404 Save, 32 kiểm tra âm (8/lượt: quá sức chứa, sai view, sai đời, mở trùng, quá giới hạn nhập, số thứ tự cũ, ảnh sai, khóa hết hiệu lực sau mở lại). Các chốt kiểm dừng khi sai. Đối chiếu lại offline được băm lưu trong log và 3 ảnh gốc S0; không có bản sao thô của mọi ảnh. Số liệu thay đổi theo tải, không suy ra đảm bảo hay thống kê độc lập từ chỉ 2 lần chạy mỗi bên.
3. Đo từ lúc client bắt đầu yêu cầu đến khi Qt thấy sự kiện kế tiếp trong event filter, sau kiểm tra đúng id/đời/thứ tự, pixel và sau đọc lại tệp khi Save. Không phải hoàn thành thao tác kế tiếp. Open ở đây là mở view trong ứng dụng nóng; tính riêng khởi động tiến trình đến lúc kiểm ảnh gốc (A 374,35/189,55 ms; E 143,63/137,18 ms).

| Chuỗi | n mỗi bên | p50 A→E (ms) | p95 A→E | max A→E | Số >10 ms A→E |
|---|---:|---:|---:|---:|---:|
| Open → click | 202 | 9,53 → 6,25 | 24,49 → 14,59 | 83,87 → 130,48 | 94 → 33 |
| Click → nhập | 200 | 5,63 → 3,87 | 17,61 → 8,69 | 47,18 → 33,55 | 39 → 7 |
| Nhập → Save | 202 | 6,36 → 4,36 | 18,29 → 12,44 | 67,99 → 65,19 | 44 → 18 |
| Save → click | 202 | 7,37 → 5,01 | 20,35 → 11,10 | 55,42 → 100,14 | 60 → 14 |
| Nhả → click | 6 | 7,87 → 4,35 | 21,34 → 4,61 | 21,34 → 4,61 | 1 → 0 |

Tất cả lệnh riêng đến lúc kiểm xong, kể cả không có lệnh tiếp theo: 252→74 lần >10 ms/1.282. Riêng Open đến hết kiểm: 79→24/202, max E 130,116 ms. Giả lập 100 lệnh xếp hàng cùng mốc tại client: 198→197/200 trễ, max 608,47→626,51 ms. Không phải 100 client cùng phát. Thời gian chủ động giữ chuột ít nhất 120 ms không cộng vào độ trễ sau nhả.

Vẽ Open p50 giảm 2,219→0,705 ms; Save 1,141→0,474 ms. Tuy vậy E2 Open #82 mất 122,629 ms sau nhận yêu cầu nhưng trước vẽ, còn vẽ chỉ 0,612 ms. E1 Save #3 mất 68,381 ms trước vẽ, trong đó 12,245 ms ghi, thêm 16,318 ms vẽ. E1 gõ #3 chờ 46,510 ms sau kiểm để thấy sự kiện Save. Không suy diễn phần chưa tách là lỗi cụ thể của CPU hay bộ nhớ. Nên tách thêm thời gian tạo từng điều khiển/polish, xử lý sự kiện và chờ CPU trước khi tối ưu tiếp. CPU ứng dụng cho cả 2 lượt 5,040→3,057 giây, CPU client 5,830→4,482 giây.

## Bộ nhớ

Gộp ứng dụng, ảnh, client và dữ liệu kiểm thử. Đơn vị MB thập phân. Lấy mẫu khi sẵn sàng, sau mỗi chuỗi 1 đến 100, sau giữ, sau burst và sau đóng; không phải đỉnh liên tục hoặc hạn mức kernel. RSS có thể đếm lặp trang dùng chung; PSS phân bổ trang dùng chung. Không có số đo cgroup.

| Mốc | RSS A/E | PSS A/E |
|---|---:|---:|
| Sẵn sàng, chưa có view (lớn hơn trong 2 lượt) | 57,75 / 60,58 | 47,55 / 50,38 |
| Sau mở và dùng view đầu | 58,09 / 60,97 | 47,84 / 50,72 |
| Sau 100 chuỗi, giữ cả 100 view | 71,25 / 68,75 | 61,01 / 58,50 |
| Mẫu cao nhất (sau đóng; còn bộ nhớ giữ lại) | 72,07 / 74,97 | 61,82 / 64,72 |
| Bước tăng lớn nhất trong 100 chuỗi | 0,336 / 0,393 | 0,669 / 0,348 |

Các bước tăng dưới 10 MB trong mẫu, **không** phải ứng dụng chỉ dùng 10 MB hay giới hạn từng phiên thực. Sau loạt chuyển view có cả chi phí vẽ muộn. Tổng VmHWM từng tiến trình E cao nhất 74.977.280 byte, không thay thế đỉnh toàn hệ thống.

## Chạy lại

Từ thư mục giải nén, kiểm tra trước khi tạo thư mục kết quả mới. Cần cùng bản Qt, font và cách kết xuất để khớp băm. Không chạy với -O.

    sha256sum -c SHA256SUMS
    /usr/bin/python3 -IB audit.py > checked.json
    cmp checked.json summary.json

Để đo mới trong thư mục riêng chưa tồn tại:

    mkdir replay
    cp *.py original_hashes.json replay/
    cd replay
    /usr/bin/python3 -IB make.py
    /usr/bin/python3 -IB run.py proof S0
    /usr/bin/python3 -IB trials.py timed
    /usr/bin/python3 -IB edges.py > edges.json
    /usr/bin/python3 -IB audit.py > summary.json

Xem summary.json cho từng lượt, giá trị đuôi và mọi nhóm lệnh, timed/*/*.json cho mốc monotonic_ns chưa làm tròn. proof/*.bgra là 1024×640 BGRA mỗi pixel 4 byte. Không đưa khóa phiên vào báo cáo.

