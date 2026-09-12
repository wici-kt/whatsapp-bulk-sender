import QtQuick
import QtQuick.Controls

Button {
    id: control

    property var theme: ({
        accent: "#18794e", accentHover: "#1d8f5c", accentPress: "#136741",
        accentLabel: "#ffffff", accentDisabled: "#b7d3c4",
        fill: "#ffffff", hover: "#f1f4f0", press: "#e4e9e3",
        label: "#17201b", outline: "#d3dad4",
        disabledFill: "#eceeeb", disabledLabel: "#a5ada6"
    })
    property bool primary: false
    property bool compact: false
    property int cornerRadius: 10

    readonly property color fillColor: primary ? theme.accent : theme.fill
    readonly property color hoverColor: primary ? theme.accentHover : theme.hover
    readonly property color pressColor: primary ? theme.accentPress : theme.press
    readonly property color labelColor: primary ? theme.accentLabel : theme.label
    readonly property color disabledFillColor: primary ? theme.accentDisabled : theme.disabledFill
    readonly property color disabledLabelColor: primary ? theme.accentLabel : theme.disabledLabel

    implicitHeight: compact ? 30 : 34
    implicitWidth: Math.max(primary ? 150 : 88, contentLabel.implicitWidth + 30)
    leftPadding: 15
    rightPadding: 15

    HoverHandler {
        id: hover
    }

    contentItem: Label {
        id: contentLabel
        text: control.text
        font.pixelSize: 13
        font.bold: control.primary
        color: control.enabled ? control.labelColor : control.disabledLabelColor
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }

    background: Rectangle {
        radius: control.cornerRadius
        color: !control.enabled ? control.disabledFillColor
             : control.pressed ? control.pressColor
             : hover.hovered ? control.hoverColor
             : control.fillColor
        border.width: control.primary ? 0 : 1
        border.color: control.theme.outline
    }
}
