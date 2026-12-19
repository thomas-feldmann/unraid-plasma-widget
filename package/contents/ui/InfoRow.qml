import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents

// One line: name, optional bar, value
RowLayout {
    id: row
    property string label
    property string value
    property color valueColor: Kirigami.Theme.textColor
    property real percent: -1 // from 0: show a bar

    Layout.fillWidth: true
    spacing: Kirigami.Units.smallSpacing

    PlasmaComponents.Label {
        text: row.label
        textFormat: Text.PlainText
        opacity: 0.8
        elide: Text.ElideRight
        Layout.preferredWidth: Kirigami.Units.gridUnit * 6
        Layout.fillWidth: row.percent < 0
    }
    UsageBar {
        visible: row.percent >= 0
        percent: row.percent
        Layout.fillWidth: true
    }
    PlasmaComponents.Label {
        text: row.value
        textFormat: Text.PlainText
        color: row.valueColor
        horizontalAlignment: Text.AlignRight
    }
}
