# Keep the old Classic Mac code path out of builds made with modern Apple SDKs.

import difflib

def patch(self, src, key):
    if key in ('zlib', 'cmake'):
        # Recent Apple SDKs define TARGET_OS_MAC for Darwin, not just Classic Mac OS.
        header = src/('Utilities/cmzlib/zutil.h' if key == 'cmake' else 'zutil.h'); original = header.read_text()
        needle = '#if defined(MACOS) || defined(TARGET_OS_MAC)'
        if original.count(needle) != 1: raise RuntimeError('Unexpected zlib source: patch refused')
        updated = original.replace(needle, '#if defined(MACOS) && !defined(__APPLE__)')
        header.write_text(updated)
        import difflib
        patches = self.root/'results/patches'; patches.mkdir(exist_ok=True)
        (patches/(key+'-modern-apple-sdk.patch')).write_text(''.join(difflib.unified_diff(original.splitlines(True),updated.splitlines(True),fromfile='a/'+str(header.relative_to(src)),tofile='b/'+str(header.relative_to(src)))))
