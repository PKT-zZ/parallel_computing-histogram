# Histogram và tích vô hướng song song

Bài tập lớn MI4364 – Tính toán song song triển khai và kiểm thử hai bài toán bằng C++17 và OpenMP. Dự án so sánh bản tuần tự với các bản song song để xem hiệu năng thay đổi thế nào theo kích thước dữ liệu và số luồng. Bài histogram khảo sát thêm số bin và mức độ tập trung của dữ liệu. Bài tích vô hướng khảo sát khả năng tăng tốc bằng OpenMP reduction.

## Các thuật toán

Histogram là bảng thống kê số phần tử thuộc từng khoảng giá trị (bin).

| Bài toán | Phương án | Cách thực hiện |
|---|---|---|
| Histogram | Serial | Một luồng duyệt mảng và tăng bộ đếm của bin tương ứng. |
| Histogram | Atomic | Nhiều luồng cập nhật chung một histogram. OpenMP atomic bảo vệ từng phép tăng. |
| Histogram | Local + Merge | Mỗi luồng đếm vào một hàng riêng. Sau khi đếm xong, chương trình cộng các hàng theo từng bin. |
| Histogram | Padded | Bản mở rộng của Local + Merge, căn địa chỉ đầu và bước nhảy giữa các hàng theo 64 byte để hạn chế false sharing (chia sẻ giả) trên máy có cache line 64 byte. |
| Tích vô hướng | Serial | Một luồng cộng dồn tích của từng cặp phần tử. |
| Tích vô hướng | OpenMP reduction | Mỗi luồng tính tổng cục bộ. OpenMP kết hợp các tổng đó thành kết quả cuối. |

Histogram hỗ trợ `B=1..256`, ánh xạ giá trị `x` vào bin `floor(x * B / 256)` và dùng bộ đếm 64 bit. Tích vô hướng cũng dùng số nguyên 64 bit để tích lũy kết quả.

## Cấu trúc dự án

```text
.
├── CMakeLists.txt
├── CONTRIBUTIONS.md
├── include/
│   └── histogram.hpp           # API histogram
├── src/
│   ├── generate_data.cpp       # Bộ sinh dữ liệu histogram
│   ├── histogram_serial.cpp
│   ├── histogram_atomic.cpp
│   ├── histogram_local.cpp     # Local + Merge và Padded
│   ├── histogram_bench.cpp     # CLI histogram
│   └── dot_product.cpp         # Bộ sinh dữ liệu, thuật toán và CLI tích vô hướng
├── tests/
│   ├── test_histogram.cpp
│   ├── test_histogram_local.cpp
│   ├── test_dot.cpp
│   ├── test_oracle.cpp         # Đối chiếu kết quả với cách tính độc lập
│   └── test_benchmark.py       # Kiểm tra quy trình đo và vẽ biểu đồ
├── scripts/
│   ├── build.ps1, build.sh
│   ├── run_bench.py, run_exp_b.py
│   ├── measure_bc.py, balanced_c.py
│   ├── run_thread_scaling.py, confirm_thread_scaling.py
│   ├── analyze_thread_scaling.py, check_thread_scaling.py, plot_thread_scaling.py
│   ├── check_results.py, plot_checks.py
│   └── plot_results.py, plot_exp_b.py
├── results/
│   ├── README.md
│   ├── exp_a/, exp_b/, exp_c/  # Các đợt đo trên i5
│   ├── exp_d/, exp_e/         # Khảo sát tám mức luồng và đo xác nhận
│   ├── verification_de/       # Nhật ký kiểm tra D/E
│   └── exp_b_*, charts/        # Dữ liệu và biểu đồ trên Ryzen
└── docs/
    ├── pcam_histogram.md
    ├── pcam_dot_product.md
    └── report_member2_histogram_analysis.md
```

## Thư viện sử dụng

