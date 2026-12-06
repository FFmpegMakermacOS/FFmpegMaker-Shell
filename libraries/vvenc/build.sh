# Build the VVC encoder using the portable settings in recipe.json.
cmake_build "$src" "$build" "$@"
run cmake --install "$build"
