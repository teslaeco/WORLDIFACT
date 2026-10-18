#!/usr/bin/env bash
# Disposable Runpod container only. Control-plane authentication and termination
# belong to the independent owner controller, never to this recording container.
set -Eeuo pipefail
umask 077
# Runpod automatically supplies a Pod-scoped key. The controller never sends
# its account key here. Neither credential is needed by dependencies or capture.
unset RUNPOD_API_KEY

readonly FILM_ROOT=/workspace/cube-film
readonly CHESS_SHA=ad46c61e27ab82a9f6471bee184e8bd4f151e9e5
readonly CHESS_REMOTE=https://github.com/teslaeco/Cube-Chess-512-AI-Open-Source-3D-Chess-Engine-Autonomous-AI-Game-Developer.git
readonly BOOTSTRAP_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
readonly RECORDER_SOURCE="${1:-${BOOTSTRAP_DIR}/record-original-demo-gpu.mjs}"

fail() { printf 'CUBE_FILM_%s\n' "$1" >&2; exit 1; }
stage() {
    printf '%s CUBE_FILM_%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1"
    if [[ -d "$FILM_ROOT/recordings" ]]; then
        printf '%s\n' "$1" > "$FILM_ROOT/recordings/last-stage.txt"
    fi
}
sanitize_log() {
    # Preserve command diagnostics without recording bearer tokens or common
    # credential assignments. No environment or provider metadata is dumped.
    sed -u -E \
        -e 's/(Bearer[[:space:]]+)[^[:space:]",;]+/\1[REDACTED]/Ig' \
        -e "s/((RUNPOD_API_KEY|OPENAI_API_KEY|HF_TOKEN|HUGGING_FACE_HUB_TOKEN|GITHUB_TOKEN|GH_TOKEN|AWS_SECRET_ACCESS_KEY|AWS_SESSION_TOKEN|CLOUDFLARE_API_TOKEN)[[:space:]\"'=:]{1,8})[^[:space:]\"',;]+/\\1[REDACTED]/Ig" \
        -e 's/(sk-[[:alnum:]_-]{12,}|hf_[[:alnum:]_-]{12,}|gh[pousr]_[[:alnum:]_-]{12,}|github_pat_[[:alnum:]_-]{12,}|rpa_[[:alnum:]_-]{12,})/[REDACTED]/g'
}

[[ "${CUBE_FILM_DISPOSABLE_POD:-}" == 1 ]] || fail DISPOSABLE_POD_MARKER_REQUIRED
[[ "$(id -u)" == 0 && "$(uname -m)" == x86_64 ]] || fail ROOT_X86_64_CONTAINER_REQUIRED
[[ -f "$RECORDER_SOURCE" && ! -L "$RECORDER_SOURCE" ]] || fail RECORDER_SOURCE_MISSING
[[ -z "${OPENAI_API_KEY+x}" ]] || fail UNEXPECTED_OPENAI_CREDENTIAL_INSIDE_POD_REFUSED

# This bounds process time; it does not terminate the provider's billed Pod.
if [[ "${CUBE_FILM_TIMEOUT_WRAPPED:-}" != 1 ]]; then
    exec timeout --signal=TERM --kill-after=20s 900s \
        env CUBE_FILM_TIMEOUT_WRAPPED=1 bash "${BASH_SOURCE[0]}" "$RECORDER_SOURCE"
fi

