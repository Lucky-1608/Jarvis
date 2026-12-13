cmake_minimum_required(VERSION 3.20)
project(jarvis_desktop LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_library(jarvis_desktop SHARED jarvis_desktop.cpp capture.cpp)
target_compile_definitions(jarvis_desktop PRIVATE UNICODE _UNICODE NOMINMAX)
target_link_libraries(jarvis_desktop PRIVATE
    user32
    gdi32
    ole32
    oleaut32
    uiautomationcore
    advapi32
    dwmapi
    psapi
)
set_target_properties(jarvis_desktop PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_CURRENT_SOURCE_DIR}/bin"
    LIBRARY_OUTPUT_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/bin"
)
