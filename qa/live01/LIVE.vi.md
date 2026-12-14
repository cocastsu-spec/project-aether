# Phiên Aether có người trung chuyển

Phiên này giữ **một Broker/Fleet, ba tiến trình client MCP và ba ứng dụng Qt ngoại tuyến** của RC4. Điểm mới là quyết định không lấy từ hàm chọn tự động: ba người điều khiển xem ảnh riêng của mình và gửi lựa chọn qua kênh cộng tác. Một bên cấp quyền nhập lựa chọn vào thiết bị đầu cuối riêng; chương trình chuyển lệnh sang ba client, ấn định nhịp bấm/gõ/kéo rồi đo kết quả ở từng widget. Người điều khiển thứ hai không thể lấy danh tính của người thứ nhất chỉ bằng tham số tên gửi đến MCP. Tuy nhiên **người trung chuyển thấy cả ba lựa chọn và có thể thay đổi chúng**: biên nhận chứng minh nội dung chuyển đến ứng dụng, không chứng minh danh tính người chọn.

## Tái lập

Bản thử cần đúng môi trường Linux hỗ trợ namespace và bwrap như RC4 v0; dùng Python hệ thống, PyQt5 với QtTest và offscreen. Chạy trong thư mục candidate, dùng một thư mục đầu ra mới. Không dùng phiên của người khác, thông tin thật, hoặc màn hình máy chủ. Máy chạy này không cung cấp cơ chế bàn giao đầu ống riêng qua các phiên agent độc lập. Không có socket mạng, không chuyển khóa hoặc mã phiên điều khiển, không có tệp hộp thư nhận lệnh. Chỉ dữ liệu thử tổng hợp được phép. Các ảnh và bản sao tệp được lưu để kiểm chứng không phải kênh gửi lệnh.

```sh
sha256sum SOURCE.sha256
sha256sum -c SOURCE.sha256
/usr/bin/python3 -I -B live.py ../phien-moi --exercise-fault
(cd ../phien-moi && sha256sum -c SHA256SUMS)
sha256sum -c SOURCE.sha256
```

Mã SHA-256 của SOURCE.sha256: 580fa0937bb1f5b6a4ede928730adc52cd9919bb2860fd51d003bedef32a6aff. Chỉ live.py là lối vào phiên này. Các tệp INPUT-RC4.sha256 và BASELINE.sha256 lưu nguồn gốc phiên bản cũ. Thêm --rehearsal khi chỉ tự kiểm; kết quả sẽ ghi MANUAL_REHEARSAL_ONLY. Không dùng thử nội bộ làm bằng chứng người điều khiển thật.

Người cấp quyền chạy trong terminal tương tác, không đưa mã điều khiển cho người khác. Dòng STOP hoặc quá 10 phút ở bất kỳ bước chờ nào sẽ hủy bài và dọn các phiên, không tự nhập thay. Bản ghi bài thử có thể chứa toàn bộ nội dung gõ. Trước khi nhận quyết định, bộ thử có kiểm quyền chéo, mã lặp, thế hệ và tác dụng phụ như RC4 v0. Bấm thử vào ô nhập ở bước kiểm này không được tính là lựa chọn của người vận hành.

## Hai vòng có phản hồi

1. Khi hiện CARDS live1, gửi riêng hình card1-A.png, card1-B.png hay card1-C.png cho đúng bên. Thẻ xuất hiện trong ứng dụng sau khi ba phiên đã sẵn sàng. Người điều khiển tự chọn một mã đáp án theo tình huống, viết lý do và gửi JSON về người giữ terminal.
2. Nhập đúng một dòng cho mỗi bên, không sửa ý hoặc tự thêm nội dung. Mỗi dòng hợp lệ được chốt bằng mã băm dạng JSON chuẩn hóa; không thể gửi lần thứ hai cho cùng một ghế trong vòng này. Chỉ thực thi sau khi đủ ba lựa chọn, các client đối chiếu lại mã băm và quyền.
3. Khi hiện CARDS live2, người điều khiển xem cả kết quả live1-X.png và card2-X.png. Nội dung câu hỏi thứ hai phụ thuộc đáp án đầu. Lặp lại, đổi vai và đọc revision cùng tiến độ đang hiển thị. Chỉ sau vòng hai mới có thể diễn ra thử mất phản hồi tự chọn.
4. Khi hiện REVIEW, gửi riêng review-X.json, ảnh được nêu trong đó và tệp .txt tương ứng. Mỗi người đối chiếu đáp án với tệp, mốc ảnh, trạng thái biên nhận rồi gửi bản nhận xét. Nếu UNKNOWN, ảnh cuối là trước lần lưu bị mất phản hồi. Không tự bấm lại, kể cả khi người kiểm xác nhận tệp thực sự đã đổi. Khi cả ba nhận xét được chuyển đến, đóng riêng từng kênh và kiểm thu hồi tài nguyên.

