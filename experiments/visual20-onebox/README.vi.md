# Aether Visual20 | Thử nghiệm 20 ms và 100 MB trên cùng một box

**Đạt trong phạm vi hẹp: 228/228 lần gửi lệnh kế sau khi xác minh ảnh đúng trong 20 ms. Không phải cam kết 20 ms ở mọi bước hoặc giới hạn cứng 100 MB.** Bản MERGED chạy một app ghi chú Qt offscreen ở Linux ngoại tuyến. Mỗi lần đo có một client MCP riêng bằng kịch bản, một bộ điều phối và ba tiến trình trong cây worker. Không đo suy luận mô hình, Windows, desktop hoàn chỉnh hay 100 box đồng thời.

## MERGED: một box hoạt động, hai lần tạo mới, 76 mẫu cho mỗi hàng

| Gốc thời gian | P95 tới ghi xong lệnh kế qua MCP | P95 tới Qt thật sự nhận lệnh | Quá 20 ms (ghi / Qt) |
|---|---:|---:|---:|
| Trước khi lập yêu cầu Lưu | 7,28 ms | 9,27 ms | 0 / 1 |
| Trước khi lập yêu cầu gõ | 8,40 ms | 9,78 ms | 0 / 0 |
| Lúc thả chuột sau kéo | 7,78 ms | 8,43 ms | 0 / 0 |

Một sự kiện Qt đến sau **31,18 ms**. Nếu tính từ đầu cử chỉ kéo 120 ms, p95 tới ghi xong lệnh kế là **129,08 ms**, không phải 7,78 ms. Không có ảnh giữa cử chỉ. Từng khung vùng ảnh được giải nén và kiểm với mẫu tham chiếu đã có từ trước, ràng buộc theo box, generation, receipt, sequence và thời gian. Chỉ sau khi khớp mới gửi lệnh phụ thuộc. Đối chiếu sự kiện Qt, trạng thái và byte tệp thật sau đó. Kiểm ảnh không đồng nghĩa nhận diện ứng dụng tùy ý; hash không phải chữ ký.

**RAM:** đỉnh quan sát toàn bộ năm tiến trình là 75.551.744 byte PSS và 90.357.760 byte RSS. Tổng các đỉnh riêng VmHWM cao nhất 96.636.928 byte (không cùng thời điểm). Lấy mẫu sau khởi tạo, mỗi sáu thao tác và cuối mỗi nhóm. Không phải đo liên tục từ lúc khởi động; không có cgroup đo cache tệp và bộ nhớ kernel. Không xác nhận trần 100.000.000 byte. **Cấp box** 603–609 ms; **ảnh đầu client** 15,88 và 23,75 ms. Hai số ảnh đầu chỉ đo yêu cầu → nhận, giải mã và băm vùng định danh, không phải một vòng hành động.

## Những gì đã thay đổi

* Từ mã nguồn Visual20 trong ZIP SHA-256 e9ab4f369cc0a1f05fa83440748395d1160aa46963b754fef040087505f93429. Bản gốc A trong Aether-Visual20-Linux/opt/candidate, mã băm SOURCE.sha256 bắt đầu 48d3f6fb. Thư mục tuned (B, 935c6d1f) chỉ thay trình ghi PNG của worker và cập nhật manifest. Chỉ dùng cho ứng dụng đi kèm, 1024×640, RGB đục, tỉ lệ 1, không hồ sơ màu; giữ DPI, dùng PNG không lọc, zlib mức 1, bộ đệm thô 1.966.720 byte ngoài ảnh chuyển định dạng. Giao diện PNG thông thường không thay đổi. Worker dùng lại đường Qt cho cấu hình khác. Client benchmark fastclient.py dùng fastpng.py để giải nén đầy đủ PNG một IDAT đúng định dạng giới hạn trước khi đọc vùng ảnh; cố ý từ chối biến thể không hỗ trợ. Đây là tối ưu cả hai đầu, không phải tốc độ mọi client. Đường ROI Visual20 có sẵn, không phải phát minh mới.
* MERGED (c7a48e50) = B cộng qt-memory.patch chỉ đặt tham số glibc cho worker riêng. Không bỏ bộ xét tài nguyên, không thay đổi cách ly, không tạo sẵn app, không dùng cache ảnh cũ. Chưa cài làm mặc định. Mã và dữ liệu tham chiếu đã kèm.
* ABBA mỗi nhóm A và B có 38 mẫu mỗi thao tác, không loại lượt đầu. Với ảnh **toàn khung** (không ROI), p95 ghi xong lệnh kế: Lưu 34,26 → 24,47 ms (B quá mốc 2/38), gõ 33,22 → 18,73 ms, sau thả 29,85 → 18,16 ms. Vẫn dùng ROI cho vòng lặp nóng. B chạy ROI ba lượt lặp, 114 mẫu mỗi thao tác: p95 7,64 / 7,61 / 7,89 ms; 0/342 lần ghi quá 20 ms; 1 lần Qt nhận thật 20,58 ms. Các nhóm này không chứng minh tối ưu cấp phát luôn làm nhanh hơn.
* proof/ kiểm cùng QPixmap trong worker đo riêng: đủ 655.360 pixel RGBA và DPI khớp Qt 8/8, kể cả chữ tiếng Việt, kéo, Lưu và văn bản dài. Dung lượng PNG bằng 96,9–100,6% Qt trên 8 ảnh, không suy rộng cho ảnh chụp khác. Sáu ảnh hỏng bị chặn. Không xác nhận quản lý màu ngoài cấu hình nêu trên.
* aggregate.json tổng hợp; audit.py đọc lại 798 hàng có ảnh và sự kiện. Thời gian lấy từ đồng hồ monotonic cùng máy, p95 dùng thứ hạng làm tròn lên. Log phân tách theo nhóm, có tệp từng frame và các lần dọn dẹp. Không coi mã định danh cũ là quyền truy cập.

## Kiểm chứng và chạy lại

Đặt trong thư mục riêng trên Linux Debian 13, Python 3.13 cùng Pillow, PyQt5, QtTest, DejaVu Sans, Bubblewrap, util-linux và user namespace được phép. Không chạy root hoặc vô hiệu hóa cách ly. Đọc lại kết quả không cần Qt:

    sha256sum -c SHA256SUMS --quiet
    /usr/bin/python3 -I -B audit.py > audit-new.json
    cmp aggregate.json audit-new.json

Chạy thử với thư mục kết quả mới. Mỗi lệnh dưới đây chỉ mở một box tại một thời điểm:

    /usr/bin/python3 -I -B mergedrun.py tuned freshMerged 2 roi 114
    /usr/bin/python3 -I -B run.py tuned freshRoi 3 roi 114
    /usr/bin/python3 -I -B run.py original freshA1 1 png 57
    /usr/bin/python3 -I -B run.py tuned freshB1 1 png 57
    /usr/bin/python3 -I -B run.py tuned freshB2 1 png 57
    /usr/bin/python3 -I -B run.py original freshA2 1 png 57

Các script kiểm mã trước/sau. Trong bản sao riêng chưa có thư mục tuned, merged và proof, có thể tái dựng lần lượt bằng tune.py, combine.py và parity.py (Python với -I -B, chạy tại thư mục gốc, cần patch). Mỗi lượt đo có biến động; đối chiếu raw rows thay vì suy ra bảo đảm từ trung vị.
