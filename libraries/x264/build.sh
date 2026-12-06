# Build only the static codec library. FFmpeg provides the command-line interface.
set -- "--prefix=$prefix" --disable-shared --enable-static "$@" --enable-pic --disable-cli
# Apple’s strip uses scratch paths outside RAM. Leave the library unstripped.
export STRIP=
if [ "$cross" = 1 ]; then set -- "$@" "--host=$build_arch-apple-darwin"; fi
run /bin/dash ./configure "$@"
make_install
unset STRIP
