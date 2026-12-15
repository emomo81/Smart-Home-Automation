#!/usr/bin/env python3
"""YouTube audio player for the assistant (Jarvis mode).

Plays audio (no video) of a search query through mpv, to whatever output the
Pi has (HDMI / Bluetooth speaker). Needs internet + two packages:
    sudo apt install -y mpv
    pip3 install --break-system-packages yt-dlp

Usage:
    python3 yt_play.py "country music"        # search + play audio
    python3 yt_play.py --pause|--resume|--stop # control playback
    python3 yt_play.py --volume-up             # adjust playback volume
    python3 yt_play.py "alan walker" --first  # take the first result, no prompt
"""
import argparse
import json
import os
import pwd
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

PID_FILE = "/tmp/momo_mpv.pid"
IPC_SOCKET = "/tmp/momo_mpv.sock"


def search(query, limit=3):
    r = subprocess.run(["yt-dlp", "--dump-json", "--no-download",
                        "--playlist-items", f"1-{limit}",
                        f"ytsearch{limit}:{query}"],
                       capture_output=True, text=True, timeout=60)
    if r.returncode:
        detail = (r.stderr or r.stdout).strip()
        raise RuntimeError(detail[-1000:] or f"yt-dlp exited with status {r.returncode}")
    hits = []
    for line in r.stdout.strip().splitlines():
        try:
            j = json.loads(line)
            hits.append({"title": j.get("title", "?"),
                         "url": j.get("webpage_url") or j.get("url"),
                         "dur": j.get("duration")})
        except json.JSONDecodeError:
            continue
    return hits


def mpv_environment():
    env = os.environ.copy()
    uid = env.get("SUDO_UID")
    if not uid:
        return env, []
    try:
        runtime = f"/run/user/{int(uid)}"
        account = pwd.getpwuid(int(uid))
    except (ValueError, KeyError):
        return env, []
    socket = os.path.join(runtime, "pulse", "native")
    if not os.path.exists(socket):
        return env, []
    env["XDG_RUNTIME_DIR"] = runtime
    env["PULSE_SERVER"] = f"unix:{socket}"
    cookie = os.path.join(account.pw_dir, ".config", "pulse", "cookie")
    if os.path.isfile(cookie):
        env["PULSE_COOKIE"] = cookie
    return env, ["--ao=pulse"]


def play(url):
    # --loop for short tracks (rain-like ambience is handled elsewhere)
    stop_all()
    try:
        os.unlink(IPC_SOCKET)
    except FileNotFoundError:
        pass
    env, audio_args = mpv_environment()
    with tempfile.TemporaryFile(mode="w+t") as log:
        process = subprocess.Popen(["mpv", "--no-video", "--msg-level=all=error",
                                    *audio_args, f"--input-ipc-server={IPC_SOCKET}", url],
                                   stdout=subprocess.DEVNULL, stderr=log, env=env)
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            return process
        log.seek(0)
        detail = log.read().strip()
        raise RuntimeError(detail[-800:] or
                           f"mpv exited before playback started (status {process.returncode})")


def player_command(command):
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(2)
            client.connect(IPC_SOCKET)
            client.sendall(json.dumps({"command": command}).encode() + b"\n")
            response = client.recv(4096).splitlines()[0]
        result = json.loads(response)
        if result.get("error") != "success":
            return False, result.get("error", "unknown player error")
        return True, ""
    except (OSError, ValueError, IndexError):
        return False, ""


def _tracked_mpv_pid():
    try:
        with open(PID_FILE, encoding="utf-8") as f:
            pid = int(f.read().strip())
        executable = os.path.basename(os.readlink(f"/proc/{pid}/exe"))
        return pid if executable == "mpv" else None
    except (FileNotFoundError, ProcessLookupError, PermissionError, ValueError):
        return None


def stop_all():
    ok, _error = player_command(["quit"])
    if not ok:
        pid = _tracked_mpv_pid()
        if pid is None:
            return False
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if _tracked_mpv_pid() is None:
            break
        time.sleep(0.1)
    for path in (PID_FILE, IPC_SOCKET):
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
    return True


def control_player(action):
    commands = {
        "pause": ["set_property", "pause", True],
        "resume": ["set_property", "pause", False],
        "volume-up": ["add", "volume", 10],
        "volume-down": ["add", "volume", -10],
    }
    if action == "stop":
        success = stop_all()
        return success, "" if success else "No music is playing."
    success, error = player_command(commands[action])
    if not success:
        return False, error or "No music is playing."
    return True, ""


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="?", help="what to search on YouTube")
    ap.add_argument("--first", action="store_true", help="play first hit without asking")
    ap.add_argument("--stop", action="store_true", help="stop playback")
    ap.add_argument("--pause", action="store_true", help="pause playback")
    ap.add_argument("--resume", action="store_true", help="resume playback")
    ap.add_argument("--volume-up", action="store_true", help="raise playback volume")
    ap.add_argument("--volume-down", action="store_true", help="lower playback volume")
    args = ap.parse_args()

    action = next((name for name in ("stop", "pause", "resume", "volume-up", "volume-down")
                   if getattr(args, name.replace("-", "_"))), None)
    if action:
        success, detail = control_player(action)
        print(detail or ("Music " + ("stopped." if action == "stop" else action.replace("-", " ") + ".")))
        sys.exit(0 if success else 1)

    if not args.query:
        sys.exit("give me something to search, e.g. python3 yt_play.py 'country music'")
    for tool in ("yt-dlp", "mpv"):
        if not shutil.which(tool):
            sys.exit(f"{tool} not found on PATH")

    try:
        hits = search(args.query)
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
        sys.exit(f"YouTube search failed: {e}")
    if not hits:
        sys.exit("YouTube search returned no results")
    for i, h in enumerate(hits, 1):
        mins = int((h["dur"] or 0) // 60)
        print(f"  {i}. {h['title']} ({mins}m)")
    pick = 0 if args.first else (int(input("which? [1] ") or 1) - 1)
    try:
        p = play(hits[pick]["url"])
    except (OSError, RuntimeError) as e:
        sys.exit(f"mpv could not start: {e}")
    with open(PID_FILE, "w", encoding="utf-8") as f:
        f.write(str(p.pid))
    print(f"playing: {hits[pick]['title']}  (pid {p.pid}) - Ctrl-C keeps audio running")
