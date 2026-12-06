// "Add a Tool to Express": mise's registry, searched as you type, or any mise spec.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.Dialog {
    id: dialog
    readonly property var express: store.expressTools

    function start() {
        field.text = ""
        express.filterRegistry("")
        open()
        field.forceActiveFocus()
    }
    function add() {
        if (field.text.trim() !== "") {
            express.add(field.text)
            close()
        }
    }

    title: "Add a Tool to Express"
    popupType: QQC2.Popup.Window
    padding: Kirigami.Units.largeSpacing
    modal: true
    preferredWidth: Kirigami.Units.gridUnit * 28
    preferredHeight: Kirigami.Units.gridUnit * 26
    standardButtons: Kirigami.Dialog.NoButton
    customFooterActions: [
        Kirigami.Action {
            text: "Cancel"
            icon.name: "dialog-cancel"
            onTriggered: dialog.close()
        },
        Kirigami.Action {
            text: "Add"
            icon.name: "list-add"
            enabled: field.text.trim() !== ""
            onTriggered: dialog.add()
        }
    ]

    ColumnLayout {
        spacing: Kirigami.Units.smallSpacing
        QQC2.Label {
            text: "A tool's name (node, go, ripgrep, …) or a mise spec (npm:@scope/package, pipx:package, name@version)."
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
        Kirigami.SearchField {
            id: field
            Layout.fillWidth: true
            delaySearch: true
            onTextChanged: dialog.express.filterRegistry(text)
            onAccepted: dialog.add()
        }
        QQC2.ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            ListView {
                model: dialog.express.registryModel
                clip: true
                delegate: QQC2.ItemDelegate {
                    required property string name
                    required property string backends
                    width: ListView.view.width
                    text: name + "  —  " + backends
                    onClicked: field.text = name
                    onDoubleClicked: {
                        field.text = name
                        dialog.add()
                    }
                }
            }
        }
    }
}
