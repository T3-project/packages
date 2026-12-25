# Thêm ứng dụng

1. Review quyền push và workflow của repo public thuộc T3-project. Chỉ chấp nhận nguồn tin cậy vì gói đã ký có thể được cài với quyền root. Kiểm tra ID bằng `gh api repos/T3-project/example --jq .id`.
2. Repo nguồn chạy `.github/workflows/release.yml` khi push main. GitHub Actions bot phát hành prerelease `rolling` từ commit hiện hành, tên `Rolling X.Y.Z+N`, với N bằng run number. Các thành phần nguyên từ 0 đến 65535, N dương, không thêm số 0 trước. Phần đầu release notes theo mẫu bên dưới.
3. Đăng gói zstd `example-1.2.3.4-1-x86_64.pkg.tar.zst` và `SHA256SUMS` tạo bằng `sha256sum ./*.pkg.tar.zst > SHA256SUMS`. File chỉ dưới /usr, không có .INSTALL. Thay digest mẫu bằng SHA256 hex chữ thường của gói.
4. Thêm object dưới đây vào mảng [applications.json](../config/applications.json), thay ID mẫu bằng ID thật. Mỗi package và ID nguồn phải duy nhất. Không thêm bootstrap_sha256 cho app mới.
5. Mở PR, chạy Validate, review nguồn, merge khi được phép rồi chạy đồng bộ thủ công. Kiểm tra cả app trước đó trong t3.db. Đặt enabled thành false qua PR để ngừng phân phối ở lần tạo snapshot thủ công tiếp theo. Lịch sử Releases vẫn còn.

```text
Source commit <40 hex characters>

Build version 1.2.3+4

Source repository https://github.com/T3-project/example

Arch SHA256 <64 hex characters>
```

```json
{
  "package": "example",
  "display_name": "Example",
  "description": "Ứng dụng minh họa.",
  "tier": "balanced",
  "category": "productivity",
  "platforms": ["arch", "windows", "deb", "rpm"],
  "channels": ["rolling", "stable"],
  "paused": false,
  "repository": "T3-project/example",
  "repository_id": 123456,
  "architecture": "x86_64",
  "channel": "rolling",
  "format": "pkg.tar.zst",
  "enabled": true
}
```


## Danh mục và SDK

Chọn tier theo SDK thực tế của ứng dụng gồm lightweight, balanced, power hoặc heavy. Chỉ khai báo nền tảng và kênh mà ứng dụng hỗ trợ. Phiên bản hiển thị lấy từ bản phát hành đã xác minh. Mỗi mục hiện cần rolling và Arch x86_64. Giữ nguyên repository ID khi đổi tên.

Đặt paused thành true để giữ nguyên bản đã ký mà không đọc bản mới, đồng thời tạm ngừng nhận thông báo SDK. Đặt enabled thành false để gỡ khỏi danh mục và snapshot lần tới. Không được gỡ toàn bộ nguồn đang bật. Mục cũ thiếu cả nhóm thông tin danh mục vẫn được xử lý như nguồn Arch độc lập.

## Kết nối một ứng dụng mới

- Dùng [template độc lập](https://github.com/T3-project/pleiadesUIKit/blob/main/README.md) nếu chọn Balanced. Định danh app phải duy nhất. Giữ dữ liệu và vòng đời lưu của riêng app. Chạy thử khởi động, resize, IME và đóng khi đang lưu trên máy đích.
- Công bố release-manifest.json cùng SHA256SUMS. Xem [bộ tạo mẫu của Notes](https://github.com/T3-project/rs_notes/blob/main/.github/scripts/release.py). Schema 1 nêu repository, commit SHA đầy đủ, version, channel rolling hoặc stable và artifacts. Mỗi mục arch, windows, deb hoặc rpm cần name, bytes và sha256 chữ thường. Gói Arch dùng dạng 1.2.3.4-1 tương ứng với rolling 1.2.3+4. Với stable dùng version 1.2.3 và tag v1.2.3. Chỉ khai báo các nền tảng đã đóng gói.
- Cài [hai App và thiết lập OIDC](AUTOMATION.md). Thêm notify-packages.yml và update-sdk.yml cho app Balanced. Điều chỉnh tên, ID, manifest Cargo, gói Arch, kiểm thử và danh sách tệp bot được sửa theo dự án. Tránh sao chép nguyên ID Notes. Mọi app xuất bản cần thông báo cho packages. Chỉ app dùng Balanced nhận sự kiện từ Balanced SDK.
- Nếu cần hình minh họa, thêm trường artwork gồm icon và preview. Cả hai là đường dẫn PNG tương đối trong repo nguồn, dùng ảnh công khai với dữ liệu mẫu.
- Đối chiếu registry với fleet.py, chạy dispatch bằng ID thật hai lần, kiểm tra bản ký không nhân đôi và xác minh ứng dụng cũ vẫn nhận cập nhật.
