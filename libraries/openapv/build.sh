# Build the APV codec version pinned in recipe.json.
cmake_build "$src" "$build" "$@"
run cmake --install "$build"
