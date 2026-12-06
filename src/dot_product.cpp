#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <limits>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>
#ifdef _OPENMP
#include <omp.h>
#endif

// Sinh hai vector uint8_t [0..255] theo seed co dinh de tai lap thi nghiem
void generate_dot_vectors(std::size_t n, uint32_t seed,
                          std::vector<uint8_t>& a,
                          std::vector<uint8_t>& b) {
    a.resize(n);
    b.resize(n);
    std::mt19937 rng(seed);
    for (std::size_t i = 0; i < n; ++i) {
        a[i] = static_cast<uint8_t>(rng() & 0xFFu);
    }
    for (std::size_t i = 0; i < n; ++i) {
        b[i] = static_cast<uint8_t>(rng() & 0xFFu);
    }
}

// Ban tuan tu (baseline kiem chung va moc do T_serial)
// Nhan bang uint32_t (toi da 255*255 = 65025, khong tran) roi cong don vao uint64_t
// de compiler de auto-vectorize hon; dung chi so co dau (long long) de tuong thich ca MSVC OpenMP 2.0.
uint64_t dot_serial(const std::vector<uint8_t>& a,
                    const std::vector<uint8_t>& b) {
    if (a.size() != b.size()) {
        throw std::invalid_argument("Hai vector phai co cung do dai.");
    }

    const long long n = static_cast<long long>(a.size());
    const uint8_t* pa = a.data();
    const uint8_t* pb = b.data();

    uint64_t sum = 0;
    for (long long i = 0; i < n; ++i) {
        sum += static_cast<uint64_t>(
            static_cast<uint32_t>(pa[i]) * static_cast<uint32_t>(pb[i]));
    }
    return sum;
}

// Ban song song OpenMP reduction (Tuan 2)
// Moi thread tinh tong cuc bo tren doan chi so duoc chia (schedule static)
// roi OpenMP reduction(+:sum) gop cac partial sum thanh scalar uint64_t duy nhat.
uint64_t dot_omp(const std::vector<uint8_t>& a,
                 const std::vector<uint8_t>& b,
                 int num_threads,
                 int& actual_threads) {
    if (a.size() != b.size()) {
        throw std::invalid_argument("Hai vector phai co cung do dai.");
    }
    if (num_threads <= 0) {
        throw std::invalid_argument("So thread yeu cau phai >= 1.");
    }

#ifndef _OPENMP
    (void)actual_threads;
    throw std::runtime_error("Chuong trinh chua duoc bien dich voi ho tro OpenMP.");
#else
    const long long n = static_cast<long long>(a.size());
    const uint8_t* pa = a.data();
    const uint8_t* pb = b.data();

    uint64_t sum = 0;
    int observed_threads = 0;

    #pragma omp parallel num_threads(num_threads) reduction(+:sum)
    {
        #pragma omp single
        {
            observed_threads = omp_get_num_threads();
        }

        #pragma omp for schedule(static)
        for (long long i = 0; i < n; ++i) {
            sum += static_cast<uint64_t>(
                static_cast<uint32_t>(pa[i]) * static_cast<uint32_t>(pb[i]));
        }
    }

    actual_threads = observed_threads;
    return sum;
#endif
}

#ifndef DOT_PRODUCT_NO_MAIN
static unsigned long long parse_strict_ull(const std::string& val, const std::string& flag) {
    if (val.empty()) {
        throw std::invalid_argument("Gia tri rong cho " + flag);
    }
    for (std::size_t i = 0; i < val.size(); ++i) {
        unsigned char ch = static_cast<unsigned char>(val[i]);
        if (!std::isdigit(ch)) {
            throw std::invalid_argument(
                "Gia tri khong hop le (chi chap nhan so nguyen khong am) cho " + flag + ": '" + val + "'");
        }
    }
    try {
        std::size_t pos = 0;
        unsigned long long parsed = std::stoull(val, &pos);
        if (pos != val.size()) {
            throw std::invalid_argument("Gia tri khong phai so nguyen cho " + flag + ": '" + val + "'");
        }
        return parsed;
    } catch (const std::out_of_range&) {
        throw std::invalid_argument("Gia tri vuot gioi han cho " + flag + ": '" + val + "'");
    }
}

static std::size_t parse_size_arg(const std::string& val, const std::string& flag) {
    unsigned long long parsed = parse_strict_ull(val, flag);
    if (parsed > static_cast<unsigned long long>(std::numeric_limits<long long>::max())) {
        throw std::invalid_argument("Gia tri qua lon cho " + flag + ": '" + val + "'");
    }
    return static_cast<std::size_t>(parsed);
}

