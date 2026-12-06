// My Home System (ADR 0064): what's installed in ~/.local/system, Install…, Install
// a File…, Update All, Undo Last Change, Earlier States.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Dialogs
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: page
    property string pageName: "home-system"
    readonly property var home: store.homeSystem
    spacing: Kirigami.Units.smallSpacing

    QQC2.Label {
        text: page.home.intro
        wrapMode: Text.Wrap
        Layout.fillWidth: true
        Layout.margins: Kirigami.Units.largeSpacing
    }
    Flow {
        Layout.fillWidth: true
        Layout.leftMargin: Kirigami.Units.largeSpacing
        spacing: Kirigami.Units.smallSpacing
        QQC2.Button { text: "Install…"; icon.name: "list-add"; onClicked: installDialog.start() }
        QQC2.Button { text: "Install a File…"; icon.name: "document-open"; onClicked: fileDialog.open() }
        QQC2.Button { text: "Update All"; icon.name: "update-none"; onClicked: page.home.update() }
        QQC2.Button { text: "Undo Last Change"; icon.name: "edit-undo"; onClicked: page.home.undo() }
        QQC2.Button {
            text: "Earlier States"
            icon.name: "view-history"
            onClicked: page.home.loadGenerations()
        }
    }
    QQC2.Label {
        visible: text !== ""
        text: page.home.status
        wrapMode: Text.Wrap
        opacity: 0.7
        Layout.fillWidth: true
        Layout.leftMargin: Kirigami.Units.largeSpacing
    }
    Item {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Kirigami.PlaceholderMessage {
            anchors.centerIn: parent
            width: parent.width - Kirigami.Units.gridUnit * 4
            visible: page.home.installedModel.count === 0
            icon.name: "user-home"
            text: "Nothing in your home system yet"
            explanation: "Install…, or search: results from Arch Linux and the AUR are under TulsiOS's."
        }
        QQC2.ScrollView {
            anchors.fill: parent
            visible: page.home.installedModel.count > 0
            ListView {
                model: page.home.installedModel
                clip: true
                delegate: QQC2.ItemDelegate {
                    required property string name
                    required property string version
                    required property string detail
                    width: ListView.view.width
                    hoverEnabled: false
                    contentItem: RowLayout {
                        ColumnLayout {
                            spacing: 2
                            Layout.fillWidth: true
                            Kirigami.Heading { level: 4; text: name + "  " + version; Layout.fillWidth: true }
                            QQC2.Label { text: detail; opacity: 0.7; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        }
                        QQC2.Button {
                            text: "Remove"
                            icon.name: "edit-delete-remove"
                            Accessible.name: "Remove " + name + " from your home system"
                            onClicked: page.home.remove(name)
                        }
                    }
                }
            }
        }
    }

    HomeInstallDialog { id: installDialog }
    GenerationsDialog { id: generations }
    FileDialog {
        id: fileDialog
        title: "Install a .deb or .rpm file in your home system"
        nameFilters: [".deb and .rpm packages (*.deb *.rpm *.DEB *.RPM)"]
        currentFolder: store.downloadsFolder
        onAccepted: page.home.installFile(selectedFile.toString())
    }
    Connections {
        target: page.home
        function onGenerationsReady(kind, rows) { generations.show(kind, rows) }
    }
}
