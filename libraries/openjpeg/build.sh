# Build the JPEG 2000 codec library for FFmpeg.
cmake_build "$src" "$build" "$@"
run cmake --install "$build"
