// "Confirm Changes": what will change, Cancel or Apply (Enter applies), as the GTK
// version's dialogs.confirm. Its own window, so the title exists for X (and tests).
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.Dialog {
    id: dialog
    property string heading: ""
    property var changes: []
    property string applyLabel: "Apply"
    property bool answered: true
    signal answer(bool yes)

    function ask(newHeading, newChanges, newApplyLabel) {
        heading = newHeading
        changes = newChanges
        applyLabel = newApplyLabel
        answered = false
        open()
    }
    function decide(yes) {
        if (!answered) {
            answered = true
            answer(yes)
        }
        close()
    }

    title: "Confirm Changes"
    popupType: QQC2.Popup.Window
    // In a window of its own the content needs its own margins.
    padding: Kirigami.Units.largeSpacing
    modal: true
    showCloseButton: false
    preferredWidth: Kirigami.Units.gridUnit * 28
    standardButtons: Kirigami.Dialog.NoButton
    customFooterActions: [
        Kirigami.Action {
            text: "Cancel"
            icon.name: "dialog-cancel"
            onTriggered: dialog.decide(false)
        },
        Kirigami.Action {
            text: dialog.applyLabel
            icon.name: "dialog-ok-apply"
            onTriggered: dialog.decide(true)
        }
    ]
    onClosed: {
        if (!answered) {
            answered = true
            answer(false)
        }
    }

    ColumnLayout {
        spacing: Kirigami.Units.largeSpacing
        Kirigami.Heading {
            level: 3
            text: dialog.heading
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
        Repeater {
            model: dialog.changes
            delegate: QQC2.Label {
                required property string modelData
                text: "• " + modelData
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
        QQC2.Label {
            text: "The system configuration is rebuilt; this can take a few minutes. You can undo it later."
            wrapMode: Text.Wrap
            opacity: 0.7
            Layout.fillWidth: true
        }
        // The keys, on an item that has the focus while the dialog is open: Enter
        // applies (the default), Escape cancels. Claimed at "shortcut override", before
        // any shortcut (see LicenseDialog.qml).
        Item {
            id: keys
            focus: true
            Keys.onShortcutOverride: (event) => {
                event.accepted = event.key === Qt.Key_Return || event.key === Qt.Key_Enter
                    || event.key === Qt.Key_Escape
            }
            Keys.onPressed: (event) => {
                if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                    event.accepted = true
                    dialog.decide(true)
                } else if (event.key === Qt.Key_Escape) {
                    event.accepted = true
                    dialog.decide(false)
                }
            }
        }
    }
    onOpened: keys.forceActiveFocus()
}
