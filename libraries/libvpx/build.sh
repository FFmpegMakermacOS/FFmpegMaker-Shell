# Use the compiler driver for linking so it keeps the selected SDK and target settings.
LD=$CC; export LD
run /bin/dash ./configure "--prefix=$prefix" "--target=$FFM_ARCH-darwin20-gcc" --enable-vp9-highbitdepth --disable-examples --disable-docs --disable-unit-tests --enable-pic --disable-shared --enable-static
make_install
unset LD
