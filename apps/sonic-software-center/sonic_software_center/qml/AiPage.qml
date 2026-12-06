// Agent CLIs and local model runners (ai-agents.json, ADR 0023), the hardware check
// one click away, and Express's "Newest now" for the agents (ADR 0061).
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

QQC2.ScrollView {
    id: page
    property string pageName: "ai"
    readonly property var express: store.expressTools
    contentWidth: availableWidth

    ColumnLayout {
        width: page.availableWidth
        spacing: Kirigami.Units.largeSpacing

        RowLayout {
            Layout.fillWidth: true
            Layout.margins: Kirigami.Units.largeSpacing
            spacing: Kirigami.Units.largeSpacing
            Kirigami.Icon {
                source: "org.tulsi.AIAgents"
                fallback: "applications-development"
                Layout.preferredWidth: Kirigami.Units.iconSizes.large
                Layout.preferredHeight: Kirigami.Units.iconSizes.large
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                QQC2.Label {
                    text: "Cloud agents run on their company's servers: you need an account, not a fast "
                          + "computer. Local models run here, privately, if your hardware allows."
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                QQC2.Label {
                    text: store.aiVerdict
                    wrapMode: Text.Wrap
                    opacity: 0.7
                    Layout.fillWidth: true
                }
            }
            QQC2.Button {
                text: "Check What My Computer Can Run…"
                icon.name: "cpu"
                onClicked: store.runAiCheck()
            }
        }

        Repeater {
            model: store.aiSections
            delegate: ColumnLayout {
                id: section
                required property var modelData
                Layout.fillWidth: true
                Layout.leftMargin: Kirigami.Units.largeSpacing
                Layout.rightMargin: Kirigami.Units.largeSpacing
                spacing: Kirigami.Units.smallSpacing

                Kirigami.Heading { level: 3; text: section.modelData.title }
                QQC2.Label {
                    text: section.modelData.intro
                    wrapMode: Text.Wrap
                    opacity: 0.7
                    Layout.fillWidth: true
                }
                Kirigami.Card {
                    Layout.fillWidth: true
                    contentItem: ColumnLayout {
                        spacing: 0
                        Repeater {
                            model: section.modelData.items
                            delegate: PackageRow { Layout.fillWidth: true }
                        }
                    }
                }

                // Newest now, with Express (ADR 0061).
                ColumnLayout {
                    visible: section.modelData.newest !== null
                    Layout.fillWidth: true
                    Layout.topMargin: Kirigami.Units.smallSpacing
                    spacing: Kirigami.Units.smallSpacing
                    Kirigami.Heading { level: 4; text: "Newest now, with Express" }
                    QQC2.Label {
                        text: page.express.intro
                        wrapMode: Text.Wrap
                        opacity: 0.7
                        Layout.fillWidth: true
                    }
                    Kirigami.Card {
                        Layout.fillWidth: true
                        contentItem: ColumnLayout {
                            spacing: 0
                            Repeater {
                                model: section.modelData.newest
                                delegate: RowLayout {
                                    required property string title
                                    required property string spec
                                    required property string standing
                                    required property string tool
                                    required property bool inExpress
                                    Layout.fillWidth: true
                                    Layout.margins: Kirigami.Units.smallSpacing
                                    QQC2.Label { text: title }
                                    QQC2.Label { text: standing; opacity: 0.6; Layout.fillWidth: true }
                                    QQC2.Button {
                                        visible: inExpress
                                        text: "Remove"
                                        enabled: !page.express.busy
                                        onClicked: page.express.remove(tool)
                                    }
                                    QQC2.Button {
                                        visible: inExpress
                                        text: "Update"
                                        enabled: !page.express.busy
                                        onClicked: page.express.update(tool)
                                    }
                                    QQC2.Button {
                                        visible: !inExpress
                                        text: "Newest Now (Express)"
                                        enabled: !page.express.busy
                                        Accessible.name: "Add the newest " + title + " with Express"
                                        onClicked: page.express.add(spec)
                                    }
                                }
                            }
                        }
                    }
                    QQC2.Label {
                        visible: text !== ""
                        text: page.express.status
                        wrapMode: Text.Wrap
                        opacity: 0.7
                        Layout.fillWidth: true
                    }
                }

                QQC2.Button {
                    visible: section.modelData.kind === "local-runner" && store.hasLocalAi
                    text: "More Engines in Local AI…"
                    flat: true
                    onClicked: store.showPage("cat-local-ai")
                }
            }
        }
        Item { Layout.preferredHeight: Kirigami.Units.largeSpacing }
    }
}
