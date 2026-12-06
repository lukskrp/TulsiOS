// "Install in your home system": search Arch Linux and the AUR, install the one picked.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.Dialog {
    id: dialog
    readonly property var home: store.homeSystem

    function start() {
        field.text = ""
        open()
        field.forceActiveFocus()
    }
    function install() {
        if (field.text.trim() !== "") {
            home.install(field.text.trim())
            close()
        }
    }

    title: "Install in your home system"
    popupType: QQC2.Popup.Window
    padding: Kirigami.Units.largeSpacing
    modal: true
    preferredWidth: Kirigami.Units.gridUnit * 34
    preferredHeight: Kirigami.Units.gridUnit * 26
    standardButtons: Kirigami.Dialog.NoButton
    customFooterActions: [
        Kirigami.Action {
            text: "Cancel"
            icon.name: "dialog-cancel"
            onTriggered: dialog.close()
        },
        Kirigami.Action {
            text: "Install"
            icon.name: "download"
            enabled: field.text.trim() !== ""
            onTriggered: dialog.install()
        }
    ]

    ColumnLayout {
        spacing: Kirigami.Units.smallSpacing
        QQC2.Label {
            text: "A name from Arch Linux or the AUR. " + dialog.home.notChecked + "."
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
        Kirigami.SearchField {
            id: field
            Layout.fillWidth: true
            delaySearch: true
            onTextChanged: dialog.home.find(text)
            onAccepted: dialog.install()
        }
        QQC2.ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            ListView {
                model: dialog.home.foundModel
                clip: true
                delegate: QQC2.ItemDelegate {
                    required property string name
                    required property string version
                    required property string where
                    required property string about
                    width: ListView.view.width
                    onClicked: field.text = name
                    onDoubleClicked: {
                        field.text = name
                        dialog.install()
                    }
                    contentItem: ColumnLayout {
                        spacing: 0
                        QQC2.Label { text: name + "  " + version + "  ·  " + where; font.bold: true }
                        QQC2.Label { text: about; elide: Text.ElideRight; opacity: 0.7; Layout.fillWidth: true }
                    }
                }
            }
        }
    }
}
