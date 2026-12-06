#!/usr/bin/env python3
# Run this after editing source files to refresh the launcher and help text.
# The checksums cover the runtime files that will be shipped with the script.

"""Refresh the short launcher, generated help and modular-package checksums.

This is a developer packaging command; users run ffmpeg-maker.sh directly.
No dependencies are downloaded or compiled by this command.
"""
from pathlib import Path
import hashlib,importlib.util
root=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('payload',root/'src/payload.py')
payload=importlib.util.module_from_spec(spec);spec.loader.exec_module(payload)
catalog,_,_=payload.load_data()
spec=importlib.util.spec_from_file_location('helper',root/'src/helper.py')
helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
blocked=helper.version3_blocked(catalog)
help_lines=['  --no-'+x['id'].lower()+'  ('+x['id']+' '+x['version']+')'+(' [requires --enable-version3]' if x['id'] in blocked else '') for x in catalog if x['group']=='Libraries']
help_text=(root/'src/help-template.txt').read_text()
assert help_text.count('@@LIBRARY_HELP@@')==1
(root/'src/help.txt').write_text(help_text.replace('@@LIBRARY_HELP@@','\n'.join(help_lines)))
out=root/'ffmpeg-maker.sh';out.write_text((root/'src/launcher.sh').read_text());out.chmod(0o755)
files=[out]+sorted(p for folder in ('src','libraries') for p in (root/folder).rglob('*') if p.is_file() and p.name != '.DS_Store' and '__pycache__' not in p.parts)
(root/'SHA256SUMS').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(root).as_posix()+'\n' for p in files))
print('Modular package ready:',root)
