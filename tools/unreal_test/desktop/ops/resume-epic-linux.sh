#!/usr/bin/env bash
# Oracle operator command for the recorded Linux Epic Launcher build.
# Pass the .deb, installed .tar.gz, private SSH config, host alias and expected pod ID.
set -euo pipefail
umask 077

deb_sha=07da6304917433e30be93200090963299626d7065425acacfb8f979bed2898f7
tar_sha=4008a1815fb984f0d916d30e4c48f5229c0ac57e55a2e157b0a8dabaf187ba54
viewer_sha=19d484c0c74b8313248449e64720042aac20a132e2e8afffdf8543f599a642a6
remote_dir=/workspace/worldifact-epic-test/restore-owner

check_file() {
    [[ -f $1 ]] && [[ $(sha256sum -- "$1" | cut -d' ' -f1) == "$2" ]]
}

check_pod() {
    python3 - "$1" <<'PY'
from pathlib import Path
import sys
expected = b"RUNPOD_POD_ID=" + sys.argv[1].encode("ascii")
if expected not in Path("/proc/1/environ").read_bytes().split(b"\0"):
    sys.exit("Pod identity mismatch; check the RunPod connection details.")
PY
}

launch_local() {
    local state=/home/ubuntu/.worldifact-launcher-test
    local cookie=$state/Xauthority
    install -d -m 700 -o ubuntu -g ubuntu "$state" "$state/runtime"
    local -a as_user=(runuser -u ubuntu -- env HOME=/home/ubuntu DISPLAY=:83 XAUTHORITY="$cookie" XDG_RUNTIME_DIR="$state/runtime")
    if ! "${as_user[@]}" xdpyinfo >/dev/null 2>&1; then
        if [[ -S /tmp/.X11-unix/X83 || -f /tmp/.X83-lock ]]; then
            echo 'Display :83 is already reserved and cannot be authenticated.' >&2
            return 1
        fi
        install -d -m 1777 /tmp/.X11-unix
        "${as_user[@]}" sh -eu -c 'umask 077; touch "$XAUTHORITY"; xauth -f "$XAUTHORITY" add "$DISPLAY" . "$(mcookie)"'
        "${as_user[@]}" sh -c 'exec nohup Xvfb :83 -auth "$XAUTHORITY" -nolisten tcp -screen 0 1360x800x24' </dev/null >"$state/xvfb-resume.log" 2>&1 9>&- &
        for _ in {1..50}; do
            "${as_user[@]}" xdpyinfo >/dev/null 2>&1 && break
            sleep 0.2
        done
        "${as_user[@]}" xdpyinfo >/dev/null
    fi
    visible() {
        "${as_user[@]}" xdotool search --onlyvisible --name '^Epic Games Launcher$' >/dev/null 2>&1
    }
    if ! visible; then
        "${as_user[@]}" sh -c 'exec nohup dbus-run-session -- /usr/bin/EpicGamesLauncher' </dev/null >"$state/launcher-resume.log" 2>&1 9>&- &
        for _ in {1..80}; do
            visible && break
            sleep 0.25
        done
    fi
    visible || { echo "Epic window did not open; inspect the private logs in $state" >&2; return 1; }
    dpkg-query -W -f='Epic Games Launcher ${Version} · DISPLAY=:83\n' epic-games-launcher
}

