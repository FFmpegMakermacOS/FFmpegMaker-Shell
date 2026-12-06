# Use zlib’s own configure script. It does not take the usual Autotools options.
run /bin/dash ./configure "--prefix=$prefix" --static
make_install
