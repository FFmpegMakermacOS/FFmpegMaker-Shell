# Keep MoltenVK’s nested Xcode builds on RAM and install the static backend for FFmpeg.

def prepare(self, src):
    import shutil, zipfile, difflib
    # runner.sh recreates the entire MoltenVK build directory before this
    # build. Upstream's recursive clean is redundant and launches another
    # Xcode build without our explicit RAM build paths.
    finish = src/'Scripts/package_ext_libs_finish.sh'
    original = finish.read_text()
    needle = 'make --quiet clean'
    if original.count(needle) != 1:
        raise RuntimeError('Unexpected MoltenVK cleanup script: patch refused')
    updated = original.replace(needle, ': # Clean RAM build directory already provided by runner.sh')
    finish.write_text(updated)
    patches = self.root/'results/patches'; patches.mkdir(exist_ok=True)
    (patches/'moltenvk-no-recursive-clean.patch').write_text(''.join(difflib.unified_diff(
        original.splitlines(True), updated.splitlines(True),
        fromfile='a/Scripts/package_ext_libs_finish.sh', tofile='b/Scripts/package_ext_libs_finish.sh')))
    external = src/'External'; external.mkdir(exist_ok=True)
    for name in ['cereal','SPIRV-Cross','SPIRV-Headers','SPIRV-Tools','Vulkan-Headers']:
        link = external/name
        if not link.exists(): link.symlink_to(self.source_directory(name))
    headers = external/'SPIRV-Tools/external/spirv-headers'
    if not headers.exists(): headers.symlink_to(self.source_directory('SPIRV-Headers'))
    with zipfile.ZipFile(src/'Templates/spirv-tools/build.zip') as archive:
        destination = (external/'SPIRV-Tools').resolve()
        for name in archive.namelist():
            target = (destination/name).resolve()
            if target != destination and destination not in target.parents:
                raise RuntimeError('Unsafe MoltenVK generated-header archive')
        archive.extractall(destination)
    # A shared scheme lets us set the DerivedData path. Target-only Xcode builds
    # otherwise try to create their build-session file in the user's cache.
    project = src/'MoltenVK/MoltenVK.xcodeproj'
    target_id = 'A9CBED861B6299D800E45FDC'
    if target_id+' /* MoltenVK-macOS-static */ = {' not in (project/'project.pbxproj').read_text():
        raise RuntimeError('Unexpected MoltenVK project: static target not found')
    scheme = project/'xcshareddata/xcschemes/FFmpegMaker-Static.xcscheme'
    scheme.parent.mkdir(parents=True,exist_ok=True)
    scheme.write_text('<?xml version="1.0" encoding="UTF-8"?><Scheme version="1.3">'
        '<BuildAction parallelizeBuildables="YES" buildImplicitDependencies="YES"><BuildActionEntries>'
        '<BuildActionEntry buildForRunning="YES" buildForArchiving="YES" buildForProfiling="YES" '
        'buildForAnalyzing="YES" buildForTesting="YES"><BuildableReference BuildableIdentifier="primary" '
        'BlueprintIdentifier="'+target_id+'" BuildableName="libMoltenVK.a" BlueprintName="MoltenVK-macOS-static" '
        'ReferencedContainer="container:MoltenVK.xcodeproj"/></BuildActionEntry></BuildActionEntries></BuildAction></Scheme>')


def install(self, build):
    libdir = self.prefix/'lib'; libdir.mkdir(parents=True,exist_ok=True)
    shutil.copy2(build/'products/Release/libMoltenVK.a',libdir/'libMoltenVK.a')
    inc = self.prefix/'include'; inc.mkdir(exist_ok=True)
    for name in ['vulkan','vk_video']:
        shutil.copytree(self.source_directory('Vulkan-Headers')/'include'/name,inc/name,dirs_exist_ok=True)
    registry = self.prefix/'share/vulkan/registry'; registry.mkdir(parents=True,exist_ok=True)
    shutil.copy2(self.source_directory('Vulkan-Headers')/'registry/vk.xml',registry/'vk.xml')
    header = (inc/'vulkan/vulkan_core.h').read_text()
    revision = re.search(r'#define VK_HEADER_VERSION (\d+)',header).group(1)
    api = re.search(r'#define VK_HEADER_VERSION_COMPLETE VK_MAKE_API_VERSION\(0, (\d+), (\d+),',header)
    version = '.'.join([api.group(1),api.group(2),revision])
    pc = libdir/'pkgconfig'; pc.mkdir(exist_ok=True)
    (pc/'vulkan.pc').write_text('prefix='+str(self.prefix)+'\nlibdir=${prefix}/lib\nincludedir=${prefix}/include\n'
        'Name: Vulkan\nDescription: Statically linked MoltenVK for FFmpeg Maker\nVersion: '+version+'\n'
        'Libs: -L${libdir} -lMoltenVK -framework Metal -framework Foundation -framework QuartzCore '
        '-framework CoreGraphics -framework IOSurface -framework IOKit -framework AppKit -lc++\n'
        'Cflags: -I${includedir}\n')

