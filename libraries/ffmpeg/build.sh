# Link only the libraries selected in the plan. Autodetection could pull in local installs.

helper static-libs

set -- "--prefix=$prefix" --disable-shared --enable-static --disable-autodetect --enable-gpl "--arch=$FFM_ARCH" --cc=clang --cxx=clang++ --pkg-config-flags=--static --extra-cflags=-fno-stack-check --enable-videotoolbox --enable-audiotoolbox --enable-runtime-cpudetect --disable-doc --disable-debug --disable-stripping

LDFLAGS="$LDFLAGS -lc++"; export LDFLAGS

[ "$FFM_LTO" = 0 ] || set -- "$@" --enable-lto=thin
[ -z "$FFM_EXTRA" ] || set -- "$@" "--extra-version=$FFM_EXTRA"
if [ "$FFM_ARCH" = arm64 ]; then set -- "$@" --enable-neon; else set -- "$@" --cpu=x86-64; fi


if [ "$cross" = 1 ]; then set -- "$@" --enable-cross-compile --target-os=darwin --host-cc=clang; fi


# Library flags and the version 3 opt-in come from the checked plan.
. "$root/ffmpeg-flags.sh"


if [ "$FFM_PLAYER" = 1 ]; then set -- "$@" --enable-ffplay --enable-sdl2; else set -- "$@" --disable-ffplay; fi

if [ "$FFM_PROBE" = 1 ]; then set -- "$@" --enable-ffprobe; else set -- "$@" --disable-ffprobe; fi
run /bin/dash ./configure "$@"


# Check that configure actually enabled the static Vulkan backend and libplacebo filter.

if grep -qx libplacebo "$root/order.txt"; then helper vulkan-check "$src"; fi
make_install
