cmake_minimum_required(VERSION 3.10)
project(gr-wifi-extra VERSION 0.1.0 LANGUAGES CXX)

# O CMake precisa da arquitetura do compilador para encontrar o GNU Radio
# em distribuições multiarch. O bloco propriamente dito é todo em Python.
find_package(Gnuradio "3.10" REQUIRED)

add_subdirectory(python)
add_subdirectory(grc)