| Thành phần | Vai trò và phiên bản | Nguồn và giấy phép |
|---|---|---|
| OpenMP | Chạy các vòng lặp song song. Máy i5 dùng GCC 16.2.0 với libgomp, máy Ryzen dùng MSVC 19.44 với OpenMP. | [libgomp, GPLv3+ kèm ngoại lệ GCC Runtime Library](https://github.com/gcc-mirror/gcc/blob/master/libgomp/parallel.c) và [điều khoản Visual Studio](https://visualstudio.microsoft.com/license-terms/) |
| Matplotlib | Vẽ biểu đồ A/B/C. Các hình trên i5 dùng 3.11.2, trên Ryzen dùng 3.11.0. | [Matplotlib License](https://matplotlib.org/stable/project/license.html) |
| NumPy | Xử lý mảng trong `plot_exp_b.py`. Môi trường kiểm tra trên i5 dùng 2.5.5. Dữ liệu Ryzen không ghi phiên bản NumPy. | [BSD 3-Clause](https://numpy.org/doc/stable/license.html) |

## Dữ liệu thực nghiệm

Hai chương trình tự sinh dữ liệu trong bộ nhớ. Người chạy có thể bắt đầu ngay sau khi build.

- **Histogram** sinh mảng `N` phần tử trong khoảng 0–255. Với `uniform`, các giá trị được sinh theo phân phối đều. Với `skewed`, chương trình đặt trước `floor(0,9 × N)` phần tử bằng 0, sinh đều phần còn lại rồi xáo trộn mảng. Hai phân phối giúp so sánh khi bộ đếm được cập nhật phân tán và khi phần lớn cập nhật dồn vào bin 0.
- **Tích vô hướng** sinh hai vector độ dài `N` với các phần tử trong khoảng 0–255.

Dùng `--n` để chọn kích thước, `--seed` để chọn seed và `--dist` để chọn phân phối histogram. Chế độ `all` của histogram và `both` của tích vô hướng sinh đầu vào một lần trước khi bắt đầu đo thời gian và dùng chung đầu vào cho các phương án so sánh.

Để tái lập kết quả, ghi lại commit, seed, tham số và môi trường đo. Với histogram, cách cài đặt phân phối và xáo trộn của thư viện chuẩn C++ có thể ảnh hưởng đến dãy dữ liệu sinh ra. Hãy dùng cùng toolchain khi cần tái tạo đúng dãy. Có thể sinh lại các mảng đầu vào lớn từ lệnh đã lưu.

## Khảo sát số luồng trên i5-14400F

Đợt D đo Histogram với 256 bin, hai phân phối và hai phiên bản song song (Atomic, Local + Merge). Đợt E đo tích vô hướng với OpenMP reduction. Cả hai so sánh Serial với các bản song song ở **1, 2, 4, 6, 8, 10, 12 và 16 luồng**.

Với 10⁸ byte đầu vào, Local 16 luồng giảm trung vị thời gian thuật toán 42,56% trên dữ liệu đều và 49,33% trên dữ liệu lệch so với Local 6 luồng. Với 10⁸ cặp phần tử, mức giảm tương ứng của tích vô hướng là 13,15%. Trong tám mức đã thử, 16 luồng tiếp tục dẫn đầu khi đo lại ở cả ba trường hợp này. Ở kích thước 10⁷, cả ba trường hợp đều đổi mức dẫn đầu khi đo lại.

[Phân tích và biểu đồ](results/THREAD_SCALING.md) · [Thiết kế và cách đo lại](results/THREAD_SCALING_METHOD.md) · [Histogram D](results/exp_d/) · [Tích vô hướng E](results/exp_e/)

Từ thư mục gốc, dùng Python 3.10 trở lên để kiểm tra các số đo đã lưu. Hai lệnh chỉ cần thư viện chuẩn, không chạy lại benchmark.

```powershell
python -B scripts/check_thread_scaling.py --root results --with-confirmation
python -B scripts/confirm_thread_scaling.py --root results
```

Lệnh đầu báo `D: PASS` và `E: PASS` khi các kiểm tra đạt. Lệnh thứ hai báo `D confirmation PASS 486 processes` và `E confirmation PASS 243 processes`. Thời gian đo mới có thể khác do máy và điều kiện thực nghiệm.

## Chuẩn bị môi trường

Quy trình chính trên Windows dùng Git, GCC/MinGW-w64 hỗ trợ C++17 và OpenMP, CMake, CTest và Ninja. CMakeLists.txt khai báo tối thiểu CMake 3.16 để cấu hình dự án. Quy trình dưới đây cần **CMake và CTest từ 3.20** để dùng `ctest --test-dir`.

Kiểm tra đường dẫn và phiên bản các công cụ trong PowerShell.

```powershell
Get-Command g++, cmake, ninja, ctest | Select-Object Name, Source
g++ --version
cmake --version
ninja --version
ctest --version
```

Nếu các lệnh đã trỏ đến đúng bộ công cụ và chạy bình thường, có thể chuyển thẳng sang bước build. Nếu PowerShell chưa nhận lệnh, đang dùng sai toolchain hoặc chương trình báo thiếu DLL, kiểm tra lại PATH. Đoạn sau ưu tiên thư mục `bin` của MinGW trong phiên hiện tại. Thay đường dẫn ví dụ bằng vị trí trên máy. Nếu CMake, CTest hoặc Ninja được cài riêng, kiểm tra cả đường dẫn của các công cụ đó.

```powershell
$mingwBin = (Resolve-Path -LiteralPath 'C:\mingw64\bin').Path
$env:Path = "$mingwBin;$env:Path"
```

Để dùng lâu dài, tìm **Edit environment variables for your account** trong Windows, chọn `Path` trong **User variables**, rồi thêm thư mục `bin` nếu mục đó chưa có. Mở PowerShell mới và chạy lại `Get-Command`. Nếu máy có nhiều bản MinGW, kiểm tra đường dẫn compiler thực tế và dùng PATH theo phiên để ưu tiên bộ cần dùng. Khi đổi compiler, hãy cấu hình trong thư mục build mới.

Nếu executable báo thiếu DLL hoặc CTest báo `0xc0000135`, kiểm tra CMake đã chọn compiler nào trong `build/CMakeCache.txt`. Đưa thư mục `bin` của **chính bộ MinGW đó** vào PATH của terminal chạy test. Sau khi cập nhật User PATH, mở terminal mới trước khi chạy lại. DLL runtime phải đến từ cùng toolchain với compiler.

## Biên dịch và kiểm thử

Mở PowerShell tại thư mục gốc dự án, nơi có tệp `CMakeLists.txt`.

```powershell
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_EXPORT_COMPILE_COMMANDS=ON
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

Với Ninja thường, hai executable benchmark nằm trong `build\`. Generator nhiều cấu hình như Visual Studio thường đặt bản Release trong `build\Release\`. Nếu thư mục build đã dùng generator khác, chọn một thư mục mới bằng `-B` và dùng cùng thư mục đó ở bước build, CTest và khi gọi executable.

Có thể dùng `.\scripts\build.ps1 -Generator Ninja -BuildDir build` cho cùng quy trình Windows. Tùy chọn `-ForceFallback` dùng `g++` để chạy hai bộ kiểm thử histogram. Muốn kiểm cả hai bài và chạy đủ tám ca với Python 3.10+, dùng quy trình CMake và CTest.

Trên Linux, với GCC có OpenMP và CMake/CTest phù hợp, chạy `bash scripts/build.sh` từ gốc repo. Để dùng đúng thư mục theo quy trình Ninja ở trên, có thể chọn `-G Ninja` khi cấu hình. Executable trên Linux dùng dạng `./build/histogram_bench` và `./build/dot_product`. Quy trình chính được kiểm với GCC/MinGW trên Windows. Bản tích hợp `db25422` cũng đã được kiểm trên Debian 13 với GCC và Ninja.

Khi CMake tìm thấy Python 3.10 trở lên, CTest có tám mục. Kết quả mong đợi là `100% tests passed`. Nếu không tìm thấy Python phù hợp, CTest có bảy mục. Nếu thiếu Matplotlib, hai ca kiểm tra biểu đồ trong mục Python được bỏ qua. Xem [hướng dẫn chạy đầy đủ bộ kiểm tra Python](results/README.md#tái-lập-từ-checkout-sạch).

## Chạy thử benchmark

Các lệnh sau dùng executable của Ninja trong `build\`. Cấu hình mẫu dành cho chạy thử và kiểm tra đầu ra.

```powershell
.\build\histogram_bench.exe --info
.\build\dot_product.exe --info

.\build\histogram_bench.exe --mode all --n 100000 --bins 64 --dist uniform --threads 2 --seed 42 --warmup 1 --reps 5
.\build\histogram_bench.exe --mode all --n 100000 --bins 64 --dist skewed --threads 2 --seed 42 --warmup 1 --reps 5
.\build\dot_product.exe --mode both --n 100000 --threads 2 --seed 42 --warmup 1 --reps 5
```

| Tham số | Ý nghĩa |
|---|---|
| `--mode` | Histogram dùng `serial`, `atomic`, `local` hoặc `padded` để chạy từng phương án, còn `all` so sánh Serial, Atomic và Local. Tích vô hướng dùng `serial` hoặc `omp` để chạy riêng, `both` để so sánh. |
| `--n`, `--seed` | Kích thước đầu vào và seed của bộ sinh. |
| `--threads` | Số luồng yêu cầu cho phương án song song. Serial dùng một luồng. |
| `--warmup`, `--reps` | Số lượt làm nóng và số lượt đo. Có thể đặt warm-up bằng 0, còn số lượt đo phải từ 1. |
| `--info` | In compiler, phiên bản OpenMP theo macro `_OPENMP` và thông tin runtime. |
| `--bins`, `--dist` | Riêng histogram. Chọn `1..256` bin và phân phối `uniform` hoặc `skewed`. |

## Đọc kết quả

| Dòng | Nội dung |
|---|---|
| `run` | Một lượt đo. `threads_req` là số luồng yêu cầu, `threads` là số luồng thực tế, `time_ms` là thời gian thuật toán tính bằng mili giây. Histogram in `total` và `bin0`. Tích vô hướng in `result`. Các lượt warm-up không được tính vào kết quả đo. |
| `summary` | Median là trung vị. Min và Max là thời gian nhỏ nhất và lớn nhất. Histogram còn in IQR, tức chênh lệch giữa tứ phân vị trên và dưới. |
| `compare` | Trong chế độ so sánh, `match=1` xác nhận kết quả song song khớp bản tuần tự. Speedup bằng median tuần tự chia median song song. Efficiency bằng speedup chia số luồng thực tế. |

Đồng hồ `time_ms` bao quanh lời gọi thuật toán. Với histogram, khoảng này gồm khởi tạo bộ đếm, đếm và gộp nếu có. Thời gian tổng của cả tiến trình còn gồm các bước như khởi động, sinh dữ liệu, warm-up, kiểm tra và in kết quả. CLI hiện xuất thời gian thuật toán theo từng lượt.

## Thiết kế và đóng góp

- [PCAM histogram](docs/pcam_histogram.md)
- [PCAM tích vô hướng](docs/pcam_dot_product.md)
- [Lịch sử và phân công đóng góp](CONTRIBUTIONS.md)
- [Ghi nhận sử dụng AI](AI_USAGE.md)
- [Kết quả và hướng dẫn tái lập thực nghiệm A](results/exp_a/README.md)
- [Kết quả A/B/C trên i5, cách kiểm số liệu, chạy lại và vẽ biểu đồ](results/README.md)
- [Khảo sát số luồng D/E trên i5 và kết quả đo xác nhận](results/THREAD_SCALING.md)
