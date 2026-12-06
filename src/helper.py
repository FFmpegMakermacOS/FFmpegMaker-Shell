# Handle planning and filesystem checks here. The shell recipes run the actual builds.
# Treat an unexpected path or missing safety check as a reason to stop.

import stat, fcntl
import sys, os, re, json, pathlib, hashlib, tarfile, plistlib, subprocess, ctypes, shlex, shutil, zipfile, time
P = pathlib.Path

def extra_version_flags(value):
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError('Extra version must be a single line without control characters')
    return ['--extra-version=' + value] if value else []

# Visit dependencies first so a library never builds before the tools it needs.
def plan(catalog, selected, player, architecture="arm64"):
    if architecture not in ("arm64", "x86_64"): raise ValueError("Unsupported architecture")
    byid = {x['id']: x for x in catalog}
    wanted = set(selected) | {'ffmpeg', 'pkg-config'}
    if player: wanted.add('SDL2')
    if architecture == 'x86_64': wanted.add('nasm')
    unknown = wanted - byid.keys()
    if unknown: raise ValueError('Unknown libraries: ' + ', '.join(sorted(unknown)))
    ordered, visiting, done = [], set(), set()
    def visit(key):
        if key in done: return
        if key in visiting: raise ValueError('Dependency cycle: ' + key)
        visiting.add(key)
        for dep in byid[key]['deps']: visit(dep)
        visiting.remove(key); done.add(key); ordered.append(byid[key])
    for item in catalog:
        if item['id'] in wanted and item['id'] != 'ffmpeg': visit(item['id'])
    visit('ffmpeg')
    return ordered

def version3_blocked(catalog):
    # Only linked components affect the output license. Build tools are exempt.
    linked = [x for x in catalog if x['group'] != 'Build tools']
    blocked = {x['id'] for x in linked if x.get('requires_version3')}
    while True:
        expanded = blocked | {x['id'] for x in linked if set(x['deps']) & blocked}
        if expanded == blocked: return blocked
        blocked = expanded

# Check the downloaded FFmpeg rules too. Recipe metadata may lag behind a new release.
def version3_flags(configure, items):
    reasons = version3_requirements(configure, items)
    if os.environ.get('FFM_VERSION3', '0') == '1':
        return ['--enable-version3']
    if reasons:
        raise ValueError('Selected FFmpeg sources require GPLv3 compatibility for: ' +
                         ', '.join(reasons) + '. Stopped before dependency compilation; '
                         'start a new build with --enable-version3 or exclude these libraries.')
    return []

def version3_requirements(configure, items):
    # Follow the selected FFmpeg release's own dependency classification.
    required = set()
    for name in ['EXTERNAL_LIBRARY_VERSION3_LIST', 'EXTERNAL_LIBRARY_GPLV3_LIST']:
        match = re.search(r'^' + name + r'="([^\"]*)"', configure, re.MULTILINE)
        if match is None:
            raise RuntimeError('Cannot determine FFmpeg version3 requirements: missing ' + name)
        required.update(match.group(1).split())
    selected = sorted({feature_switch(configure, x['flag']) for x in items if x.get('flag')} & required)
    # FFmpeg cannot infer licenses of statically linked backend dependencies.
    selected.extend(x['id'] + ': ' + x['requires_version3'] for x in items
                    if x.get('requires_version3') and x['group'] != 'Build tools')
    return selected

def feature_switch(configure, flag):
    # FFmpeg 9 calls this option libfontconfig. Older releases use fontconfig.
    candidates = [flag] + (['libfontconfig'] if flag == 'fontconfig' else [])
    for candidate in candidates:
        if re.search(r'--(?:enable|disable)-'+re.escape(candidate)+r'(?=[\s=\[])',configure):
            return candidate
    return None

def unsupported_features(configure, items):
    return [x['id'] for x in items if x.get('flag') and not feature_switch(configure,x['flag'])]

# Check links as well as filenames so an archive cannot escape its extraction directory.
def check_archive(members):
    for m in members:
        p = P(m.name)
        if p.is_absolute() or '..' in p.parts or m.isdev() or m.isfifo():
            raise ValueError('Unsafe archive entry: ' + m.name)
        if m.issym() or m.islnk():
            target = P(m.linkname)
            if target.is_absolute(): raise ValueError('Absolute archive link: ' + m.name)
            base = p.parent if m.issym() else P('.')
            depth = 0
            for part in (base / target).parts:
                depth += -1 if part == '..' else (0 if part == '.' else 1)
                if depth < 0: raise ValueError('Escaping archive link: ' + m.name)

