#!/bin/sh
# Resume uses the saved plan. A new build resolves its sources before sealing the workspace.

# POSIX orchestration. All sourced files below are sealed copies on RAM.
set -eu
umask 077
root=/Volumes/tempdisk
helper() { "$FFM_PYTHON" -I -B "$root/helper.py" "$@"; }
helper guard
. "$root/modules/progress.sh"
. "$root/modules/downloads.sh"
if [ "$1" = resume ]; then
    . "$root/config.sh"
else
    . "$root/modules/resolve-sources.sh"
    helper init
    . "$root/config.sh"
    helper seal
fi
if [ "$1" = prepare ]; then
    say 'RAM workspace prepared. Run the same script with --resume to build.'
    exit 0
fi
# Prevent concurrent builds of the same workspace; stale locks need manual inspection.
mkdir "$root/build.lock" 2>/dev/null || { echo 'Build lock exists; another build may be running.' >&2; exit 1; }
start=$(/bin/date +%s); previous=0; compile_previous=0; compile_seconds=0; compile_start=0
if [ -f "$root/timing" ]; then read -r previous compile_previous < "$root/timing"; fi
case $previous:$compile_previous in *[!0-9:]*|:*|*:) echo 'Invalid timing state' >&2; exit 1;; esac
finish() {
    status=$?; trap - 0 INT TERM HUP
    end=$(/bin/date +%s)
    if [ "$compile_start" -ne 0 ]; then compile_seconds=$((compile_seconds + end - compile_start)); fi
    total=$((previous + end - start)); compilation=$((compile_previous + compile_seconds))
    if helper guard; then
        printf '%s %s\n' "$total" "$compilation" > "$root/timing"
        {
            printf '\nCompile/configure/install time: %02d:%02d:%02d\n' "$((compilation/3600))" "$((compilation/60%60))" "$((compilation%60))"
            printf 'Total active build time: %02d:%02d:%02d\n' "$((total/3600))" "$((total/60%60))" "$((total%60))"
            printf 'Exit status: %s. RAM disk retained at %s\n' "$status" "$root"
        } | /usr/bin/tee -a "$root/build.log"
        rmdir "$root/build.lock"
    fi
    exit "$status"
}
trap finish 0
trap 'exit 130' INT
trap 'exit 143' TERM HUP
. "$root/modules/toolchain.sh"
. "$root/modules/build-common.sh"
say "Sandbox verified. Build writes restricted to $root"
say "Detailed log: $root/build.log"
. "$root/recipes/ffmpeg.sh"; select_env
say "Checking FFmpeg $version and selected features before compiling dependencies"
if [ ! -f "$root/completed/ffmpeg" ]; then fetch; fi
helper ffmpeg-flags
component_total=$(/usr/bin/wc -l < "$root/order.txt" | /usr/bin/tr -d ' ')
component_index=0
while IFS= read -r component; do
    component_index=$((component_index + 1))
    . "$root/recipes/$component.sh"
    select_env
    if [ -f "$root/completed/$component" ]; then
        say "[$component_index/$component_total] Reusing completed $key $version ($build_arch)"
        continue
    fi
    say ""
    say "[$component_index/$component_total] Building $key $version ($build_arch)"
    if [ "$key" = ffmpeg ]; then src=$(cat "$root/sources/ffmpeg.path"); else fetch; fi
    compile_start=$(/bin/date +%s)
    compile "$@"
    compile_seconds=$((compile_seconds + $(/bin/date +%s) - compile_start)); compile_start=0
    : > "$root/completed/$component"
    say "[$component_index/$component_total] Completed $key $version"
done < "$root/order.txt"
say "Checking executables: native smoke tests and static dependency audit"
. "$root/modules/verify-build.sh"
