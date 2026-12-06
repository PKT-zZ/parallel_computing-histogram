#include "histogram.hpp"

#include <algorithm>
#include <cstdint>
#include <limits>
#include <new>
#include <omp.h>
#include <stdexcept>
#include <utility>

namespace hist {

namespace {

std::size_t compute_stride(std::size_t num_bins, bool use_padding) noexcept {
    if (!use_padding) {
        return num_bins;
    }
    const std::size_t lines_needed =
        (num_bins + U64_PER_CACHE_LINE - 1) / U64_PER_CACHE_LINE;
    return lines_needed * U64_PER_CACHE_LINE;
}

// Bộ đệm phẳng 1 chiều quản lý vùng nhớ uint64_t theo RAII.
// Khi align_cache_line = true, cấp phát bằng C++17 over-aligned operator new với
// std::align_val_t{CACHE_LINE_BYTES} để bảo đảm cả địa chỉ gốc lẫn từng hàng
// (có bước nhảy bội số 64 byte) đều bắt đầu đúng trên ranh giới cache line 64-byte.
class LocalHistBuffer {
public:
    LocalHistBuffer() noexcept = default;
    ~LocalHistBuffer() { reset(); }

    LocalHistBuffer(const LocalHistBuffer&) = delete;
    LocalHistBuffer& operator=(const LocalHistBuffer&) = delete;

    void allocate_zeroed(std::size_t count, bool align_cache_line) {
        reset();
        if (count == 0) {
            return;
        }
        const std::size_t bytes = count * sizeof(std::uint64_t);
        if (align_cache_line) {
            data_ = static_cast<std::uint64_t*>(
                ::operator new(bytes, std::align_val_t{CACHE_LINE_BYTES}));
            aligned_ = true;
            if ((reinterpret_cast<std::uintptr_t>(data_) % CACHE_LINE_BYTES) != 0) {
                reset();
                throw std::runtime_error("Cache-line aligned allocation failed to align to 64 bytes");
            }
        } else {
            data_ = static_cast<std::uint64_t*>(::operator new(bytes));
            aligned_ = false;
        }
        count_ = count;
        std::fill_n(data_, count_, std::uint64_t{0});
    }

    void reset() noexcept {
        if (data_ != nullptr) {
            if (aligned_) {
                ::operator delete(data_, std::align_val_t{CACHE_LINE_BYTES});
            } else {
                ::operator delete(data_);
            }
            data_ = nullptr;
            count_ = 0;
            aligned_ = false;
        }
    }

