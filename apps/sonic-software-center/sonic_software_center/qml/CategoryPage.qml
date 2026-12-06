// A category's apps (categories.json, ADR 0051), each one click to install. One page
// for all of them: it shows store.currentSection.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

QQC2.ScrollView {
    id: page
    property string pageName: "category"
    readonly property var section: store.currentSection
    contentWidth: availableWidth

    ColumnLayout {
        width: page.availableWidth
        spacing: Kirigami.Units.largeSpacing
        visible: page.section !== null

        RowLayout {
            Layout.fillWidth: true
            Layout.margins: Kirigami.Units.largeSpacing
            spacing: Kirigami.Units.largeSpacing
            Kirigami.Icon {
                source: page.section ? page.section.icon : ""
                Layout.preferredWidth: Kirigami.Units.iconSizes.large
                Layout.preferredHeight: Kirigami.Units.iconSizes.large
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Kirigami.Heading { level: 2; text: page.section ? page.section.title : "" }
                QQC2.Label {
                    visible: text !== ""
                    text: page.section ? page.section.intro : ""
                    wrapMode: Text.Wrap
                    opacity: 0.7
                    Layout.fillWidth: true
                }
            }
        }

        Kirigami.Card {
            Layout.fillWidth: true
            Layout.leftMargin: Kirigami.Units.largeSpacing
            Layout.rightMargin: Kirigami.Units.largeSpacing
            contentItem: ColumnLayout {
                spacing: 0
                Repeater {
                    model: page.section ? page.section.items : null
                    delegate: PackageRow { Layout.fillWidth: true }
                }
            }
        }

        QQC2.Button {
            text: "See All Software A–Z"
            flat: true
            Layout.leftMargin: Kirigami.Units.largeSpacing
            Layout.bottomMargin: Kirigami.Units.largeSpacing
            onClicked: store.showPage("all")
        }
    }
}
