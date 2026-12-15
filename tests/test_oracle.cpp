#include "histogram.hpp"
#include <cstdint>
#include <iostream>
#include <numeric>
#include <stdexcept>
#include <string>
#include <vector>

using Bytes = std::vector<std::uint8_t>;
void generate_dot_vectors(std::size_t, std::uint32_t, Bytes&, Bytes&);
std::uint64_t dot_serial(const Bytes&, const Bytes&);
std::uint64_t dot_omp(const Bytes&, const Bytes&, int, int&);

void check_hist(const Bytes& data, unsigned bins, int p) {
    // Count byte frequencies first. Bin b starts at ceil(256*b/B).
    std::uint64_t freq[256]{};
    for (auto x : data) ++freq[x];
    mi4364::Counts ref(bins, 0);
    for (unsigned b = 0; b < bins; ++b) {
        const unsigned lo = (256*b + bins-1)/bins;
        const unsigned hi = (256*(b+1) + bins-1)/bins;
        ref[b] = std::accumulate(freq+lo, freq+hi, std::uint64_t{0});
    }
    auto verify = [&](const mi4364::Counts& result, const char* name) {
        if (result != ref) throw std::runtime_error(std::string(name) +
            " N=" + std::to_string(data.size()) + " B=" + std::to_string(bins));
    };
    verify(mi4364::histogram_serial(data,bins),"serial");
    verify(mi4364::histogram_atomic(data,bins,p),"atomic");
    verify(mi4364::histogram_local(data,bins,p),"local");
    verify(hist::compute_histogram_local_padded(data,bins,p).bins,"padded");
    if (data.size() >= 1000000)
        std::cout << "N=" << data.size() << " B=" << bins << " bin0=" << ref[0] << std::endl;
}

int main(int argc, char** argv) {
    // Unequal frequencies expose swapped bins even when the total is correct.
    Bytes data;
    for (unsigned x=0; x<256; ++x) data.insert(data.end(), x+1, static_cast<std::uint8_t>(x));
    for (unsigned b=1; b<=256; ++b) check_hist(data,b,3);
    std::cout << "All 256 bin counts passed" << std::endl;
    if (argc != 2 || std::string(argv[1]) != "--full") return 0;
    for (auto n : {1000000u,10000000u,100000000u}) {
        for (auto dist : {mi4364::Distribution::Uniform, mi4364::Distribution::Skewed}) {
            auto input = mi4364::generate_data(n,dist,42);
            for (auto bins : {16u,64u,256u})
                if (n==100000000 || bins==256) check_hist(input,bins,6);
        }
        Bytes a,b;
        generate_dot_vectors(n,42,a,b);
        auto ref = std::inner_product(a.begin(),a.end(),b.begin(),std::uint64_t{0});
        if (dot_serial(a,b)!=ref) throw std::runtime_error("serial dot");
        for (int p : {1,2,6}) {
            int actual=0;
            if (dot_omp(a,b,p,actual)!=ref || actual!=p) throw std::runtime_error("omp dot");
        }
        std::cout << "N=" << n << " dot=" << ref << std::endl;
    }
}
