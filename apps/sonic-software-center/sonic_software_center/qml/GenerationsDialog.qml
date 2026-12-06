// "Earlier states of your home system": one kept before each change; go back to one.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.Dialog {
    id: dialog
    property string kind: "none"
    property var rows: []

    function show(newKind, newRows) {
        kind = newKind
        rows = newRows
        open()
    }

    title: "Earlier states of your home system"
    popupType: QQC2.Popup.Window
    padding: Kirigami.Units.largeSpacing
    modal: true
    preferredWidth: Kirigami.Units.gridUnit * 30
    standardButtons: Kirigami.Dialog.Close

    ColumnLayout {
        spacing: Kirigami.Units.smallSpacing
        QQC2.Label {
            visible: dialog.rows.length === 0
            text: dialog.kind !== "none" ? "None kept yet: one is kept before each change."
                : "None kept: this disk can't keep them cheaply (they need btrfs or reflink copies)."
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
        Repeater {
            model: dialog.rows
            delegate: RowLayout {
                required property var modelData
                Layout.fillWidth: true
                QQC2.Label {
                    text: modelData.when + "   before: " + modelData.before
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
                QQC2.Button {
                    text: "Go Back to This"
                    onClicked: {
                        dialog.close()
                        store.homeSystem.rollback(modelData.n)
                    }
                }
            }
        }
    }
}
