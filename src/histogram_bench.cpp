#include "histogram.hpp"

#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <limits>
#include <numeric>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>
#ifdef _OPENMP
#include <omp.h>
#endif

namespace {

unsigned long long parse_strict_ull(const std::string& val, const std::string& flag) {
    if (val.empty()) {
        throw std::invalid_argument("Gia tri rong cho " + flag);
    }
    for (unsigned char ch : val) {
        if (!std::isdigit(ch)) {
            throw std::invalid_argument(
                "Gia tri khong hop le (chi chap nhan so nguyen khong am) cho " +
                flag + ": '" + val + "'");
        }
    }
    try {
        std::size_t pos = 0;
        const unsigned long long parsed = std::stoull(val, &pos);
        if (pos != val.size()) {
            throw std::invalid_argument("Gia tri khong phai so nguyen cho " + flag + ": '" + val + "'");
        }
        return parsed;
    } catch (const std::out_of_range&) {
        throw std::invalid_argument("Gia tri vuot gioi han cho " + flag + ": '" + val + "'");
    }
}

std::size_t parse_size_arg(const std::string& val, const std::string& flag) {
    const unsigned long long parsed = parse_strict_ull(val, flag);
    if (parsed > static_cast<unsigned long long>(std::numeric_limits<std::int64_t>::max())) {
        throw std::invalid_argument("Gia tri qua lon cho " + flag + ": '" + val + "'");
    }
    return static_cast<std::size_t>(parsed);
}

std::uint64_t parse_uint64_arg(const std::string& val, const std::string& flag) {
    return static_cast<std::uint64_t>(parse_strict_ull(val, flag));
}

int parse_positive_int_arg(const std::string& val, const std::string& flag) {
    const unsigned long long parsed = parse_strict_ull(val, flag);
    if (parsed == 0 || parsed > static_cast<unsigned long long>(std::numeric_limits<int>::max())) {
        throw std::invalid_argument(
            "Gia tri cho " + flag + " phai nam trong khoang 1.." +
            std::to_string(std::numeric_limits<int>::max()) + ": '" + val + "'");
    }
    return static_cast<int>(parsed);
}

std::size_t parse_bins_arg(const std::string& val, const std::string& flag) {
    const unsigned long long parsed = parse_strict_ull(val, flag);
    if (parsed < 1 || parsed > 256) {
        throw std::invalid_argument(
            "Gia tri cho " + flag + " phai nam trong khoang 1..256: '" + val + "'");
    }
    return static_cast<std::size_t>(parsed);
}

mi4364::Distribution parse_dist_arg(const std::string& val, std::string& canonical) {
    if (val == "uniform") {
        canonical = "uniform";
        return mi4364::Distribution::Uniform;
    }
    if (val == "skewed") {
        canonical = "skewed";
        return mi4364::Distribution::Skewed;
    }
    throw std::invalid_argument(
        "Phan phoi khong hop le cho --dist: '" + val + "' (chi ho tro 'uniform' hoac 'skewed').");
}

double compute_percentile_sorted(const std::vector<double>& sorted, double p) {
    if (sorted.empty()) {
        return 0.0;
    }
    if (sorted.size() == 1) {
        return sorted[0];
    }
    const double idx = p * static_cast<double>(sorted.size() - 1);
    const auto lo = static_cast<std::size_t>(idx);
    const std::size_t hi = std::min(lo + 1, sorted.size() - 1);
    const double frac = idx - static_cast<double>(lo);
    return sorted[lo] * (1.0 - frac) + sorted[hi] * frac;
}

std::string compiler_description() {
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

void print_env_info() {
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

struct HistModeStats {
    std::string mode;
    int threads_req = 1;
    int actual_threads = 1;
    mi4364::Counts counts;
    double median_ms = 0.0;
    double iqr_ms = 0.0;
    double min_ms = 0.0;
    double max_ms = 0.0;
};

mi4364::Counts execute_once(const std::string& mode,
                            const std::vector<std::uint8_t>& data,
                            std::size_t bins,
                            int threads_req,
                            int& actual_threads) {
    if (mode == "serial") {
        actual_threads = 1;
        return mi4364::histogram_serial(data, bins);
    }
    if (mode == "atomic") {
        return mi4364::histogram_atomic(data, bins, threads_req, actual_threads);
    }
    if (mode == "local") {
        return mi4364::histogram_local(data, bins, threads_req, actual_threads);
    }
    if (mode == "padded") {
        hist::HistogramResult res =
            hist::compute_histogram_local_padded(data, bins, threads_req);
        actual_threads = res.actual_threads;
        return std::move(res.bins);
    }
    throw std::invalid_argument("Che do khong ho tro: " + mode);
}

HistModeStats run_hist_mode(const std::string& mode,
                            const std::vector<std::uint8_t>& data,
                            std::size_t bins,
                            const std::string& dist_name,
                            int threads_req,
                            std::uint64_t seed,
                            std::size_t warmup,
                            std::size_t reps) {
    const std::size_t n = data.size();
    volatile std::uint64_t sink = 0;

    for (std::size_t w = 0; w < warmup; ++w) {
        int warm_threads = 1;
        mi4364::Counts warm_counts = execute_once(mode, data, bins, threads_req, warm_threads);
        sink = warm_counts.empty() ? 0ULL : warm_counts[0];
    }

    std::vector<double> times_ms;
    times_ms.reserve(reps);
    mi4364::Counts baseline_counts;
    int consistent_actual_threads = 1;

    for (std::size_t r = 1; r <= reps; ++r) {
        int actual_threads = 1;
        const auto t_start = std::chrono::steady_clock::now();
        mi4364::Counts cur_counts = execute_once(mode, data, bins, threads_req, actual_threads);
        const auto t_end = std::chrono::steady_clock::now();

        if (cur_counts.size() != bins) {
            throw std::runtime_error("So bin tra ve khong khop yeu cau.");
        }
        const std::uint64_t total_count =
            std::accumulate(cur_counts.begin(), cur_counts.end(), std::uint64_t{0});
        if (total_count != static_cast<std::uint64_t>(n)) {
            throw std::runtime_error("Tong cac bin khong bang N.");
        }
        sink = cur_counts[0];

        if (r == 1) {
            baseline_counts = cur_counts;
            consistent_actual_threads = actual_threads;
        } else {
            if (cur_counts != baseline_counts) {
                throw std::runtime_error("Ket qua histogram thay doi giua cac luot do.");
            }
            if (actual_threads != consistent_actual_threads) {
                throw std::runtime_error(
                    "So luong thuc te (actual_threads) thay doi giua cac luot do trong cung cau hinh "
                    "(luot 1=" + std::to_string(consistent_actual_threads) +
                    ", luot " + std::to_string(r) + "=" + std::to_string(actual_threads) +
                    "). Kiem tra OMP_DYNAMIC=FALSE / OMP_THREAD_LIMIT truoc khi tinh median va efficiency.");
            }
        }

        const double elapsed_ms =
            std::chrono::duration<double, std::milli>(t_end - t_start).count();
        times_ms.push_back(elapsed_ms);

        std::cout << "run=" << r
                  << " mode=" << mode
                  << " dist=" << dist_name
                  << " bins=" << bins
                  << " n=" << n
                  << " seed=" << seed;
        if (mode != "serial") {
            std::cout << " threads_req=" << threads_req;
        }
        std::cout << " threads=" << actual_threads
                  << " bin0=" << cur_counts[0]
                  << " total=" << total_count
                  << " time_ms=" << std::fixed << std::setprecision(6) << elapsed_ms
                  << "\n";
    }
    (void)sink;

    std::vector<double> sorted_ms = times_ms;
    std::sort(sorted_ms.begin(), sorted_ms.end());
    const double median_ms = compute_percentile_sorted(sorted_ms, 0.50);
    const double q1_ms = compute_percentile_sorted(sorted_ms, 0.25);
    const double q3_ms = compute_percentile_sorted(sorted_ms, 0.75);
    const double iqr_ms = q3_ms - q1_ms;

    std::cout << "summary"
              << " mode=" << mode
              << " dist=" << dist_name
              << " bins=" << bins
              << " n=" << n
              << " seed=" << seed;
    if (mode != "serial") {
        std::cout << " threads_req=" << threads_req;
    }
    std::cout << " threads=" << consistent_actual_threads
              << " warmup=" << warmup
              << " reps=" << reps
              << " bin0=" << baseline_counts[0]
              << " median_ms=" << std::fixed << std::setprecision(6) << median_ms
              << " iqr_ms=" << iqr_ms
              << " min_ms=" << sorted_ms.front()
              << " max_ms=" << sorted_ms.back()
              << "\n";

    HistModeStats stats;
    stats.mode = mode;
    stats.threads_req = (mode == "serial" ? 1 : threads_req);
    stats.actual_threads = consistent_actual_threads;
    stats.counts = std::move(baseline_counts);
    stats.median_ms = median_ms;
    stats.iqr_ms = iqr_ms;
    stats.min_ms = sorted_ms.front();
    stats.max_ms = sorted_ms.back();
    return stats;
}

void print_compare_line(const HistModeStats& serial_stats,
                        const HistModeStats& par_stats,
                        const std::string& dist_name,
                        std::size_t bins,
                        std::size_t n,
                        std::uint64_t seed) {
    if (par_stats.counts != serial_stats.counts) {
        throw std::runtime_error(
            "SAI LECH HISTOGRAM giua serial va " + par_stats.mode);
    }
    const double speedup =
        (par_stats.median_ms > 0.0) ? (serial_stats.median_ms / par_stats.median_ms) : 0.0;
    const double efficiency =
        (par_stats.actual_threads > 0) ? (speedup / par_stats.actual_threads) : 0.0;
    std::cout << "compare"
              << " mode=" << par_stats.mode
              << " dist=" << dist_name
              << " bins=" << bins
              << " n=" << n
              << " seed=" << seed
              << " threads_req=" << par_stats.threads_req
              << " threads=" << par_stats.actual_threads
              << " match=1"
              << " speedup=" << std::fixed << std::setprecision(4) << speedup
              << " efficiency=" << std::fixed << std::setprecision(4) << efficiency
              << "\n";
}

void print_usage(const char* prog) {
    std::cerr << "Cach dung: " << prog
              << " [--mode serial|atomic|local|padded|all]"
              << " [--bins <1..256>] [--dist uniform|skewed]"
              << " [--threads <so_thread>] [--n <so_phan_tu>] [--seed <seed>]"
              << " [--warmup <so_lan>] [--reps <so_lan>] [--info]\n";
}

}  // namespace

int main(int argc, char* argv[]) {
    std::string mode = "all";
    std::size_t bins = 256;
    std::string dist_name = "uniform";
    mi4364::Distribution dist = mi4364::Distribution::Uniform;
    std::size_t n = 1000000;
    std::uint64_t seed = 42;
    std::size_t warmup = 1;
    std::size_t reps = 5;
    int threads_req = 0;
    bool threads_specified = false;
    bool show_info = false;

    try {
        for (int i = 1; i < argc; ++i) {
            const std::string arg = argv[i];
            if (arg == "--mode" && i + 1 < argc) {
                mode = argv[++i];
            } else if (arg == "--bins" && i + 1 < argc) {
                bins = parse_bins_arg(argv[++i], "--bins");
            } else if (arg == "--dist" && i + 1 < argc) {
                dist = parse_dist_arg(argv[++i], dist_name);
            } else if (arg == "--threads" && i + 1 < argc) {
                threads_req = parse_positive_int_arg(argv[++i], "--threads");
                threads_specified = true;
            } else if (arg == "--n" && i + 1 < argc) {
                n = parse_size_arg(argv[++i], "--n");
            } else if (arg == "--seed" && i + 1 < argc) {
                seed = parse_uint64_arg(argv[++i], "--seed");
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

        if (mode != "serial" && mode != "atomic" && mode != "local" &&
            mode != "padded" && mode != "all") {
            throw std::invalid_argument(
                "Che do khong hop le: " + mode +
                " (chi ho tro 'serial', 'atomic', 'local', 'padded', 'all').");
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

        // Sinh dữ liệu đầu vào một lần trước vùng bấm giờ để mọi phiên bản dùng chung mảng đầu vào.
        const std::vector<std::uint8_t> data = mi4364::generate_data(n, dist, seed);

        if (mode == "all") {
            const HistModeStats s_stats =
                run_hist_mode("serial", data, bins, dist_name, 1, seed, warmup, reps);
            const HistModeStats a_stats =
                run_hist_mode("atomic", data, bins, dist_name, threads_req, seed, warmup, reps);
            const HistModeStats l_stats =
                run_hist_mode("local", data, bins, dist_name, threads_req, seed, warmup, reps);
            print_compare_line(s_stats, a_stats, dist_name, bins, n, seed);
            print_compare_line(s_stats, l_stats, dist_name, bins, n, seed);
        } else {
            run_hist_mode(mode, data, bins, dist_name,
                          (mode == "serial" ? 1 : threads_req),
                          seed, warmup, reps);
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
