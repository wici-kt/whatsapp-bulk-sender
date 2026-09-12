import QtQuick
import QtQuick.Controls

Item {
    id: field

    property alias text: area.text
    property alias textArea: area
    property string hint: ""
    property color fieldColor: "#ffffff"
    property color borderColor: "#d9dfda"
    property color focusColor: "#18794e"
    property color textColor: "#17201b"
    property color hintColor: "#5e6962"
    property int inset: 12
    property int cornerRadius: 10

    implicitWidth: 240
    implicitHeight: 96

    TextArea {
        id: area
        anchors.fill: parent
        color: field.textColor
        font.pixelSize: 13
        wrapMode: TextArea.Wrap
        selectByMouse: true
        topPadding: 10
        bottomPadding: 10
        leftPadding: field.inset
        rightPadding: field.inset
        background: Rectangle {
            color: field.fieldColor
            radius: field.cornerRadius
            border.width: 1
            border.color: area.activeFocus ? field.focusColor : field.borderColor
        }
    }

    Label {
        text: field.hint
        visible: area.text.length === 0 && field.hint.length > 0
        color: field.hintColor
        font.pixelSize: 13
        wrapMode: Text.WordWrap
        maximumLineCount: 2
        elide: Text.ElideRight
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.leftMargin: field.inset
        anchors.rightMargin: field.inset
        anchors.topMargin: 11
    }
}
