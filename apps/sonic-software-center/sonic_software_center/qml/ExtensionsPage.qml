// Browser extensions, made declarative (nix/modules/browser-extensions.nix): listed
// with Remove, or added by a store page's link.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: page
    property string pageName: "extensions"
    spacing: Kirigami.Units.smallSpacing

    QQC2.Label {
        text: "Extensions you install from the Firefox Add-ons site or the Chrome Web Store are made "
              + "declarative automatically and listed here. Removing one uninstalls it from the browser."
        wrapMode: Text.Wrap
        opacity: 0.7
        Layout.fillWidth: true
        Layout.margins: Kirigami.Units.largeSpacing
    }
    RowLayout {
        Layout.fillWidth: true
        Layout.leftMargin: Kirigami.Units.largeSpacing
        Layout.rightMargin: Kirigami.Units.largeSpacing
        QQC2.TextField {
            id: link
            placeholderText: "Link to an extension on addons.mozilla.org or the Chrome Web Store"
            Layout.fillWidth: true
            onAccepted: add.clicked()
        }
        QQC2.Button {
            id: add
            text: "&Add by Link"
            enabled: link.text.trim() !== ""
            onClicked: {
                store.addExtensionLink(link.text)
                link.text = ""
            }
        }
    }
    Item {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Kirigami.PlaceholderMessage {
            anchors.centerIn: parent
            width: parent.width - Kirigami.Units.gridUnit * 4
            visible: store.extensionsModel.count === 0
            icon.name: "application-x-addon"
            text: "No declarative extensions yet"
            explanation: "Install an extension in your browser as usual; it appears here moments later."
        }
        QQC2.ScrollView {
            anchors.fill: parent
            visible: store.extensionsModel.count > 0
            ListView {
                model: store.extensionsModel
                clip: true
                delegate: QQC2.ItemDelegate {
                    required property string browser
                    required property string extId
                    required property string browserTitle
                    width: ListView.view.width
                    hoverEnabled: false
                    contentItem: RowLayout {
                        spacing: Kirigami.Units.largeSpacing
                        Kirigami.Icon {
                            source: browser
                            fallback: "application-x-addon"
                            Layout.preferredWidth: Kirigami.Units.iconSizes.medium
                            Layout.preferredHeight: Kirigami.Units.iconSizes.medium
                        }
                        ColumnLayout {
                            spacing: 2
                            Layout.fillWidth: true
                            Kirigami.Heading { level: 4; text: extId; elide: Text.ElideRight; Layout.fillWidth: true }
                            QQC2.Label { text: browserTitle; opacity: 0.7 }
                        }
                        QQC2.Button {
                            text: "Remove"
                            icon.name: "edit-delete-remove"
                            enabled: !store.busy
                            onClicked: store.removeExtension(browser, extId)
                        }
                    }
                }
            }
        }
    }
}
