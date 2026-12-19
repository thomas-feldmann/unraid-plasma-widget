import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasma5support as P5Support
import org.kde.plasma.plasmoid

PlasmoidItem {
    id: root

    property var status: null // the last answer of status.py
    property string problem: ""
    property bool busy: false
    readonly property var config: Plasmoid.configuration
    readonly property string level: problem !== "" ? "crit" : status ? status.level : "unknown"

    preferredRepresentation: Plasmoid.formFactor === PlasmaCore.Types.Planar ? fullRepresentation : compactRepresentation
    Plasmoid.icon: "network-server"
    Plasmoid.configurationRequired: config.host === ""
    Plasmoid.status: level === "crit" ? PlasmaCore.Types.NeedsAttentionStatus : PlasmaCore.Types.ActiveStatus
    toolTipMainText: config.host || "Unraid Status"
    toolTipSubText: problem || (!status ? "Not asked yet" : status.messages.length === 0 ? "Everything is fine" : status.messages.slice(0, 5).map(m => m.text).join("\n"))
    toolTipTextFormat: Text.PlainText

    // --- Asking the server ---

    readonly property string script: "python3 " + quote(decodeURIComponent(Qt.resolvedUrl("../code/status.py").toString().replace("file://", "")))
    readonly property string server: " --host " + quote(config.host) + " --user " + quote(config.user)

    function quote(text) { return "'" + String(text).replace(/'/g, "'\\''") + "'" }
    // The comment makes each command different. Otherwise Plasma would not run the same one again.
    function run(command) { commands.connectSource(command + " # " + Date.now()) }
    function refresh() {
        if (busy || config.host === "") return
        busy = true
        commands.connectSource(script + server + " --reserve-gb " + config.reserveGb + " --qbittorrent " + config.qbittorrentPort
            + " --sabnzbd " + config.sabnzbdPort + " --sabnzbd-ini " + quote(config.sabnzbdIni) + " # ask " + Date.now())
    }

    P5Support.DataSource {
        id: commands
        engine: "executable"
        onNewData: (source, data) => {
            disconnectSource(source)
            if (source.indexOf(" # ask ") < 0) return
            root.busy = false
            try {
                root.status = JSON.parse(data["stdout"])
                root.problem = ""
            } catch (error) {
                root.problem = "No usable answer: " + (data["stderr"] || "nothing received").trim().split("\n").pop()
            }
        }
    }
    Timer {
        interval: Math.max(root.config.interval, 5) * 1000
        running: root.config.host !== ""
        repeat: true
        triggeredOnStart: true
        onTriggered: root.refresh()
    }
    Connections {
        target: Plasmoid.configuration
        function onHostChanged() { root.status = null; Qt.callLater(root.refresh) }
    }

    Plasmoid.contextualActions: [
        PlasmaCore.Action { text: "Refresh"; icon.name: "view-refresh"; enabled: root.config.host !== ""; onTriggered: root.refresh() },
        PlasmaCore.Action {
            text: "Open the web interface"; icon.name: "internet-web-browser"; enabled: root.config.host !== ""
            onTriggered: Qt.openUrlExternally(root.config.webAddress || "http://" + root.config.host)
        }
    ]

    // --- Text and colours ---

    function color(level) {
        return level === "crit" ? Kirigami.Theme.negativeTextColor : level === "warn" ? Kirigami.Theme.neutralTextColor
            : level === "ok" ? Kirigami.Theme.positiveTextColor : Kirigami.Theme.disabledTextColor
    }
    function memory(bytes) { return (bytes / 1073741824).toFixed(bytes < 1e10 ? 1 : 0) + " GB" }
    function storage(bytes) { return bytes >= 1e12 ? (bytes / 1e12).toFixed(1) + " TB" : (bytes / 1e9).toFixed(0) + " GB" } // like the label on a disk
    function speed(bytes) { return bytes >= 1e6 ? (bytes / 1e6).toFixed(1) + " MB/s" : (bytes / 1e3).toFixed(0) + " kB/s" }
    function duration(seconds) {
        const days = Math.floor(seconds / 86400), hours = Math.floor(seconds % 86400 / 3600)
        return days > 0 ? days + " d " + hours + " h" : hours + " h " + Math.floor(seconds % 3600 / 60) + " min"
    }

    component Small: PlasmaComponents.Label {
        font: Kirigami.Theme.smallFont
        textFormat: Text.PlainText
    }

    // --- Panel: icon with a coloured dot ---

    compactRepresentation: MouseArea {
        hoverEnabled: true
        onClicked: root.expanded = !root.expanded
        Kirigami.Icon { anchors.fill: parent; source: "network-server"; active: parent.containsMouse }
        Rectangle {
            width: Math.round(Math.min(parent.width, parent.height) * 0.4); height: width; radius: width / 2
            anchors { right: parent.right; bottom: parent.bottom }
            color: root.color(root.level)
            border { color: Kirigami.Theme.backgroundColor; width: 1 }
        }
    }

    // --- Desktop and popup ---

    fullRepresentation: PlasmaComponents.ScrollView {
        id: scroll
        Layout.minimumWidth: Kirigami.Units.gridUnit * 20
        Layout.minimumHeight: Kirigami.Units.gridUnit * 12
        Layout.preferredWidth: Kirigami.Units.gridUnit * 26
        Layout.preferredHeight: Kirigami.Units.gridUnit * 38
        contentWidth: availableWidth

        ColumnLayout {
            width: scroll.availableWidth
            spacing: Kirigami.Units.smallSpacing

            RowLayout {
                Layout.fillWidth: true
                Rectangle { implicitWidth: Kirigami.Units.gridUnit * 0.7; implicitHeight: implicitWidth; radius: width / 2; color: root.color(root.level) }
                Kirigami.Heading { text: root.config.host || "Unraid Status"; textFormat: Text.PlainText; level: 3; elide: Text.ElideRight; Layout.fillWidth: true }
                Small { visible: root.status !== null; opacity: 0.6; text: root.status ? Qt.formatTime(new Date(root.status.time * 1000), "hh:mm:ss") : "" }
                PlasmaComponents.ToolButton {
                    icon.name: "view-refresh"; enabled: !root.busy && root.config.host !== ""
                    onClicked: root.refresh()
                    Accessible.name: "Refresh"
                }
            }

            PlasmaComponents.Button {
                visible: root.config.host === ""
                text: "Enter your server…"; icon.name: "configure"
                onClicked: Plasmoid.internalAction("configure").trigger()
            }
            PlasmaComponents.Label {
                visible: root.config.host !== "" && text !== ""
                text: root.problem || (root.status ? "" : "Asking the server…")
                textFormat: Text.PlainText; wrapMode: Text.Wrap; Layout.fillWidth: true
                color: root.problem ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.textColor
            }

            Repeater {
                model: root.status ? root.status.messages : []
                delegate: RowLayout {
                    id: message
                    required property var modelData
                    Layout.fillWidth: true
                    Kirigami.Icon {
                        source: message.modelData.level === "crit" ? "dialog-error" : "dialog-warning"
                        implicitWidth: Kirigami.Units.iconSizes.small; implicitHeight: implicitWidth
                    }
                    PlasmaComponents.Label { text: message.modelData.text; textFormat: Text.PlainText; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    PlasmaComponents.ToolButton {
                        visible: message.modelData.disk !== undefined
                        text: "Seen"
                        onClicked: {
                            root.run(root.script + " --seen " + root.quote(message.modelData.disk) + " " + Number(message.modelData.count))
                            recheck.start()
                        }
                        PlasmaComponents.ToolTip.text: "Hide until the number rises"
                        PlasmaComponents.ToolTip.visible: hovered
                    }
                }
            }
            Timer { id: recheck; interval: 500; onTriggered: root.refresh() }

            Section {
                title: "System"
                visible: !!root.status?.system
                readonly property var s: root.status?.system ?? null
                id: system
                InfoRow { visible: !!system.s?.cpu_name; label: "Processor"; value: system.s?.cpu_name ?? "" }
                InfoRow {
                    label: "Load"; percent: system.s?.cpu ?? 0
                    value: system.s ? system.s.cpu.toFixed(0) + " %" + (system.s.temperature !== null ? "  " + system.s.temperature + " °C" : "") : ""
                }
                GridLayout {
                    visible: root.config.showCores
                    Layout.fillWidth: true; columns: 4
                    Repeater {
                        model: root.config.showCores ? system.s?.cores ?? [] : []
                        delegate: UsageBar { required property real modelData; percent: modelData; Layout.fillWidth: true }
                    }
                }
                InfoRow {
                    readonly property real used: system.s ? system.s.memory_total - system.s.memory_available : 0
                    label: "Memory"; percent: system.s ? 100 * used / system.s.memory_total : 0
                    value: system.s ? root.memory(used) + " / " + root.memory(system.s.memory_total) : ""
                }
                InfoRow {
                    visible: !!system.s?.network; label: "Network"
                    value: system.s?.network ? "↓ " + root.speed(system.s.network.down) + "   ↑ " + root.speed(system.s.network.up) : ""
                }
                InfoRow {
                    visible: !!system.s?.containers; label: "Containers"
                    value: system.s?.containers ? system.s.containers.running + " of " + system.s.containers.total + " running" : ""
                    valueColor: system.s?.containers?.bad.length ? Kirigami.Theme.neutralTextColor : Kirigami.Theme.textColor
                }
                InfoRow { label: "Running for"; value: system.s ? root.duration(system.s.uptime) : "" }
            }

            Section {
                id: array
                title: "Array"
                visible: !!root.status?.array
                readonly property var a: root.status?.array ?? null
                InfoRow {
                    readonly property bool good: array.a?.state === "STARTED" && !(array.a.disabled + array.a.invalid + array.a.missing)
                    label: "State"; value: good ? "Protected" : array.a?.state === "STARTED" ? "Not protected" : array.a?.state ?? ""
                    valueColor: root.color(good ? "ok" : "crit")
                }
                InfoRow {
                    visible: !!array.a?.size; label: "Space"; percent: array.a?.size ? 100 * array.a.used / array.a.size : 0
                    value: array.a?.size ? root.storage(array.a.size - array.a.used) + " free of " + root.storage(array.a.size) : ""
                }
                InfoRow {
                    visible: !!array.a?.sync; label: "Running: " + (array.a?.sync?.action ?? ""); percent: array.a?.sync?.percent ?? 0
                    value: array.a?.sync ? array.a.sync.percent.toFixed(1) + " %" : ""
                }
                InfoRow {
                    visible: !!array.a?.last_check; label: "Last check"
                    value: array.a?.last_check ? Qt.formatDate(new Date(array.a.last_check * 1000), Qt.locale().dateFormat(Locale.ShortFormat))
                        + ", " + (array.a.check_errors || "no") + " errors" : ""
                }

                GridLayout {
                    Layout.fillWidth: true; Layout.topMargin: Kirigami.Units.smallSpacing
                    columns: 6; columnSpacing: Kirigami.Units.largeSpacing; rowSpacing: Kirigami.Units.smallSpacing / 2
                    Repeater {
                        model: ["Disk", "Temp.", "Errors", "Moved", "Unreadable", "Used"]
                        delegate: Small { required property string modelData; text: modelData; opacity: 0.6; Layout.fillWidth: modelData === "Used" }
                    }
                    Repeater {
                        // Six cells for each disk
                        model: (array.a?.disks ?? []).reduce((cells, d) => cells.concat([0, 1, 2, 3, 4, 5].map(column => ({ disk: d, column: column }))), [])
                        delegate: Item {
                            id: cell
                            required property var modelData
                            readonly property var d: modelData.disk
                            readonly property bool bar: modelData.column === 5 && !!d.size
                            implicitWidth: text.implicitWidth; implicitHeight: text.implicitHeight
                            Layout.fillWidth: modelData.column === 5
                            Small {
                                id: text
                                visible: !cell.bar
                                text: ["● " + cell.d.name, cell.d.asleep ? "asleep" : cell.d.temperature !== null ? cell.d.temperature + " °C" : "–",
                                    cell.d.errors, cell.d.reallocated ?? "–", cell.d.pending ?? "–", "–"][cell.modelData.column]
                                color: cell.modelData.column === 0 ? root.color(cell.d.level) : Kirigami.Theme.textColor
                            }
                            RowLayout {
                                anchors.fill: parent; visible: cell.bar
                                readonly property real percent: cell.bar ? 100 * cell.d.used / cell.d.size : 0
                                UsageBar { percent: parent.percent; Layout.fillWidth: true }
                                Small { text: parent.percent.toFixed(0) + " %" }
                            }
                            HoverHandler { id: hover }
                            PlasmaComponents.ToolTip.visible: hover.hovered && modelData.column === 0
                            PlasmaComponents.ToolTip.text: d.device + (d.size ? ", " + root.storage(d.size) : "") + (d.wear !== null ? ", " + d.wear + " % worn" : "")
                        }
                    }
                }
            }

            Section {
                id: machines
                title: "Virtual machines"
                readonly property var all: root.status?.vms ?? []
                readonly property var off: all.filter(v => v.state === "off").map(v => v.name).sort()
                visible: all.length > off.length || (root.config.showStoppedVms && off.length > 0)
                Repeater {
                    model: machines.all.filter(v => v.state !== "off")
                    delegate: RowLayout {
                        id: machine
                        required property var modelData
                        Layout.fillWidth: true
                        InfoRow {
                            label: machine.modelData.name
                            value: (machine.modelData.state === "running" ? "" : machine.modelData.state + "  ")
                                + machine.modelData.cpus + " cores, " + root.memory(machine.modelData.memory)
                        }
                        PlasmaComponents.ToolButton {
                            icon.name: "video-display"; enabled: machine.modelData.state === "running"
                            Accessible.name: "Open the screen of " + machine.modelData.name
                            onClicked: root.run(root.script + root.server + " --console " + root.quote(machine.modelData.name))
                            PlasmaComponents.ToolTip.text: "Open the screen"
                            PlasmaComponents.ToolTip.visible: hovered
                        }
                    }
                }
                Small {
                    visible: root.config.showStoppedVms && machines.off.length > 0
                    text: "Off: " + machines.off.join(", "); opacity: 0.6; wrapMode: Text.Wrap; Layout.fillWidth: true
                }
            }

            Section {
                id: downloads
                title: "Downloads"
                readonly property var q: root.status?.qbittorrent ?? null
                readonly property var s: root.status?.sabnzbd ?? null
                visible: !!(q || s)
                InfoRow { visible: !!downloads.q; label: "qBittorrent"; value: downloads.q ? downloads.q.loading + " active   ↓ " + root.speed(downloads.q.down) + "   ↑ " + root.speed(downloads.q.up) : "" }
                InfoRow {
                    visible: !!downloads.s; label: "SABnzbd"
                    value: !downloads.s ? "" : downloads.s.paused ? "paused" : downloads.s.jobs === 0 ? "nothing to do"
                        : downloads.s.jobs + " jobs, " + downloads.s.left + ", " + downloads.s.time + "   ↓ " + root.speed(downloads.s.down)
                }
            }
            Item { Layout.fillHeight: true }
        }
    }
}