mkdir -p "$FILM_ROOT/recordings/diagnostics"
exec 9>"$FILM_ROOT/runtime.lock"
flock --nonblock 9 || fail RECORDING_RUNTIME_ALREADY_ACTIVE
[[ ! -e "$FILM_ROOT/recordings/runtime-complete.json" ]] || fail COMPLETED_RECORDING_ALREADY_PRESENT
# Credential removal/checks above precede logging. Filter before tee so neither
# the persistent artifact nor the SSH output receives unfiltered diagnostics.
exec > >(sanitize_log | tee -a "$FILM_ROOT/recordings/diagnostics/bootstrap.log") 2>&1
readonly FILM_STARTED="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
XORG_PID=''
WINDOW_MANAGER_PID=''
finish() {
    local result=$?
    trap - EXIT
    if [[ -n "$WINDOW_MANAGER_PID" ]]; then
        kill -TERM "$WINDOW_MANAGER_PID" 2>/dev/null || true
        timeout 3s tail --pid="$WINDOW_MANAGER_PID" -f /dev/null || kill -KILL "$WINDOW_MANAGER_PID" 2>/dev/null || true
        wait "$WINDOW_MANAGER_PID" 2>/dev/null || true
    fi
    if [[ -n "$XORG_PID" ]]; then
        kill -TERM "$XORG_PID" 2>/dev/null || true
        timeout 5s tail --pid="$XORG_PID" -f /dev/null || kill -KILL "$XORG_PID" 2>/dev/null || true
        wait "$XORG_PID" 2>/dev/null || true
    fi
    printf '%s\n' "$result" > "$FILM_ROOT/recordings/bootstrap-exit-code.txt"
    # Keep last-stage.txt at the last actual work stage, especially on failure.
    printf '%s CUBE_FILM_BOOTSTRAP_FINISHED exit=%s POD_TERMINATION_REQUIRED_BY_CONTROLLER\n' \
        "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$result"
    exit "$result"
}
trap finish EXIT
trap 'exit 143' TERM HUP
trap 'exit 130' INT

stage VALIDATE_ASSIGNED_NVIDIA_DEVICE
[[ -c /dev/nvidiactl ]] || fail ASSIGNED_NVIDIA_DEVICE_MISSING

stage INSTALL_SYSTEM_DEPENDENCIES
export DEBIAN_FRONTEND=noninteractive
timeout --kill-after=10s 360s apt-get -o Acquire::Retries=2 -o Acquire::http::Timeout=30 update \
    > "$FILM_ROOT/recordings/diagnostics/apt-update.log" 2>&1
timeout --kill-after=10s 360s apt-get install -y --no-install-recommends \
    ca-certificates curl git xz-utils zstd python3 nodejs npm ffmpeg \
    xserver-xorg-core xauth x11-utils x11-xserver-utils mesa-utils openbox \
    libglvnd0 libgl1 libegl1 libgles2 libglx0 libopengl0 libgbm1 \
    fonts-liberation fonts-dejavu-core dbus-x11 \
    > "$FILM_ROOT/recordings/diagnostics/apt-install.log" 2>&1
node --input-type=module -e 'if(Number(process.versions.node.split(".")[0])<18)process.exit(1)' \
    || fail NODE_18_OR_NEWER_REQUIRED

stage PREPARE_ASSIGNED_NVIDIA_XORG
python3 "$BOOTSTRAP_DIR/prepare_xorg.py" "$FILM_ROOT" "$BOOTSTRAP_DIR/xorg.conf.in" 2>&1 \
    | sanitize_log | tee "$FILM_ROOT/recordings/diagnostics/prepare-xorg.log"
export DISPLAY=:99
export XAUTHORITY="$FILM_ROOT/.Xauthority"
export __GLX_VENDOR_LIBRARY_NAME=nvidia
export __GL_SYNC_TO_VBLANK=0
export __GL_SHADER_DISK_CACHE=1
export __GL_SHADER_DISK_CACHE_PATH="$FILM_ROOT/shader-cache"
export XDG_RUNTIME_DIR="$FILM_ROOT/xdg-runtime"
mkdir -p "$XDG_RUNTIME_DIR" "$FILM_ROOT/shader-cache" "$FILM_ROOT/xorg.conf.d"
chmod 700 "$XDG_RUNTIME_DIR"
touch "$XAUTHORITY"
FILM_X_COOKIE="$(python3 -c 'import secrets; print(secrets.token_hex(16))')"
xauth -f "$XAUTHORITY" add "$DISPLAY" . "$FILM_X_COOKIE"
unset FILM_X_COOKIE
Xorg "$DISPLAY" -config "$FILM_ROOT/xorg.conf" -configdir "$FILM_ROOT/xorg.conf.d" \
    -noreset -nolisten tcp -novtswitch -sharevts -auth "$XAUTHORITY" \
    -logfile "$FILM_ROOT/recordings/diagnostics/Xorg.log" > "$FILM_ROOT/recordings/diagnostics/xorg-process.log" 2>&1 &