# Apple’s system libraries are expected. Any other dynamic dependency makes this build incomplete.
def validate_linkage(output, name):
    lines = output.splitlines()
    if not lines or not lines[0].endswith(':'):
        raise RuntimeError('Invalid dependency audit output for '+name)
    for line in lines[1:]:
        dep = line.strip().split(' (')[0]
        normalized = os.path.normpath(dep)
        if not normalized.startswith(('/usr/lib/', '/System/Library/')):
            raise RuntimeError(f'Non-system dynamic dependency in {name}: {dep}')

def validate_architecture(output, expected, name):
    if output.strip() != expected:
        raise RuntimeError('Unexpected architecture for '+name+': '+output.strip()+'; expected '+expected)

def validate_static_vulkan(config, components):
    for text, symbol in [(config,'CONFIG_VULKAN_STATIC'),(components,'CONFIG_LIBPLACEBO_FILTER')]:
        if not re.search(r'^#define '+symbol+r' 1$',text,re.MULTILINE):
            raise RuntimeError('Static libplacebo build refused: '+symbol+' is not enabled')

def verify_sandbox(root):
    lib = ctypes.CDLL('/usr/lib/libsandbox.dylib')
    check = lib.sandbox_check
    check.restype = ctypes.c_int
    check.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
    # Query only: suppress synthetic audit events, not actual denied syscalls.
    query = 1 | ctypes.c_int.in_dll(lib, "SANDBOX_CHECK_NO_REPORT").value
    # SANDBOX_FILTER_PATH = 1. A deny is required for existing external paths.
    for path in ['/private/tmp', '/Users/Shared', str(root.parent), '/usr/bin']:
        if check(os.getpid(), b'file-write-data', query, path.encode()) != 1:
            raise RuntimeError('Filesystem sandbox is not enforcing RAM-only writes. Refusing to build.')
    if check(os.getpid(), b'file-write-data', query, str(root).encode()) != 0:
        raise RuntimeError('RAM disk is not writable in the sandbox.')

# The launcher assembles these constants in memory under the read-only policy.
# Direct imports (developer tests) read the same modular recipe files.
if 'CATALOG' not in globals():
    import importlib.util
    spec = importlib.util.spec_from_file_location('payload', P(__file__).with_name('payload.py'))
    payload = importlib.util.module_from_spec(spec); spec.loader.exec_module(payload)
    CATALOG, PATCHES, RUNTIME_FILES = payload.load_data()


class Patcher:
    def __init__(self, root):
        self.root = root
        self.prefix = root/'prefix'
        self.cross = os.environ['FFM_ARCH'] != os.uname().machine
    def source_directory(self, key):
        directory = self.root/'sources'/key
        children = list(directory.iterdir())
        return children[0] if len(children)==1 and children[0].is_dir() else directory

    def patch(self, key, src):
        # Upstream helper scripts can bypass CONFIG_SHELL/MAKEFLAGS through
        # their shebang. Keep declared POSIX-sh scripts on the same safe shell.
        import difflib
        shell_changes=[]
        for directory,folders,files in os.walk(src):
            for name in files:
                file=P(directory)/name
                if file.is_symlink():continue
                with file.open('rb') as stream:first=stream.readline(128)
                if first.rstrip() not in (b'#!/bin/sh',b'#! /bin/sh',b'#!/usr/bin/env sh'):continue
                original=file.read_bytes();updated=b'#!/bin/dash\n'+original.split(b'\n',1)[1]
                metadata=file.stat()
                mode=stat.S_IMODE(metadata.st_mode)
                try:
                    file.chmod(mode | stat.S_IWUSR)
                    file.write_bytes(updated)
                finally:
                    file.chmod(mode)
                    # Interpreter-only edits must not invalidate shipped generated files.
                    os.utime(file,ns=(metadata.st_atime_ns,metadata.st_mtime_ns))
                shell_changes.extend(difflib.diff_bytes(difflib.unified_diff,original.splitlines(True),updated.splitlines(True),fromfile=b'a/'+os.fsencode(file.relative_to(src)),tofile=b'b/'+os.fsencode(file.relative_to(src))))
        if shell_changes:(self.root/'results/patches'/(key+'-posix-shells.patch')).write_bytes(b''.join(shell_changes))
        namespace = self.library_namespace(key)
        if 'patch' in namespace:namespace['patch'](self, src, key)

    def library_namespace(self, key):
        namespace = dict(globals())
        if key in PATCHES:exec(compile(PATCHES[key], 'libraries/'+key+'/patch.py', 'exec'), namespace)
        return namespace

    def molten_prepare(self, src):
        self.library_namespace('MoltenVK')['prepare'](self, src)

    def molten_install(self, build):
        self.library_namespace('MoltenVK')['install'](self, build)


