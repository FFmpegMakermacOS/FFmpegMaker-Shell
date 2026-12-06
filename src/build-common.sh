# The recipes choose library options. These helpers apply the common build settings.

# Library-specific choices live in libraries/.
cmake_build() {
    cm_src=$1; cm_build=$2; shift 2
    if [ "$cross" = 1 ]; then set -- "$@" -DCMAKE_SYSTEM_NAME=Darwin "-DCMAKE_SYSTEM_PROCESSOR=$build_arch"; fi
    run cmake -S "$cm_src" -B "$cm_build" "-DCMAKE_INSTALL_PREFIX=$prefix" -DCMAKE_BUILD_TYPE=Release \
        "-DCMAKE_OSX_ARCHITECTURES=$build_arch" -DCMAKE_OSX_DEPLOYMENT_TARGET=13.0 -DBUILD_SHARED_LIBS=OFF \
        -DENABLE_SHARED=OFF -DENABLE_STATIC=ON -DCMAKE_FIND_FRAMEWORK=LAST '-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/usr/local' \
        -DCMAKE_FIND_USE_PACKAGE_REGISTRY=OFF -DCMAKE_FIND_USE_SYSTEM_PACKAGE_REGISTRY=OFF "$@"
    run cmake --build "$cm_build" --parallel "$FFM_JOBS"
}
make_install() { run "$MAKE" -j "$FFM_JOBS"; run "$MAKE" install; }

# Do not let Meson download fallback dependencies outside the planned source list.
meson_build() {
    if [ "$cross" = 1 ]; then helper meson-cross; set -- "$@" --cross-file "$root/build/meson-cross.ini"; fi
    run "$FFM_PYTHON" -B "$(cat "$root/sources/meson.path")/meson.py" setup "$build" "$src" "--prefix=$prefix" --libdir=lib --default-library=static --buildtype=release --wrap-mode=nodownload "$@"
    run ninja -C "$build" -j "$FFM_JOBS"
    run ninja -C "$build" install
}
# Release archives usually include configure. Generate it only when it is missing.
autotools_build() {
    if [ ! -f configure ]; then run autoreconf -fiv; fi
    set -- "--prefix=$prefix" --disable-shared --enable-static "$@"
    if [ "$cross" = 1 ]; then
        build_host=$host_arch; [ "$build_host" != arm64 ] || build_host=aarch64
        set -- "$@" "--host=$build_arch-apple-darwin" "--build=$build_host-apple-darwin"
    fi
    run /bin/dash ./configure "$@"
    make_install
}
# A retry starts with a fresh build directory for this component.
compile() {
    build=$root/build/$key
    [ ! -e "$build" ] || rm -rf "$build"
    say "  Preparing source patches: $key $version"
    helper patch "$key" "$src"
    cd "$src"
    . "$root/library-builds/$key.sh"
    cd "$root"
}
