# Build the SIMD support library used by JPEG XL.
cmake_build "$src" "$build" "$@"
run cmake --install "$build"
