# Build JPEG XL using the dependencies selected by the planner.
cmake_build "$src" "$build" "$@"
run cmake --install "$build"