static uint32_t parse_uint32_arg(const std::string& val, const std::string& flag) {
    unsigned long long parsed = parse_strict_ull(val, flag);
    if (parsed > static_cast<unsigned long long>(std::numeric_limits<uint32_t>::max())) {
        throw std::invalid_argument(
            "Gia tri vuot pham vi uint32_t (0..4294967295) cho " + flag + ": '" + val + "'");
    }
    return static_cast<uint32_t>(parsed);
}
static int parse_positive_int_arg(const std::string& val, const std::string& flag) {
    unsigned long long parsed = parse_strict_ull(val, flag);
    if (parsed == 0 || parsed > static_cast<unsigned long long>(std::numeric_limits<int>::max())) {
        throw std::invalid_argument(
            "Gia tri cho " + flag + " phai nam trong khoang 1.." +
            std::to_string(std::numeric_limits<int>::max()) + ": '" + val + "'");
    }
    return static_cast<int>(parsed);
}
static double compute_median(std::vector<double> values) {
    std::sort(values.begin(), values.end());
    const std::size_t m = values.size();
    if (m % 2 == 1) {
        return values[m / 2];
    }
    return 0.5 * (values[m / 2 - 1] + values[m / 2]);
}

static std::string compiler_description() {
#if defined(__clang__)
    return "Clang " + std::to_string(__clang_major__) + "." +
           std::to_string(__clang_minor__) + "." + std::to_string(__clang_patchlevel__);
#elif defined(_MSC_VER)
    return "MSVC _MSC_FULL_VER=" + std::to_string(_MSC_FULL_VER);
#elif defined(__GNUC__)
    return "GCC " + std::to_string(__GNUC__) + "." +
           std::to_string(__GNUC_MINOR__) + "." + std::to_string(__GNUC_PATCHLEVEL__);
#else
    return "Unknown";
#endif
}

static void print_env_info() {
    std::cout << "compiler=" << compiler_description();
#ifdef _OPENMP
    std::cout << " openmp=" << _OPENMP
              << " omp_num_procs=" << omp_get_num_procs()
              << " omp_max_threads=" << omp_get_max_threads()
              << " omp_dynamic=" << omp_get_dynamic();
#else
    std::cout << " openmp=disabled";
#endif
    std::cout << "\n";
}

struct ModeStats {
    std::string mode;
    int threads_req = 1;
    int actual_threads = 1;
    uint64_t result = 0;
    double median_ms = 0.0;
    double min_ms = 0.0;
    double max_ms = 0.0;
};

static ModeStats run_mode_benchmark(const std::string& mode,
                                    const std::vector<uint8_t>& a,
                                    const std::vector<uint8_t>& b,
                                    int threads_req,
                                    uint32_t seed,
                                    std::size_t warmup,
                                    std::size_t reps) {
    const std::size_t n = a.size();
    volatile uint64_t sink = 0;

    // Warm-up truoc khi bam gio chinh thuc
    for (std::size_t w = 0; w < warmup; ++w) {
        if (mode == "serial") {
            sink = dot_serial(a, b);
        } else {
            int dummy_threads = 0;
            sink = dot_omp(a, b, threads_req, dummy_threads);
        }
    }

    std::vector<double> times_ms;
    times_ms.reserve(reps);
    uint64_t final_result = 0;
    int consistent_actual_threads = 1;

    for (std::size_t r = 1; r <= reps; ++r) {
        int actual_threads = 1;
        auto t_start = std::chrono::steady_clock::now();
        uint64_t result = 0;
        if (mode == "serial") {
            result = dot_serial(a, b);
        } else {
            result = dot_omp(a, b, threads_req, actual_threads);
        }
        sink = result;
        auto t_end = std::chrono::steady_clock::now();

        if (r == 1) {
            final_result = result;
            consistent_actual_threads = actual_threads;
        } else {
            if (result != final_result) {
                throw std::runtime_error("Ket qua khong on dinh giua cac lan lap.");
            }
            if (actual_threads != consistent_actual_threads) {
                throw std::runtime_error(
                    "So luong thuc te (actual_threads) thay doi giua cac luot do trong cung cau hinh "
                    "(luot 1=" + std::to_string(consistent_actual_threads) +
                    ", luot " + std::to_string(r) + "=" + std::to_string(actual_threads) +
                    "). Can tach cau hinh hoac do lai (kiem tra OMP_DYNAMIC=FALSE / OMP_THREAD_LIMIT) "
                    "truoc khi tinh median va efficiency.");
            }
        }

        double elapsed_ms =
            std::chrono::duration<double, std::milli>(t_end - t_start).count();
        times_ms.push_back(elapsed_ms);

        std::cout << "run=" << r
                  << " mode=" << mode
                  << " n=" << n
                  << " seed=" << seed;
        if (mode != "serial") {
            std::cout << " threads_req=" << threads_req;
        }
        std::cout << " threads=" << actual_threads
                  << " result=" << result
                  << " time_ms=" << std::fixed << std::setprecision(6) << elapsed_ms
                  << "\n";
    }
    (void)sink;

    const auto mm = std::minmax_element(times_ms.begin(), times_ms.end());
    const double median_ms = compute_median(times_ms);

    std::cout << "summary"
              << " mode=" << mode
              << " n=" << n
              << " seed=" << seed;
    if (mode != "serial") {
        std::cout << " threads_req=" << threads_req;
    }
    std::cout << " threads=" << consistent_actual_threads
              << " warmup=" << warmup
              << " reps=" << reps
              << " result=" << final_result
              << " median_ms=" << std::fixed << std::setprecision(6) << median_ms
              << " min_ms=" << *mm.first
              << " max_ms=" << *mm.second
              << "\n";

    ModeStats stats;
    stats.mode = mode;
    stats.threads_req = (mode == "serial" ? 1 : threads_req);
    stats.actual_threads = consistent_actual_threads;
    stats.result = final_result;
    stats.median_ms = median_ms;
    stats.min_ms = *mm.first;
    stats.max_ms = *mm.second;
    return stats;
}