def latest_release(index):
    from html.parser import HTMLParser
    versions=set()
    class Releases(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag.lower()!='a':return
            href=dict(attrs).get('href','')
            match=re.fullmatch(r'(?:https://ffmpeg\.org/releases/)?ffmpeg-([0-9]+(?:\.[0-9]+){1,3})\.tar\.xz',href)
            if match:versions.add(match.group(1))
    Releases().feed(index)
    if not versions:raise ValueError('No stable FFmpeg releases found; refusing an old-version fallback')
    return max(versions,key=lambda v:tuple(map(int,v.split('.')))+(0,)*(4-len(v.split('.'))))

def codec_resolution(key, data):
    if key=='x264':
        revision=data.get('commit',{}).get('id','')
        if data.get('name')!='stable' or not re.fullmatch(r'[0-9a-f]{40}',revision):
            raise ValueError('Invalid official x264 stable revision')
        return {'FFM_X264_REVISION':revision}
    if key!='x265':raise ValueError('Unknown codec')
    tag=data.get('tag_name','')
    if data.get('draft') is not False or data.get('prerelease') is not False or not re.fullmatch(r'v?[0-9]+(?:\.[0-9]+){1,3}',tag):
        raise ValueError('Invalid stable x265 release')
    version=tag.lstrip('v');name='x265_'+version+'.tar.gz'
    expected='https://github.com/Multicorewareinc/x265/releases/download/'+tag+'/'+name
    assets=[a for a in data.get('assets',[]) if a.get('name')==name and a.get('browser_download_url')==expected]
    if len(assets)!=1:raise ValueError('Official x265 source archive not found; refusing binary assets or old fallback')
    digest=assets[0].get('digest') or ''
    if not re.fullmatch(r'sha256:[0-9a-f]{64}',digest):raise ValueError('Invalid x265 source digest')
    return {'FFM_X265_VERSION':version,'FFM_X265_TAG':tag,'FFM_X265_SHA256':digest.removeprefix('sha256:')}

def selected_plan():
    catalog = json.loads(json.dumps(CATALOG))
    selection = os.environ.get('FFM_LIBS', 'all')
    libraries=[x for x in catalog if x['group']=='Libraries']
    aliases={x['id'].lower():x['id'] for x in libraries}
    aliases.update({x['flag'].lower():x['id'] for x in libraries if x['flag']})
    def names(values):
        result=set()
        for name in values:
            if name.lower() not in aliases:raise ValueError('Unknown library: '+name+'; use --help for the complete list')
            result.add(aliases[name.lower()])
        return result
    if selection in ('all','default'):selected={x['id'] for x in libraries}
    elif selection=='none':selected=set()
    else:selected=names(selection.split(','))
    excluded=os.environ.get('FFM_EXCLUDE','')
    blocked=names(excluded.split(',')) if excluded else set()
    explicitly_blocked=set(blocked)
    while True:
        expanded=blocked|{x['id'] for x in catalog if set(x['deps']) & blocked}
        if expanded==blocked:break
        blocked=expanded
    affected=selected & (blocked-explicitly_blocked)
    if affected:print('Disabled dependent libraries: '+', '.join(sorted(affected)),file=sys.stderr)
    if os.environ.get('FFM_VERSION3', '0') != '1':
        license_blocked = version3_blocked(catalog)
        affected = selected & license_blocked - blocked
        if affected:
            print('Excluded libraries requiring GPLv3 compatibility: ' + ', '.join(sorted(affected)) +
                  ' (use --enable-version3 to allow them; build tools are exempt).', file=sys.stderr)
        blocked |= license_blocked
    selected-=blocked
    player=os.environ.get('FFM_PLAYER')=='1' and 'SDL2' not in blocked
    if os.environ.get('FFM_PLAYER')=='1' and not player:
        print('Disabled ffplay because SDL2 is excluded.',file=sys.stderr)
    arch=os.environ['FFM_ARCH']
    if os.uname().machine=='x86_64' and arch!='x86_64': raise ValueError('Select Intel on Intel hosts')
    if os.environ.get('FFM_PROFILE')=='1' and arch!='arm64': raise ValueError('M1+ profile requires arm64')
    extra_version_flags(os.environ.get('FFM_EXTRA',''))
    version=os.environ.get('FFM_VERSION','latest')
    ff=next(x for x in catalog if x['id']=='ffmpeg')
    if version != '8.0':
        if version not in ('daily','latest') and not re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,3}', version): raise ValueError('Invalid FFmpeg release number')
        ff['version']=version; ff.pop('sha256',None)
        ff['url']=('' if version=='latest' else 'https://ffmpeg.org/releases/ffmpeg-snapshot.tar.bz2' if version=='daily' else 'https://ffmpeg.org/releases/ffmpeg-'+version+'.tar.xz')
    for item in catalog:
        if item['id']=='x264' and os.environ.get('FFM_X264_REVISION'):
            revision=os.environ['FFM_X264_REVISION']
            if not re.fullmatch(r'[0-9a-f]{40}',revision):raise ValueError('Invalid x264 revision')
            item['version']='stable@'+revision
            item['url']='https://code.videolan.org/videolan/x264/-/archive/'+revision+'/x264-'+revision+'.tar.gz'
        if item['id']=='x265' and os.environ.get('FFM_X265_VERSION'):
            version=os.environ['FFM_X265_VERSION'];tag=os.environ['FFM_X265_TAG']
            if not re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,3}',version) or tag not in (version,'v'+version):raise ValueError('Invalid x265 version')
            item['version']=version
            item['url']='https://github.com/Multicorewareinc/x265/releases/download/'+tag+'/x265_'+version+'.tar.gz'
            digest=os.environ.get('FFM_X265_SHA256','')
            if digest:
                if not re.fullmatch(r'[0-9a-f]{64}',digest):raise ValueError('Invalid x265 digest')
                item['sha256']=digest
    items=plan(catalog,selected,player,arch)
    if any(x['id']=='libplacebo' for x in items):
        if not (P(os.environ['DEVELOPER_DIR'])/'Platforms/MacOSX.platform').is_dir():
            raise ValueError('libplacebo needs full Xcode; use --no-libplacebo with Command Line Tools')
    return items

