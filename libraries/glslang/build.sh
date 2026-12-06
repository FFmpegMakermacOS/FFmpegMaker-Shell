# Build the shader compiler that libplacebo uses with Vulkan.
cmake_build "$src" "$build" "$@"
run cmake --install "$build"
