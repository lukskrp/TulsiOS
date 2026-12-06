// Good software to start with, by what people want to do (featured.json, ADR 0034),
// then suggested web apps (webapps.json, ADR 0036).
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

QQC2.ScrollView {
    id: page
    property string pageName: "featured"
    contentWidth: availableWidth

    ColumnLayout {
        width: page.availableWidth
        spacing: Kirigami.Units.largeSpacing

        Repeater {
            model: store.featuredSections
            delegate: ColumnLayout {
                required property var modelData
                Layout.fillWidth: true
                Layout.margins: Kirigami.Units.largeSpacing
                spacing: Kirigami.Units.smallSpacing

                Kirigami.Heading { level: 3; text: modelData.title }
                QQC2.Label {
                    visible: modelData.intro !== ""
                    text: modelData.intro
                    wrapMode: Text.Wrap
                    opacity: 0.7
                    Layout.fillWidth: true
                }
                Kirigami.Card {
                    Layout.fillWidth: true
                    contentItem: ColumnLayout {
                        spacing: 0
                        Repeater {
                            model: modelData.items
                            delegate: PackageRow { Layout.fillWidth: true }
                        }
                    }
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.margins: Kirigami.Units.largeSpacing
            spacing: Kirigami.Units.smallSpacing

            Kirigami.Heading { level: 3; text: "Web apps" }
            QQC2.Label {
                text: "Websites as apps in the menu, each in its own window with its own logins. "
                      + "Web App Manager (in the menu) adds any other site."
                wrapMode: Text.Wrap
                opacity: 0.7
                Layout.fillWidth: true
            }
            Kirigami.Card {
                Layout.fillWidth: true
                contentItem: ColumnLayout {
                    spacing: 0
                    Repeater {
                        model: store.webappsModel
                        delegate: QQC2.ItemDelegate {
                            required property string name
                            required property string blurb
                            required property string url
                            required property bool added
                            required property bool working
                            Layout.fillWidth: true
                            hoverEnabled: false
                            contentItem: RowLayout {
                                spacing: Kirigami.Units.largeSpacing
                                Kirigami.Icon {
                                    source: "webapp-manager"
                                    fallback: "internet-web-browser"
                                    Layout.preferredWidth: Kirigami.Units.iconSizes.medium
                                    Layout.preferredHeight: Kirigami.Units.iconSizes.medium
                                }
                                ColumnLayout {
                                    spacing: 2
                                    Layout.fillWidth: true
                                    Kirigami.Heading { level: 4; text: name }
                                    QQC2.Label {
                                        text: blurb
                                        wrapMode: Text.Wrap
                                        opacity: 0.7
                                        Layout.fillWidth: true
                                    }
                                }
                                QQC2.Button {
                                    text: added ? "Remove" : "Add to Menu"
                                    enabled: !working
                                    onClicked: store.toggleWebapp(url)
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
