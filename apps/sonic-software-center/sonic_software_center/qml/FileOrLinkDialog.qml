// "Install from a File or Link": a download or a link, handed to tulsi-adopt's
// "Install the TulsiOS Way" window (dialogs.file_or_link).
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Dialogs
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.Dialog {
    id: dialog
    property url file: ""

    title: "Install from a File or Link"
    popupType: QQC2.Popup.Window
    // In a window of its own the content needs its own margins.
    padding: Kirigami.Units.largeSpacing
    modal: true
    preferredWidth: Kirigami.Units.gridUnit * 30
    standardButtons: Kirigami.Dialog.NoButton
    customFooterActions: [
        Kirigami.Action {
            text: "&Cancel"
            icon.name: "dialog-cancel"
            onTriggered: dialog.close()
        },
        Kirigami.Action {
            text: "C&ontinue"
            icon.name: "go-next"
            enabled: link.text.trim() !== "" || dialog.file.toString() !== ""
            onTriggered: {
                if (link.text.trim() !== "")
                    store.openAdopt("url", link.text)
                else
                    store.openAdopt("file", dialog.file.toString())
                dialog.close()
            }
        }
    ]
    onOpened: {
        file = ""
        link.text = ""
    }

    ColumnLayout {
        spacing: Kirigami.Units.largeSpacing
        QQC2.Label {
            text: "A .deb, .rpm, AppImage, archive or program you downloaded, or a link to an "
                  + "extension's store page or a download page."
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
        RowLayout {
            QQC2.Button {
                text: "Choose a Downloaded File…"
                icon.name: "document-open"
                onClicked: chooser.open()
            }
            QQC2.Label {
                text: dialog.file.toString() === "" ? "" : decodeURIComponent(dialog.file.toString().split("/").pop())
                elide: Text.ElideMiddle
                Layout.fillWidth: true
            }
        }
        QQC2.TextField {
            id: link
            placeholderText: "…or paste a link"
            Layout.fillWidth: true
        }
    }

    FileDialog {
        id: chooser
        title: "Choose a Downloaded File"
        currentFolder: store.downloadsFolder
        onAccepted: dialog.file = selectedFile
    }
}
