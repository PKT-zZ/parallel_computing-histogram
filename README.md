# Histogram và tích vô hướng song song

Bài tập lớn MI4364 — Tính toán song song, sử dụng C++17 và OpenMP.

Các thành phần hiện có:

- Histogram tuần tự và histogram song song dùng `atomic`.
- Bộ sinh dữ liệu histogram theo phân phối đều hoặc lệch, với seed để tái lập.
- Tích vô hướng tuần tự và song song dùng OpenMP `reduction`.
- Kiểm thử tính đúng cho cả hai bài toán; CLI đo thời gian tích vô hướng.

## Cấu trúc

```text
.
├── CMakeLists.txt
├── include/histogram.hpp
├── src/
│   ├── histogram_serial.cpp
│   ├── histogram_atomic.cpp
│   ├── generate_data.cpp
│   └── dot_product.cpp
├── tests/
│   ├── test_histogram.cpp
│   └── test_dot.cpp
└── docs/pcam_histogram.md
```

## Build và kiểm thử

Cần CMake từ 3.16, trình biên dịch hỗ trợ C++17 và OpenMP, cùng công cụ build tương ứng. Chạy tại thư mục gốc repo:

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

Với Ninja, thêm `-G Ninja` vào lệnh cấu hình CMake. Trình biên dịch và Ninja cần có trong `PATH`.

CTest chạy hai bộ kiểm tra: `histogram_correctness` và `dot_product_correctness`.

Build và kiểm tra riêng histogram:

```sh
cmake --build build --config Release --target test_histogram
ctest --test-dir build -C Release -R "^histogram_correctness$" --output-on-failure
```

## Quy ước histogram

Giao diện công khai nằm trong [`include/histogram.hpp`](include/histogram.hpp), thuộc namespace `mi4364`.

- Đầu vào là `std::vector<std::uint8_t>`, giá trị 0–255.
- Số bin hợp lệ: `1..256`; ánh xạ `bin = (value * bins) / 256` bằng phép chia nguyên.
- Đầu ra `Counts` là `std::vector<std::uint64_t>` gồm đúng `bins` bộ đếm; tổng bằng số phần tử đầu vào.
- Đầu vào rỗng trả về các bộ đếm bằng 0. `histogram_atomic` yêu cầu số luồng dương.
- `Uniform`: sinh giá trị đều trên 0–255. `Skewed`: ép `floor(0.9*N)` phần tử bằng 0, sinh đều phần còn lại rồi xáo trộn.
- Cùng tham số và cùng cách cài đặt thư viện chuẩn C++ cho cùng dữ liệu sinh. Khi so sánh thuật toán, dùng lại cùng mảng đầu vào và sinh dữ liệu ngoài vùng đo thời gian.

Test histogram bao phủ đáp án tính tay, đầu vào rỗng, giá trị biên, ranh giới bin, chia vòng lặp, dữ liệu tranh chấp cao, seed và tham số sai. Kết quả atomic được đối chiếu từng bin với bản tuần tự qua nhiều số luồng.

Thiết kế PCAM và cơ chế đồng bộ được mô tả trong [`docs/pcam_histogram.md`](docs/pcam_histogram.md).

## Chạy tích vô hướng

CLI hỗ trợ `--mode serial|omp|both`, `--threads`, `--n`, `--seed`, `--warmup`, `--reps` và `--info`.

Ví dụ trên PowerShell, với bản build Ninja:

```powershell
.\build\dot_product.exe --info
.\build\dot_product.exe --mode both --threads 4 --n 1000000 --seed 42 --warmup 1 --reps 5
```

Với Visual Studio, executable Release nằm trong `build/Release/`. Trên Linux, dùng `./build/dot_product`.

Hai vector gồm các giá trị byte 0–255, được sinh trước vùng đo. Kết quả tích vô hướng tích lũy bằng `uint64_t`. Chế độ `both` kiểm tra kết quả hai phiên bản bằng nhau và in thời gian từng lượt, median, min/max, speedup và efficiency. `--info` in compiler và cấu hình OpenMP.

Test tích vô hướng bao phủ đáp án tính tay, đầu vào rỗng, tích lũy vượt 32 bit, seed, đối chiếu `std::inner_product`, nhiều kích thước/số luồng và tham số sai.
