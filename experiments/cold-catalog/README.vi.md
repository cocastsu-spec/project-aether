# Aether | Catalog 1 triệu Box chưa chạy
**Kết luận:** tạo và đọc đủ 1.000.000 bản ghi tĩnh, không tạo 1.000.000 desktop. Thử nghiệm C11 độc lập trên Linux, không phải bản Rust, chưa tích hợp vào Aether. Không thay đổi cấu hình sản phẩm.

## Chạy lại ngoại tuyến
Giải nén ZIP vào thư mục riêng có quyền ghi trên Linux 64 bit, có gcc, GNU stat, Python 3.11+ và hệ thống tệp hỗ trợ renameat2(RENAME_NOREPLACE). Chạy ngay trong thư mục đã giải nén:

    sha256sum -c SHA256SUMS
    python3 replay_overlay.py

Script biên dịch bằng gcc -std=c11 -Wall -Wextra -Werror -O2. Mỗi lượt dùng thư mục tạm mới ngay cạnh script, không dùng /tmp. Tệp tạm tự dọn; không cần quyền root. Kết quả đi ra stdout dưới dạng JSONL. Cần khoảng 33 MB dung lượng trống, không tính thư mục tạm của trình biên dịch. Không chạy trong thư mục đồng bộ công khai. Dữ liệu là giá trị tổng hợp.

## Kết quả đo
Linux x86_64, gcc 14.2, Python 3.12.16, overlayfs. Giữ lại cả ba lượt replay trên overlayfs, không chọn lượt nhanh nhất. Các phép thử ban đầu để kiểm tra công cụ không thuộc bộ số này; /tmp ở máy này là tmpfs nên không dùng làm số liệu ổ đĩa.

| Lượt | Tạo và công bố (ms) | Riêng đồng bộ + công bố (ms) | Quét xác minh (ms) | p95 đọc lẻ nóng (µs) | p99 (µs) | Max (µs) |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 69,559 | 8,915 | 48,865 | 0,722 | 0,884 | 124,892 |
| 2 | 59,656 | 11,510 | 56,849 | 0,805 | 0,957 | 66,733 |
| 3 | 56,930 | 9,560 | 49,552 | 0,717 | 0,898 | 88,435 |

- Tạo **một tệp bất biến**, lô 2.048 hàng, 64 KiB bộ đệm, fsync(file), đóng, renameat2 không ghi đè và fsync(thư mục) một lần sau cùng. Bao gồm mở tệp, mã hóa, CRC32, ghi và công bố; không tính khởi động tiến trình, không phải 1 triệu giao dịch fsync riêng. Tỷ lệ giữa hàng đầu và cuối chưa được đo. Xác nhận syscall thành công và mở lại bằng tiến trình khác, **không kiểm thử mất điện hay khởi động lại máy**. Không cam kết tính bền vững của hạ tầng cloud.
- Trên mỗi lượt, tiến trình C mới kiểm tra đúng kích thước, header và nội dung dự kiến từng byte của cả 1.000.000 hàng. Sau đó 10.000 truy cập vị trí khác nhau theo bước nguyên tố cùng nhau với N. Đo pread + tính hàng mong đợi và so khớp sau khi quét toàn bộ, cache nóng, không đo đọc lạnh/IPC/API/giao diện. Mọi lượt có SHA-256 tệp c6a01b74821964b044d35f63a3a1b8bf531eccf6047af4b7c9072acd035b1de5.
- Python cũng kiểm tra độc lập mọi trường và CRC32 của cả 1 triệu hàng trên lượt 1 bằng struct + zlib. Trên tệp tạm của lượt 1, thử lần lượt làm hỏng header, đổi một bit dữ liệu ở hàng cuối, cắt một byte. Trả mã 3 cho cả ba lỗi như mong đợi. Đây là kiểm tra dữ liệu mẫu, không phải chống giả mạo hoặc xác thực.
- Cao nhất qua ba lượt: VmHWM C sau exec 756 KiB khi ghi, 908 KiB khi đọc; PSS lấy mẫu cuối ghi 242 KiB, cuối đọc 398 KiB. Giữ cả ru_maxrss thô (cao nhất 11.776 KiB, đã có ở boot trước phép đo trong chương trình C; có thể tính cả giai đoạn trước exec). Số đo /proc có sai số. Không cộng các tiến trình ghi/đọc chạy nối tiếp. Xem JSONL để đối chiếu.
- Không nhìn thấy /sys/fs/cgroup; chưa có số tổng của cả nhóm kể cả cache tệp và phần kernel. VmHWM/PSS không tính toàn bộ chi phí này, bộ gọi Python hoặc trình biên dịch. **Chưa xác minh trần 100.000.000 byte RAM tổng**. Tệp 32.004.096 B, chiếm 32.006.144 B theo st_blocks, không đồng nghĩa với RAM. Không tính trạng thái riêng của ứng dụng, dữ liệu người dùng hay màn hình nào vào các bản ghi. Chỉ một khung RGBA thô 1024×640 cho mỗi desktop đã tương đương 2,62 TB nếu có 1 triệu desktop lưu khung riêng.
- Tài liệu gốc: https://docs.kernel.org/filesystems/proc.html và https://docs.kernel.org/admin-guide/cgroup-v2.html. Khi có cgroup v2 được cấp riêng, kiểm tra memory.peak cùng memory.stat, memory.events, swap và toàn bộ tiến trình phục vụ trong cùng nhóm. memory.max có thể vượt tạm thời và OOM không phải đạt kiểm thử.

