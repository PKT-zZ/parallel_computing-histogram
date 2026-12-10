# Đóng góp của các thành viên

## Thành viên và nhiệm vụ chính

| Thành viên | Tài khoản GitHub | Nhiệm vụ chính |
|---|---|---|
| Nguyễn Khánh Toàn | `@PKT-zZ` | Histogram tuần tự, atomic và thực nghiệm A |
| Tạ Minh Quân | `@ghdnrb001-cell` | Histogram cục bộ, tích hợp build và thực nghiệm B |
| Nguyễn Bá Dũng | `@BaDung23` | Tích vô hướng, runner chung và thực nghiệm C |

## Nguyễn Khánh Toàn

- **Đã tích hợp.** Khởi tạo kho và xây dựng API histogram trong `include/histogram.hpp`. Cài đặt histogram tuần tự và atomic, bổ sung số luồng thực tế cho bản atomic, viết bộ sinh dữ liệu và kiểm thử histogram trong `tests/test_histogram.cpp`. Thiết lập CMake, README và PCAM histogram ban đầu.
- **Thực nghiệm phụ trách.** Nhóm A khảo sát ảnh hưởng của kích thước dữ liệu, số luồng và phân phối tại `B=256`. Đã chạy pilot CLI. Đợt A chính thức chờ runner và cấu hình đo chung.

## Tạ Minh Quân

- **Đã tích hợp (Mã nguồn, kiểm thử & build).** Cài đặt Local + Merge và bản mở rộng Padded căn chỉnh cache line 64-byte trong `src/histogram_local.cpp`, cùng bộ kiểm thử chuyên sâu `tests/test_histogram_local.cpp`. Tích hợp thư viện histogram vào `CMakeLists.txt`, bổ sung CLI `src/histogram_bench.cpp` và kiểm thử đối chiếu ba phiên bản. Cập nhật `scripts/build.ps1`, `scripts/build.sh`, `README.md` và phần local trong `docs/pcam_histogram.md`.
- **Thực nghiệm Nhóm B & phân tích hiệu năng (Đã hoàn thành).** Viết script tái lập `scripts/run_exp_b.py` và `scripts/plot_exp_b.py`; chạy chính thức Nhóm B (`N = 10^8`, `P = 6`, `B = 16, 64, 256`, `uniform`/`skewed`, `serial`/`atomic`/`local`/`padded`, 5 lượt/cấu hình + 1 warm-up) xuất dữ liệu thật tại `results/exp_b_raw.csv`, `results/exp_b_summary.csv`, `results/exp_b_env.json` và 3 biểu đồ tại `results/charts/`. Hoàn thiện báo cáo phân tích hiệu năng & bảng bộ nhớ `O(P×B)` (`docs/report_member2_histogram_analysis.md`) cùng dàn ý slide (`docs/slides_member2.md`). Phần biểu đồ tổng hợp chung A/B sẽ cập nhật thêm ngay khi Nhóm A hoàn tất.

## Nguyễn Bá Dũng

- **Đã tích hợp.** Cài đặt tích vô hướng tuần tự và OpenMP reduction, bộ sinh hai vector và CLI trong `src/dot_product.cpp`. Viết `tests/test_dot.cpp`, bổ sung kiểm tra giới hạn luồng và tính nhất quán của số luồng thực tế giữa các lượt đo. Soạn PCAM tích vô hướng.
- **Thực nghiệm phụ trách.** Hoàn thiện runner chung và script vẽ, sau đó chạy nhóm C để so sánh bản tuần tự với OpenMP reduction trên ba kích thước dữ liệu.

## Minh chứng Git

- **Nguyễn Khánh Toàn.** Khởi tạo repo tại `2cf4376`. Mã histogram nền tảng, kiểm thử và tài liệu ở các commit `817246b`, `a87cf68`, `823a2d6`. Ghi nhận số luồng thực tế ở `6580a6f`. [PR #2](https://github.com/PKT-zZ/parallel_computing-histogram/pull/2) · [PR #6](https://github.com/PKT-zZ/parallel_computing-histogram/pull/6)
- **Tạ Minh Quân.** Bản local ban đầu ở `c9cd27b`. API và CLI tích hợp, kiểm thử, build và tài liệu ở `20fde7d`, `f1b6eb1`, `b06d0a8`, `9906a74`. PR #7 đã hợp nhất vào `main` tại `db25422`. [PR #3](https://github.com/PKT-zZ/parallel_computing-histogram/pull/3) · [PR #7](https://github.com/PKT-zZ/parallel_computing-histogram/pull/7)
- **Nguyễn Bá Dũng.** Mã và kiểm thử tích vô hướng ở `a8e2d31`, `b943d44`, `2d9351a`. Kiểm tra số luồng và PCAM ở `c1a69d8`, `c351050`, `8e9330d`, `d36c3cc`. [PR #1](https://github.com/PKT-zZ/parallel_computing-histogram/pull/1) · [PR #4](https://github.com/PKT-zZ/parallel_computing-histogram/pull/4) · [PR #5](https://github.com/PKT-zZ/parallel_computing-histogram/pull/5)
