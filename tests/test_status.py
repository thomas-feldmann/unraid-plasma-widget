import copy
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../package/contents/code"))
import remote  # noqa: E402
import status  # noqa: E402

ATA = """ID# ATTRIBUTE_NAME          FLAG     VALUE WORST THRESH TYPE      UPDATED  WHEN_FAILED RAW_VALUE
  5 Reallocated_Sector_Ct   0x0033   100   100   010    Pre-fail  Always       -       8
194 Temperature_Celsius     0x0022   036   052   000    Old_age   Always       -       36 (0 18 0 0 0)
197 Current_Pending_Sector  0x0012   100   100   000    Old_age   Always       -       2
"""
NVME = "Percentage Used:                    19%\nMedia and Data Integrity Errors:    1,024\n"
VAR = 'mdState="STARTED"\nmdNumDisabled="0"\nmdNumInvalid="0"\nmdNumMissing="1"\nsbSynced2="1700000000"\nsbSyncErrs="0"\nmdResync="200"\nmdResyncPos="50"\nmdResyncSize="200"\nmdResyncAction="check P Q"\n'
DISKS = """["disk1"]
id="DEMO_1"
device="sdb"
type="Data"
status="DISK_OK"
temp="36"
numErrors="3"
spundown="0"
["disk2"]
id="DEMO_2"
device="sdc"
type="Data"
status="DISK_OK"
temp="*"
numErrors="0"
spundown="1"
["disk3"]
id=""
device=""
type="Data"
status="DISK_NP"
["disk4"]
id="DEMO_4"
device=""
type="Data"
status="DISK_NP_DSBL"
temp="*"
["flash"]
id="USB"
device="sda"
type="Flash"
status="DISK_OK"
"""


def healthy():
    disk = {"name": "disk1", "id": "DEMO_1", "status": "DISK_OK", "temperature": 36, "errors": 0, "reallocated": 0, "pending": 0, "wear": None, "size": 100, "used": 50}
    return {"errors": {}, "array": {"state": "STARTED", "disabled": 0, "invalid": 0, "missing": 0, "check_errors": 0, "disks": [disk]},
            "system": {"memory_available": 8 * status.GB, "containers": {"bad": []}}, "vms": [{"name": "web", "state": "running"}]}


class Remote(unittest.TestCase):
    def test_smart(self):
        self.assertEqual(remote.smart(ATA), {"reallocated": 8, "pending": 2, "wear": None})
        self.assertEqual(remote.smart(NVME), {"reallocated": None, "pending": 1024, "wear": 19})
        self.assertEqual(remote.smart(""), {"reallocated": None, "pending": None, "wear": None})

    def test_array(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(remote, "EMHTTP", folder):
            os.mkdir(folder + "/smart")
            for name, text in (("var.ini", VAR), ("disks.ini", DISKS), ("smart/disk1", ATA)):
                with open(os.path.join(folder, name), "w") as file:
                    file.write(text)
            array = remote.array()
        self.assertEqual([d["name"] for d in array["disks"]], ["disk1", "disk2", "disk4"])   # no empty slot, no USB stick
        first, second, _ = array["disks"]
        self.assertEqual((first["temperature"], first["errors"], first["reallocated"], first["asleep"]), (36, 3, 8, False))
        self.assertEqual((second["temperature"], second["asleep"], second["reallocated"]), (None, True, None))
        self.assertEqual((array["missing"], array["sync"]), (1, {"action": "check", "percent": 25.0}))

    def test_not_an_unraid_server(self):
        with mock.patch.object(remote, "EMHTTP", "/nowhere"), mock.patch.dict(remote.ERRORS, clear=True):
            self.assertIsNone(remote.array())
            self.assertIn("Unraid", remote.ERRORS["array"])

    def test_virtual_machines(self):
        text = "Domain: 'it's mine'\n  state.state=1\n  balloon.maximum=4194304\n  vcpu.current=2\n\nDomain: 'old'\n  state.state=5\n"
        self.assertEqual(remote.parse_vms(text), [{"name": "it's mine", "state": "running", "cpus": 2, "memory": 4 * 2**30},
                                                  {"name": "old", "state": "off", "cpus": None, "memory": None}])

    def test_processor_load(self):
        self.assertEqual(remote.cpu_percent({"cpu": (100, 50), "cpu0": (10, 10)}, {"cpu": (200, 75), "cpu0": (10, 10)}), {"cpu": 75.0})


class Judge(unittest.TestCase):
    def level(self, change, **options):
        data = healthy()
        change(data)
        result = status.judge(copy.deepcopy(data), **options)
        return result["level"], len(result["messages"])

    def test_everything_fine(self):
        self.assertEqual(self.level(lambda d: None), ("ok", 0))
        self.assertEqual(self.level(lambda d: d.update(array=None, system=None, vms=None)), ("ok", 0))

    def test_problems(self):
        def disk(**values):
            return lambda d: d["array"]["disks"][0].update(values)
        for change, level in (
            (lambda d: d["errors"].update(ssh="x"), "crit"), (lambda d: d["errors"].update(docker="x"), "warn"),
            (lambda d: d["array"].update(state="STOPPED"), "crit"), (lambda d: d["array"].update(missing=1), "crit"),
            (lambda d: d["array"].update(check_errors=5), "warn"), (lambda d: d["vms"][0].update(state="crashed"), "warn"),
            (lambda d: d["system"]["containers"].update(bad=["db"]), "warn"),
            (disk(status="DISK_DSBL"), "crit"), (disk(errors=1), "crit"), (disk(pending=1), "crit"), (disk(reallocated=1), "warn"),
            (disk(temperature=50), "warn"), (disk(used=95), "warn"),
        ):
            with self.subTest(level=level):
                self.assertEqual(self.level(change), (level, 1))
        self.assertEqual(self.level(disk(temperature=60, wear=5)), ("ok", 0))   # SSDs may get warmer
        self.assertEqual(self.level(lambda d: None, reserve_gb=10), ("warn", 1))

    def test_seen_sectors_return_when_they_rise(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(status, "SEEN", folder + "/a/seen.json"):
            status.save_seen("DEMO_1", 8)
            for count, level in ((8, "ok"), (9, "warn")):
                self.assertEqual(self.level(lambda d: d["array"]["disks"][0].update(reallocated=count), seen=status.load_seen())[0], level)

    def test_worst_first(self):
        data = healthy()
        data["array"]["check_errors"], data["array"]["disks"][0]["errors"] = 1, 1
        self.assertEqual([m["level"] for m in status.judge(data)["messages"]], ["crit", "warn"])


class Connection(unittest.TestCase):
    def test_settings_cannot_become_options(self):
        self.assertEqual(status.target("root", "tower.local"), "root@tower.local")
        for user, host in (("root", "-oProxyCommand=evil"), ("-l", "tower"), ("root", ""), ("root", "a b"), ("ro ot", "tower")):
            with self.subTest(user + host), self.assertRaises(ValueError):
                status.target(user, host)

    def test_address_of_a_screen(self):
        self.assertEqual(status.screen_address("vnc://127.0.0.1:2\n", "tower"), "vnc://tower:5902")
        self.assertEqual(status.screen_address("spice://0.0.0.0:5901", "tower"), "spice://tower:5901")
        self.assertEqual(status.screen_address("vnc://localhost:0", "fd00::5"), "vnc://[fd00::5]:5900")
        for wrong in ("", "http://tower:1", "vnc://tower"):
            with self.assertRaises(ValueError):
                status.screen_address(wrong, "tower")


if __name__ == "__main__":
    unittest.main()
