# Bootstrap our own CMake on RAM. Later recipes use this copy rather than a system install.
run /bin/dash ./bootstrap "--prefix=$prefix" "--parallel=$FFM_JOBS" -- -DCMAKE_USE_OPENSSL=OFF -DBUILD_TESTING=OFF -DCMAKE_Fortran_COMPILER=NOTFOUND
make_install
