# Rename a private symbol so libbluray and FFmpeg can share a static executable.

import difflib

def patch(self, src, key):
    if key == 'libbluray':
        # Its private dec_init symbol collides with FFmpeg's CLI in a static link.
        import difflib
        changes = []
        for name in ['src/libbluray/disc/dec.h','src/libbluray/disc/dec.c','src/libbluray/disc/disc.c']:
            file = src/name; original = file.read_text()
            updated, count = re.subn(r'\bdec_init\b', 'ffmpegmaker_bluray_dec_init', original)
            if count != 1: raise RuntimeError('Unexpected libbluray source: patch refused')
            file.write_text(updated)
            changes.extend(difflib.unified_diff(original.splitlines(True),updated.splitlines(True),fromfile='a/'+name,tofile='b/'+name))
        patches = self.root/'results/patches'; patches.mkdir(exist_ok=True)
        (patches/'libbluray-static-symbol.patch').write_text(''.join(changes))
