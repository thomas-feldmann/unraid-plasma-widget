"""Runs on the Unraid server ("ssh root@server python3 -") and prints its state as JSON.

Only reads. Uses the standard library and what Unraid already has: /proc, the state files of the web interface,
docker and virsh. The disks are not touched, so sleeping disks stay asleep.
"""
import configparser
import glob
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

EMHTTP = "/var/local/emhttp"
ERRORS = {}


def read(path):
    with open(path) as file:
        return file.read()


def run(*args, timeout=8):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=True, stdin=subprocess.DEVNULL).stdout


# --- Processor, memory, network, containers ---

def cpu_times():
    result = {}
    for line in read("/proc/stat").splitlines():
        if line.startswith("cpu"):
            name, *values = line.split()
            values = [int(v) for v in values[:8]]
            result[name] = (sum(values), values[3] + values[4])   # total, idle (including waiting for disks)
    return result


def cpu_percent(before, after):
    result = {}
    for name, (total, idle) in after.items():
        if name in before and total > before[name][0]:
            result[name] = round(100 * (1 - (idle - before[name][1]) / (total - before[name][0])), 1)
    return result


def network_bytes():
    """Only the main bridge or the first card, otherwise container traffic would be counted twice."""
    lines = {}
    for line in read("/proc/net/dev").splitlines()[2:]:
        name, values = line.split(":", 1)
        lines[name.strip()] = values.split()
    for name in ("br0", "bond0", "eth0"):
        if name in lines:
            return name, int(lines[name][0]), int(lines[name][8])
    return None, 0, 0


def cpu_temperature():
    """The sensor of the whole processor: coretemp on Intel, k10temp on AMD."""
    for folder in glob.glob("/sys/class/hwmon/hwmon*"):
        try:
            if read(folder + "/name").strip() in ("coretemp", "k10temp", "zenpower"):
                return round(int(read(folder + "/temp1_input")) / 1000)
        except (OSError, ValueError):
            continue
    return None


def containers():
    try:
        rows = [line.split("\t") for line in run("docker", "ps", "-a", "--format", "{{.Names}}\t{{.State}}\t{{.Status}}").splitlines()]
    except (OSError, subprocess.SubprocessError):
        ERRORS["docker"] = "Docker does not answer"
        return None
    # A stopped container is fine. Restarting in a loop, dead or unhealthy is not.
    bad = sorted(name for name, state, status in rows if state in ("restarting", "dead") or "(unhealthy)" in status)
    return {"total": len(rows), "running": sum(state == "running" for _, state, _ in rows), "bad": bad}


def system():
    before, (_, rx, tx), start = cpu_times(), network_bytes(), time.monotonic()
    docker = containers()
    time.sleep(max(0, 0.5 - (time.monotonic() - start)))
    usage, (card, rx2, tx2), seconds = cpu_percent(before, cpu_times()), network_bytes(), time.monotonic() - start
    memory = {key: int(value.split()[0]) * 1024 for key, value in (line.split(":") for line in read("/proc/meminfo").splitlines())}
    model = re.search(r"model name\s*:\s*(.+)", read("/proc/cpuinfo"))
    return {
        "cpu_name": re.sub(r"\((R|TM)\)|CPU|\d+-Core Processor|@.*", "", model[1]).strip() if model else "",
        "cpu": usage.pop("cpu", 0), "cores": [usage[name] for name in sorted(usage, key=lambda n: int(n[3:]))],
        "load": [float(x) for x in read("/proc/loadavg").split()[:3]], "temperature": cpu_temperature(),
        "memory_total": memory["MemTotal"], "memory_available": memory["MemAvailable"],
        "uptime": float(read("/proc/uptime").split()[0]), "containers": docker,
        "network": {"card": card, "down": (rx2 - rx) / seconds, "up": (tx2 - tx) / seconds} if card else None,
    }


# --- Array and disks ---

def usage(path):
    """Size and used bytes of a mounted disk. Answered from memory, does not wake the disk."""
    try:
        if os.path.ismount(path):
            s = os.statvfs(path)
            return {"size": s.f_blocks * s.f_frsize, "used": (s.f_blocks - s.f_bfree) * s.f_frsize}
    except OSError:
        pass
    return {}


def smart(text):
    """Reads the saved SMART report. None means: this disk does not report the value."""
    result = {"reallocated": None, "pending": None, "wear": None}
    for number, key in ((5, "reallocated"), (197, "pending")):
        match = re.search(rf"^\s*{number}\s+\S+\s+0x\S+\s+(?:\S+\s+){{6}}(\d+)", text, re.M)
        if match:
            result[key] = int(match[1])
    if match := re.search(r"Percentage Used:\s+(\d+)", text):
        result["wear"] = int(match[1])
    if match := re.search(r"Media and Data Integrity Errors:\s+([\d,.]+)", text):
        result["pending"] = int(re.sub(r"\D", "", match[1]))
    return result


