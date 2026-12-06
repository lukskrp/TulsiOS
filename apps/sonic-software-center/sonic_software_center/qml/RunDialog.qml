// A long command (tulsi-home, runner.py): a busy indicator, its status, the log under
// Details, and Cancel, which stops it as Ctrl+C would so a change stopped part-way is
// put back. Open while it runs; it can't be closed otherwise. As home_ui.RunDialog.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.Dialog {
    id: dialog
    // The Software Center's; the install wizard gives its own (Adopt.qml).
    property var runner: store.commands
    readonly property int maxLines: 2000
    property int lines: 0

    title: runner.title
    popupType: QQC2.Popup.Window
    padding: Kirigami.Units.largeSpacing
    modal: true
    showCloseButton: false
    closePolicy: QQC2.Popup.NoAutoClose
    preferredWidth: Kirigami.Units.gridUnit * 32
    standardButtons: Kirigami.Dialog.NoButton
    footer: QQC2.DialogButtonBox {
        leftPadding: Kirigami.Units.largeSpacing
        rightPadding: Kirigami.Units.largeSpacing
        bottomPadding: Kirigami.Units.largeSpacing
        QQC2.Button {
            text: "Cancel"
            icon.name: "dialog-cancel"
            enabled: dialog.runner.running
            onClicked: dialog.runner.cancel()
        }
    }

    Connections {
        target: dialog.runner
        function onChanged() {
            if (dialog.runner.shown && !dialog.visible)
                dialog.open()
            else if (!dialog.runner.shown && dialog.visible)
                dialog.close()
        }
        function onLogCleared() {
            log.text = ""
            dialog.lines = 0
        }
        function onLineAdded(line) {
            log.append(line)
            dialog.lines += 1
            if (dialog.lines > dialog.maxLines + 500) {
                let cut = 0
                for (let i = 0; i < dialog.lines - dialog.maxLines; i++)
                    cut = log.text.indexOf("\n", cut) + 1
                log.remove(0, cut)
                dialog.lines = dialog.maxLines
            }
            log.cursorPosition = log.length
        }
    }

    ColumnLayout {
        spacing: Kirigami.Units.largeSpacing
        RowLayout {
            QQC2.BusyIndicator {
                running: dialog.runner.running
                Layout.preferredWidth: Kirigami.Units.iconSizes.medium
                Layout.preferredHeight: Kirigami.Units.iconSizes.medium
            }
            QQC2.Label {
                text: dialog.runner.status
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
        QQC2.Button {
            id: details
            text: "Details"
            checkable: true
            flat: true
            icon.name: checked ? "arrow-down" : "arrow-right"
        }
        QQC2.ScrollView {
            visible: details.checked
            Layout.fillWidth: true
            Layout.preferredHeight: Kirigami.Units.gridUnit * 12
            QQC2.TextArea {
                id: log
                readOnly: true
                wrapMode: TextEdit.WrapAnywhere
                font.family: "monospace"
            }
        }
    }
}
