# Build the AV1 reference codec. The planner sets the target CPU in the recipe options.
cmake_build "$src" "$build" "$@"
run cmake --install "$build"
