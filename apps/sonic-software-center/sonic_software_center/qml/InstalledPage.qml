// What you added; a package made on this computer can keep its download (ADR 0018).
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Item {
    id: page
    property string pageName: "installed"

    Kirigami.PlaceholderMessage {
        anchors.centerIn: parent
        width: parent.width - Kirigami.Units.gridUnit * 4
        visible: store.installedModel.count === 0
        icon.name: "package-x-generic"
        text: "Nothing installed yet"
        explanation: "Software you install here is listed on this page."
    }
    QQC2.ScrollView {
        anchors.fill: parent
        visible: store.installedModel.count > 0
        ListView {
            model: store.installedModel
            clip: true
            delegate: PackageRow {}
        }
    }
}
