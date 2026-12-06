// "Try ATTR" (ADR 0057): getting it, then running it; nothing installed. Install hands
// it to the Software Center. As try_app.TryWindow.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

QQC2.ApplicationWindow {
    id: window
    title: "Try " + trial.attr
    width: Kirigami.Units.gridUnit * 26
    // Room for its longest text (trying it, or why it can't be), with the buttons at
    // the bottom. A size from the content was too small: wrapped labels give one
    // line's height, and the window manager keeps a window's first size.
    minimumWidth: Kirigami.Units.gridUnit * 22
    minimumHeight: Kirigami.Units.gridUnit * 13
    height: minimumHeight
    visible: true

    ColumnLayout {
        id: content
        anchors.fill: parent
        anchors.margins: Kirigami.Units.gridUnit
        spacing: Kirigami.Units.largeSpacing

        Kirigami.Heading { level: 3; text: trial.heading; wrapMode: Text.Wrap; Layout.fillWidth: true }
        QQC2.Label {
            visible: text !== ""
            text: trial.text
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
        QQC2.BusyIndicator { running: trial.busy; visible: running }
        QQC2.Label {
            visible: text !== ""
            text: trial.detail
            wrapMode: Text.Wrap
            maximumLineCount: 3
            elide: Text.ElideRight
            opacity: 0.7
            Layout.fillWidth: true
        }
        Item { Layout.fillHeight: true }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            QQC2.Button { text: "Close"; onClicked: window.close() }
            QQC2.Button {
                visible: trial.canInstall
                text: "Install"
                highlighted: true
                onClicked: trial.install()
            }
        }
    }
}
