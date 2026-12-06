# Keep build tools on the host architecture and libraries on the requested target.
# Cache paths must stay on RAM even when a tool ignores HOME or TMPDIR.

# Shared target/compiler environment. Sourced only from the RAM copy.
export CMAKE_BUILD_PARALLEL_LEVEL="$FFM_JOBS" CMAKE_EXPORT_NO_PACKAGE_REGISTRY=ON PYTHONPYCACHEPREFIX="$root/cache/python"
# Xcode reads CCHROOT before build settings; keep its plugin cache on RAM too.
export CCHROOT="$root/cache/xcode"
export XDG_CACHE_HOME="$root/cache" XDG_CONFIG_HOME="$root/home/config" XDG_DATA_HOME="$root/home/data"
export CLANG_MODULE_CACHE_PATH="$root/cache/clang" SWIFT_MODULECACHE_PATH="$root/cache/swift" MTL_SHADER_CACHE_DIR="$root/cache/metal"
export CCACHE_DIR="$root/cache/ccache" CCACHE_DISABLE=1 GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null ZERO_AR_DATE=1
# Resolve the selected tools without invoking Apple shim cache/install probes.
if [ -d "$DEVELOPER_DIR/Toolchains/XcodeDefault.xctoolchain" ]; then
    toolchain=$DEVELOPER_DIR/Toolchains/XcodeDefault.xctoolchain/usr/bin
    SDKROOT=$DEVELOPER_DIR/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk
else
    toolchain=$DEVELOPER_DIR/usr/bin
    SDKROOT=$DEVELOPER_DIR/SDKs/MacOSX.sdk
fi
CC=$toolchain/clang; CXX=$toolchain/clang++
[ -x "$CC" ] && [ -x "$CXX" ] && [ -d "$SDKROOT" ] || { echo 'Selected developer tools are incomplete' >&2; exit 1; }
MAKE=$DEVELOPER_DIR/usr/bin/make
[ -x "$MAKE" ] || { echo 'Selected developer tools lack make' >&2; exit 1; }
export SDKROOT CC CXX MACOSX_DEPLOYMENT_TARGET=13.0
# dash uses pipes for here-documents, avoiding bash 3.2 unlinked-temp failures.
export CONFIG_SHELL=/bin/dash SHELL=/bin/dash MAKEFLAGS="SHELL=/bin/dash"
PATH="$root/wrappers:$root/tools/bin:$(dirname "$CC"):$(dirname "$FFM_PYTHON"):/usr/bin:/bin:/usr/sbin:/sbin"; export PATH
host_arch=$(uname -m)
select_env() {
    prefix=$root/prefix; build_arch=$FFM_ARCH
    if [ "$group" = 'Build tools' ]; then prefix=$root/tools; build_arch=$host_arch; fi
    cross=0; [ "$build_arch" = "$host_arch" ] || cross=1
    CFLAGS="-O2 -arch $build_arch -isysroot $SDKROOT -I$prefix/include"
    if [ "$FFM_PROFILE" = 1 ] && [ "$group" != 'Build tools' ]; then CFLAGS="$CFLAGS -march=armv8-a"; fi
    # Baseline code must remain runnable on M1 even when built on a newer Mac.
    if [ "$key" = x265 ] && [ "$build_arch" = arm64 ] && [ "$FFM_PROFILE" = 0 ]; then CFLAGS="$CFLAGS -march=armv8-a"; fi
    CXXFLAGS=$CFLAGS; CPPFLAGS="-I$prefix/include"; LDFLAGS="-arch $build_arch -L$prefix/lib"
    if [ "$FFM_PROFILE" = 1 ]; then
        case $key in x265|aom|SVT-AV1) CFLAGS="$CFLAGS -flto=thin"; CXXFLAGS="$CXXFLAGS -flto=thin"; LDFLAGS="$LDFLAGS -flto=thin";; esac
    fi
    PKG_CONFIG_LIBDIR="$prefix/lib/pkgconfig:$prefix/share/pkgconfig"; PKG_CONFIG_PATH=$PKG_CONFIG_LIBDIR
    CMAKE_PREFIX_PATH=$prefix; CC_FOR_BUILD=$CC; CXX_FOR_BUILD=$CXX
    CFLAGS_FOR_BUILD="-arch $host_arch -isysroot $SDKROOT"; CXXFLAGS_FOR_BUILD=$CFLAGS_FOR_BUILD
    export prefix build_arch CFLAGS CXXFLAGS CPPFLAGS LDFLAGS PKG_CONFIG_LIBDIR PKG_CONFIG_PATH CMAKE_PREFIX_PATH CC_FOR_BUILD CXX_FOR_BUILD CFLAGS_FOR_BUILD CXXFLAGS_FOR_BUILD
    unset PYTHONPATH
}
