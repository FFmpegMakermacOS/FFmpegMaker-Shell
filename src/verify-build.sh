# Check the output before calling the build complete. Keep test files on RAM too.

# Native smoke tests and final output audit.
group=Libraries; key=ffmpeg; select_env
if [ "$host_arch" = "$FFM_ARCH" ]; then
    run "$prefix/bin/ffmpeg" -nostdin -y -f lavfi -i color=c=blue:s=64x64:r=1 -frames:v 1 -c:v mpeg4 "$root/build/smoke.mkv"
    run "$prefix/bin/ffmpeg" -nostdin -v error -i "$root/build/smoke.mkv" -f null -
    if [ "$FFM_PROBE" = 1 ]; then run "$prefix/bin/ffprobe" -v error -show_streams "$root/build/smoke.mkv"; fi
    if grep -qx libsoxr "$root/order.txt"; then
        run "$prefix/bin/ffmpeg" -nostdin -v error -f lavfi -i sine=frequency=1000:sample_rate=44100:duration=0.1 -af aresample=48000:resampler=soxr -f null -
    fi
    if grep -qx libplacebo "$root/order.txt"; then
        # Metal ignores HOME/TMPDIR for its shader cache. A test-only initializer
        # selects RAM before Metal creates a device. It is never linked into or
        # distributed with FFmpeg; the sandbox remains the final write boundary.
        mkdir -p "$root/cache/metal"
        cat > "$root/build/metal-test-cache.c" <<'METAL_CACHE_C'
#include <CoreFoundation/CoreFoundation.h>
#include <dlfcn.h>
#include <stdio.h>
#include <unistd.h>
__attribute__((constructor)) static void ram_metal_cache(void) {
    void *metal = dlopen("/System/Library/Frameworks/Metal.framework/Metal", RTLD_NOW);
    void (*set_path)(CFStringRef) = metal ? dlsym(metal, "MTLSetShaderCachePath") : NULL;
    CFStringRef (*get_path)(void) = metal ? dlsym(metal, "MTLGetShaderCachePath") : NULL;
    CFStringRef path = CFSTR("/Volumes/tempdisk/cache/metal");
    if (!set_path || !get_path) {
        fputs("Metal RAM cache API unavailable; runtime test stopped.\n", stderr);
        _exit(78);
    }
    set_path(path);
    CFStringRef actual = get_path();
    if (!actual || !CFEqual(path, actual)) {
        fputs("Metal did not accept the RAM cache; runtime test stopped.\n", stderr);
        _exit(78);
    }
}
METAL_CACHE_C
        run "$CC" -dynamiclib -arch "$host_arch" -isysroot "$SDKROOT" -mmacosx-version-min=13.0 -framework CoreFoundation "$root/build/metal-test-cache.c" -o "$root/build/metal-test-cache.dylib"
        run /usr/bin/env "DYLD_INSERT_LIBRARIES=$root/build/metal-test-cache.dylib" "$prefix/bin/ffmpeg" -nostdin -y -init_hw_device vulkan=vk -filter_hw_device vk -f lavfi -i testsrc2=s=64x64:r=1 -vf libplacebo=w=32:h=32:deband=true -frames:v 1 -c:v ffv1 "$root/build/libplacebo-smoke.mkv"
        run "$prefix/bin/ffmpeg" -nostdin -v error -i "$root/build/libplacebo-smoke.mkv" -f null -
    fi
else printf 'Cross-compiled output: runtime testing on an Intel Mac is still required.\n'; fi
helper audit > "$root/audit-output"
cat "$root/audit-output" >> "$root/build.log"
say "Dependency checks passed. Full report: $root/results/linkage-audit.txt"
helper summary > "$root/summary-output"
/usr/bin/tee -a "$root/build.log" < "$root/summary-output"
