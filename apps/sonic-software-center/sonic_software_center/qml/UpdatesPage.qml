// A newer TulsiOS release, checked when the page opens (ADR 0017).
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Item {
    id: page
    property string pageName: "updates"

    ColumnLayout {
        anchors.centerIn: parent
        width: Math.min(parent.width - Kirigami.Units.gridUnit * 4, Kirigami.Units.gridUnit * 30)
        spacing: Kirigami.Units.largeSpacing

        Kirigami.Icon {
            source: "system-software-update"
            Layout.alignment: Qt.AlignHCenter
            Layout.preferredWidth: Kirigami.Units.iconSizes.huge
            Layout.preferredHeight: Kirigami.Units.iconSizes.huge
        }
        Kirigami.Heading {
            level: 2
            text: store.updatesTitle
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
            Layout.fillWidth: true
        }
        QQC2.Label {
            text: store.updatesDetail
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
            opacity: 0.7
            Layout.fillWidth: true
        }
        QQC2.BusyIndicator {
            running: store.updatesChecking
            visible: running
            Layout.alignment: Qt.AlignHCenter
        }
        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            QQC2.Button {
                text: "Check Again"
                enabled: !store.updatesChecking
                onClicked: store.checkUpdates()
            }
            QQC2.Button {
                text: "Upgrade"
                highlighted: true
                visible: store.updatesCanUpgrade
                enabled: !store.busy
                onClicked: store.requestUpgrade()
            }
        }
    }
}
