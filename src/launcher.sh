#!/bin/sh
# Parse options and check the host before creating the RAM workspace.
# The build worker gets a clean environment and runs under the strict sandbox.

# FFmpeg Maker: POSIX sh launcher for the modular source tree.


set -eu
umask 077

PATH=/usr/bin:/bin:/usr/sbin:/sbin
export PATH

# Deny tracing-device reads first so dyld skips its optional write-open.

readonly_policy='(version 1) (allow default) (deny file-read* (literal "/dev/dtracehelper") (literal "/dev/tty")) (deny file-write* (with send-signal SIGKILL)) (allow file-write-data (literal "/dev/null"))'

stage_policy='(version 1) (allow default) (deny file-read* (literal "/dev/dtracehelper") (literal "/dev/tty")) (deny file-write* (with send-signal SIGKILL)) (allow file-write* (subpath "/Volumes/tempdisk")) (allow file-write-data (literal "/dev/null")) (deny system-socket)'


strict_policy='(version 1) (allow default) (deny file-read* (literal "/dev/dtracehelper") (literal "/dev/tty")) (deny file-write* (with send-signal SIGKILL) (with message "FFM_RAMTOKEN")) (allow file-write* (subpath "/Volumes/tempdisk")) (allow file-write-data (literal "/dev/null")) (deny system-socket)'
[ -x /bin/dash ] || { printf 'The macOS POSIX dash shell is required\n' >&2; exit 1; }
[ -x /usr/bin/sandbox-exec ] || { printf 'RAM-only write protection is unavailable\n' >&2; exit 1; }
fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }


# Resolve companion files without allowing filesystem writes during preflight.

package_dir=$(/usr/bin/sandbox-exec -p "$readonly_policy" /bin/dash -c 'CDPATH= cd -- "$(dirname -- "$1")" && pwd -P' locate "$0" </dev/null)
usage() { /usr/bin/sandbox-exec -p "$readonly_policy" /bin/cat "$package_dir/src/help.txt"; }

FFM_ARCH=$(/usr/bin/sandbox-exec -p "$readonly_policy" /usr/bin/uname -m); FFM_LIBS=all; FFM_EXCLUDE=; FFM_VERSION=latest; FFM_PLAYER=1; 

FFM_PROBE=1

FFM_EXTRA=; FFM_ASSEMBLY=auto; FFM_VERSION3=0; FFM_LTO=0; FFM_PROFILE=0; FFM_JOBS=8; FFM_RAM_GB=16
mode=build; changed=0; argument_count=$#


while [ "$#" -gt 0 ]; do
    case $1 in
        --help|-h) usage; exit 0 ;;
        --resume) [ "$argument_count" -eq 1 ] && [ "$changed" -eq 0 ] || fail '--resume must be used alone'; mode=resume ;;
        --list-libs) mode=list ;;
        --dry-run) mode=plan ;;
        --prepare-only) mode=prepare ;;
        --arch|--libs|--ffmpeg|--extra-version|--jobs|--ram-gb)
            opt=$1; [ "$#" -ge 2 ] || fail "Missing value for $opt"; shift
            case $opt in
                --arch) FFM_ARCH=$1;; --libs) FFM_LIBS=$1;; --ffmpeg) FFM_VERSION=$1;;
                --extra-version) FFM_EXTRA=$1;; --jobs) FFM_JOBS=$1;; --ram-gb) FFM_RAM_GB=$1;;
            esac; changed=1 ;;
        --ffplay) FFM_PLAYER=1; changed=1;; --no-ffplay) FFM_PLAYER=0; changed=1;;
        --ffprobe) FFM_PROBE=1; changed=1;; --no-ffprobe) FFM_PROBE=0; changed=1;;
        --enable-version3) FFM_VERSION3=1; changed=1;;
        --x265-assembly) FFM_ASSEMBLY=1; changed=1;;
        --no-x265-assembly) FFM_ASSEMBLY=0; changed=1;; --ffmpeg-lto) FFM_LTO=1; changed=1;;
        --apple-silicon-profile) FFM_PROFILE=1; FFM_ASSEMBLY=1; FFM_LTO=1; changed=1;;
        --no-*) lib=${1#--no-}; [ -n "$lib" ] || fail 'Missing library name after --no-'
            FFM_EXCLUDE=${FFM_EXCLUDE:+$FFM_EXCLUDE,}$lib; changed=1 ;;
        *) fail "Unknown option: $1" ;;
    esac
    shift
