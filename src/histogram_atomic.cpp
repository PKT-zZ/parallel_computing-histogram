#include "histogram.hpp"

#include <limits>
#include <stdexcept>

namespace mi4364 {

Counts histogram_atomic(const std::vector<std::uint8_t>& data,
                        std::size_t bins,
                        int requested_threads) {
    if (bins == 0 || bins > 256) {
        throw std::invalid_argument("bins must be in 1..256");
    }
    if (requested_threads <= 0) {
        throw std::invalid_argument("requested_threads must be positive");
    }
    // Chỉ số vòng lặp OpenMP dùng int64_t; từ chối dữ liệu vượt giới hạn này.
    if (data.size() > static_cast<std::size_t>(
                          std::numeric_limits<std::int64_t>::max())) {
        throw std::length_error("input is too large for the OpenMP loop index");
    }

    Counts counts(bins, 0);
    const auto n = static_cast<std::int64_t>(data.size());

#pragma omp parallel for schedule(static) num_threads(requested_threads)
    for (std::int64_t i = 0; i < n; ++i) {
        const std::size_t bin =
            (static_cast<std::size_t>(data[static_cast<std::size_t>(i)]) * bins) /
            256;
        // Nhiều giá trị có thể rơi vào cùng bin: atomic tránh mất lần tăng.
#pragma omp atomic
        counts[bin] += 1;
    }
    return counts;
}

}  // namespace mi4364
