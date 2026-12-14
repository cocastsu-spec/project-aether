# Clock Check · kiểm thử chéo dữ liệu lịch hẹn

## Bài toán

Hai lịch hẹn có thể in ra cùng một giờ dù không diễn ra cùng lúc. Có nơi đổi giờ theo nửa giờ, có nơi từng bỏ qua cả ngày trên lịch. Nếu lịch chỉ hiển thị giờ địa phương, người dùng có thể tưởng một lời nhắc bị gửi hai lần. Clock Check là ứng dụng Qt nhỏ viết riêng cho ca này để kiểm thử chuyển đổi bằng QTimeZone và xuất dữ liệu lịch sang CSV. Đây không phải bài thử trang web hay desktop đa ứng dụng.

## Thực nghiệm

Ba tác nhân nhận ba vùng thời gian, tự chọn thời điểm UTC trong khoảng phân công và đọc ảnh trả về từ ứng dụng. A thử New York, B thử đảo Lord Howe, C thử Apia. A/B được giao khoảng cách 60/30 phút tương ứng. C được chọn khoảng cách để vượt mốc giao ngày đặc biệt. Sau khi xem ảnh, từng tác nhân gửi lại hai dòng giờ địa phương, quyết định xuất hoặc từ chối và nhận định riêng. Bản thử tự động sơ bộ không được tính vào kết quả này.

Mỗi tác nhân dùng công cụ dòng lệnh để gửi lựa chọn cho một bộ điều phối cục bộ. Ba worker Qt, ba chủ và ba Box nằm trong cùng một Fleet. Mỗi yêu cầu tạo một chuỗi thao tác cố định: nhập mốc UTC, chép và dán bằng phím tắt thật trong ứng dụng, kéo thời lượng, bấm so sánh. Bấm xuất CSV chỉ sau khi cả ba phản hồi hình ảnh và giá trị đọc được khớp Python zoneinfo. Các bước nhập, chép và kéo được đồng bộ để kiểm tra giao thoa bằng thời điểm nhận sự kiện, không lấy thời gian mô hình suy nghĩ.

Đây là kênh tin cậy qua bộ điều phối, không phải ba phiên desktop đăng nhập riêng hoặc ba người dùng tự điều khiển tùy ý. Mã băm gửi lại qua tin nhắn giúp đối chiếu yêu cầu đã ghi; không thay thế xác thực. Ảnh là cửa sổ Qt offscreen thực tế của từng ứng dụng. Clipboard là QClipboard cục bộ trong tiến trình, không phải clipboard hệ điều hành. Bộ so sánh Python và Qt khác cách triển khai nhưng có thể dùng cùng dữ liệu múi giờ. Đây là kiểm tra hành vi hai API ở sáu thời điểm, không chứng nhận tính đúng của cơ sở dữ liệu.

## Điều đã quan sát

- **A, New York:** 05:59 và 06:59 UTC cùng hiển thị 01:59 ngày 02/11/2025. Độ lệch −04:00 và −05:00 phân biệt hai thời điểm cách nhau một giờ.
- **B, Lord Howe:** 14:47 và 15:17 UTC ngày 05/04/2025 cùng hiện 01:47 ngày hôm sau. Độ lệch đổi từ +11:00 sang +10:30. Không được giả định mọi lần đổi giờ đều lệch một tiếng.
- **C, Apia:** 09:59 đến 10:00 UTC ngày 30/12/2011 chỉ cách nhau một phút. Lịch địa phương nhảy từ 23:59 ngày 29 sang 00:00 ngày 31, độ lệch đổi từ −10:00 sang +14:00. Tính bằng ngày giờ địa phương sẽ thừa 24 giờ.

Cả 6 chuỗi giờ kèm độ lệch đọc từ ảnh đều khớp kết quả tính riêng và CSV. Sáu mã băm do các tác nhân báo lại trùng hai tệp yêu cầu trên mỗi ghế. Thông báo của ứng dụng ghi clock-comparison.csv trong Box; trình kiểm thử giữ bản sao nguyên byte tên comparison.csv ở từng thư mục chứng cứ.

