# Aether • thử 2 client dùng chung một ứng dụng

**Kết luận: chưa đạt trần 10 ms.** Hai tiến trình xác minh C có thể dùng một ứng dụng Notes Qt offscreen. A có thể giữ ảnh mà không giữ khóa chờ và B vẫn thao tác được, nhưng các lệnh trên cùng giao diện Qt vẫn xếp hàng. Đây là thử nghiệm riêng trên Linux, chưa tích hợp vào sản phẩm, không phải Windows, desktop độc lập, điều khiển AI hay 100 box.

## Kết quả giữ nguyên cả lần trễ

Mỗi phương án chạy 2 lần độc lập. Mỗi lần gồm 24 vòng A giữ ảnh ít nhất 50 ms, 32 vòng A và B cùng nhận hẹn giờ rồi tranh lượt, thêm 1 vòng mỗi client bị mất phản hồi Save có chủ ý. Một vòng có hai tài liệu. Thời gian chạy ấm không tính vòng mất phản hồi. "Mở" là yêu cầu mới đến khi client xác minh ảnh đúng nhãn và generation. "Hành động" là đầu yêu cầu nhấn ô, nhập hoặc Save → kiểm tra ảnh và kiểm tra cả byte khi Save → Qt nhận sự kiện cuối của thao tác tiếp theo. Mốc nhận lấy từ eventFilter, không phải lúc tính xong tác dụng của thao tác tiếp theo.

| Chỉ số | Gốc của bài thử: SHA cả ảnh | ROI + tái dùng 2 cây widget |
|---|---:|---:|
| A đọc đúng ảnh nhập ban đầu sau khi giữ | 48/48 | 48/48 |
| Trước lúc A đọc: B đã xác minh Save và byte | 42/48 | 47/48 |
| Trước lúc A đọc: Qt đã nhận click tiếp của B | 41/48 | 46/48 |
| Trước lúc A đọc: B đã xác minh cả click tiếp | 39/48 | 44/48 |
| Hai chuỗi cùng hẹn giờ có giao nhau | 64/64 | 64/64 |
| Mở vượt 10 ms / 224; max | 120; 80,484 ms | 54; 77,344 ms |
| Hành động vượt 10 ms / 624; max | 194; 75,486 ms | 206; 97,448 ms |
| Mở kép p50 / p95 (128 lần) | 11,725 / 24,576 ms | 7,197 / 23,051 ms |
| Nhập → Save, kép, p95 / max | 16,528 / 70,900 ms | 32,988 / 86,832 ms |
| Save → click kế, kép, p95 / max | 20,076 / 75,486 ms | 33,454 / 97,448 ms |
| Chờ từ trước lúc gửi đến khi app đọc, kép, max | 62,356 ms | 72,931 ms |
| Tổng RSS / PSS cao nhất đã lấy mẫu, MB | 73,626 / 58,410 | 67,826 / 52,532 |

624 = 224 × 3 trừ 48 lần chủ ý cho A chờ sau khi nhập. Không bỏ lần trễ tự nhiên. Các lượt mở → click đầu là chỉ số riêng trong summary.json, không nằm ở 624. Nếu A chưa đọc ngay sau 50 ms, kiểm tra B dùng mốc thực tế A bắt đầu đọc, không phải hạn cứng 50 ms. Mọi lượt cuối cùng hoàn tất. So sánh hai phương án được chạy nối tiếp, không ngẫu nhiên hóa tải máy. ROI cải thiện trung vị mở quan sát được, nhưng **nhiều lượt hành động quá hạn hơn**. Không thể quy hết trễ cho GPU, CPU hay riêng Qt. Chỉ tính đến sự kiện của client lập trình sẵn, không tính mô hình suy luận.

## Cách kiểm chứng