XORG_PID=$!
for (( FILM_CHECK=0; FILM_CHECK<30; FILM_CHECK++ )); do
    kill -0 "$XORG_PID" 2>/dev/null || fail NVIDIA_XORG_EXITED
    if timeout 2s xdpyinfo -display "$DISPLAY" > "$FILM_ROOT/recordings/xdpyinfo.txt" 2>/dev/null; then
        break
    fi
    sleep 1
done
timeout 10s xdpyinfo -display "$DISPLAY" > "$FILM_ROOT/recordings/xdpyinfo.txt"
timeout 20s glxinfo -B > "$FILM_ROOT/recordings/glxinfo.txt" 2>&1
python3 - "$FILM_ROOT/recordings" <<'PY'
from pathlib import Path
import re
import sys
p = Path(sys.argv[1])
screen = (p / 'xdpyinfo.txt').read_text()
glx = (p / 'glxinfo.txt').read_text()
if not re.search(r'dimensions:\s+1920x1080 pixels', screen):
    raise SystemExit('XORG_NOT_1920_BY_1080')
if not re.search(r'depth of root window:\s+24 planes', screen):
    raise SystemExit('XORG_ROOT_DEPTH_NOT_24')
if 'direct rendering: Yes' not in glx:
    raise SystemExit('XORG_DIRECT_RENDERING_REQUIRED')
if not re.search(r'OpenGL (?:core profile )?renderer string:.*NVIDIA', glx, re.I):
    raise SystemExit('NVIDIA_OPENGL_RENDERER_NOT_CONFIRMED')
if re.search(r'SwiftShader|llvmpipe|softpipe|Software Rasterizer', glx, re.I):
    raise SystemExit('SOFTWARE_OPENGL_RENDERER_REFUSED')
print('NVIDIA_GLX_1920_1080_DEPTH24_VERIFIED', flush=True)
PY
xset s off
xset s noblank

stage START_FULLSCREEN_WINDOW_MANAGER
# Chromium's native fullscreen bounds require an X11 window manager. Starting
# Openbox directly adds no desktop session or autostart applications.
XDG_CACHE_HOME="$FILM_ROOT/window-manager-cache" openbox --sm-disable \
    > "$FILM_ROOT/recordings/diagnostics/openbox.log" 2>&1 &
WINDOW_MANAGER_PID=$!
FILM_WM_READY=0
for (( FILM_CHECK=0; FILM_CHECK<20; FILM_CHECK++ )); do
    kill -0 "$WINDOW_MANAGER_PID" 2>/dev/null || fail WINDOW_MANAGER_EXITED
    FILM_WM_ROOT="$(timeout 2s xprop -root _NET_SUPPORTING_WM_CHECK 2>/dev/null)" || FILM_WM_ROOT=''
    if [[ "$FILM_WM_ROOT" =~ 0x[0-9a-fA-F]+ ]]; then
        FILM_WM_ID="${BASH_REMATCH[0]}"
        FILM_WM_NAME="$(timeout 2s xprop -id "$FILM_WM_ID" _NET_WM_NAME 2>/dev/null)" || FILM_WM_NAME=''
        if [[ "$FILM_WM_NAME" == *'"Openbox"'* ]]; then
            printf '%s\n' "$FILM_WM_ROOT" "$FILM_WM_NAME" \
                > "$FILM_ROOT/recordings/window-manager.txt"
            FILM_WM_READY=1
            break
        fi
    fi
    sleep 0.25
done
[[ "$FILM_WM_READY" == 1 ]] || fail WINDOW_MANAGER_NOT_READY
stage FULLSCREEN_WINDOW_MANAGER_READY

stage FETCH_PINNED_PUBLIC_CHESS
if [[ ! -d "$FILM_ROOT/source/.git" ]]; then
    [[ ! -e "$FILM_ROOT/source" ]] || fail SOURCE_DIRECTORY_ALREADY_EXISTS
    git init --quiet "$FILM_ROOT/source"
    git -C "$FILM_ROOT/source" remote add origin "$CHESS_REMOTE"
    GIT_TERMINAL_PROMPT=0 timeout --kill-after=10s 180s \
        git -C "$FILM_ROOT/source" -c credential.helper= fetch --quiet --depth=1 origin "$CHESS_SHA"
    git -C "$FILM_ROOT/source" checkout --quiet --detach FETCH_HEAD
