# Build a host copy of pkg-config so dependency lookup does not rely on Homebrew.
LDFLAGS="$LDFLAGS -framework Foundation -framework Cocoa"; CFLAGS="$CFLAGS -Wno-int-conversion"; export LDFLAGS CFLAGS
autotools_build "$@"
