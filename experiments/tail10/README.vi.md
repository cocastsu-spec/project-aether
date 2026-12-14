# Aether • OneApp100, đo phần đuôi 10 ms

**Kết luận: chưa đạt.** Chạy trên Linux cloud chung, một app PyQt5 Offscreen và một client kiểm chứng chạy ở process khác. 100 view Notes trong cùng một app, cùng luồng Qt, một mmap 1024×640 BGRA và một cặp pipe có thứ tự. Không phải 100 hệ điều hành, con trỏ thật, máy tính cách ly, model AI, hay hai client thao tác song song. Không thay code production.

## Đọc kết quả

Thời gian tính từ trước khi gửi yêu cầu đến khi Qt nhận sự kiện phụ thuộc kế tiếp qua eventFilter, không phải lúc xếp hàng, báo OK hay khi client vừa gửi lệnh. Sau Open và Save phải có click vào ô nhập; sau Type phải bắt đầu Save. Mỗi lệnh đợi frame có đúng view, generation, seq và nội dung ảnh khớp chuẩn. Sau Save phải kiểm lại từng byte UTF-8 vừa ghi trên filesystem trước khi gửi click kế tiếp; không chỉ nhìn chữ “Saved”. Ghi đồng bộ rồi đóng và đọc lại, **không** fsync/đảm bảo sống sót sau mất điện. Mốc callback không gồm lúc thực thi xong lệnh kế tiếp.

