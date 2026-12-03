#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
if [[ ${YTH_PRIVATE_TEST_BUS:-0} != 1 ]]; then
  exec dbus-run-session -- env YTH_PRIVATE_TEST_BUS=1 bash "$0" "$@"
fi
private=$(mktemp -d /tmp/yth-format-isolation.XXXXXX)
audio_pid=
cleanup() {
  if [[ -n $audio_pid ]]; then
    kill "$audio_pid" 2>/dev/null || true
    wait "$audio_pid" 2>/dev/null || true
  fi
  rm -rf -- "$private"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
mkdir -m 700 "$private/runtime"
export XDG_RUNTIME_DIR="$private/runtime"
export PULSE_SERVER="unix:$private/pulse"
export PULSE_SINK=yth_format_qa
export GSETTINGS_BACKEND=memory
export LIBGL_ALWAYS_SOFTWARE=1
export QT_QPA_PLATFORM=xcb
export XDG_SESSION_TYPE=x11
export YTH_FORMAT_ISOLATED=1
pulseaudio -n --daemonize=no --use-pid-file=no --exit-idle-time=-1 \
  --log-target="file:$private/pulse.log" \
  -L "module-native-protocol-unix socket=$private/pulse auth-anonymous=1" \
  -L "module-null-sink sink_name=yth_format_qa rate=48000 channels=2" &
audio_pid=$!
for ((n=0; n<50; n++)); do
  if pactl info >/dev/null 2>&1; then break; fi
  sleep .1
done
pactl info >/dev/null
tools=${YTH_X11_TOOLS:-/tmp/yth-linux-qa-tools/root}
export PATH="$tools/usr/bin:$PATH"
export YTH_XDO="$tools/usr/bin/xdotool"
export YTH_XDO_LIB="$tools/usr/lib/x86_64-linux-gnu"
exec_status=0
entry=${YTH_LINUX_QA_ENTRY:-run_harvester_linux_formats.py}
case "$entry" in
  run_harvester_linux_formats.py|run_harvester_live_preview.py) ;;
  *) printf '%s\n' 'Unsupported private QA entry point' >&2; exit 2 ;;
esac
xvfb-run -a -s '-screen 0 1600x1000x24 -nolisten tcp' \
  "$root/.venv/bin/python" "$root/tests/$entry" "$@" || exec_status=$?
exit "$exec_status"
