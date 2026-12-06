// Search tulsid's package index; a Windows program's name shows its free equivalents
// first (ADR 0058). Downloads and links go to the "Install the TulsiOS Way" window.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: page
    property string pageName: "search"
    property alias field: field
    signal fileOrLinkRequested()
    spacing: Kirigami.Units.smallSpacing

    RowLayout {
        Layout.alignment: Qt.AlignHCenter
        Layout.margins: Kirigami.Units.largeSpacing
        spacing: Kirigami.Units.smallSpacing
        Kirigami.SearchField {
            id: field
            placeholderText: "Search for software to install"
            Layout.preferredWidth: Kirigami.Units.gridUnit * 26
            delaySearch: true
            onAccepted: store.search(text)
            Connections {
                target: store
                function onSearchChanged() {
                    if (field.text !== store.searchText)
                        field.text = store.searchText
                }
            }
        }
        QQC2.Button {
            text: "Install from a &File or Link…"
            icon.name: "document-open"
            onClicked: page.fileOrLinkRequested()
        }
    }

    Item {
        Layout.fillWidth: true
        Layout.fillHeight: true

        Kirigami.PlaceholderMessage {
            anchors.centerIn: parent
            width: parent.width - Kirigami.Units.gridUnit * 4
            visible: store.searchState === "hint"
            icon.name: "system-software-install"
            text: "Find software"
            explanation: "Type a name or what it does, e.g. “video player” or “gimp”."
        }
        QQC2.BusyIndicator {
            anchors.centerIn: parent
            running: store.searchState === "loading"
            visible: running
        }
        Kirigami.PlaceholderMessage {
            anchors.centerIn: parent
            width: parent.width - Kirigami.Units.gridUnit * 4
            visible: store.searchState === "empty"
            icon.name: "edit-find"
            text: "No results"
            explanation: store.searchEmptyText
        }
        ColumnLayout {
            anchors.fill: parent
            visible: store.searchState === "results"
            spacing: Kirigami.Units.smallSpacing
            QQC2.Label {
                visible: store.searchNote !== ""
                text: store.searchNote
                font.bold: true
                wrapMode: Text.Wrap
                Layout.fillWidth: true
                Layout.leftMargin: Kirigami.Units.largeSpacing
            }
            QQC2.ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                ListView {
                    id: results
                    model: store.searchModel
                    clip: true
                    delegate: PackageRow {}
                    // Arch Linux's and the AUR's matches, for the person alone (ADR 0064).
                    footer: ColumnLayout {
                        id: homeSection
                        readonly property var home: store.homeSystem
                        width: results.width
                        visible: home.resultsModel.count > 0
                        spacing: 0
                        RowLayout {
                            Layout.margins: Kirigami.Units.largeSpacing
                            Kirigami.Heading { level: 4; text: "Just for you, from Arch Linux and the AUR" }
                            QQC2.Label { text: "in your home system · " + homeSection.home.notChecked; opacity: 0.6 }
                        }
                        Repeater {
                            model: homeSection.home.resultsModel
                            delegate: QQC2.ItemDelegate {
                                required property string name
                                required property string version
                                required property string where
                                required property string about
                                required property bool installed
                                Layout.fillWidth: true
                                hoverEnabled: false
                                contentItem: RowLayout {
                                    ColumnLayout {
                                        spacing: 0
                                        Layout.fillWidth: true
                                        QQC2.Label { text: name + "  " + version; font.bold: true }
                                        QQC2.Label { text: about; wrapMode: Text.Wrap; Layout.fillWidth: true }
                                        QQC2.Label { text: "from " + where; opacity: 0.6 }
                                    }
                                    QQC2.Button {
                                        text: installed ? "In Your Home" : "Install in My Home"
                                        enabled: !installed
                                        Accessible.name: "Install " + name + " in your home system"
                                        onClicked: store.homeSystem.install(name)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
