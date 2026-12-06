# Build the SoX resampler library for FFmpeg audio filters.
cmake_build "$src" "$build" "$@"
run cmake --install "$build"
