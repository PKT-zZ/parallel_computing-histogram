cmake_minimum_required(VERSION 3.16)
project(parallel_computing_histogram LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

find_package(OpenMP REQUIRED COMPONENTS CXX)

add_library(histogram
    src/histogram_serial.cpp
    src/histogram_atomic.cpp
    src/generate_data.cpp
)
target_include_directories(histogram PUBLIC include)
target_link_libraries(histogram PUBLIC OpenMP::OpenMP_CXX)

add_executable(dot_product src/dot_product.cpp)
target_link_libraries(dot_product PRIVATE OpenMP::OpenMP_CXX)

enable_testing()
add_executable(test_histogram tests/test_histogram.cpp)
target_link_libraries(test_histogram PRIVATE histogram)
add_test(NAME histogram_correctness COMMAND test_histogram)

# Tắt main của CLI khi biên dịch cùng main của bộ test tích vô hướng.
add_executable(test_dot tests/test_dot.cpp src/dot_product.cpp)
target_compile_definitions(test_dot PRIVATE DOT_PRODUCT_NO_MAIN)
target_link_libraries(test_dot PRIVATE OpenMP::OpenMP_CXX)
add_test(NAME dot_product_correctness COMMAND test_dot)