ensure_browser() {
    if ! command -v firefox >/dev/null || ! command -v xdg-open >/dev/null || ! command -v x11vnc >/dev/null || ! command -v websockify >/dev/null; then
        # Mozilla's signed Debian package avoids a Snap dependency inside RunPod.
        export DEBIAN_FRONTEND=noninteractive
        apt-get -q -o DPkg::Lock::Timeout=120 update
        apt-get -q -o DPkg::Lock::Timeout=120 install -y --no-install-recommends ca-certificates curl gnupg
        local key
        key=$(mktemp)
        curl -fsSL --proto '=https' https://packages.mozilla.org/apt/repo-signing-key.gpg -o "$key"
        local fingerprint
        fingerprint=$(gpg --batch --show-keys --with-colons "$key" | awk -F: '$1=="fpr" && !seen++ {print $10}')
        [[ $fingerprint == 35BAA0B33E9EB396F59CA838C0BA5CE6DC6315A3 ]] || { rm -f "$key"; return 1; }
        install -d -m 755 /etc/apt/keyrings
        install -m 644 "$key" /etc/apt/keyrings/packages.mozilla.org.asc
        rm -f "$key"
        printf '%s\n' 'deb [signed-by=/etc/apt/keyrings/packages.mozilla.org.asc] https://packages.mozilla.org/apt mozilla main' > /etc/apt/sources.list.d/worldifact-mozilla.list
        printf '%s\n' 'Package: firefox*' 'Pin: origin packages.mozilla.org' 'Pin-Priority: 1001' > /etc/apt/preferences.d/worldifact-mozilla
        apt-get -q -o DPkg::Lock::Timeout=120 update
        apt-get -q -o DPkg::Lock::Timeout=120 install -y --no-install-recommends firefox xdg-utils x11vnc websockify
    fi
    local state=/home/ubuntu/.worldifact-launcher-test
    local -a user_env=(runuser -u ubuntu -- env HOME=/home/ubuntu DISPLAY=:83 XAUTHORITY="$state/Xauthority" XDG_RUNTIME_DIR="$state/runtime")
    if ! "${user_env[@]}" xdotool search --onlyvisible --class 'firefox' >/dev/null 2>&1; then
        "${user_env[@]}" xdg-mime default firefox.desktop x-scheme-handler/http x-scheme-handler/https
        "${user_env[@]}" xdg-mime default epic-games-launcher.desktop x-scheme-handler/com.epicgames.launcher
        "${user_env[@]}" sh -c 'exec nohup dbus-run-session -- firefox --no-remote --new-instance --private-window https://www.unrealengine.com/en-US/linux' </dev/null >"$state/firefox-resume.log" 2>&1 9>&- &
        for _ in {1..80}; do
            "${user_env[@]}" xdotool search --onlyvisible --class 'firefox' >/dev/null 2>&1 && break
            sleep 0.25
        done
    fi
    "${user_env[@]}" xdotool search --onlyvisible --class 'firefox' >/dev/null
}

restore_viewer() {
    local target=/workspace/worldifact-private-ui
    local bundle="$remote_dir/viewer.tar.gz"
    check_file "$bundle" "$viewer_sha" || { echo 'Invalid private viewer bundle.' >&2; return 1; }
    python -c 'import jupyter_server, cryptography' || { echo 'Private viewer requires the RunPod Jupyter image with cryptography.' >&2; return 1; }
    ensure_browser
    if [[ -e "$target" ]]; then
        # Do not overwrite a possibly active operator session with a different release.
        [[ -f "$target/activate.py" && -f "$target/start-private-viewer.sh" ]]
        local archive_hash actual_hash
        for filename in activate.py start-private-viewer.sh; do
            archive_hash=$(tar -xzOf "$bundle" "worldifact-private-ui/$filename" | sha256sum | cut -d' ' -f1)
            actual_hash=$(sha256sum "$target/$filename" | cut -d' ' -f1)
            [[ $actual_hash == "$archive_hash" ]] || { echo "Existing viewer version differs; operator must review $filename." >&2; return 1; }
        done
        if python "$target/activate.py" --verify-only; then return; fi
    else
        local staging
        staging=$(mktemp -d "$remote_dir/viewer.XXXXXXXX")
        tar -xzf "$bundle" -C "$staging"
        [[ -f "$staging/worldifact-private-ui/activate.py" && -f "$staging/worldifact-private-ui/start-private-viewer.sh" ]]
        chmod 700 "$staging/worldifact-private-ui"
        mv -T "$staging/worldifact-private-ui" "$target"
        rmdir "$staging"
    fi
    DISPLAY=:83 XAUTHORITY=/home/ubuntu/.worldifact-launcher-test/Xauthority bash "$target/start-private-viewer.sh" 9>&-
    python "$target/activate.py" --verify-only
}

