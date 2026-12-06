// One package: icon, name (with the other toolkit's mark), version, description, and
// Donate, Try and Install/Remove, as the GTK version's PackageRow (rows.py).
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

QQC2.ItemDelegate {
    id: row
    // The model row's roles (models.PACKAGE_ROLES).
    required property string attr
    required property string title
    required property string subtitle
    required property string description
    required property bool installed
    required property bool local
    required property bool kept
    required property bool canTry
    required property string mainProgram
    required property string mark
    required property string markTip
    required property string donateUrl
    required property string donateWho
    required property string iconName

    width: ListView.view ? ListView.view.width : parent.width
    hoverEnabled: false
    down: false

    contentItem: RowLayout {
        spacing: Kirigami.Units.largeSpacing

        Kirigami.Icon {
            source: row.iconName
            fallback: "package-x-generic"
            Layout.preferredWidth: Kirigami.Units.iconSizes.large
            Layout.preferredHeight: Kirigami.Units.iconSizes.large
            Layout.alignment: Qt.AlignVCenter
        }

        ColumnLayout {
            spacing: 2
            Layout.fillWidth: true

            // The name, then the mark right after it; the name gives way (elides) only
            // when the row is too narrow for both.
            RowLayout {
                spacing: Kirigami.Units.smallSpacing
                Layout.fillWidth: true
                Kirigami.Heading {
                    level: 4
                    text: row.title
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                    Layout.maximumWidth: Math.ceil(implicitWidth) + 1
                }
                // Made with the toolkit the desktop doesn't use (ADR 0065).
                QQC2.Label {
                    visible: row.mark !== ""
                    text: row.mark
                    font: Kirigami.Theme.smallFont
                    opacity: 0.7
                    QQC2.ToolTip.text: row.markTip
                    QQC2.ToolTip.visible: markHover.hovered
                    QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
                    HoverHandler { id: markHover }
                }
                Item { Layout.fillWidth: true }
            }
            QQC2.Label {
                visible: row.subtitle !== ""
                text: row.subtitle
                opacity: 0.7
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
            QQC2.Label {
                visible: row.description !== ""
                text: row.description
                wrapMode: Text.Wrap
                maximumLineCount: 2
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
            // Made on this computer from a download (ADR 0018).
            QQC2.CheckBox {
                visible: row.local && row.installed
                checked: row.kept
                enabled: !store.busy
                text: "Keep its downloaded file, so it can always be rebuilt"
                onToggled: store.setKept(row.attr, checked)
            }
        }

        // Projects that live on donations say so (ADR 0032).
        QQC2.Button {
            visible: row.donateUrl !== ""
            text: "Donate"
            flat: true
            QQC2.ToolTip.text: "Support " + row.donateWho + ": " + row.donateUrl
            QQC2.ToolTip.visible: hovered
            QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
            onClicked: Qt.openUrlExternally(row.donateUrl)
            Layout.alignment: Qt.AlignVCenter
        }
        // Try it first, without installing (ADR 0057).
        QQC2.Button {
            visible: row.canTry
            text: "Try"
            QQC2.ToolTip.text: "Run " + row.title + " without installing it; nothing on the system changes"
            QQC2.ToolTip.visible: hovered
            QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
            onClicked: store.tryPackage(row.attr, row.mainProgram)
            Layout.alignment: Qt.AlignVCenter
        }
        QQC2.Button {
            text: row.installed ? "Remove" : "Install"
            icon.name: row.installed ? "edit-delete-remove" : "download"
            enabled: !store.busy
            highlighted: !row.installed
            Layout.preferredWidth: Kirigami.Units.gridUnit * 6
            Layout.alignment: Qt.AlignVCenter
            QQC2.ToolTip.text: (row.installed ? "Remove " : "Install ") + row.title
                               + (row.installed ? " from this system" : " on this system")
            QQC2.ToolTip.visible: hovered
            QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
            onClicked: row.installed ? store.remove(row.attr) : store.install(row.attr)
        }
    }
}
