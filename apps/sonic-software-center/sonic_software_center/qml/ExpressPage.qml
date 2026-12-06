// Express (ADR 0061): what's in ~/Express, Update, Undo, History, Add a Tool….
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: page
    property string pageName: "express"
    readonly property var express: store.expressTools
    spacing: Kirigami.Units.smallSpacing

    QQC2.Label {
        text: page.express.pageIntro
        wrapMode: Text.Wrap
        Layout.fillWidth: true
        Layout.margins: Kirigami.Units.largeSpacing
    }
    RowLayout {
        Layout.leftMargin: Kirigami.Units.largeSpacing
        QQC2.Button {
            text: "Add a Tool…"
            icon.name: "list-add"
            enabled: !page.express.busy
            onClicked: addDialog.start()
        }
        QQC2.Button {
            text: "Update All"
            icon.name: "update-none"
            enabled: !page.express.busy
            onClicked: page.express.updateAll()
        }
        QQC2.Button {
            text: "Undo Last Change"
            icon.name: "edit-undo"
            enabled: !page.express.busy
            onClicked: page.express.undo()
        }
        QQC2.Button {
            text: "History"
            icon.name: "view-history"
            onClicked: page.express.showHistory()
        }
    }
    RowLayout {
        Layout.leftMargin: Kirigami.Units.largeSpacing
        Layout.rightMargin: Kirigami.Units.largeSpacing
        QQC2.BusyIndicator {
            running: page.express.busy
            visible: running
            Layout.preferredWidth: Kirigami.Units.iconSizes.small
            Layout.preferredHeight: Kirigami.Units.iconSizes.small
        }
        QQC2.Label {
            text: page.express.status
            wrapMode: Text.Wrap
            opacity: 0.7
            Layout.fillWidth: true
        }
    }
    Item {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Kirigami.PlaceholderMessage {
            anchors.centerIn: parent
            width: parent.width - Kirigami.Units.gridUnit * 4
            visible: page.express.toolsModel.count === 0
            icon.name: "media-seek-forward"
            text: "Nothing in Express yet"
            explanation: "Add a Tool…, or an agent from the AI Agents page."
        }
        QQC2.ScrollView {
            anchors.fill: parent
            visible: page.express.toolsModel.count > 0
            ListView {
                model: page.express.toolsModel
                clip: true
                delegate: QQC2.ItemDelegate {
                    required property string tool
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
                            text: "Update"
                            enabled: !page.express.busy
                            onClicked: page.express.update(tool)
                        }
                        QQC2.Button {
                            text: "Remove"
                            enabled: !page.express.busy
                            onClicked: page.express.remove(tool)
                        }
                    }
                }
            }
        }
    }

    ExpressAddDialog { id: addDialog }
}
