# Build the compression library used by FFmpeg’s Snappy support.
cmake_build "$src" "$build" "$@"
run cmake --install "$build"
