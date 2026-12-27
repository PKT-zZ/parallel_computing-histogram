# Đóng góp của các thành viên

## Thành viên và nhiệm vụ chính

| Thành viên | Tài khoản GitHub | Nhiệm vụ chính |
|---|---|---|
| Nguyễn Khánh Toàn | `@PKT-zZ` | Histogram tuần tự, atomic và thực nghiệm A, D/E |
| Tạ Minh Quân | `@ghdnrb001-cell` | Histogram cục bộ, tích hợp build và thực nghiệm B |
| Nguyễn Bá Dũng | `@BaDung23` | Tích vô hướng, runner chung và thực nghiệm C |

## Nguyễn Khánh Toàn

- **Mã nguồn và kiểm thử.** Khởi tạo kho và xây dựng API histogram trong `include/histogram.hpp`. Cài đặt histogram tuần tự và atomic, bổ sung số luồng thực tế cho bản atomic, viết bộ sinh dữ liệu và kiểm thử histogram trong `tests/test_histogram.cpp`. Thiết lập CMake, README và PCAM histogram ban đầu.
- **Thực nghiệm A.** Khảo sát kích thước dữ liệu, số luồng và phân phối tại `B=256`. Đã đo 42 cấu hình với năm lượt đo mỗi cấu hình. Dữ liệu, minh chứng kiểm từng bin và hướng dẫn tái lập được lưu cùng [kết quả A](results/exp_a/README.md).

- **Thực nghiệm D/E.** Phụ trách khảo sát số luồng cho [Histogram (D)](results/exp_d/README.md) và [tích vô hướng (E)](results/exp_e/README.md).

## Tạ Minh Quân

- **Mã nguồn, kiểm thử và build.** Cài đặt Local + Merge và bản mở rộng Padded căn chỉnh cache line 64-byte trong `src/histogram_local.cpp`, cùng bộ kiểm thử chuyên sâu `tests/test_histogram_local.cpp`. Tích hợp thư viện histogram vào `CMakeLists.txt`, bổ sung CLI `src/histogram_bench.cpp` và kiểm thử đối chiếu ba phiên bản. Cập nhật `scripts/build.ps1`, `scripts/build.sh`, `README.md` và phần local trong `docs/pcam_histogram.md`.
- **Thực nghiệm B trên Ryzen 5 7535HS (MSVC).** Viết `scripts/run_exp_b.py` và `scripts/plot_exp_b.py`. Đo Serial, Atomic, Local và Padded với ba mức số bin và hai phân phối, mỗi cấu hình năm lượt. [120 lượt đo](results/exp_b_raw.csv) là cơ sở cho [phân tích hiệu năng và bộ nhớ](docs/report_member2_histogram_analysis.md).

## Nguyễn Bá Dũng

- **Mã nguồn và kiểm thử.** Cài đặt tích vô hướng tuần tự và OpenMP reduction, bộ sinh hai vector và CLI trong `src/dot_product.cpp`. Viết `tests/test_dot.cpp`, bổ sung kiểm tra giới hạn luồng và tính nhất quán của số luồng thực tế giữa các lượt đo. Soạn PCAM tích vô hướng.
- **Công cụ thực nghiệm.** Viết runner chung và script vẽ trong PR #9. Nhóm dùng hai script này cho các đợt đo trên i5.

## Đợt đo chung trên i5 và hiệu đính cuối

Theo phân công, Toàn phụ trách A, Quân phụ trách B và Dũng phụ trách C. Nhóm dùng máy của Toàn (Core i5-14400F, GCC) để đo [cả ba đợt](results/README.md). B trên i5 có 18 cấu hình và 90 lượt với Serial, Atomic và Local. C có 12 cấu hình và 60 lượt với Serial và OpenMP. Ngày 14/12/2026, nhóm dùng `scripts/measure_bc.py` để ghi thời gian toàn tiến trình cho B và C. Tám vòng C bổ sung được lưu riêng.

Toàn tổng hợp kết quả trên i5 và rà soát bản bàn giao với sự hỗ trợ của Codex. Các chỉnh sửa cuối gồm kiểm thử độc lập cho histogram, kiểm tra dữ liệu trong runner và script vẽ, bỏ thao tác sao chép vector khi trả kết quả Padded và cập nhật hướng dẫn tái lập.

## Minh chứng Git

- **Nguyễn Khánh Toàn.** Khởi tạo repo tại `2cf4376`. Mã histogram nền tảng, kiểm thử và tài liệu ở các commit `817246b`, `a87cf68`, `823a2d6`. Ghi nhận số luồng thực tế ở `6580a6f`. [PR #2](https://github.com/PKT-zZ/parallel_computing-histogram/pull/2) · [PR #6](https://github.com/PKT-zZ/parallel_computing-histogram/pull/6)
- **Tạ Minh Quân.** Bản local ban đầu ở `c9cd27b`. API và CLI tích hợp, kiểm thử, build và tài liệu ở `20fde7d`, `f1b6eb1`, `b06d0a8`, `9906a74`. PR #7 đã hợp nhất vào `main` tại `db25422`. [PR #3](https://github.com/PKT-zZ/parallel_computing-histogram/pull/3) · [PR #7](https://github.com/PKT-zZ/parallel_computing-histogram/pull/7)
- **Nguyễn Bá Dũng.** Mã và kiểm thử tích vô hướng ở `a8e2d31`, `b943d44`, `2d9351a`. Kiểm tra số luồng và PCAM ở `c1a69d8`, `c351050`, `8e9330d`, `d36c3cc`. [PR #1](https://github.com/PKT-zZ/parallel_computing-histogram/pull/1) · [PR #4](https://github.com/PKT-zZ/parallel_computing-histogram/pull/4) · [PR #5](https://github.com/PKT-zZ/parallel_computing-histogram/pull/5)

- [PR #8](https://github.com/PKT-zZ/parallel_computing-histogram/pull/8) hoàn thiện tài liệu bàn giao (`7ba4b3c`, hợp nhất tại `595e754`).
- [PR #9](https://github.com/PKT-zZ/parallel_computing-histogram/pull/9) bổ sung công cụ đo và vẽ biểu đồ dùng chung (`8f086c3`, hợp nhất tại `e624616`).
- [PR #10](https://github.com/PKT-zZ/parallel_computing-histogram/pull/10) bổ sung thực nghiệm B trên Ryzen và báo cáo phân tích (`a23c033`, hợp nhất tại `6878636`).