def apple_tool(name):
    developer=P(os.environ['DEVELOPER_DIR'])
    folder=developer/'Toolchains/XcodeDefault.xctoolchain/usr/bin'
    if not folder.is_dir():folder=developer/'usr/bin'
    tool=folder/name
    if not tool.is_file():raise ValueError('Selected developer tool missing: '+str(tool))
    return str(tool)

# A mount called tempdisk is not enough. Confirm that its backing device is actually RAM.
def ram_device(device):
    if not re.fullmatch(r'/dev/disk[0-9]+',device): raise ValueError('Invalid device')
    images=plistlib.loads(subprocess.check_output(['/usr/bin/hdiutil','info','-plist']))['images']
    if not any(str(i.get('image-path','')).startswith('ram://') and any(e.get('dev-entry')==device for e in i.get('system-entities',[])) for i in images):
        raise ValueError('Not a RAM-backed device; refusing to proceed')

def identity(root):
    if str(root)!='/Volumes/tempdisk' or root.resolve()!=root: raise ValueError('Invalid RAM mount')
    info=plistlib.loads(subprocess.check_output(['/usr/sbin/diskutil','info','-plist',str(root)]))
    if info.get('MountPoint')!=str(root): raise ValueError('RAM mount changed')
    return {k:info[k] for k in ('DeviceIdentifier','VolumeUUID','MountPoint')}

