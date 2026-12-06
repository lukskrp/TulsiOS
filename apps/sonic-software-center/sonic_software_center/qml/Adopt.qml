// "Install the TulsiOS Way" (tulsi-adopt), step by step: as the GTK wizard.py, with
// its steps, side paths and Alt keys. The flow is wizard.py's; this is its look.
// Alt keys and Enter are handled for the whole window by wizard.KeyFilter, so
// Kirigami's automatic mnemonics are off here.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

QQC2.ApplicationWindow {
    id: window
    title: "Install the TulsiOS Way"
    width: Kirigami.Units.gridUnit * 38
    height: Kirigami.Units.gridUnit * 28
    minimumWidth: Kirigami.Units.gridUnit * 28
    minimumHeight: Kirigami.Units.gridUnit * 20
    visible: true
    onClosing: wizard.stop()

    readonly property var page: wizard.page

    component WizardButton: QQC2.Button {
        Kirigami.MnemonicData.enabled: false
        Keys.onReturnPressed: clicked()
        Keys.onEnterPressed: clicked()
    }
    component Para: QQC2.Label {
        wrapMode: Text.Wrap
        Layout.fillWidth: true
        visible: text !== ""
    }
    component Dim: Para {
        opacity: 0.7
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Kirigami.Units.gridUnit
        spacing: Kirigami.Units.largeSpacing

        // The steps: done ones dimmed, the current one bold.
        Flow {
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing
            Repeater {
                model: wizard.stepTitles
                QQC2.Label {
                    text: (index + 1) + " " + modelData + (index < wizard.stepTitles.length - 1 ? "  ›" : "")
                    font.bold: index === wizard.stepIndex
                    opacity: index === wizard.stepIndex ? 1 : index < wizard.stepIndex ? 0.55 : 0.75
                }
            }
        }
        Kirigami.Separator { Layout.fillWidth: true }

        QQC2.ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            Loader {
                id: stepLoader
                width: scroll.availableWidth
                sourceComponent: ({ about: about, match: match, how: how, details: details,
                                    build: build, install: install })[wizard.step] || null
            }
        }

        RowLayout {
            Layout.fillWidth: true
            WizardButton {
                text: wizard.closeText
                icon.name: wizard.closeText === "Close" ? "window-close" : "dialog-cancel"
                onClicked: wizard.close()
            }
            // A foreign program or AppImage: run it once anyway (ADR 0049), on every step.
            WizardButton {
                visible: wizard.runAnywayVisible
                text: "Run Anyway"
                icon.name: "system-run"
                QQC2.ToolTip.text: wizard.runAnywayWarning
                QQC2.ToolTip.visible: hovered
                QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
                onClicked: wizard.runAnyway()
            }
            QQC2.CheckBox {
                visible: wizard.alwaysVisible
                text: "Always run them this way"
                checked: wizard.always
                Kirigami.MnemonicData.enabled: false
                QQC2.ToolTip.text: wizard.alwaysTip
                QQC2.ToolTip.visible: hovered
                QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
                onClicked: wizard.setAlways(checked)
            }
            Item { Layout.fillWidth: true }
            WizardButton {
                visible: wizard.backVisible
                text: "Back"
                icon.name: "go-previous"
                onClicked: wizard.back()
            }
            WizardButton {
                id: nextButton
                visible: wizard.nextVisible
                enabled: wizard.nextEnabled
                text: wizard.nextText
                highlighted: true
                icon.name: "go-next"
                onClicked: wizard.next()
            }
        }
    }

    Connections {
        target: wizard
        function onFocusNext() {
            if (nextButton.visible && nextButton.enabled)
                nextButton.forceActiveFocus()
        }
        function onCloseRequested() { window.close() }
    }

    // ------------------------------------------------------------ 1 What it is
    Component {
        id: about
        ColumnLayout {
            spacing: Kirigami.Units.largeSpacing
            Kirigami.Heading { level: 2; text: window.page.title || ""; wrapMode: Text.Wrap; Layout.fillWidth: true }
            Para { text: window.page.text || "" }
            // A download or a command: what it is.
            Repeater {
                model: window.page.windows ? [] : (window.page.rows || [])
                RowLayout {
                    Layout.fillWidth: true
                    QQC2.Label {
                        text: modelData.key || ""
                        opacity: 0.7
                        Layout.preferredWidth: Kirigami.Units.gridUnit * 8
                        Layout.alignment: Qt.AlignTop
                    }
                    QQC2.Label { text: modelData.value || ""; wrapMode: Text.Wrap; Layout.fillWidth: true }
                }
            }
            Dim { text: !window.page.windows && wizard.runAnywayVisible ? wizard.runAnywayWarning : "" }
            // A Windows program (ADR 0034): Bottles, or Windows Box (ADR 0060).
            Para {
                text: window.page.windows && window.page.missing
                      ? "Bottles isn't installed yet. Install it, then open this file again." : ""
            }
            Dim { text: window.page.windows ? window.page.warning : "" }
            WizardButton {
                id: bottles
                visible: !!window.page.windows
                text: window.page.button || ""
                highlighted: true
                icon.name: "wine"
                Layout.alignment: Qt.AlignRight
                onClicked: wizard.windowsGo("bottles")
                Component.onCompleted: if (visible) forceActiveFocus()
            }
            Dim { text: window.page.windows ? window.page.boxText : "" }
            WizardButton {
                visible: !!window.page.windows && !!window.page.box
                text: "Run in Windows Box"
                Layout.alignment: Qt.AlignRight
                onClicked: wizard.windowsGo("box")
            }
        }
    }

    // ------------------------------------------------------------- 2 In TulsiOS
    Component {
        id: match
        ColumnLayout {
            spacing: Kirigami.Units.largeSpacing
            RowLayout {
                visible: !!window.page.looking
                QQC2.BusyIndicator { running: parent.visible }
                QQC2.Label { text: window.page.heading || "" }
            }
            Kirigami.Heading {
                visible: !window.page.looking && text !== ""
                level: 2
                text: window.page.heading || ""
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Para { text: window.page.looking ? "" : (window.page.text || "") }
            Repeater {
                id: rows
                model: window.page.rows || []
                RowLayout {
                    Layout.fillWidth: true
                    spacing: Kirigami.Units.largeSpacing
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0
                        QQC2.Label { text: modelData.title || ""; font.bold: true; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        Para { text: modelData.description || ""; font: Kirigami.Theme.smallFont }
                        Para { text: modelData.reason || ""; font.italic: true; font.pointSize: Kirigami.Theme.smallFont.pointSize; opacity: 0.8 }
                    }
                    WizardButton {
                        text: modelData.button || ""
                        enabled: !!modelData.enabled
                        highlighted: !!modelData.enabled && index === (window.page.rows || []).findIndex(r => r.enabled)
                        Layout.alignment: Qt.AlignVCenter
                        onClicked: wizard.installMatch(index)
                    }
                }
            }
        }
    }

    // ------------------------------------------------------- 3 How to package it
    Component {
        id: how
        ColumnLayout {
            spacing: Kirigami.Units.smallSpacing
            Kirigami.Heading { level: 2; text: window.page.heading || ""; Layout.fillWidth: true; wrapMode: Text.Wrap }
            Repeater {
                model: window.page.options || []
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.topMargin: Kirigami.Units.smallSpacing
                    spacing: 0
                    QQC2.RadioButton {
                        text: modelData.label || ""
                        enabled: !!modelData.usable
                        autoExclusive: false
                        checked: wizard.choice === modelData.choice
                        Kirigami.MnemonicData.enabled: false
                        onClicked: wizard.setChoice(modelData.choice)
                    }
                    Dim { text: modelData.note || ""; Layout.leftMargin: Kirigami.Units.gridUnit * 1.5 }
                }
            }
            QQC2.TextField {
                visible: !!window.page.showUrl
                text: wizard.url
                placeholderText: "Download page or file URL, for the Assistant (optional)"
                Layout.fillWidth: true
                Layout.topMargin: Kirigami.Units.largeSpacing
                onTextEdited: wizard.setUrl(text)
            }
            QQC2.CheckBox {
                visible: !!window.page.showRemember
                text: window.page.rememberText || ""
                checked: wizard.remember
                Kirigami.MnemonicData.enabled: false
                onClicked: wizard.setRemember(checked)
            }
        }
    }

    // ---------------------------------------------------------------- 4 Details
    Component {
        id: details
        ColumnLayout {
            spacing: Kirigami.Units.largeSpacing
            Kirigami.Heading { level: 2; text: window.page.heading || "" }
            Para { text: window.page.intro || "" }
            GridLayout {
                columns: 2
                columnSpacing: Kirigami.Units.largeSpacing
                Layout.fillWidth: true
                QQC2.Label { text: "Name"; Layout.alignment: Qt.AlignRight }
                QQC2.TextField {
                    id: nameField
                    text: wizard.form.name || ""
                    Layout.fillWidth: true
                    onTextEdited: wizard.setAnswer("name", text)
                    Component.onCompleted: forceActiveFocus()
                }
                QQC2.Label { text: "Version"; Layout.alignment: Qt.AlignRight }
                QQC2.TextField {
                    text: wizard.form.version || ""
                    Layout.fillWidth: true
                    onTextEdited: wizard.setAnswer("version", text)
                }
                QQC2.Label {
                    visible: (window.page.programs || []).length > 0
                    text: "Main program"
                    Layout.alignment: Qt.AlignRight
                }
                QQC2.ComboBox {
                    visible: (window.page.programs || []).length > 0
                    model: window.page.programs || []
                    currentIndex: Math.max(0, (window.page.programs || []).indexOf(wizard.form.program))
                    Layout.fillWidth: true
                    onActivated: wizard.setAnswer("program", currentText)
                }
                QQC2.Label { text: "Licence"; Layout.alignment: Qt.AlignRight | Qt.AlignTop; Layout.topMargin: Kirigami.Units.smallSpacing }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    QQC2.RadioButton {
                        text: "Free software (open source)"
                        autoExclusive: false
                        checked: wizard.form.license === "free"
                        Kirigami.MnemonicData.enabled: false
                        onClicked: wizard.setAnswer("license", "free")
                    }
                    QQC2.RadioButton {
                        text: "Proprietary: I accept its licence"
                        autoExclusive: false
                        checked: wizard.form.license === "unfree"
                        Kirigami.MnemonicData.enabled: false
                        onClicked: wizard.setAnswer("license", "unfree")
                    }
                    Dim { text: window.page.licenseText || "" }
                }
                Item { width: 1; height: 1 }
                QQC2.CheckBox {
                    text: "Add it to the applications menu"
                    checked: !!wizard.form.menu
                    Kirigami.MnemonicData.enabled: false
                    onClicked: wizard.setAnswer("menu", checked)
                }
                Item { width: 1; height: 1 }
                QQC2.CheckBox {
                    text: window.page.keepText || ""
                    checked: !!wizard.form.keep
                    Kirigami.MnemonicData.enabled: false
                    Layout.fillWidth: true
                    QQC2.ToolTip.text: window.page.keepTip || ""
                    QQC2.ToolTip.visible: hovered
                    QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
                    onClicked: wizard.setAnswer("keep", checked)
                }
            }
        }
    }

    // ---------------------------------------------------------- 5 Build and try
    Component {
        id: build
        ColumnLayout {
            spacing: Kirigami.Units.largeSpacing
            id: buildPage
            readonly property int maxLines: 2000
            property int lines: 0
            RowLayout {
                Layout.fillWidth: true
                QQC2.BusyIndicator {
                    running: wizard.building
                    Layout.preferredWidth: Kirigami.Units.iconSizes.medium
                    Layout.preferredHeight: Kirigami.Units.iconSizes.medium
                }
                Para { text: wizard.buildStatus }
            }
            QQC2.TextArea {
                id: buildLog
                readOnly: true
                wrapMode: TextEdit.WrapAnywhere
                font.family: "monospace"
                Layout.fillWidth: true
                Layout.preferredHeight: Kirigami.Units.gridUnit * 13
            }
            Connections {
                target: wizard
                function onLogLine(line) {
                    buildLog.append(line)
                    buildPage.lines += 1
                    if (buildPage.lines > buildPage.maxLines + 500) {
                        let cut = 0
                        for (let i = 0; i < buildPage.lines - buildPage.maxLines; i++)
                            cut = buildLog.text.indexOf("\n", cut) + 1
                        buildLog.remove(0, cut)
                        buildPage.lines = buildPage.maxLines
                    }
                    buildLog.cursorPosition = buildLog.length
                }
            }
        }
    }

    // ---------------------------------------------------------------- 6 Install
    Component {
        id: install
        ColumnLayout {
            spacing: Kirigami.Units.largeSpacing
            Kirigami.Heading { level: 2; text: window.page.heading || ""; wrapMode: Text.Wrap; Layout.fillWidth: true }
            Para { text: window.page.text || "" }
            QQC2.Button {
                id: showCode
                visible: !!window.page.code
                text: window.page.codeTitle || ""
                checkable: true
                flat: true
                icon.name: checked ? "arrow-down" : "arrow-right"
                Kirigami.MnemonicData.enabled: false
            }
            QQC2.TextArea {
                visible: showCode.visible && showCode.checked
                text: window.page.code || ""
                readOnly: true
                font.family: "monospace"
                wrapMode: TextEdit.WrapAnywhere
                Layout.fillWidth: true
                Layout.preferredHeight: Kirigami.Units.gridUnit * 10
            }
            Dim { text: window.page.edit ? window.page.editText : "" }
            WizardButton {
                visible: !!window.page.edit
                text: "Edit It Yourself"
                icon.name: "document-edit"
                onClicked: wizard.editYourself()
            }
            Dim { text: window.page.assistantText || "" }
        }
    }

    // The home system's (ADR 0064): questions, messages, the PKGBUILD review and the
    // install's progress, as in the Software Center.
    AskDialog {
        id: ask
        onAnswer: (yes) => wizard.questions.answer(yes)
    }
    TellDialog { id: tell }
    ReviewDialog {
        id: review
        onAnswer: (build) => wizard.pkgbuildReview.answer(build)
    }
    RunDialog { runner: wizard.runner }
    Connections {
        target: wizard.questions
        function onAskRequested(title, text, action) { ask.ask(title, text, action) }
        function onTellRequested(title, text, isError) { tell.tell(title, text, isError) }
    }
    Connections {
        target: wizard.pkgbuildReview
        function onRequested(summary, warning, builds) { review.ask(summary, warning, builds) }
    }
}
