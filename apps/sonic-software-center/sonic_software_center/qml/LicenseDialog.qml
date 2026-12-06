// "Software Licence": an allow-listed unfree package's licence, to accept before
// installing (dialogs.accept_license). Cancel is the default; Alt+A accepts.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.Dialog {
    id: dialog
    property string packageTitle: ""
    property string licenseName: ""
    property string licenseUrl: ""
    property bool answered: true
    signal answer(bool accept)

    function ask(newTitle, newName, newUrl) {
        packageTitle = newTitle
        licenseName = newName
        licenseUrl = newUrl
        answered = false
        open()
    }
    function decide(accept) {
        if (!answered) {
            answered = true
            answer(accept)
        }
        close()
    }

    title: "Software Licence"
    popupType: QQC2.Popup.Window
    // In a window of its own the content needs its own margins.
    padding: Kirigami.Units.largeSpacing
    modal: true
    showCloseButton: false
    preferredWidth: Kirigami.Units.gridUnit * 28
    standardButtons: Kirigami.Dialog.NoButton
    // Its own buttons, without Kirigami's automatic mnemonics (in a KDE session they
    // would put shortcuts on Alt+letters); Alt+A is handled by the key item below.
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
            text: "Accept Licence"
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

    ColumnLayout {
        spacing: Kirigami.Units.largeSpacing
        Kirigami.Heading {
            level: 3
            text: dialog.packageTitle + " is proprietary software"
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
        QQC2.Label {
            text: "It is distributed under its vendor's licence, not a free-software licence:\n"
                  + dialog.licenseName + "\n\nTo install it, you must accept this licence. TulsiOS records "
                  + "that you did, and allows this one package. AI agents cannot accept licences for you."
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
        Kirigami.UrlButton {
            visible: dialog.licenseUrl !== ""
            url: dialog.licenseUrl
            text: "Read the licence"
        }
        // The keys, on an item that has the focus while the dialog is open: Alt+A
        // accepts, Enter and Escape take the default, Cancel. Claimed at "shortcut
        // override", before any shortcut: in a KDE session Kirigami gives controls
        // automatic Alt mnemonics, and one on Alt+A would take the key first.
        Item {
            id: keys
            focus: true
            function ours(event) {
                return (event.key === Qt.Key_A && (event.modifiers & Qt.AltModifier))
                    || event.key === Qt.Key_Return || event.key === Qt.Key_Enter
                    || event.key === Qt.Key_Escape
            }
            Keys.onShortcutOverride: (event) => { event.accepted = ours(event) }
            Keys.onPressed: (event) => {
                if (event.key === Qt.Key_A && (event.modifiers & Qt.AltModifier)) {
                    event.accepted = true
                    dialog.decide(true)
                } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter
                           || event.key === Qt.Key_Escape) {
                    event.accepted = true
                    dialog.decide(false)
                }
            }
        }
    }
    onOpened: keys.forceActiveFocus()
}
