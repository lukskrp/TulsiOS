// A question with Cancel and an action, Cancel the default (Enter and Escape cancel),
// for the home system and Express (prompts.py). As the GTK version's confirm().
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.Dialog {
    id: dialog
    property string text: ""
    property string action: ""
    property bool answered: true
    signal answer(bool yes)

    function ask(newTitle, newText, newAction) {
        title = newTitle
        text = newText
        action = newAction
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

    popupType: QQC2.Popup.Window
    padding: Kirigami.Units.largeSpacing
    modal: true
    showCloseButton: false
    preferredWidth: Kirigami.Units.gridUnit * 28
    standardButtons: Kirigami.Dialog.NoButton
    footer: QQC2.DialogButtonBox {
        leftPadding: Kirigami.Units.largeSpacing
        rightPadding: Kirigami.Units.largeSpacing
        bottomPadding: Kirigami.Units.largeSpacing
        QQC2.Button {
            text: "Cancel"
            icon.name: "dialog-cancel"
            Kirigami.MnemonicData.enabled: false
            onClicked: dialog.decide(false)
        }
        QQC2.Button {
            text: dialog.action
            icon.name: "dialog-ok-apply"
            Kirigami.MnemonicData.enabled: false
            onClicked: dialog.decide(true)
        }
    }
    onClosed: {
        if (!answered) {
            answered = true
            answer(false)
        }
    }
    onOpened: keys.forceActiveFocus()

    ColumnLayout {
        QQC2.Label {
            text: dialog.text
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
        // Enter and Escape take the default, Cancel (claimed before any shortcut; see
        // LicenseDialog.qml).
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
                    dialog.decide(false)
                }
            }
        }
    }
}
