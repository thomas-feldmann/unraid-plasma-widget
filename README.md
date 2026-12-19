# Unraid Status for KDE Plasma

A widget for Plasma 6 that shows how your [Unraid](https://unraid.net) server is doing: array, disks, containers, virtual machines and downloads. In the panel it is a small icon with a green, orange or red dot.

![The widget in light and dark colours, with one worn disk and one container that has a problem](docs/widget.png)

*The server in the picture is invented.*

There is nothing to install on the server. The widget logs in with SSH, reads the state files of Unraid and shows the result. It only reads, and it does not wake up sleeping disks.

## Install

You need Plasma 6, Python 3 and an SSH key that can log in to the server without a password:

```sh
ssh-copy-id root@tower.local
ssh root@tower.local true      # must work without asking for anything
```

Then install the widget:

```sh
git clone https://github.com/thomas-feldmann/unraid-plasma-widget
cd unraid-plasma-widget
./install.sh
```

Right-click your desktop or panel, choose **Add Widgets**, search for **Unraid Status** and enter the address of your server.

## When does it warn?

| Colour | Reason |
|---|---|
| Red | The server cannot be reached, the array is stopped or not protected, or a disk is failing: wrong status, read errors or unreadable sectors |
| Orange | Reallocated sectors, errors in the last parity check, a disk at 50 °C (SSD: 70 °C) or 95 % full, too little free memory, a container that is unhealthy or keeps restarting, a virtual machine that crashed or is paused |

**Seen** hides the warning about reallocated sectors of one disk until the number rises.

## More

- **Screen of a virtual machine:** The button next to a running machine opens its VNC or SPICE screen. This needs `remote-viewer` (package `virt-viewer`).
- **qBittorrent and SABnzbd:** Enter their ports in the settings. qBittorrent must allow access from localhost without a password. The key of SABnzbd is read on the server and never leaves it.
- **Without the widget:** `python3 package/contents/code/status.py --host tower.local` prints everything as JSON, for example for your own scripts.

## Limits

- The SSH key of your computer can log in as root on the server, as with every tool of this kind. Protect it with a passphrase and an SSH agent.
- The state files are not an official interface of Unraid. Tested with one server (Unraid 7). If something is missing on yours, please open an issue.
- The text is in English only.

## Development

`python3 -m unittest discover -s tests` runs the tests. `plasmawindowed io.github.thomas_feldmann.unraid` opens the installed widget in a window.

This project is not connected to Lime Technology, the maker of Unraid. License: [MIT](LICENSE)