# Recheck the sandbox and volume identity before touching build files.
def guard(root):
    verify_sandbox(root)
    check_output_descriptors()
    current=identity(root)
    if current!=json.loads((root/'identity.json').read_text()): raise ValueError('RAM disk identity changed')

def prepare(root):
    current=identity(root);ram_device('/dev/'+current['DeviceIdentifier'])
    if any(root.iterdir()):
        # newfs_hfs may create filesystem metadata, but never accept an existing build.
        if any(p.name not in ('.fseventsd','.Spotlight-V100','.Trashes') for p in root.iterdir()): raise ValueError('RAM disk is not fresh')
    for folder in ['home','tmp','cache','downloads','sources','build','tools','prefix','results','recipes','completed']:(root/folder).mkdir()
    (root/'identity.json').write_text(json.dumps(current))
    # Only the verified RAM volume receives executable runtime copies.
    for name,body in RUNTIME_FILES.items():
        path=root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(body)


def ram_diff(root,args):
    # Apple's diff copies special-file operands (including /dev/null) to a
    # hard-coded /tmp path. Materialize those operands on RAM before calling it.
    # Informational calls have no operands and create no scratch files.
    if list(args) in (['--version'], ['-v'], ['--help']):
        return subprocess.call(['/usr/bin/diff']+list(args))
    if len(args)<2:raise ValueError('diff requires two operands')
    import tempfile
    with tempfile.TemporaryDirectory(prefix='diff-',dir=root/'tmp') as tmp:
        args=list(args)
        for i in (-2,-1):
            value=args[i]
            if value=='-' or (P(value).exists() and not P(value).is_file() and not P(value).is_dir()):
                dest=P(tmp)/str(i)
                with dest.open('wb') as output:
                    if value=='-':shutil.copyfileobj(sys.stdin.buffer,output)
                    else:
                        with open(value,'rb') as source:shutil.copyfileobj(source,output)
                args[i]=str(dest)
        return subprocess.call(['/usr/bin/diff']+args)

# Save the resolved choices on RAM so resume does not pick up new defaults.
def write_plan(root):
    guard(root)
    items=selected_plan()
    (root/'wrappers').mkdir(exist_ok=True)
    wrapper=root/'wrappers/diff'
    wrapper.write_text('#!/bin/dash\nexec "$FFM_PYTHON" -I -B /Volumes/tempdisk/helper.py diff "$@"\n')
    wrapper.chmod(0o700)
    (root/'plan.json').write_text(json.dumps(items,indent=2))
    (root/'order.txt').write_text('\n'.join(x['id'] for x in items)+'\n')
    config={k:v for k,v in os.environ.items() if k.startswith('FFM_') and k not in ('FFM_INTERNAL','FFM_MODE')}
    config['DEVELOPER_DIR']=os.environ['DEVELOPER_DIR']
    config['FFM_PLAYER']='1' if config.get('FFM_PLAYER')=='1' and any(x['id']=='SDL2' for x in items) else '0'
    (root/'config.sh').write_text('\n'.join(k+'='+shlex.quote(v)+'; export '+k for k,v in sorted(config.items()))+'\n')
    for item in items:
        opts=item['options'][:]
        if item['id']=='aom':opts=[x for x in opts if not x.startswith('-DAOM_TARGET_CPU=')]+['-DAOM_TARGET_CPU='+os.environ['FFM_ARCH']]
        if os.environ.get('FFM_PROFILE')=='1':
            if item['id'] in ('aom','SVT-AV1'):opts+=['-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON']
            if item['id']=='aom':opts+=['-DCONFIG_RUNTIME_CPU_DETECT=1']
            if item['id']=='SVT-AV1':opts+=['-DNATIVE=OFF','-DSVT_AV1_LTO=ON']
        text='\n'.join(k+'='+shlex.quote(str(item.get(v,''))) for k,v in [('key','id'),('version','version'),('kind','kind'),('group','group'),('url','url'),('expected','sha256'),('subdir','subdir')])
        text+='\nset -- '+ ' '.join(map(shlex.quote,opts))+'\n'
        (root/'recipes'/(item['id']+'.sh')).write_text(text)
    manifest={'architecture':os.environ['FFM_ARCH'],'minimumMacOS':'13.0','configuration':config,'sources':[], 'orchestration':'POSIX sh','nativeCPUTuning':False}
    (root/'results/build-manifest.json').write_text(json.dumps(manifest,indent=2))

