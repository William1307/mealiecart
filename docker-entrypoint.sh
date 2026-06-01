#!/bin/sh
set -e

# nodriver must run HEADED (anti-bot), so Chrome needs a display. We start Xvfb
# directly rather than via `xvfb-run`: as PID 1 in a container, xvfb-run's
# SIGUSR1 readiness handshake deadlocks and never launches the wrapped command.
rm -f /tmp/.X99-lock
Xvfb :99 -screen 0 1920x1080x24 -nolisten tcp &

# Expose the virtual display over the web (x11vnc -> noVNC) so a human can do the
# first login / solve a CAPTCHA from any browser. This is the headless-server
# answer: the runs themselves are non-interactive; you only connect when the
# pipeline reports it needs a login. Set ENABLE_VNC=0 to disable.
if [ "${ENABLE_VNC:-1}" = "1" ]; then
    # Wait briefly for Xvfb to come up so x11vnc can attach to :99.
    tries=0
    while [ ! -e /tmp/.X99-lock ] && [ "$tries" -lt 50 ]; do
        tries=$((tries + 1))
        sleep 0.1
    done

    # -nopw: single-user homelab tool, no UI auth (see CLAUDE.md). Restrict access
    # at the network layer, or set VNC_PASSWORD to require one.
    if [ -n "${VNC_PASSWORD:-}" ]; then
        mkdir -p /tmp/.vnc
        x11vnc -storepasswd "$VNC_PASSWORD" /tmp/.vnc/passwd >/dev/null 2>&1
        x11vnc -display :99 -forever -shared -rfbport 5900 -rfbauth /tmp/.vnc/passwd \
            -bg -quiet -o /tmp/x11vnc.log
    else
        x11vnc -display :99 -forever -shared -nopw -rfbport 5900 \
            -bg -quiet -o /tmp/x11vnc.log
    fi

    # noVNC web client on :6080, proxying to the VNC server on :5900.
    websockify --web /usr/share/novnc 6080 localhost:5900 &
fi

# exec so uvicorn becomes PID 1 and receives signals / clean shutdown directly.
exec uvicorn backend.main:app --host 0.0.0.0 --port 8080
