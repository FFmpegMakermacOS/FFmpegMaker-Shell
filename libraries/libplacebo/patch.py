# Point shader lookups at the RAM prefix and include the FFmpeg version headers explicitly.

import difflib

def patch(self, src, key):
    if key == 'libplacebo':
        dependency = src/'3rdparty/fast_float'
        if dependency.is_dir(): dependency.rmdir()
        dependency.symlink_to(self.source_directory('fast_float'))
        # Meson's static find_library search does not include LDFLAGS -L paths.
        # Restrict the shader compiler lookup to our RAM prefix explicitly.
        import difflib
        file = src/'src/glsl/meson.build'; original = file.read_text()
        updated, count = re.subn(r"(cxx\.find_library\('[^']+',)", r"\1 dirs: get_option('prefix') / 'lib',", original)
        if count != 9: raise RuntimeError('Unexpected libplacebo shader dependency recipe: patch refused')
        file.write_text(updated)
        patches = self.root/'results/patches'; patches.mkdir(exist_ok=True)
        (patches/'libplacebo-static-shader-path.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),updated.splitlines(True),fromfile='a/src/glsl/meson.build',tofile='b/src/glsl/meson.build')))

    if key == 'libplacebo':
        # FFmpeg 8 no longer includes version.h transitively from avformat.h.
        file = src/'src/include/libplacebo/utils/libav.h'; original = file.read_text()
        needle = '#include <libavformat/avformat.h>'
        if original.count(needle) != 1: raise RuntimeError('Unexpected libplacebo libav header')
        updated = original.replace(needle,needle+'\n#include <libavformat/version.h>\n#include <libavcodec/version.h>')
        file.write_text(updated)
        (patches/'libplacebo-ffmpeg-version-headers.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),updated.splitlines(True),fromfile='a/src/include/libplacebo/utils/libav.h',tofile='b/src/include/libplacebo/utils/libav.h')))
