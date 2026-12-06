// Every package A–Z, a page at a time (tulsid Browse, ADR 0051): letters to jump,
// Previous/Next to turn pages, libraries hidden unless asked for.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: page
    property string pageName: "all"
    spacing: Kirigami.Units.smallSpacing

    Flow {
        Layout.fillWidth: true
        Layout.margins: Kirigami.Units.largeSpacing
        spacing: 2
        Repeater {
            model: store.letters
            delegate: QQC2.ToolButton {
                required property string modelData
                text: modelData
                QQC2.ToolTip.text: "Jump to " + modelData
                QQC2.ToolTip.visible: hovered
                QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
                onClicked: store.browseLoad(0, modelData)
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.leftMargin: Kirigami.Units.largeSpacing
        Layout.rightMargin: Kirigami.Units.largeSpacing
        QQC2.Label { text: store.browseStatus; opacity: 0.7; Layout.fillWidth: true }
        QQC2.Switch {
            text: "Show libraries and language packages"
            checked: store.browseNested
            onToggled: store.setBrowseNested(checked)
        }
    }

    Item {
        Layout.fillWidth: true
        Layout.fillHeight: true

        QQC2.BusyIndicator {
            anchors.centerIn: parent
            running: store.browseState === "loading"
            visible: running
        }
        Kirigami.PlaceholderMessage {
            anchors.centerIn: parent
            width: parent.width - Kirigami.Units.gridUnit * 4
            visible: store.browseState === "empty"
            icon.name: "dialog-information"
            text: "Nothing here"
            explanation: store.browseEmptyText
        }
        QQC2.ScrollView {
            anchors.fill: parent
            visible: store.browseState === "list"
            ListView {
                id: list
                model: store.browseModel
                clip: true
                delegate: PackageRow {}
                Connections {
                    target: store
                    function onBrowseChanged() {
                        if (store.browseState === "list")
                            list.positionViewAtBeginning()
                    }
                }
            }
        }
    }

    RowLayout {
        Layout.alignment: Qt.AlignHCenter
        Layout.margins: Kirigami.Units.smallSpacing
        QQC2.Button {
            text: "&Previous"
            icon.name: "go-previous"
            enabled: store.browseCanPrevious
            onClicked: store.browseTurn(-1)
        }
        QQC2.Label { text: store.browsePageLabel }
        QQC2.Button {
            text: "&Next"
            icon.name: "go-next"
            enabled: store.browseCanNext
            onClicked: store.browseTurn(1)
        }
    }
}
