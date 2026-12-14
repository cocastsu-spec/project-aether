# TEST 08 · Chi phí của Box trên bản Linux đã cài

**Kết luận theo phạm vi:** sáu mức 1, 2, 4, 8, 10 và 11 Box ngoại tuyến đã chạy đủ bài đo ngắn bằng API công khai Fleet/Computer từ Aether-Visual20-Linux. Không có mức nào trễ chu kỳ 250 ms hoặc thất lạc phản hồi. **11 chỉ là mức thử cao nhất, không phải số Box tối đa chạy ổn định.** Không chứng minh tải máy tính để bàn độc lập, trình duyệt/Tauri, nhiều kênh MCP, GPU hay độ bền dài hạn.

Giữ một tiến trình điều phối mới cho mỗi mức; không sửa mã đã phát hành. Mỗi Box chạy ứng dụng ghi chú Qt 5.15.15 thật, 1024 × 640, có vùng nhập và thanh trượt, bằng backend qt-offscreen. Một Fleet sở hữu tất cả các Box trong mỗi phép đo. Không có máy chủ màn hình độc lập khi Box rỗng. Không phải 11 agent mô hình.

## Bộ nhớ · MiB

PSS phân bổ thư viện dùng chung theo tỷ lệ, không cộng trùng như RSS. Các cột tổng gồm cả bộ đo, không phải RAM một Box. Mốc trước đã nạp thư viện, tạo Fleet và khởi động nhóm luồng đo. Chênh lệch nhỏ khi rỗng bao gồm nhiễu bộ cấp phát; không phải chi phí một phiên desktop.

| Box | PSS trước | PSS rỗng | Tăng khi rỗng | Có Qt | Tăng do khởi chạy Qt | Cuối tải | Cuối tải + ghi | RSS cuối tải | RSS tải + ghi |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 15,744 | 15,764 | 0,020 | 42,462 | 26,698 | 50,658 | 77,916 | 73,309 | 106,824 |
| 2 | 15,717 | 15,744 | 0,027 | 78,871 | 63,127 | 94,047 | 136,780 | 127,836 | 194,824 |
| 4 | 17,245 | 17,272 | 0,027 | 120,107 | 102,835 | 148,789 | 217,860 | 229,270 | 363,316 |
| 8 | 17,308 | 17,351 | 0,043 | 201,383 | 184,032 | 255,718 | 376,784 | 430,777 | 698,535 |
| 10 | 16,809 | 16,859 | 0,051 | 240,659 | 223,800 | 310,191 | 457,729 | 532,207 | 866,980 |
| 11 | 16,942 | 16,993 | 0,051 | 262,870 | 245,877 | 341,377 | 497,864 | 586,758 | 954,758 |

Phân rã PSS theo nhóm tiến trình. Bộ điều phối gồm runtime, bộ đo, giải mã ảnh và bộ nhớ đệm Python, nên không thể gán toàn bộ cho hạ tầng sản phẩm. Qt bao gồm ứng dụng, toolkit và adapter sự kiện nằm trong cùng tiến trình. bwrap là hai tiến trình bọc mỗi Box. Bộ mã hóa đo trong lúc FFmpeg còn sống, trước khi xả luồng. Đây là ảnh chụp thời điểm, không phải đỉnh RSS.

| Box | Điều phối (tải) | bwrap | Qt | Điều phối (ghi) | bwrap | Qt | FFmpeg | Chênh tổng khi ghi |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 21,05 | 0,29 | 29,32 | 20,86 | 0,28 | 28,63 | 28,14 | 27,26 |
| 2 | 28,81 | 0,70 | 64,54 | 28,66 | 0,66 | 64,36 | 43,11 | 42,73 |
| 4 | 36,43 | 1,22 | 111,14 | 36,46 | 1,16 | 111,29 | 68,96 | 69,07 |
| 8 | 50,50 | 2,18 | 203,04 | 50,91 | 2,11 | 203,86 | 119,90 | 121,07 |
| 10 | 58,48 | 2,69 | 249,02 | 58,88 | 2,60 | 250,26 | 145,99 | 147,54 |
| 11 | 66,24 | 2,93 | 272,21 | 66,80 | 2,77 | 269,73 | 158,57 | 156,49 |

## CPU và ghi hình

Đơn vị là số lõi tương đương trong từng cửa sổ đo (1,00 = một giây CPU mỗi giây thực). Không chia theo số CPU toàn hệ thống. Từng PID có mốc đo riêng, kiểm tra PID và số tick lúc sinh. Dùng CPU tích lũy theo /proc ở 100 tick/giây cho worker và process_time cho tiến trình điều phối. Một số giá trị thấp được làm tròn về 0, không có nghĩa là không làm việc.

