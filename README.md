# Histogram và tích vô hướng song song

Bài tập lớn MI4364 — Tính toán song song, sử dụng C++17 và OpenMP.

Các thành phần hiện có:

- Histogram tuần tự (`histogram_serial`), histogram song song dùng `atomic` (`histogram_atomic`) và histogram cục bộ rồi gộp (`histogram_local`).
- Bộ sinh dữ liệu histogram theo phân phối đều (`Uniform`) hoặc lệch (`Skewed`, ít nhất `floor(0.9*N)` phần tử bằng 0) với seed để tái lập.
- Tích vô hướng tuần tự (`dot_serial`) và song song dùng OpenMP `reduction` (`dot_omp`).
- Kiểm thử tính đúng và tích hợp cho cả hai bài toán (bao gồm kiểm tra giới hạn luồng `OMP_THREAD_LIMIT=4`), cùng CLI đo thời gian (`histogram_bench`, `dot_product`) và script build (`scripts/build.ps1`, `scripts/build.sh`).

## Cấu trúc

```text
.
├── CMakeLists.txt
├── CONTRIBUTIONS.md
├── include/histogram.hpp
├── src/
│   ├── histogram_serial.cpp
│   ├── histogram_atomic.cpp
│   ├── histogram_local.cpp
│   ├── histogram_bench.cpp
│   ├── generate_data.cpp
│   └── dot_product.cpp
├── tests/
│   ├── test_histogram.cpp
│   ├── test_histogram_local.cpp
│   └── test_dot.cpp
├── scripts/
│   ├── build.ps1
│   └── build.sh
└── docs/
    ├── pcam_histogram.md
    └── pcam_dot_product.md
```

## Build và kiểm thử

Cần CMake từ 3.16, trình biên dịch hỗ trợ C++17 và OpenMP (GCC/Clang hoặc MSVC VS 2019 16.9+ / VS 2022 với `/openmp:llvm`), cùng công cụ build tương ứng. Chạy tại thư mục gốc repo:

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

Với Ninja, thêm `-G Ninja` vào lệnh cấu hình CMake (nên dùng thư mục build riêng như `build-ninja` nếu `build/` đã cấu hình bằng generator khác).

Hoặc dùng script tự động:

- **Windows PowerShell:** `.\scripts\build.ps1` (hỗ trợ `-BuildDir`, `-Generator`, `-ForceFallback`; tự kiểm tra `$LASTEXITCODE` ở mọi bước và tự chọn thư mục build riêng khi đổi generator).
- **Linux / macOS / MSYS2 / WSL:** `./scripts/build.sh`

CTest chạy 6 bộ kiểm thử:

1. `histogram_correctness` — kiểm thử tích hợp đối chiếu từng bin `serial == atomic == local` trên dữ liệu biên, rỗng, không chia hết số luồng, `Uniform`/`Skewed` và tham số sai.
2. `histogram_thread_limit_4` — chạy lại `test_histogram` với `OMP_DYNAMIC=FALSE;OMP_THREAD_LIMIT=4` để kiểm tra `actual_threads` khi runtime giới hạn đội luồng.
3. `histogram_bench_smoke` — kiểm tra CLI chung `histogram_bench --mode all` gọi cả 3 bản trên cùng dữ liệu.
4. `dot_product_correctness` — kiểm thử tính đúng tích vô hướng tuần tự và OpenMP reduction.
5. `dot_product_thread_limit_4` — kiểm thử giới hạn luồng `OMP_THREAD_LIMIT=4` cho tích vô hướng.
6. `TestHistogramLocal` — kiểm thử chuyên sâu bản `local`, công thức bộ nhớ `O(p × B)` và cách ly cache line 64-byte của bản mở rộng `padded`.

Build và kiểm tra riêng histogram:

```sh
cmake --build build --config Release --target test_histogram test_histogram_local histogram_bench
ctest --test-dir build -C Release -R "histogram|TestHistogramLocal" --output-on-failure
```

## Quy ước histogram

Giao diện công khai thống nhất nằm trong [`include/histogram.hpp`](include/histogram.hpp), thuộc namespace `mi4364` (và các hàm chi tiết/mở rộng của bản local thuộc namespace `hist`):

- Đầu vào là `std::vector<std::uint8_t>`, giá trị 0–255.
- Số bin hợp lệ thống nhất cho cả 3 bản (`serial`, `atomic`, `local`): `1..256`; ánh xạ `bin = floor(value * bins / 256)`.
- Đầu ra `Counts` là `std::vector<std::uint64_t>` gồm đúng `bins` bộ đếm; tổng bằng số phần tử đầu vào `N`.
- Đầu vào rỗng (`N = 0`) trả về `bins` bộ đếm bằng 0; các hàm song song vẫn ghi nhận `actual_threads` thực tế của đội OpenMP khi dùng overload 4 tham số. `requested_threads` phải dương.
- `Uniform`: sinh giá trị đều trên 0–255. `Skewed`: ép `floor(0.9*N)` phần tử bằng 0, sinh đều phần còn lại rồi xáo trộn.
- Cùng tham số và cùng cách cài đặt thư viện chuẩn C++ cho cùng dữ liệu sinh. Khi so sánh thuật toán, sinh dữ liệu một lần ngoài vùng bấm giờ để cả 3 bản chạy trên cùng mảng đầu vào.

Thiết kế PCAM, đồng bộ, chi phí bộ nhớ `O(p × B)` và các giả thuyết hiệu năng được mô tả trong [`docs/pcam_histogram.md`](docs/pcam_histogram.md).

## Chạy CLI histogram (`histogram_bench`)

CLI hỗ trợ `--mode serial|atomic|local|padded|all`, `--bins <1..256>`, `--dist uniform|skewed`, `--threads <p>`, `--n <N>`, `--seed <seed>`, `--warmup <w>`, `--reps <r>` và `--info`.

Ví dụ trên PowerShell (Visual Studio Release):

```powershell
.\build\Release\histogram_bench.exe --info
.\build\Release\histogram_bench.exe --mode all --bins 64 --dist skewed --threads 4 --n 1000000 --seed 42 --warmup 1 --reps 5
```

Chế độ `all` sinh dữ liệu một lần trước khi bấm giờ, chạy lần lượt `serial`, `atomic`, `local`, đối chiếu từng bin trùng khớp hoàn toàn, kiểm tra tính nhất quán của `actual_threads` giữa các lượt đo và in `median_ms`, `iqr_ms`, `min_ms`, `max_ms`, `speedup`, `efficiency`.

## Chạy tích vô hướng (`dot_product`)

CLI hỗ trợ `--mode serial|omp|both`, `--threads`, `--n`, `--seed`, `--warmup`, `--reps` và `--info`.

Ví dụ trên PowerShell, với bản build Ninja:

```powershell
.\build\dot_product.exe --info
.\build\dot_product.exe --mode both --threads 4 --n 1000000 --seed 42 --warmup 1 --reps 5
```

Với Visual Studio, executable Release nằm trong `build/Release/`. Trên Linux, dùng `./build/dot_product`.

Thiết kế PCAM cho tích vô hướng nằm trong [`docs/pcam_dot_product.md`](docs/pcam_dot_product.md).
