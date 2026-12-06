# Include the header that defines size_t rather than relying on another header to do it.

import difflib

def patch(self, src, key):
    if key == 'rubberband':
        # libc++ no longer exposes global size_t through unrelated headers.
        import difflib
        file = src/'src/common/mathmisc.h'; original = file.read_text()
        needle = '#include "sysutils.h"'
        if original.count(needle) != 1: raise RuntimeError('Unexpected Rubber Band header: patch refused')
        updated = original.replace(needle, '#include <stddef.h>\n'+needle)
        file.write_text(updated)
        patches = self.root/'results/patches'; patches.mkdir(exist_ok=True)
        (patches/'rubberband-size-t-header.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),updated.splitlines(True),fromfile='a/src/common/mathmisc.h',tofile='b/src/common/mathmisc.h')))