fi
[[ "$(git -C "$FILM_ROOT/source" rev-parse HEAD)" == "$CHESS_SHA" ]] || fail CHESS_COMMIT_MISMATCH
git -C "$FILM_ROOT/source" diff --exit-code --quiet
git -C "$FILM_ROOT/source" diff --cached --exit-code --quiet
cd "$FILM_ROOT/source"

stage INSTALL_LOCKED_RECORDER_DEPENDENCIES
export PLAYWRIGHT_BROWSERS_PATH="$FILM_ROOT/playwright-browsers"
export npm_config_audit=false
export npm_config_fund=false
export npm_config_update_notifier=false
export npm_config_fetch_retries=2
export npm_config_fetch_timeout=60000
timeout --kill-after=10s 180s npm ci --no-audit --no-fund \
    > "$FILM_ROOT/recordings/diagnostics/npm-ci.log" 2>&1
timeout --kill-after=10s 240s node node_modules/playwright/cli.js install --with-deps chromium \
    > "$FILM_ROOT/recordings/diagnostics/playwright-install.log" 2>&1
[[ ! -e scripts/record-original-demo-gpu.mjs ]] || fail GPU_RECORDER_PATH_ALREADY_EXISTS
install -m 0600 "$RECORDER_SOURCE" scripts/record-original-demo-gpu.mjs
node --check scripts/record-original-demo-gpu.mjs
export CUBE_RECORD_OUTPUT_DIR="$FILM_ROOT/recordings"
export CUBE_RECORD_CAMERA=side
export CUBE_FILM_SOURCE_SHA="$CHESS_SHA"

stage RECORD_AUTHENTIC_STARTUP_DEMO
timeout --signal=TERM --kill-after=15s 180s node scripts/record-original-demo-gpu.mjs

stage VERIFY_RUNTIME_DELIVERY
python3 - "$FILM_ROOT" "$FILM_STARTED" "$CHESS_SHA" <<'PY'
import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys
root = Path(sys.argv[1])
output = root / 'recordings'
videos = list(output.glob('*.mp4'))
if len(videos) != 1 or videos[0].stat().st_size < 100_000:
    raise SystemExit('SINGLE_NONEMPTY_RECORDING_REQUIRED')
video = videos[0]
if video.name != 'Cube_Chess_512_AI_Original_Demo_GPU_1080p.mp4':
    raise SystemExit('FINAL_RECORDING_FILENAME_MISMATCH')
probe = json.loads(subprocess.check_output([
    'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
    'stream=codec_name,width,height,r_frame_rate,nb_frames:format=duration',
    '-of', 'json', str(video),
], text=True, timeout=20))
stream = probe['streams'][0]
if (stream['width'], stream['height']) != (1920, 1080):
    raise SystemExit('RECORDING_MUST_BE_FULL_HD')
if not 29.8 <= float(probe['format']['duration']) <= 31.2:
    raise SystemExit('RECORDING_DURATION_OUT_OF_BOUNDS')
report = {
    'status': 'COMPLETE',
    'sourceCommit': sys.argv[3],
    'sourceTree': subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], text=True).strip(),
    'startedAt': sys.argv[2],
    'completedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'nodeVersion': subprocess.check_output(['node', '--version'], text=True).strip(),
    'recorderSha256': hashlib.file_digest((root / 'source/scripts/record-original-demo-gpu.mjs').open('rb'), 'sha256').hexdigest(),
    'video': {'name': video.name, 'bytes': video.stat().st_size, 'sha256': hashlib.file_digest(video.open('rb'), 'sha256').hexdigest(), 'ffprobe': probe},
    'nvidia': json.loads((output / 'nvidia-runtime.json').read_text()),
    'podDeleted': False,
    'billingTermination': 'REQUIRED_FROM_INDEPENDENT_CONTROLLER',
}
(output / 'runtime-complete.json').write_text(json.dumps(report, indent=2) + '\n')
print('RECORDING_DELIVERY_VERIFIED', flush=True)
PY
