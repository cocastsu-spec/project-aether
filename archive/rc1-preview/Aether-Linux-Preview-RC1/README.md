# Aether · Bản thử nghiệm Linux

Mở [bảng điều khiển](evidence/ui/walkthrough/console.png) hoặc xem ba bản ghi [A](evidence/qa-n3/box-00.mp4), [B](evidence/qa-n3/box-01.mp4), [C](evidence/qa-n3/box-02.mp4). Đây là các tệp ghi riêng. Bằng chứng thao tác chồng thời gian nằm trong [nhật ký kiểm thử](evidence/qa-n3/report.json), không phải ở việc ba video có cùng thời lượng.

**Phạm vi:** Aether hiện cấp riêng một ứng dụng Qt có tích hợp sẵn cho mỗi box. Trên cloud kiểm thử, ba tiến trình ứng dụng nhận thao tác cùng lúc. Một box kéo thanh trượt trong khi hai box kia nhấp và gõ. Bài kiểm tra đảo vai ba lượt, kiểm tra mã nhận diện từng ảnh và từng video, sau đó xoá một box và kiểm tra hai box kia còn dùng được.

**Chưa phải máy tính độc lập hoàn chỉnh.** Bản này chưa cấp desktop đa cửa sổ cho từng agent. Không có xác nhận đã chạy song song ba agent AI thật, hoạt động Internet, giới hạn tài nguyên cứng, bảo vệ trước mã không tin cậy hay bản Windows. Xem [bảng nghiệm thu](VERIFICATION.md) trước khi đánh giá.

## Chạy thử trên Linux

Bản này phân phối dưới dạng mã nguồn Python chạy trực tiếp. Chương trình cài đặt chỉ sao chép tệp vào thư mục mới, không tải gói, sửa hệ thống hay cần quyền quản trị. Đã thử cài mới ở một thư mục khác trên cùng máy Debian 13 x86-64. Chưa kiểm chứng trên một máy Linux sạch khác.

Điều kiện:

- Python 3.11 trở lên. Tiến trình giao diện dùng **/usr/bin/python3** và PyQt5 (QtWidgets, QtTest và plugin offscreen), Fontconfig, phông Unicode. Các gói tương ứng trên Debian gồm **python3-pyqt5**, **fontconfig**, **fonts-dejavu-core**.
- Linux có **util-linux** (unshare), **bubblewrap** hỗ trợ --disable-userns và --ro-bind-data; hệ thống cho phép tạo namespace người dùng và mạng không cần quyền root. Cần /proc, /usr và /etc/fonts theo bố cục Debian. Chạy với tài khoản thường. Không bỏ cơ chế cách ly khi môi trường từ chối.
- FFmpeg và ffprobe có hỗ trợ PNG và libx264 cho video và quy trình kiểm tra giao diện. Bài QA dùng Python 3 với **psutil** và **Pillow** (trên Debian: python3-psutil, python3-pil). Có thể chạy QA bằng trình Python khác với Python hệ thống nếu có đủ hai thư viện này.
- Để thao tác trực tiếp trên bảng điều khiển, cần một phiên đồ hoạ của chính người vận hành. Kiểm thử tự động dùng chế độ offscreen, không cần màn hình. Kiểm tra độc lập Firefox là tuỳ chọn; không có trình duyệt đi kèm gói.

Giải nén, mở terminal trong thư mục có tệp aether.py rồi chạy:

~~~sh
python3 aether.py check
python3 aether.py install "$HOME/Aether-preview"
cd "$HOME/Aether-preview"
python3 aether.py doctor
python3 aether.py smoke
~~~

Lệnh install yêu cầu một đường dẫn **chưa tồn tại**. Đổi tên nếu bạn đã cài thử trước đó. Có thể chạy trực tiếp từ thư mục đã giải nén nếu không muốn sao chép. Doctor chỉ khảo sát điều kiện. local_socket_created=false chặn desktop X11/Wayland, không nhất thiết chặn ứng dụng Qt offscreen. Nếu smoke báo lỗi, kiểm tra các điều kiện trên và quyền của môi trường trước khi mở bảng điều khiển.

### Có màn hình

~~~sh
python3 aether.py ui
~~~

Chọn **Tạo box** hai lần, đặt tên và nhiệm vụ khác nhau. Nhập ghi chú riêng, chuyển box, thử kéo thanh trượt và chụp ảnh. Bấm **Quay video** rồi **Dừng quay** trước khi dừng box. Xem [hướng dẫn bảng điều khiển](ui/README.md) để biết cách mở nhật ký và nơi lưu tệp. Dữ liệu và bằng chứng có thể còn trên đĩa sau khi đóng ứng dụng. Chỉ dùng nội dung thử nghiệm, không nhập thông tin bí mật.

### Không cần màn hình

Mỗi đường dẫn đầu ra phải là thư mục mới. Không chạy Python với -O khi xác minh.

~~~sh
python3 aether.py test
python3 aether.py verify-ui ../aether-ui-run
python3 aether.py qa ../aether-qa-run --n 3 --record 10
python3 -B qa/replay.py --negatives ../aether-qa-run
python3 aether.py record ../aether-video-run
~~~

Các lệnh lần lượt kiểm tra vòng đời, bấm các nút thật của bảng điều khiển, ghi lại ba ứng dụng có đánh dấu, kiểm tra chéo dữ liệu và chạy quy trình ghi hình hai hộp ghi chú. Kết quả mới phụ thuộc môi trường. Mỗi vòng có định danh, thời gian, ảnh và mã băm riêng nên không so khớp tệp theo từng byte giữa hai lần chạy. Không có số lượng box đảm bảo sẵn.

## Bản đồ mã nguồn

| Thành phần | Xem ở đâu |
|---|---|
| Kiểm tra gói, cài riêng và chạy lại | [aether.py](aether.py), [SHA256SUMS](SHA256SUMS) |
| Tạo, quản lý và thu hồi box | [runtime](runtime/), [bộ kiểm thử](runtime/tests/) |
| Điều khiển và ghi hình ứng dụng | [graphics](graphics/README.md) |
| Bảng điều khiển | [ui](ui/README.md) |
| Tạo tình huống, ghi nhận sự kiện và đối chiếu bằng chứng | [qa/gui_gate.py](qa/gui_gate.py), [qa/replay.py](qa/replay.py) |
| Mục tiêu, thiết kế, quyết định | [MISSION](docs/MISSION.md), [ARCHITECTURE](docs/ARCHITECTURE.md), [DECISIONS](docs/DECISIONS.md) |
| Thử nghiệm nền tảng | [Linux](linux/release/LINUX.md), [Windows](windows/WINDOWS.md) |
| Kết quả từ bản đã cài | [VERIFICATION](VERIFICATION.md), [danh mục mã nguồn và lệnh](evidence/qualification.json) |

Gói riêng phục vụ thử nghiệm, không bao gồm tệp nhị phân hoặc bộ cài của bên thứ ba. Quyền sử dụng và phân phối các phụ thuộc do từng dự án quy định. SHA256SUMS phát hiện tệp bất ngờ thay đổi trong danh mục, không thay cho chữ ký số hay kiểm toán an toàn. Trước khi chạy, đối chiếu SHA-256 của ZIP với mã được gửi riêng nếu có.
