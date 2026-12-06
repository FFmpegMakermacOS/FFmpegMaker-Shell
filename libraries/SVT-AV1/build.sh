# Build the SVT AV1 encoder as a static library for FFmpeg.
cmake_build "$src" "$build" "$@"
run cmake --install "$build"
