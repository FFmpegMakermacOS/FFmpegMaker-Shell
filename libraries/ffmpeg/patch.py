# Skip the strip probe when stripping is disabled so configure does not touch /tmp.
# Refuse an unfamiliar configure script rather than silently skipping this RAM-safety fix.



import difflib


def patch(self, src, key):
    if key == 'ffmpeg':
        # configure otherwise probes Apple's strip even when stripping is
        # disabled. That tool uses hard-coded /tmp scratch files on macOS.
        import difflib
        file=src/'configure';original=file.read_text()
        needle='\ncheck_stripflags -x\n'
        if original.count(needle)!=1:raise RuntimeError('Unexpected FFmpeg strip probe; patch refused')
        updated=original.replace(needle,'\nenabled stripping && check_stripflags -x\n')
        file.write_text(updated)
        (self.root/'results/patches/ffmpeg-disabled-strip-probe.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),updated.splitlines(True),fromfile='a/configure',tofile='b/configure')))
