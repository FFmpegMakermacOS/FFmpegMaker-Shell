# Keep partial downloads on RAM and check the archive before unpacking it.

# Let curl show download progress without a pipeline that could hide its exit status.
download_url() {
    download_target=$1; download_address=$2; shift 2
    helper guard || return $?
    say "  Downloading ${key:-release metadata} ${version:-}"
    download_name=${download_address##*/}
    [ -n "$download_name" ] || download_name=${download_target##*/}
    say "    File: $download_name"
    say "    URL: $download_address"
    say "    RAM destination: $download_target"
    helper quote /usr/bin/curl --output "$download_target" "$download_address" >> "$root/build.log"
    /usr/bin/curl --disable --fail --location --proto '=https' --proto-redir '=https' \
        --progress-bar --retry 3 --connect-timeout 30 "$@" --output "$download_target" "$download_address" || {
        download_status=$?
        say "ERROR: download failed (exit $download_status): $download_address"
        return "$download_status"
    }
}
fetch() {
    archive=$root/downloads/$key.tar
    if [ ! -f "$archive" ] || [ ! -f "$root/downloads/$key.sha256" ]; then
        part=$archive.part
        if ! download_url "$part" "$url" --max-time 1800 --speed-time 90 --speed-limit 1024; then
            case $url in
                https://downloads.xiph.org/releases/*)
                    mirror=https://ftp.osuosl.org/pub/xiph/releases/${url#https://downloads.xiph.org/releases/}
                    download_url "$part" "$mirror" --max-time 1800;;
                *) return 1;;
            esac
        fi
        mv "$part" "$archive"
    else
        say "  Reusing downloaded archive: $key $version"
    fi
    say "  Verifying archive and extracting $key $version on RAM"
    helper source "$key" "$archive" > "$root/source-path"
    src=$(cat "$root/source-path")
}
