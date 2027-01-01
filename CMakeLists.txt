cmake_minimum_required(VERSION 3.21)
project(Fullseye VERSION 0.1.0 LANGUAGES C CXX)

set(FULLSEYE_ABI_MAJOR 0)

include(GNUInstallDirs)
include(CMakePackageConfigHelpers)

option(FULLSEYE_BUILD_NATIVE "Build the optional pybind11 C ABI bridge" ON)
option(FULLSEYE_BUILD_TESTS "Build native C/C++ examples and CTest gates" ON)
option(FULLSEYE_BUILD_INTEGRATION_TESTS "Build C SDK tests that need the Fullseye Python runtime" ON)
set(FULLSEYE_TEST_RUNTIME_ROOT "" CACHE PATH
    "Runtime root for C SDK integration tests (empty uses the source checkout)")
option(FULLSEYE_ENABLE_SANITIZERS "Enable AddressSanitizer and UndefinedBehaviorSanitizer" OFF)

# C/C++ public headers and the native bridge contain UTF-8 Japanese comments.
# Tell MSVC explicitly so a byte in a comment cannot corrupt the next token.
# 公開ヘッダと native bridge のコメントは UTF-8 の日本語を含む。MSVC に明示して、
# コメント中の byte が次の token を壊さないようにする。
if(MSVC)
  add_compile_options(/utf-8)
endif()

