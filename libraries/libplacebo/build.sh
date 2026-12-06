# Use the Python dependencies downloaded on RAM to generate libplacebo’s build files.
PYTHONPATH="$(cat "$root/sources/jinja.path")/src:$(cat "$root/sources/markupsafe.path")/src"; export PYTHONPATH
set -- "$@" "-Dvulkan-registry=$prefix/share/vulkan/registry/vk.xml"
meson_build "$@"
