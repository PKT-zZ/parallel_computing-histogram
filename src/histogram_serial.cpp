#include "histogram.hpp"

#include <stdexcept>

namespace mi4364 {

Counts histogram_serial(const std::vector<std::uint8_t>& data,
                        std::size_t bins) {
    if (bins == 0 || bins > 256) {
        throw std::invalid_argument("bins must be in 1..256");
    }

    Counts counts(bins, 0);
    for (std::uint8_t value : data) {
        const std::size_t bin = (static_cast<std::size_t>(value) * bins) / 256;
        ++counts[bin];
    }
    return counts;
}

}  // namespace mi4364
