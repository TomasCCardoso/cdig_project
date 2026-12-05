cmake_minimum_required(VERSION 3.8)
project(gr-wifi-extra VERSION 0.1.0 LANGUAGES NONE)

# Só há Python: não há C++ para compilar, mas o CMake é o que o GNU Radio usa
# para instalar o pacote e a definição do bloco no sítio certo.
find_package(Gnuradio "3.10" REQUIRED)

add_subdirectory(python)
add_subdirectory(grc)