Mỗi lượt giữ 100 view, 101 Open (gồm mở lại #1), 101 Type và 101 Save (gồm nối thêm ở #4), giữ 3 slider chồng nhau ≥120 ms, kiểm file sau burst, từ chối 8 đối chứng âm, đóng hết. 13 lượt đo, 8.333 frame, 1.313 Save. Đo thêm một lượt tạo chuẩn, không tính vào hiệu năng. Không cắt mẫu chậm. Số liệu dưới đây: p50 / p95 / max mili giây; sau dấu chấm phẩy là số lần >10 ms. p95 dùng nearest rank.

| Thiết kế | Open → callback | Type → callback | Save → callback |
| --- | --- | --- | --- |
| A (303 mỗi thao tác) | 8,06 / 21,74 / 40,46; 97 | 5,40 / 13,65 / 61,77; 39 | 6,31 / 13,32 / 46,76; 51 |
| B (303) | 6,20 / 20,53 / 64,90; 76 | 2,42 / 9,06 / 43,69; 15 | 3,25 / 14,28 / 33,22; 26 |
| C (303) | 6,36 / 13,65 / 32,23; 39 | 3,38 / 9,88 / 18,05; 14 | 4,58 / 13,12 / 43,94; 26 |
| A đối chứng (202) | 8,61 / 18,66 / 52,21; 75 | 5,32 / 13,11 / 39,47; 24 | 6,28 / 12,68 / 29,53; 33 |
| C đối chứng (202) | 5,57 / 15,15 / 67,16; 28 | 3,24 / 9,29 / 18,89; 9 | 4,20 / 12,29 / 20,40; 16 |

A1 B1 B2 A2 A3 B3, rồi C1 C2 C3. Đo lại A4 C4 C5 A5 không chồng bài đo của nhóm hai client, nhưng không kiểm soát được mọi tải khác trên host. C4 #92 Open mất 62,211 ms trong bước vẽ (62,127 ms CPU tiến trình), C4 #89 Save riêng bước ghi file đã mất 10,071 ms (10,062 ms CPU). A5 #88 Save chậm ở trước tiếp nhận 14,836 và sau vẽ đến nhận kết quả 9,254 ms, ghi chỉ 0,393 ms. Không thể đổ tất cả cho đĩa hoặc việc bị ngắt CPU. CPU tiến trình không phải thời gian riêng thread; không suy ra nguyên nhân từ một đỉnh.

Burst giả lập 100 click cùng thời điểm xếp hàng, client lần lượt xử lý, đo đến kiểm ảnh chứ không đến callback tiếp. C đối chứng 194/200 trễ, lớn nhất 340,35 ms; A 198/200, lớn nhất 712,31 ms. Không đánh đồng burst với giờ phục vụ khi rảnh. Khởi động app đến khớp ảnh nhà 126,47–338,38 ms cho C1–C5, chưa tính tạo chuẩn.

## Chi phí và ranh giới đúng/sai

- A: ứng dụng chuẩn gắn mốc thời gian, kiểm SHA-256 toàn ảnh 2.621.440 byte. B: cùng ảnh và ứng dụng nhưng so byte chính xác trên 160 lát 16 KiB. 1.889 lát chuẩn riêng biệt, nén 1.008.246 byte, giải nén 30.949.376 byte, phí nạp trước 173–217 ms. Đây là từ điển riêng cho kịch bản đã biết, không phải giảm RAM chung. Nó không tạo ảnh thay ứng dụng.
- C: Qt vẽ QRegion, kiểm SHA-256 ba dải ngang y=[100,171), [198,279), [484,560), 933.888 byte cho Open/Entry/Type/Save (tiêu đề, nội dung, trạng thái, nút, dấu chuột). Các thao tác khác vẫn kiểm cả ảnh. **Ngoài dải có thể chứa ảnh cũ của view khác**; tuyệt đối không xuất buffer này cho client không tin cậy. Chỉ chứng minh các dải trong fixture, không chứng minh đầy đủ GUI. Tham chiếu dải tính offline từ bản chuẩn đã khớp toàn bộ 641 hash cũ.
- Đỉnh RSS đo được app + verifier A/B/C ban đầu là 72,11/104,83/67,54 MB thập phân; C đo lại 58,20 MB sẵn sàng → khoảng 66,47 MB với 100 view; bước tăng RSS lớn nhất giữa hai mốc kế tiếp 299.008 byte, đỉnh 67,27 MB. Không chia đều RAM nền để tuyên bố từng box đạt 10 MB. Mỗi mốc sau một chuỗi thao tác còn có log và bộ nhớ client. Không có cgroup: không bao gồm kernel, cache hệ thống, bộ tạo chuẩn hay tiến trình điều phối bài thử. Xem PSS, RSS, tổng VmHWM và số liệu từng mốc ở summary và raw JSON.
- Mốc đồng hồ monotonic ns, CPU process_time_ns; đơn vị tổng hợp ms/byte. Đọc summary.json để xem verified, next_sent, next_app, pha chậm nhất và các lần nhả slider. Log chỉ giữ timestamp và digest, không lưu mọi ảnh; có 9 mẫu raw ở #1,44,100 sau Entry A1/B1/C1. Đối chiếu offline kiểm 641 khung chuẩn, mẫu ảnh, thứ tự biên nhận, đúng lệnh phụ thuộc, digest file đầy đủ và mọi lượt. Kiểm ảnh thực tế từng lệnh chạy trực tiếp trong client; không thể tái xác minh độc lập các ảnh thực không lưu.

## Tái lập

Nguồn OneApp100 ZIP SHA-256 b58135383568aa8f6e0d30c2d67db74d18a924356176f3f971c355c3de39d359. build.py kiểm pin original.py và original_bench.py trước khi sinh instrumented.py và bench.py; roi_build.py sinh roi.py và roi_bench.py. Cần Linux có /proc, /usr/bin/python3 (đã thử Python 3.13), PyQt5 Qt 5.15.15, font DejaVu Sans, offscreen, không bật -O. Khác font/Qt có thể làm hỏng kiểm ảnh, không tự thay chuẩn.

Kiểm chứng bản đính kèm từ thư mục đã giải nén:
```sh
sha256sum -c SHA256SUMS --quiet
/usr/bin/python3 -IB audit_new.py > checked.json
cmp checked.json summary.json
```

Chạy mới ở thư mục trống, không đặt AETHER_ROOT hoặc AETHER_TRIAL:
```sh
mkdir fresh
cp *.py original_hashes.json fresh/
cd fresh
/usr/bin/python3 -IB build.py
/usr/bin/python3 -IB roi_build.py
/usr/bin/python3 -IB bench.py run
/usr/bin/python3 -IB roi_bench.py runsC
/usr/bin/python3 -IB matched.py matched
/usr/bin/python3 -IB audit_new.py > summary-new.json
```