# Verify the archive before extracting it and record the exact input in the manifest.
def source(root,key,archive):
    guard(root)
    item=next(x for x in json.loads((root/'plan.json').read_text()) if x['id']==key)
    digest=hashlib.sha256(archive.read_bytes()).hexdigest()
    pin=root/'downloads'/(key+'.sha256')
    expected=item.get('sha256') or (pin.read_text().strip() if pin.exists() else None)
    if expected and expected!=digest: raise ValueError('Source checksum mismatch: '+key)
    if not expected and key not in ('ffmpeg','x264'): raise ValueError('Missing source checksum: '+key)
    pin.write_text(digest+'\n')
    dest=root/'sources'/key
    if dest.exists():shutil.rmtree(dest)
    dest.mkdir()
    with tarfile.open(archive) as tf:
        members=tf.getmembers();check_archive(members)
        for m in members:
            target=(dest/m.name).resolve()
            if target!=dest and dest not in target.parents: raise ValueError('Archive link escape')
            tf.extract(m,dest)
    children=list(dest.iterdir());src=children[0] if len(children)==1 and children[0].is_dir() else dest
    src=src/item.get('subdir','')
    (root/'sources'/(key+'.path')).write_text(str(src))
    notices=root/'results/licenses'/key;notices.mkdir(parents=True,exist_ok=True)
    for f in src.iterdir():
        if f.is_file() and f.name.upper().startswith(('LICENSE','LICENCE','COPYING','NOTICE','AUTHORS')):shutil.copy2(f,notices/f.name)
    path=root/'results/build-manifest.json';manifest=json.loads(path.read_text())
    manifest['sources']=[x for x in manifest['sources'] if x['id']!=key]+[dict(id=key,version=item['version'],url=item['url'],sha256=digest,integrity='pinned' if item.get('sha256') else 'recorded-after-HTTPS-download')]
    path.write_text(json.dumps(manifest,indent=2))
    print(src)

def ffmpeg_flags(root):
    items=json.loads((root/'plan.json').read_text());src=P((root/'sources/ffmpeg.path').read_text());configure=(src/'configure').read_text()
    missing=unsupported_features(configure,items)
    if missing:raise ValueError('FFmpeg does not support: '+', '.join(missing))
    flags=version3_flags(configure,items)
    if any(x['id']=='libplacebo' for x in items):
        if '--enable-vulkan-static' not in configure: raise ValueError('FFmpeg lacks static Vulkan support')
        updated,count=re.subn(r'(?m)^(\s*check_pkg_config vulkan [^\n]* "vulkan/vulkan.h") "defined VK_VERSION_1_3"',r'\1 vkGetInstanceProcAddr',configure)
        if count>1:raise ValueError('Unexpected Vulkan configure checks')
        if count:
            import difflib
            (root/'results/patches').mkdir(exist_ok=True)
            (root/'results/patches/ffmpeg-static-vulkan.patch').write_text(''.join(difflib.unified_diff(configure.splitlines(True),updated.splitlines(True))))
            (src/'configure').write_text(updated)
        flags+=['--enable-vulkan','--enable-vulkan-static']
    flags+=['--enable-'+feature_switch(configure,x['flag']) for x in items if x.get('flag')]
    (root/'ffmpeg-flags.sh').write_text('set -- "$@" '+' '.join(map(shlex.quote,flags))+'\n')

def audit(root):
    env=os.environ.copy();names=['ffmpeg']+(['ffprobe'] if env['FFM_PROBE']=='1' else [])+(['ffplay'] if env['FFM_PLAYER']=='1' else [])
    texts=[]
    for name in names:
        binary=root/'prefix/bin'/name
        validate_architecture(subprocess.check_output([apple_tool('lipo'),'-archs',binary],env=env,text=True),env['FFM_ARCH'],name)
        deps=subprocess.check_output([apple_tool('otool'),'-L',binary],env=env,text=True);validate_linkage(deps,name);texts.append(deps)
        # Publish only when the shell has completed its runtime checks and this audit succeeds for all binaries.
    (root/'results/linkage-audit.txt').write_text('\n'.join(texts));print('\n'.join(texts))
    for name in names:shutil.copy2(root/'prefix/bin'/name,root/'results'/name)
    (root/'results/README.txt').write_text('Third-party libraries statically linked; Apple system libraries remain dynamic.\nMinimum macOS: 13.0. Test on your intended hardware and OS.\nKeep all source archives, patches, license notices and build scripts for distribution.\nConsult ffmpeg -L for the resulting license. This is a GPL-enabled build.\nRAM disk remains mounted; copy results manually.\n')

