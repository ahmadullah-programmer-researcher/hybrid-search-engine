cmake_minimum_required(VERSION 3.16)
project(vector_core VERSION 1.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    add_compile_options(-O3 -Wall -Wextra -Wpedantic)
    include(CheckCXXCompilerFlag)
    check_cxx_compiler_flag("-mavx2" COMPILER_SUPPORTS_AVX2)
    if(COMPILER_SUPPORTS_AVX2)
        add_compile_options(-mavx2 -mfma)
    endif()
endif()

add_library(vectorcore SHARED
    src/vector_core.cpp
)
target_include_directories(vectorcore PUBLIC include)

add_executable(vectorcore_cli
    src/main.cpp
    src/vector_core.cpp
)
target_include_directories(vectorcore_cli PUBLIC include)
