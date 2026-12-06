#include "histogram.hpp"

#include <algorithm>
#include <cstdint>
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

void check_counts(const std::vector<std::uint8_t>& data,
                  std::size_t bins,
                  const mi4364::Counts& expected) {
    const auto serial = mi4364::histogram_serial(data, bins);
    require(serial == expected, "serial differs from hand-calculated counts");
    require(std::accumulate(serial.begin(), serial.end(), std::uint64_t{0}) ==
                data.size(),
            "serial count total differs from input size");

    for (int threads : {1, 2, 4}) {
        const auto atomic = mi4364::histogram_atomic(data, bins, threads);
        require(atomic == expected,
                "atomic differs from hand-calculated counts");
    }
}

void test_hand_calculated_cases() {
    for (std::size_t bins : {16u, 64u, 256u}) {
        check_counts({}, bins, mi4364::Counts(bins, 0));

        mi4364::Counts only_zero(bins, 0);
        only_zero[0] = 1;
        check_counts({0}, bins, only_zero);

        mi4364::Counts only_max(bins, 0);
        only_max[bins - 1] = 1;
        check_counts({255}, bins, only_max);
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
    // Với yêu cầu 4 luồng, ca N = 2 vẫn phải đếm đủ cả hai phần tử.
    mi4364::Counts expected(16, 0);
    expected[0] = 1;
    expected[15] = 1;
    check_counts({0, 255}, 16, expected);

    // N = 5 không chia hết cho 2 hay 4. Phần tử cuối phải được đếm vào bin 1.
    expected[0] = 3;
    expected[1] = 1;
    check_counts({0, 1, 15, 255, 16}, 16, expected);
}

void test_atomic_actual_threads() {
    constexpr int requested_threads = 8;
    const std::vector<std::uint8_t> data = {0, 85, 86, 170, 171, 255};
    const mi4364::Counts expected = {2, 2, 2};
    int actual_threads = 0;

    require(mi4364::histogram_atomic(data, 3, 1, actual_threads) == expected,
            "atomic overload differs from hand-calculated counts");
    require(actual_threads == 1, "a one-thread request must report one thread");

    actual_threads = 0;
    require(mi4364::histogram_atomic(data, 3, requested_threads, actual_threads) ==
                expected,
            "atomic overload miscounts with multiple requested threads");
    // Đặt OMP_THREAD_LIMIT=2 trước khi chạy test để thử actual khác requested.
    const int max_team_size = std::min(requested_threads, omp_get_thread_limit());
    require(actual_threads >= 1 && actual_threads <= max_team_size,
            "reported team size is outside the OpenMP bounds");
    std::cout << "Atomic requested " << requested_threads
              << " threads, actual " << actual_threads << ".\n";

    actual_threads = 0;
    require(mi4364::histogram_atomic({}, 3, 1, actual_threads) ==
                mi4364::Counts(3, 0) &&
                actual_threads == 1,
            "empty atomic input must report the team size and zero counts");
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

    require(std::count(skewed.begin(), skewed.end(), std::uint8_t{0}) >=
                (n * 9) / 10,
            "skewed data does not contain the forced zeros");

    for (const auto* data : {&uniform, &skewed}) {
        for (std::size_t bins : {16u, 64u, 256u}) {
            const auto reference = mi4364::histogram_serial(*data, bins);
            for (int threads : {1, 2, 3, 4}) {
                for (int trial = 0; trial < 3; ++trial) {
                    require(mi4364::histogram_atomic(*data, bins, threads) ==
                                reference,
                            "atomic differs from serial on generated data");
                }
            }
        }
    }

    // Mọi luồng cùng tăng bin 0: trường hợp dễ bộc lộ lỗi tranh chấp dữ liệu.
    const std::vector<std::uint8_t> all_zero(4'097, 0);
    auto expected = mi4364::Counts(16, 0);
    expected[0] = all_zero.size();
    check_counts(all_zero, 16, expected);
}

void test_invalid_arguments() {
    bool rejected = false;
    try {
        (void)mi4364::histogram_serial({1}, 0);
    } catch (const std::invalid_argument&) {
        rejected = true;
    }
    require(rejected, "serial accepted zero bins");

    rejected = false;
    try {
        (void)mi4364::histogram_atomic({1}, 257, 2);
    } catch (const std::invalid_argument&) {
        rejected = true;
    }
    require(rejected, "atomic accepted more than 256 bins");

    rejected = false;
    try {
        (void)mi4364::histogram_atomic({1}, 16, 0);
    } catch (const std::invalid_argument&) {
        rejected = true;
    }
    require(rejected, "atomic accepted a nonpositive thread count");
}

}  // namespace

int main() {
    try {
        test_hand_calculated_cases();
        test_loop_partitioning();
        test_atomic_actual_threads();
        test_generator_and_contention();
        test_invalid_arguments();
        std::cout << "All histogram tests passed.\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "Histogram test failed: " << error.what() << '\n';
        return 1;
    }
}
