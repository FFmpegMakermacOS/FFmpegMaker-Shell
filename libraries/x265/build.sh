# Build each bit depth separately then combine them into one static library.
x265_part() {
    x_bits=$1
    set -- -DENABLE_CLI=OFF -DNATIVE_BUILD=OFF "-DENABLE_ASSEMBLY=$([ "$FFM_ASSEMBLY" = 1 ] && echo ON || echo OFF)"
    if [ "$build_arch" = arm64 ]; then set -- "$@" -DAARCH64_RUNTIME_CPU_DETECT=ON; fi
    if [ "$FFM_PROFILE" = 1 ]; then set -- "$@" -DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON; fi
    if [ "$x_bits" = 8 ]; then
        set -- "$@" -DLINKED_10BIT=ON -DLINKED_12BIT=ON '-DEXTRA_LIB=x265_main10.a;x265_main12.a' "-DEXTRA_LINK_FLAGS=-L$build/8"
    else
        set -- "$@" -DHIGH_BIT_DEPTH=ON -DEXPORT_C_API=OFF "-DMAIN12=$([ "$x_bits" = 12 ] && echo ON || echo OFF)"
    fi
    cmake_build "$src/source" "$build/$x_bits" "$@"
}
# The 8-bit build links the other two bit depths so they must be ready first.
x265_part 12; x265_part 10; mkdir -p "$build/8"
cp "$build/12/libx265.a" "$build/8/libx265_main12.a"; cp "$build/10/libx265.a" "$build/8/libx265_main10.a"
x265_part 8; mv "$build/8/libx265.a" "$build/8/libx265_main.a"
# Use Apple’s archive tool to combine the three static libraries.
run "$toolchain/libtool" -static -o "$build/8/libx265.a" "$build/8/libx265_main.a" "$build/8/libx265_main10.a" "$build/8/libx265_main12.a"
run cmake --install "$build/8" 
