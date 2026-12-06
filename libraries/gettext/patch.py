# Replace hard-coded temporary paths with the RAM TMPDIR used by the build.

import difflib

def patch(self, src, key):
    if key == 'gettext':
        changes=[]
        needle='for ac_dir in . "$TMPDIR" /tmp /var/tmp /usr/tmp "$prefix/lib" "$exec_prefix/lib"; do'
        for file in src.rglob('configure'):
            original=file.read_text()
            if needle not in original:continue
            updated=original.replace(needle,'for ac_dir in . "$TMPDIR" "$prefix/lib" "$exec_prefix/lib"; do')
            updated=updated.replace('mktemp -d /tmp/gtXXXXXX','mktemp -d "${TMPDIR%/}/gtXXXXXX"').replace('tmp=/tmp/gt$$-$RANDOM','tmp="${TMPDIR%/}/gt$$-$RANDOM"')
            file.write_text(updated)
            changes.extend(difflib.unified_diff(original.splitlines(True),updated.splitlines(True),fromfile='a/'+str(file.relative_to(src)),tofile='b/'+str(file.relative_to(src))))
        if not changes:raise RuntimeError('Expected gettext filename probe not found; patch refused')
        (self.root/'results/patches/gettext-ram-filename-probe.patch').write_text(''.join(changes))
