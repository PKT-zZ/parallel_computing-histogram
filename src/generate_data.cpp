#include "histogram.hpp"

#include <algorithm>
#include <random>
#include <stdexcept>

namespace mi4364 {

std::vector<std::uint8_t> generate_data(std::size_t n,
                                       Distribution distribution,
                                       std::uint64_t seed) {
    std::mt19937_64 engine(seed);
    std::uniform_int_distribution<int> byte_value(0, 255);
    std::vector<std::uint8_t> data(n);

    switch (distribution) {
        case Distribution::Uniform:
            for (auto& value : data) {
                value = static_cast<std::uint8_t>(byte_value(engine));
            }
            break;

        case Distribution::Skewed: {
            // Tính floor(0,9*n) theo thương và dư để tránh tràn khi n rất lớn.
            const std::size_t forced_zero_count =
                (n / 10) * 9 + ((n % 10) * 9) / 10;
            for (std::size_t i = forced_zero_count; i < n; ++i) {
                data[i] = static_cast<std::uint8_t>(byte_value(engine));
            }
            std::shuffle(data.begin(), data.end(), engine);
            break;
        }

        default:
            throw std::invalid_argument("unknown distribution");
    }
    return data;
}

}  // namespace mi4364
