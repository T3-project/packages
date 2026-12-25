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
