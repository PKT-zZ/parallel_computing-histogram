#include "histogram.hpp"

#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <exception>
#include <iostream>
#include <numeric>
#include <omp.h>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

void require(bool condition, const std::string& message) {
    if (!condition) {
        throw std::runtime_error(message);
    }
}

int get_env_thread_limit() {
#ifdef _MSC_VER
    char* buf = nullptr;
    std::size_t len = 0;
    if (_dupenv_s(&buf, &len, "OMP_THREAD_LIMIT") != 0 || buf == nullptr) {
        return 0;
    }
    const int val = std::atoi(buf);
    std::free(buf);
    return val > 0 ? val : 0;
#else
    const char* env_val = std::getenv("OMP_THREAD_LIMIT");
    if (env_val == nullptr) {
        return 0;
    }
    const int val = std::atoi(env_val);
    return val > 0 ? val : 0;
#endif
}

int compute_max_team_bound(int requested_threads) {
    int bound = requested_threads;
#if (defined(_OPENMP) && (_OPENMP >= 200805)) || defined(_OPENMP_LLVM_RUNTIME)
    const int omp_limit = omp_get_thread_limit();
#else
    const int omp_limit = 0;
#endif
    if (omp_limit > 0) {
        bound = std::min(bound, omp_limit);
    }
    const int env_limit = get_env_thread_limit();
    if (env_limit > 0) {
        bound = std::min(bound, env_limit);
    }
    return bound;
}

void check_counts(const std::vector<std::uint8_t>& data,
                  std::size_t bins,
                  const mi4364::Counts& expected) {
    const auto serial = mi4364::histogram_serial(data, bins);
    require(serial == expected, "serial differs from hand-calculated counts");
    require(std::accumulate(serial.begin(), serial.end(), std::uint64_t{0}) ==
                data.size(),
            "serial count total differs from input size");

    for (int threads : {1, 2, 3, 4, 8}) {
        const auto atomic = mi4364::histogram_atomic(data, bins, threads);
        require(atomic == expected,
                "atomic differs from expected counts");
        require(std::accumulate(atomic.begin(), atomic.end(), std::uint64_t{0}) ==
                    data.size(),
                "atomic count total differs from input size");

        const auto local = mi4364::histogram_local(data, bins, threads);
        require(local == expected,
                "local differs from expected counts");
        require(std::accumulate(local.begin(), local.end(), std::uint64_t{0}) ==
                    data.size(),
                "local count total differs from input size");
    }
}