| Box | Nghỉ 2 giây | Tải | Tải + ghi | Tăng | Điều phối khi ghi | Qt khi ghi | FFmpeg | Khung đã giải mã | Mở / dừng ghi, ms |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0,001 | 0,111 | 0,175 | 0,064 | 0,028 | 0,147 | 0,000 | 19 | 20,38 / 112,54 |
| 2 | 0,016 | 0,220 | 0,342 | 0,123 | 0,053 | 0,289 | 0,000 | 38 | 22,33 / 116,01 |
| 4 | 0,008 | 0,423 | 0,688 | 0,265 | 0,106 | 0,580 | 0,002 | 76 | 36,02 / 150,46 |
| 8 | 0,017 | 0,970 | 1,548 | 0,578 | 0,224 | 1,317 | 0,007 | 152 | 76,34 / 263,03 |
| 10 | 0,018 | 1,219 | 1,827 | 0,608 | 0,281 | 1,546 | 0,000 | 190 | 93,60 / 257,24 |
| 11 | 0,047 | 1,422 | 2,038 | 0,616 | 0,300 | 1,733 | 0,005 | 209 | 89,82 / 383,69 |

Chạy cùng chuỗi hành động trong 4 giây trước và 4 giây trong lúc ghi ở 4 fps, không tính mở/dừng encoder vào cửa sổ CPU. Ghi bắt đầu trước tải khoảng 0,35 giây và có thêm khung đầu/cuối, nên 19 khung/clip không phải 19 khung thu trong đúng 4 giây. Đếm 684 khung trên 36 video MP4; 0 lần bỏ do hàng đợi encoder theo bộ ghi. Giải mã độc lập bằng FFmpeg: từng khung gần dải mã Box của chính nó nhất theo sai số độ sáng, mọi clip có dịch chuyển thanh trượt >500 px. Không dùng số khung làm cam kết nhịp đều. Không coi chênh CPU là tác động nhân quả chính xác: tải ghi luôn chạy sau tải thường, lịch sử nhập dài hơn, CPU dùng chung.

### Đối chứng tính cả lúc kết thúc ghi

**Không dùng cột FFmpeg gần 0 ở bảng trước để kết luận ghi hình miễn phí.** Trong lượt ghi ngắn, phần mã hóa có thể bị đẩy tới khi xả luồng. Thử bổ sung cùng 16 chu kỳ/Box, tính từ trước khi mở đến sau khi đóng encoder và lưu bằng chứng. Tổng CPU lần này bao gồm CPU điều phối, các worker đang sống và tick CPU của tiến trình con đã thu hồi (cutime + cstime). Khi không ghi, số tick con đã thu hồi bằng 0. Đơn vị bảng dưới là **giây CPU cho cả lượt**, không phải số lõi. Có thêm thời gian mở, chờ khoảng 0,35 giây, xả encoder và sao chép clip. Không ghép dữ liệu phép thử phụ vào lượt chính.

| Box | Không ghi | Ghi, gồm kết thúc | Trong đó CPU của tiến trình con đã thu hồi | Chênh lệch |
|---:|---:|---:|---:|---:|
| 1 | 0,444 | 0,948 | 0,210 | 0,504 |
| 2 | 0,858 | 2,019 | 0,400 | 1,161 |
| 4 | 1,693 | 4,031 | 1,000 | 2,338 |
| 8 | 3,559 | 8,249 | 1,810 | 4,689 |
| 10 | 4,651 | 11,016 | 2,700 | 6,365 |

Tính cả vòng đời làm rõ chi phí ẩn trong lúc kết thúc. Phép đo bổ sung dừng trước 11 vì dự báo có đệm là 3,129 lõi, vượt ngân sách 2,7. **Không có số liệu CPU toàn vòng đời ở 11 Box.** Giải mã riêng 475 khung của 25 video bổ sung, xác nhận định danh và chuyển động. Hệ thống chỉ nên dựa vào kết quả này để ước lượng sơ bộ mức tải Qt ngắn; không lấy 10 hoặc 11 làm giới hạn vận hành an toàn.

## Khởi tạo và trễ · ms

Tạo từng Box nối tiếp để đo riêng chi phí, rồi phát tải song song. Tạo rỗng gồm create + start. Mốc có ảnh đầu tính từ khi yêu cầu khởi chạy ứng dụng đến khi giải mã PNG và kiểm vùng định danh xong, không tính thời gian chờ các Box khác. Trung bình trên số Box thực. Các cột thao tác là p95 theo hạng gần nhất, không phải thời gian nhìn, suy luận hoặc toàn bộ vòng lặp agent.

| Box | Tạo rỗng TB | App tới ảnh đầu TB | Nhấn | Ký tự | Di chuyển thật đầu khi kéo | Nhận PNG | Giải mã + kiểm ID | Nhận PNG khi ghi | Giải mã + kiểm ID khi ghi |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1,20 | 386,95 | 5,777 | 0,190 | 5,073 | 23,589 | 29,243 | 35,073 | 41,093 |
| 2 | 0,96 | 431,44 | 4,463 | 0,339 | 5,362 | 25,693 | 52,333 | 46,343 | 51,787 |
| 4 | 0,76 | 378,23 | 2,916 | 0,346 | 6,605 | 27,311 | 35,393 | 35,531 | 41,084 |
| 8 | 0,91 | 398,23 | 1,197 | 0,588 | 5,450 | 33,259 | 42,909 | 31,766 | 38,630 |
| 10 | 0,99 | 400,60 | 1,604 | 0,827 | 5,371 | 43,898 | 52,843 | 42,990 | 48,712 |
| 11 | 0,94 | 391,10 | 1,977 | 1,265 | 7,159 | 49,974 | 69,081 | 39,428 | 48,591 |

