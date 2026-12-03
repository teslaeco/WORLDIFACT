set -euo pipefail
umask 077
expected_pod=$1
deadline=$2
owner_key=$3
[[ $expected_pod == rivlq09il68ufe && $deadline =~ ^[0-9]{10}$ ]]
[[ $deadline -gt $(date +%s) ]]
grep -Fzxq "RUNPOD_POD_ID=$expected_pod" /proc/1/environ
# runpodctl uses the provider-issued, pod-scoped service identity.
if [[ -z ${RUNPOD_API_KEY:-} ]]; then
    while IFS= read -r -d '' pair; do
        case "$pair" in RUNPOD_API_KEY=*) export RUNPOD_API_KEY="${pair#*=}"; break;; esac
    done </proc/1/environ
    unset pair
fi
test -n "${RUNPOD_API_KEY:-}"
command -v runpodctl >/dev/null
test -s /etc/ssh/ssh_host_ed25519_key.pub
state=/run/worldifact-owner-gpu
install -d -m 700 "$state" /root/.ssh
touch /root/.ssh/authorized_keys
chmod 600 /root/.ssh/authorized_keys
grep -Fqx "$owner_key" /root/.ssh/authorized_keys || printf '%s\n' "$owner_key" >> /root/.ssh/authorized_keys
nohup bash -c '
    seconds=$(( $1 - $(date +%s) ))
    if (( seconds > 0 )); then sleep "$seconds"; fi
    until runpodctl stop pod "$2" >/dev/null 2>&1; do sleep 15; done
' worldifact "$deadline" "$expected_pod" >"$state/watch.log" 2>&1 </dev/null &
pid=$!
kill -0 "$pid"
printf '%s %s\n' "$pid" "$deadline" >"$state/watchdog"
cut -d' ' -f1,2 /etc/ssh/ssh_host_ed25519_key.pub
