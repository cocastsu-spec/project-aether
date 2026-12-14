# Aether Visual20 · Kiểm tra ảnh rồi mới gửi lệnh kế tiếp

Ứng dụng ghi chú Qt thực, chạy ngoại tuyến và không mở màn hình của máy chủ. Ba client MCP trong bài này là tiến trình **có kịch bản**, không phải ba mô hình suy luận. Chỉ xác minh hiệu ứng trong vùng đã định ở giao diện 1024×640. Không tuyên bố mô hình AI đọc hiểu ảnh trong 10–20 ms hay rằng cả thao tác kéo hoàn tất trong khoảng đó.

## Thay đổi

- Bản gốc `baseline/`: B2, SHA-256 của SOURCE.sha256 là `40322e0fb3fe19ea1d0592892089dcec3e6e973747244006a2853073350a354b`. Bản thử `candidate/`: `48d3f6fb5334346ecd61ca5598e1323cf84a23eafad35718a582c8b6ac1457c7`. Đã áp `VISUAL20.patch` bằng `patch -p1` vào bản sao gốc rồi đối chiếu với toàn bộ thư mục đích.
- `authority.py`, `rc3-broker/{broker,control}.py`: tùy chọn **visual=true** chỉ cho click, type, drag ở kênh có cả quyền thao tác lẫn chụp hình. Không truyền tùy chọn thì giữ hành vi cũ; false, số 1, chuỗi và null không được nhận là true. Không thêm công cụ nhận lệnh tùy ý. Phạm vi hộp, thế hệ, khóa tuần tự từng hộp, kiểm soát lệnh trùng và biên nhận giữ nguyên.
- `graphics/{__init__,_qt_worker}.py`, `rc2-agent-api/server.py`: trong lần đọc trạng thái cuối, Qt vẽ vùng thật bằng QWidget.grab, đóng gói RGBA8888, nén zlib mức 1 và base64 qua ống đã cấp. Không dùng cờ trạng thái thay ảnh. Không gửi nhật ký 128 sự kiện hai lần trong đường nội bộ; dữ liệu công khai vẫn đủ như trước. Lấy trạng thái cuối và vùng ảnh trong **cùng yêu cầu nội bộ**; không có nghĩa toàn bộ thao tác chỉ cần một lần trao đổi. Mã kê tệp SOURCE.sha256 cập nhật tương ứng.

## Mẫu dùng và giới hạn

Ví dụ dùng `episode.py` sau khi đã lấy ảnh tham chiếu độc lập. Dùng capture đầy đủ khi bắt đầu, khi cần bối cảnh ngoài vùng, khi giao diện/độ phân giải thay đổi hoặc kết quả không khớp. Chỉ lấy vùng **sau** thao tác, không ghép thành ảnh toàn màn hình đã cập nhật. Tọa độ [x,y,rộng,cao]:

| Thao tác | Vùng | Nội dung kiểm tra |
| --- | --- | --- |
| type, click ô nhập | [36,266,952,96] | Ô nhập và nút |
| click Save | [36,510,952,72] | Dòng trạng thái, số bản lưu |
| drag | [36,376,952,132] | Tiến độ và thanh trượt sau khi nhả |

Dùng PixelGate trong `pixel_client.py` với thông tin hộp đã cấp, mã lệnh, mốc gửi, số bản lưu dự kiến và SHA-256 của **pixel chuẩn độc lập**, không lấy chính mã băm từ phản hồi làm đáp án. Kiểm tra biên nhận OBSERVED, danh tính kênh/hộp/thế hệ, thứ tự thời gian và số thứ tự tăng, kích thước, nội dung giải nén có giới hạn, rồi khớp toàn bộ pixel. SHA-256 metadata phát hiện sai lệch; **không phải chữ ký** chống giả mạo máy chủ. Hai vùng trông giống hệt không tự chứng minh xuất xứ; mô hình tin cậy cần đường ống riêng và bộ cấp quyền tin cậy. Không có ảnh chuẩn thì phải dùng trình phân tích thị giác phù hợp, không thể kết luận đúng chỉ nhờ nội dung JSON.

Trong trường hợp Unverified, dừng gửi lệnh phụ thuộc, đối chiếu biên nhận và lấy lại ngữ cảnh. Không tự phát lại lệnh có thể đã ghi dữ liệu. So sánh toàn vùng có thể từ chối đúng cách khi con trỏ nhấp nháy làm ảnh khác: một lượt chuẩn bị bài lỗi đã bị từ chối khi bấm lại ô trống đang được chọn sau thời gian đợi. Bài lỗi và ví dụ chuỗi vì thế dùng thao tác đặt focus chỉ để chuẩn bị, không ghi công phản hồi ảnh cho bước này. Bài so sánh ảnh tức thời vẫn giữ cả vùng và các lần đặt focus.

## Bằng chứng triển khai, không dùng để suy ra p95

- `prove.py`: ba client × bảy lệnh. Cả **21/21** vùng khớp từng byte với phần cắt từ ảnh PNG toàn màn hình của bản gốc độc lập và phần cắt từ PNG toàn màn hình chụp mới ngay sau thao tác ở bản thử. Có ký tự tiếng Việt, hai lần lưu và kéo 120 ms. Chặn đủ sáu hướng chéo hộp và ba yêu cầu thiếu quyền chụp. Kiểm tra thêm sai hình, sai thế hệ, khung cũ, hỏng nội dung và sai biên nhận. Tệp lưu đối chiếu chính xác UTF-8 + LF.
- `episode.py`: trong ba ứng dụng, hoàn tất **15 cặp** kiểm ảnh rồi mới ghi lệnh phụ thuộc, bao gồm 3 lượt kéo. Mã lệnh tiếp theo chứa 20 ký tự đầu của mã băm liên kết khung vừa kiểm. Mốc tính từ ngay trước ghi lệnh đầu tới **sau khi flush lệnh kế**. Từng lệnh tiếp có biên nhận thật; không dùng một lời hứa sẽ gửi làm mốc kết thúc. Lượt kéo chỉ có ảnh **sau khi nhả**, không có ảnh giữa đường; không tính chung với gõ/lưu. Đây là ví dụ, không cộng vào bài đo độc lập.
- `fault_visual.py`: một trình thử với ba kênh; Qt hộp B tự thoát mã 73 khi lưu, có ghi ra đĩa nhưng không có ảnh xác minh. Biên nhận UNKNOWN, B bị cách ly, hai hộp còn lại vẫn lưu và xác minh ảnh. Không phát lại Save.
- `runs/control`, `runs/fault`: kiểm tra API cũ khi bỏ tùy chọn, luân phiên ba vai, kênh chậm, chặn thao tác khác hộp, dọn hết hồ sơ và PID theo dõi. Cả hai đều PASS_SCRIPTED_QT_ONLY.

## Tái lập

Debian với Python hệ thống, PyQt5, Bubblewrap, util-linux, user namespace được phép. Dùng thư mục mới để không đè bằng chứng. Lệnh đầu chỉ đọc và xác minh lại tệp có sẵn.

```sh
/usr/bin/python3 -I -B verify.py | cmp integration-summary.json -
/usr/bin/python3 -I -B prove.py baseline runs/replay
/usr/bin/python3 -I -B prove.py candidate runs/replay
/usr/bin/python3 -I -B episode.py runs/replay runs/replay-demo
/usr/bin/python3 -I -B fault_visual.py runs/replay runs/replay-fault.json
(cd candidate && /usr/bin/python3 -I -B triad.py ../runs/replay-control)
(cd candidate && /usr/bin/python3 -I -B triad.py ../runs/replay-legacy-fault --exercise-fault)
```
