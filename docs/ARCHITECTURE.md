# Kiến trúc phân phối

Ứng dụng giữ mã nguồn, quality gate, build matrix, version và GitHub Releases. Bộ đồng bộ trong packages đọc từng nguồn public trong registry. Quyền xuất bản ở repo ứng dụng là một phần của chuỗi tin cậy. Cần review thay đổi workflow, registry và nhánh main của cả hai repo. Kiểm tra GitHub run và digest không chứng minh khả năng tái tạo binary từ source.

## Chọn cơ chế nhận bản mới

| Cơ chế | Quyền và đánh đổi |
| --- | --- |
| [Schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) | Dự phòng khi mất thông báo. Đọc release công khai theo lịch 30 phút, có thể trễ hoặc bỏ qua bản trung gian nếu rolling đổi liên tiếp. |
| [workflow_dispatch](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event) | Đường chính sau khi cấu hình App. Gửi ID nguồn sau khi phát hành thành công. Chủ dự án có thể chạy lại trong giao diện packages. |
| [repository_dispatch](https://docs.github.com/en/rest/repos/repos#create-a-repository-dispatch-event) | Cần Contents write ở đích. Không mở endpoint nhận URL hoặc binary từ payload. |
| GitHub App | Token ngắn hạn theo OIDC, chỉ Actions write ở đích. Xem [thiết lập](AUTOMATION.md). |
| Fine-grained PAT | Có thể giới hạn repo và quyền nhưng phụ thuộc tài khoản, thời hạn và luân chuyển. Chưa cần dùng. |

Không lưu token ghi chéo repo dài hạn. Mọi lượt chạy đều kiểm tra lại registry. Nếu một nguồn đang phát hành hoặc không xác minh được, giữ bản đã ký trước của nguồn đó và tiếp tục với các ứng dụng khác. Nếu lỗi ở kho lịch sử chung, sai chữ ký hoặc một nguồn mới thay đổi sau khi chốt snapshot thì dừng công bố.

## Tính nhất quán

1. Đối chiếu owner, tên và ID GitHub, prerelease rolling, bot tạo release và upload, tag, main, commit trong notes, workflow push thành công và run number. Tag rolling di chuyển nên không dùng target_commitish ban đầu làm SHA hiện tại.
2. Chỉ tải qua ID asset thuộc release đó. Đối chiếu SHA256SUMS, digest API và checksum trên đĩa. Digest ghim trong registry chỉ cho phép bootstrap bản có trước khi thêm dòng nguồn và digest vào notes.
3. Kiểm tra `.PKGINFO`, pacman và vercmp trong container không mạng. `0.1.7+2` tương ứng `0.1.7.2-1`. Không tăng version tự động. Bản thấp hơn, trùng version khác checksum hoặc commit đều bị từ chối. Retry dùng lại gói và chữ ký từ kho trung tâm.
4. Ký tách rời. Xác minh mọi gói bằng khóa đã ghim. [repo-add](https://man.archlinux.org/man/repo-add.8.en) chỉ index bản mới nhất từng ứng dụng. Kiểm tra tên, phiên bản, kiến trúc, SHA256 và chữ ký nhúng trong cả db và files. Bản rút gọn là file thật. Pages giữ thêm tối đa ba bản cũ mỗi ứng dụng cho client cache.
5. Ghi từng cặp gói và chữ ký vào Release `arch-<package>-v<version>` cùng metadata JSON. Không xóa lịch sử, không clobber. Một concurrency group bao trùm cả deploy. So sánh HEAD và trạng thái Release trước khi ghi và trước khi deploy, kể cả rerun riêng job Pages.

Tách phần đọc GitHub khỏi phần tạo metadata Arch. Khi hỗ trợ APT hoặc DNF, cần quy ước version, trình kiểm tra, metadata và chính sách ký riêng cho từng định dạng.