void test_hand_calculated_cases() {
    for (std::size_t bins : {16u, 64u, 256u}) {
        // Dữ liệu rỗng (N = 0)
        check_counts({}, bins, mi4364::Counts(bins, 0));

        // Một phần tử: giá trị biên 0, giữa 128 và biên trên 255
        mi4364::Counts only_zero(bins, 0);
        only_zero[0] = 1;
        check_counts({0}, bins, only_zero);

        mi4364::Counts only_mid(bins, 0);
        only_mid[(std::size_t{128} * bins) / 256u] = 1;
        check_counts({128}, bins, only_mid);

        mi4364::Counts only_max(bins, 0);
        only_max[bins - 1] = 1;
        check_counts({255}, bins, only_max);

        // Toàn bộ phần tử cùng một giá trị (N = 4097 không chia hết cho 2, 3, 4, 8)
        for (std::uint8_t same_val : {std::uint8_t{0}, std::uint8_t{128}, std::uint8_t{255}}) {
            const std::vector<std::uint8_t> all_same(4'097, same_val);
            mi4364::Counts expected_same(bins, 0);
            expected_same[(static_cast<std::size_t>(same_val) * bins) / 256u] = all_same.size();
            check_counts(all_same, bins, expected_same);
        }
    }

    mi4364::Counts expected_16(16, 0);
    expected_16[0] = 2;
    expected_16[1] = 1;
    expected_16[15] = 1;
    check_counts({0, 15, 16, 255}, 16, expected_16);

    mi4364::Counts expected_64(64, 0);
    for (std::size_t bin : {0u, 3u, 4u, 63u}) {
        expected_64[bin] = 1;
    }
    check_counts({0, 15, 16, 255}, 64, expected_64);

    mi4364::Counts expected_256(256, 0);
    for (std::size_t bin : {0u, 15u, 16u, 255u}) {
        expected_256[bin] = 1;
    }
    check_counts({0, 15, 16, 255}, 256, expected_256);
}

void test_loop_partitioning() {
    // Với yêu cầu nhiều luồng, ca N = 2 vẫn phải đếm đủ cả hai phần tử.
    mi4364::Counts expected(16, 0);
    expected[0] = 1;
    expected[15] = 1;
    check_counts({0, 255}, 16, expected);

    // N = 5 không chia hết cho 2, 3, 4, 8. Phần tử cuối phải được đếm vào bin 1.
    expected[0] = 3;
    expected[1] = 1;
    check_counts({0, 1, 15, 255, 16}, 16, expected);

    // Các kích thước nguyên tố/lẻ không chia hết cho số luồng p = 1, 2, 3, 4, 7, 8.
    for (std::size_t n : {std::size_t{7}, std::size_t{13}, std::size_t{1009}}) {
        const auto sample = mi4364::generate_data(n, mi4364::Distribution::Uniform, 12345);
        for (std::size_t bins : {16u, 64u, 256u}) {
            const auto serial = mi4364::histogram_serial(sample, bins);
            require(std::accumulate(serial.begin(), serial.end(), std::uint64_t{0}) == n,
                    "serial total mismatch on non-divisible size");
            for (int threads : {1, 2, 3, 4, 7, 8}) {
                const auto atomic = mi4364::histogram_atomic(sample, bins, threads);
                const auto local = mi4364::histogram_local(sample, bins, threads);
                require(atomic == serial, "atomic differs from serial on non-divisible N");
                require(local == serial, "local differs from serial on non-divisible N");
            }
        }
    }
}

void test_actual_threads_and_limits() {
    constexpr int requested_threads = 8;
    const std::vector<std::uint8_t> data = {0, 85, 86, 170, 171, 255};
    const mi4364::Counts expected = {2, 2, 2};
    const int max_team_size = compute_max_team_bound(requested_threads);

    // Kiểm tra yêu cầu 1 luồng trên cả atomic và local
    int atomic_actual = 0;
    require(mi4364::histogram_atomic(data, 3, 1, atomic_actual) == expected,
            "atomic overload differs from hand-calculated counts");
    require(atomic_actual == 1, "atomic one-thread request must report one thread");

    int local_actual = 0;
    require(mi4364::histogram_local(data, 3, 1, local_actual) == expected,
            "local overload differs from hand-calculated counts");
    require(local_actual == 1, "local one-thread request must report one thread");

    // Kiểm tra yêu cầu 8 luồng (kể cả khi runtime giới hạn như OMP_THREAD_LIMIT=4)
    atomic_actual = 0;
    require(mi4364::histogram_atomic(data, 3, requested_threads, atomic_actual) ==
                expected,
            "atomic overload miscounts with multiple requested threads");
    require(atomic_actual >= 1 && atomic_actual <= max_team_size,
            "atomic reported team size is outside the OpenMP bounds");

    local_actual = 0;
    require(mi4364::histogram_local(data, 3, requested_threads, local_actual) ==
                expected,
            "local overload miscounts with multiple requested threads");
    require(local_actual >= 1 && local_actual <= max_team_size,
            "local reported team size is outside the OpenMP bounds");

    std::cout << "Requested " << requested_threads
              << " threads (bound " << max_team_size
              << "): atomic actual=" << atomic_actual
              << ", local actual=" << local_actual << ".\n";

    // Kiểm tra dữ liệu rỗng vẫn ghi nhận đúng kích thước đội luồng và trả về bộ đếm 0
    atomic_actual = 0;
    require(mi4364::histogram_atomic({}, 3, 1, atomic_actual) ==
                mi4364::Counts(3, 0) &&
                atomic_actual == 1,
            "empty atomic input must report team size 1 and zero counts");

    local_actual = 0;
    require(mi4364::histogram_local({}, 3, 1, local_actual) ==
                mi4364::Counts(3, 0) &&
                local_actual == 1,
            "empty local input must report team size 1 and zero counts");

    atomic_actual = 0;
    local_actual = 0;
    require(mi4364::histogram_atomic({}, 16, requested_threads, atomic_actual) ==
                mi4364::Counts(16, 0) &&
                atomic_actual >= 1 && atomic_actual <= max_team_size,
            "empty atomic input with multiple threads reported invalid team size");
    require(mi4364::histogram_local({}, 16, requested_threads, local_actual) ==
                mi4364::Counts(16, 0) &&
                local_actual >= 1 && local_actual <= max_team_size,
            "empty local input with multiple threads reported invalid team size");
}

void test_generator_and_contention() {
    constexpr std::size_t n = 100'003;
    const auto uniform =
        mi4364::generate_data(n, mi4364::Distribution::Uniform, 2026);
    const auto uniform_again =
        mi4364::generate_data(n, mi4364::Distribution::Uniform, 2026);
    require(uniform == uniform_again, "uniform seed is not reproducible");

    const auto skewed =
        mi4364::generate_data(n, mi4364::Distribution::Skewed, 2026);
    const auto skewed_again =
        mi4364::generate_data(n, mi4364::Distribution::Skewed, 2026);
    require(skewed == skewed_again, "skewed seed is not reproducible");
    require(uniform.size() == n && skewed.size() == n,
            "generator returned a different number of elements");

    require(uniform != mi4364::generate_data(n, mi4364::Distribution::Uniform, 2027),
            "uniform data did not change with a different seed");
    require(skewed != mi4364::generate_data(n, mi4364::Distribution::Skewed, 2027),
            "skewed data did not change with a different seed");

    require(static_cast<std::size_t>(
                std::count(skewed.begin(), skewed.end(), std::uint8_t{0})) >=
                (n * 9) / 10,
            "skewed data does not contain the forced zeros");

    const int max_team_8 = compute_max_team_bound(8);
    for (const auto* data : {&uniform, &skewed}) {
        for (std::size_t bins : {16u, 64u, 256u}) {
            const auto reference = mi4364::histogram_serial(*data, bins);
            require(std::accumulate(reference.begin(), reference.end(), std::uint64_t{0}) == n,
                    "serial total differs from n on generated data");

            for (int threads : {1, 2, 3, 4, 8}) {
                const int bound = (threads == 8) ? max_team_8 : compute_max_team_bound(threads);
                for (int trial = 0; trial < 3; ++trial) {
                    int atomic_actual = 0;
                    int local_actual = 0;
                    const auto atomic =
                        mi4364::histogram_atomic(*data, bins, threads, atomic_actual);
                    const auto local =
                        mi4364::histogram_local(*data, bins, threads, local_actual);

                    require(atomic == reference,
                            "atomic differs from serial on generated data");
                    require(local == reference,
                            "local differs from serial on generated data");
                    require(atomic == local,
                            "atomic and local differ on generated data");
                    require(atomic_actual >= 1 && atomic_actual <= bound,
                            "atomic actual_threads out of bound on generated data");
                    require(local_actual >= 1 && local_actual <= bound,
                            "local actual_threads out of bound on generated data");
                }
            }
        }
    }
}

void test_invalid_arguments() {
    auto expect_invalid = [](auto&& fn, const std::string& msg) {
        bool rejected = false;
        try {
            fn();
        } catch (const std::invalid_argument&) {
            rejected = true;
        }
        require(rejected, msg);
    };

    expect_invalid([] { (void)mi4364::histogram_serial({1}, 0); },
                   "serial accepted zero bins");
    expect_invalid([] { (void)mi4364::histogram_serial({1}, 257); },
                   "serial accepted more than 256 bins");

    expect_invalid([] { (void)mi4364::histogram_atomic({1}, 0, 2); },
                   "atomic accepted zero bins");
    expect_invalid([] { (void)mi4364::histogram_atomic({1}, 257, 2); },
                   "atomic accepted more than 256 bins");
    expect_invalid([] { (void)mi4364::histogram_atomic({1}, 16, 0); },
                   "atomic accepted zero thread count");
    expect_invalid([] { (void)mi4364::histogram_atomic({1}, 16, -2); },
                   "atomic accepted negative thread count");

    expect_invalid([] { (void)mi4364::histogram_local({1}, 0, 2); },
                   "local accepted zero bins");
    expect_invalid([] { (void)mi4364::histogram_local({1}, 257, 2); },
                   "local accepted more than 256 bins");
    expect_invalid([] { (void)mi4364::histogram_local({1}, 16, 0); },
                   "local accepted zero thread count");
    expect_invalid([] { (void)mi4364::histogram_local({1}, 16, -2); },
                   "local accepted negative thread count");
}

}  // namespace

int main() {
    try {
        test_hand_calculated_cases();
        test_loop_partitioning();
        test_actual_threads_and_limits();
        test_generator_and_contention();
        test_invalid_arguments();
        std::cout << "All histogram integration tests passed.\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "Histogram test failed: " << error.what() << '\n';
        return 1;
    }
}