def build_summary(root):
    items=json.loads((root/'plan.json').read_text())
    names=['ffmpeg']+(['ffprobe'] if os.environ['FFM_PROBE']=='1' else [])+(['ffplay'] if os.environ['FFM_PLAYER']=='1' else [])
    lines=['', 'Build complete — '+os.environ['FFM_ARCH'],
           'Completed components: '+str(len(items)), '']
    for group in ('Core','Libraries','Dependencies','Build tools'):
        members=[x for x in items if x['group']==group]
        if not members:continue
        lines.append(group+':')
        lines.extend('  '+x['id']+'  '+x['version'] for x in members)
    lines.extend(['', 'Executables (copy these manually):'])
    for name in names:
        binary=root/'results'/name
        lines.append('  '+str(binary)+'  ('+format(binary.stat().st_size/1048576,'.1f')+' MiB)')
    lines.extend(['', 'Static libraries: '+str(root/'prefix/lib'),
                  'Build tools: '+str(root/'tools'),
                  'Sources: '+str(root/'sources'),
                  'Downloaded archives: '+str(root/'downloads'),
                  'Build log: '+str(root/'build.log'),
                  'Source versions and hashes: '+str(root/'results/build-manifest.json'),
                  'Dependency audit: '+str(root/'results/linkage-audit.txt'),
                  'Build summary: '+str(root/'results/build-summary.txt'),
                  'Apple system libraries remain dynamically linked.',
                  'RAM disk remains mounted. Copy everything you need before ejecting it.'])
    result='\n'.join(lines)+'\n'
    (root/'results/build-summary.txt').write_text(result)
    print(result,end='')

# A redirected log can write outside RAM through an already open file descriptor.
def check_output_descriptors():
    for fd in (0,1,2):
        try:mode=os.fstat(fd).st_mode
        except OSError:continue
        if stat.S_ISREG(mode) and fd in (1,2):
            path=fcntl.fcntl(fd,50,b'\0'*1024).split(b'\0',1)[0].decode()
            if P('/Volumes/tempdisk') not in P(path).resolve().parents:os._exit(74)
        elif stat.S_ISBLK(mode):os._exit(74)

