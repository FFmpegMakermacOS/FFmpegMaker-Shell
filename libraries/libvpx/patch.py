# Reuse the selected SDK instead of letting upstream probe through Apple’s tool shims.

import difflib

def patch(self, src, key):
    if key == 'libvpx':
        file=src/'build/make/configure.sh';original=file.read_text()
        needle='show_darwin_sdk_path() {\n'
        if original.count(needle)!=1:raise RuntimeError('Unexpected libvpx SDK lookup; patch refused')
        updated=original.replace(needle,needle+'  if [ "$1" = macosx ]; then\n    [ -d "$SDKROOT" ] || die "Selected macOS SDK is missing"\n    printf "%s\\n" "$SDKROOT"\n    return 0\n  fi\n')
        file.write_text(updated)
        (self.root/'results/patches/libvpx-selected-sdk.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),updated.splitlines(True),fromfile='a/build/make/configure.sh',tofile='b/build/make/configure.sh')))
