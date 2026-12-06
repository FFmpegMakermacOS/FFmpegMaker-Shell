# Show the current step without flooding the terminal with compiler output.

# Compiler details stay in build.log on RAM.
say() { printf '%s\n' "$*" | /usr/bin/tee -a "$root/build.log"; }
run() {
    helper guard || return $?
    phase='Running build step'
    case ${1##*/} in
        cmake) case ${2:-} in --build) phase=Compiling;; --install) phase=Installing;; *) phase=Configuring;; esac;;
        make|gmake) case " $* " in *' install '*) phase=Installing;; *) phase=Compiling;; esac;;
        ninja) case " $* " in *' install '*) phase=Installing;; *) phase=Compiling;; esac;;
        dash|sh) phase=Configuring;;
        autoreconf) phase='Generating configure scripts';;
        python3) phase=Configuring;;
        xcodebuild) phase='Compiling Xcode target';;
        libtool) phase='Combining static libraries';;
        ffmpeg|ffprobe|env) phase='Testing executable';;
        clang|clang++) phase='Compiling test helper';;
    esac
    say "  $phase: ${key:-build} ${version:-}"
    helper quote "$@" >> "$root/build.log" || return $?
    command_started=$(/bin/date +%s)
    "$@" </dev/null >> "$root/build.log" 2>&1 &
    command_pid=$!
    progress_ticks=0
    while kill -0 "$command_pid" 2>/dev/null; do
        /bin/sleep 1
        progress_ticks=$((progress_ticks + 1))
        if [ "$((progress_ticks % 15))" -eq 0 ]; then
            # Keep heartbeat text out of compiler output mid-line.
            printf "    %s %s... %ss elapsed\n" "$phase" "${key:-build}" "$(( $(/bin/date +%s) - command_started ))"
        fi
    done
    # Waiting for the child gives us its real exit status after the progress loop ends.
    command_status=0
    wait "$command_pid" || command_status=$?
    if [ "$command_status" -ne 0 ]; then
        say "ERROR: $phase ${key:-build} failed (exit $command_status). Last log lines:"
        /usr/bin/tail -n 20 "$root/build.log" >&2
        return "$command_status"
    fi
}