def main():
    action=sys.argv[1];root=P('/Volumes/tempdisk')
    if action=='fds':check_output_descriptors();return
    if action=='list':
        blocked=version3_blocked(CATALOG)
        for x in CATALOG:
            if x['group']=='Libraries':
                label='requires --enable-version3' if x['id'] in blocked else 'default'
                print('%-14s %-10s %s [%s; --no-%s]'%(x['id'],x['version'],x['name'],label,x['id'].lower()))
    elif action=='plan':print('\n'.join(x['id'] for x in selected_plan()))
    elif action=='device':ram_device(sys.argv[2])
    elif action=='prepare':prepare(root)
    elif action=='resume-check':
        # The launcher supplies the trusted policy. RAM files must match it exactly.
        if len(sys.argv)!=3 or sys.argv[2].count('FFM_RAMTOKEN')!=1:
            raise ValueError('Resume requires the launcher sandbox policy')
        token=(root/'policy-token').read_text().strip()
        if not re.fullmatch(r'FFM_RAM[0-9]+',token):raise ValueError('Invalid saved policy token')
        expected_policy=sys.argv[2].replace('FFM_RAMTOKEN',token)
        for name in ('strict.sb','build.sb'):
            if (root/name).read_text().strip()!=expected_policy:
                raise ValueError('Saved sandbox policy differs from the launcher: '+name)
        current=identity(root);ram_device('/dev/'+current['DeviceIdentifier'])
        if current!=json.loads((root/'identity.json').read_text()):raise ValueError('RAM identity mismatch')
        seals=json.loads((root/'payload.sha256.json').read_text())
        if not {'supervisor.py','observer.py','policy-token','strict.sb','identity.json','order.txt'} <= seals.keys():raise ValueError('Older workspace lacks strict enforcement; start a fresh build')
        for name,digest in seals.items():
            if hashlib.sha256((root/name).read_bytes()).hexdigest()!=digest:raise ValueError('Staged script changed: '+name)
        if 'modules/progress.sh' in seals:
            # Resume the staged module set, not a possibly newer repository catalog.
            import ast
            staged=ast.parse((root/'helper.py').read_text())
            node=next(n for n in staged.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='RUNTIME_FILES' for t in n.targets))
            if not set(ast.literal_eval(node.value)) <= seals.keys():raise ValueError('Missing modular runtime seals')
        print(expected_policy)

    else:
        guard(root)
        if action=='guard':return
        if action=='diff':sys.exit(ram_diff(root,sys.argv[2:]))
        if action=='quote':
            args=[]
            for a in sys.argv[2:]:
                if a.startswith('--extra-version='):
                    args.append("--extra-version='"+a.split('=',1)[1].replace("'", "'\\''")+"'")
                else:args.append(shlex.quote(a))
            print('\n$ '+' '.join(args));return
        if action=='codec-selection':print('\n'.join(x['id'] for x in selected_plan() if x['id'] in ('x264','x265')))
        elif action=='resolve-codec':
            key=sys.argv[2]
            if key not in ('x264','x265'):raise ValueError('Unknown codec')
            values=codec_resolution(key,json.loads((root/'downloads'/('latest-'+key+'.json')).read_text()))
            for k,v in values.items():print(k+'='+shlex.quote(v)+'; export '+k)
        elif action=='latest-release':print(latest_release((root/'downloads/ffmpeg-releases.html').read_text()))
        elif action=='init':write_plan(root)
        elif action=='source':source(root,sys.argv[2],P(sys.argv[3]))
        elif action=='patch':
            (root/'results/patches').mkdir(exist_ok=True);Patcher(root).patch(sys.argv[2],P(sys.argv[3]))
        elif action=='molten-prepare':Patcher(root).molten_prepare(P(sys.argv[2]))
        elif action=='molten-install':Patcher(root).molten_install(P(sys.argv[2]))
        elif action=='ffmpeg-flags':ffmpeg_flags(root)
        elif action=='audit':audit(root)
        elif action=='summary':build_summary(root)
        elif action=='static-libs':
            if list((root/'prefix').rglob('*.dylib')) or list((root/'prefix').rglob('*.so')):raise ValueError('Shared dependency found')
            for f in (root/'prefix/lib').rglob('*.a'):validate_architecture(subprocess.check_output([apple_tool('lipo'),'-archs',f],text=True),os.environ['FFM_ARCH'],str(f))
        elif action=='vulkan-check':
            src=P(sys.argv[2]);validate_static_vulkan((src/'config.h').read_text(),(src/'config_components.h').read_text())
        elif action=='meson-cross':
            q=shlex.quote;arch=os.environ['build_arch']
            (root/'build/meson-cross.ini').write_text("[binaries]\nc = "+q(os.environ['CC'])+"\ncpp = "+q(os.environ['CXX'])+"\nar = "+q(apple_tool('ar'))+"\nstrip = "+q(apple_tool('strip'))+"\npkg-config = '/Volumes/tempdisk/tools/bin/pkg-config'\n[host_machine]\nsystem = 'darwin'\ncpu_family = "+q(arch)+"\ncpu = "+q(arch)+"\nendian = 'little'\n[properties]\nneeds_exe_wrapper = true\n")
        elif action=='seal':
            (root/'payload.sha256.json').write_text(json.dumps({n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in ['runner.sh','helper.py','supervisor.py','observer.py','policy-token','wrappers/diff','build.sb','strict.sb','config.sh','plan.json','identity.json','order.txt']+[str(p.relative_to(root)) for p in (root/'recipes').glob('*.sh')]+sorted(RUNTIME_FILES)}))
        else:raise ValueError('Unknown helper action: '+action)

if __name__=='__main__':
    try:main()
    except Exception as e:print('ERROR: '+str(e),file=sys.stderr);sys.exit(1)