def array():
    try:
        state = dict(line.split("=", 1) for line in read(EMHTTP + "/var.ini").splitlines() if "=" in line)
        state = {key: value.strip('"') for key, value in state.items()}
        ini = configparser.ConfigParser(interpolation=None, strict=False)
        ini.read(EMHTTP + "/disks.ini")
    except (OSError, configparser.Error):
        ERRORS["array"] = "Cannot read the state of the array. Is this an Unraid server?"
        return None

    def number(key):
        return int(state.get(key) or 0)

    disks = []
    for section in ini.sections():
        disk = {key: value.strip('"') for key, value in ini[section].items()}
        name = section.strip('"')
        if disk.get("status", "DISK_NP").startswith("DISK_NP") and disk.get("status") != "DISK_NP_DSBL" or disk.get("type") == "Flash":
            continue   # empty slot or the USB stick
        try:
            report = smart(read(f"{EMHTTP}/smart/{name}"))
        except OSError:
            report = smart("")
        temperature = disk.get("temp", "")
        disks.append({"name": name, "id": disk.get("id") or name, "device": disk.get("device", ""), "status": disk["status"],
                      "temperature": int(temperature) if temperature.isdigit() else None, "errors": int(disk.get("numerrors") or 0),
                      "asleep": disk.get("spundown") == "1", **report, **usage("/mnt/" + name)})
    sync = None
    if number("mdResync") > 0:
        sync = {"action": (state.get("mdResyncAction") or "check").split()[0], "percent": 100 * number("mdResyncPos") / max(number("mdResyncSize"), 1)}
    return {"state": state.get("mdState", ""), "disabled": number("mdNumDisabled"), "invalid": number("mdNumInvalid"), "missing": number("mdNumMissing"),
            "sync": sync, "last_check": number("sbSynced2") or None, "check_errors": number("sbSyncErrs"), "disks": disks, **usage("/mnt/user")}


# --- Virtual machines ---

STATES = {1: "running", 2: "running", 3: "paused", 4: "shutting down", 5: "off", 6: "crashed", 7: "asleep"}


def parse_vms(text):
    result = []
    for line in text.splitlines():
        if match := re.match(r"Domain: '(.*)'", line):
            result.append({"name": match[1], "state": "", "cpus": None, "memory": None})
            continue
        key, _, value = line.strip().partition("=")
        if key == "state.state":
            result[-1]["state"] = STATES.get(int(value), value)
        elif key == "vcpu.current":
            result[-1]["cpus"] = int(value)
        elif key == "balloon.maximum":
            result[-1]["memory"] = int(value) * 1024
    return result


def vms():
    if not os.path.exists("/var/run/libvirt/libvirt-sock"):
        return None   # virtual machines are switched off in Unraid
    try:
        return parse_vms(run("virsh", "domstats", "--state", "--vcpu", "--balloon"))
    except (OSError, subprocess.SubprocessError):
        ERRORS["vms"] = "libvirt does not answer"
        return None


# --- Downloads (optional) ---

def get(url):
    with urllib.request.urlopen(url, timeout=4) as answer:
        return json.load(answer)


def qbittorrent(port):
    """Works if qBittorrent does not ask for a password on this server (option: bypass authentication for localhost)."""
    try:
        state = get(f"http://127.0.0.1:{port}/api/v2/sync/maindata?rid=0")
    except (OSError, ValueError):
        ERRORS["qbittorrent"] = "qBittorrent does not answer"
        return None
    torrents, server = list(state.get("torrents", {}).values()), state["server_state"]
    return {"down": server["dl_info_speed"], "up": server["up_info_speed"], "total": len(torrents),
            "loading": sum(t["state"] in ("downloading", "forcedDL", "metaDL", "stalledDL") for t in torrents),
            "failed": sum(t["state"] in ("error", "missingFiles") for t in torrents)}


def sabnzbd(port, settings):
    """The key is read here and never leaves the server."""
    try:
        key = re.search(r"^api_key\s*=\s*(\S+)", read(settings), re.M)[1]
        queue = get(f"http://127.0.0.1:{port}/api?output=json&mode=queue&limit=1&apikey={key}")["queue"]
    except (OSError, ValueError, KeyError, TypeError):
        ERRORS["sabnzbd"] = "SABnzbd does not answer"
        return None
    return {"down": float(queue["kbpersec"]) * 1024, "jobs": int(queue["noofslots_total"]), "left": queue["sizeleft"],
            "time": queue["timeleft"], "paused": queue["paused"]}


def main(options):
    result = {}
    for name, collect in (("system", system), ("array", array), ("vms", vms)):
        try:
            result[name] = collect()
        except Exception as error:   # one unknown detail must not hide everything else
            ERRORS[name], result[name] = f"Cannot read {name}: {type(error).__name__} {error}", None
    if options.get("qbittorrent"):
        result["qbittorrent"] = qbittorrent(int(options["qbittorrent"]))
    if options.get("sabnzbd"):
        result["sabnzbd"] = sabnzbd(int(options["sabnzbd"]), options.get("sabnzbd_ini") or "/mnt/user/appdata/sabnzbd/sabnzbd.ini")
    return {**result, "errors": ERRORS}


if __name__ == "__main__":
    print(json.dumps(main(json.loads(sys.argv[1]) if len(sys.argv) > 1 else {})))