## Định dạng và đường tích hợp Rust đề xuất (chưa triển khai)
Header 4.096 byte: AETHCOLD, version, độ dài hàng, số hàng, CRC32 của 20 byte đầu rồi đệm 0. Mỗi hàng 32 byte: slot, owner_ref, task_ref, profile_ref, generation, lease_epoch (6 × u32 little-endian), desired và observed (2 × u8), reserved (u16), CRC32 (u32) tính trên 28 byte đầu. Địa chỉ hàng = 4096 + slot × 32. Các ref thực tế phải dẫn đến kho dữ liệu được kiểm soát; trong phép đo này chúng chỉ là số, không bao gồm kho đó.

Trong Rust dùng [u8; 32] và to_le_bytes, đọc theo vị trí với bộ đệm giới hạn. Không tạo timer, task, thẻ UI, thread, thư mục hay worker cho hàng chưa chạy. Chỉ tạo trạng thái hoạt động khi được cấp ngân sách; kiểm tra chủ sở hữu, generation và epoch trước mọi thao tác. Không dùng slot làm credential và không cho generation/epoch quay vòng. Khi chuyển sang ghi thường xuyên cần journal dung lượng giới hạn, gộp commit, xác nhận sau sync, checkpoint và phục hồi sau lỗi, phân trang danh sách, ghi lại trạng thái UNKNOWN khi mất xác nhận. Chưa đo những phần này. Không dùng kết quả này làm giới hạn phiên chạy đồng thời.


## So sánh thêm 3 kích thước lô
Chạy riêng bằng `python3 -B compare.py`. Script chỉ thay hằng B trong bản sao cục bộ, giữ nguyên 1 triệu hàng, CRC32, fsync, rename và fsync thư mục. Ba lượt xoay 256 → 2048 → 8192, 2048 → 8192 → 256 và 8192 → 256 → 2048. So SHA-256 đủ 9/9 tệp bằng nhau. Đây là phép thử tạo riêng, không thay các số liệu xác minh độc lập trong replay_overlay.py.

| Hàng/lô | Bộ đệm | Tổng tạo, trung vị (ms) | Khoảng quan sát (ms) | VmHWM ghi tối đa (KiB) |
|---|---:|---:|---:|---:|
| 256 | 8 KiB | 63,271 | 62,121–69,443 | 700 |
| 2.048 | 64 KiB | 75,773 | 67,844–98,773 | 752 |
| 8.192 | 256 KiB | 59,227 | 58,911–75,747 | 948 |

Lô 256 cho bộ đệm nhỏ nhất; lô 8.192 có trung vị thấp nhất ở phép so sánh này. Không khẳng định nhanh hơn ổn định: chỉ 3 mẫu mỗi cấu hình, có dao động và không kiểm soát tải máy, cache hay chờ I/O. Riêng trung vị 2.048 ở đợt replay chính là 59,656 ms, khác đáng kể với 75,773 ms tại đây. Không thay mặc định sản phẩm từ những con số này.

