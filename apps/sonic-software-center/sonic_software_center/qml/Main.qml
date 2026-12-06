// The Software Center on SonicDE (ADR 0066): the GTK window's sidebar and pages in
// Kirigami. `store` (store.py) does the work; this only shows it.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.ApplicationWindow {
    id: root
    title: windowTitle
    width: Kirigami.Units.gridUnit * 60
    height: Kirigami.Units.gridUnit * 40
    minimumWidth: Kirigami.Units.gridUnit * 36
    minimumHeight: Kirigami.Units.gridUnit * 24

    // The pages, in the stack's order; every category shares "category".
    readonly property var pageNames: ["featured", "category", "all", "search", "ai", "express",
                                      "home-system", "installed", "extensions", "updates", "history"]

    pageStack.globalToolBar.style: Kirigami.ApplicationHeaderStyle.ToolBar
    pageStack.initialPage: Kirigami.Page {
        id: mainPage
        title: store.pageTitle
        padding: 0
        actions: [
            Kirigami.Action {
                text: "Settings"
                icon.name: "configure"
                displayHint: Kirigami.DisplayHint.IconOnly
                onTriggered: {
                    store.refreshSettings()
                    settings.open()
                }
            }
        ]

        ColumnLayout {
            anchors.fill: parent
            spacing: 0

            Kirigami.InlineMessage {
                id: message
                Layout.fillWidth: true
                Layout.margins: Kirigami.Units.smallSpacing
                visible: store.messageShown
                text: store.messageText
                type: store.messageError ? Kirigami.MessageType.Error : Kirigami.MessageType.Information
                showCloseButton: true
                actions: [
                    Kirigami.Action {
                        text: "Undo"
                        icon.name: "edit-undo"
                        visible: store.messageUndo
                        onTriggered: {
                            store.closeMessage()
                            store.requestUndo()
                        }
                    }
                ]
                onVisibleChanged: if (!visible && store.messageShown) store.closeMessage()
                Connections {
                    target: store
                    function onMessageChanged() { message.visible = store.messageShown }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 0

                // The left column (ADR 0051): Featured, the categories and All Software,
                // a line, then Search and the pages that manage what you have.
                QQC2.ScrollView {
                    Layout.preferredWidth: Kirigami.Units.gridUnit * 12
                    Layout.fillHeight: true
                    ListView {
                        id: sidebar
                        model: store.pages
                        clip: true
                        delegate: ColumnLayout {
                            required property string name
                            required property string title
                            required property string iconName
                            required property bool lineBefore
                            width: ListView.view.width
                            spacing: 0
                            Kirigami.Separator {
                                visible: lineBefore
                                Layout.fillWidth: true
                                Layout.topMargin: Kirigami.Units.smallSpacing
                                Layout.bottomMargin: Kirigami.Units.smallSpacing
                            }
                            QQC2.ItemDelegate {
                                Layout.fillWidth: true
                                text: title
                                icon.name: iconName
                                highlighted: store.page === name
                                onClicked: store.showPage(name)
                            }
                        }
                    }
                }
                Kirigami.Separator { Layout.fillHeight: true }

                StackLayout {
                    id: stack
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    currentIndex: store.page.startsWith("cat-") ? 1 : Math.max(0, root.pageNames.indexOf(store.page))

                    FeaturedPage {}
                    CategoryPage {}
                    AllPage {}
                    SearchPage {
                        id: searchPage
                        onFileOrLinkRequested: fileOrLink.open()
                    }
                    AiPage {}
                    ExpressPage {}
                    HomePage {}
                    InstalledPage {}
                    ExtensionsPage {}
                    UpdatesPage {}
                    HistoryPage {}
                }
            }

            ProgressPanel { Layout.fillWidth: true }
        }
    }

    // The header's Settings: the person's own choices (ADR 0049), nothing system-wide.
    QQC2.Popup {
        id: settings
        x: root.width - width - Kirigami.Units.largeSpacing
        y: Kirigami.Units.gridUnit * 2
        width: Kirigami.Units.gridUnit * 24
        modal: false
        ColumnLayout {
            width: parent.width
            spacing: Kirigami.Units.smallSpacing
            RowLayout {
                Layout.fillWidth: true
                QQC2.Label {
                    text: store.automaticLabel
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                QQC2.Switch {
                    checked: store.automatic
                    enabled: store.automaticAvailable
                    onToggled: store.setAutomatic(checked)
                }
            }
            QQC2.Label {
                text: store.automaticExplanation
                wrapMode: Text.Wrap
                opacity: 0.7
                Layout.fillWidth: true
            }
            QQC2.Button {
                text: "Learn more"
                flat: true
                onClicked: store.openWiki("other-linux-programs")
            }
        }
    }

    ConfirmDialog {
        id: confirm
        onAnswer: (yes) => store.answerConfirm(yes)
    }
    LicenseDialog {
        id: license
        onAnswer: (accept) => store.answerLicense(accept)
    }
    ErrorDialog { id: error }
    FileOrLinkDialog { id: fileOrLink }
    // The home system's and Express's (ADR 0064, 0061): questions, messages, the
    // PKGBUILD review and long commands.
    AskDialog {
        id: ask
        onAnswer: (yes) => store.questions.answer(yes)
    }
    TellDialog { id: tell }
    ReviewDialog {
        id: review
        onAnswer: (build) => store.pkgbuildReview.answer(build)
    }
    RunDialog {}
    Connections {
        target: store.questions
        function onAskRequested(title, text, action) { ask.ask(title, text, action) }
        function onTellRequested(title, text, isError) { tell.tell(title, text, isError) }
    }
    Connections {
        target: store.pkgbuildReview
        function onRequested(summary, warning, builds) { review.ask(summary, warning, builds) }
    }

    Connections {
        target: store
        function onConfirmRequested(heading, changes, applyLabel) { confirm.ask(heading, changes, applyLabel) }
        function onLicenseRequested(title, name, url) { license.ask(title, name, url) }
        function onErrorRequested(heading, text, details) { error.show(heading, text, details) }
        function onRaiseRequested() {
            root.show()
            root.raise()
            root.requestActivate()
        }
        function onPageChanged() {
            if (store.page === "search")
                searchPage.field.forceActiveFocus()
        }
    }
}
