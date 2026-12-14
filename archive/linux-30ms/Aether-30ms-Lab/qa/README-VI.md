# Hồi quy thao tác trên bản thử RC4 tối ưu

**Không rút ngắn thao tác kéo.** Cách chia chuyển động đã thay đổi. Bản cũ dùng khoảng 30 bước mỗi giây và chờ sau từng bước. Bản thử tăng mật độ lên khoảng 60 bước mỗi giây, dựa vào mốc thời gian của từng bước. Vì vậy điểm di chuyển đầu tiên có thể đến sớm hơn mà không thu ngắn tổng thời gian giữ. Không dùng kết quả này để nói thao tác kéo kết thúc trong 30 ms.

| Thời gian yêu cầu | Kết quả đo ở ứng dụng | Số lần di chuyển giữ nút |
|---|---|---|
| 120 ms, bản cũ, 6 lần | 122,408 đến 123,312 ms | 4 mỗi lần |
| 120 ms, bản thử, 6 lần | 120,600 đến 121,466 ms | 8 mỗi lần |
| 1.760 ms, bản thử, 6 lần qua ba kênh | 1.760,372 đến 1.761,316 ms | 106 mỗi lần |
| 2.000 ms, bản thử, 1 lần | 2.000,528 ms | 120 |

Mốc bắt đầu là lúc ứng dụng ghi nhận nhấn, kết thúc là lúc thả. Cả 122 sự kiện của lần kéo 2 giây đều nằm trong nhật ký theo biên nhận, gồm nhấn, 120 lần di chuyển khi giữ nút và thả. Bên B lưu và nhận ảnh mới khi bên A vẫn đang kéo 120 ms; bên C tạm ngừng đọc, sau đó nhận đủ 8 ảnh.

## Giới hạn bằng chứng

- Mỗi phản hồi công khai chỉ có tối đa 128 sự kiện gần nhất, cả trước và sau tối ưu. Một lệnh nhập 128 ký tự có thêm phím End để đưa con trỏ về cuối dòng. Nhật ký tại ứng dụng có 129 sự kiện; phản hồi còn đúng 128 ký tự, không có phím End không sinh văn bản. Không có mất ký tự trong các lần thử, không có thêm mất sự kiện so với bản cũ. Không được gọi phản hồi 128 mục là lịch sử đầy đủ của cả phiên. Bộ lưu tại ứng dụng cũng hữu hạn (4.096 sự kiện).
- fault và control là hai lần chạy nguyên bản ba chương trình khách MCP/JSON-RPC có kịch bản với ba ứng dụng Qt ngoại tuyến; không dùng tác nhân AI tự quyết định. Trong fault, ứng dụng B chủ động thoát sau khi ghi và trước phản hồi, mã thoát 73. A và C ghi tệp đúng sau khi B thoát, sau đó ghi tiếp sau khi kênh B đóng. Sáu hướng gọi nhầm box đều bị từ chối. Số khoản dự trù giảm theo thứ tự 3, 2, 1, 0. Kết quả đối chiếu 371 bản ghi, 36 ảnh, 31 bản chụp tệp nằm trong recheck.json.
- old-gesture và new-gesture dùng ba cặp ống giao thức trong một trình kiểm thử chung. Không coi đó là ba tiến trình khách riêng biệt. Trình kiểm tra chỉ đọc thêm lịch sử tại ứng dụng qua bộ điều phối để đối chiếu. Mỗi lần kiểm 319 ký tự, băm tệp ghi ra khớp nhau ở hai bản. Đây là bài hồi quy chức năng, không phải phép đo phân vị 95, hạn mức tải hay bảo đảm tốc độ trên máy khác.
- Mã SHA-256 của SOURCE.sha256: bản cũ 640aa51cd00a4ff68808189c5de709fb1565968a7f647a4d2d6c71445f0d8f6d; bản thử 42888b669768ba89971918af35ce74b0075611fffc98f681113a1dc1f32d7931.

Đối chiếu lại bằng Python có sẵn Pillow mà không khởi chạy ứng dụng:

    python3 -I -B review.py fault control
    python3 -I -B trace_check.py old-gesture new-gesture fault control

Chạy thật trên Linux đã cho phép ứng dụng Qt ngoại tuyến, Bubblewrap và namespace người dùng. Cần /usr/bin/python3 có PyQt5 và Python 3.11+ có Pillow, psutil. Thay ROOT bằng thư mục bản thử đã xác minh và chọn thư mục đầu ra mới, chưa tồn tại:

    /usr/bin/python3 -I -B ROOT/triad.py fresh-fault --exercise-fault
    /usr/bin/python3 -I -B ROOT/triad.py fresh-control
    python3 -I -B gesture.py ROOT fresh-gesture
    python3 -I -B review.py fresh-fault fresh-control
    python3 -I -B trace_check.py fresh-gesture fresh-fault fresh-control

Các mốc thời gian, box, kênh lỗi và dữ liệu thử sẽ thay đổi khi chạy lại.
