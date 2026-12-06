# Build the host tool used by our Meson recipes.
cmake_build "$src" "$build" "$@"
run cmake --install "$build"
