# Aether Visual20: 100 lần tạo trên Linux

Bản gốc Aether-Visual20-Linux.zip SHA-256 e9ab4f369cc0a1f05fa83440748395d1160aa46963b754fef040087505f93429. Chạy đúng opt/candidate, đã kiểm tra 23 mã băm trong SOURCE.sha256 trước và sau. Không sửa mã sản phẩm hoặc giảm ngưỡng bảo vệ. Đây là ứng dụng Qt Notes ngoại tuyến 1024×640, không phải màn hình OS, Windows, agent suy luận hay tải 100 kênh MCP. Gọi trực tiếp API Fleet hoặc Broker từ một tiến trình đo. Một lần chạy không đủ chứng minh ngưỡng ổn định hay độ chậm có ý nghĩa thống kê.

## Phân biệt ba phép đo

* cold/result.json: 3 đợt, mỗi đợt giữ 100 hồ sơ thật qua Fleet.create trước khi hủy. Có kiểm tra marker, state, đúng/sai chủ và mã cũ sau hủy. Chưa gọi start, không có worker. Mỗi đợt 1.000 thư mục và 300 tệp; 5.324.800 byte đĩa được cấp phát (payload chỉ 77.100 byte). Tổng các lệnh tạo 192,61 / 158,12 / 157,34 ms. Có chạy đối chứng này trong phần cuối phép cycle.
* cycle/result.json: 100/100 tạo → thấy frame đầu → bấm, nhập, lưu và so tệp → chụp, giải mã và so vùng ảnh → hủy → từ chối handle cũ. Tối đa 1 box sống. 72,61 giây gồm kiểm tra và đo. p50/p95 tới lúc sẵn sàng 627,65 / 690,16 ms. PSS tổng cao nhất quan sát được 74.105.856 byte. Đã mất 300 danh tính PID + thời điểm khởi động quan sát được. Sau hủy vẫn còn 100 mục nội bộ trong Fleet._items và 100 trong Ledger._retired; không đồng nghĩa có 100 tiến trình.
* retained/result.json: yêu cầu 100, giữ lại các box trước. 71 sống cùng lúc và kiểm lại từng ghi chú từ ứng dụng cùng tệp khi các box vẫn chạy; lần 72 bị bộ lập lịch từ chối vì PRESSURE:mib + PRESSURE:surfaces. Không phải hết RAM vật lý. Ở mốc 71, PSS tổng cao nhất đo được 1.782.197.248 byte, 213 tiến trình con và 105.566.208 byte đĩa hồ sơ. 20 lần đầu → 20 lần cuối thành công: p50 678,75 → 677,33 ms; p95 728,53 → 802,55 ms. Không thấy 213 định danh tiến trình sau hủy; không còn hồ sơ hay giữ chỗ.
* Với hai phép chạy ứng dụng, provision_ms đã gồm bộ lấy mẫu của Broker (có sleep 100 ms), khởi động, ảnh đầu, đối chiếu danh tính. total_to_verified_ms tính thêm hai ảnh được giải mã ở phía kiểm thử, thao tác và so tệp. Không phải độ trễ một thao tác hay suy luận của AI. Ảnh đính kèm là một số mẫu; so pixel của vùng nhập và trạng thái chỉ cho thấy vùng thay đổi, nội dung được đối chiếu bằng trạng thái ứng dụng và byte UTF-8 trên đĩa.

## Kiểm toán và chạy lại

Chạy sha256sum -c SHA256SUMS trong thư mục giải nén. Trong một thư mục trống khác, sao chép bench.py, cold.py vào cạnh thư mục Aether-Visual20-Linux đã giải nén từ ZIP gốc. Cần Linux hỗ trợ Qt5 offscreen, Bubblewrap, user/network namespaces, Python hệ thống 3.11+ cùng Pillow. Không dùng màn hình máy chủ. Chỉ chạy trên host thử nghiệm đủ tài nguyên.

    /usr/bin/python3 -I -B cold.py
    /usr/bin/python3 -I -B bench.py cycle 100 1024
    /usr/bin/python3 -I -B bench.py retained 100 3072

PSS chia trang dùng chung giữa các tiến trình, RSS cộng dồn đếm trùng. PSS gồm cả trình đo và các ảnh tạm; số liệu theo mốc, không phải đỉnh liên tục hay bộ nhớ hệ thống, cache tệp hoặc GPU. Mỗi phép chạy có kiểm tra áp lực tài nguyên khi cấp phát; ngưỡng bổ sung của bài đo theo PSS lấy mẫu, không phải giới hạn cứng. Đĩa là st_blocks × 512. CPU worker đo /proc theo các mốc khi còn sống; không cộng dồn các mốc retained. reaped_child_cpu_s chỉ do hệ điều hành trả về cho con đã được thu hồi, không đại diện toàn bộ cây namespace. Percentile xếp hạng gần trên. Không suy ra khả năng chạy một triệu desktop từ dữ liệu này.
