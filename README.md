FFmpeg Maker for macOS

Build a static FFmpeg binary for macOS with the libraries you need. The script downloads the sources and builds everything on a RAM disk. Apple system libraries and frameworks remain dynamically linked.
This script sets itself apart from all the others because it operates entirely within a sandboxed RAM disk. As a result no files outside the RAM disk are modified.

The build scripts use POSIX `sh`. Each library has its own recipe and patches. Python handles dependency planning, archive checks and RAM disk verification. It also runs Meson for libraries that need it.

Requirements

- macOS 13 or newer on Apple Silicon or Intel.
- Apple’s Command Line Tools with Python 3. Building libplacebo also requires full Xcode.
- Enough free memory for the RAM disk and the compilers. The default disk size is 16 GiB. You can change it with `--ram-gb`.
- An internet connection and working macOS sandbox tools. The script checks these protections before starting a build.

The script does not install Homebrew, Rosetta, SDKs or developer tools. It leaves your Xcode settings alone and uses `DEVELOPER_DIR` if you have set it.

Getting started

Download or clone the whole project. Keep `src/` and `libraries/` beside `ffmpeg-maker.sh`. Run it with `sh` so there is no need to make it executable.

```sh
sh ffmpeg-maker.sh --help
sh ffmpeg-maker.sh --list-libs
```

To build for Apple Silicon with just x264, x265 and libsoxr:

```sh
sh ffmpeg-maker.sh \
  --arch arm64 \
  --libs x264,x265,libsoxr \
  --no-ffplay \
  --extra-version 'my custom build'
```

Use single quotes around a version suffix that contains spaces. The quotes belong in the command and are not part of the suffix.

You can build for Intel on either an Intel or Apple Silicon Mac:

```sh
sh ffmpeg-maker.sh --arch x86_64 --libs x264,libsoxr --no-ffplay
```

FFmpeg versions

New builds use the latest stable release from ffmpeg.org. If the script cannot find that release it stops rather than falling back to an older version.

To choose a specific release or the daily snapshot:

```sh
sh ffmpeg-maker.sh --ffmpeg 9.0.2
sh ffmpeg-maker.sh --ffmpeg daily
```

The version you choose must support your selected libraries. New releases may need recipe updates. `--resume` keeps the version already chosen for that build.

Choosing libraries

By default the script includes all libraries that do not require GPLv3 for the resulting binary. That currently means 39 libraries. Add `--enable-version3` to allow all 40, including libplacebo and its MoltenVK backend. GPLv3 build tools are allowed in either mode because they are not linked into FFmpeg.

Use `--no-<library>` to leave a library out:

```sh
sh ffmpeg-maker.sh --no-rubberband --no-libjxl
sh ffmpeg-maker.sh --enable-version3
```

For a smaller build use `--libs` with a comma-separated list. It also accepts:

- `all` or `default` for all eligible libraries.
- `none` for no optional third-party libraries. Add `--no-ffplay` too if you do not want SDL2 pulled in for the player.

The GPLv3 restriction still applies to explicit selections unless you add `--enable-version3`. Library names are case-insensitive. Aliases such as `--no-libx264` also work.

Dependencies are added automatically. Disabling a dependency also disables the libraries that need it. Both ffprobe and ffplay are built by default. Use `--no-ffprobe` or `--no-ffplay` to leave them out.

Build options

ARM64 builds enable x265 assembly by default. They use an ARMv8-A baseline with runtime CPU detection and no native CPU tuning, so they remain compatible with M1 and newer Macs. Intel builds leave x265 assembly off by default.

- `--x265-assembly` or `--no-x265-assembly` turns assembly on or off.
- `--ffmpeg-lto` enables ThinLTO for FFmpeg.
- `--apple-silicon-profile` enables the optional M1-baseline optimization profile, including ThinLTO for x265, libaom and SVT-AV1. It does not tune the build specifically for the Mac running it.
- `--jobs 8` sets the number of parallel build jobs.
- `--ram-gb 16` sets the RAM disk size in GiB. Compilers need additional memory.
- `--dry-run` shows the dependency order without downloading anything or creating a RAM disk.

Everything builds on the RAM disk
The script creates and verifies a RAM disk at `/Volumes/tempdisk`. It refuses to overwrite anything already mounted or stored at that path.

Downloads, sources, build tools, caches, temporary files, logs and compiled files stay on that disk. Preflight checks run in a sandbox that blocks file writes. Formatting is limited to the verified RAM device. During the build, macOS blocks writes outside the RAM disk. `/dev/null` is the only writable exception.

Before any download or compilation starts, the script tests that it can detect a blocked write even when a child process ignores the failure. It repeats these checks during the build. A forbidden write or a failure in the monitoring stops the build. There is no option to bypass the protection.

The RAM disk stays mounted when the build finishes or fails.
Copy your files from `/Volumes/tempdisk/results` before ejecting it or restarting your Mac.

It is possible that downloaded ffmpeg, ffplay or ffprobe file is in quarantine. To remove it from quarantine, you can do this in the Terminal:
xattr -d com.apple.quarantine <path_to_file>
