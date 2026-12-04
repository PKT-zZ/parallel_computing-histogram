#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

namespace mi4364 {

using Counts = std::vector<std::uint64_t>;

enum class Distribution {
    Uniform,
    Skewed,
};

// bins: 1..256; bin = floor(x * bins / 256). Đầu vào rỗng trả bins số 0.
Counts histogram_serial(const std::vector<std::uint8_t>& data,
                        std::size_t bins);

// requested_threads phải dương.
Counts histogram_atomic(const std::vector<std::uint8_t>& data,
                        std::size_t bins,
                        int requested_threads);

// Skewed: ít nhất floor(0,9*n) số 0; phần còn lại sinh đều, sau đó xáo trộn.
std::vector<std::uint8_t> generate_data(std::size_t n,
                                       Distribution distribution,
                                       std::uint64_t seed);

}  // namespace mi4364
