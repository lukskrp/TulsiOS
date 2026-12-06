// A message (maybe an error) with Close: the home system's and Express's messages
// (prompts.py), as the GTK version's message().
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.Dialog {
    id: dialog
    property string text: ""
    property bool error: false

    function tell(newTitle, newText, isError) {
        title = newTitle
        text = newText
        error = isError
        open()
    }

    popupType: QQC2.Popup.Window
    padding: Kirigami.Units.largeSpacing
    modal: true
    preferredWidth: Kirigami.Units.gridUnit * 30
    standardButtons: Kirigami.Dialog.Close

    RowLayout {
        spacing: Kirigami.Units.largeSpacing
        Kirigami.Icon {
            source: dialog.error ? "dialog-error" : "dialog-information"
            Layout.preferredWidth: Kirigami.Units.iconSizes.medium
            Layout.preferredHeight: Kirigami.Units.iconSizes.medium
            Layout.alignment: Qt.AlignTop
        }
        QQC2.ScrollView {
            Layout.fillWidth: true
            Layout.maximumHeight: Kirigami.Units.gridUnit * 20
            QQC2.Label {
                text: dialog.text
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
            }
        }
    }
}