if(FULLSEYE_BUILD_NATIVE)
  find_package(Python 3.11 EXACT COMPONENTS Interpreter Development.Embed REQUIRED)
  find_package(pybind11 2.13.6 CONFIG REQUIRED)

  add_library(fullseye_c_api SHARED native/fullseye_c_api.cpp)
  add_library(Fullseye::C ALIAS fullseye_c_api)
  target_compile_features(fullseye_c_api PRIVATE cxx_std_17)
  # Use CPython's PyGILState API for foreign C threads.  pybind11's custom TLS
  # thread-state cache is unnecessary here and is not ABI-safe across every
  # Windows CRT/toolchain combination used by SDK consumers.
  # 外部 C スレッドでは CPython 標準の PyGILState API を使う。
  target_compile_definitions(fullseye_c_api PRIVATE FULLSEYE_BUILD PYBIND11_SIMPLE_GIL_MANAGEMENT)
  target_include_directories(fullseye_c_api
    PUBLIC
      $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}>
      $<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}/fullseye>)
  target_link_libraries(fullseye_c_api PRIVATE pybind11::embed)
  if(MSVC)
    # C ABI errors include Japanese remediation alongside English. / C ABI の
    # エラーには英語と日本語の修復手順を載せる。
    target_compile_options(fullseye_c_api PRIVATE /utf-8)
  endif()
  if(MINGW)
    # The SDK DLL must not depend on a compiler installation being on PATH.
    # SDK DLL はコンパイラー導入先の PATH に依存させない。
    target_link_options(fullseye_c_api PRIVATE -static-libgcc -static-libstdc++)
    get_filename_component(_fullseye_mingw_bin "${CMAKE_CXX_COMPILER}" DIRECTORY)
    get_filename_component(_fullseye_mingw_root "${_fullseye_mingw_bin}" DIRECTORY)
    file(GLOB _fullseye_winpthread "${_fullseye_mingw_root}/*/lib/libwinpthread.a")
    if(_fullseye_winpthread)
      target_link_libraries(fullseye_c_api PRIVATE "${_fullseye_winpthread}")
    endif()
    # GCC may still emit a libwinpthread DLL dependency for condition variables.
    # Put that runtime beside the SDK DLL and install it with the SDK so loading
    # never relies on a compiler directory being on PATH.
    # condition_variable の DLL 依存も SDK DLL と同じ場所へ配置する。
    set(_fullseye_winpthread_dll "${_fullseye_mingw_root}/bin/libwinpthread-1.dll")
    if(EXISTS "${_fullseye_winpthread_dll}")
      add_custom_command(TARGET fullseye_c_api POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "${_fullseye_winpthread_dll}" "$<TARGET_FILE_DIR:fullseye_c_api>")
      install(FILES "${_fullseye_winpthread_dll}" DESTINATION ${CMAKE_INSTALL_BINDIR})
    endif()
  endif()
  set_target_properties(fullseye_c_api PROPERTIES
    CXX_VISIBILITY_PRESET hidden
    VISIBILITY_INLINES_HIDDEN YES
    EXPORT_NAME C)
  if(WIN32)
    set_target_properties(fullseye_c_api PROPERTIES OUTPUT_NAME "fullseye-${FULLSEYE_ABI_MAJOR}")
  else()
    set_target_properties(fullseye_c_api PROPERTIES OUTPUT_NAME fullseye
                                                   VERSION ${PROJECT_VERSION}
                                                   SOVERSION ${FULLSEYE_ABI_MAJOR})
  endif()

  if(FULLSEYE_ENABLE_SANITIZERS AND CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(fullseye_c_api PRIVATE -fsanitize=address,undefined -fno-omit-frame-pointer)
    target_link_options(fullseye_c_api PRIVATE -fsanitize=address,undefined)
  endif()

  add_library(fullseye_cxx INTERFACE)
  add_library(Fullseye::CXX ALIAS fullseye_cxx)
  target_compile_features(fullseye_cxx INTERFACE cxx_std_17)
  target_link_libraries(fullseye_cxx INTERFACE Fullseye::C)
  target_include_directories(fullseye_cxx
    INTERFACE
      $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}>
      $<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}/fullseye>)
  set_target_properties(fullseye_cxx PROPERTIES EXPORT_NAME CXX)

  install(TARGETS fullseye_c_api fullseye_cxx EXPORT FullseyeTargets
          RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
          LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
          ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR})
  install(FILES fullseye.h fullseye.hpp fullseye_opencv.hpp fullseye_abi.h
          DESTINATION ${CMAKE_INSTALL_INCLUDEDIR}/fullseye)
  install(EXPORT FullseyeTargets NAMESPACE Fullseye::
          DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/Fullseye)

  configure_package_config_file(
    cmake/FullseyeConfig.cmake.in
    ${CMAKE_CURRENT_BINARY_DIR}/FullseyeConfig.cmake
    INSTALL_DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/Fullseye)
  write_basic_package_version_file(
    ${CMAKE_CURRENT_BINARY_DIR}/FullseyeConfigVersion.cmake
    VERSION ${PROJECT_VERSION}
    COMPATIBILITY SameMajorVersion)
  install(FILES
    ${CMAKE_CURRENT_BINARY_DIR}/FullseyeConfig.cmake
    ${CMAKE_CURRENT_BINARY_DIR}/FullseyeConfigVersion.cmake
    DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/Fullseye)

  if(FULLSEYE_BUILD_TESTS)
    target_compile_definitions(fullseye_c_api PRIVATE FULLSEYE_C_API_TESTING=1)
    enable_testing()
    add_executable(fullseye_c_runtime_initialization_failure
                   examples/c_runtime_initialization_failure.c)
    set_property(TARGET fullseye_c_runtime_initialization_failure PROPERTY C_STANDARD 11)
    target_link_libraries(fullseye_c_runtime_initialization_failure PRIVATE Fullseye::C)
    add_executable(fullseye_c_runtime_path_limits tests/c_runtime_path_limits.c)
    set_property(TARGET fullseye_c_runtime_path_limits PROPERTY C_STANDARD 11)
    target_link_libraries(fullseye_c_runtime_path_limits PRIVATE Fullseye::C)
    add_executable(fullseye_c_missing_runtime_root tests/c_missing_runtime_root.c)
    set_property(TARGET fullseye_c_missing_runtime_root PROPERTY C_STANDARD 11)
    target_link_libraries(fullseye_c_missing_runtime_root PRIVATE Fullseye::C)
    add_executable(fullseye_c_runtime_diagnose tests/c_runtime_diagnose.c)
    set_property(TARGET fullseye_c_runtime_diagnose PROPERTY C_STANDARD 11)
    target_link_libraries(fullseye_c_runtime_diagnose PRIVATE Fullseye::C)
    add_executable(fullseye_cpp_header_safety tests/cpp_header_safety.cpp)
    target_compile_features(fullseye_cpp_header_safety PRIVATE cxx_std_20)
    target_link_libraries(fullseye_cpp_header_safety PRIVATE Fullseye::CXX)

    add_test(NAME fullseye_c_runtime_initialization_failure
             COMMAND fullseye_c_runtime_initialization_failure)
    add_test(NAME fullseye_c_runtime_path_limits
             COMMAND fullseye_c_runtime_path_limits)
    add_test(NAME fullseye_c_missing_runtime_root
             COMMAND fullseye_c_missing_runtime_root
                     ${CMAKE_CURRENT_BINARY_DIR}/fullseye-runtime-root-does-not-exist)
    add_test(NAME fullseye_c_runtime_diagnose
             COMMAND fullseye_c_runtime_diagnose)
    add_test(NAME fullseye_cpp_header_safety
             COMMAND fullseye_cpp_header_safety)
    set_tests_properties(
      fullseye_c_runtime_initialization_failure
      fullseye_c_runtime_path_limits
      fullseye_c_missing_runtime_root
      fullseye_c_runtime_diagnose
      fullseye_cpp_header_safety
      PROPERTIES LABELS sdk-core)

    if(FULLSEYE_BUILD_INTEGRATION_TESTS)
      find_package(Threads REQUIRED)
      set(_fullseye_test_runtime_root "${FULLSEYE_TEST_RUNTIME_ROOT}")
      if(_fullseye_test_runtime_root STREQUAL "")
        set(_fullseye_test_runtime_root "${CMAKE_CURRENT_SOURCE_DIR}")
      endif()
      message(STATUS "C SDK integration test runtime root: ${_fullseye_test_runtime_root}")

      add_executable(fullseye_c_example examples/c_api.c)
      set_property(TARGET fullseye_c_example PROPERTY C_STANDARD 11)
      target_link_libraries(fullseye_c_example PRIVATE Fullseye::C)
      add_executable(fullseye_cpp_example examples/cpp_api.cpp)
      target_link_libraries(fullseye_cpp_example PRIVATE Fullseye::CXX)
      add_executable(fullseye_c_threads examples/c_threads.c)
      set_property(TARGET fullseye_c_threads PROPERTY C_STANDARD 11)
      target_link_libraries(fullseye_c_threads PRIVATE Fullseye::C Threads::Threads)
      add_executable(fullseye_c_handle_safety examples/c_handle_safety.c)
      set_property(TARGET fullseye_c_handle_safety PROPERTY C_STANDARD 11)
      target_link_libraries(fullseye_c_handle_safety PRIVATE Fullseye::C Threads::Threads)
      add_executable(fullseye_c_abi_0_1_consumer tests/c_abi_0_1_consumer.c)
      set_property(TARGET fullseye_c_abi_0_1_consumer PROPERTY C_STANDARD 11)
      target_link_libraries(fullseye_c_abi_0_1_consumer PRIVATE Fullseye::C)
      add_executable(fullseye_cpp_abi_0_1_consumer tests/cpp_abi_0_1_consumer.cpp)
      target_link_libraries(fullseye_cpp_abi_0_1_consumer PRIVATE Fullseye::CXX)
      add_executable(fullseye_c_runtime_configuration examples/c_runtime_configuration.c)
      set_property(TARGET fullseye_c_runtime_configuration PROPERTY C_STANDARD 11)
      target_link_libraries(fullseye_c_runtime_configuration PRIVATE Fullseye::C)
      add_executable(fullseye_c_text_span_limits tests/c_text_span_limits.c)
      set_property(TARGET fullseye_c_text_span_limits PROPERTY C_STANDARD 11)
      target_link_libraries(fullseye_c_text_span_limits PRIVATE Fullseye::C)
      add_executable(fullseye_cpp_pipeline_input_lifetime tests/cpp_pipeline_input_lifetime.cpp)
      target_compile_features(fullseye_cpp_pipeline_input_lifetime PRIVATE cxx_std_17)
      target_link_libraries(fullseye_cpp_pipeline_input_lifetime PRIVATE Fullseye::CXX)

      add_test(NAME fullseye_c_lifecycle
               COMMAND fullseye_c_example "${_fullseye_test_runtime_root}")
      add_test(NAME fullseye_cpp_lifecycle
               COMMAND fullseye_cpp_example "${_fullseye_test_runtime_root}")
      add_test(NAME fullseye_c_thread_errors
               COMMAND fullseye_c_threads "${_fullseye_test_runtime_root}")
      add_test(NAME fullseye_c_handle_safety
               COMMAND fullseye_c_handle_safety "${_fullseye_test_runtime_root}")
      add_test(NAME fullseye_c_abi_0_1_consumer
               COMMAND fullseye_c_abi_0_1_consumer "${_fullseye_test_runtime_root}")
      add_test(NAME fullseye_cpp_abi_0_1_consumer
               COMMAND fullseye_cpp_abi_0_1_consumer "${_fullseye_test_runtime_root}")
      add_test(NAME fullseye_c_runtime_configuration
               COMMAND fullseye_c_runtime_configuration "${_fullseye_test_runtime_root}")
      add_test(NAME fullseye_c_text_span_limits
               COMMAND fullseye_c_text_span_limits "${_fullseye_test_runtime_root}")
      add_test(NAME fullseye_cpp_pipeline_input_lifetime
               COMMAND fullseye_cpp_pipeline_input_lifetime "${_fullseye_test_runtime_root}")
      set_tests_properties(
        fullseye_c_lifecycle
        fullseye_cpp_lifecycle
        fullseye_c_thread_errors
        fullseye_c_handle_safety
        fullseye_c_abi_0_1_consumer
        fullseye_cpp_abi_0_1_consumer
        fullseye_c_runtime_configuration
        fullseye_c_text_span_limits
        fullseye_cpp_pipeline_input_lifetime
        PROPERTIES LABELS sdk-integration)
    else()
      message(STATUS "C SDK integration tests disabled; registering 5 sdk-core tests only")
    endif()
  endif()
endif()
