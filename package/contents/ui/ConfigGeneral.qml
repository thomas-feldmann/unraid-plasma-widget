import QtQuick
import QtQuick.Controls as QQC2
import org.kde.kcmutils as KCM
import org.kde.kirigami as Kirigami

KCM.SimpleKCM {
    property alias cfg_host: host.text
    property alias cfg_user: user.text
    property alias cfg_webAddress: webAddress.text
    property alias cfg_interval: interval.value
    property alias cfg_reserveGb: reserveGb.value
    property alias cfg_showCores: showCores.checked
    property alias cfg_showStoppedVms: showStoppedVms.checked
    property alias cfg_qbittorrentPort: qbittorrentPort.value
    property alias cfg_sabnzbdPort: sabnzbdPort.value
    property alias cfg_sabnzbdIni: sabnzbdIni.text

    component Port: QQC2.SpinBox {
        from: 0; to: 65535; editable: true
        textFromValue: (value) => value === 0 ? "off" : String(value) // no thousands separator
        valueFromText: (text) => parseInt(text) || 0
    }

    Kirigami.FormLayout {
        QQC2.TextField { id: host; Kirigami.FormData.label: "Server:"; placeholderText: "tower.local or 192.0.2.10" }
        QQC2.TextField { id: user; Kirigami.FormData.label: "SSH user:" }
        QQC2.TextField { id: webAddress; Kirigami.FormData.label: "Web interface:"; placeholderText: "http://" + (host.text || "server") }
        QQC2.SpinBox { id: interval; from: 5; to: 3600; Kirigami.FormData.label: "Ask every (seconds):" }
        QQC2.SpinBox { id: reserveGb; from: 0; to: 1024; Kirigami.FormData.label: "Warn below (GB of free memory):" }

        Item { Kirigami.FormData.isSection: true; Kirigami.FormData.label: "Show" }
        QQC2.CheckBox { id: showCores; text: "Load of each processor core" }
        QQC2.CheckBox { id: showStoppedVms; text: "Virtual machines that are off" }

        Item { Kirigami.FormData.isSection: true; Kirigami.FormData.label: "Downloads" }
        Port { id: qbittorrentPort; Kirigami.FormData.label: "Port of qBittorrent:" }
        Port { id: sabnzbdPort; Kirigami.FormData.label: "Port of SABnzbd:" }
        QQC2.TextField { id: sabnzbdIni; Kirigami.FormData.label: "Settings file of SABnzbd:"; enabled: sabnzbdPort.value > 0 }
    }
}
