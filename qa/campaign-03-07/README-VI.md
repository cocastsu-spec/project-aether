# Kiểm tra 03 và 07 · Aether trên Linux

## Kết quả và giới hạn

**03: BLOCKED ở mức yêu cầu đầy đủ.** Ba tiến trình Qt thật và ba chủ Box khác nhau chạy đồng thời. Sau khi cả ba đã chép, từng ứng dụng dán đúng nội dung của mình. Không thấy chuyển nhầm dữ liệu trong ca này. Đây là các luồng kiểm thử lập trình trước, không phải ba tác nhân mô hình tự chọn hành động. Clipboard là QClipboard cục bộ của Qt offscreen, không phải clipboard desktop. Không có truy cập clipboard, màn hình hay bàn phím của máy chủ.

**07: FAIL ở bản phát hành gốc về tình trạng ứng dụng; kiểm thử lại bản sửa đạt trong phạm vi hẹp.** Ở bản gốc, khi ứng dụng đã thoát mã 73, danh sách công khai vẫn trả state=running, quarantined=true. Box vẫn giữ suất tài nguyên là đúng; vấn đề là người dùng không biết ứng dụng bên trong đã chết hay chỉ mất phản hồi. Không ghi nhận thao tác sai Box, không lặp lệnh Lưu. Bản sửa tách trạng thái ứng dụng khỏi tài nguyên Box. Thử này chỉ làm sự cố một ứng dụng duy nhất của Box, thay sạch Box đó dưới cùng bộ điều phối. Không xác nhận phục hồi bộ nhớ ứng dụng, tự khởi động lại, sự cố cả máy hay khôi phục bộ điều phối sau khởi động lại.

## Bản chạy thật

Bản gốc là ứng viên nằm trong tệp phát hành Aether-Visual20-Linux.zip SHA-256 e9ab4f369cc0a1f05fa83440748395d1160aa46963b754fef040087505f93429. SHA-256 của danh sách 23 tệp nguồn: 48d3f6fb5334346ecd61ca5598e1323cf84a23eafad35718a582c8b6ac1457c7. Đối chiếu từng tệp trước và sau. Bản sửa có mã 46d97e82f56d11f2fd6da2626d7860a050863e209921c2e2fb16850049f9cb1e, chỉ thay rc3-broker/broker.py. Đây là các bản nguồn không kèm lịch sử Git, không có commit SHA để báo cáo. Xem thông tin môi trường và thời điểm trong report.json từng phiên. Bộ đo tài nguyên và ghi hình thuộc các ca khác.

### 03: dữ liệu đầu vào và nội dung hiển thị

Dùng Fleet ở chế độ offline và Computer trên giao diện Qt với ứng dụng quan sát riêng được cho phép, không phải chương trình ghi chú mặc định. Bộ lọc theo dõi sự kiện của riêng ứng dụng, gồm chuột, phím, focus và cập nhật QClipboard. Lần thử đầu bộ quan sát gọi nhầm reason() trên QEvent chung của FocusAboutToChange; lỗi tái hiện được, chẩn đoán ở diagnostic/, sau đó chỉ thu reason() với FocusIn và FocusOut. Đó là lỗi dụng cụ thử, không phải lỗi sản phẩm.

Trong focus-r2/, ba mốc nhập chồng lấn 231,950 ms, kéo thanh trượt chồng lấn 450,711 ms. Lần dán đầu sau lần chép cuối 21,527 ms. Ảnh bắt đầu, sau sao chép và sau lưu xác nhận tiêu đề ổn định và chữ nguồn/clipboard/đích khớp đến từng điểm ảnh, khác nhau giữa ba Box. So cả byte tệp, chuỗi phím, sự kiện focus, 183 sự kiện chung của hai bộ quan sát, 6 hướng gắn sai chủ bị từ chối. Bộ đọc lại bác bỏ 5 biến thể sai, gồm mất sự kiện, sai clipboard, sai focus, sai định danh và tráo vùng chữ. Chạy lại bản sửa trong repaired/regression03/ cũng đạt.

