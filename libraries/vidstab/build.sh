# Build the video stabilisation library with the shared static CMake settings.
cmake_build "$src" "$build" "$@"
run cmake --install "$build"
