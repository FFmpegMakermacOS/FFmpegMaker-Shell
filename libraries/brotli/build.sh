# Build the compression library needed by JPEG XL.
cmake_build "$src" "$build" "$@"
run cmake --install "$build"