- Mỗi lần có một app Qt 5.15.15, hai client ngoài app với PID khác nhau và một bộ điều phối. Một phiên dựng ảnh chuẩn đã thoát trước khi đo; không có hai instance Notes đồng thời. Mỗi client có một cặp pipe riêng và một vùng ảnh chỉ đọc riêng, do tiến trình mẹ cấp. Hai bộ đệm cố định, mỗi bộ 1024 × 640 × 4 = 2.621.440 byte. Client gửi generation, số lệnh tăng và ACK ảnh trước. App định tuyến theo pipe, không chỉ tin ID của gói.
- Mỗi vòng: mở view → nhấn ô → nhập chuỗi riêng bằng IME → nhấn Save → nhấn lại ô. Ảnh có tên Workspace + generation, chuỗi và trạng thái thật do Qt vẽ. Mỗi client tính SHA-256 và đối chiếu bộ chuẩn dựng trước bằng chính ứng dụng. So với gốc, thư mục ROI/ vẫn vẽ cả ảnh nhưng băm ba dải theo y [104,168), [204,274), [490,554), tổng 811.008 byte. Ngoài vùng đó chưa được xác minh trên mọi khung. Ba ảnh PNG mẫu mỗi lần khớp toàn bộ giữa 4 lần chạy. Đây không phải nhận diện hình ảnh tổng quát hay oracle chức năng độc lập.
- A giữ ảnh nhập chưa ACK, thử Save không ACK rồi mới đọc ảnh. B bắt đầu sau báo giữ. Trên mỗi phương án có 1.436 yêu cầu gồm cả đóng và kiểm tra lỗi: 1.364 OK, 52 BUSY (48 thử ghi đè khi giữ, 4 ACK sai), 4 STALE (generation cũ sau mở lại), 4 WRONG (đích khác), 4 DROPPED, 4 UNKNOWN, 4 DUPLICATE. BUSY là chủ ý, không phải các lần chậm bị loại. Có 228 lần ghi đúng byte, gồm 4 mất phản hồi sau ghi; client chờ 25 ms, kiểm tệp, truy vấn UNKNOWN, thử lại có kiểm soát đúng ID bị từ chối trước khi dispatch. Không chứng minh phục hồi sau crash hay lưu bền fsync. Tệp mỗi vòng do cả client và bộ điều phối đọc, sau đó đóng A, đọc lại tệp B rồi đóng B. Bộ nhớ đệm được tái sử dụng ở cùng một chủ sở hữu; không chứng minh xóa an toàn khi chuyển chủ.
- Không có khóa xuyên kênh chờ ACK ảnh nhưng một vòng sự kiện Qt xử lý lệnh tuần tự. Các client tin cậy cùng UID, thư mục thử dùng chung, không có biên cách ly bảo mật. Không đo cursor hệ điều hành. Các định danh bí mật tạo lúc chạy không được đưa vào gói.
- RAM: byte thập phân, lấy mẫu qua /proc mỗi giai đoạn. Trước tạo view đã có app và bộ điều phối, ảnh sẵn sàng của app dùng bộ đệm số 1. Bản ROI: cơ sở RSS/PSS 54,215–54,219 / 47,646–47,650 MB. Sau chuẩn bị hai cây widget và cả hai client nhưng chưa mở view: 61,854–61,862 / 51,926–51,934 MB, gồm chi phí khởi chạy riêng B thêm 2,429–2,433 / 0,737–0,741 MB. Khi hai view hoạt động, mức tăng tối đa trên cơ sở đã có client là 5,964 / 0,598 MB; so với cơ sở chỉ có app và bộ điều phối là 13,607 / 4,882 MB cho cả hai. Chia đôi mức tăng sau chỉ là bình quân, không phải trần từng view. PSS chia tỷ lệ trang dùng chung, RSS tính lặp; không có cgroup bảo đảm. Mỗi client RSS khi chạy tối đa 5,12 MB, PSS 2,371 MB. Không tính riêng toàn bộ kernel và page cache. Thống kê từng PID ở trial.json.
- Thời gian từ gọi tạo app đến nhận tín hiệu đã vẽ màn hình đầu: 266,374 và 197,525 ms ở gốc; 173,135 và 237,397 ms ở ROI. Chưa bao gồm chuẩn bị cây widget/khởi động client. Giai đoạn thử nhanh trước thu thập phát hiện lỗi xuống dòng ở bắt tay chuẩn bị pool; đã sửa trước 2 lần chính thức. Không bỏ đuôi trễ từ các lần chính thức.

## Kiểm toán và chạy lại

Làm việc trong thư mục giải nén riêng. Linux x86-64, Python hệ thống (/usr/bin/python3, PyQt5 và Pillow), font DejaVu Sans, GCC, OpenSSL 3 và header libcrypto. Không dùng Python -O hoặc -DNDEBUG vì kiểm tra có assert.

```sh
sha256sum -c SHA256SUMS
/usr/bin/python3 -IB audit.py test1 test2 | cmp - summary.json
(cd ROI && /usr/bin/python3 -IB audit.py test1 test2 | cmp - summary.json)
/usr/bin/python3 -IB combined.py
```

Để chạy lại, dùng thư mục mới chưa có fresh1, fresh2:
```sh
set -eu
for v in . ROI; do
 (
  cd "$v"
  /usr/bin/python3 -IB prepare.py
  if [ -f pool.py ]; then /usr/bin/python3 -IB pool.py; fi
  gcc -std=c11 -O2 -Wall -Wextra -Wno-deprecated-declarations -o peer peer.c -lcrypto
  /usr/bin/python3 -IB run.py fresh1 24 32
  /usr/bin/python3 -IB run.py fresh2 24 32
  if [ -f pool.py ]; then converter=../convert.py; else converter=convert.py; fi
  /usr/bin/python3 -IB "$converter" fresh1 fresh2
  /usr/bin/python3 -IB audit.py fresh1 fresh2 > fresh-summary.json
 )
done
```

Mỗi file peer-*.trace ghi các cột: generation, client, lệnh, kết quả, số ảnh, số ghi cộng dồn, bắt đầu, đã gửi, app đọc, sự kiện Qt, render xong, client nhận, bắt đầu đọc ảnh, xác minh xong, SHA ảnh. Thời điểm là ns CLOCK_MONOTONIC cùng nhân. 0 biểu thị mốc không có ở client. Dòng DROPPED không có mốc server; kết quả ghi kiểm qua tệp, lookup và tổng cuối. Vòng 1 lưu thêm PNG ngoài các mốc xác minh, có thể làm tăng thời gian đến lệnh tiếp; vòng 2 có thêm phép thử âm sau mở. Các ảnh .bgra trung gian được thay bằng PNG không mất dữ liệu trong gói. trial.json có dấu vân tay nguồn chạy. notes.orig.py trích từ Aether-OneApp100-QA.zip, SHA-256 của ZIP b58135383568aa8f6e0d30c2d67db74d18a924356176f3f971c355c3de39d359; mã Notes SHA-256 5587194f21bd41106d1e2939ed811d9e2650163db8db93bf44896d87a6f9b303.

