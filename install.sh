#!/bin/sh
# Installs or updates the widget for the current user.
cd "$(dirname "$0")" || exit 1
if kpackagetool6 -t Plasma/Applet -s io.github.thomas_feldmann.unraid >/dev/null 2>&1; then
    kpackagetool6 -t Plasma/Applet -u package && echo "Updated. Log out and in again to use the new version."
else
    kpackagetool6 -t Plasma/Applet -i package && echo "Installed. Right-click the desktop or panel, choose Add Widgets and search for Unraid Status."
fi
