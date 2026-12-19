import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

// Heading with a line, and the rows below it
ColumnLayout {
    id: section
    property string title
    default property alias rows: content.data

    Layout.fillWidth: true
    Layout.topMargin: Kirigami.Units.largeSpacing
    spacing: Kirigami.Units.smallSpacing

    Kirigami.Heading { text: section.title; level: 4; font.bold: true }
    Kirigami.Separator { Layout.fillWidth: true }
    ColumnLayout { id: content; Layout.fillWidth: true; spacing: Kirigami.Units.smallSpacing / 2 }
}
