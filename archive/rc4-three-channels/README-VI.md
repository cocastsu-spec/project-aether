# Aether RC4 v0 · kiểm tra ba kênh điều khiển

**Đạt trong phạm vi ứng dụng ghi chú Qt ngoại tuyến.** Đây là ba chương trình Python chạy độc lập, điều khiển ứng dụng qua ba cặp ống stdio MCP/JSON-RPC của cùng một bộ điều phối. Không có ba mô hình AI, máy tính Windows hay desktop đa ứng dụng trong phép thử. Tất cả dữ liệu đều được tạo tại chỗ.

## Đối chiếu nhanh

| Lần chạy | Kênh tạm ngừng đọc | Xử lý sự cố | Sau khi xác nhận ứng dụng thoát | Sau khi đóng kênh thứ nhất |
|---|---|---|---|---|
| fault | A | A tự thoát với mã 73 | B lưu 125 byte, C lưu 127 byte | B lưu 151 byte, C lưu 153 byte |
| control | B | Không tạo sự cố | Không áp dụng | A lưu 125 byte, C lưu 127 byte |
| monitored-b | C | C tự thoát với mã 73 | A lưu 129 byte, B lưu 131 byte | A lưu 155 byte, B lưu 157 byte |

Số byte tính cả ký tự xuống dòng UTF-8. Từng kết quả phải khớp chính xác nội dung dự kiến chứ không chỉ chiều dài. Trong fault/, so sánh các tệp afterexit-B.txt và aftereof-B.txt, rồi afterexit-C.txt và aftereof-C.txt. Xem cùng tên đuôi .png để đối chiếu ảnh ứng dụng. Các lần lưu sau khi một ứng dụng bị đóng được yêu cầu **sau** lúc đã kiểm tra nó thoát và **trước** khi đóng kênh điều khiển của nó.

### Điều kiện kiểm tra

- Mã nguồn có SHA-256 của SOURCE.sha256 bằng 640aa51cd00a4ff68808189c5de709fb1565968a7f647a4d2d6c71445f0d8f6d, khớp cả 23 tệp trước và sau khi chạy. Authority khởi tạo một Broker; Broker khởi tạo một Fleet và một Ledger. Ba chủ khác nhau trong cùng danh sách box, dùng chung mã broker, thế hệ 1. Số khoản dự trù còn hiệu lực theo mỗi lần đóng kênh là 3 → 2 → 1 → 0. Đây là xét cấp theo chính sách, không phải hạn mức kernel.
- Cả sáu hướng gọi sang box khác đều bị từ chối. Trong mỗi hướng, đối chiếu bốn yêu cầu observe, capture, click, type với kết quả unknown_box và yêu cầu đọc biên nhận với unknown_receipt. Ba kênh đều dùng cùng tên giả và mã thao tác duplicate; lần lặp không tạo thêm thao tác. Các đề nghị sai định dạng bị chặn ở lớp giao thức, không cộng vào 568 bản ghi đã đối chiếu ở lớp điều phối.
- Mỗi lần chạy có ba vòng luân phiên vai: kéo, nhập, bấm lưu. Cả chín vòng đều có 36 hoặc 37 vị trí thanh trượt khác nhau được ghi khi đang giữ nút, cùng 23 hoặc 24 sự kiện văn bản khác rỗng giữa lần thả nút lưu đầu tiên và lần nhấn lưu cuối cùng ở hai box khác. Không tính phím End là ký tự. Đây là hoạt động xen kẽ trong cùng khoảng thời gian, không phải ba sự kiện xảy ra đúng cùng một nano giây. Chương trình chọn lịch và thử thách; client không tự đặt mục tiêu.
- Kênh chậm yêu cầu 12 ảnh rồi ngừng đọc tạm thời; hai kênh khác vẫn lưu được. Hàng đợi còn ít nhất hai kết quả trước và sau thao tác của hai kênh kia. Khi tiếp tục đọc, client nhận đủ 12 phản hồi.
- Trong hai lần thử sự cố, mô-đun exit_fixture.py gắn vào ứng dụng mẫu. Chỉ khi được đánh dấu, ứng dụng đó gọi os._exit(73) trong hàm xử lý Save, **sau** khi ghi tệp và **trước** lúc trả lời. Hồ sơ định danh, thời điểm, số phiên bản và băm tệp đều khớp. Broker trả UNKNOWN thay vì báo thành công; lệnh nhập mới bị chặn. Đây là sự cố có chủ đích, không phải lỗi bất ngờ từ bên ngoài. Không có tiến trình ngoài phép thử bị tác động.
- Ở từng lần chạy, kênh đóng trước không dừng cả hệ thống. Hai kênh còn lại tiếp tục ghi; sau lần đóng thứ hai, kênh cuối cũng ghi tiếp. Không còn hồ sơ, tiến trình đứng đầu được theo dõi hay khoản dự trù sau khi dọn. Không kiểm tra khôi phục khi chính broker hoặc máy chủ tắt.
- Trong lần monitored-b, bộ theo dõi chỉ đọc cây tiến trình do chính nó tạo. 249 trên 356 lần lấy mẫu bắt gặp cả 3 client và 3 ứng dụng cùng hoạt động. Sáu đầu ống khác nhau nối client với cùng tiến trình cha; vùng tên PID và thời điểm bắt đầu của từng ứng dụng khớp dữ liệu thử. Cả 12 danh tính tiến trình con quan sát được đã biến mất sau khi chạy. Việc lấy mẫu không bảo đảm nhìn thấy mọi tiến trình thoáng qua. Một lần thử riêng trước đó của bộ quan sát không phân loại được tên tệp trong sandbox; đã sửa bộ quan sát và chạy lại từ đầu. Lần thử đó không được tính vào ba kết quả trên.

## Kiểm tra lại

Đọc secondary.json để xem các số liệu được tính lại từ 568 bản ghi, 55 ảnh và 48 bản chụp tệp trong ba lần chạy. Hàm băm giúp phát hiện thay đổi, **không phải chữ ký số** hay chứng thực độc lập của phần cứng.

Có thể đối chiếu dữ liệu mà không chạy ứng dụng. Dùng Python 3.11+ đã có Pillow, tại thư mục vừa giải nén:

    python3 -I -B review.py fault control monitored-b

Trên Windows, dùng py -3 thay cho python3 nếu cần. So sánh đầu ra với secondary.json. Để kiểm tra từng hàm băm trên hệ thống hỗ trợ sha256sum:

    sha256sum -c SHA256SUMS
    (cd source && sha256sum -c SOURCE.sha256)

Chạy lại ứng dụng thật chỉ trên máy Linux đủ điều kiện và được phép: /usr/bin/python3 với PyQt5, Bubblewrap, namespace người dùng không đặc quyền, quyền đọc /proc của chính tiến trình thử. Chọn thư mục đầu ra mới, chưa tồn tại:

    /usr/bin/python3 -I -B source/triad.py fresh-fault --exercise-fault
    /usr/bin/python3 -I -B source/triad.py fresh-control
    python3 -I -B review.py fresh-fault fresh-control

Nếu muốn kiểm thêm cây tiến trình của chính phép thử, cần Python có psutil:

    python3 -I -B monitor.py source fresh-monitored
    python3 -I -B review.py fresh-monitored

Bản chụp source/ chỉ là mã thử. Không tắt cách ly nếu môi trường không hỗ trợ. Mỗi lần có box ID, mã thử, thời điểm và kênh gặp sự cố ngẫu nhiên mới. Không có giao diện mạng, tải ngoài, dữ liệu thật hay yêu cầu cài đặt để xem bằng chứng.
