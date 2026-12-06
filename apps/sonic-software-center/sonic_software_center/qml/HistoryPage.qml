// Every change, by the person or an agent; any of them can be undone (ADR 0055).
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: page
    property string pageName: "history"
    spacing: Kirigami.Units.smallSpacing

    RowLayout {
        Layout.fillWidth: true
        Layout.margins: Kirigami.Units.largeSpacing
        QQC2.Label {
            text: "Every change is recorded, by you or by an agent. Undo any of them; later changes stay."
            wrapMode: Text.Wrap
            opacity: 0.7
            Layout.fillWidth: true
        }
        QQC2.Button {
            text: "Undo Latest Change"
            icon.name: "edit-undo"
            enabled: store.historyCanUndo
            onClicked: store.requestUndo()
        }
    }
    QQC2.ScrollView {
        Layout.fillWidth: true
        Layout.fillHeight: true
        ListView {
            model: store.historyModel
            clip: true
            delegate: QQC2.ItemDelegate {
                required property string title
                required property string meta
                required property string commit
                required property string summary
                required property bool canUndo
                width: ListView.view.width
                hoverEnabled: false
                contentItem: RowLayout {
                    ColumnLayout {
                        spacing: 2
                        Layout.fillWidth: true
                        Kirigami.Heading { level: 4; text: title; elide: Text.ElideRight; Layout.fillWidth: true }
                        QQC2.Label { text: meta; opacity: 0.7; elide: Text.ElideRight; Layout.fillWidth: true }
                    }
                    QQC2.Button {
                        visible: canUndo
                        text: "Undo"
                        enabled: !store.busy
                        QQC2.ToolTip.text: "Take back this change; later changes stay"
                        QQC2.ToolTip.visible: hovered
                        QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
                        onClicked: store.undoChange(commit, summary)
                    }
                }
            }
        }
    }
}
