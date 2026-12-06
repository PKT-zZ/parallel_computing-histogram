# Đóng góp của từng thành viên (CONTRIBUTIONS)

> **Người tổng hợp**: Thành viên 2 (`@ghdnrb001-cell`) — tổng hợp theo lịch sử commit, Pull Request và đầu việc thực tế trên kho Git `PKT-zZ/parallel_computing-histogram`. Các hạng mục thực nghiệm chính thức (nhóm A/B/C) và slide/báo cáo cuối sẽ được cập nhật thêm sau khi nhóm hoàn tất đo trên máy chốt.

## 1. Phân công và đầu việc thực tế đã xác nhận trên kho Git

| Thành viên | Tài khoản Git | Mã nguồn & Kiểm thử đã bàn giao | Cấu hình, Công cụ & Tài liệu | Review / Merge PR thực tế | Đầu việc tiếp theo theo kế hoạch |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Thành viên 1** *(Nền tảng Histogram & Atomic)* | `@PKT-zZ` | `include/histogram.hpp` (giao diện `mi4364`), `src/histogram_serial.cpp`, `src/histogram_atomic.cpp` (gồm overload `actual_threads` và `#pragma omp atomic update`), `src/generate_data.cpp`, `tests/test_histogram.cpp` | Khởi tạo repo, `.gitignore`, `CMakeLists.txt` nền tảng, `README.md`, `docs/pcam_histogram.md` | Review & merge PR #1 (`ace0d9b`), PR #2 (`3dd0d6c`), PR #4 (`a17d1c1`), PR #5 (`86e95ae`), PR #6 (`58c232b`) | Chạy thực nghiệm Nhóm A (3 kích thước $N$, `B=256`); tổng hợp `AI_USAGE.md` chung của nhóm; hoàn thiện báo cáo & slide phần 1 |
| **Thành viên 2** *(Histogram Cục bộ, Build & Phân tích Histogram)* | `@ghdnrb001-cell` | `src/histogram_local.cpp` (local $O(p \times B)$ + gộp tuần tự + bản mở rộng `padded` căn chỉnh 64-byte), `src/histogram_bench.cpp` (CLI chung gọi cả 3 bản), `tests/test_histogram_local.cpp`, bổ sung thống nhất giao diện `mi4364::histogram_local` và test tích hợp `serial == atomic == local` trong `tests/test_histogram.cpp` | Tích hợp `CMakeLists.txt` (gộp thư viện `histogram`, cờ `/openmp:llvm` trên MSVC, đăng ký CTest gồm `histogram_thread_limit_4` và `histogram_bench_smoke`), sửa `scripts/build.ps1` & `scripts/build.sh`, cập nhật phần local trong `docs/pcam_histogram.md`, `README.md`, `CONTRIBUTIONS.md` | Xử lý xung đột tích hợp `main` vào `thanh-vien-2` (`b7d64b5`), merge PR #3 (`e23a472`) | Chờ runner chung từ TV3, chạy pilot và thực nghiệm Nhóm B (`B=16,64,256`); tổng hợp biểu đồ histogram A/B từ CSV thật; gửi phần khai báo AI cho TV1 tổng hợp; hoàn thiện báo cáo & slide phần 2 |
| **Thành viên 3** *(Bài chung Tích vô hướng & Pipeline Thí nghiệm)* | `@BaDung23` | `src/dot_product.cpp` (`generate_dot_vectors`, `dot_serial`, `dot_omp` dùng `reduction(+:sum)`, CLI đo thời gian và kiểm tra nhất quán `actual_threads`), `tests/test_dot.cpp` (test tính đúng, biên, tràn 32-bit, giới hạn luồng `OMP_THREAD_LIMIT`) | Bổ sung CTest `dot_product_thread_limit_4` trong `CMakeLists.txt`, viết `docs/pcam_dot_product.md` | Chuẩn bị và hoàn thiện PR #1, PR #4, PR #5 theo góp ý review | Bàn giao `scripts/run_bench.py`, `scripts/plot_results.py`, chạy thực nghiệm Nhóm C; tổng hợp biểu đồ tích vô hướng; hoàn thiện báo cáo & slide phần 3 |

---

## 2. Lịch sử commit và mốc tích hợp thực tế (trích từ `git log`)