    std::uint64_t* data() noexcept { return data_; }
    const std::uint64_t* data() const noexcept { return data_; }
    std::size_t size() const noexcept { return count_; }

private:
    std::uint64_t* data_ = nullptr;
    std::size_t count_ = 0;
    bool aligned_ = false;
};

HistogramResult compute_histogram_local_impl(
    const std::vector<std::uint8_t>& data,
    std::size_t num_bins,
    int requested_threads,
    bool use_padding
) {
    if (num_bins == 0 || num_bins > 256) {
        throw std::invalid_argument("bins must be in 1..256");
    }
    if (requested_threads <= 0) {
        throw std::invalid_argument("requested_threads must be positive");
    }
    if (data.size() > static_cast<std::size_t>(
                          std::numeric_limits<std::int64_t>::max())) {
        throw std::length_error("input is too large for the OpenMP loop index");
    }

    HistogramResult result;
    const double t_start = omp_get_wtime();

    result.bins.assign(num_bins, 0ULL);
    const std::size_t n = data.size();

    if (n == 0) {
        int actual_p = 1;
        #pragma omp parallel num_threads(requested_threads)
        {
            #pragma omp single
            {
                actual_p = omp_get_num_threads();
            }
        }
        result.actual_threads = actual_p;
        result.elapsed_seconds = omp_get_wtime() - t_start;
        return result;
    }

    const std::size_t stride = compute_stride(num_bins, use_padding);
    const std::uint8_t* raw_data = data.data();
    const auto n_signed = static_cast<std::int64_t>(n);

    LocalHistBuffer local_hists;
    int actual_threads = 1;

    #pragma omp parallel num_threads(requested_threads)
    {
        const int tid = omp_get_thread_num();

        // Implicit barrier cuối khối single đảm bảo local_hists đã được cấp phát
        // và khởi tạo bằng 0 hoàn chỉnh trước khi các luồng bắt đầu đếm.
        #pragma omp single
        {
            actual_threads = omp_get_num_threads();
            local_hists.allocate_zeroed(
                static_cast<std::size_t>(actual_threads) * stride,
                use_padding
            );
        }

        std::uint64_t* my_hist =
            local_hists.data() + static_cast<std::size_t>(tid) * stride;

        #pragma omp for schedule(static)
        for (std::int64_t i = 0; i < n_signed; ++i) {
            const std::size_t bin_idx =
                map_value_to_bin(raw_data[static_cast<std::size_t>(i)], num_bins);
            my_hist[bin_idx] += 1ULL;
        }
        // Implicit barrier cuối omp for và cuối omp parallel bảo đảm mọi luồng
        // đã hoàn tất đếm trước khi luồng chính thực hiện bước gộp phía dưới.
    }

    std::uint64_t* final_bins = result.bins.data();
    for (int t = 0; t < actual_threads; ++t) {
        const std::uint64_t* thread_hist =
            local_hists.data() + static_cast<std::size_t>(t) * stride;
        for (std::size_t b = 0; b < num_bins; ++b) {
            final_bins[b] += thread_hist[b];
        }
    }

    const double t_end = omp_get_wtime();
    result.actual_threads = actual_threads;
    result.elapsed_seconds = t_end - t_start;
    return result;
}

}  // namespace

std::size_t estimate_local_memory_bytes(
    int num_threads,
    std::size_t num_bins,
    bool use_padding
) noexcept {
    if (num_threads <= 0 || num_bins == 0) {
        return 0;
    }
    const std::size_t stride = compute_stride(num_bins, use_padding);
    return static_cast<std::size_t>(num_threads) * stride * sizeof(std::uint64_t);
}

bool verify_padded_cache_isolation(int num_threads, std::size_t num_bins) {
    if (num_threads <= 0 || num_bins == 0 || num_bins > 256) {
        throw std::invalid_argument("num_threads must be positive and num_bins in 1..256");
    }

    const std::size_t stride = compute_stride(num_bins, true);
    LocalHistBuffer buf;
    buf.allocate_zeroed(static_cast<std::size_t>(num_threads) * stride, true);

    const auto base_addr = reinterpret_cast<std::uintptr_t>(buf.data());
    if ((base_addr % CACHE_LINE_BYTES) != 0) {
        return false;
    }

    for (int t = 0; t < num_threads; ++t) {
        const auto row_start = reinterpret_cast<std::uintptr_t>(
            buf.data() + static_cast<std::size_t>(t) * stride);
        const auto row_last_byte =
            row_start + num_bins * sizeof(std::uint64_t) - 1;

        if ((row_start % CACHE_LINE_BYTES) != 0) {
            return false;
        }
        if (t + 1 < num_threads) {
            const auto next_row_start = reinterpret_cast<std::uintptr_t>(
                buf.data() + static_cast<std::size_t>(t + 1) * stride);
            if ((row_last_byte / CACHE_LINE_BYTES) >=
                (next_row_start / CACHE_LINE_BYTES)) {
                return false;
            }
        }
    }
    return true;
}

HistogramResult compute_histogram_local(
    const std::vector<std::uint8_t>& data,
    std::size_t num_bins,
    int requested_threads
) {
    return compute_histogram_local_impl(data, num_bins, requested_threads, false);
}

HistogramResult compute_histogram_local_padded(
    const std::vector<std::uint8_t>& data,
    std::size_t num_bins,
    int requested_threads
) {
    return compute_histogram_local_impl(data, num_bins, requested_threads, true);
}

}  // namespace hist

namespace mi4364 {

Counts histogram_local(const std::vector<std::uint8_t>& data,
                       std::size_t bins,
                       int requested_threads) {
    int actual_threads = 0;
    return histogram_local(data, bins, requested_threads, actual_threads);
}

Counts histogram_local(const std::vector<std::uint8_t>& data,
                       std::size_t bins,
                       int requested_threads,
                       int& actual_threads) {
    hist::HistogramResult res =
        hist::compute_histogram_local(data, bins, requested_threads);
    actual_threads = res.actual_threads;
    return std::move(res.bins);
}

}  // namespace mi4364
