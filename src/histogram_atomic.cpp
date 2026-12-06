#include "histogram.hpp"

#include <limits>
#include <omp.h>
#include <stdexcept>

namespace mi4364 {

Counts histogram_atomic(const std::vector<std::uint8_t>& data,
                        std::size_t bins,
                        int requested_threads) {
    int actual_threads = 0;
    return histogram_atomic(data, bins, requested_threads, actual_threads);
}

Counts histogram_atomic(const std::vector<std::uint8_t>& data,
                        std::size_t bins,
                        int requested_threads,
                        int& actual_threads) {
    if (bins == 0 || bins > 256) {
        throw std::invalid_argument("bins must be in 1..256");
    }
    if (requested_threads <= 0) {
        throw std::invalid_argument("requested_threads must be positive");
    }
    // Vòng lặp OpenMP dùng chỉ số có dấu. Kiểm tra trước khi ép kiểu.
    if (data.size() > static_cast<std::size_t>(
                          std::numeric_limits<std::int64_t>::max())) {
        throw std::length_error("input is too large for the OpenMP loop index");
    }

    Counts counts(bins, 0);
    const auto n = static_cast<std::int64_t>(data.size());
    int team_size = 0;

#pragma omp parallel num_threads(requested_threads)
    {
        // Chỉ một luồng ghi kích thước đội. Hàm đọc giá trị sau khi cả đội kết thúc.
#pragma omp single nowait
        {
            team_size = omp_get_num_threads();
        }

#pragma omp for schedule(static) nowait
        for (std::int64_t i = 0; i < n; ++i) {
            const std::size_t bin =
                (static_cast<std::size_t>(data[static_cast<std::size_t>(i)]) * bins) /
                256;
            // Nhiều luồng có thể cùng tăng một bin. Atomic tránh mất lần tăng.
#pragma omp atomic update
            counts[bin] += 1;
        }
    }
    actual_threads = team_size;
    return counts;
}

}  // namespace mi4364
