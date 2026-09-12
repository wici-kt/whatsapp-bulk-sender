import QtQml
import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Dialogs
import QtQuick.Layouts

ApplicationWindow {
    id: root

    width: 1180
    height: 800
    minimumWidth: 1080
    minimumHeight: 700
    visible: true
    title: qsTr("WhatsApp Sender")

    Material.theme: themePreference === "dark" ? Material.Dark
                  : themePreference === "light" ? Material.Light
                  : Material.System
    Material.accent: root.accentColor
    Material.primary: root.accentColor

    property bool live: !dryRun.checked
    property var attachmentPaths: []
    property var reportHeaders: []
    property string lastReportPath: ""
    property string reportDetail: ""
    property string themePreference: "system"

    readonly property bool dark: Material.theme === Material.Dark
    readonly property color accentColor: dark ? "#55c68a" : "#18794e"
    readonly property color accentHoverColor: dark ? "#6ad39a" : "#1d8f5c"
    readonly property color accentPressColor: dark ? "#45b077" : "#136741"
    readonly property color accentLabelColor: dark ? "#0b1710" : "#ffffff"
    readonly property color accentDisabledColor: dark ? "#274434" : "#b7d3c4"
    readonly property color accentSoftColor: dark ? "#1f3a2b" : "#e2f2e9"
    readonly property color surfaceColor: dark ? "#181d19" : "#ffffff"
    readonly property color canvasColor: dark ? "#111512" : "#f4f6f3"
    readonly property color fieldColor: dark ? "#0f1411" : "#f7f9f6"
    readonly property color textColor: dark ? "#eef5ef" : "#17201b"
    readonly property color mutedColor: dark ? "#a9b5ac" : "#5e6962"
    readonly property color borderColor: dark ? "#303a32" : "#d9dfda"
    readonly property color subtleFillColor: dark ? "#1d241e" : "#eef1ed"
    readonly property color warnColor: dark ? "#e0b062" : "#8a6100"
    readonly property color warnSoftColor: dark ? "#3a2f18" : "#fdf3dd"
    readonly property color dangerColor: dark ? "#f08a8a" : "#a52727"
    readonly property color dangerSoftColor: dark ? "#3a2020" : "#fbe9e9"
    readonly property int radius: 14
    readonly property int fieldRadius: 10
    readonly property int fieldSpacing: 6
    readonly property int tableRowHeight: 26

    readonly property var buttonTheme: ({
        accent: accentColor,
        accentHover: accentHoverColor,
        accentPress: accentPressColor,
        accentLabel: accentLabelColor,
        accentDisabled: accentDisabledColor,
        fill: dark ? "#222a23" : "#ffffff",
        hover: dark ? "#2a332c" : "#f1f4f0",
        press: dark ? "#1b221c" : "#e4e9e3",
        label: textColor,
        outline: dark ? "#39443b" : "#d3dad4",
        disabledFill: dark ? "#1a201b" : "#ececeb",
        disabledLabel: dark ? "#5f6c63" : "#a5ada6"
    })

    function toast(message) {
        toastLabel.text = message
        toastLabelContainer.visible = true
        toastTimer.restart()
    }

    function appendLog(message) {
        logsModel.append({text: message})
        if (logsModel.count > 1000) {
            logsModel.remove(0)
        }
        logsView.positionViewAtEnd()
    }

    function refreshStatus(status) {
        var progress = status.progress || {}
        var total = progress.total || 0
        var current = progress.current || 0
        var percent = progress.percent || 0
        var active = !!status.running
        var paused = !!status.paused
        var stopping = !!status.stopping

        if (active && paused) {
            stateText.text = qsTr("Paused")
            statePill.color = root.warnSoftColor
            stateText.color = root.warnColor
        } else if (active && stopping) {
            stateText.text = qsTr("Stopping")
            statePill.color = root.warnSoftColor
            stateText.color = root.warnColor
        } else if (active) {
            stateText.text = qsTr("Running")
            statePill.color = root.accentSoftColor
            stateText.color = root.accentColor
        } else if (status.error) {
            stateText.text = qsTr("Error")
            statePill.color = root.dangerSoftColor
            stateText.color = root.dangerColor
        } else {
            stateText.text = qsTr("Ready")
            statePill.color = root.subtleFillColor
            stateText.color = root.mutedColor
        }

        pctLabel.text = percent + "%"
        countLabel.text = current + " / " + total
        progressBar.value = percent / 100
        phoneLabel.text = active ? qsTr("Processing recipients") : qsTr("No active recipient")

        startButton.enabled = !active
        pauseButton.enabled = active && !paused
        resumeButton.enabled = active && paused
        stopButton.enabled = active

        if (status.logs && status.logs.length !== logsModel.count) {
            logsModel.clear()
            for (var i = 0; i < status.logs.length; i++) {
                logsModel.append({text: status.logs[i]})
            }
            logsView.positionViewAtEnd()
        }

            reportPanel.visible = !!status.report_available
            if (status.report_available) {
            reportPathLabel.text = status.report_path || ""
            if (lastReportPath !== status.report_path) {
                lastReportPath = status.report_path
                bridge.load_report(status.report_path)
                reportHeaders = reportModel.headers()
            }
        } else {
            reportPathLabel.text = ""
            reportHeaders = []
            reportDetail = ""
            lastReportPath = ""
        }
    }

    function startJob() {
        if (!contactsArea.text.trim()) {
            toast(qsTr("Add at least one recipient."))
            return
        }
        worker.start(
            contactsArea.text,
            messageArea.text,
            delaySpin.value,
            dryRun.checked,
            true,
            attachmentPaths
        )
    }

    function importContacts(url) {
        var localPath = url.toString().replace("file://", "")
        contactsArea.text = bridge.read_text_file(localPath)
        validateContacts()
    }

    function validateContacts() {
        var result = bridge.validate_contacts(contactsArea.text)
        validateLabel.text = result.valid_count + qsTr(" valid")
        if (result.invalid_count) {
            validateLabel.text += "  " + result.invalid_count + qsTr(" ignored: ") + result.invalid.slice(0, 10).join(", ")
        }
    }

    function refreshAttachmentPreview() {
        attachmentModel.clear()
        for (var i = 0; i < attachmentPaths.length; i++) {
            var path = attachmentPaths[i]
            attachmentModel.append({
                preview: bridge.preview_path(path),
                name: bridge.file_name(path),
                path: path
            })
        }
        attachmentInfo.text = attachmentPaths.length
            ? attachmentPaths.length + qsTr(" file(s) ready to send")
            : qsTr("Optional images, videos, or other files.")
    }

    function reportColumnWidth(section) {
        var name = reportHeaders[section] || ""
        switch (name) {
        case "phone": return 150
        case "status": return 96
        case "reason": return 180
        case "message": return 300
        case "timestamp": return 156
        default: return 140
        }
    }

    function isStatusColumn(section) {
        return (reportHeaders[section] || "") === "status"
    }

    function cellColor(section, value) {
        if (!isStatusColumn(section)) {
            return textColor
        }
        if (value === "sent") {
            return accentColor
        }
        if (value === "failed") {
            return dangerColor
        }
        return warnColor
    }

    onAttachmentPathsChanged: refreshAttachmentPreview()

    Connections {
        target: worker
        function onLogMessage(message) {
            root.appendLog(message)
        }
        function onProgressChanged(current, total, phone) {
            root.refreshStatus(worker.status())
        }
        function onFinished(status) {
            root.refreshStatus(status)
        }
        function onFailed(message) {
            root.toast(message)
            root.refreshStatus(worker.status())
        }
    }

    Timer {
        id: statusTimer
        interval: 250
        running: true
        repeat: true
        onTriggered: root.refreshStatus(worker.status())
    }

    Timer {
        id: toastTimer
        interval: 3500
        onTriggered: toastLabelContainer.visible = false
    }

    FileDialog {
        id: contactsFileDialog
        title: qsTr("Import recipient list")
        fileMode: FileDialog.OpenFile
        nameFilters: ["Text files (*.txt)", "All files (*)"]
        onAccepted: {
            if (selectedFiles.length) root.importContacts(selectedFiles[0])
        }
    }

    FileDialog {
        id: attachmentsFileDialog
        title: qsTr("Choose attachments")
        fileMode: FileDialog.OpenFiles
        onAccepted: {
            attachmentPaths = selectedFiles.map(function(url) {
                return url.toString().replace("file://", "")
            })
            root.refreshAttachmentPreview()
        }
    }

    FileDialog {
        id: exportDialog
        title: qsTr("Export report as CSV")
        fileMode: FileDialog.SaveFile
        defaultSuffix: "csv"
        nameFilters: ["CSV files (*.csv)"]
        onAccepted: {
            var target = selectedFile.toString().replace("file://", "")
            bridge.export_csv(root.lastReportPath, target)
            root.toast(qsTr("Exported to ") + target)
        }
    }

    RowLayout {
        anchors.fill: parent
        anchors.margins: 22
        spacing: 18

        ColumnLayout {
            Layout.preferredWidth: 520
            Layout.minimumWidth: 400
            Layout.maximumWidth: 620
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 14

            RowLayout {
                Layout.fillWidth: true
                spacing: 12

                Rectangle {
                    Layout.alignment: Qt.AlignVCenter
                    width: 38
                    height: 38
                    radius: 12
                    color: root.accentColor
                    Label {
                        anchors.centerIn: parent
                        text: "W"
                        color: root.accentLabelColor
                        font.bold: true
                        font.pixelSize: 18
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    Label {
                        text: qsTr("WhatsApp Sender")
                        font.pixelSize: 18
                        font.bold: true
                        color: root.textColor
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                    }
                    Label {
                        text: qsTr("Local control panel. WhatsApp opens separately in Chromium.")
                        color: root.mutedColor
                        font.pixelSize: 12
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                    }
                }

                Rectangle {
                    id: statePill
                    Layout.alignment: Qt.AlignVCenter
                    implicitWidth: stateText.implicitWidth + 24
                    implicitHeight: 28
                    radius: height / 2
                    color: root.subtleFillColor
                    border.width: 1
                    border.color: root.borderColor
                    Label {
                        id: stateText
                        anchors.centerIn: parent
                        text: qsTr("Ready")
                        color: root.mutedColor
                        font.pixelSize: 12
                        font.bold: true
                    }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: 520
                title: qsTr("Compose run")
                cornerRadius: root.radius
                panelColor: root.surfaceColor
                outlineColor: root.borderColor
                titleColor: root.textColor
                spacing: 12

                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.minimumHeight: 140
                    spacing: root.fieldSpacing
                    Label {
                        objectName: "recipientsLabel"
                        text: qsTr("Recipients")
                        color: root.textColor
                        font.pixelSize: 13
                        Layout.fillWidth: true
                    }
                    HintArea {
                        id: contactsArea
                        objectName: "contactsArea"
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.minimumHeight: 96
                        hint: qsTr("+852 9123 4567\n+44 7700 900123")
                        cornerRadius: root.fieldRadius
                        fieldColor: root.fieldColor
                        borderColor: root.borderColor
                        focusColor: root.accentColor
                        textColor: root.textColor
                        hintColor: root.mutedColor
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    StyledButton {
                        text: qsTr("Import .txt")
                        theme: root.buttonTheme
                        onClicked: contactsFileDialog.open()
                    }
                    StyledButton {
                        text: qsTr("Validate")
                        theme: root.buttonTheme
                        onClicked: root.validateContacts()
                    }
                    Label {
                        id: validateLabel
                        text: qsTr("One international number per line.")
                        color: root.mutedColor
                        font.pixelSize: 12
                        Layout.fillWidth: true
                        Layout.leftMargin: 4
                        wrapMode: Text.WordWrap
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.minimumHeight: 106
                    spacing: root.fieldSpacing
                    Label {
                        objectName: "messageLabel"
                        text: qsTr("Message or caption")
                        color: root.textColor
                        font.pixelSize: 13
                        Layout.fillWidth: true
                    }
                    HintArea {
                        id: messageArea
                        objectName: "messageArea"
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.minimumHeight: 72
                        hint: qsTr("Optional when sending an attachment.")
                        cornerRadius: root.fieldRadius
                        fieldColor: root.fieldColor
                        borderColor: root.borderColor
                        focusColor: root.accentColor
                        textColor: root.textColor
                        hintColor: root.mutedColor
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: root.fieldSpacing
                    Label {
                        text: qsTr("Attachments")
                        color: root.textColor
                        font.pixelSize: 13
                        Layout.fillWidth: true
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        StyledButton {
                            text: qsTr("Choose files")
                            theme: root.buttonTheme
                            onClicked: attachmentsFileDialog.open()
                        }
                        Label {
                            id: attachmentInfo
                            text: qsTr("Optional images, videos, or other files.")
                            color: root.mutedColor
                            font.pixelSize: 12
                            Layout.fillWidth: true
                            Layout.leftMargin: 4
                            wrapMode: Text.WordWrap
                        }
                    }
                    ListView {
                        id: attachmentView
                        visible: attachmentModel.count > 0
                        Layout.fillWidth: true
                        Layout.preferredHeight: 74
                        Layout.minimumHeight: 74
                        clip: true
                        spacing: 8
                        orientation: ListView.Horizontal
                        model: ListModel { id: attachmentModel }
                        delegate: Item {
                            width: 96
                            height: 74
                            Rectangle {
                                id: thumbFrame
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.top: parent.top
                                height: 52
                                radius: 8
                                color: root.fieldColor
                                border.width: 1
                                border.color: root.borderColor
                                Image {
                                    anchors.fill: parent
                                    anchors.margins: 2
                                    visible: model.preview.length > 0
                                    source: model.preview ? "file://" + model.preview : ""
                                    fillMode: Image.PreserveAspectFit
                                    asynchronous: true
                                }
                                Label {
                                    anchors.centerIn: parent
                                    visible: model.preview.length === 0
                                    text: qsTr("FILE")
                                    color: root.mutedColor
                                    font.pixelSize: 11
                                    font.bold: true
                                }
                                MouseArea {
                                    anchors.fill: parent
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: bridge.open_file(model.path)
                                }
                            }
                            Label {
                                anchors.top: thumbFrame.bottom
                                anchors.topMargin: 4
                                anchors.left: parent.left
                                anchors.right: parent.right
                                text: model.name
                                color: root.mutedColor
                                font.pixelSize: 10
                                horizontalAlignment: Text.AlignHCenter
                                elide: Text.ElideMiddle
                            }
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    Label {
                        text: qsTr("Delay in seconds")
                        color: root.textColor
                        font.pixelSize: 13
                    }
                    SpinBox {
                        id: delaySpin
                        from: 1
                        to: 10
                        value: 3
                        editable: true
                        Layout.preferredWidth: 140
                    }
                    Label {
                        text: qsTr("Wait time between recipients.")
                        color: root.mutedColor
                        font.pixelSize: 12
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    Label {
                        text: qsTr("Dry run")
                        color: root.textColor
                        font.pixelSize: 13
                    }
                    Switch {
                        id: dryRun
                        checked: true
                    }
                    Label {
                        text: dryRun.checked ? qsTr("Preview only, nothing is sent.")
                                              : qsTr("Live: messages are sent to real recipients.")
                        color: dryRun.checked ? root.mutedColor : root.warnColor
                        font.pixelSize: 12
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    StyledButton {
                        id: startButton
                        text: root.live ? qsTr("Start live send") : qsTr("Start dry run")
                        theme: root.buttonTheme
                        primary: true
                        onClicked: root.startJob()
                    }
                    Item { Layout.fillWidth: true }
                    StyledButton {
                        id: pauseButton
                        text: qsTr("Pause")
                        theme: root.buttonTheme
                        enabled: false
                        onClicked: worker.pause()
                    }
                    StyledButton {
                        id: resumeButton
                        text: qsTr("Resume")
                        theme: root.buttonTheme
                        enabled: false
                        onClicked: worker.resume()
                    }
                    StyledButton {
                        id: stopButton
                        text: qsTr("Stop")
                        theme: root.buttonTheme
                        enabled: false
                        onClicked: worker.stop()
                    }
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumWidth: 420
            spacing: 14

            Panel {
                Layout.fillWidth: true
                title: qsTr("Progress")
                cornerRadius: root.radius
                panelColor: root.surfaceColor
                outlineColor: root.borderColor
                titleColor: root.textColor

                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        text: qsTr("Complete")
                        color: root.mutedColor
                        font.pixelSize: 12
                        Layout.fillWidth: true
                    }
                    Label {
                        id: pctLabel
                        text: "0%"
                        font.pixelSize: 28
                        font.bold: true
                        color: root.textColor
                    }
                }

                ProgressBar {
                    id: progressBar
                    Layout.fillWidth: true
                    from: 0
                    to: 1
                    value: 0
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    Label {
                        id: countLabel
                        text: "0 / 0"
                        color: root.textColor
                        font.pixelSize: 13
                    }
                    Label {
                        id: phoneLabel
                        text: qsTr("No active recipient")
                        color: root.mutedColor
                        font.pixelSize: 12
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        horizontalAlignment: Text.AlignRight
                    }
                }
            }

            Panel {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredHeight: 150
                Layout.minimumHeight: 150
                title: qsTr("Live activity")
                cornerRadius: root.radius
                panelColor: root.surfaceColor
                outlineColor: root.borderColor
                titleColor: root.textColor

                Label {
                    visible: logsModel.count === 0
                    text: qsTr("No activity yet.")
                    color: root.mutedColor
                    font.pixelSize: 12
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                }

                ListView {
                    id: logsView
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: ListModel { id: logsModel }
                    delegate: Label {
                        text: model.text
                        color: root.mutedColor
                        font.pixelSize: 12
                        width: logsView.width
                        wrapMode: Text.WordWrap
                        padding: 1
                    }
                }
            }

            Panel {
                id: reportPanel
                visible: false
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredHeight: 320
                Layout.minimumHeight: 240
                title: qsTr("CSV report")
                cornerRadius: root.radius
                panelColor: root.surfaceColor
                outlineColor: root.borderColor
                titleColor: root.textColor

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    Label {
                        id: reportPathLabel
                        text: ""
                        color: root.mutedColor
                        font.pixelSize: 11
                        Layout.fillWidth: true
                        elide: Text.ElideMiddle
                    }
                    StyledButton {
                        text: qsTr("Export CSV")
                        theme: root.buttonTheme
                        compact: true
                        onClicked: exportDialog.open()
                    }
                    StyledButton {
                        text: qsTr("Open")
                        theme: root.buttonTheme
                        compact: true
                        onClicked: bridge.open_file(root.lastReportPath)
                    }
                }

                Item {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.minimumHeight: 130

                    HorizontalHeaderView {
                        id: reportHeader
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        height: 28
                        clip: true
                        syncView: reportTable
                        delegate: Rectangle {
                            implicitWidth: root.reportColumnWidth(column)
                            implicitHeight: 28
                            color: root.subtleFillColor
                            Label {
                                anchors.fill: parent
                                anchors.leftMargin: 8
                                anchors.rightMargin: 8
                                verticalAlignment: Text.AlignVCenter
                                text: display
                                color: root.textColor
                                font.pixelSize: 12
                                font.bold: true
                                elide: Text.ElideRight
                            }
                        }
                    }

                    TableView {
                        id: reportTable
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: reportHeader.bottom
                        anchors.bottom: parent.bottom
                        clip: true
                        model: reportModel
                        columnWidthProvider: function(column) { return root.reportColumnWidth(column) }
                        rowHeightProvider: function(row) { return root.tableRowHeight }
                        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                        ScrollBar.horizontal: ScrollBar { policy: ScrollBar.AsNeeded }
                        delegate: Rectangle {
                            implicitWidth: root.reportColumnWidth(column)
                            implicitHeight: root.tableRowHeight
                            color: row % 2 ? root.subtleFillColor : root.surfaceColor
                            Label {
                                anchors.fill: parent
                                anchors.leftMargin: 8
                                anchors.rightMargin: 8
                                verticalAlignment: Text.AlignVCenter
                text: model.display
                                color: root.cellColor(column, model.display)
                                font.pixelSize: 12
                                elide: Text.ElideRight
                            }
                            HoverHandler { id: cellHover }
                            TapHandler {
                                onTapped: root.reportDetail = model.display
                            }
                            ToolTip.visible: cellHover.hovered && model.display !== ""
                            ToolTip.text: model.display
                            ToolTip.delay: 600
                        }
                    }
                }

                Label {
                    visible: root.reportDetail.length > 0
                    text: root.reportDetail
                    color: root.mutedColor
                    font.pixelSize: 12
                    wrapMode: Text.WordWrap
                    maximumLineCount: 3
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
            }
        }
    }

    Rectangle {
        id: toastLabelContainer
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 20
        visible: false
        width: Math.min(420, parent.width - 40)
        height: toastLabel.implicitHeight + 24
        color: root.dark ? "#eef5ef" : "#17201b"
        radius: 10
        Label {
            id: toastLabel
            anchors.fill: parent
            anchors.margins: 12
            color: root.canvasColor
            wrapMode: Text.WordWrap
            verticalAlignment: Text.AlignVCenter
        }
    }
}
