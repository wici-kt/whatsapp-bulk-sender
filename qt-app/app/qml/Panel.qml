import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: panel

    property string title: ""
    property color panelColor: "#ffffff"
    property color outlineColor: "#d9dfda"
    property color titleColor: "#17201b"
    property int padding: 14
    property int cornerRadius: 14
    property alias spacing: body.spacing

    default property alias content: body.data

    implicitWidth: 320
    implicitHeight: layout.implicitHeight + padding * 2

    color: panelColor
    radius: cornerRadius
    border.width: 1
    border.color: outlineColor

    ColumnLayout {
        id: layout
        anchors.fill: parent
        anchors.margins: panel.padding
        spacing: 10

        Label {
            id: heading
            text: panel.title
            visible: panel.title.length > 0
            color: panel.titleColor
            font.pixelSize: 13
            font.bold: true
            elide: Text.ElideRight
            Layout.fillWidth: true
        }

        ColumnLayout {
            id: body
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 10
        }
    }
}