restore_on_pod() {
    check_pod "$1"
    [[ $(id -u) == 0 && $(dpkg --print-architecture) == amd64 ]]
    cd "$remote_dir"
    exec 9>launcher.lock
    flock -w 120 9
    check_file installer.deb "$deb_sha" && check_file installed.tar.gz "$tar_sha" || { echo 'Archive integrity check failed.' >&2; return 1; }
    local install_needed=0 cmd
    for cmd in Xvfb xauth xdotool xdpyinfo dbus-run-session; do
        command -v "$cmd" >/dev/null || install_needed=1
    done
    if [[ $(dpkg-query -W -f='${db:Status-Abbrev} ${Version}' epic-games-launcher 2>/dev/null || :) != 'ii  0.126.0+gcd2ec5e' ]] || (( install_needed )); then
        install_needed=1
        export DEBIAN_FRONTEND=noninteractive
        apt-get -q -o DPkg::Lock::Timeout=120 update
        apt-get -q -o DPkg::Lock::Timeout=120 install -y --no-install-recommends ./installer.deb xvfb xauth xdotool dbus-x11 x11-utils
    fi
    # All eight entries of this checksum-pinned archive came from dpkg's installed-file manifest.
    if (( install_needed )) || ! (cd / && md5sum --quiet -c /var/lib/dpkg/info/epic-games-launcher.md5sums 2>/dev/null); then
        tar -C / -xzf installed.tar.gz
    fi
    (cd / && md5sum --quiet -c /var/lib/dpkg/info/epic-games-launcher.md5sums)
    launch_local
    if [[ ${2:-} == desktop ]]; then restore_viewer; fi
}

if [[ ${1:-} == --on-pod ]]; then
    [[ $# == 2 || $# == 3 ]]
    restore_on_pod "$2" "${3:-}"
    exit
fi
if [[ $# != 5 && $# != 6 ]]; then
    echo 'Usage: resume-epic-linux.sh INSTALLER.deb INSTALLED.tar.gz SSH_CONFIG HOST_ALIAS POD_ID [VIEWER.tar.gz]' >&2
    exit 2
fi
deb=$1
archive=$2
config=$3
alias=$4
pod=$5
[[ $alias =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ && $pod =~ ^[A-Za-z0-9]+$ ]]
check_file "$deb" "$deb_sha" && check_file "$archive" "$tar_sha" || { echo 'Incorrect Oracle archive.' >&2; exit 1; }
sshopts=(-F "$config" -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=10)
target=(ssh "${sshopts[@]}" "$alias")
# Verify pod identity before transferring anything; keep all artifacts owner-only.
"${target[@]}" "bash -s -- $pod" <<< "set -eu; $(declare -f check_pod); check_pod \"\$1\"; install -d -m 700 $remote_dir"
stage=$("${target[@]}" "mktemp -d '$remote_dir/stage.XXXXXXXX'")
[[ $stage =~ ^/workspace/worldifact-epic-test/restore-owner/stage\.[a-zA-Z0-9]+$ ]]
cleanup() { "${target[@]}" "rm -rf -- '$stage'" >/dev/null || :; }
trap cleanup EXIT
copy_verified() {
    local src=$1 name=$2 sha=$3
    if "${target[@]}" "cd '$remote_dir' && test -f '$name' && echo '$sha  $name' | sha256sum -c --status -"; then return; fi
    scp "${sshopts[@]}" "$src" "$alias:$stage/$name"
    "${target[@]}" "cd '$stage' && echo '$sha  $name' | sha256sum -c --status - && mv '$name' '$remote_dir/$name'"
}
copy_verified "$deb" installer.deb "$deb_sha"
copy_verified "$archive" installed.tar.gz "$tar_sha"
mode=launcher
if [[ -n ${6:-} ]]; then
    check_file "$6" "$viewer_sha" || { echo 'Incorrect Oracle desktop archive.' >&2; exit 1; }
    copy_verified "$6" viewer.tar.gz "$viewer_sha"
    mode=desktop
fi
scp "${sshopts[@]}" "$0" "$alias:$stage/resume.sh"
"${target[@]}" "bash '$stage/resume.sh' --on-pod '$pod' '$mode'"
