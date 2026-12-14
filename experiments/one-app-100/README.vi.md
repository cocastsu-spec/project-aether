# Aether OneApp / thử nghiệm trên Linux, Qt offscreen

**100 phiên tài liệu trong một ứng dụng, không phải 100 máy tính độc lập.** Đây là nguyên mẫu mới, không phải bản vá cho ứng dụng bên thứ ba hoặc cho Aether Visual20. Chưa đạt yêu cầu tối đa 10 ms ở mọi thao tác.

## Cách thử

Một tiến trình Notes dùng PyQt5 và 100 cây widget (QLineEdit, slider, nút Lưu), chỉ một QImage BGRA 1024×640 (2.621.440 B) ghi đè theo yêu cầu. Tiến trình xác minh cố định đọc vùng nhớ chia sẻ, ghép frame với ID, generation và sequence, so SHA-256 **toàn ảnh**; sau đó mới gửi lệnh phụ thuộc qua ống stdin. Lệnh tiếp theo đóng vai trò ACK cho bộ đệm. Không sao chép ảnh riêng thường trực cho mỗi tài liệu. Một kênh tin cậy, không hỗ trợ nhiều bên đọc/ghi trực tiếp hay pipeline. Mở và ủy quyền thuộc về verifier duy nhất. Mỗi phiên có capability ngẫu nhiên, vị trí trỏ, đối tượng nhận IME, cơ chế kéo và tệp riêng. Chuột, bàn phím được gửi đến widget Qt qua QMouseEvent và QInputMethodEvent. Dấu trỏ là của app; không điều khiển bàn phím/chuột Windows hoặc màn hình vật lý. Các tác vụ chia sẻ một luồng UI, một miền lỗi và cùng quyền OS. Mỗi tài liệu tối đa 64 đơn vị UTF-16. Trần view trong harness là 100, không có lịch sử ảnh trong Notes.

Một phiên chạy trước tạo oracle SHA theo cùng kịch bản, cùng app và font, tách khỏi ba lần đo. Đây là kiểm hồi quy pixel, không phải mô hình tự đọc UI lạ hoặc oracle nội dung hoàn toàn độc lập. Xác minh thêm byte UTF-8 tệp, trạng thái giữ và thay đổi slider. Ghi rồi đọc lại chính xác, không fsync/khôi phục khi mất điện. Tệp xóa khi đóng view. Mỗi lần 100 nội dung khác nhau, 3 slider giữ chồng nhau ít nhất 120 ms trong khi tài liệu 4 gõ và lưu tiếp, sau đó kiểm lại tất cả, đóng một view, mở lại và từ chối handle cũ. 8 ca âm/lần gồm sai token/generation, stale sequence, sai pixel, quá dung lượng và handle cũ. Pilot đầu bắt lỗi test click giữa chữ rồi kỳ vọng nối cuối; sửa điểm click sang bên phải cho trường hợp chữ ngắn đang thử. Không chứng minh append với văn bản bất kỳ. Pilot tiếp sửa đo đọc ảnh vì không có sự kiện input.

## Số liệu

3 lần, mỗi lần khởi động app mới. Baseline sau dashboard và bảng mẫu đã sẵn sàng. RAM lấy mẫu ở từng bước khi thêm một view sau gõ, Lưu và chụp, gồm app và verifier. Cả 100 view vẫn sống, lượt input xử lý tuần tự. Đơn vị MB = 10⁶ B.

- RSS tổng cộng baseline 58,89–60,80 MB; 100 view 71,74–72,86 MB; cao nhất trong mọi mẫu 73,35 MB. PSS ở 100 view 62,41–63,54 MB. Bước tăng N→N+1 lớn nhất 307.200 B RSS, 274.432 B PSS, không tính dashboard ban đầu. RSS cộng trùng trang dùng chung. Đây không phải cgroup peak, không gồm hết kernel, cache, thiết bị, bên chạy AI hay máy khách mới; không chứng minh trần cứng.
- Khởi động tiến trình Notes → băm dashboard: 74,31–113,67 ms (verifier đã chạy). 303 lần mở view trong app nóng gồm 3 lần mở lại: p95 4,724 ms, max 9,761 ms đến xác minh toàn ảnh; đến Qt nhận click kế max 10,209 ms.
- Gõ → so cả ảnh → Qt nhận Lưu: p95 2,95 ms, max 8,30 ms. Lưu → so ảnh → Qt nhận click kế: p95 3,39 ms, max 22,45 ms, trễ 1/303 ở run1 view 44. Khoảng từ event đến render 14,75 ms, chưa xác định nguyên nhân. Tổng 1.923 khung tính cả mở và lệnh độc lập, có 1 lần xác minh quá 10 ms. Đo thả kéo riêng, không rút ngắn 120 ms thao tác. Event ở click là thời điểm bộ lọc Qt thấy sự kiện cuối (release), không phải lúc hoàn thành tác vụ kế.
- Quá tải mô phỏng: lấy một mốc chung trước khi cho 100 lần click xếp hàng, không phải 100 client song song. 288/300 đến xác minh quá 10 ms; max 225,12 ms. Vị trí 1/2/3/4 tệ nhất 2,115/4,512/6,654/9,182 ms, vị trí 5 mất 10,044–11,241 ms. Không dùng 3 mẫu này để bảo đảm độ trễ.
- CPU, wall, VmHWM từng tiến trình và tổng, các phân vị và số lần vượt đều trong summary.json và official/run*.json. CPU và wall có cả chi phí kiểm tra. Không loại ngoại lệ.

## Đọc lại và chạy mới

Cần Linux x86-64, /proc, /usr/bin/python3 với PyQt5 (Qt 5.15.15), DejaVu Sans và Pillow. Không mạng, không cần quyền quản trị. Chạy từ thư mục giải nén; không dùng Python -O.

    sha256sum -c SHA256SUMS --quiet
    /usr/bin/python3 -IB audit.py official > checked.json
    cmp checked.json summary.json
    /usr/bin/python3 -IB bench.py fresh 100
    /usr/bin/python3 -IB audit.py fresh > fresh-summary.json

Audit đối chiếu thời gian, các hash byte ghi trong log, 21 PNG mẫu với oracle đã đóng gói. Những frame còn lại chỉ được so trực tiếp khi chạy, không có ảnh đầy đủ để kiểm lại offline. Mỗi lượt mới cần thư mục chưa tồn tại; dữ liệu riêng tạm dọn sau bài thử, còn ảnh mẫu BGRA và báo cáo để kiểm. Tổng dung lượng khi chạy mới khoảng 80 MB đĩa. Các lệnh không sửa ứng dụng đang dùng thật.
