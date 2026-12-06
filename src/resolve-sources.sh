# Resolve moving release names once so a resumed build uses the same sources.

if [ "$FFM_VERSION" = latest ]; then
    printf 'Looking up the latest stable FFmpeg release on ffmpeg.org...\n'
    download_url "$root/downloads/ffmpeg-releases.html" https://ffmpeg.org/releases/ --max-time 120 || {
        echo 'Cannot determine latest FFmpeg release; stopped without using an older release.' >&2; exit 1;
    }
    FFM_VERSION=$(helper latest-release); export FFM_VERSION
    printf 'Selected stable FFmpeg %s\n' "$FFM_VERSION" | /usr/bin/tee -a "$root/build.log"
fi
helper codec-selection > "$root/build/codec-selection.txt"
while IFS= read -r codec; do
    case $codec in
        x264) metadata='https://code.videolan.org/api/v4/projects/videolan%2Fx264/repository/branches/stable';;
        x265) metadata='https://api.github.com/repos/Multicorewareinc/x265/releases/latest';;
        *) exit 1;;
    esac
    printf 'Looking up latest stable %s source...\n' "$codec"
    download_url "$root/downloads/latest-$codec.json" "$metadata" --max-time 120 || {
        echo "Cannot resolve latest $codec; stopped without an older fallback." >&2; exit 1;
    }
    helper resolve-codec "$codec" > "$root/build/resolved-$codec.sh"
    . "$root/build/resolved-$codec.sh"
    case $codec in
        x264) printf 'Selected x264 stable revision %s\n' "$FFM_X264_REVISION";;
        x265) printf 'Selected x265 release %s\n' "$FFM_X265_VERSION";;
    esac | /usr/bin/tee -a "$root/build.log"
done < "$root/build/codec-selection.txt"
