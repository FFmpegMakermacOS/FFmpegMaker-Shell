# Build the WebP codec as a static library.
cmake_build "$src" "$build" "$@"
run cmake --install "$build"