static void print_usage(const char* prog) {
    std::cerr << "Cach dung: " << prog
              << " [--mode serial|omp|both] [--threads <so_thread>]"
              << " [--n <so_phan_tu>] [--seed <seed>]"
              << " [--warmup <so_lan>] [--reps <so_lan>] [--info]\n";
}

int main(int argc, char* argv[]) {
    std::string mode = "serial";
    std::size_t n = 1000000;
    uint32_t seed = 42;
    std::size_t warmup = 1;
    std::size_t reps = 5;
    int threads_req = 0;
    bool threads_specified = false;
    bool show_info = false;

    try {
        for (int i = 1; i < argc; ++i) {
            std::string arg = argv[i];
            if (arg == "--mode" && i + 1 < argc) {
                mode = argv[++i];
            } else if (arg == "--threads" && i + 1 < argc) {
                threads_req = parse_positive_int_arg(argv[++i], "--threads");
                threads_specified = true;
            } else if (arg == "--n" && i + 1 < argc) {
                n = parse_size_arg(argv[++i], "--n");
            } else if (arg == "--seed" && i + 1 < argc) {
                seed = parse_uint32_arg(argv[++i], "--seed");
            } else if (arg == "--warmup" && i + 1 < argc) {
                warmup = parse_size_arg(argv[++i], "--warmup");
            } else if (arg == "--reps" && i + 1 < argc) {
                reps = parse_size_arg(argv[++i], "--reps");
            } else if (arg == "--info") {
                show_info = true;
            } else if (arg == "--help" || arg == "-h") {
                print_usage(argv[0]);
                return 0;
            } else {
                throw std::invalid_argument("Tham so khong hop le hoac thieu gia tri: " + arg);
            }
        }

        if (show_info) {
            print_env_info();
            return 0;
        }

        if (mode != "serial" && mode != "omp" && mode != "both") {
            throw std::invalid_argument(
                "Che do khong hop le: " + mode + " (chi ho tro 'serial', 'omp', 'both').");
        }
        if (reps == 0) {
            throw std::invalid_argument("Gia tri --reps phai >= 1.");
        }
        if (mode == "serial" && threads_specified && threads_req != 1) {
            throw std::invalid_argument("Che do 'serial' chi ho tro --threads 1.");
        }

        if (!threads_specified) {
#ifdef _OPENMP
            threads_req = (mode == "serial") ? 1 : omp_get_max_threads();
#else
            threads_req = 1;
#endif
        }

        // Sinh du lieu truoc khi bam gio theo dung giao thuc do (Muc 3.2)
        std::vector<uint8_t> a, b;
        generate_dot_vectors(n, seed, a, b);

        if (mode == "serial") {
            run_mode_benchmark("serial", a, b, 1, seed, warmup, reps);
        } else if (mode == "omp") {
            run_mode_benchmark("omp", a, b, threads_req, seed, warmup, reps);
        } else {
            ModeStats s_stats = run_mode_benchmark("serial", a, b, 1, seed, warmup, reps);
            ModeStats p_stats = run_mode_benchmark("omp", a, b, threads_req, seed, warmup, reps);
            if (s_stats.result != p_stats.result) {
                throw std::runtime_error(
                    "SAI LECH KET QUA: serial=" + std::to_string(s_stats.result) +
                    ", omp=" + std::to_string(p_stats.result));
            }
            const double speedup =
                (p_stats.median_ms > 0.0) ? (s_stats.median_ms / p_stats.median_ms) : 0.0;
            const double efficiency =
                (p_stats.actual_threads > 0) ? (speedup / p_stats.actual_threads) : 0.0;
            std::cout << "compare"
                      << " n=" << n
                      << " seed=" << seed
                      << " threads_req=" << p_stats.threads_req
                      << " threads=" << p_stats.actual_threads
                      << " match=1"
                      << " speedup=" << std::fixed << std::setprecision(4) << speedup
                      << " efficiency=" << std::fixed << std::setprecision(4) << efficiency
                      << "\n";
        }
        return 0;
    } catch (const std::invalid_argument& ex) {
        std::cerr << "Loi tham so: " << ex.what() << "\n";
        print_usage(argv[0]);
        return 1;
    } catch (const std::exception& ex) {
        std::cerr << "Loi thuc thi: " << ex.what() << "\n";
        return 1;
    }
}
#endif
