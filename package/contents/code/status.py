#!/usr/bin/env python3
"""Runs on your computer: asks the server over SSH, decides what needs attention and prints one line of JSON.

  status.py --host 192.0.2.10                 the state as JSON
  status.py --host 192.0.2.10 --console VM    open the screen of a virtual machine
  status.py --seen DISK COUNT                 hide a warning about reallocated sectors until the number rises
"""
import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
SEEN = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "unraid-plasma-widget", "seen.json")
GB = 1024 ** 3


def load_seen():
    try:
        with open(SEEN) as file:
            return json.load(file)
    except (OSError, ValueError):
        return {}


def save_seen(disk, count):
    os.makedirs(os.path.dirname(SEEN), exist_ok=True)
    with open(SEEN + ".new", "w") as file:
        json.dump({**load_seen(), disk: count}, file, indent=1)
    os.replace(SEEN + ".new", SEEN)


def target(user, host):
    """Names from the settings must never be read as options of ssh."""
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", user) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]*", host):
        raise ValueError("This is not a valid server address or user name.")
    return f"{user}@{host}"


def ask(user, host, options):
    command = "python3 - " + shlex.quote(json.dumps(options))
    base = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2"]
    folder = os.environ.get("XDG_RUNTIME_DIR")
    # One connection stays open for all requests. If it hangs, the second try uses a new one.
    shared = ["-o", "ControlMaster=auto", "-o", f"ControlPath={folder}/unraid-widget-%C", "-o", "ControlPersist=120"]
    with open(os.path.join(HERE, "remote.py")) as file:
        program = file.read()
    problem = ""
    for extra in ([shared] if folder else []) + [["-o", "ControlMaster=no", "-o", "ControlPath=none"]]:
        try:
            result = subprocess.run([*base, *extra, "--", target(user, host), command], input=program, capture_output=True, text=True, timeout=20)
            if result.returncode == 0:
                return json.loads(result.stdout)
            problem = (result.stderr.strip().splitlines() or [f"error {result.returncode}"])[-1]
        except subprocess.TimeoutExpired:
            problem = "no answer in time"
        except ValueError as error:
            problem = str(error) if "valid server" in str(error) else "unexpected answer"
        except OSError as error:
            problem = str(error)
    return {"errors": {"ssh": f"Cannot reach {host or 'the server'}: {problem}"}}


def judge(data, reserve_gb=0, seen=None):
    """Adds the messages, the worst first, and the level of everything: ok, warn or crit."""
    messages, seen = [], seen or {}

    def add(level, text, **more):
        messages.append({"level": level, "text": text, **more})

    for source, text in (data.get("errors") or {}).items():
        add("crit" if source in ("ssh", "array") else "warn", text)
    if array := data.get("array"):
        if array["state"] != "STARTED":
            add("crit", f"The array is not started ({array['state'] or 'unknown'})")
        elif array["disabled"] or array["invalid"] or array["missing"]:
            add("crit", f"The array is not protected: {array['disabled']} disabled, {array['invalid']} invalid, {array['missing']} missing")
        if array["check_errors"]:
            add("warn", f"The last parity check found {array['check_errors']} errors")
        for disk in array["disks"]:
            moved = disk["reallocated"] or 0
            disk["level"], count = "ok", len(messages)
            if disk["status"] != "DISK_OK":
                add("crit", f"{disk['name']}: {disk['status']}")
            if disk["errors"]:
                add("crit", f"{disk['name']}: {disk['errors']} read errors")
            if disk["pending"]:
                add("crit", f"{disk['name']}: {disk['pending']} unreadable sectors")
            if moved > seen.get(disk["id"], 0):
                add("warn", f"{disk['name']}: {moved} reallocated sectors", disk=disk["id"], count=moved)
            if (disk["temperature"] or 0) >= (70 if disk["wear"] is not None else 50):   # SSDs may get warmer
                add("warn", f"{disk['name']}: {disk['temperature']} °C")
            if disk.get("size") and disk["used"] / disk["size"] >= 0.95:
                add("warn", f"{disk['name']} is {100 * disk['used'] / disk['size']:.0f} % full")
            if len(messages) > count:
                disk["level"] = "crit" if any(m["level"] == "crit" for m in messages[count:]) else "warn"
    if system := data.get("system"):
        if system["memory_available"] < reserve_gb * GB:
            add("warn", f"Only {system['memory_available'] / GB:.1f} GB of memory available, the reserve is {reserve_gb:g} GB")
        if system["containers"] and system["containers"]["bad"]:
            add("warn", "Container problem: " + ", ".join(system["containers"]["bad"]))
    for vm in data.get("vms") or []:
        if vm["state"] in ("crashed", "paused"):
            add("warn", f"{vm['name']} is {vm['state']}")
    order = ("crit", "warn", "ok")
    data["messages"] = sorted(messages, key=lambda m: order.index(m["level"]))
    data["level"] = data["messages"][0]["level"] if messages else "ok"
    return data


def screen_address(text, host):
    """libvirt answers 'vnc://127.0.0.1:2' with a display number, but viewers need the port of the server."""
    url = urlparse(text.strip())
    if url.scheme not in ("vnc", "spice") or url.port is None:
        raise ValueError("This machine has no VNC or SPICE screen.")
    server = host if not url.hostname or url.hostname in ("localhost", "127.0.0.1", "::1", "0.0.0.0") else url.hostname
    return f"{url.scheme}://{f'[{server}]' if ':' in server else server}:{url.port + 5900 if url.scheme == 'vnc' else url.port}"


def open_console(user, host, vm):
    viewer = shutil.which("remote-viewer")
    if not viewer:
        raise ValueError("Install remote-viewer first (package virt-viewer).")
    result = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "--", target(user, host), "virsh domdisplay --domain " + shlex.quote(vm)],
                            capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
    if result.returncode or not result.stdout.strip():
        raise ValueError(result.stderr.strip() or "This machine has no screen.")
    subprocess.Popen([viewer, "--", screen_address(result.stdout.splitlines()[0], host)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default="")
    parser.add_argument("--user", default="root")
    parser.add_argument("--reserve-gb", type=float, default=0, help="warn when less memory is available")
    parser.add_argument("--qbittorrent", type=int, default=0, metavar="PORT")
    parser.add_argument("--sabnzbd", type=int, default=0, metavar="PORT")
    parser.add_argument("--sabnzbd-ini", default="", metavar="PATH", help="its settings file on the server")
    parser.add_argument("--console", metavar="VM")
    parser.add_argument("--seen", nargs=2, metavar=("DISK", "COUNT"))
    args = parser.parse_args()
    if args.seen:
        return save_seen(args.seen[0], int(args.seen[1]))
    if args.console:
        try:
            return open_console(args.user, args.host, args.console)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            subprocess.run(["notify-send", "-a", "Unraid", "--", args.console, str(error)], check=False)
            sys.exit(str(error))
    data = judge(ask(args.user, args.host, {"qbittorrent": args.qbittorrent, "sabnzbd": args.sabnzbd, "sabnzbd_ini": args.sabnzbd_ini}),
                 args.reserve_gb, load_seen())
    print(json.dumps({**data, "time": time.time()}))


if __name__ == "__main__":
    main()
