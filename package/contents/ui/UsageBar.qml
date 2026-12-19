import QtQuick
import org.kde.kirigami as Kirigami

// Thin bar: green, orange from 80 %, red from 90 %
Rectangle {
    id: bar
    property real percent: 0

    implicitHeight: Math.round(Kirigami.Units.gridUnit * 0.4)
    implicitWidth: Kirigami.Units.gridUnit * 4
    radius: height / 2
    color: Qt.alpha(Kirigami.Theme.textColor, 0.15)

    Rectangle {
        height: parent.height
        radius: parent.radius
        width: parent.width * Math.max(0, Math.min(bar.percent, 100)) / 100
        color: bar.percent >= 90 ? Kirigami.Theme.negativeTextColor : bar.percent >= 80 ? Kirigami.Theme.neutralTextColor : Kirigami.Theme.positiveTextColor
    }
}
