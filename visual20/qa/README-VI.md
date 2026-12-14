# Visual20: có dừng nếu ảnh trông hợp lý nhưng thực ra sai?

**Có, trong các ca thử này.** 27 lệnh bấm tiếp theo chỉ được phát sau khi đối chiếu đúng ảnh. Sáu lần kiểm tra cuối phiên bác bỏ ảnh không hợp lệ hoặc thao tác không làm thay đổi kết quả. Không có lệnh tiếp theo trên các kênh đó. Ba kênh là mã kiểm thử trong một tiến trình, điều khiển ba ứng dụng Qt ngoại tuyến qua ba đường ống riêng. Không có ba mô hình AI, desktop hay phép đo ngưỡng 20 ms ở đây.

## Cách thử

- **reference:** ba ứng dụng của bản B2 trước tính năng trả vùng ảnh. Chụp 33 ảnh toàn cửa sổ để tạo 10 mẫu riêng, không lấy từ tập thử tốc độ. Ví dụ: “Lá-7Q” khác “Lá-7O”, “-1” khác “-I”, lưu lần 1 khác lần 2, 31% khác 32%.
- **context:** ba ứng dụng bản mới. 18/18 vùng RGBA trả cùng thao tác khớp từng byte với vùng tương ứng lấy từ ảnh PNG toàn cửa sổ của cùng ứng dụng. Vùng hiệu ứng cũng khớp các mẫu từ B2. 15 lần thay đổi ít nhất 116 pixel, ba lần kéo lại về cùng đích đổi 0 pixel. Mỗi tiêu đề cửa sổ và mã box hiển thị ổn định trong từng phiên, khác nhau giữa ba box.
- **live:** sau khi xác nhận đúng chữ, client bấm Save. Sau khi xác nhận đúng dòng báo lưu hoặc đúng tiến độ và vị trí thanh trượt, client bấm trở lại ô nhập. Có 15 lượt như vậy. Ba thao tác kéo lặp lại giữ nguyên giá trị bị từ chối; không phát bấm tiếp. Lệnh click quay lại ô nhập được xác nhận qua sự kiện và focus, không coi đó là một lượt đối chiếu ảnh nữa.
- **altered:** 12 lượt hợp lệ. Ba ứng dụng đều kéo thật. Trước khi đưa cho bộ đối chiếu, trình thử thay đầu vào cuối phiên phía client: A nhận ảnh cũ của thanh tại 0%, B thấy đúng nhãn số nhưng tay nắm ở vị trí khác, C nhận đúng ảnh đích nhưng với dấu thời gian trước lúc nhả. Cả ba bị chặn. Nhật ký broker và ảnh thật ban đầu giữ nguyên. Đây là lỗi do trình thử đưa vào, không phải broker từng phát sai ảnh.
- Trong hai phiên cuối, thời gian cả ba ứng dụng cùng ghi nhận giữ chuột là 120,950 và 120,234 ms. Đó là kiểm tra đồng thời cho lệnh kéo 120 ms, **không phải độ trễ trả ảnh**. Đã đối chiếu riêng 12 bản lưu với byte UTF-8 mong đợi.
- **replay.py:** đọc lại 186 lệnh client, 198 dòng phía cấp quyền gồm 12 lượt khai báo khả năng, 72 ảnh toàn màn hình ứng dụng và toàn bộ quyết định. 33 ca âm riêng chạy qua bộ đối chiếu của nhóm đo; 3 ca khác dừng ngay ở bước kiểm tra sự kiện ứng dụng (không nhả, rút ngắn, sai đích). Không có lời gọi tới hàm phát lệnh kế. Đây là 36 lần phát lại ngoại tuyến, không phải 36 lần chạy trực tiếp. Chi tiết từng ca trong verdict.json.
- Bốn phiên đều giải phóng lần lượt 3 → 2 → 1 → 0, không còn hồ sơ, hạn mức đặt trước hay tiến trình con đã theo dõi.

## Giới hạn quan trọng

Bộ đối chiếu so sánh chính xác điểm ảnh của vùng chữ, thông báo hoặc cả nhãn và thanh kéo với mẫu đã biết, không chỉ kiểm tra ảnh có thay đổi. Không nhận dạng giao diện mô hình chưa thấy, không đọc chữ tổng quát. Cần tin cậy kênh cấp quyền, lịch sử lệnh, mẫu đối chiếu và đồng hồ cục bộ. Nếu hiệu ứng, font hoặc bố cục khác mẫu, không tự suy đoán là đúng.

Thực nghiệm xác nhận A và C có mã box khác nhau nhưng vùng ảnh nhập cùng chữ giống nhau từng byte. A và B lưu hai nội dung khác nhau nhưng vùng “đã lưu lần 1” cũng giống nhau. Mã băm và thông tin tương quan không phải chữ ký xác thực. Chỉ từ vùng ảnh không thể chứng minh nguồn nếu bị đổi nhãn sang vùng giống hệt, hay chứng minh nội dung tệp từ dòng báo lưu. Vì vậy kiểm tra ảnh toàn cửa sổ và byte tệp được tách riêng. Không có luồng ảnh chênh lệch cần giải mã: mỗi lần gửi trọn vùng RGBA. Thử sai mẫu, sai vị trí, ảnh cũ và không có thay đổi; không tuyên bố kiểm tra giao thức delta chưa có.

## Đọc lại

Python 3.11+ và Pillow. Từ thư mục chứa tệp này:

    sha256sum -c SHA256SUMS --quiet
    python3 -I -B replay.py

Đầu ra phải giống verdict.json. Mã SHA-256 nguồn B2, bản mới và oracle.py nằm trong mục sources của verdict.json. Không cần nhập hay khởi chạy phần mềm thử khi đọc lại.

## Tạo lại phiên mới

Cần Linux có namespace người dùng, Bubblewrap, PyQt5, Pillow, psutil. B2_ROOT và VISUAL_ROOT là hai bộ mã đúng mã băm. Chọn thư mục mới, chưa tồn tại ở từng bước.

    mkdir fresh
    python3 -I -B reference.py "$B2_ROOT" fresh/reference
    python3 -I -B cold_probe.py "$VISUAL_ROOT" fresh/reference fresh/context
    python3 -I -B gate.py "$VISUAL_ROOT" fresh/reference fresh/live noop
    python3 -I -B gate.py "$VISUAL_ROOT" fresh/reference fresh/altered altered
    python3 -I -B replay.py fresh

Không dùng lại định danh hoặc so thời gian giữa các lần chạy. Đây là kiểm tra tính đúng cho hệ thống cục bộ hợp tác, không phải chứng nhận môi trường đối địch.
