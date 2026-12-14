# Aether Visual20: thử giảm bộ nhớ của tiến trình Qt

**Bản thử, không thay mã phát hành.** A là Visual20 gốc, B thay đúng một tệp: `runtime/offline.py`. B đặt các ngưỡng cấp phát của glibc cho worker Qt ở Linux để cho phép trả các vùng tạm lớn cho hệ điều hành. Không sửa bộ cấp quyền, profile, kích thước màn, bộ điều phối, công cụ nhập, chụp ảnh hay cách lưu. Không sử dụng cache chuẩn bị sẵn bên ngoài hoặc app khác trên máy chủ. Không gộp nhiều box vào một tiến trình. Xem bản vá `qt-memory.patch`.

## Kết quả trên Debian, 1024 × 640

Các giá trị bộ nhớ dưới đây là MB thập phân, lấy mẫu đồng bộ ở các mốc của 2 lần chạy độc lập mỗi cấu hình, gồm tiến trình đo/điều phối và 3 tiến trình mỗi box (có cả wrapper). Hai lần đo A và hai lần B theo thứ tự ABBA. PSS phân bổ tỷ lệ các trang dùng chung; cộng RSS có thể đếm lặp chúng. Các giá trị ở từng dòng và từng cột là số lớn nhất quan sát được, không nhất thiết cùng thời điểm. Đỉnh VmHWM của từng tiến trình cộng lại **không** phải đỉnh đồng thời.

| Box cùng tồn tại | PSS A → B | RSS cộng A → B | Tổng VmHWM B | B: trung vị / lớn nhất (ms) |
| --- | ---: | ---: | ---: | ---: |
| 1 | 64,85 → 62,21 | 73,75 → 71,09 | 75,74 | 4,042 / 5,976 |
| 2 | 92,38 → 86,88 | 126,07 → 120,58 | 125,21 | 4,739 / 9,047 |
| 3 | 117,55 → 109,19 | 176,09 → 167,73 | 174,77 | 4,416 / 5,683 |

**Không có bằng chứng trần RAM cứng 100 MB.** Máy đo không có cgroup v2 khả dụng. Không đo được tổng đỉnh tính cả cache tệp, kernel và tiến trình con ngắn hạn; PSS cũng có thể lệch do chương trình khác chia sẻ trang. Cần đưa toàn bộ cấu hình, gồm cả bước khởi tạo và nạp dữ liệu, vào cgroup riêng có kiểm soát swap và đo memory.peak, memory.stat, memory.events. Ở 3 box, ngay cả PSS đã vượt mục tiêu. Ở 2 box, PSS sau tối ưu giảm khoảng 6% nhưng tổng RSS vẫn trên 100 MB. Không dùng số này để tự tăng giới hạn. Nếu cần số liệu bảo thủ cho cấu hình thử, chỉ xem xét một box, chưa cam kết trần. Không có màn hình Windows, desktop native, trình duyệt, ghi hình hoặc mô hình AI trong phép đo.

Mỗi lượt từ 1 đến 3 box, dùng 3 owner riêng và giữ box trước đó đang chạy, nhưng chỉ thao tác trên box mới nhất. Mỗi mức có 7 lần gõ một ký tự rồi Lưu, nhân 2 lần chạy = 14 mẫu mỗi cấu hình. Đo từ trước lệnh gõ đến lúc **Broker trong cùng tiến trình chấp nhận lệnh Lưu phụ thuộc**, chỉ sau khi đã giải mã khung RGBA gửi kèm, đối chiếu vùng hiệu ứng với ảnh PNG đủ khung từ lần chuẩn độc lập, kiểm dấu thời gian, ngữ cảnh box/generation và biên nhận. Có cả thao tác gõ và xử lý ảnh, không tính bước click focus trước khi gõ, cấp box, đợi Lưu hoàn tất, vận chuyển MCP qua stdio hay suy luận AI. Kiểm byte tệp lưu sau đó. Không đo nhiều agent thao tác đồng thời hay độ trễ 20 ms từ mở mới. Chỉ xét kịch bản mẫu biết trước; hash không phải xác thực độc lập. Kiểm thao tác nhầm owner bị từ chối, ảnh sau lưu và dọn sạch box. Bản đo ban đầu quên đưa focus trở lại ở ký tự thứ hai, bị từ chối `focus_entry_first`; đã sửa trình đo, không sửa quy tắc sản phẩm; kết quả lỗi không tính vào ABBA.

Trong từng nhóm 14 mẫu, p95 hạng gần nhất chính là max. Gộp 42 mẫu ở 3 mức tải chỉ để tham khảo: A p50/p95 = 3,990/5,174 ms, B = 4,345/6,921 ms. B giảm bộ nhớ nhưng đuôi độ trễ lớn hơn ở lần thử này. Cả A và B đều có 0/42 lần vượt 20 ms, 42/42 lần lưu đúng byte và toàn bộ 18 định danh PID được theo dõi ở mỗi cấu hình đã biến mất sau dọn dẹp. Tệp `summary.jsonl` chứa số liệu chính xác kèm mẫu số. Không suy rộng từ tập nhỏ.

## Kiểm lại, không khởi chạy app

Cần Python 3.11+ với Pillow. Chạy trong thư mục này:

    sha256sum -c SHA256SUMS
    /usr/bin/python3 -I -B verify.py

Chương trình kiểm lại mốc thời gian, byte kỳ vọng theo từng bước, tổng bộ nhớ, ảnh ra cuối, định danh riêng, sổ cấp, cleanup. Các bước trung gian của bản ghi chỉ giữ mã băm ảnh, không có mọi PNG trung gian trong ZIP.

## Tái chạy thật

Giải nén sang thư mục mới, chỉ chép ba mã Python prepare.py, measure.py, verify.py vào đó nếu đã có JSON cũ. Đặt Aether-Visual20-Linux.zip gốc ở thư mục cha (SHA-256 e9ab4f369cc0a1f05fa83440748395d1160aa46963b754fef040087505f93429). Dùng môi trường Linux đã được phép chạy user namespace, Bubblewrap, Python 3.11+, Qt5, Pillow và các phụ thuộc trong bản Visual20. Không bật Python -O. Không dùng root và không bỏ cô lập.

    /usr/bin/python3 -I -B prepare.py ../Aether-Visual20-Linux.zip
    /usr/bin/python3 -I -B measure.py A ref
    /usr/bin/python3 -I -B measure.py A A1
    /usr/bin/python3 -I -B measure.py B B1
    /usr/bin/python3 -I -B measure.py B B2
    /usr/bin/python3 -I -B measure.py A A2
    /usr/bin/python3 -I -B verify.py

prepare.py kiểm SHA của ZIP và manifest bản A trước khi trích nguồn sang A/ và B/. Hai manifest tương ứng 48d3f6fb5334346ecd61ca5598e1323cf84a23eafad35718a582c8b6ac1457c7 và 9708cd88a23c98d3ae898cf6c406fe6cfeeeea37b222207351c4930e2577267f. Thử nghiệm không thay bản ZIP gốc và không cam kết bộ cấp phát khác có cùng hành vi.

Tài liệu: [glibc malloc tunables](https://sourceware.org/glibc/manual/latest/html_node/Memory-Allocation-Tunables.html), [Linux cgroup v2](https://docs.kernel.org/admin-guide/cgroup-v2.html).
