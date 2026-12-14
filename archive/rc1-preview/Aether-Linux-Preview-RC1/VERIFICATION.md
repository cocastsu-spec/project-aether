# Aether · Kết quả kiểm chứng RC1

**Bản thử nghiệm nội bộ, chưa nghiệm thu sản phẩm.** Đã kiểm tra từ một bản cài thư mục mới trên cùng cloud Linux. Mã nguồn Python đóng băng: **6aac489595c99b3b2672b7044b2fa953293e7c3c37a8a4c15e9eb1b97ceefba8**. Danh mục tệp, SHA-256 và lệnh thực tế nằm trong [qualification.json](evidence/qualification.json). Các thao tác sử dụng dữ liệu thử nghiệm.

## Chức năng đã kiểm tra

| Bài kiểm tra | Quan sát | Bằng chứng |
|---|---|---|
| Vòng đời | 14/14 kiểm thử qua, không bỏ qua bài nào. Kiểm tra giữ quyền, đổi thế hệ, tiến trình thoát, dừng, thu hồi và chế độ offline. | [Nhật ký](evidence/unittest.txt), [smoke](evidence/smoke.json) |
| Bảng điều khiển | 16 mục kiểm tra bằng Qt Test. Hai ứng dụng thật, ghi chú tiếng Việt, kéo thả, bật/tắt ghi hình, chụp ảnh, tạm dừng, chạy lại và xoá hết box. Kiểm tra offscreen, không phải thao tác thủ công trên desktop. | [Ảnh](evidence/ui/walkthrough/console.png), [báo cáo](evidence/ui/walkthrough/report.json), [tệp từng box](evidence/ui/walkthrough/evidence/) |
| Ba ứng dụng Qt cùng hoạt động | Đảo vai ba lượt. Trong mỗi lần kéo, khoảng thời gian hai bên còn lại cùng nhấp/gõ trùng nhau 79.11 / 78.70 / 80.72 ms. Có chuyển động thanh trượt trong khoảng đó. Không thấy sự kiện sai box, không còn tiến trình đã lấy mẫu sau khi dọn. Đây là tác vụ kiểm thử, không phải ba tác tử LLM. | [Thời điểm và định danh](evidence/qa-n3/report.json), [ảnh, video và nhật ký](evidence/qa-n3/) |
| Ghi hình | Ba MP4 kiểm tra theo mã màu từng box, lần lượt 41, 43, 45 khung hình. Một kiểm tra riêng với hai cửa sổ ghi chú xác nhận có nhiều khung hình khác nhau và hai lượt kéo/gõ chồng thời gian. Video không có âm thanh và không đảm bảo giữ mọi khung hình thời gian thực. | [Mã băm](evidence/qa-n3/sha256.json), [hai ứng dụng ghi chú](evidence/media/result.json) |
| Sai lệch và cô lập | Bài kiểm tra từ chối 17 trường hợp dữ liệu sai trên lượt ba box, gồm phím lẫn, sự kiện nối tiếp, thanh trượt đứng yên, ảnh cũ và ảnh sai box. Mỗi worker có các namespace riêng. Tệp thử của box khác và của tiến trình quản lý không xuất hiện trong môi trường offline. Không phải chứng nhận an toàn cho mã không tin cậy. | [Đối chứng](evidence/replay.json), [quyền và giới hạn](runtime/README.md) |
| Firefox ESR độc lập | Hai tiến trình render HTML/JavaScript cục bộ trong hồ sơ riêng; hoạt động JavaScript chồng 350 ms. Đúng mã hình ảnh của từng trang. Chỉ là thử nghiệm riêng ngoài Fleet, chưa có điều khiển trình duyệt tương tác hoặc Internet. | [Kết quả phát lại](evidence/firefox/report.json), [ảnh A](evidence/firefox/A.png), [ảnh B](evidence/firefox/B.png), [cách tái hiện](browser/release/BROWSER.md) |

## Đo chi phí

Tám bài chạy đạt trong một đợt ngắn, lần lượt từ hai tới bốn ứng dụng Qt. Ba cặp thử ở N=3 đảo thứ tự bật/tắt ghi hình. Dưới đây là trung vị của ba lần trong từng chế độ; mỗi hộp dùng khung 1024 × 640. Đây là chi phí của nhóm tiến trình con trong cửa sổ thử, không phải toàn bộ máy chủ.

| Chỉ số | Không quay | Yêu cầu 10 khung/s |
|---|---:|---:|
| CPU cộng dồn / thời gian thực (số lõi tương đương) | 0.068 | 0.525 |
| PSS nhóm tiến trình sau chuỗi thao tác (MiB) | 91.0 | 149.9 |
| Lệnh nhấp (ms) | 1.10 | 0.93 |
| Lệnh lấy ảnh (ms) | 14.57 | 14.74 |

[Toàn bộ số liệu](evidence/benchmark/summary.json) · [Nguồn đã ghim](evidence/benchmark/pinned.json) · [Các lần chạy và hình ảnh](evidence/benchmark/). Chạy lại bằng **python3 -B qa/benchmark.py --pairs 3 --ramp 4 --out ../aether-benchmark-new**. PSS phân bổ bộ nhớ dùng chung theo tỷ lệ. Thời gian lệnh bao gồm giao tiếp với worker. Không suy ra năng lực cực đại hay bảo đảm độ trễ từ tám lần chạy. Chưa đo GPU.

## Phần chưa đạt yêu cầu

- **Bị chặn:** [cloud từ chối tạo socket Unix](evidence/host_gate.json) nên chưa chạy desktop X11 hoặc Wayland. [Thử nghiệm Linux](linux/release/LINUX.md) lưu kết quả âm tính. Không tự chuyển qua màn hình của máy chủ.
- **Chưa kiểm thử:** desktop Windows, ứng dụng bất kỳ, website trực tuyến, điều khiển và quyền riêng của nhiều agent AI thật, clipboard riêng, cài đặt ứng dụng, audio, GPU, khôi phục sau khi trình quản lý khởi động lại, snapshot RAM hoặc clone, điều khiển máy từ xa và công suất bền vững. [Tiêu chí gốc](docs/MISSION.md) là mục tiêu, không phải kết quả.
- **Giới hạn triển khai:** chỉ có ứng dụng được phê duyệt. Chia sẻ kernel máy chủ. Nhãn chủ sở hữu không phải tài khoản người dùng. Không dùng để chạy tải không tin cậy hoặc thao tác với thông tin thật. Bản thử nghiệm không phải bản nhị phân độc lập cho Windows.
- **Nguồn gốc:** bằng chứng của ứng viên này nằm trong **evidence/**. Các thư mục **qa/results/**, **runtime/evidence/**, **browser/release/evidence/** và **docs/STATUS.md** là mốc trước đó có dòng thời gian riêng. Không lấy các số cũ làm kết quả của bản hiện tại. Một lần trước bị loại vì tệp nguồn thay đổi trong lúc chạy; các kết quả mới sử dụng mã nguồn đã cố định.