## Cú pháp nhập

Mỗi dòng là quyết định cụ thể, không phải chương trình hay lệnh shell. Ví dụ mô tả cấu trúc, không phải đáp án thật:

```json
{"s":"B","r":1,"seen":[0,0],"parts":["CODE ","KEY ","lý do tự chọn"],"save":1,"drag":0,"probe":null}
```

- s là ghế A, B hoặc C; r là vòng 1 hoặc 2. seen là [revision cuối nhìn thấy, phần trăm], chưa lưu là 0.
- Client bấm ô nhập, nối nguyên văn từng thành phần parts. Toàn chuỗi gồm mã thẻ, từ khóa và lý do, cách nhau bằng một dấu cách, tối đa 42 ký tự. Vòng hai **thêm đúng một dấu cách ở đầu thành phần đầu** để ngăn cách ghi chú trước. Dùng Unicode NFC, chữ, số, khoảng trắng, dấu chấm, phẩy, hỏi, chấm than, cộng, gạch dưới hoặc gạch ngang.
- Vòng 1 A bấm, B gõ, C kéo; vòng 2 B bấm, C gõ, A kéo. Bên bấm nhập một phần rồi lưu 3 hoặc 4 lần. Bên gõ chia thành đúng 3 phần không rỗng, rồi lưu một lần. Bên kéo nhập một phần, kéo đến drag 72–95 trong 1.760 ms, rồi lưu một lần. Hai bên khác đặt drag bằng 0.
- probe mặc định null. Nếu bật cờ --exercise-fault và **cả ba bên đều chọn** gửi thêm một chuỗi 1–10 ký tự ở vòng hai, mỗi bên cho phép thêm riêng chuỗi đó rồi bấm lưu đúng một lần. Sau hai vòng, một ứng dụng được chọn ngẫu nhiên tự thoát trong Save sau khi đã ghi, không trả lời cho client. Chỉ khi xác nhận đã thoát mới chạy hai thao tác của bên còn lại trên chính hai ứng dụng ban đầu. Không có cơ chế tự chọn thay khi không đủ đồng ý.
- Dòng nhận xét cuối: {"s":"B","outcome":"OBSERVED","seen":[4,0],"note":"Nhận xét ngắn"} với kết quả thật là OBSERVED hoặc UNKNOWN và trạng thái trên ảnh cuối được chỉ định. Nhận xét dùng cùng bộ ký tự, tối đa 100 ký tự.
- report.json lưu từng thẻ, quyết định, cam kết, trạng thái, thời điểm, tệp, biến cố, nhận xét và thu hồi. calls.jsonl lưu thao tác thật tại lớp quản lý theo mã và ghế. Kiểm nội dung bằng byte UTF-8 và LF, không suy từ ảnh; ô nhập một dòng có thể cuộn. Nên so thêm mã băm kế hoạch từ phía người điều khiển với báo cáo.
- VERIFIED_RELAY_BYTES_NOT_IDENTITY chỉ khẳng định dữ liệu đã qua người trung chuyển và kết quả trong phạm vi bài. Không khẳng định ba mô hình cùng suy luận, tự sở hữu ba kênh xác thực, hiệu năng dưới 30 ms, desktop đa dụng, Windows hoặc phục hồi sau mất điện.
