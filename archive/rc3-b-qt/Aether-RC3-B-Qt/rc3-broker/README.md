# Aether · RC3-B — cùng một box từ giao diện Qt và MCP

**Đã kiểm:** hai phía điều khiển *cùng* ứng dụng ghi chú Qt, nhận cùng mã box, thế hệ, biên nhận thao tác và dấu vân tay ảnh. Mỗi box dùng một tiến trình ứng dụng Qt chạy ngoài màn hình, trong chế độ offline. Không phải desktop Linux/Windows, không phải trình duyệt, không điều khiển chuột máy chủ. Hạ tầng thử nghiệm này chỉ nhận ứng dụng mẫu và dữ liệu thử; không nhập bí mật hay dữ liệu cá nhân.

## Chạy lại

Giữ nguyên thứ tự thư mục: bên cạnh `rc3-broker/` cần có `runtime/`, `graphics/`, `rc2-agent-api/server.py` và `rc2-scheduler/{admission.py,demo.py,rc1.json}`. Xem hướng dẫn runtime về Linux, Python 3.11+, PyQt5, font, Bubblewrap và namespace người dùng không đặc quyền. Không cần tải lại kho mã hoặc gói Firefox. Chạy từ gốc bản phân phối:

```sh
(cd rc3-broker && sha256sum -c SOURCE.sha256)
/usr/bin/python3 -I -B rc3-broker/test_broker.py
```

Lệnh thứ hai khởi chạy các ứng dụng thật và mô phỏng riêng một số điều kiện lỗi. Nếu có môi trường Python chứa SDK `mcp==1.29.0`, chạy thêm với đường dẫn đầu ra **chưa tồn tại**:

```sh
python3 -I -B rc3-broker/replay.py ./new-rc3-proof
python3 -I -B rc3-broker/acceptance/verify_saved.py ./new-save-proof
```

Bài này dùng SDK làm client stdio, khởi động một subprocess `/usr/bin/python3` với bảng điều khiển Qt ở chế độ offscreen. Qua QTest, giao diện nhập tiếng Việt và bấm Save trong khi MCP đang kéo thanh trượt ở box khác. Sau đó MCP nhập thêm chữ và UI kiểm tra ảnh mới. Mở `report.json`, `shared-panel.png`, `after-agent.png`, hai ảnh PNG nhận qua MCP, biên nhận và `teardown.json` để đối chiếu. Thời điểm sự kiện ứng dụng và biên nhận đều theo đồng hồ đơn điệu của máy đang chạy, không phải giờ UTC. Dữ liệu QA không phải phiên mới của ba tác nhân AI, và không xác nhận chất lượng cửa sổ trên màn hình vật lý.

### Kiểm tra nội dung thật trong hồ sơ tạm

Lệnh `verify_saved.py` tạo hai box độc lập và dùng một chương trình kiểm tra bên ngoài để đọc **duy nhất tệp thử đã biết** trong hồ sơ do chính nó cấp. Không có công cụ đọc tệp máy chủ qua MCP. Trong box đầu, gõ 80 chữ số trên panel, bấm Save, dùng Append nối thêm `suffix`, nối thêm một chuỗi tiếng Việt bằng MCP, rồi bấm Save lần hai. Bộ kiểm tra so sánh toàn bộ byte UTF-8 trước và sau, không suy diễn từ số lần bấm hoặc ảnh. Tệp box thứ hai phải giữ nguyên cả nội dung và thông tin sửa đổi đến khi kết thúc.

- Mở `report.json` trong thư mục kết quả thứ hai; vị trí bắt đầu của `suffix` phải bằng 80, không phải giữa chuỗi. Năm phép đọc là chưa có tệp → 81 byte → 81 byte → 81 byte → 120 byte. Hai lần sửa chưa lưu không thay tệp. Khi đóng hoặc hủy box, tệp tạm bị xóa.
- Ảnh 1, 3, 4 ghi `Unsaved changes`. Các ảnh này chỉ là bản chụp, **không phải màn hình tương tác qua chuột máy chủ**. Dùng nút Save note bên dưới ảnh trên panel. Ảnh 2 và 5 ghi nhận phiên bản 1 và 2. Các tệp `.saved` chứa byte lấy độc lập. Kiểm `sha256sum -c SHA256SUMS` từ thư mục kết quả.
- Sửa lỗi RC3 cũ: sau khi lấy tiêu điểm, các lệnh nối chuỗi đưa con trỏ tới cuối trước khi nhập và kiểm tra hậu điều kiện. API đồ họa cấp thấp vẫn dùng vị trí con trỏ và vùng chọn. Ứng dụng mẫu thay tệp bằng bản ghi tạm đã đóng rồi mới tăng phiên bản; không tuyên bố bảo đảm sau mất điện hay khởi động lại. Bộ kiểm tra lỗi ghi thử với đích không hợp lệ để xác nhận không báo lưu thành công.

## Kết nối từ một máy Linux được phép

Dùng thiết lập MCP stdio của client tin cậy; sửa đường dẫn tuyệt đối cho đúng nơi cài. Để hiện bảng điều khiển, client phải mở tiến trình trong phiên đồ họa cục bộ của chính người vận hành. Bỏ `--panel` nếu chỉ dùng API không cửa sổ. Giao diện của **bộ điều khiển** có thể hiện trên màn hình người vận hành, nhưng tiến trình ứng dụng của box vẫn dùng Qt offscreen, không kế thừa display chủ.

```json
{
  "mcpServers": {
    "aether-shared": {
      "command": "/usr/bin/python3",
      "args": ["-I", "-B", "/absolute/path/rc3-broker/control.py", "--panel"]
    }
  }
}
```