done


case $FFM_ARCH in arm64|x86_64) :;; *) fail 'Architecture must be arm64 or x86_64';; esac

# Resolve defaults after parsing the target, independent of host or argument order.

if [ "$FFM_ASSEMBLY" = auto ]; then
    case $FFM_ARCH in arm64) FFM_ASSEMBLY=1;; *) FFM_ASSEMBLY=0;; esac
fi

case $FFM_JOBS:$FFM_RAM_GB in *[!0-9:]*|:*|*:) fail 'Jobs and RAM size must be integers';; esac
[ "$FFM_JOBS" -ge 1 ] && [ "$FFM_JOBS" -le 64 ] || fail 'Jobs must be 1–64'
[ "$FFM_RAM_GB" -ge 4 ] && [ "$FFM_RAM_GB" -le 64 ] || fail 'RAM size must be 4–64 GiB'
[ "$(/usr/bin/sandbox-exec -p "$readonly_policy" /usr/bin/uname -s)" = Darwin ] || fail 'This script builds for macOS and must run on macOS'
DEVELOPER_DIR=${DEVELOPER_DIR:-$(/usr/bin/sandbox-exec -p "$readonly_policy" /usr/bin/xcode-select -p 2>/dev/null)} || fail 'Install Apple Command Line Tools first'
FFM_PYTHON=$DEVELOPER_DIR/usr/bin/python3
[ -x "$FFM_PYTHON" ] || fail 'Selected Apple developer tools do not include Python 3'
export FFM_VERSION3 DEVELOPER_DIR FFM_PYTHON FFM_ARCH FFM_LIBS FFM_EXCLUDE FFM_VERSION FFM_PLAYER FFM_PROBE FFM_EXTRA FFM_ASSEMBLY FFM_LTO FFM_PROFILE FFM_JOBS FFM_RAM_GB

# Assemble the Python safety/data helper in memory. Runtime shell modules are
#


# staged onto RAM by prepare(), then sealed before compilation begins.

payload_helper() { /usr/bin/sandbox-exec -p "$readonly_policy" "$FFM_PYTHON" -I -B "$package_dir/src/payload.py" helper; }
payload_runner() { /usr/bin/sandbox-exec -p "$readonly_policy" /bin/cat "$package_dir/src/runner.sh"; }
payload_supervisor() { /usr/bin/sandbox-exec -p "$readonly_policy" /bin/cat "$package_dir/src/supervisor.py"; }
payload_observer() { /usr/bin/sandbox-exec -p "$readonly_policy" /bin/cat "$package_dir/src/observer.py"; }
helper_memory() { /usr/bin/sandbox-exec -p "$readonly_policy" "$FFM_PYTHON" -I -B -c "$(payload_helper)" "$@"; }
[ -x /usr/bin/sandbox-exec ] || fail 'RAM-only write protection is unavailable'
helper_memory fds
if [ "$mode" = list ]; then helper_memory list; exit; fi
if [ "$mode" = plan ]; then helper_memory plan; exit; fi
[ -x /usr/bin/sandbox-exec ] || fail 'RAM-only write protection is unavailable'
root=/Volumes/tempdisk

if [ "$mode" = resume ]; then
    # Never execute a policy supplied only by the writable RAM workspace.
    strict_policy=$(helper_memory resume-check "$strict_policy")
    printf 'Resuming the unchanged build on %s\n' "$root"
    
