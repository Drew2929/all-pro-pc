# apf2k8 - ReXGlue Recompiled Project
#
# SDK boilerplate lives in generated/rexglue.cmake.

cmake_minimum_required(VERSION 3.25)
project(apf2k8 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# The SDK's own preset passes this; a downstream project has to do it itself (SSSE3/AVX2 code in the runtime).
if(NOT MSVC)
    add_compile_options(-march=x86-64-v3)
endif()

include(generated/rexglue.cmake)

# Sources
set(APF2K8_SOURCES
    src/main.cpp
)

if(WIN32)
    add_executable(apf2k8 WIN32 ${APF2K8_SOURCES})
else()
    add_executable(apf2k8 ${APF2K8_SOURCES})
endif()

rexglue_setup_target(apf2k8)

# ImGui headers (compiled into rexruntime; the app only needs the headers)
target_include_directories(apf2k8 PRIVATE "${REXSDK_DIR}/thirdparty/imgui")

# Linker map, so crash addresses (exe+offset) can be turned into guest function names.
if(WIN32)
    target_link_options(apf2k8 PRIVATE "LINKER:/MAP")
endif()