Đây là **một phiên cặp**: một client MCP được gắn với một panel. Chạy lại lệnh trong một tiến trình khác sẽ tạo phiên và Fleet khác. Không có máy chủ HTTP, ổ cắm nghe, đăng nhập, quản trị từ xa hay đăng ký client tùy ý. Bộ điều khiển phải tin cậy, kênh stdio phải riêng tư. Tên công việc không cấp quyền. Đóng panel hoặc đóng stdin sẽ kết thúc phiên và xóa hồ sơ tạm, kể cả ghi chú đã lưu trong box. Hãy lấy bằng chứng qua capture trước khi đóng.

## Trình tự thao tác

Sau khi client trao đổi `initialize` và `notifications/initialized`, xem `tools/list`. Phiên bản MCP trong kiểm thử: 2025-11-25. Mỗi kết quả có khối văn bản JSON đầu tiên; capture thành công kèm khối ảnh PNG dạng base64.

1. `aether_capabilities({})` cho biết quyền, giới hạn và mã broker. `aether_provision({"task":"Kiểm tra ghi chú","op_id":"open1"})` tạo hồ sơ mới, xin tài nguyên, khởi chạy và đợi khung hình. Lấy `box_id` và `generation` từ kết quả thực tế.
2. Dùng `aether_list({})` để đối chiếu với panel. `aether_observe` và `aether_capture` cần cả hai trường tham chiếu trên. Panel chỉ được xem và nhập vào box đã cấp, không được cấp hay hủy.
3. Các lệnh ghi cần **op_id mới** (1–80 ký tự ASCII chữ, số, gạch nối hoặc gạch dưới). Bấm `aether_click` với `target: "entry"`, dùng `aether_type` với `text` in được tối đa 128 ký tự mỗi lượt và 512 tổng cộng; `target: "button"` bấm Save. `aether_drag` nhận `value` 0–100 và `duration_ms` 100–2000. Trên panel, Append ghép thao tác chọn ô và nhập vào một lượt của hàng đợi; Save là một lệnh riêng.
4. Đọc `aether_receipt({"op_id":"open1"})`. Biên nhận có nguồn, box, thế hệ, thứ tự nội bộ và trạng thái. Gọi trùng lệnh bị từ chối với `already_recorded` và biên nhận cũ; cùng mã nhưng đối số khác trả `op_id_conflict`. Không diễn giải `OBSERVED` là bảo đảm ghi đĩa bền vững: nó chứng nhận phản hồi lệnh từ ứng dụng. Không tự gửi lại nếu kết quả chưa rõ.
5. `aether_destroy` cần tham chiếu và op_id; đây là xóa vĩnh viễn hồ sơ tạm của box trong phiên. Không khôi phục dữ liệu hay tự tạo lại box sau khi mất broker.

## Bằng chứng và giới hạn

- **Một Fleet:** bộ giám sát tạo đúng một Fleet offline. Không dùng hai Session RC2 riêng. Mỗi actor xử lý FIFO trong một box; thao tác khác box không cần xếp hàng qua một con chuột chung. Cùng một API quản lý quyền được dùng cho lệnh của panel và MCP, nhưng panel không cấp hay hủy box. Phiên chỉ cho phép cùng chủ tin cậy dùng chung; đây không phải xác thực đa người dùng hay chuyển lease.
- **Xét cấp:** cấu hình cố định `qt-offline-1024x640` có đúng SHA-256 của tệp hiệu chuẩn RC2. Trước khi chạy tiến trình, sổ dự trù cho mỗi lần khởi động 84 MiB, 1198 mCPU, 16 MiB trên đĩa và các trọng số phụ. Sau khi nhận ảnh đầu tiên và kiểm danh tính, CPU dự trù giảm về 48 mCPU. Chi phí thực có thể khác; các lần lấy mẫu không ghi có lượng dùng chưa chắc chắn. Số liệu lấy từ phiên bản RC1 ở cùng độ phân giải, chưa hiệu chuẩn lại cho thay đổi ứng dụng mẫu RC3-B. Không áp quota kernel, không xác nhận dung lượng tối đa, không quay video trên đường này. Khi từ chối cấp, không âm thầm chuyển sang chế độ không cách ly.
- **Khi có lỗi:** chưa xác định kết quả thì giữ trạng thái UNKNOWN, không tự lặp, cách ly actor khỏi thao tác thông thường và cho phép yêu cầu dọn. Nếu chưa chứng minh dọn xong, không coi như tài nguyên đã được trả. Bộ hiển thị dùng ảnh xác minh gần nhất và nhãn Pending khi chờ. Bài thử lỗi giả định mất phản hồi sau một thao tác GUI thật; không phải kiểm tra sự sập hoàn toàn của máy.
- **Giới hạn phiên:** biên nhận giữ trong RAM, tối đa 4096 mã trong mỗi phạm vi trước khi từ chối lệnh ghi mới. Hàng đợi tối đa 16 lệnh/box và 64 khung đang xử lý trên stdio; đây không phải số box tối đa. Transport ngừng nếu đầu đọc không tiến triển trong 8 giây hoặc nhận khung lớn hơn 64 KiB. Kênh chậm không giữ khóa của actor. Một số hoạt động vẫn có thể hoàn thành trước lúc đóng; không tự thử lại khi không có biên nhận. Không cam kết chống lỗi vận chuyển bất kỳ, điều phối công bằng tuyệt đối hoặc hủy lệnh đang chạy.
- **Tách rõ:** thử nghiệm phục hồi bằng guardian của RC2 không được tích hợp vào broker này. Không có lưu bền qua khởi động lại, tiếp quản PID, snapshot/restore hay kiểm chứng tải không tin cậy. Chế độ X11/Wayland đầy đủ còn bị chặn ở môi trường cloud kiểm thử.

Tham chiếu giao thức: [vòng đời](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle), [stdio](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports), [tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools).
