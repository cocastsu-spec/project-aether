# Aether RC3-B · kiểm tra 2 box Qt ngoại tuyến

Đây là **gói kiểm chứng**, không phải ứng dụng Windows hay bản cài đầy đủ. Xem Aether-RC3B-Soak.pdf trước. Mở trực tiếp các PNG nếu muốn phóng to chữ. Không cần chạy mã để đọc ảnh và báo cáo.

Ngày 13/12/2026, 15:06:14 đến 15:16:06 (UTC+7). Toàn bộ bài thử mất **593,108 giây**, gồm khởi tạo và dọn dẹp. Hai box hiện diện trong khoảng đo 590,55 giây. Không gọi đây là 10 phút nhập không ngừng.

## Kết quả có thể đối chiếu

- 60 vòng, mỗi vòng cách nhau khoảng 10 giây. Từng box nhận nhấn giữ, di chuyển và thả thanh trượt đúng hướng, sau đó thêm ba ký tự riêng và lưu. 60/60 khoảng nhấn giữ giao nhau, mỗi bên có nhiều sự kiện di chuyển trong khoảng chung; ngắn nhất 241,278 ms, trung vị 242,497 ms, dài nhất 250,079 ms. Tổng thời gian nhấn giữ giao nhau: 14,5727 giây. Phần ghi chữ và chụp ảnh được kiểm tuần tự, không dùng chúng làm bằng chứng hai thao tác đồng thời.
- 121 lần lưu có đối chiếu đầy đủ: 60 × 2 và một lần ở B sau khi xóa A. Mỗi lần đối chiếu hàm băm SHA-256 của tệp với chuỗi dự kiến, biên nhận, số lần bấm, trạng thái chưa lưu/đã lưu, ảnh và vị trí thanh trượt. Hai box dùng lần lượt tiền tố a và b. Mỗi chuỗi là ghép nối các cụm a01, a02... hoặc b01, b02...; tệp kết thúc bằng một lần xuống dòng. Sự kiện phím bao gồm End, không phải bốn ký tự mới.
- 20 kết quả lỗi hoặc từ chối dự kiến: sai phạm vi, thiếu quyền, thế hệ cũ, mã giao dịch đã ghi nhận hoặc xung đột, mất phản hồi, cách ly sau khi mất phản hồi, truy cập box đã hủy. Đây là số quan sát, không phải 20 cơ chế bảo mật độc lập.
- Sau 60 vòng, phép thử riêng cố tình làm mất phản hồi ở A **sau khi bấm lưu thật**. Đây là lần bấm bổ sung, không tính vào 121 lần có kết quả xác nhận. Phản hồi UNKNOWN được giữ nguyên khi gọi lại cùng mã. Lệnh ghi mới và chụp ảnh ở A bị chặn. Chỉ sau khi xác nhận xóa A mới kéo B tới 92%, thêm b61 và lưu. Không dùng tín hiệu để làm sập tiến trình.
- Đã kiểm tra cả 6 danh tính tiến trình con quan sát được bằng PID và thời điểm tạo. Khi kết thúc không còn tiến trình con của trình kiểm thử, thư mục thử, box, phần tài nguyên dự trù hoặc mục dọn dẹp đang chờ.
- Tổng RSS lấy mẫu của các tiến trình con: đầu 88,09, trung vị 89,13, cuối 90,13, cao nhất 90,13 MiB. RSS có thể đếm trùng trang dùng chung. CPU tiến trình con đã lấy mẫu: 4,16 giây cộng dồn. Không tính trình kiểm thử; có thể thiếu chi phí khi khởi động hoặc tắt. Không suy ra sức chứa tối đa, hạn mức kernel hay bảo đảm không rò bộ nhớ từ phép đo ngắn này.

## Đọc bằng chứng

- verified-60/events.jsonl: một dòng JSON mỗi mốc. Trường drag_events lấy từ ứng dụng, dùng đồng hồ đơn điệu chung của máy Linux, đơn vị nano giây. Mỗi khoảng giao nhau được tính bằng thời điểm thả sớm nhất trừ thời điểm nhấn muộn nhất. Trường seconds đo từ lúc trình kiểm thử khởi chạy. UTC chỉ để đối chiếu mốc thực.
- verified-60/shots: A-01.png...A-60.png, B-01.png...B-61.png. Kiểm tra đặc biệt A-10, B-10 và B-61.
- verified-60/provenance.json và pins.sha256: mã băm của chương trình và phần phụ thuộc đã chạy. Mã nguồn thực thi nằm trong snapshot/. Đây chỉ là bản chụp phục vụ kiểm tra; không có Chromium, dịch vụ mạng hay dữ liệu cá nhân.
- verified-60/result.json: kết luận lúc chạy. recheck.json: đối chiếu độc lập từ log và điểm ảnh bằng verify_evidence.py. Chương trình đọc lại không khởi động box, không gọi mạng. Kiểm tra ảnh không thay thế đọc tệp hay xác nhận đầu ra bằng thông tin từ ứng dụng.
- append-before/ và append-after/: cùng tình huống tối thiểu 27 ký tự + a10. Bản trước ghi nhầm …a08a10a09. Bản sửa ghi …a08a09a10. Đây là hai lần kiểm tra độc lập, mỗi lần một hồ sơ mới. Không suy diễn lỗi đó thành truyền nhầm dữ liệu giữa hai box.

## Kiểm tra lại trên máy tin cậy

Trong thư mục vừa giải nén, để đối chiếu log và ảnh mà không chạy GUI, dùng Python 3.11+ và Pillow có sẵn:

    python3 -I -B verify_evidence.py verified-60

Trên Windows có thể dùng py -3 thay cho python3. Đối chiếu toàn bộ tệp bằng sha256sum -c SHA256SUMS trên hệ thống hỗ trợ công cụ đó. Hàm băm kiểm tra thay đổi tệp, không chứng nhận nguồn phát hành. Việc đối chiếu chỉ kiểm tính nhất quán của dữ liệu đã ghi, không tái hiện trạng thái máy quá khứ.

Chạy thử thật chỉ trên Linux đã cho phép chạy ứng dụng Qt ngoài màn hình, có Bubblewrap, user namespace không đặc quyền, /usr/bin/python3 và PyQt5, cùng Python 3.11+ có psutil và Pillow. Chọn thư mục đầu ra **chưa tồn tại**:

    python3 -I -B append_probe.py fresh-append
    python3 -I -B soak.py --out fresh-soak
    python3 -I -B verify_evidence.py fresh-soak

Không tắt cách ly nếu môi trường không hỗ trợ. Phép thử giới hạn tối đa hai box, ngừng nếu sai dữ liệu hoặc tài nguyên khả dụng thấp. Mốc 596 giây kích hoạt dọn dẹp; nếu vượt 600 giây thì không đạt. Bộ đo không áp hạn mức cứng ở cấp kernel.

**Giới hạn:** dùng dữ liệu tự tạo, ứng dụng ghi chú Qt và các vai trò gọi API trong cùng tiến trình điều phối. Trường source=mcp là tên vai trò, không chứng minh truyền qua một client MCP thực ở lần chạy này. Không có hai tác nhân AI tự làm việc, desktop đa ứng dụng, trình duyệt trực tuyến, thử chịu tải cực đại, khôi phục khi máy sập hay bằng chứng an toàn cho mã không tin cậy.
