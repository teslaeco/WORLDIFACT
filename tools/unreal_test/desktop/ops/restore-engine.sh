#!/usr/bin/env bash
# Run on the Oracle archive host after restoring the private desktop.
set -euo pipefail
umask 077
zip_name=Linux_Unreal_Engine_5.8.4.zip
zip_sha=cdff1e0c02010eb4fcf9c38d293cfd0f1afda09272256c146d73db52f570f607
binary_sha=b4c4a63df52b0096c5cc0be7b0e56ea15d4dbfa9aae4b41a2cff2b3250a460ec
base=/workspace/worldifact-epic-test
editor="$base/engines/5.8.4/Engine/Binaries/Linux/UnrealEditor"
desktop=/home/ubuntu/.worldifact-launcher-test

assert_pod() {
    python3 - "$1" <<'PY'
from pathlib import Path
import sys
if b"RUNPOD_POD_ID=" + sys.argv[1].encode("ascii") not in Path("/proc/1/environ").read_bytes().split(b"\0"):
    sys.exit("RunPod identity does not match the requested pod")
PY
    [[ $(id -u) == 0 && $(dpkg --print-architecture) == amd64 ]]
}

engine_present() {
    [[ -x "$editor" ]] &&
        [[ $(sha256sum "$editor" | cut -d' ' -f1) == "$binary_sha" ]] &&
        [[ -s "${editor%/*}/libUnrealEditor-VulkanRHI.so" ]] &&
        python3 - "$base/engines/5.8.4/Engine/Build/Build.version" <<'PY'
import json, sys
with open(sys.argv[1]) as stream:
    meta=json.load(stream)
sys.exit([meta.get(k) for k in ("MajorVersion","MinorVersion","PatchVersion","Changelist")] != [5,8,4,58902052])
PY
}

engine_ready() {
    engine_present && LC_ALL=C ldd "$editor" | awk '/not found/{missing=1} END{exit missing}'
}

project_name() {
    case "$1" in
        microphone) echo WorldifactExport ;;
        coast) echo WorldifactCoast ;;
        *) return 2 ;;
    esac
}

install_engine() {
    engine_ready && return 0
    local cache="$base/editor-cache" dest="$base/engines/5.8.4" stage
    DEBIAN_FRONTEND=noninteractive apt-get -q -o DPkg::Lock::Timeout=120 install -y --no-install-recommends unzip libnss3 libnspr4 vulkan-tools
    engine_ready && return 0
    [[ ! -e "$dest" ]] || { echo "Existing engine failed its build or executable check" >&2; return 1; }
    [[ $(sha256sum "$cache/$zip_name" | cut -d' ' -f1) == "$zip_sha" ]]
    install -d -m 0755 -o ubuntu -g ubuntu "$base/engines"
    stage="$base/engines/.restore-5.8.4"
    if [[ -e "$stage" ]]; then
        [[ -d "$stage" && ! -L "$stage" && -f "$stage/.worldifact-unpack" ]] || return 1
    else
        install -d -m 0700 -o ubuntu -g ubuntu "$stage"
        runuser -u ubuntu -- touch "$stage/.worldifact-unpack"
    fi
    # This publisher ZIP was inspected for unsafe paths and contains no symbolic links.
    runuser -u ubuntu -- unzip -oq "$cache/$zip_name" -d "$stage"
    [[ $(sha256sum "$stage/Engine/Binaries/Linux/UnrealEditor" | cut -d' ' -f1) == "$binary_sha" ]]
    mv -T "$stage" "$dest"
    rm -f -- "$dest/.worldifact-unpack"
    engine_ready
}

install_project() {
    local key=$1 expected=$2 name dest stage archive
    name=$(project_name "$key")
    dest="$base/projects/$key"
    if [[ -s "$dest/$name.uproject" ]]; then return; fi
    [[ ! -e "$dest" ]] || { echo "Existing project directory needs owner review" >&2; return 1; }
    archive="$base/editor-cache/$key.tar.gz"
    [[ $(sha256sum "$archive" | cut -d' ' -f1) == "$expected" ]]
    install -d -m 0755 -o ubuntu -g ubuntu "$base/projects"
    stage=$(runuser -u ubuntu -- mktemp -d "$base/projects/.restore-$key.XXXXXXXX")
    # Host bundles contain only project files and directories. Reject links and special files.
    python3 - "$archive" <<'PY'
import pathlib, sys, tarfile
with tarfile.open(sys.argv[1],"r:gz") as a:
    for m in a:
        p=pathlib.PurePosixPath(m.name)
        if p.is_absolute() or ".." in p.parts or not (m.isfile() or m.isdir()):
            sys.exit("Invalid project archive member")
PY
    runuser -u ubuntu -- tar -xzf "$archive" -C "$stage" --no-same-owner
    [[ -s "$stage/$name.uproject" ]]
    mv -T "$stage" "$dest"
}