### 07: tái hiện, phân tích và đối chứng

- crash-r1, crash-r2, crash-r3 chạy trực tiếp với Client của Broker; wire-r4 gửi toàn bộ 119 lời gọi qua 3 kênh MCP thật. Chỉ bật cơ chế tự thoát sẵn có trong exit_fixture.py cho lần Lưu có chủ đích và theo dõi tiến trình thử sở hữu. Không gửi tín hiệu tới tiến trình khác.
- Xem wire-r4/A-wire.jsonl dòng 52–55, yêu cầu số 26 và 27 lần lượt sau khi xác nhận thoát 0,654 và 996,003 ms. Cả hai vẫn báo running. Broker gốc lấy lại bản tóm tắt vòng đời Box mà không trực tiếp báo tình trạng tiến trình ứng dụng.
- Ghi thực sự xảy ra trước khi mất phản hồi, nhưng biên nhận vẫn UNKNOWN sau hai lần hỏi lại. Chỉ có một lần bấm Lưu gây lỗi. Sau khi xác nhận thoát, B và C còn nhận 55 và 56 chuyển động, tự ghi tiếp trước khi hủy A. Tạo A mới có mã khác, nội dung trống, gạt bỏ tham chiếu cũ; cả ba ghi được dữ liệu mới. Mỗi phiên đối chiếu 48 yêu cầu khác Box đều bị từ chối, 9 bản tệp, 4 tiêu đề ứng dụng. Suất tài nguyên 3 → 3 → 2 → 3 → 2 → 1 → 0. Không còn tiến trình trong 12 tiến trình con đã theo dõi mỗi phiên.
- Bản sửa do tác nhân khác thực hiện. Chạy lại độc lập repaired/r1 và r2 trên cùng bộ thử: cả lần hỏi ngay và hỏi trễ đều trả state=failed, box_state=running, workload_state=exited, workload_exit_code=73, quarantined=true, reservation_held=true. Thử phụ repaired/controls1: A đóng sạch mã 0, B lỗi ghi do một thư mục trống chiếm chỗ tệp thử cho thấy ứng dụng vẫn sống nhưng bị cách ly, C tiếp tục kéo và lưu. Tình trạng tiến trình không phải bảo đảm ứng dụng phản hồi.

## Đọc lại, không khởi động phần mềm

Python 3.11+, Pillow. Từ thư mục gói:

    sha256sum -c SHA256SUMS --quiet
    python3 -I -B review03.py focus-r2
    python3 -I -B review07.py crash-r1 crash-r2 crash-r3 wire-r4
    cd repaired
    python3 -I -B review03.py regression03
    python3 -I -B review07.py r1 r2

So với test03.json, test07.json, repaired/regression03.json và repaired/regression.json. Việc bộ đọc lại hoàn thành không tự động chứng minh PASS: trường public_application_status của bản cũ phải là FAIL.

## Tái chạy

Trên Linux có Python 3.11+, Pillow, psutil, PyQt5 dưới /usr/bin/python3, Bubblewrap và user namespace, dùng các thư mục mới:

    python3 -I -B isolation.py installed fresh03
    python3 -I -B review03.py fresh03
    python3 -I -B recovery.py installed fresh07
    python3 -I -B review07.py fresh07
    cd repaired
    python3 -I -B isolation.py installed fresh03
    python3 -I -B review03.py fresh03
    python3 -I -B recovery.py installed fresh07
    python3 -I -B review07.py fresh07
    python3 -I -B controls.py installed fresh-controls

Mã Box, dữ liệu tự sinh và thời gian thay đổi từng lần. recovery-initial.py và recovery-sampled.py lần lượt là bản chạy trực tiếp cho 2 lần đầu và lần thứ 3, không dùng cho phép thử qua MCP.