else

    strict_policy=$(printf '%s' "$strict_policy" | /usr/bin/sandbox-exec -p "$readonly_policy" /usr/bin/sed "s/FFM_RAMTOKEN/FFM_RAM$$/g")
    helper_memory plan >/dev/null
    [ ! -e "$root" ] && [ ! -L "$root" ] || fail '/Volumes/tempdisk already exists; preserve your files and eject it manually before starting a new build'
    printf "Creating %s GiB RAM disk at %s...\n" "$FFM_RAM_GB" "$root"
    device=$(/usr/bin/sandbox-exec -p "$readonly_policy" /usr/bin/hdiutil attach -nomount "ram://$((FFM_RAM_GB * 2097152))")
    device=$(printf '%s' "$device" | /usr/bin/sandbox-exec -p "$readonly_policy" /usr/bin/tr -d '[:space:]')
    helper_memory device "$device"
    format_policy="$readonly_policy (allow file-write* (literal \"$device\") (literal \"/dev/r${device#/dev/}\"))"
    /usr/bin/sandbox-exec -p "$format_policy" /sbin/newfs_hfs -v tempdisk "$device"
    /usr/bin/sandbox-exec -p "$readonly_policy" /usr/sbin/diskutil mount "$device"
    /usr/bin/sandbox-exec -p "$stage_policy" "$FFM_PYTHON" -I -B -c "$(payload_helper)" prepare
    # No controlling-terminal initialization or inherited shell startup hooks.
    /usr/bin/env -i PATH=/usr/bin:/bin HOME="$root/home" CFFIXED_USER_HOME="$root/home" TMPDIR="$root/tmp/" \
      /usr/bin/sandbox-exec -p "$stage_policy" /bin/dash -c '
        set -eu; umask 077
        printf "%s\n" "$1" > /Volumes/tempdisk/helper.py
        printf "%s\n" "$2" > /Volumes/tempdisk/runner.sh
        printf "%s\n" "$3" > /Volumes/tempdisk/supervisor.py
        printf "%s\n" "$4" > /Volumes/tempdisk/build.sb
        printf "%s\n" "$5" > /Volumes/tempdisk/strict.sb
        printf "%s\n" "$6" > /Volumes/tempdisk/observer.py
        printf "%s\n" "$7" > /Volumes/tempdisk/policy-token
    ' stage "$(payload_helper)" "$(payload_runner)" "$(payload_supervisor)" "$strict_policy" "$strict_policy" "$(payload_observer)" "FFM_RAM$$" </dev/null

fi

# Sanitize inherited compiler flags, caches, Python paths and shell startup hooks.
# Runtime HOME is deliberately the RAM home, not a repurposed script variable.



cd "$root"
exec /usr/bin/env -i PATH=/usr/bin:/bin:/usr/sbin:/sbin HOME="$root/home" CFFIXED_USER_HOME="$root/home" \
 TMPDIR="$root/tmp/" TMP="$root/tmp" TEMP="$root/tmp" LC_ALL=en_US.UTF-8 \
 PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 xcrun_db="$root/cache/xcrun.db" \
 DEVELOPER_DIR="$DEVELOPER_DIR" FFM_PYTHON="$FFM_PYTHON" FFM_ARCH="$FFM_ARCH" FFM_LIBS="$FFM_LIBS" FFM_EXCLUDE="$FFM_EXCLUDE" \
 FFM_VERSION="$FFM_VERSION" FFM_PLAYER="$FFM_PLAYER" FFM_PROBE="$FFM_PROBE" FFM_EXTRA="$FFM_EXTRA" \
 FFM_VERSION3="$FFM_VERSION3" FFM_ASSEMBLY="$FFM_ASSEMBLY" FFM_LTO="$FFM_LTO" FFM_PROFILE="$FFM_PROFILE" FFM_JOBS="$FFM_JOBS" \
 FFM_RAM_GB="$FFM_RAM_GB" /usr/bin/sandbox-exec -p "$strict_policy" "$FFM_PYTHON" -I -B "$root/supervisor.py" "$mode" </dev/null