Mỗi Box trong mỗi pha có 16 chu kỳ 250 ms, mỗi chu kỳ bấm vào ô, đưa con trỏ tới cuối, gõ ký tự xác định trước, lấy trạng thái và chụp PNG; cứ 4 chu kỳ có một lần kéo 120 ms. Tổng 1.152 chu kỳ, 288 lần kéo. Đồng hồ monotonic từ chuẩn bị gọi API đến sự kiện đúng tại ứng dụng (phím End không tính). Ảnh tính từ khi yêu cầu, không phải từ nhấn. Phân vị lấy trên tất cả Box của một pha; riêng kéo chỉ có 4 × N mẫu. Không so trực tiếp với vòng MCP + kiểm điểm ảnh + gửi lệnh kế tiếp ở bài Visual20.

## Dọn dẹp

| Box | PID theo dõi | PID còn | Hồ sơ còn | Dọn, ms | PSS điều phối sau dọn, MiB |
|---:|---:|---:|---:|---:|---:|
| 1 | 4 | 0 | 0 | 33,74 | 21,25 |
| 2 | 8 | 0 | 0 | 33,80 | 25,41 |
| 4 | 16 | 0 | 0 | 100,09 | 33,67 |
| 8 | 32 | 0 | 0 | 154,56 | 52,63 |
| 10 | 40 | 0 | 0 | 236,98 | 60,67 |
| 11 | 44 | 0 | 0 | 257,91 | 52,35 |

144 tiến trình con theo dõi ở sáu mức đều biến mất. Tiến trình điều phối vẫn giữ bộ đệm, dữ liệu đo và đối tượng Python trước khi chính nó thoát; không kết luận RAM còn lại bằng 0. Kiểm thêm 12 vòng tạo, mở, gõ, chụp rồi hủy liên tiếp trong **cùng** một Fleet, không ghi video: bộ điều phối trước 18,19 MiB, sau vòng đầu 20,07, sau vòng 12 20,25, sau đóng Fleet 20,25; số mô tả tệp từ 5 tới 5. Đây là phép dò ngắn, không đủ kết luận không rò rỉ dài hạn.

## Điều kiện dừng và khả năng tái lập

- Linux x86_64, 9 CPU có thể lên lịch, không đọc được hạn mức CPU/RAM cgroup. Không thấy nút thiết bị GPU, không báo mức sử dụng GPU. Không có căn cứ cho con số tối đa. Sau 11 Box, dự báo cho 12 với đệm 25% là 2,779 lõi, vượt ngân sách **riêng lần kiểm** 2,7 lõi. Không chạy 12 tới khi chạm giới hạn máy. Ngân sách khác: PSS tối đa 18% RAM khả dụng, trần 1,5 GiB, 96 tiến trình, giữ chỗ đĩa và file descriptor, dừng nếu áp lực hạn chót tăng hoặc video bỏ khung. Xem decisions.jsonl. Không áp quota hay thay đổi host.
- Đã kiểm bản cài ZIP, SHA256SUMS và SOURCE.sha256 trước và sau từng mức. Không có Git commit trong bản nhận; dùng SHA-256 của ZIP và hai manifest ở install.json, không tự suy ra commit.
- Mỗi thư mục nXX có summary.json (các phép đo kernel thô, cực trị, định thời và kết quả dọn), active.jsonl, recording.jsonl, video từng Box, ảnh đầu và ảnh đầu/cuối mỗi pha. Mỗi thư mục lifeXX của phép đo bổ sung có total.json, hai log thao tác, video và ảnh tham chiếu định danh. Các PNG khác đã được giải mã khi chạy và còn băm. Dấu thời gian CPU và ảnh đều từ phiên đo thật. Không có dữ liệu bên ngoài; toàn bộ đầu vào là ký tự thử.
- Tái kiểm ngoại tuyến: “python3 -I -B verify.py --decode” và “python3 -I -B life_verify.py --decode” cần Pillow, FFmpeg. So với verification.json và lifecycle-results.json; khác biệt nhỏ khi giải mã có thể đến từ phiên bản codec. “sha256sum -c SHA256SUMS” kiểm tệp. Không có chữ ký bên thứ ba.
- Chạy lại trên máy Linux có đủ điều kiện cô lập Qt/Bubblewrap/FFmpeg, ở thư mục mới: “/usr/bin/python3 -I -B rerun.py Aether-Visual20-Linux.zip THU_MUC_MOI”. Dùng đúng ZIP cũ có hàm băm trong install.json. Chạy có thể dừng ở quy mô khác theo tài nguyên thực. Kịch bản chỉ cấp môi trường riêng cho ứng dụng Qt đi kèm.

