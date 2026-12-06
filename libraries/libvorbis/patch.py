# Remove an old Apple linker flag that current toolchains no longer accept.

import difflib

def patch(self, src, key):
    if key in ('libvorbis', 'libtheora'):
        import difflib
        changes = []
        for name in ['configure', 'configure.ac']:
            file = src/name
            if not file.exists(): continue
            original = file.read_text()
            updated = original.replace('-force_cpusubtype_ALL', '')
            if updated != original:
                file.write_text(updated)
                changes.extend(difflib.unified_diff(original.splitlines(True),updated.splitlines(True),fromfile='a/'+name,tofile='b/'+name))
        if changes:
            patches = self.root/'results/patches'; patches.mkdir(exist_ok=True)
            (patches/(key+'-modern-linker.patch')).write_text(''.join(changes))
