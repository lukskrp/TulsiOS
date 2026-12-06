// "Approve System Change": what an AI agent asks to change, and why. Reject is the
// default (Enter and Escape reject); the window stays on top. As approve.run_dialog.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

QQC2.ApplicationWindow {
    id: window
    title: "Approve System Change"
    flags: Qt.Window | Qt.WindowStaysOnTopHint
    width: Kirigami.Units.gridUnit * 34
    minimumHeight: Math.min(content.implicitHeight + Kirigami.Units.gridUnit * 2, Kirigami.Units.gridUnit * 40)
    height: minimumHeight
    visible: true

    function reject() { window.close() }
    function approve() {
        request.approve()
        window.close()
    }

    ColumnLayout {
        id: content
        anchors.fill: parent
        anchors.margins: Kirigami.Units.gridUnit
        spacing: Kirigami.Units.largeSpacing

        RowLayout {
            spacing: Kirigami.Units.largeSpacing
            Layout.fillWidth: true
            Kirigami.Icon {
                source: "dialog-warning"
                Layout.preferredWidth: Kirigami.Units.iconSizes.large
                Layout.preferredHeight: Kirigami.Units.iconSizes.large
                Layout.alignment: Qt.AlignTop
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing
                Kirigami.Heading { level: 2; text: request.title; wrapMode: Text.Wrap; Layout.fillWidth: true }
                QQC2.Label { text: "Requested by " + request.requester + "."; opacity: 0.7; wrapMode: Text.Wrap; Layout.fillWidth: true }
                QQC2.Label {
                    text: "<b>Reason given:</b> " + request.reason.replace(/&/g, "&amp;").replace(/</g, "&lt;")
                    textFormat: Text.StyledText
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                QQC2.Label { text: "Changes:"; font.bold: true }
                Repeater {
                    model: request.changes
                    QQC2.Label {
                        required property string modelData
                        text: "• " + modelData
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                QQC2.Label {
                    text: "The system configuration will be rebuilt. You can undo this later in the "
                          + "Software Center's History tab."
                    opacity: 0.7
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }
        }

        // The exact change, coloured: green added, red removed.
        QQC2.ScrollView {
            visible: request.diff.length > 0
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: Kirigami.Units.gridUnit * 8
            ListView {
                model: request.diff
                clip: true
                delegate: QQC2.Label {
                    required property var modelData
                    text: modelData.text
                    font.family: "monospace"
                    color: modelData.kind === "added" ? "#2e7d32"
                         : modelData.kind === "removed" ? "#c62828" : Kirigami.Theme.textColor
                }
            }
        }

        RowLayout {
            Layout.alignment: Qt.AlignRight
            QQC2.Button {
                text: "Reject"
                Kirigami.MnemonicData.enabled: false
                onClicked: window.reject()
            }
            QQC2.Button {
                text: "Approve and Apply"
                highlighted: true
                Kirigami.MnemonicData.enabled: false
                onClicked: window.approve()
            }
        }

        // Enter and Escape reject (the default), claimed before any shortcut.
        Item {
            id: keys
            focus: true
            Keys.onShortcutOverride: (event) => {
                event.accepted = event.key === Qt.Key_Return || event.key === Qt.Key_Enter
                    || event.key === Qt.Key_Escape
            }
            Keys.onPressed: (event) => {
                if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Escape) {
                    event.accepted = true
                    window.reject()
                }
            }
        }
    }
    Component.onCompleted: {
        keys.forceActiveFocus()
        window.raise()
        window.requestActivate()
    }
}