### Đã hợp nhất vào `main` (tính đến `58c232b`)
- `2cf4376` (2026-11-09, `@PKT-zZ`): Khởi tạo kho Git (`Initial commit`).
- `a8e2d31`, `b943d44`, `2d9351a` (2026-11-26 – 2026-11-30, `@BaDung23`, PR #1 → `ace0d9b`): Cài đặt tích vô hướng tuần tự, OpenMP reduction và bộ test.
- `817246b`, `a87cf68`, `823a2d6` (2026-12-04, `@PKT-zZ`, PR #2 → `3dd0d6c`): Cài đặt `histogram_serial`, `histogram_atomic`, `generate_data`, CMake, test histogram, `README.md` và `docs/pcam_histogram.md`.
- `8efea24` (2026-12-05, `@BaDung23`, PR #4 → `a17d1c1`): Dọn mã dư trong `tests/test_dot.cpp`.
- `c9cd27b`, `b7d64b5` (2026-11-26 & 2026-12-06, `@ghdnrb001-cell`, PR #3 → `e23a472`): Cài đặt `histogram_local`, bộ test `test_histogram_local`, script build và giải quyết xung đột tích hợp với `main`.
- `c1a69d8`, `c351050`, `8e9330d`, `d36c3cc`, `cfb21ed` (2026-12-06, `@BaDung23`, PR #5 → `86e95ae`): Kiểm tra tính nhất quán `actual_threads` giữa các lượt đo, kiểm thử `OMP_THREAD_LIMIT=4` và bổ sung `docs/pcam_dot_product.md`.
- `6580a6f` (2026-12-06, `@PKT-zZ`, PR #6 → `58c232b`): Bổ sung overload ghi nhận `actual_threads` cho `histogram_atomic` và cập nhật `docs/pcam_histogram.md`, `tests/test_histogram.cpp`.

### Đợt cập nhật sửa lỗi & tích hợp trên nhánh `thanh-vien-2` (chuẩn bị PR review chéo)
- `e0dd451` (`@ghdnrb001-cell`): Xóa 3 tệp nháp không cần thiết trong `docs/` (`member2_ai_usage_draft.md`, `member2_report_histogram_local.md`, `member2_slides.md`).
- `20fde7d` (`@ghdnrb001-cell`): Thống nhất giao diện `mi4364::histogram_local` trên miền `B = 1..256`, xóa 2 khai báo dự phòng chưa định nghĩa trong `include/histogram.hpp`, sửa căn chỉnh địa chỉ gốc 64-byte cho bản `padded`, gộp thư viện `histogram` trong `CMakeLists.txt`, bật `/openmp:llvm` trên MSVC và bổ sung CLI chung `histogram_bench`.
- `f1b6eb1` (`@ghdnrb001-cell`): Bổ sung bộ kiểm thử tích hợp `serial == atomic == local`, kiểm tra `actual_threads` dưới `OMP_THREAD_LIMIT=4` (`histogram_thread_limit_4`), test khói `histogram_bench_smoke`, và kiểm chứng cách ly cache line 64-byte trong `tests/test_histogram_local.cpp`.
- `b06d0a8` (`@ghdnrb001-cell`): Sửa `scripts/build.ps1` kiểm tra `$LASTEXITCODE` ở mọi bước (configure, build, CTest, fallback `g++`, chạy test fallback), tự dùng thư mục build mới khi đổi CMake generator và không chạy executable cũ khi biên dịch lỗi; đồng bộ `-C Release` cho `scripts/build.sh`.
- Commit tài liệu cùng đợt (`@ghdnrb001-cell`): Cập nhật `docs/pcam_histogram.md`, `README.md` và `CONTRIBUTIONS.md`.

---

## 3. Trạng thái các hạng mục thực nghiệm và hoàn thiện trước khi nộp

- [x] Mã nguồn, kiểm thử tính đúng và tích hợp cho cả hai bài toán (`histogram`, `dot_product`) đạt 6/6 bộ kiểm thử CTest.
- [ ] Bàn giao runner chung (`scripts/run_bench.py`, `scripts/plot_results.py`) từ Thành viên 3 và chạy pilot chốt cấu hình máy đo, mức $N$ lớn, $P$, seed.
- [ ] Chạy thí nghiệm chính thức Nhóm A (TV1), Nhóm B (TV2), Nhóm C (TV3) trên cùng máy đo (mỗi cấu hình $\ge 5$ lượt hợp lệ sau warm-up), xuất `raw.csv`, `summary.csv` và biểu đồ.
- [ ] Tổng hợp đầy đủ `AI_USAGE.md` (TV1 tổng hợp phần khai báo của cả 3 thành viên), bổ sung họ tên/MSSV chính thức, hoàn thiện báo cáo và slide bảo vệ.
