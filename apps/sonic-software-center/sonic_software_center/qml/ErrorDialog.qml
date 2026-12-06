// An error: its first line, and the rest (a build log) under Details (dialogs.show_error).
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.Dialog {
    id: dialog
    property string message: ""
    property string details: ""

    function show(heading, text, more) {
        title = heading
        const lines = text.split("\n")
        message = lines[0]
        details = [lines.slice(1).join("\n").trim(), (more || "").trim()].filter(s => s !== "").join("\n")
        open()
    }

    popupType: QQC2.Popup.Window
    // In a window of its own the content needs its own margins.
    padding: Kirigami.Units.largeSpacing
    modal: true
    preferredWidth: Kirigami.Units.gridUnit * 32
    standardButtons: Kirigami.Dialog.Close

    ColumnLayout {
        spacing: Kirigami.Units.largeSpacing
        QQC2.Label {
            text: dialog.message
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
        QQC2.Button {
            id: toggle
            visible: dialog.details !== ""
            text: "Details"
            checkable: true
            flat: true
            icon.name: checked ? "arrow-down" : "arrow-right"
        }
        QQC2.ScrollView {
            visible: toggle.checked && dialog.details !== ""
            Layout.fillWidth: true
            Layout.preferredHeight: Kirigami.Units.gridUnit * 12
            QQC2.TextArea {
                text: dialog.details
                readOnly: true
                wrapMode: TextEdit.Wrap
                font.family: "monospace"
            }
        }
    }
}
