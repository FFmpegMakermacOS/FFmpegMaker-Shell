# Update old compiler checks and recognise the ARM build host when cross-compiling.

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

    if key == 'libtheora' and self.cross:
        # The pinned 2009 config.sub predates the AArch64 build-machine name.
        import difflib
        file = src/'config.sub'; original = file.read_text()
        needle = '| arm-* '
        if original.count(needle) != 1: raise RuntimeError('Unexpected Theora config.sub: patch refused')
        updated = original.replace(needle, '| aarch64-* | arm-* ')
        file.write_text(updated)
        patches = self.root/'results/patches'; patches.mkdir(exist_ok=True)
        (patches/'libtheora-aarch64-build-machine.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),updated.splitlines(True),fromfile='a/config.sub',tofile='b/config.sub')))
