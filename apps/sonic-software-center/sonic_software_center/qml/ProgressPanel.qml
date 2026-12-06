// The running change and its rebuild output, at the bottom (progress.py): the
// latest line as status, the whole log under Details, open by itself on failure.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: panel
    readonly property int maxLines: 2000
    property int lines: 0
    visible: store.progressShown
    spacing: 0

    Kirigami.Separator { Layout.fillWidth: true }
    RowLayout {
        Layout.fillWidth: true
        Layout.margins: Kirigami.Units.smallSpacing
        QQC2.BusyIndicator {
            running: store.progressRunning
            visible: running
            Layout.preferredWidth: Kirigami.Units.iconSizes.smallMedium
            Layout.preferredHeight: Kirigami.Units.iconSizes.smallMedium
        }
        Kirigami.Icon {
            visible: !store.progressRunning
            source: store.progressFailed ? "dialog-error" : "dialog-ok"
            Layout.preferredWidth: Kirigami.Units.iconSizes.smallMedium
            Layout.preferredHeight: Kirigami.Units.iconSizes.smallMedium
        }
        QQC2.Label {
            text: store.progressStatus
            elide: Text.ElideRight
            Layout.fillWidth: true
        }
        QQC2.Button {
            id: details
            text: "Details"
            checkable: true
        }
        QQC2.ToolButton {
            visible: !store.progressRunning
            icon.name: "window-close"
            onClicked: store.closeProgress()
        }
    }
    QQC2.ScrollView {
        id: scroller
        visible: details.checked
        Layout.fillWidth: true
        Layout.preferredHeight: Kirigami.Units.gridUnit * 10
        QQC2.TextArea {
            id: log
            readOnly: true
            wrapMode: TextEdit.WrapAnywhere
            font.family: "monospace"
        }
    }

    Connections {
        target: store
        function onLogReset() {
            log.text = ""
            panel.lines = 0
            details.checked = false
        }
        function onLogAppended(line) {
            log.append(line)
            panel.lines += 1
            if (panel.lines > panel.maxLines + 500) {
                // Keep the last maxLines lines, as the GTK panel does.
                let cut = 0
                for (let i = 0; i < panel.lines - panel.maxLines; i++)
                    cut = log.text.indexOf("\n", cut) + 1
                log.remove(0, cut)
                panel.lines = panel.maxLines
            }
            log.cursorPosition = log.length
        }
        function onProgressChanged() {
            if (store.progressFailed)
                details.checked = true
        }
    }
}
