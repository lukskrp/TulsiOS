// "Look before building": each AUR PKGBUILD, before anything is built (ADR 0064), a
// tab each. Cancel is the default (Enter and Escape cancel). As home_ui.review_dialog.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.Dialog {
    id: dialog
    property string summary: ""
    property string warning: ""
    property var builds: []
    property bool answered: true
    signal answer(bool build)

    function ask(newSummary, newWarning, newBuilds) {
        summary = newSummary
        warning = newWarning
        builds = newBuilds
        tabs.currentIndex = 0
        answered = false
        open()
    }
    function decide(build) {
        if (!answered) {
            answered = true
            answer(build)
        }
        close()
    }

    title: "Look before building"
    popupType: QQC2.Popup.Window
    padding: Kirigami.Units.largeSpacing
    modal: true
    showCloseButton: false
    preferredWidth: Kirigami.Units.gridUnit * 40
    preferredHeight: Kirigami.Units.gridUnit * 32
    standardButtons: Kirigami.Dialog.NoButton
    footer: QQC2.DialogButtonBox {
        leftPadding: Kirigami.Units.largeSpacing
        rightPadding: Kirigami.Units.largeSpacing
        bottomPadding: Kirigami.Units.largeSpacing
        QQC2.Button {
            text: "Cancel"
            icon.name: "dialog-cancel"
            Kirigami.MnemonicData.enabled: false
            onClicked: dialog.decide(false)
        }
        QQC2.Button {
            text: "Build and Install"
            icon.name: "run-build"
            Kirigami.MnemonicData.enabled: false
            onClicked: dialog.decide(true)
        }
    }
    onClosed: {
        if (!answered) {
            answered = true
            answer(false)
        }
    }
    onOpened: keys.forceActiveFocus()

    ColumnLayout {
        spacing: Kirigami.Units.largeSpacing
        Kirigami.Heading {
            level: 4
            text: dialog.summary
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
        Kirigami.InlineMessage {
            visible: true
            type: Kirigami.MessageType.Warning
            text: dialog.warning
            Layout.fillWidth: true
        }
        QQC2.TabBar {
            id: tabs
            Layout.fillWidth: true
            Repeater {
                model: dialog.builds
                QQC2.TabButton {
                    required property var modelData
                    text: modelData.label
                }
            }
        }
        StackLayout {
            currentIndex: tabs.currentIndex
            Layout.fillWidth: true
            Layout.fillHeight: true
            Repeater {
                model: dialog.builds
                ColumnLayout {
                    required property var modelData
                    QQC2.ScrollView {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        QQC2.TextArea {
                            text: modelData.pkgbuild
                            readOnly: true
                            wrapMode: TextEdit.NoWrap
                            font.family: "monospace"
                        }
                    }
                    QQC2.Label {
                        visible: modelData.also !== ""
                        text: modelData.also
                        elide: Text.ElideRight
                        opacity: 0.7
                        Layout.fillWidth: true
                    }
                }
            }
        }
        Item {
            id: keys
            focus: true
            Keys.onShortcutOverride: (event) => {
                event.accepted = event.key === Qt.Key_Return || event.key === Qt.Key_Enter
                    || event.key === Qt.Key_Escape
            }
            Keys.onPressed: (event) => {
                if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Escape) {
                    event.accepted = true
                    dialog.decide(false)
                }
            }
        }
    }
}