Trong cùng phiên, ba luồng nhập có khoảng chồng lấn 276,813 ms, ba động tác kéo cùng giữ chuột trong 450,214 ms. Lần dán đầu xảy ra 37,097 ms sau lần chép cuối. Cả 3 ghế có các vùng chữ nguồn, clipboard, đích khớp nhau tới từng pixel, khác giữa ghế. Đối chiếu 720 bản ghi ứng dụng, gồm 186 sự kiện cũng thấy trong nhật ký điều khiển. Sáu hướng nhận nhầm chủ bị từ chối. Khi phát lại, bộ đọc loại sáu biến thể sai: sai Box, đổi clipboard, sai focus, mất sự kiện, ghép chữ ghế khác vào ảnh, sai kết quả. Chín tiến trình đã theo dõi đều kết thúc, không còn hồ sơ thử.

Nên giữ mốc UTC làm định danh thời điểm, kèm vùng thời gian và độ lệch số khi hiển thị hoặc xuất, thay vì chỉ dựa vào ngày giờ địa phương.

## Cách đọc bằng chứng

Mở live01/A, B hoặc C trong clocklab. Ảnh start, copied, comparison và final cho thấy diễn tiến. Tệp trial và decision là dữ liệu người vận hành gửi, comparison.csv do ứng dụng xuất, inputs.jsonl là sự kiện trong ứng dụng, actions.json là lời gọi bộ điều phối. surface.json là chuỗi sự kiện mà bộ điều khiển quan sát độc lập. confirmed.json tổng hợp các phép đối chiếu.

Từ thư mục giải nén, dùng Python 3.11+, Pillow và dữ liệu múi giờ IANA cục bộ:

    sha256sum -c SHA256SUMS --quiet
    cd clocklab
    python3 -I -B check_receipts.py live01 operator_acks.json

Kết quả phải trùng confirmed.json. Bản chạy dùng danh sách nguồn SHA-256 46d97e82f56d11f2fd6da2626d7860a050863e209921c2e2fb16850049f9cb1e; không có lịch sử Git trong bản nguồn. Tệp dữ liệu không chứa khóa hay thông tin riêng của người dùng.

## Tái chạy

Trên Linux có namespace người dùng, Bubblewrap, PyQt5 dưới /usr/bin/python3, psutil và Pillow. Ở thư mục clocklab, thực hiện kiểm tra tự động riêng, không dùng làm bằng chứng tác nhân:

    python3 -I -B host.py ../repaired/installed smoke-new --smoke
    python3 -I -B replay.py smoke-new

Để thử với ba người vận hành mới, chỉ dùng trong thư mục tin cậy dùng chung. Mở phiên mới chưa tồn tại và giữ chạy:

    python3 -I -B host.py ../repaired/installed live02

Mỗi người chỉ xem ảnh và ghi yêu cầu trong thư mục ghế của mình. Nhìn start.png trước khi chọn giờ UTC; A chọn 2025-11-02 05:00–05:59 và 60 phút, B chọn 2025-04-05 14:30–14:59 và 30 phút, C chọn 2011-12-30 09:00–09:59 và số phút 1–100 đi qua hoặc đến 10:00. Thay các trường viết hoa bằng dữ liệu thật:

    python3 -I -B operate.py live02 GHẾ trial 'GIỜ UTC' SỐ_PHÚT

Đợi đủ người rồi xem comparison.png. Nếu đúng, gửi hai chuỗi giờ kèm độ lệch và nhận định. Nếu sai, thay export bằng reject. Không đoán kết quả bị thiếu.

    python3 -I -B operate.py live02 GHẾ export 'DÒNG 1' 'DÒNG 2' 'NHẬN ĐỊNH'

Xem final.png và CSV nếu có, gửi lại riêng hai mã băm đã in. Chỉ khi cả ba chủ động bấm xuất đúng mới được dùng replay.py live02 để xác nhận đường thành công. Lệnh từ chối không xuất dữ liệu, cần kiểm tra trực tiếp nguyên nhân thay vì tính là đạt.