open_project() {
    local key=$1 name path title
    name=$(project_name "$key")
    path="$base/projects/$key/$name.uproject"
    title="^$name - Unreal Editor$"
    local -a user=(runuser -u ubuntu -- env HOME=/home/ubuntu DISPLAY=:83 XAUTHORITY="$desktop/Xauthority" XDG_RUNTIME_DIR="$desktop/runtime")
    local -a command=("$editor" "$path" -vulkan -nosplash -nosound)
    if [[ $key == coast ]]; then
        title='^WorldifactCoast \(64-bit Development'
        command=("$base/projects/coast/launch-game.sh")
        [[ -x ${command[0]} ]]
    fi
    "${user[@]}" xdpyinfo >/dev/null
    "${user[@]}" xdotool search --onlyvisible --name "$title" >/dev/null 2>&1 && return 0
    "${user[@]}" sh -c 'exec nohup dbus-run-session -- "$@"' sh "${command[@]}" </dev/null >"$base/editor-cache/$key-start.log" 2>&1 9>&- &
    for _ in {1..150}; do
        "${user[@]}" xdotool search --onlyvisible --name "$title" >/dev/null 2>&1 && return 0
        sleep 2
    done
    echo "The project window did not become visible; see $key-start.log" >&2
    return 1
}

if [[ ${1:-} == --pod ]]; then
    assert_pod "$2"
    exec 9>"$base/editor-cache/engine.lock"
    flock -w 3600 9
    install_engine
    if [[ ${3:-} != '' ]]; then install_project "$3" "$4"; open_project "$3"; fi
    echo "Unreal Engine 5.8.4, build 58902052, verified on $2"
    exit
fi

if [[ $# != 3 && $# != 4 ]]; then
    echo "Usage: restore-engine.sh SSH_CONFIG HOST_ALIAS POD_ID [microphone|coast]" >&2
    exit 2
fi
config=$(realpath "$1")
host=$2
pod=$3
project=${4:-}
[[ $host =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ && $pod =~ ^[a-zA-Z0-9]+$ ]]
[[ ! $project ]] || project_name "$project" >/dev/null
archive_dir=$(cd "$(dirname "$0")" && pwd)
cd "$archive_dir"
exec 8>".restore-$pod.lock"
flock -w 3600 8
options=(-F "$config" -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=12)
ssh_cmd=(ssh "${options[@]}" "$host")
"${ssh_cmd[@]}" "bash -se -- $pod" <<< "$(declare -f assert_pod); assert_pod \"\$1\"; install -d -m 750 -o root -g ubuntu $base/editor-cache"
remote_ready="$(declare -f engine_present); base=$base; editor=$editor; binary_sha=$binary_sha; engine_present"
copy_file() {
    local file=$1 dest=$2 hash=$3
    [[ $(sha256sum "$file" | cut -d' ' -f1) == "$hash" ]]
    if "${ssh_cmd[@]}" "test -f '$base/editor-cache/$dest' && echo '$hash  $base/editor-cache/$dest' | sha256sum -c --status -"; then return; fi
    # The verified alias and account are pinned in the operator SSH configuration.
    local transport
    printf -v transport 'ssh -F %q -o StrictHostKeyChecking=yes -o BatchMode=yes' "$config"
    rsync --partial --append-verify -e "$transport" -- "$file" "$host:$base/editor-cache/$dest.incoming"
    if ! "${ssh_cmd[@]}" "cd '$base/editor-cache' && echo '$hash  $dest.incoming' | sha256sum -c --status -"; then
        rsync --checksum --inplace -e "$transport" -- "$file" "$host:$base/editor-cache/$dest.incoming"
    fi
    "${ssh_cmd[@]}" "cd '$base/editor-cache' && echo '$hash  $dest.incoming' | sha256sum -c --status - && chown root:ubuntu '$dest.incoming' && chmod 640 '$dest.incoming' && mv -- '$dest.incoming' '$dest'"
}
if ! "${ssh_cmd[@]}" bash -s <<< "$remote_ready"; then
    copy_file "$zip_name" "$zip_name" "$zip_sha"
fi
expected=unused
if [[ $project ]]; then
    name=$(project_name "$project")
    if ! "${ssh_cmd[@]}" "test -s '$base/projects/$project/$name.uproject'"; then
        expected=$(cut -d' ' -f1 <"projects/$project.sha256")
        [[ $expected =~ ^[a-f0-9]{64}$ ]]
        copy_file "projects/$project.tar.gz" "$project.tar.gz" "$expected"
    fi
fi
"${ssh_cmd[@]}" "bash -s -- --pod '$pod' '$project' '$expected'" < "$0"
