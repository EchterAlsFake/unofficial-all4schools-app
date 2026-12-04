pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs as NativeDialogs
import QtQuick.Layouts

ApplicationWindow {
    id: window
    required property QtObject backend
    property int page: 0
    readonly property QtObject appearance: backend.appearance
    readonly property bool showingTimetable: backend.hasProvider && page === 0
    readonly property bool showingAbsences: backend.absencesAvailable && page === 3
    readonly property bool showingSchemaLab: backend.schemaLabAvailable && page === 4
    readonly property bool railLayout: width >= 760 && height >= 360
    readonly property bool twoColumnSettings: railLayout && width >= 1000
    readonly property int pageInset: railLayout ? 28 : 16
    property font systemFont: Application.font
    readonly property real systemTextScale: systemFont.pixelSize > 0
        ? systemFont.pixelSize / 12 : systemFont.pointSize / (Qt.platform.os === "ios" ? 17 : 9)
    readonly property real textScale: Math.max(appearance.largeText ? 2 : 1, systemTextScale)
    font.pixelSize: Math.round(12 * textScale)
    readonly property bool systemHighContrast: Application.styleHints.accessibility.contrastPreference === Qt.ContrastPreference.HighContrast
    readonly property bool systemReduceMotion: Application.styleHints.accessibility.motionPreference === Qt.MotionPreference.ReducedMotion
    readonly property bool reduceMotion: appearance.reduceMotion || systemReduceMotion
    readonly property bool compactNavigation: !railLayout
        && (width < 500 && textScale >= 1.4 || width < 410 && destinations.length > 3)
    readonly property string biometricTitle: backend.biometricMethod === "faceID" ? qsTr("Face ID")
        : backend.biometricMethod === "touchID" ? qsTr("Touch ID") : qsTr("Biometrisches Entsperren")
    readonly property string biometricAction: backend.biometricMethod === "faceID" ? qsTr("Mit Face ID entsperren")
        : backend.biometricMethod === "touchID" ? qsTr("Mit Touch ID entsperren") : qsTr("Biometrisch entsperren")
    readonly property string biometricSetupAction: backend.biometricMethod === "faceID" ? qsTr("Mit Face ID schützen")
        : backend.biometricMethod === "touchID" ? qsTr("Mit Touch ID schützen") : qsTr("Mit Biometrie schützen")
    readonly property var destinations: {
        const pages = [backend.hasProvider
            ? {page: 0, title: qsTr("Stundenplan"), icon: "calendar"}
            : {page: 0, title: qsTr("Schulkonto"), icon: "account"}]
        if (backend.absencesAvailable)
            pages.push({page: 3, title: qsTr("Fehlzeiten"), icon: "absences"})
        if (backend.schemaLabAvailable)
            pages.push({page: 4, title: qsTr("Labor"), icon: "lab"})
        if (backend.demoMode)
            pages.push({page: 1, title: qsTr("Noten"), icon: "grades"})
        pages.push({page: 2, title: qsTr("Einstellungen"), icon: "settings"})
        return pages
    }

    Theme {
        id: theme
        dark: window.appearance.theme === "dark"
              || (window.appearance.theme === "system" && Application.styleHints.colorScheme === Qt.Dark)
        highContrast: window.appearance.highContrast || window.systemHighContrast
        accentChoice: window.appearance.accent
    }

    width: 412
    height: 780
    minimumWidth: 320
    visible: true
    title: qsTr("Planstunde")
    onClosing: function(event) {
        if (window.backend.hideForMonitoring())
            event.accepted = false
    }
    color: theme.paper
    palette.window: theme.paper
    palette.base: theme.card
    palette.windowText: theme.ink
    palette.text: theme.ink
    palette.button: theme.card
    palette.buttonText: theme.ink
    palette.highlight: theme.ink
    palette.highlightedText: theme.paper
    palette.mid: theme.line
    palette.dark: theme.line

    component AppButton: Button {
        id: button
        property bool active: false
        property bool quiet: false
        property bool primary: false
        property bool destructive: false
        readonly property bool filled: primary && enabled
        implicitHeight: Math.max(48, implicitContentHeight + 16)
        font.pixelSize: Math.round(14 * window.textScale)
        font.weight: active ? Font.Bold : Font.DemiBold
        contentItem: Text {
            text: button.text
            color: !button.enabled ? theme.muted : button.filled ? theme.accentInk
                 : button.destructive ? theme.cancelledInk : theme.ink
            font: button.font
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            wrapMode: Text.Wrap
        }
        background: Rectangle {
            radius: 8
            color: !button.enabled ? (button.primary ? theme.hover : "transparent")
                 : button.filled ? (button.down ? theme.accentPressed : button.hovered ? theme.accentHover : theme.accent)
                 : button.active ? theme.selection
                 : button.down || button.hovered ? theme.hover : button.quiet ? "transparent" : theme.card
            border.color: button.destructive ? theme.cancelledInk
                        : button.active || button.hovered ? theme.ink : theme.line
            border.width: !button.enabled || button.filled ? 0
                        : button.active ? (theme.highContrast ? 3 : 2)
                        : theme.highContrast ? 2 : button.quiet ? 0 : 1

            Rectangle {
                anchors.fill: parent
                anchors.margins: 4
                visible: button.visualFocus
                radius: 4
                color: "transparent"
                border.width: 2
                border.color: button.filled ? theme.accentInk : theme.ink
            }
        }
    }

    component Heading: Label {
        Accessible.role: Accessible.Heading
        color: theme.ink
        font.pixelSize: Math.round(23 * window.textScale)
        font.weight: Font.DemiBold
        wrapMode: Text.WordWrap
    }

    component Body: Label {
        color: theme.muted
        font.pixelSize: Math.round(14 * window.textScale)
        textFormat: Text.PlainText
        wrapMode: Text.WordWrap
    }

    component SchemaStatus: Body {
        id: schemaStatus
        required property string action
        Layout.fillWidth: true
        visible: schemaLab.lastAction === action && text.length > 0
        color: schemaLab.report.error ? theme.cancelledInk : theme.ink
        text: schemaLab.report.status
        onTextChanged: {
            if (window.showingSchemaLab && schemaLab.lastAction === action && schemaStatus.text.length > 0)
                Accessible.announce(schemaStatus.text, Accessible.Polite)
        }
    }

    component LoginField: TextField {
        id: field
        implicitHeight: Math.max(48, Math.round(48 * window.textScale))
        leftPadding: 12
        rightPadding: 12
        color: theme.ink
        placeholderTextColor: theme.muted
        font.pixelSize: Math.round(16 * window.textScale)
        selectByMouse: true
        Accessible.passwordEdit: echoMode === TextInput.Password
        background: Rectangle {
            radius: 10
            color: theme.paper
            border.color: field.activeFocus ? theme.ink : theme.line
            border.width: field.activeFocus ? 3 : theme.highContrast ? 2 : 1
        }
    }

    Connections {
        target: window.backend
        function onAccountChanged() {
            window.page = 0
            absencePage.period = "semester"
            absencePage.statusFilter = -1
            absenceFrom.clear()
            absenceUntil.clear()
            schemaLab.selection = ""
            schemaLab.showDeletion = false
            schemaLab.lastAction = "collect"
            schemaReceipt.clear()
        }
        function onSettingsTransferChanged() {
            if (window.backend.settingsImportReady && !window.backend.settingsTransferBusy && !settingsImportDialog.visible)
                settingsImportDialog.open()
        }
    }

    component ChoiceButton: AppButton {
        Layout.preferredWidth: 1
        Accessible.checkable: true
        Accessible.checked: active
    }

    component SubjectSwatch: Rectangle {
        required property string choice
        Layout.preferredWidth: 14
        Layout.preferredHeight: 14
        radius: 5
        color: theme.subjectColor(choice).ink
        border.color: theme.line
        border.width: choice ? 0 : 1
        Accessible.ignored: true
    }

    component DestinationButton: AppButton {
        id: destination
        required property var modelData
        objectName: modelData.page === 2 ? "settingsTab" : modelData.page === 0 ? "homeTab"
            : modelData.page === 3 ? "absencesTab" : modelData.page === 4 ? "schemaLabTab" : "gradesTab"
        Layout.fillWidth: true
        Layout.preferredWidth: window.compactNavigation && active ? 196 : 48
        Layout.minimumWidth: 48
        implicitHeight: Math.max(window.railLayout ? 48 : 56, implicitContentHeight + 10)
        horizontalPadding: window.railLayout ? 10 : 4
        font.pixelSize: Math.round((window.railLayout ? 14 : 12) * window.textScale)
        text: modelData.title
        quiet: true
        active: window.page === modelData.page
        Accessible.name: text
        Accessible.selectable: true
        Accessible.selected: active
        ToolTip.text: text
        ToolTip.visible: window.compactNavigation && !active && hovered
        onClicked: window.page = modelData.page
        contentItem: GridLayout {
            columns: window.railLayout ? 2 : 1
            columnSpacing: 10
            rowSpacing: 3
            Glyph {
                name: destination.modelData.icon
                ink: theme.ink
                Layout.alignment: Qt.AlignHCenter
            }
            Text {
                visible: !window.compactNavigation || destination.active
                Layout.fillWidth: true
                text: destination.text
                color: theme.ink
                font: destination.font
                horizontalAlignment: window.railLayout ? Text.AlignLeft : Text.AlignHCenter
                wrapMode: Text.Wrap
                Accessible.ignored: true
            }
        }
    }

    component IconButton: AppButton {
        id: iconButton
        required property string glyph
        quiet: true
        Layout.preferredWidth: 48
        contentItem: Item {
            implicitWidth: 20
            implicitHeight: 20
            Glyph { anchors.centerIn: parent; width: 20; height: 20; name: iconButton.glyph; ink: theme.ink }
        }
    }

    component SettingDivider: Rectangle {
        Layout.fillWidth: true
        implicitHeight: 1
        color: theme.divider
        Accessible.ignored: true
    }

    component SettingsGroup: ColumnLayout {
        id: group
        required property string title
        default property alias rows: groupRows.data
        Layout.fillWidth: true
        spacing: 8
        Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: group.title
            font.pixelSize: Math.round(16 * window.textScale)
            font.weight: Font.DemiBold
            color: theme.ink
            Accessible.role: Accessible.Heading
        }
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: groupRows.implicitHeight + 16
            radius: 12
            color: theme.card
            border.color: theme.divider
            ColumnLayout {
                id: groupRows
                anchors.fill: parent
                anchors.margins: 8
                spacing: 0
            }
        }
    }

    component SettingAction: AppButton {
        id: action
        property string trailingGlyph: ""
        property string status: ""
        Layout.fillWidth: true
        quiet: true
        Accessible.description: status
        contentItem: RowLayout {
            spacing: 8
            Label {
                Layout.fillWidth: true
                text: action.text
                color: !action.enabled ? theme.muted : action.destructive ? theme.cancelledInk : theme.ink
                font: action.font
                wrapMode: Text.WordWrap
                Accessible.ignored: true
            }
            Body {
                visible: action.status !== ""
                text: action.status
                Accessible.ignored: true
            }
            Glyph { visible: action.trailingGlyph !== ""; name: action.trailingGlyph; ink: theme.muted }
        }
    }

    component SchoolChoice: AppButton {
        id: choice
        required property string host
        Layout.fillWidth: true
        Accessible.description: host !== text ? host : ""
        contentItem: RowLayout {
            spacing: 10
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 3
                Label {
                    Layout.fillWidth: true
                    text: choice.text
                    color: choice.enabled ? theme.ink : theme.muted
                    font: choice.font
                    wrapMode: Text.Wrap
                    textFormat: Text.PlainText
                    Accessible.ignored: true
                }
                Body {
                    Layout.fillWidth: true
                    visible: choice.host !== choice.text
                    text: choice.host
                    wrapMode: Text.Wrap
                    textFormat: Text.PlainText
                    Accessible.ignored: true
                }
            }
            Glyph { name: "next"; ink: theme.muted }
        }
    }

    component AppScroll: ScrollView {
        id: viewport
        readonly property real widthBesideScrollBar: availableWidth
            - (effectiveScrollBarWidth > 0 ? effectiveScrollBarWidth + 4 : 0)
        clip: true
        contentWidth: availableWidth
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        ScrollBar.vertical.policy: window.reduceMotion ? ScrollBar.AlwaysOn : ScrollBar.AsNeeded
        ScrollBar.vertical.visible: contentHeight > availableHeight + 1

        function scrollToTop() {
            contentItem.cancelFlick()
            contentItem.contentY = contentItem.originY
        }

        function reveal(item) {
            const top = item.mapToItem(contentItem.contentItem, 0, 0).y
            if (top < contentItem.contentY)
                contentItem.contentY = top
            else if (top + item.height > contentItem.contentY + contentItem.height)
                contentItem.contentY = top + item.height - contentItem.height
        }

        Binding {
            target: viewport.contentItem
            property: "boundsBehavior"
            value: Flickable.StopAtBounds
            when: window.reduceMotion
        }
        Binding {
            target: viewport.contentItem
            property: "flickDeceleration"
            value: 100000
            when: window.reduceMotion
        }
    }

    component DemoError: RowLayout {
        visible: window.backend.demoError
        Layout.fillWidth: true
        Body { Layout.fillWidth: true; text: qsTr("Die Demo konnte nicht geladen werden.") }
        AppButton { quiet: true; text: qsTr("Erneut laden"); onClicked: window.backend.load() }
    }

    component PreferenceSwitch: Switch {
        id: toggle
        spacing: 10
        font.pixelSize: Math.round(15 * window.textScale)
        leftPadding: 8
        rightPadding: 8
        implicitHeight: Math.max(48, contentItem.implicitHeight + 12)
        contentItem: Text {
            text: toggle.text
            color: theme.ink
            font: toggle.font
            rightPadding: toggle.indicator.width + toggle.spacing
            verticalAlignment: Text.AlignVCenter
            wrapMode: Text.WordWrap
            textFormat: Text.PlainText
        }
        indicator: Rectangle {
            x: toggle.width - width - toggle.rightPadding
            y: (toggle.height - height) / 2
            width: 42
            height: 24
            radius: 12
            color: toggle.checked ? theme.ink : theme.card
            border.color: toggle.checked ? theme.ink : theme.line
            border.width: theme.highContrast ? 2 : 1
            Rectangle {
                x: toggle.checked ? parent.width - width - 3 : 3
                anchors.verticalCenter: parent.verticalCenter
                width: 16
                height: 16
                radius: 8
                color: toggle.checked ? theme.paper : theme.muted
            }
        }
        background: Rectangle {
            color: toggle.hovered ? theme.hover : "transparent"
            radius: 10
            border.width: toggle.visualFocus ? 3 : 0
            border.color: theme.ink
        }
    }

    ActivityEdge {
        id: activityEdge
        objectName: "activityEdge"
        readonly property bool canRender: Qt.platform.os !== "android" || Application.state === Qt.ApplicationActive
        parent: Overlay.overlay
        anchors.fill: parent
        z: 100
        active: canRender && window.backend.networkActive
        outline: window.backend.display.outline
        accentColor: theme.ink
        highContrast: theme.highContrast
        reducedMotion: window.reduceMotion
        animationAllowed: canRender && window.visibility !== Window.Minimized && window.visibility !== Window.Hidden
        onShowingChanged: {
            if (showing)
                toolbar.Accessible.announce(qsTr("Netzwerk aktiv"), Accessible.Polite)
        }
    }

    NativeDialogs.FileDialog {
        id: settingsExportPicker
        objectName: "settingsExportPicker"
        title: qsTr("Einstellungen exportieren")
        fileMode: NativeDialogs.FileDialog.SaveFile
        nameFilters: [qsTr("JSON-Dateien (*.json)")]
        // Keep the exact document URL granted by mobile file pickers.
        defaultSuffix: Qt.platform.os === "android" || Qt.platform.os === "ios" ? "" : "json"
        onAccepted: window.backend.exportSettings(selectedFile)
    }

    NativeDialogs.FileDialog {
        id: settingsImportPicker
        objectName: "settingsImportPicker"
        title: qsTr("Einstellungen importieren")
        fileMode: NativeDialogs.FileDialog.OpenFile
        nameFilters: Qt.platform.os === "android" || Qt.platform.os === "ios"
            ? [] : [qsTr("JSON-Dateien (*.json)"), qsTr("Alle Dateien (*)")]
        onAccepted: window.backend.readSettingsImport(selectedFile)
    }

    Dialog {
        id: settingsImportDialog
        objectName: "settingsImportDialog"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(parent.width - 32, 420)
        height: Math.min(parent.height - 24, 264 * window.textScale)
        modal: true
        closePolicy: Popup.CloseOnEscape
        padding: 16
        title: qsTr("Einstellungen übernehmen?")

        background: Rectangle {
            radius: 14
            color: theme.card
            border.color: theme.line
        }
        header: Heading {
            text: settingsImportDialog.title
            font.pixelSize: Math.round(18 * window.textScale)
            padding: 16
            bottomPadding: 0
        }
        contentItem: AppScroll {
            implicitHeight: settingsImportDialogMessage.implicitHeight
            Body {
                id: settingsImportDialogMessage
                width: settingsImportDialog.availableWidth - 16
                text: qsTr("Diese Datei ersetzt Sprache, Darstellung, Barrierefreiheit und Fachfarben auf diesem Gerät.")
            }
        }
        footer: Item {
            implicitHeight: settingsImportActions.implicitHeight + 16
            RowLayout {
                id: settingsImportActions
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.leftMargin: 16
                anchors.rightMargin: 16
                spacing: 8
                AppButton {
                    id: cancelSettingsImport
                    objectName: "cancelSettingsImport"
                    Layout.fillWidth: true
                    text: qsTr("Abbrechen")
                    onClicked: settingsImportDialog.reject()
                }
                AppButton {
                    objectName: "confirmSettingsImport"
                    Layout.fillWidth: true
                    primary: true
                    text: qsTr("Übernehmen")
                    onClicked: settingsImportDialog.accept()
                }
            }
        }
        onOpened: cancelSettingsImport.forceActiveFocus()
        onAccepted: window.backend.applySettingsImport()
        onClosed: {
            if (window.backend.settingsImportReady)
                window.backend.discardSettingsImport()
            if (importSettingsAction.visible)
                importSettingsAction.forceActiveFocus()
        }
    }

    Dialog {
        id: subjectColorsDialog
        objectName: "subjectColorsDialog"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(parent.width - 32, 420)
        height: Math.min(implicitHeight, parent.height - 24)
        modal: true
        padding: 16
        closePolicy: Popup.CloseOnEscape

        property string subject: ""
        readonly property var options: window.backend.subjectOptions
        readonly property var selection: options.find(option => option.subject === subject)
        title: selection ? qsTr("Farbe für %1").arg(selection.name) : qsTr("Fachfarben")

        function focusChoice(choice, viewport) {
            choice.forceActiveFocus()
            focusReveal.choice = choice
            focusReveal.viewport = viewport
            focusReveal.restart()
        }

        Timer {
            id: focusReveal
            interval: 16 // Let the dialog lay out the newly visible page before scrolling it.
            property Item choice
            property Item viewport
            onTriggered: {
                if (choice?.activeFocus)
                    viewport.reveal(choice)
            }
        }

        function showSubjects() {
            const index = options.findIndex(option => option.subject === subject)
            subject = ""
            const row = subjectRows.itemAt(index)
            if (row)
                focusChoice(row, subjectScroll)
            else
                subjectDialogAction.forceActiveFocus()
        }

        onOpened: {
            subjectScroll.scrollToTop()
            subjectDialogAction.forceActiveFocus()
        }
        onClosed: {
            subject = ""
            if (subjectColorsSetting.visible)
                subjectColorsSetting.forceActiveFocus()
        }
        Connections {
            target: window.backend
            function onAccountChanged() {
                if (!window.backend.hasProvider)
                    subjectColorsDialog.close()
            }
        }

        background: Rectangle {
            radius: 14
            color: theme.card
            border.color: theme.line
        }
        header: Heading {
            text: subjectColorsDialog.title
            textFormat: Text.PlainText
            font.pixelSize: Math.round(18 * window.textScale)
            padding: 16
            bottomPadding: 0
        }
        contentItem: Item {
            implicitHeight: subjectColorsDialog.selection ? paletteOptions.implicitHeight : subjectOptions.implicitHeight

            AppScroll {
                id: subjectScroll
                anchors.fill: parent
                visible: !subjectColorsDialog.selection
                ColumnLayout {
                    id: subjectOptions
                    width: subjectScroll.widthBesideScrollBar
                    spacing: 6
                    Body {
                        Layout.fillWidth: true
                        visible: subjectColorsDialog.options.length === 0
                        text: window.backend.timetableBusy ? qsTr("Stundenplan wird geladen …")
                            : qsTr("Wähle im Stundenplan eine Woche mit Unterricht.")
                    }
                    Repeater {
                        id: subjectRows
                        model: subjectColorsDialog.options
                        delegate: AppButton {
                            id: subjectOption
                            required property var modelData
                            objectName: "subjectColor-" + modelData.subject
                            Layout.fillWidth: true
                            text: modelData.name
                            Accessible.description: theme.subjectColor(modelData.color).title
                            onActiveFocusChanged: {
                                if (activeFocus)
                                    subjectScroll.reveal(subjectOption)
                            }
                            onClicked: {
                                subjectColorsDialog.subject = modelData.subject
                                paletteScroll.scrollToTop()
                                const index = theme.subjectColors.findIndex(color => color.value === modelData.color)
                                subjectColorsDialog.focusChoice(colorChoices.itemAt(Math.max(0, index)), paletteScroll)
                            }
                            contentItem: RowLayout {
                                spacing: 10
                                SubjectSwatch { choice: subjectOption.modelData.color }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Label {
                                        Layout.fillWidth: true
                                        text: subjectOption.text
                                        textFormat: Text.PlainText
                                        wrapMode: Text.Wrap
                                        color: theme.ink
                                        font: subjectOption.font
                                        Accessible.ignored: true
                                    }
                                    Body {
                                        Layout.fillWidth: true
                                        text: theme.subjectColor(subjectOption.modelData.color).title
                                        Accessible.ignored: true
                                    }
                                }
                                Glyph { name: "next"; ink: theme.muted }
                            }
                        }
                    }
                }
            }

            AppScroll {
                id: paletteScroll
                anchors.fill: parent
                visible: !!subjectColorsDialog.selection
                GridLayout {
                    id: paletteOptions
                    width: paletteScroll.widthBesideScrollBar
                    columns: window.textScale >= 1.4 && width < 360 ? 1 : 2
                    columnSpacing: 8
                    rowSpacing: 8
                    Repeater {
                        id: colorChoices
                        model: theme.subjectColors.concat([theme.subjectColor("")])
                        delegate: ChoiceButton {
                            id: colorChoice
                            required property var modelData
                            objectName: "subjectSwatch-" + (modelData.value || "default")
                            Layout.fillWidth: true
                            Layout.columnSpan: modelData.value ? 1 : paletteOptions.columns
                            text: modelData.title
                            active: subjectColorsDialog.selection?.color === modelData.value
                            onActiveFocusChanged: {
                                if (activeFocus)
                                    paletteScroll.reveal(colorChoice)
                            }
                            onClicked: {
                                window.backend.setSubjectColor(subjectColorsDialog.subject, modelData.value)
                                subjectColorsDialog.showSubjects()
                            }
                            contentItem: RowLayout {
                                spacing: 8
                                SubjectSwatch { choice: colorChoice.modelData.value }
                                Label {
                                    Layout.fillWidth: true
                                    text: colorChoice.text
                                    color: theme.ink
                                    font: colorChoice.font
                                    wrapMode: Text.Wrap
                                    Accessible.ignored: true
                                }
                            }
                        }
                    }
                }
            }
        }
        footer: Item {
            implicitHeight: subjectDialogAction.implicitHeight + 16
            AppButton {
                id: subjectDialogAction
                anchors.right: parent.right
                anchors.rightMargin: 16
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 16
                width: Math.min(implicitWidth, parent.width - 32)
                text: subjectColorsDialog.selection ? qsTr("Zurück zu den Fächern") : qsTr("Fertig")
                onClicked: {
                    if (subjectColorsDialog.selection)
                        subjectColorsDialog.showSubjects()
                    else
                        subjectColorsDialog.close()
                }
            }
        }
    }

    Dialog {
        id: forgetDialog
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(parent.width - 32, 420)
        height: Math.min(parent.height - 24, 264 * window.textScale)
        modal: true
        padding: 16
        title: window.backend.savedSchoolName
               ? qsTr("Gespeicherten Zugang für %1 löschen?").arg(window.backend.savedSchoolName)
               : qsTr("Gespeicherten Zugang löschen?")
        background: Rectangle {
            radius: 14
            color: theme.card
            border.color: theme.line
        }
        header: Label {
            text: forgetDialog.title
            color: theme.ink
            font.pixelSize: Math.round(18 * window.textScale)
            font.weight: Font.DemiBold
            wrapMode: Text.Wrap
            padding: 16
            bottomPadding: 0
        }
        contentItem: AppScroll {
            implicitHeight: forgetDialogMessage.implicitHeight
            Body {
                id: forgetDialogMessage
                width: forgetDialog.availableWidth - 16
                text: qsTr("Beim nächsten Anmelden brauchst du wieder deinen Benutzernamen und dein Schulpasswort.")
            }
        }
        footer: Item {
            implicitHeight: dialogActions.implicitHeight + 16
            RowLayout {
                id: dialogActions
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.leftMargin: 16
                anchors.rightMargin: 16
                AppButton {
                    Layout.fillWidth: true
                    quiet: true
                    text: qsTr("Abbrechen")
                    onClicked: forgetDialog.reject()
                }
                AppButton {
                    Layout.fillWidth: true
                    destructive: true
                    text: qsTr("Löschen")
                    onClicked: forgetDialog.accept()
                }
            }
        }
        onAccepted: window.backend.forgetLogin()
    }

    Dialog {
        id: biometricDialog
        objectName: "biometricSetup"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(parent.width - 32, 420)
        height: Math.min(implicitHeight, parent.height - 24)
        modal: true
        padding: 16
        closePolicy: window.backend.biometricsBusy ? Popup.NoAutoClose : Popup.CloseOnEscape
        title: window.biometricTitle
        property bool submitted: false
        property bool managing: false

        function submit() {
            if (!biometricConfirm.enabled)
                return
            submitted = true
            if (managing) {
                window.backend.disableBiometrics()
                if (!window.backend.biometricsEnabled)
                    close()
            } else {
                window.backend.enableBiometrics(biometricSecret.text)
                biometricSecret.clear()
            }
        }

        onOpened: biometricScroll.scrollToTop()
        onClosed: {
            biometricSecret.clear()
            submitted = false
        }
        Connections {
            target: window.backend
            function onLoginChanged() {
                if (biometricDialog.submitted && !biometricDialog.managing && window.backend.biometricsEnabled)
                    biometricDialog.close()
            }
        }
        Connections {
            target: Qt.application
            function onStateChanged() {
                if (Qt.application.state === Qt.ApplicationSuspended)
                    biometricSecret.clear()
            }
        }

        background: Rectangle {
            radius: 14
            color: theme.card
            border.color: theme.line
        }
        header: Label {
            text: biometricDialog.title
            color: theme.ink
            font.pixelSize: Math.round(18 * window.textScale)
            font.weight: Font.DemiBold
            wrapMode: Text.Wrap
            padding: 16
            bottomPadding: 0
        }
        contentItem: AppScroll {
            id: biometricScroll
            implicitHeight: biometricFields.implicitHeight
            ColumnLayout {
                id: biometricFields
                width: biometricScroll.availableWidth
                spacing: 10
                Body {
                    Layout.fillWidth: true
                    text: biometricDialog.managing
                        ? qsTr("Du kannst deinen gespeicherten Zugang weiterhin mit der Tresor-PIN oder Passphrase entsperren.")
                        : qsTr("Bestätige deine Tresor-PIN oder Passphrase, um deinen Zugang künftig auch biometrisch zu entsperren.")
                }
                Label {
                    id: biometricLabel
                    Layout.fillWidth: true
                    visible: !biometricDialog.managing
                    text: qsTr("Tresor-PIN oder Passphrase")
                    wrapMode: Text.WordWrap
                    Accessible.labelFor: biometricSecret
                }
                LoginField {
                    id: biometricSecret
                    objectName: "biometricSecret"
                    Layout.fillWidth: true
                    visible: !biometricDialog.managing
                    enabled: !window.backend.biometricsBusy
                    maximumLength: 256
                    echoMode: TextInput.Password
                    inputMethodHints: Qt.ImhHiddenText | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
                    Accessible.name: biometricLabel.text
                    Accessible.description: biometricDialog.submitted ? window.backend.biometricMessage : ""
                    onAccepted: biometricDialog.submit()
                }
                Body {
                    Layout.fillWidth: true
                    visible: biometricDialog.submitted && text.length > 0
                    color: theme.cancelledInk
                    text: window.backend.biometricMessage
                }
                GridLayout {
                    Layout.fillWidth: true
                    columns: window.textScale >= 1.4 && width < 360 ? 1 : 2
                    columnSpacing: 8
                    rowSpacing: 8
                    AppButton {
                        Layout.fillWidth: true
                        quiet: true
                        enabled: !window.backend.biometricsBusy
                        text: qsTr("Abbrechen")
                        onClicked: biometricDialog.reject()
                    }
                    AppButton {
                        id: biometricConfirm
                        objectName: "biometricConfirm"
                        Layout.fillWidth: true
                        primary: !biometricDialog.managing
                        enabled: !window.backend.biometricsBusy
                                 && (biometricDialog.managing || biometricSecret.text.length > 0)
                        text: biometricDialog.managing ? qsTr("Deaktivieren")
                            : window.backend.biometricsBusy ? qsTr("Einrichtung läuft …") : qsTr("Aktivieren")
                        onClicked: biometricDialog.submit()
                    }
                }
            }
        }
    }

    header: ToolBar {
        id: toolbar
        topPadding: window.SafeArea.margins.top
        contentHeight: Math.max(56, contentItem.implicitHeight + 8)
        background: Rectangle {
            color: theme.paper
            Rectangle {
                anchors.bottom: parent.bottom
                width: parent.width
                height: 1
                color: theme.divider
            }
        }
        contentItem: GridLayout {
            columns: window.textScale >= 1.6 && window.width < 550 ? 1 : 2
            columnSpacing: 10
            rowSpacing: 0
            Label {
                Layout.leftMargin: 16
                Layout.fillWidth: true
                text: window.page === 2 ? qsTr("Einstellungen")
                      : window.page === 1 ? qsTr("Noten")
                      : window.showingSchemaLab ? qsTr("API-Labor")
                      : window.showingAbsences ? qsTr("Fehlzeiten")
                      : window.showingTimetable ? qsTr("Stundenplan") : qsTr("Planstunde")
                wrapMode: Text.Wrap
                color: theme.ink
                font.pixelSize: Math.round(20 * window.textScale)
                font.weight: Font.DemiBold
                Accessible.role: Accessible.Heading
            }
            Label {
                Layout.rightMargin: 16
                visible: window.backend.demoMode
                text: qsTr("Demo")
                color: theme.muted
                font.pixelSize: Math.round(13 * window.textScale)
                font.weight: Font.DemiBold
                Accessible.description: qsTr("Fiktive Daten")
            }
            AppButton {
                Layout.alignment: Qt.AlignRight
                Layout.rightMargin: 10
                visible: !window.backend.demoMode && (window.showingTimetable
                    || window.showingAbsences && absencePage.period !== "range")
                text: qsTr("Aktualisieren")
                quiet: true
                enabled: window.showingAbsences ? !window.backend.absencesBusy : !window.backend.timetableBusy
                onClicked: {
                    if (window.showingAbsences)
                        window.backend.loadAbsences()
                    else
                        window.backend.load()
                }
            }
        }
    }

    footer: ToolBar {
        id: navigation
        visible: !window.railLayout && !window.backend.offerSavedLogin
        leftPadding: 12
        rightPadding: 12
        topPadding: 4
        bottomPadding: 4 + window.SafeArea.margins.bottom
        background: Rectangle {
            color: theme.card
            Rectangle { width: parent.width; height: 1; color: theme.divider }
        }
        contentItem: RowLayout {
            spacing: 7
            Repeater {
                model: navigation.visible ? window.destinations : []
                delegate: DestinationButton {}
            }
        }
    }

    Rectangle {
        id: rail
        objectName: "navigationRail"
        visible: window.railLayout && !window.backend.offerSavedLogin
        width: visible ? 172 : 0
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        color: theme.card
        Rectangle {
            anchors.right: parent.right
            width: 1
            height: parent.height
            color: theme.divider
        }
        AppScroll {
            id: railScroll
            anchors.fill: parent
            anchors.margins: 8
            ColumnLayout {
                width: railScroll.widthBesideScrollBar
                spacing: 6
                Repeater {
                    model: rail.visible ? window.destinations : []
                    delegate: DestinationButton {
                        onActiveFocusChanged: if (activeFocus) railScroll.reveal(this)
                    }
                }
            }
        }
    }

    Item {
        id: workspace
        anchors.left: rail.right
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: parent.bottom

        GridLayout {
            id: agenda
            visible: window.showingTimetable
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.min(parent.width - 2 * window.pageInset, 1040)
            columns: window.railLayout ? 2 : 1
            columnSpacing: 24
            rowSpacing: 16
            anchors.topMargin: window.railLayout ? 24 : 8

            readonly property var selectedDay: window.backend.days.find(day => day.selected)
            readonly property int cancelledCount: window.backend.lessons.filter(lesson => lesson.cancelled).length
            readonly property int changedCount: window.backend.lessons.filter(lesson => lesson.changed).length

            ColumnLayout {
                objectName: "weekPane"
                Layout.row: 0
                Layout.column: 0
                Layout.fillWidth: !window.railLayout
                Layout.preferredWidth: window.railLayout ? 208 : 0
                Layout.fillHeight: window.railLayout
                Layout.alignment: Qt.AlignTop
                spacing: 4

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    IconButton {
                        glyph: "back"
                        Accessible.name: qsTr("Vorherige Woche")
                        onClicked: {
                            lessonScroll.scrollToTop()
                            window.backend.moveWeek(-1)
                        }
                    }
                    Label {
                        Layout.fillWidth: true
                        text: window.backend.weekLabel
                        color: theme.ink
                        horizontalAlignment: Text.AlignHCenter
                        font.pixelSize: Math.round(14 * window.textScale)
                        font.weight: Font.DemiBold
                        wrapMode: Text.WordWrap
                    }
                    IconButton {
                        glyph: "next"
                        Accessible.name: qsTr("Nächste Woche")
                        onClicked: {
                            lessonScroll.scrollToTop()
                            window.backend.moveWeek(1)
                        }
                    }
                }

                Flickable {
                    id: weekList
                    readonly property int dayWidth: Math.max(48, Math.round(38 * window.textScale))
                    Layout.fillWidth: true
                    Layout.fillHeight: window.railLayout
                    Layout.leftMargin: window.railLayout ? 0 : -window.pageInset
                    Layout.rightMargin: window.railLayout ? 0 : -window.pageInset
                    Layout.preferredHeight: window.railLayout ? weekDays.implicitHeight : weekDays.implicitHeight + 6
                    contentWidth: weekDays.width + (window.railLayout ? 0 : 12)
                    contentHeight: weekDays.height
                    flickableDirection: window.railLayout ? Flickable.VerticalFlick : Flickable.HorizontalFlick
                    boundsBehavior: Flickable.StopAtBounds
                    flickDeceleration: window.reduceMotion ? 100000 : 1500
                    clip: true
                    ScrollBar.horizontal: ScrollBar {
                        policy: !window.railLayout && weekList.contentWidth > weekList.width
                                ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
                    }
                    ScrollBar.vertical: ScrollBar { policy: window.railLayout ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff }

                    function revealSelection() {
                        const index = window.backend.days.findIndex(day => day.selected)
                        const selected = dayButtons.itemAt(index)
                        revealDay(selected)
                    }

                    function revealDay(selected) {
                        if (!selected)
                            return
                        if (window.railLayout) {
                            if (selected.y < contentY)
                                contentY = selected.y
                            else if (selected.y + selected.height > contentY + height)
                                contentY = selected.y + selected.height - height
                        } else {
                            const left = selected.x + weekDays.x
                            if (left < contentX)
                                contentX = left
                            else if (left + selected.width > contentX + width)
                                contentX = left + selected.width - width
                        }
                    }

                    onWidthChanged: Qt.callLater(revealSelection)
                    onHeightChanged: Qt.callLater(revealSelection)
                    Connections {
                        target: window.backend
                        function onTimetableChanged() { Qt.callLater(weekList.revealSelection) }
                    }

                    GridLayout {
                        id: weekDays
                        columns: window.railLayout ? 1 : 7
                        x: window.railLayout ? 0 : 6
                        width: window.railLayout ? weekList.width : Math.max(weekList.width - 12, 7 * weekList.dayWidth + 6 * 2)
                        columnSpacing: 2
                        rowSpacing: 4
                        Repeater {
                            id: dayButtons
                            model: window.backend.days
                            delegate: AppButton {
                                id: day
                                required property var modelData
                                required property int index
                                text: modelData.accessible
                                quiet: true
                                horizontalPadding: window.railLayout ? 12 : 2
                                Layout.fillWidth: true
                                Layout.minimumWidth: window.railLayout ? 48 : weekList.dayWidth
                                Layout.preferredWidth: Layout.minimumWidth
                                Layout.preferredHeight: Math.max(window.railLayout ? 48 : 52, implicitHeight)
                                active: modelData.selected
                                Accessible.name: modelData.accessible
                                Accessible.selectable: true
                                Accessible.selected: active
                                contentItem: GridLayout {
                                    columns: window.railLayout ? 2 : 1
                                    columnSpacing: 8
                                    rowSpacing: 2
                                    Label {
                                        Layout.fillWidth: true
                                        text: window.railLayout ? day.modelData.weekday : day.modelData.label
                                        color: theme.muted
                                        font.pixelSize: Math.round(13 * window.textScale)
                                        horizontalAlignment: window.railLayout ? Text.AlignLeft : Text.AlignHCenter
                                        Accessible.ignored: true
                                    }
                                    Label {
                                        Layout.fillWidth: !window.railLayout
                                        text: day.modelData.date
                                        color: theme.ink
                                        font.pixelSize: Math.round(16 * window.textScale)
                                        font.weight: day.active ? Font.Bold : Font.DemiBold
                                        horizontalAlignment: Text.AlignHCenter
                                        Accessible.ignored: true
                                    }
                                }
                                onClicked: {
                                    lessonScroll.scrollToTop()
                                    window.backend.chooseDay(index)
                                }
                                onActiveFocusChanged: {
                                    if (activeFocus)
                                        weekList.revealDay(day)
                                }
                            }
                        }
                    }
                }
            }

            ColumnLayout {
                objectName: "dayPane"
                Layout.row: window.railLayout ? 0 : 1
                Layout.column: window.railLayout ? 1 : 0
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 12

                AppScroll {
                    id: lessonScroll
                    objectName: "timetableScroll"
                    Layout.fillWidth: true
                    Layout.fillHeight: true

                    ColumnLayout {
                        width: lessonScroll.availableWidth
                        spacing: 8

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 4
                            Heading {
                                Layout.fillWidth: true
                                text: agenda.selectedDay ? agenda.selectedDay.title : ""
                            }
                            Flow {
                                Layout.fillWidth: true
                                visible: agenda.cancelledCount > 0 || agenda.changedCount > 0
                                spacing: 12
                                Body {
                                    visible: agenda.cancelledCount > 0
                                    text: qsTr("%1 abgesagt").arg(agenda.cancelledCount)
                                    color: theme.cancelledInk
                                    font.weight: Font.DemiBold
                                }
                                Body {
                                    visible: agenda.changedCount > 0
                                    text: qsTr("%1 geändert").arg(agenda.changedCount)
                                    color: theme.changedInk
                                    font.weight: Font.DemiBold
                                }
                            }
                        }

                        DemoError {}
                        Body {
                            visible: window.backend.timetableBusy
                            Layout.fillWidth: true
                            text: qsTr("Stundenplan wird geladen …")
                        }
                        Rectangle {
                            visible: window.backend.lessons.length === 0 && window.backend.timetableBusy
                            Layout.fillWidth: true
                            implicitHeight: loadingRows.implicitHeight + 24
                            radius: 10
                            color: theme.card
                            border.color: theme.divider
                            Accessible.ignored: true
                            ColumnLayout {
                                id: loadingRows
                                anchors.fill: parent
                                anchors.margins: 12
                                spacing: 14
                                Repeater {
                                    model: 3
                                    delegate: RowLayout {
                                        spacing: 12
                                        Rectangle { implicitWidth: 42; implicitHeight: 24; radius: 4; color: theme.hover }
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            spacing: 6
                                            Rectangle { implicitWidth: 116; implicitHeight: 9; radius: 4; color: theme.hover }
                                            Rectangle { implicitWidth: 76; implicitHeight: 8; radius: 4; color: theme.hover }
                                        }
                                    }
                                }
                            }
                        }
                        Rectangle {
                            id: agendaStatus
                            readonly property bool failed: window.backend.timetableError.length > 0
                            visible: !window.backend.timetableBusy && !window.backend.demoError
                                     && (failed || window.backend.lessons.length === 0)
                            Layout.fillWidth: true
                            implicitHeight: agendaMessage.implicitHeight + 32
                            radius: 10
                            color: theme.card
                            border.color: failed ? theme.cancelledInk : theme.divider
                            ColumnLayout {
                                id: agendaMessage
                                anchors.fill: parent
                                anchors.margins: 16
                                spacing: 6
                                Heading {
                                    Layout.fillWidth: true
                                    font.pixelSize: Math.round(17 * window.textScale)
                                    text: agendaStatus.failed ? qsTr("Stundenplan nicht verfügbar") : qsTr("Keine Stunden")
                                }
                                Body {
                                    Layout.fillWidth: true
                                    text: agendaStatus.failed ? window.backend.timetableError
                                          : qsTr("Für diesen Tag sind keine Stunden eingetragen.")
                                }
                                AppButton {
                                    visible: agendaStatus.failed
                                    text: qsTr("Erneut laden")
                                    onClicked: window.backend.load()
                                }
                            }
                        }

                        Rectangle {
                            visible: window.backend.lessons.length > 0
                            Layout.fillWidth: true
                            implicitHeight: lessonList.implicitHeight + 2
                            radius: 10
                            color: theme.card
                            border.color: theme.divider

                            ColumnLayout {
                                id: lessonList
                                anchors.fill: parent
                                anchors.margins: 1
                                spacing: 0

                                Repeater {
                                    model: window.backend.lessons
                                    delegate: Item {
                                        id: lesson
                                        required property var modelData
                                        required property int index
                                        readonly property string status: modelData.cancelled ? qsTr("Ausfall")
                                                                       : modelData.changed ? qsTr("Geändert") : ""
                                        readonly property color statusInk: modelData.cancelled ? theme.cancelledInk
                                                                             : theme.changedInk
                                        readonly property string location: [modelData.room, modelData.teacher]
                                                                           .filter(value => value).join("  ·  ")
                                        objectName: modelData.cancelled ? "cancelledLesson"
                                                   : modelData.changed ? "changedLesson" : "lesson"
                                        Layout.fillWidth: true
                                        implicitHeight: lessonRow.implicitHeight + 22
                                        Accessible.role: Accessible.Grouping
                                        Accessible.name: [
                                            status ? qsTr("%1, %2").arg(status).arg(modelData.subject) : modelData.subject,
                                            qsTr("%1 bis %2").arg(modelData.starts).arg(modelData.ends),
                                            location, modelData.note
                                        ].filter(value => value).join(". ")

                                        Rectangle {
                                            visible: lesson.index > 0
                                            anchors.top: parent.top
                                            anchors.left: parent.left
                                            anchors.right: parent.right
                                            anchors.leftMargin: 12
                                            anchors.rightMargin: 12
                                            height: 1
                                            color: theme.divider
                                        }

                                        Rectangle {
                                            visible: lesson.status.length > 0
                                            anchors.fill: parent
                                            anchors.margins: 3
                                            radius: 7
                                            color: lesson.modelData.cancelled ? theme.cancelledSurface : theme.changedSurface
                                            border.color: theme.highContrast ? lesson.statusInk : "transparent"
                                        }

                                        RowLayout {
                                            id: lessonRow
                                            anchors.fill: parent
                                            anchors.leftMargin: 12
                                            anchors.rightMargin: 12
                                            anchors.topMargin: 11
                                            anchors.bottomMargin: 11
                                            spacing: 10

                                            ColumnLayout {
                                                Layout.preferredWidth: Math.max(48, implicitWidth)
                                                Layout.minimumWidth: implicitWidth
                                                Layout.alignment: Qt.AlignTop
                                                spacing: 2
                                                Label {
                                                    Accessible.ignored: true
                                                    text: lesson.modelData.starts
                                                    color: theme.ink
                                                    font.pixelSize: Math.round(15 * window.textScale)
                                                    font.weight: Font.DemiBold
                                                }
                                                Body {
                                                    Accessible.ignored: true
                                                    text: lesson.modelData.ends
                                                    font.pixelSize: Math.round(13 * window.textScale)
                                                }
                                            }

                                            Rectangle {
                                                objectName: "lessonSubjectColor"
                                                Layout.preferredWidth: 4
                                                Layout.fillHeight: true
                                                radius: 2
                                                color: theme.subjectColor(lesson.modelData.color).ink
                                                Accessible.ignored: true
                                            }

                                            ColumnLayout {
                                                Layout.fillWidth: true
                                                spacing: 2

                                                GridLayout {
                                                    Layout.fillWidth: true
                                                    columns: window.textScale >= 1.4 && lessonRow.width < 400 ? 1 : 2
                                                    columnSpacing: 6
                                                    rowSpacing: 4
                                                    Label {
                                                        Accessible.ignored: true
                                                        Layout.fillWidth: true
                                                        text: lesson.modelData.subject
                                                        textFormat: Text.PlainText
                                                        color: theme.ink
                                                        font.pixelSize: Math.round(16 * window.textScale)
                                                        font.weight: Font.DemiBold
                                                        wrapMode: Text.Wrap
                                                    }
                                                    Label {
                                                        Accessible.ignored: true
                                                        Layout.alignment: Qt.AlignTop
                                                        visible: lesson.status.length > 0
                                                        text: lesson.status
                                                        color: lesson.statusInk
                                                        font.pixelSize: Math.round(12 * window.textScale)
                                                        font.weight: Font.DemiBold
                                                        leftPadding: 6
                                                        rightPadding: 6
                                                        topPadding: 3
                                                        bottomPadding: 3
                                                        background: Rectangle {
                                                            radius: 5
                                                            color: lesson.modelData.cancelled ? theme.cancelledSurface
                                                                   : theme.changedSurface
                                                            border.width: theme.highContrast ? 1 : 0
                                                            border.color: lesson.statusInk
                                                        }
                                                    }
                                                }

                                                Body {
                                                    Accessible.ignored: true
                                                    Layout.fillWidth: true
                                                    visible: text.length > 0
                                                    text: lesson.location
                                                }
                                                Body {
                                                    Accessible.ignored: true
                                                    Layout.fillWidth: true
                                                    visible: text.length > 0
                                                    text: lesson.modelData.note
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        Item { Layout.preferredHeight: 4 }
                    }
                }
            }
        }

        AppScroll {
            id: scroll
            anchors.fill: parent
            visible: !window.showingTimetable

            Connections {
                target: window
                function onPageChanged() { scroll.scrollToTop() }
            }

            ColumnLayout {
                id: pageColumn
                width: Math.min(scroll.availableWidth - 2 * window.pageInset,
                                window.twoColumnSettings && !window.showingSchemaLab ? 980 : 720)
                x: (scroll.availableWidth - width) / 2
                spacing: 12

                Item { Layout.preferredHeight: 5 }

                Rectangle {
                    id: signInCard
                    objectName: "signInCard"
                    property bool useSchoolPassword: false
                    property bool useVaultSecret: false
                    property string saveMethod: ""
                    property bool switchingSchool: false
                    readonly property bool choosingSchool: switchingSchool || !window.backend.schoolPortal
                    readonly property bool offering: window.backend.offerSavedLogin
                    readonly property bool choosing: offering && saveMethod === ""
                    readonly property bool saving: offering && !choosing
                    readonly property bool unlocking: !offering && window.backend.savedLogin && !useSchoolPassword
                    readonly property bool biometricFirst: unlocking && window.backend.biometricsEnabled
                                                           && !useVaultSecret && !window.backend.biometricFallback
                    readonly property bool connecting: !unlocking && !offering && window.backend.needsPortalConnection
                    readonly property bool enteringCredentials: !unlocking && !offering && !connecting
                    readonly property string secretStatus: saving ? window.backend.unlockSecretStatus(vaultPassphrase.text) : ""
                    readonly property bool secretValid: secretStatus === "pin" || secretStatus === "passphrase"
                    readonly property bool secretConfirmed: secretValid && vaultPassphrase.text === confirmPassphrase.text
                    visible: !window.backend.hasProvider && window.page === 0
                    Layout.alignment: Qt.AlignHCenter
                    Layout.fillWidth: true
                    Layout.maximumWidth: 444
                    Layout.topMargin: window.railLayout ? 48 : 16
                    implicitHeight: (choosingSchool ? schoolPicker.implicitHeight : signInForm.implicitHeight)
                                    + (window.railLayout ? 48 : 0)
                    radius: 12
                    color: window.railLayout ? theme.card : "transparent"
                    border.color: window.railLayout ? theme.divider : "transparent"

                    onVisibleChanged: {
                        if (!visible && username && password) {
                            username.clear()
                            password.clear()
                            clearUnlockFields()
                            useSchoolPassword = false
                            useVaultSecret = false
                            saveMethod = ""
                            switchingSchool = false
                        }
                    }

                    onUnlockingChanged: {
                        if (unlocking && username && password && vaultPassphrase && confirmPassphrase) {
                            username.clear()
                            password.clear()
                            clearUnlockFields()
                        }
                    }

                    onOfferingChanged: {
                        saveMethod = ""
                        if (offering) {
                            window.page = 0
                            scroll.scrollToTop()
                            Qt.inputMethod.hide()
                        } else {
                            clearUnlockFields()
                        }
                    }

                    function clearUnlockFields() {
                        vaultPassphrase.clear()
                        confirmPassphrase.clear()
                    }

                    function changeSaveMethod() {
                        clearUnlockFields()
                        saveMethod = ""
                        scroll.scrollToTop()
                        signInButton.forceActiveFocus()
                    }

                    function changeSchool() {
                        username.clear()
                        password.clear()
                        clearUnlockFields()
                        useSchoolPassword = false
                        useVaultSecret = false
                        schoolPicker.manual = false
                        switchingSchool = true
                        scroll.scrollToTop()
                    }

                    Shortcut {
                        sequence: "Escape"
                        enabled: signInCard.visible && signInCard.saving && !window.backend.loginBusy
                        onActivated: signInCard.changeSaveMethod()
                    }

                    function submit() {
                        if (choosingSchool || !signInButton.enabled)
                            return
                        if (connecting) {
                            window.backend.checkPortal()
                            return
                        }
                        if (choosing) {
                            saveMethod = window.backend.onboardingBiometrics ? "biometric" : "secret"
                            scroll.scrollToTop()
                            return
                        }
                        if (saving) {
                            Qt.inputMethod.hide()
                            window.backend.saveLogin(vaultPassphrase.text, saveMethod === "biometric")
                            return
                        }
                        if (unlocking) {
                            if (biometricFirst)
                                window.backend.unlockBiometrically()
                            else {
                                useVaultSecret = true
                                window.backend.unlockLogin(vaultPassphrase.text)
                            }
                        } else {
                            window.backend.signIn(username.text, password.text)
                            password.clear()
                        }
                        clearUnlockFields()
                    }

                    Connections {
                        target: Qt.application
                        function onStateChanged() {
                            if (Qt.application.state === Qt.ApplicationSuspended) {
                                password.clear()
                                signInCard.clearUnlockFields()
                                signInCard.saveMethod = ""
                            }
                        }
                    }

                    ColumnLayout {
                        id: schoolPicker
                        objectName: "schoolPicker"
                        property bool manual: false
                        readonly property string query: schoolSearch.text.trim().toLowerCase()
                        readonly property var matches: manual ? [] : window.backend.schoolOptions.filter(
                            school => school.search.includes(query))
                        readonly property string preview: window.backend.schoolUrlPreview(schoolUrl.text)
                        visible: signInCard.choosingSchool
                        anchors.fill: parent
                        anchors.margins: window.railLayout ? 24 : 0
                        spacing: 10

                        function select(value) {
                            if (!window.backend.selectSchool(value))
                                return
                            Qt.inputMethod.hide()
                            schoolSearch.clear()
                            schoolUrl.clear()
                            manual = false
                            signInCard.switchingSchool = false
                            scroll.scrollToTop()
                        }

                        AppButton {
                            visible: schoolPicker.manual || !!window.backend.schoolPortal
                            quiet: true
                            text: schoolPicker.manual ? qsTr("Zur Schulliste") : qsTr("Zurück zur Anmeldung")
                            onClicked: {
                                Qt.inputMethod.hide()
                                if (schoolPicker.manual)
                                    schoolPicker.manual = false
                                else
                                    signInCard.switchingSchool = false
                                scroll.scrollToTop()
                            }
                        }
                        Heading {
                            Layout.fillWidth: true
                            text: schoolPicker.manual ? qsTr("Schulportal eingeben") : qsTr("Schule auswählen")
                        }
                        LoginField {
                            id: schoolSearch
                            objectName: "schoolSearch"
                            Layout.fillWidth: true
                            visible: !schoolPicker.manual
                            placeholderText: qsTr("Schule suchen")
                            Accessible.name: placeholderText
                            maximumLength: 160
                        }
                        AppButton {
                            objectName: "manualSchool"
                            Layout.fillWidth: true
                            visible: !schoolPicker.manual
                            text: qsTr("Portaladresse manuell eingeben")
                            onClicked: {
                                schoolPicker.manual = true
                                scroll.scrollToTop()
                                schoolUrl.forceActiveFocus()
                            }
                        }
                        Repeater {
                            model: schoolPicker.matches
                            SchoolChoice {
                                required property var modelData
                                objectName: "school-" + modelData.host
                                text: modelData.name
                                host: modelData.host
                                active: modelData.url === window.backend.schoolPortal
                                onClicked: schoolPicker.select(modelData.url)
                            }
                        }
                        Body {
                            Layout.fillWidth: true
                            visible: !schoolPicker.manual && schoolPicker.matches.length === 0
                            text: qsTr("Keine Schule gefunden.")
                        }
                        Body {
                            Layout.fillWidth: true
                            visible: schoolPicker.manual
                            text: qsTr("Gib die All4Schools-Adresse ein, die deine Schule dir gegeben hat.")
                        }
                        Label {
                            id: schoolUrlLabel
                            visible: schoolPicker.manual
                            color: theme.ink
                            text: qsTr("Portaladresse")
                            Accessible.labelFor: schoolUrl
                        }
                        LoginField {
                            id: schoolUrl
                            objectName: "schoolUrl"
                            Layout.fillWidth: true
                            visible: schoolPicker.manual
                            placeholderText: "https://schule.a4.school"
                            Accessible.name: schoolUrlLabel.text
                            Accessible.description: schoolUrlFeedback.visible ? schoolUrlFeedback.text : ""
                            maximumLength: 2048
                            inputMethodHints: Qt.ImhUrlCharactersOnly | Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
                            onAccepted: {
                                if (schoolPicker.preview)
                                    schoolPicker.select(schoolPicker.preview)
                            }
                        }
                        Body {
                            id: schoolUrlFeedback
                            objectName: "schoolUrlFeedback"
                            Layout.fillWidth: true
                            visible: schoolPicker.manual && schoolUrl.text.trim().length > 0
                            text: schoolPicker.preview || qsTr("Gib einen vollständigen Hostnamen oder eine HTTPS-Adresse ein.")
                            textFormat: Text.PlainText
                            color: schoolPicker.preview ? theme.muted : theme.cancelledInk
                            wrapMode: Text.Wrap
                        }
                        AppButton {
                            objectName: "useSchoolUrl"
                            Layout.fillWidth: true
                            visible: schoolPicker.manual
                            primary: true
                            enabled: !!schoolPicker.preview
                            text: qsTr("Portal verwenden")
                            onClicked: schoolPicker.select(schoolPicker.preview)
                        }
                    }

                    ColumnLayout {
                        id: signInForm
                        visible: !signInCard.choosingSchool
                        anchors.fill: parent
                        anchors.margins: window.railLayout ? 24 : 0
                        spacing: 10

                        AppButton {
                            visible: signInCard.saving
                            enabled: !window.backend.loginBusy
                            quiet: true
                            text: qsTr("Zurück zur Auswahl")
                            onClicked: signInCard.changeSaveMethod()
                        }

                        Heading {
                            Layout.fillWidth: true
                            text: signInCard.connecting ? qsTr("Schulportal verbinden")
                                  : signInCard.unlocking ? qsTr("Gespeicherten Zugang entsperren")
                                  : signInCard.saving ? (signInCard.saveMethod === "biometric"
                                      ? qsTr("PIN oder Passphrase als Ersatz") : qsTr("PIN oder Passphrase festlegen"))
                                  : signInCard.choosing ? (window.backend.savedLogin ? qsTr("Gespeicherten Zugang aktualisieren?")
                                      : window.backend.hasSavedAccount ? qsTr("Gespeicherten Zugang ersetzen?")
                                      : qsTr("Zugang auf diesem Gerät speichern?"))
                                  : qsTr("Mit Schulkonto anmelden")
                        }
                        SchoolChoice {
                            objectName: "changeSchool"
                            visible: !signInCard.offering
                            enabled: !window.backend.loginBusy && !window.backend.biometricsBusy
                            text: window.backend.schoolName
                            host: window.backend.schoolHost
                            Accessible.name: qsTr("Schule ändern (%1)").arg(text)
                            onClicked: signInCard.changeSchool()
                        }
                        Body {
                            Layout.fillWidth: true
                            visible: !signInCard.connecting && !signInCard.biometricFirst && !signInCard.enteringCredentials
                            text: signInCard.unlocking ? qsTr("Gib deine PIN oder Passphrase für dieses Gerät ein.")
                                  : signInCard.saving ? (signInCard.saveMethod === "biometric"
                                      ? qsTr("Damit kannst du deinen Zugang entsperren, wenn Biometrie nicht verfügbar ist.")
                                      : qsTr("Beim nächsten Öffnen entsperrst du deinen Zugang damit."))
                                  : window.backend.hasSavedAccount && !window.backend.savedLogin
                                      ? qsTr("Der gespeicherte Zugang für %1 wird durch den neuen Zugang ersetzt.")
                                          .arg(window.backend.savedSchoolName || qsTr("eine andere Schule"))
                                      : qsTr("Wenn du deinen Zugang speicherst, bleiben Benutzername und Schulpasswort verschlüsselt auf diesem Gerät.")
                        }
                        Body {
                            Layout.fillWidth: true
                            visible: signInCard.choosing && window.backend.savedBiometrics
                            text: qsTr("Nach dem Aktualisieren kannst du biometrisches Entsperren in den Einstellungen erneut einrichten.")
                        }
                        Label {
                            Layout.topMargin: 8
                            visible: signInCard.enteringCredentials
                            text: qsTr("Benutzername")
                            Accessible.labelFor: username
                            color: theme.ink
                        }
                        LoginField {
                            id: username
                            objectName: "portalUsername"
                            visible: signInCard.enteringCredentials
                            Layout.fillWidth: true
                            enabled: !window.backend.loginBusy
                            inputMethodHints: Qt.ImhNoAutoUppercase | Qt.ImhNoPredictiveText
                            Accessible.name: qsTr("Benutzername")
                            onAccepted: password.forceActiveFocus()
                        }
                        Label {
                            visible: signInCard.enteringCredentials
                            text: qsTr("Passwort")
                            Accessible.labelFor: password
                            color: theme.ink
                        }
                        LoginField {
                            id: password
                            objectName: "portalPassword"
                            visible: signInCard.enteringCredentials
                            Layout.fillWidth: true
                            enabled: !window.backend.loginBusy
                            echoMode: TextInput.Password
                            inputMethodHints: Qt.ImhHiddenText | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
                            Accessible.name: qsTr("Passwort")
                            onAccepted: signInCard.submit()
                        }
                        Label {
                            id: vaultLabel
                            visible: vaultPassphrase.visible
                            text: qsTr("Tresor-PIN oder Passphrase")
                            Accessible.labelFor: vaultPassphrase
                            color: theme.ink
                        }
                        LoginField {
                            id: vaultPassphrase
                            objectName: "vaultPassphrase"
                            visible: (signInCard.unlocking && !signInCard.biometricFirst) || signInCard.saving
                            enabled: !window.backend.loginBusy
                            Layout.fillWidth: true
                            maximumLength: 256
                            echoMode: TextInput.Password
                            inputMethodHints: Qt.ImhHiddenText | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
                            Accessible.name: vaultLabel.text
                            Accessible.description: passphraseHint.visible ? passphraseHint.text : ""
                            onAccepted: {
                                if (signInCard.unlocking)
                                    signInCard.submit()
                                else if (signInCard.secretValid)
                                    confirmPassphrase.forceActiveFocus()
                            }
                        }
                        Body {
                            id: passphraseHint
                            objectName: "passphraseHint"
                            visible: signInCard.saving
                            Layout.fillWidth: true
                            color: signInCard.secretValid ? theme.successInk
                                   : vaultPassphrase.text.length > 0 ? theme.cancelledInk : theme.muted
                            text: {
                                switch (signInCard.secretStatus) {
                                case "pin": return qsTr("PIN ist gültig.")
                                case "passphrase": return qsTr("Passphrase ist gültig.")
                                case "pinFormat": return qsTr("Für eine PIN brauchst du genau 8 Ziffern von 0 bis 9.")
                                case "predictablePin": return qsTr("Wähle eine PIN ohne Zahlenfolge oder Wiederholungsmuster.")
                                case "tooLong": return qsTr("Verwende höchstens 256 Zeichen.")
                                default: return qsTr("Wähle eine 8-stellige PIN oder eine Passphrase mit mindestens 15 Zeichen.")
                                }
                            }
                        }
                        Label {
                            id: confirmationLabel
                            visible: confirmPassphrase.visible
                            text: qsTr("PIN oder Passphrase wiederholen")
                            Accessible.labelFor: confirmPassphrase
                            color: theme.ink
                        }
                        LoginField {
                            id: confirmPassphrase
                            objectName: "confirmPassphrase"
                            visible: signInCard.saving
                            enabled: !window.backend.loginBusy
                            Layout.fillWidth: true
                            maximumLength: 256
                            echoMode: TextInput.Password
                            inputMethodHints: Qt.ImhHiddenText | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
                            Accessible.name: confirmationLabel.text
                            Accessible.description: confirmationHint.visible ? confirmationHint.text : ""
                            onAccepted: signInCard.submit()
                        }
                        Body {
                            id: confirmationHint
                            objectName: "confirmationHint"
                            visible: signInCard.saving && signInCard.secretValid && confirmPassphrase.text.length > 0
                            Layout.fillWidth: true
                            text: signInCard.secretConfirmed ? qsTr("Bestätigung stimmt überein.")
                                  : qsTr("Bestätigung stimmt nicht überein.")
                            color: signInCard.secretConfirmed ? theme.successInk : theme.cancelledInk
                        }
                        Body {
                            Layout.fillWidth: true
                            visible: text.length > 0
                            id: loginFailure
                            text: window.backend.loginError
                            onTextChanged: if (loginFailure.visible && loginFailure.text)
                                Accessible.announce(loginFailure.text, Accessible.Polite)
                            color: theme.cancelledInk
                        }
                        Body {
                            id: vaultStatus
                            Layout.fillWidth: true
                            visible: text.length > 0
                            text: window.backend.vaultMessage
                            color: signInCard.saving ? theme.cancelledInk : theme.muted
                            onTextChanged: {
                                if (signInCard.saving && vaultStatus.text.length > 0)
                                    Accessible.announce(vaultStatus.text, Accessible.Polite)
                            }
                        }
                        Body {
                            Layout.fillWidth: true
                            visible: signInCard.connecting
                            text: qsTr("Planstunde prüft zuerst die Verbindung zu deiner Schule. Liegt das Portal im lokalen Netzwerk, erlaube den Zugriff, wenn dein iPhone danach fragt. Zugangsdaten werden erst bei der Anmeldung gesendet.")
                        }
                        Body {
                            Layout.fillWidth: true
                            visible: signInCard.enteringCredentials
                            text: qsTr("Deine Zugangsdaten werden direkt an dein Schulportal gesendet.")
                        }
                        AppButton {
                            id: signInButton
                            objectName: "portalSignInButton"
                            Layout.fillWidth: true
                            primary: true
                            enabled: !window.backend.loginBusy && !window.backend.biometricsBusy
                                     && (signInCard.connecting ? !window.backend.checkingPortal
                                     : signInCard.unlocking ? (signInCard.biometricFirst || vaultPassphrase.text.length > 0)
                                     : signInCard.saving ? signInCard.secretConfirmed : signInCard.choosing
                                       || (username.text.trim().length > 0 && password.text.length > 0))
                            text: signInCard.connecting ? (window.backend.checkingPortal ? qsTr("Verbindung wird geprüft …") : qsTr("Verbindung prüfen"))
                                  : window.backend.loginBusy ? (signInCard.saving ? qsTr("Einrichtung läuft …") : qsTr("Anmeldung läuft …"))
                                  : signInCard.biometricFirst ? window.biometricAction
                                  : signInCard.unlocking ? qsTr("Entsperren und anmelden")
                                  : signInCard.saving ? (signInCard.saveMethod === "biometric"
                                    ? window.biometricSetupAction : qsTr("Zugang speichern"))
                                  : signInCard.choosing ? (window.backend.onboardingBiometrics
                                    ? window.biometricSetupAction : qsTr("PIN oder Passphrase festlegen"))
                                  : qsTr("Anmelden")
                            onClicked: signInCard.submit()
                        }
                        AppButton {
                            objectName: "saveWithPinOnly"
                            visible: (signInCard.choosing && window.backend.onboardingBiometrics)
                                     || (signInCard.saving && signInCard.saveMethod === "biometric"
                                         && window.backend.vaultMessage.length > 0)
                            Layout.fillWidth: true
                            enabled: !window.backend.loginBusy && (signInCard.choosing || signInCard.secretConfirmed)
                            text: qsTr("Nur PIN oder Passphrase verwenden")
                            onClicked: {
                                const continuing = signInCard.saving
                                signInCard.saveMethod = "secret"
                                if (continuing)
                                    signInCard.submit()
                                else
                                    scroll.scrollToTop()
                            }
                        }
                        AppButton {
                            objectName: "skipSavedLogin"
                            visible: signInCard.offering
                            Layout.fillWidth: true
                            enabled: !window.backend.loginBusy
                            quiet: true
                            text: window.backend.hasSavedAccount ? qsTr("Bisherigen gespeicherten Zugang behalten")
                                  : qsTr("Ohne Speichern fortfahren")
                            onClicked: window.backend.skipSavedLogin()
                        }
                        AppButton {
                            objectName: "useVaultSecret"
                            visible: signInCard.biometricFirst
                            Layout.fillWidth: true
                            enabled: !window.backend.loginBusy && !window.backend.biometricsBusy
                            quiet: true
                            text: qsTr("PIN oder Passphrase verwenden")
                            onClicked: {
                                signInCard.useVaultSecret = true
                                vaultPassphrase.forceActiveFocus()
                            }
                        }
                        AppButton {
                            visible: signInCard.unlocking && window.backend.biometricsEnabled && !signInCard.biometricFirst
                            Layout.fillWidth: true
                            enabled: !window.backend.loginBusy && !window.backend.biometricsBusy
                            quiet: true
                            text: window.biometricAction
                            onClicked: {
                                signInCard.clearUnlockFields()
                                signInCard.useVaultSecret = false
                                window.backend.unlockBiometrically()
                            }
                        }
                        AppButton {
                            objectName: "switchSignInMethod"
                            visible: window.backend.savedLogin && !signInCard.offering
                            enabled: !window.backend.loginBusy
                            quiet: true
                            Layout.fillWidth: true
                            text: signInCard.unlocking ? qsTr("Mit Schulpasswort anmelden") : qsTr("Gespeicherten Zugang verwenden")
                            onClicked: {
                                password.clear()
                                signInCard.clearUnlockFields()
                                signInCard.useVaultSecret = false
                                signInCard.useSchoolPassword = !signInCard.useSchoolPassword
                            }
                        }
                    }
                }

                DemoError {}

                ColumnLayout {
                    id: absencePage
                    objectName: "absencesPage"
                    visible: window.showingAbsences
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    Layout.maximumWidth: pageColumn.width
                    Layout.topMargin: 8
                    spacing: 12
                    property string period: "semester"
                    property int statusFilter: -1
                    property bool rangeApplied: false
                    readonly property bool customRange: period === "range"
                    readonly property bool validRange: window.backend.validAbsenceRange(absenceFrom.text, absenceUntil.text)
                    readonly property var records: customRange && !rangeApplied
                        ? null : window.backend.absenceLists[period]
                    readonly property var visibleRecords: (records || []).filter(
                        entry => statusFilter === -1 || entry.status === statusFilter)
                    readonly property string error: customRange && !rangeApplied ? ""
                        : window.backend.absenceErrors[customRange ? "range" : "overview"] || ""
                    readonly property var summary: window.backend.absenceSummary
                    readonly property var summaryTotals: records && !error ? summary.periods?.[period] : null
                    readonly property var statuses: [
                        {value: -1, title: qsTr("Alle")},
                        {value: 0, title: qsTr("Offen")},
                        {value: 1, title: qsTr("Entschuldigt")},
                        {value: 2, title: qsTr("Unentschuldigt")}
                    ]

                    function statusTitle(status: int): string {
                        return statuses.find(entry => entry.value >= 0 && entry.value === status)?.title
                            || qsTr("Unbekannter Status")
                    }

                    function statusCount(status: int): int {
                        const entries = records || []
                        return status === -1 ? entries.length : entries.filter(entry => entry.status === status).length
                    }

                    function lessonQuantity(count: int): string {
                        return (count === 1 ? qsTr("%1 Fehlstunde") : qsTr("%1 Fehlstunden")).arg(count)
                    }

                    function dayTotal(total: var): string {
                        if (total.days === 0 && total.lessons > 0)
                            return lessonQuantity(total.lessons)
                        const days = (total.days === 1 ? qsTr("%1 Tag") : qsTr("%1 Tage")).arg(total.days)
                        return total.lessons > 0 ? qsTr("%1 und %2").arg(days).arg(lessonQuantity(total.lessons)) : days
                    }

                    function applyRange() {
                        if (!validRange || window.backend.absencesBusy)
                            return
                        Qt.inputMethod.hide()
                        rangeApplied = true
                        window.backend.loadAbsencesInRange(absenceFrom.text, absenceUntil.text)
                    }

                    onVisibleChanged: {
                        if (visible && !customRange)
                            window.backend.loadAbsences()
                    }

                    SettingsGroup {
                        title: qsTr("Zeitraum")
                        GridLayout {
                            Layout.fillWidth: true
                            columns: window.textScale >= 1.4 && width < 380 ? 1 : width < 440 ? 2 : 4
                            columnSpacing: 6
                            rowSpacing: 6
                            Repeater {
                                model: [{value: "day", title: qsTr("Heute")},
                                        {value: "week", title: qsTr("Diese Woche")},
                                        {value: "semester", title: qsTr("Semester")},
                                        {value: "range", title: qsTr("Eigener Zeitraum")}]
                                delegate: ChoiceButton {
                                    required property var modelData
                                    objectName: "absencePeriod-" + modelData.value
                                    Layout.fillWidth: true
                                    text: modelData.title
                                    active: absencePage.period === modelData.value
                                    onClicked: absencePage.period = modelData.value
                                }
                            }
                        }
                        GridLayout {
                            visible: absencePage.customRange
                            Layout.fillWidth: true
                            Layout.topMargin: 10
                            columns: width < 290 || window.textScale >= 1.4 && width < 420 ? 1 : 2
                            columnSpacing: 8
                            rowSpacing: 8
                            ColumnLayout {
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1
                                spacing: 4
                                Body { text: qsTr("Von"); Accessible.labelFor: absenceFrom }
                                LoginField {
                                    id: absenceFrom
                                    objectName: "absenceFrom"
                                    Layout.fillWidth: true
                                    placeholderText: qsTr("JJJJ-MM-TT")
                                    Accessible.name: qsTr("Startdatum")
                                    Accessible.description: placeholderText
                                    maximumLength: 10
                                    inputMethodHints: Qt.ImhDate | Qt.ImhNoPredictiveText
                                    onTextChanged: absencePage.rangeApplied = false
                                    onAccepted: absenceUntil.forceActiveFocus()
                                }
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1
                                spacing: 4
                                Body { text: qsTr("Bis"); Accessible.labelFor: absenceUntil }
                                LoginField {
                                    id: absenceUntil
                                    objectName: "absenceUntil"
                                    Layout.fillWidth: true
                                    placeholderText: qsTr("JJJJ-MM-TT")
                                    Accessible.name: qsTr("Enddatum")
                                    Accessible.description: placeholderText
                                    maximumLength: 10
                                    inputMethodHints: Qt.ImhDate | Qt.ImhNoPredictiveText
                                    onTextChanged: absencePage.rangeApplied = false
                                    onAccepted: absencePage.applyRange()
                                }
                            }
                        }
                        Body {
                            Layout.fillWidth: true
                            Layout.topMargin: 6
                            visible: absencePage.customRange && !absencePage.validRange
                                && absenceFrom.text.length > 0 && absenceUntil.text.length > 0
                            color: theme.cancelledInk
                            text: qsTr("Prüfe das Datumsformat und die Reihenfolge der Daten.")
                        }
                        AppButton {
                            objectName: "applyAbsenceRange"
                            Layout.topMargin: 8
                            Layout.fillWidth: true
                            visible: absencePage.customRange
                            primary: true
                            enabled: absencePage.validRange && !window.backend.absencesBusy
                            text: qsTr("Anzeigen")
                            onClicked: absencePage.applyRange()
                        }
                        AppButton {
                            objectName: "absenceSchoolYear"
                            Layout.fillWidth: true
                            Layout.topMargin: 8
                            visible: absencePage.customRange && absencePage.summary.schoolYear?.length === 2
                            enabled: !window.backend.absencesBusy
                            text: qsTr("Ganzes Schuljahr anzeigen")
                            onClicked: {
                                const year = absencePage.summary.schoolYear
                                absenceFrom.text = year[0]
                                absenceUntil.text = year[1]
                                absencePage.applyRange()
                            }
                        }
                    }

                    SettingsGroup {
                        objectName: "absenceDaySummary"
                        visible: !!absencePage.summaryTotals
                        title: qsTr("Fehltage")

                        Heading {
                            objectName: "absenceDayTotal"
                            Layout.fillWidth: true
                            Accessible.role: Accessible.StaticText
                            text: absencePage.summaryTotals ? absencePage.dayTotal(absencePage.summaryTotals["-1"]) : ""
                        }
                        Body {
                            Layout.fillWidth: true
                            text: qsTr("Ein Fehltag entspricht %1.").arg(
                                absencePage.lessonQuantity(absencePage.summary.lessonsPerDay ?? 0))
                        }
                        SettingDivider { Layout.topMargin: 4; Layout.bottomMargin: 4 }
                        GridLayout {
                            Layout.fillWidth: true
                            columns: width >= 480 && window.textScale < 1.4 ? 3 : 1
                            columnSpacing: 12
                            rowSpacing: 6
                            Repeater {
                                model: absencePage.statuses.slice(1)
                                delegate: Body {
                                    required property var modelData
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 1
                                    text: absencePage.summaryTotals ? qsTr("%1 · %2").arg(modelData.title)
                                        .arg(absencePage.dayTotal(absencePage.summaryTotals[String(modelData.value)])) : ""
                                }
                            }
                        }
                        Body {
                            Layout.fillWidth: true
                            readonly property var pending: absencePage.summaryTotals?.["0"]
                            visible: !!pending && (pending.days > 0 || pending.lessons > 0)
                                && absencePage.summary.pendingAs >= 1
                            text: absencePage.summary.pendingAs === 1 ? qsTr("Offene Fehlstunden zählen auch als entschuldigt.")
                                : qsTr("Offene Fehlstunden zählen auch als unentschuldigt.")
                        }
                        Body {
                            Layout.fillWidth: true
                            visible: absencePage.summary.filteredSubjects === true
                            text: qsTr("Die Schule zählt hier nur ausgewählte Fächer.")
                        }
                    }

                    SettingsGroup {
                        title: qsTr("Status")
                        visible: !!absencePage.records
                        GridLayout {
                            Layout.fillWidth: true
                            columns: window.textScale >= 1.4 && width < 380 ? 1 : width < 520 ? 2 : 4
                            columnSpacing: 6
                            rowSpacing: 6
                            Repeater {
                                model: absencePage.statuses
                                delegate: ChoiceButton {
                                    required property var modelData
                                    objectName: "absenceStatus-" + modelData.value
                                    Layout.fillWidth: true
                                    text: qsTr("%1 (%2)").arg(modelData.title).arg(absencePage.statusCount(modelData.value))
                                    active: absencePage.statusFilter === modelData.value
                                    onClicked: absencePage.statusFilter = modelData.value
                                }
                            }
                        }
                    }

                    Body {
                        Layout.fillWidth: true
                        visible: window.backend.absencesBusy || absencePage.error.length > 0
                            || !!absencePage.records && absencePage.visibleRecords.length === 0
                        text: window.backend.absencesBusy ? qsTr("Fehlzeiten werden geladen …")
                            : absencePage.error || (absencePage.records?.length ? qsTr("Keine Einträge mit diesem Status.")
                            : qsTr("Keine Fehlzeiten in diesem Zeitraum."))
                        color: absencePage.error ? theme.cancelledInk : theme.muted
                    }
                    AppButton {
                        visible: !window.backend.absencesBusy && absencePage.error.length > 0
                        text: qsTr("Erneut laden")
                        onClicked: {
                            if (absencePage.customRange)
                                absencePage.applyRange()
                            else
                                window.backend.loadAbsences()
                        }
                    }

                    Rectangle {
                        visible: absencePage.visibleRecords.length > 0
                        Layout.fillWidth: true
                        implicitHeight: absenceRows.implicitHeight + 2
                        color: theme.card
                        radius: 10
                        border.color: theme.divider
                        ColumnLayout {
                            id: absenceRows
                            anchors.fill: parent
                            anchors.margins: 1
                            spacing: 0
                            Repeater {
                                model: absencePage.visibleRecords
                                delegate: ColumnLayout {
                                    id: absenceRow
                                    required property var modelData
                                    required property int index
                                    objectName: "absenceRow"
                                    Layout.fillWidth: true
                                    spacing: 0
                                    readonly property string status: absencePage.statusTitle(modelData.status)
                                    readonly property string delay: modelData.delay
                                        ? qsTr("%1 Min. verspätet").arg(modelData.delay) : ""
                                    SettingDivider { visible: absenceRow.index > 0; Layout.leftMargin: 12; Layout.rightMargin: 12 }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        Layout.margins: 12
                                        spacing: 4
                                        Accessible.role: Accessible.Grouping
                                        Accessible.name: [absenceRow.modelData.subject, absenceRow.status, absenceRow.modelData.day,
                                            absenceRow.modelData.time, absenceRow.delay].filter(value => value).join(". ")
                                        GridLayout {
                                            Layout.fillWidth: true
                                            columns: window.textScale >= 1.4 && pageColumn.width < 520 ? 1 : 2
                                            columnSpacing: 8
                                            rowSpacing: 4
                                            Label {
                                                Accessible.ignored: true
                                                Layout.fillWidth: true
                                                text: absenceRow.modelData.subject
                                                textFormat: Text.PlainText
                                                wrapMode: Text.Wrap
                                                color: theme.ink
                                                font.pixelSize: Math.round(16 * window.textScale)
                                                font.weight: Font.DemiBold
                                            }
                                            Body {
                                                Accessible.ignored: true
                                                Layout.fillWidth: true
                                                wrapMode: Text.Wrap
                                                text: absenceRow.status
                                                color: [theme.changedInk, theme.successInk, theme.cancelledInk][absenceRow.modelData.status] || theme.muted
                                                font.weight: Font.DemiBold
                                            }
                                        }
                                        Body {
                                            Accessible.ignored: true
                                            Layout.fillWidth: true
                                            text: absenceRow.modelData.day + " · " + absenceRow.modelData.time
                                        }
                                        Body {
                                            Accessible.ignored: true
                                            Layout.fillWidth: true
                                            visible: absenceRow.delay.length > 0
                                            text: absenceRow.delay
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                ColumnLayout {
                    id: schemaLab
                    objectName: "schemaLabPage"
                    visible: window.showingSchemaLab
                    Layout.fillWidth: true
                    Layout.topMargin: 8
                    spacing: 16
                    property string selection: ""
                    property bool showDeletion: false
                    property string lastAction: "collect"
                    readonly property var report: window.backend.schemaReport
                    readonly property string preview: report.preview
                    readonly property string recipient: window.backend.schemaReportDestination
                    readonly property int finishedRequests: report.requests.filter(
                        request => request.status !== "waiting" && request.status !== "running").length
                    readonly property string developerEmail: "support@echteralsfake.me"
                    property bool copied: false
                    onPreviewChanged: {
                        reviewed.checked = false
                        copied = false
                    }

                    function requestStatus(request: var): string {
                        switch (request.status) {
                        case "running": return qsTr("Läuft …")
                        case "received": return qsTr("Antwort erhalten")
                        case "cached": return qsTr("Aus der Sitzung übernommen")
                        case "skipped": return qsTr("Übersprungen")
                        case "failed": return request.http ? qsTr("Fehler (HTTP %1)").arg(request.http) : qsTr("Fehlgeschlagen")
                        default: return qsTr("Wartet")
                        }
                    }

                    SettingsGroup {
                        title: qsTr("Welche Funktion fehlt dir?")
                        Body {
                            Layout.fillWidth: true
                            Layout.margins: 4
                            text: qsTr("All4Schools kann mehr als Stundenplan, Vertretungen und Fehlzeiten. Manche Schulen zeigen zum Beispiel auch Endnoten an. Mein eigenes Schulkonto hat darauf keinen Zugriff. Deshalb kann ich die Notenansicht für Planstunde noch nicht entwickeln und testen.")
                        }
                        Body {
                            Layout.fillWidth: true
                            Layout.margins: 4
                            text: qsTr("Siehst du eine dieser Funktionen in deinem Schulportal? Wähle sie unten aus und erstelle einen Bericht. Er zeigt mir, wie die Antwort aufgebaut ist. Du kannst ihn prüfen, kopieren und mir per E-Mail schicken.")
                        }
                    }
                    SettingsGroup {
                        title: qsTr("Funktion auswählen")
                        Body {
                            Layout.fillWidth: true
                            Layout.margins: 4
                            text: qsTr("Erst wenn du den Test startest, fragt Planstunde die Funktion mit deiner bestehenden Anmeldung ab. Der Bericht enthält bekannte Feldnamen und Datentypen. Die Werte aus dem Portal bleiben auf deinem Gerät.")
                        }
                        GridLayout {
                            Layout.fillWidth: true
                            Layout.topMargin: 8
                            columns: width < 330 || window.textScale >= 1.4 && width < 520 ? 1 : 2
                            columnSpacing: 8
                            rowSpacing: 6
                            Repeater {
                                model: [{key: "timetable", label: qsTr("Stunden- und Vertretungsplan")},
                                        {key: "absences", label: qsTr("Fehlzeitenübersicht")},
                                        {key: "replacement-notices", label: qsTr("Vertretungshinweise")},
                                        {key: "final-grades", label: qsTr("Eigene Endnoten")}]
                                delegate: ChoiceButton {
                                    required property var modelData
                                    objectName: "schemaEndpoint-" + modelData.key
                                    Layout.fillWidth: true
                                    enabled: !schemaLab.report.busy
                                    text: modelData.label
                                    active: schemaLab.selection === modelData.key
                                    onClicked: {
                                        if (!active && window.backend.selectSchemaReport(modelData.key))
                                            schemaLab.selection = modelData.key
                                    }
                                }
                            }
                        }
                    }

                    Rectangle {
                        visible: schemaLab.selection.length > 0
                        Layout.fillWidth: true
                        implicitHeight: disclosure.implicitHeight + 24
                        radius: 12
                        color: theme.changedSurface
                        border.color: theme.changedInk
                        border.width: theme.highContrast ? 2 : 1
                        ColumnLayout {
                            id: disclosure
                            anchors.fill: parent
                            anchors.margins: 12
                            spacing: 6
                            Body {
                                objectName: "schemaPrivacyWarning"
                                Layout.fillWidth: true
                                color: theme.changedInk
                                font.weight: Font.DemiBold
                                text: qsTr("Ein Bericht kann private Details verraten.")
                            }
                            Body {
                                Layout.fillWidth: true
                                color: theme.ink
                                text: qsTr("Auch ohne Werte können die gewählte Funktion, vorhandene Felder und ihre Typen Rückschlüsse auf dein Konto oder deine Schule zulassen. Prüfe den Bericht, bevor du ihn teilst.")
                            }
                        }
                    }
                    SettingsGroup {
                        objectName: "schemaRequests"
                        visible: schemaLab.report.requests.length > 0
                        title: qsTr("Anfragen an dein Schulportal")
                        Body {
                            Layout.fillWidth: true
                            Layout.margins: 4
                            text: qsTr("%1 von %2 Schritten abgeschlossen").arg(schemaLab.finishedRequests).arg(schemaLab.report.requests.length)
                        }
                        Repeater {
                            model: schemaLab.report.requests
                            delegate: ColumnLayout {
                                required property var modelData
                                required property int index
                                objectName: "schemaRequest-" + index
                                spacing: 4
                                Layout.fillWidth: true
                                SettingDivider {}
                                Body {
                                    objectName: "schemaRequestPath-" + index
                                    Layout.fillWidth: true
                                    Layout.leftMargin: 4
                                    Layout.rightMargin: 4
                                    color: theme.ink
                                    font.family: "monospace"
                                    wrapMode: Text.WrapAnywhere
                                    text: modelData.signature
                                }
                                Body {
                                    objectName: "schemaRequestStatus-" + index
                                    Layout.fillWidth: true
                                    Layout.leftMargin: 4
                                    Layout.bottomMargin: 4
                                    color: modelData.status === "failed" ? theme.cancelledInk
                                         : modelData.status === "received" ? theme.successInk : theme.muted
                                    text: schemaLab.requestStatus(modelData)
                                }
                            }
                        }
                        AppButton {
                            objectName: "schemaPrepare"
                            Layout.fillWidth: true
                            Layout.topMargin: 8
                            primary: schemaLab.preview.length === 0
                            enabled: schemaLab.selection.length > 0 && !schemaLab.report.busy
                            text: schemaLab.preview.length > 0 ? qsTr("Test wiederholen") : qsTr("Test starten")
                            onClicked: {
                                schemaLab.lastAction = "collect"
                                window.backend.prepareSchemaReport(schemaLab.selection)
                            }
                        }
                    }

                    SchemaStatus { action: "collect" }

                    SettingsGroup {
                        visible: schemaLab.preview.length > 0
                        title: qsTr("Berichtsvorschau")
                        Body {
                            Layout.fillWidth: true
                            Layout.margins: 4
                            wrapMode: Text.Wrap
                            text: qsTr("Prüfe den Bericht unten. Wenn du ihn teilen möchtest, kopiere ihn und füge ihn in eine E-Mail an %1 ein.").arg(schemaLab.developerEmail)
                        }
                        AppButton {
                            objectName: "schemaCopy"
                            Layout.fillWidth: true
                            primary: true
                            enabled: !schemaLab.report.busy
                            text: qsTr("Bericht kopieren")
                            onClicked: {
                                if (window.backend.copySchemaReport()) {
                                    schemaLab.copied = true
                                    Accessible.announce(copyFeedback.text, Accessible.Polite)
                                }
                            }
                        }
                        Body {
                            id: copyFeedback
                            objectName: "schemaCopyFeedback"
                            Layout.fillWidth: true
                            visible: schemaLab.copied
                            text: qsTr("Bericht in die Zwischenablage kopiert.")
                        }
                        AppButton {
                            Layout.fillWidth: true
                            visible: schemaLab.copied
                            text: qsTr("E-Mail schreiben")
                            onClicked: Qt.openUrlExternally("mailto:" + schemaLab.developerEmail)
                        }
                        TextArea {
                            objectName: "schemaPreview"
                            Layout.fillWidth: true
                            readOnly: true
                            selectByMouse: true
                            wrapMode: TextEdit.WrapAnywhere
                            textFormat: TextEdit.PlainText
                            font.family: "monospace"
                            font.pixelSize: Math.round(13 * window.textScale)
                            color: theme.ink
                            text: schemaLab.preview
                            Accessible.name: qsTr("Berichtsvorschau")
                            background: Rectangle { radius: 8; color: theme.paper; border.color: theme.divider }
                        }
                        Body {
                            Layout.fillWidth: true
                            Layout.margins: 4
                            Layout.topMargin: 10
                            visible: schemaLab.recipient.length > 0
                            text: qsTr("Empfänger %1. Beim Senden erhält der Betreiber diesen Bericht und kann deine IP-Adresse sehen.").arg(schemaLab.recipient)
                        }
                        CheckBox {
                            id: reviewed
                            objectName: "schemaReviewConsent"
                            Layout.fillWidth: true
                            visible: schemaLab.recipient.length > 0 && !schemaLab.report.sent
                            enabled: !schemaLab.report.busy
                            implicitHeight: Math.max(48, implicitContentHeight + 12)
                            text: qsTr("Ich habe den Bericht geprüft und möchte ihn senden.")
                            font.pixelSize: Math.round(14 * window.textScale)
                            contentItem: Label {
                                leftPadding: reviewed.indicator.width + 12
                                text: reviewed.text
                                font: reviewed.font
                                color: theme.ink
                                wrapMode: Text.WordWrap
                                verticalAlignment: Text.AlignVCenter
                            }
                        }
                        GridLayout {
                            Layout.fillWidth: true
                            Layout.topMargin: 6
                            columns: width < 480 || window.textScale >= 1.4 ? 1
                                : schemaLab.recipient.length > 0 && !schemaLab.report.sent ? 3 : 2
                            columnSpacing: 8
                            rowSpacing: 6
                            AppButton {
                                objectName: "schemaSend"
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1
                                visible: schemaLab.recipient.length > 0 && !schemaLab.report.sent
                                primary: true
                                enabled: reviewed.checked && !schemaLab.report.busy
                                text: qsTr("Bericht senden")
                                onClicked: {
                                    schemaLab.lastAction = "send"
                                    window.backend.sendSchemaReport(reviewed.checked)
                                }
                            }
                            AppButton {
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1
                                visible: schemaLab.recipient.length > 0
                                enabled: !schemaLab.report.busy
                                text: qsTr("Löschcode kopieren")
                                onClicked: {
                                    window.backend.copySchemaReceipt()
                                    schemaLab.copied = false
                                }
                            }
                            AppButton {
                                Layout.fillWidth: true
                                Layout.preferredWidth: 1
                                enabled: !schemaLab.report.busy
                                text: qsTr("Vorschau schließen")
                                onClicked: window.backend.discardSchemaReport()
                            }
                        }
                        SchemaStatus {
                            Layout.margins: 4
                            Layout.topMargin: 8
                            action: "send"
                        }
                    }

                    AppButton {
                        Layout.fillWidth: true
                        visible: schemaLab.recipient.length > 0 && !schemaLab.showDeletion
                        text: qsTr("Gesendeten Bericht löschen")
                        onClicked: {
                            schemaLab.showDeletion = true
                            schemaReceipt.forceActiveFocus()
                            scroll.reveal(schemaReceipt)
                        }
                    }
                    SettingsGroup {
                        visible: schemaLab.recipient.length > 0 && schemaLab.showDeletion
                        title: qsTr("Gesendeten Bericht löschen")
                        Body {
                            Layout.fillWidth: true
                            text: qsTr("Gib den Code ein, den du mit „Löschcode kopieren“ gesichert hast.")
                            Accessible.labelFor: schemaReceipt
                        }
                        LoginField {
                            id: schemaReceipt
                            Layout.fillWidth: true
                            Layout.topMargin: 8
                            enabled: !schemaLab.report.busy
                            Accessible.name: qsTr("Löschcode")
                            maximumLength: 32
                            inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhSensitiveData
                            validator: RegularExpressionValidator { regularExpression: /[0-9a-f]{32}/ }
                        }
                        AppButton {
                            Layout.fillWidth: true
                            Layout.topMargin: 8
                            destructive: true
                            enabled: schemaReceipt.acceptableInput && !schemaLab.report.busy
                            text: qsTr("Bericht löschen")
                            onClicked: {
                                schemaLab.lastAction = "delete"
                                window.backend.deleteSchemaReport(schemaReceipt.text)
                            }
                        }
                        SchemaStatus {
                            Layout.margins: 4
                            Layout.topMargin: 8
                            action: "delete"
                        }
                    }

                    SettingsGroup {
                        title: qsTr("Freiwillig direkt helfen")
                        Body {
                            Layout.fillWidth: true
                            Layout.margins: 4
                            text: qsTr("Für die Entwicklung hilft ein von deiner Schule freigegebenes Testkonto mit Beispieldaten am meisten. In einem privaten Gespräch kannst du auch erklären, welche Funktion dir fehlt. Kontakt ist völlig freiwillig. Behalte persönliche Zugangsdaten, Anmeldecodes und Schulunterlagen für dich.")
                        }
                        AppButton {
                            Layout.fillWidth: true
                            Layout.topMargin: 6
                            text: schemaLab.developerEmail
                            Accessible.name: qsTr("E-Mail an den Entwickler").concat(" · ", text)
                            onClicked: Qt.openUrlExternally("mailto:" + schemaLab.developerEmail)
                        }
                        Body {
                            Layout.fillWidth: true
                            Layout.margins: 4
                            text: qsTr("Discord · %1").arg("echteralsfake")
                        }
                    }
                }

                ColumnLayout {
                    visible: window.backend.demoMode && window.page === 1
                    Layout.fillWidth: true
                    Layout.topMargin: 8
                    spacing: 16

                    Body {
                        visible: !window.backend.demoError && window.backend.grades.length === 0
                        Layout.fillWidth: true
                        text: qsTr("Für die Demo sind keine Noten eingetragen.")
                    }

                    Repeater {
                        model: Array.from(new Set(window.backend.grades.map(grade => grade.subject)))
                        delegate: SettingsGroup {
                            id: gradeGroup
                            required property string modelData
                            title: modelData
                            Repeater {
                                model: window.backend.grades.filter(grade => grade.subject === gradeGroup.modelData)
                                delegate: ColumnLayout {
                                    required property var modelData
                                    required property int index
                                    Layout.fillWidth: true
                                    spacing: 0
                                    SettingDivider { visible: index > 0 }
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Layout.margins: 8
                                        spacing: 12
                                        Accessible.role: Accessible.Grouping
                                        Accessible.name: modelData.assessment
                                        Accessible.description: [modelData.date, modelData.value].join(" · ")
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            spacing: 2
                                            Label {
                                                Layout.fillWidth: true
                                                text: modelData.assessment
                                                color: theme.ink
                                                font.pixelSize: Math.round(16 * window.textScale)
                                                wrapMode: Text.Wrap
                                            }
                                            Body { text: modelData.date }
                                        }
                                        Label {
                                            text: modelData.value
                                            color: theme.ink
                                            font.pixelSize: Math.round(18 * window.textScale)
                                            font.weight: Font.Bold
                                            padding: 8
                                            background: Rectangle { color: theme.hover; radius: 6 }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                GridLayout {
                    visible: window.page === 2
                    Layout.fillWidth: true
                    Layout.topMargin: 8
                    columns: window.twoColumnSettings ? 2 : 1
                    columnSpacing: 24
                    rowSpacing: 24

                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        Layout.alignment: Qt.AlignTop
                        spacing: 24

                        SettingsGroup {
                            title: qsTr("Darstellung")
                            Label {
                                Layout.leftMargin: 8
                                Layout.topMargin: 4
                                text: qsTr("Sprache")
                                color: theme.muted
                                font.pixelSize: Math.round(13 * window.textScale)
                            }
                            GridLayout {
                                Layout.fillWidth: true
                                Layout.topMargin: 6
                                Layout.bottomMargin: 10
                                columns: window.textScale >= 1.4 && width < 400 ? 1 : 2
                                columnSpacing: 6
                                rowSpacing: 6
                                ChoiceButton {
                                    objectName: "germanChoice"
                                    Layout.fillWidth: true
                                    text: "Deutsch"
                                    active: window.appearance.language === "de"
                                    onClicked: window.appearance.language = "de"
                                }
                                ChoiceButton {
                                    objectName: "englishChoice"
                                    Layout.fillWidth: true
                                    text: "English"
                                    active: window.appearance.language === "en"
                                    onClicked: window.appearance.language = "en"
                                }
                            }
                            SettingDivider {}
                            Label {
                                Layout.leftMargin: 8
                                Layout.topMargin: 10
                                text: qsTr("Farbschema")
                                color: theme.muted
                                font.pixelSize: Math.round(13 * window.textScale)
                            }
                            GridLayout {
                                Layout.fillWidth: true
                                Layout.topMargin: 6
                                Layout.bottomMargin: 10
                                columns: window.textScale >= 1.4 && width < 400 ? 1 : 3
                                columnSpacing: 6
                                rowSpacing: 6
                                Repeater {
                                    model: [{value: "system", title: qsTr("System")},
                                            {value: "light", title: qsTr("Hell")},
                                            {value: "dark", title: qsTr("Dunkel")}]
                                    delegate: ChoiceButton {
                                        required property var modelData
                                        Layout.fillWidth: true
                                        text: modelData.title
                                        active: window.appearance.theme === modelData.value
                                        onClicked: window.appearance.theme = modelData.value
                                    }
                                }
                            }
                            SettingDivider {}
                            Label {
                                Layout.leftMargin: 8
                                Layout.topMargin: 10
                                text: qsTr("Akzentfarbe")
                                color: theme.muted
                                font.pixelSize: Math.round(13 * window.textScale)
                            }
                            GridLayout {
                                Layout.fillWidth: true
                                Layout.topMargin: 6
                                columns: window.textScale >= 1.4 && width < 400 ? 1 : 3
                                columnSpacing: 6
                                rowSpacing: 6
                                Repeater {
                                    model: [{value: "purple", title: qsTr("Violett")},
                                            {value: "blue", title: qsTr("Blau")},
                                            {value: "teal", title: qsTr("Petrol")}]
                                    delegate: ChoiceButton {
                                        id: accentOption
                                        objectName: "accent-" + modelData.value
                                        required property var modelData
                                        Layout.fillWidth: true
                                        horizontalPadding: 6
                                        text: modelData.title
                                        active: window.appearance.accent === modelData.value
                                        onClicked: window.appearance.accent = modelData.value
                                        contentItem: Item {
                                            implicitWidth: swatchRow.implicitWidth
                                            implicitHeight: swatchRow.implicitHeight
                                            RowLayout {
                                                id: swatchRow
                                                anchors.centerIn: parent
                                                width: Math.min(implicitWidth, parent.width)
                                                spacing: 6
                                                Rectangle {
                                                    Layout.preferredWidth: 12
                                                    Layout.preferredHeight: 12
                                                    radius: 6
                                                    color: theme.primaryColors(accentOption.modelData.value)[0]
                                                    border.color: theme.highContrast ? theme.ink : color
                                                }
                                                Label {
                                                    Layout.fillWidth: true
                                                    text: accentOption.text
                                                    color: theme.ink
                                                    font: accentOption.font
                                                    wrapMode: Text.Wrap
                                                    Accessible.ignored: true
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                            SettingDivider {
                                visible: window.backend.hasProvider
                                Layout.topMargin: 8
                            }
                            SettingAction {
                                id: subjectColorsSetting
                                objectName: "subjectColorsSetting"
                                visible: window.backend.hasProvider
                                text: qsTr("Fachfarben")
                                trailingGlyph: "next"
                                onActiveFocusChanged: {
                                    if (activeFocus)
                                        scroll.reveal(subjectColorsSetting)
                                }
                                onClicked: subjectColorsDialog.open()
                            }
                        }

                        SettingsGroup {
                            title: qsTr("Barrierefreiheit")
                            PreferenceSwitch {
                                objectName: "largeTextSwitch"
                                Layout.fillWidth: true
                                text: qsTr("Großer Text (200 %)")
                                checked: window.appearance.largeText
                                onToggled: window.appearance.largeText = checked
                            }
                            SettingDivider {}
                            PreferenceSwitch {
                                objectName: "highContrastSwitch"
                                Layout.fillWidth: true
                                text: qsTr("Hoher Kontrast")
                                enabled: !window.systemHighContrast
                                checked: theme.highContrast
                                onToggled: window.appearance.highContrast = checked
                            }
                            SettingDivider {}
                            PreferenceSwitch {
                                objectName: "reduceMotionSwitch"
                                Layout.fillWidth: true
                                text: qsTr("Bewegung reduzieren")
                                enabled: !window.systemReduceMotion
                                checked: window.reduceMotion
                                onToggled: window.appearance.reduceMotion = checked
                            }
                        }
                        SettingsGroup {
                            title: qsTr("Einstellungen übertragen")
                            Body {
                                Layout.fillWidth: true
                                Layout.leftMargin: 8
                                Layout.rightMargin: 8
                                Layout.bottomMargin: 6
                                text: qsTr("Sichere Sprache, Darstellung, Barrierefreiheit und Fachfarben in einer Datei. Melde dich auf dem neuen Gerät separat mit deinem Schulkonto an.")
                            }
                            SettingAction {
                                id: exportSettingsAction
                                objectName: "exportSettingsAction"
                                text: qsTr("Einstellungen exportieren")
                                trailingGlyph: "next"
                                enabled: !window.backend.settingsTransferBusy
                                onClicked: {
                                    settingsExportPicker.selectedFile = window.backend.settingsExportLocation
                                    settingsExportPicker.open()
                                }
                                onActiveFocusChanged: {
                                    if (activeFocus)
                                        scroll.reveal(exportSettingsAction)
                                }
                            }
                            SettingDivider {}
                            SettingAction {
                                id: importSettingsAction
                                objectName: "importSettingsAction"
                                text: qsTr("Einstellungen importieren")
                                trailingGlyph: "next"
                                enabled: !window.backend.settingsTransferBusy
                                onClicked: settingsImportPicker.open()
                                onActiveFocusChanged: {
                                    if (activeFocus)
                                        scroll.reveal(importSettingsAction)
                                }
                            }
                            Body {
                                id: transferFeedback
                                Layout.fillWidth: true
                                Layout.leftMargin: 8
                                Layout.rightMargin: 8
                                Layout.bottomMargin: 8
                                visible: text.length > 0
                                text: window.backend.settingsTransferBusy ? qsTr("Datei wird verarbeitet …")
                                    : window.backend.settingsTransferStatus
                                color: window.backend.settingsTransferError ? theme.cancelledInk : theme.muted
                                onTextChanged: {
                                    if (transferFeedback.text.length > 0) {
                                        Accessible.announce(transferFeedback.text, Accessible.Polite)
                                        if (!window.backend.settingsTransferBusy)
                                            revealTransferFeedback.restart()
                                    }
                                }
                                Timer {
                                    id: revealTransferFeedback
                                    interval: 16
                                    onTriggered: {
                                        if (transferFeedback.visible)
                                            scroll.reveal(transferFeedback)
                                    }
                                }
                            }
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        Layout.alignment: Qt.AlignTop
                        spacing: 24

                        SettingsGroup {
                            title: qsTr("Schulkonto")
                            Body {
                                Layout.fillWidth: true
                                Layout.leftMargin: 8
                                Layout.rightMargin: 8
                                Layout.topMargin: 4
                                Layout.bottomMargin: 6
                                text: window.backend.hasProvider
                                      ? (window.backend.demoMode ? qsTr("Die Demo zeigt fiktive Daten.")
                                         : qsTr("Angemeldet bei %1.").arg(window.backend.schoolName))
                                      : window.backend.hasSavedAccount ? (window.backend.savedSchoolName
                                         ? qsTr("Zugang für %1 gespeichert.").arg(window.backend.savedSchoolName)
                                         : qsTr("Auf diesem Gerät ist ein Zugang gespeichert."))
                                      : window.backend.schoolName || qsTr("Schule noch nicht ausgewählt.")
                                textFormat: Text.PlainText
                            }
                            Body {
                                Layout.fillWidth: true
                                Layout.leftMargin: 8
                                Layout.rightMargin: 8
                                visible: window.backend.hasProvider && !!window.backend.savedSchoolName && !window.backend.savedLogin
                                text: qsTr("Zugang für %1 gespeichert.").arg(window.backend.savedSchoolName)
                                textFormat: Text.PlainText
                            }
                            SettingAction {
                                visible: window.backend.loginAvailable && window.backend.hasProvider
                                text: window.backend.demoMode ? qsTr("Mit Schulkonto anmelden") : qsTr("Abmelden")
                                trailingGlyph: "next"
                                onClicked: window.backend.signOut()
                            }
                            SettingDivider { visible: window.backend.hasSavedAccount && window.backend.hasProvider }
                            SettingAction {
                                objectName: "biometricSetting"
                                visible: window.backend.biometricsAvailable || window.backend.biometricsEnabled
                                enabled: !window.backend.loginBusy && !window.backend.biometricsBusy
                                text: window.biometricTitle
                                trailingGlyph: "next"
                                status: window.backend.biometricsEnabled ? qsTr("An") : qsTr("Aus")
                                onClicked: {
                                    biometricDialog.managing = window.backend.biometricsEnabled
                                    biometricDialog.open()
                                }
                            }
                            SettingDivider { visible: window.backend.biometricsAvailable || window.backend.biometricsEnabled }
                            SettingAction {
                                objectName: "forgetSavedLogin"
                                visible: window.backend.hasSavedAccount
                                enabled: !window.backend.loginBusy && !window.backend.biometricsBusy
                                text: qsTr("Gespeicherten Zugang löschen")
                                destructive: true
                                onClicked: forgetDialog.open()
                            }
                            Body {
                                Layout.fillWidth: true
                                Layout.leftMargin: 8
                                visible: text.length > 0
                                text: window.backend.vaultMessage
                            }
                        }

                        SettingsGroup {
                            visible: window.backend.notificationsAvailable
                            title: qsTr("Benachrichtigungen")
                            PreferenceSwitch {
                                objectName: "lessonNotifications"
                                Layout.fillWidth: true
                                text: qsTr("Stundenplanänderungen melden")
                                enabled: !window.backend.notificationsBusy
                                checked: window.backend.notificationsEnabled
                                onToggled: {
                                    window.backend.setNotificationsEnabled(checked)
                                    checked = Qt.binding(() => window.backend.notificationsEnabled)
                                }
                            }
                            SettingDivider {}
                            PreferenceSwitch {
                                objectName: "absenceNotifications"
                                Layout.fillWidth: true
                                text: qsTr("Fehlzeitenänderungen melden")
                                enabled: !window.backend.notificationsBusy
                                checked: window.backend.absenceNotificationsEnabled
                                onToggled: {
                                    window.backend.setAbsenceNotificationsEnabled(checked)
                                    checked = Qt.binding(() => window.backend.absenceNotificationsEnabled)
                                }
                            }
                            Body {
                                Layout.fillWidth: true
                                Layout.leftMargin: 8
                                Layout.rightMargin: 8
                                Layout.bottomMargin: 6
                                text: Qt.platform.os === "android" || Qt.platform.os === "ios"
                                    ? qsTr("Prüft alle 5 Minuten auf ausgewählte Änderungen, solange die App geöffnet ist und du angemeldet bist.")
                                    : qsTr("Prüft alle 5 Minuten auf ausgewählte Änderungen, solange Planstunde läuft und du angemeldet bist.")
                            }
                            SettingDivider {
                                visible: window.backend.backgroundMonitoringAvailable && window.backend.anyNotificationsEnabled
                            }
                            PreferenceSwitch {
                                objectName: "backgroundMonitoring"
                                Layout.fillWidth: true
                                visible: window.backend.backgroundMonitoringAvailable && window.backend.anyNotificationsEnabled
                                enabled: window.backend.hasProvider && !window.backend.demoMode && !window.backend.backgroundMonitoringBusy
                                text: qsTr("Im Hintergrund weiter prüfen")
                                checked: window.backend.backgroundMonitoring
                                onToggled: {
                                    window.backend.setBackgroundMonitoring(checked)
                                    checked = Qt.binding(() => window.backend.backgroundMonitoring)
                                }
                            }
                            Body {
                                Layout.fillWidth: true
                                Layout.leftMargin: 8
                                Layout.rightMargin: 8
                                Layout.bottomMargin: 6
                                visible: window.backend.backgroundMonitoringAvailable && window.backend.anyNotificationsEnabled
                                text: !window.backend.hasProvider || window.backend.demoMode
                                    ? qsTr("Melde dich mit deinem Schulkonto an, um die Prüfung im Hintergrund zu starten.")
                                    : Qt.platform.os === "android"
                                        ? qsTr("Ein dauerhafter Android-Hinweis zeigt die laufende Prüfung. Beende sie dort oder entferne Planstunde aus den zuletzt verwendeten Apps.")
                                        : qsTr("Beim Schließen des Fensters bleibt Planstunde in der Systemleiste. Dort kannst du das Fenster öffnen oder die Prüfung beenden.")
                            }
                            SettingAction {
                                objectName: "hideForMonitoring"
                                visible: window.backend.backgroundMonitoring
                                text: qsTr("Fenster schließen und weiter prüfen")
                                trailingGlyph: "next"
                                onClicked: window.backend.hideForMonitoring()
                            }
                            Body {
                                id: notificationFeedback
                                Layout.fillWidth: true
                                Layout.leftMargin: 8
                                Layout.rightMargin: 8
                                visible: text.length > 0
                                text: window.backend.notificationStatus
                                onTextChanged: {
                                    if (notificationFeedback.text.length > 0)
                                        Accessible.announce(notificationFeedback.text, Accessible.Polite)
                                }
                            }
                        }

                        SettingsGroup {
                            visible: window.backend.updatesAvailable || window.backend.reportingAvailable
                            title: qsTr("Optionale Dienste")
                            PreferenceSwitch {
                                visible: window.backend.updatesAvailable
                                Layout.fillWidth: true
                                text: qsTr("Automatisch nach Updates suchen")
                                checked: window.backend.updateConsent
                                onToggled: window.backend.setUpdateConsent(checked)
                            }
                            Body {
                                visible: window.backend.updatesAvailable
                                Layout.fillWidth: true
                                Layout.leftMargin: 8
                                Layout.rightMargin: 8
                                Layout.bottomMargin: 8
                                text: qsTr("Deine IP-Adresse wird für die Verbindung verarbeitet.")
                            }
                            SettingAction {
                                visible: window.backend.updateConsent
                                text: qsTr("Jetzt suchen")
                                enabled: !window.backend.updateBusy
                                onClicked: window.backend.checkUpdates()
                            }
                            AppButton {
                                Layout.fillWidth: true
                                visible: window.backend.updateConsent && window.backend.updateReady
                                enabled: !window.backend.updateBusy
                                primary: true
                                text: qsTr("Geprüftes Update herunterladen")
                                onClicked: window.backend.downloadUpdate()
                            }
                            Body {
                                Layout.fillWidth: true
                                Layout.leftMargin: 8
                                visible: window.backend.updateConsent && text.length > 0
                                text: window.backend.updateStatus
                            }
                            SettingDivider { visible: window.backend.updatesAvailable && window.backend.reportingAvailable }
                            Label {
                                visible: window.backend.performanceAvailable
                                Layout.leftMargin: 8
                                Layout.topMargin: 8
                                Layout.bottomMargin: 4
                                text: qsTr("Technische Diagnosen")
                                color: theme.ink
                                font.bold: true
                            }
                            Body {
                                visible: window.backend.performanceAvailable
                                Layout.fillWidth: true
                                Layout.leftMargin: 8
                                Layout.rightMargin: 8
                                text: qsTr("Im Automatikmodus sendet Planstunde Fehlercodes und gelegentlich die Ladezeit deines Stundenplans an GlitchTip. App-Version und Plattform werden mitgesendet. Schule, Konto und Unterrichtsdaten bleiben privat.")
                            }
                            GridLayout {
                                visible: window.backend.performanceAvailable
                                Layout.fillWidth: true
                                Layout.topMargin: 6
                                columns: width < 290 || window.textScale >= 1.4 && width < 440 ? 1 : 3
                                Repeater {
                                    model: [{value: "off", title: qsTr("Aus")},
                                            {value: "manual", title: qsTr("Manuell")},
                                            {value: "automatic", title: qsTr("Automatisch")}]
                                    delegate: ChoiceButton {
                                        required property var modelData
                                        Layout.fillWidth: true
                                        text: modelData.title
                                        active: window.backend.diagnosticMode === modelData.value
                                        Accessible.name: qsTr("Technische Diagnosen") + " · " + text
                                        onClicked: window.backend.setDiagnosticMode(modelData.value)
                                    }
                                }
                            }
                            SettingAction {
                                id: diagnosticExamples
                                property bool expanded: false
                                Accessible.expandable: true
                                Accessible.expanded: expanded
                                visible: window.backend.performanceAvailable
                                text: expanded ? qsTr("Beispiele ausblenden") : qsTr("Was wird gesendet?")
                                onClicked: expanded = !expanded
                            }
                            Body {
                                visible: window.backend.performanceAvailable && diagnosticExamples.expanded
                                Layout.fillWidth: true
                                Layout.leftMargin: 8
                                Layout.rightMargin: 8
                                text: qsTr("Beispiel: Fehlercode timetable_load_failed oder Ladezeit 420 ms. Jede Meldung erhält eine zufällige ID. Im Automatikmodus wird etwa 1 % der erfolgreichen Aufrufe im Vordergrund gemessen. GlitchTip bewahrt Meldungen 90 Tage auf.")
                            }
                            PreferenceSwitch {
                                visible: window.backend.reportingAvailable && !window.backend.performanceAvailable
                                Layout.fillWidth: true
                                text: qsTr("Fehlerberichte erlauben")
                                checked: window.backend.reportConsent
                                onToggled: window.backend.setReportConsent(checked)
                            }
                            Body {
                                visible: window.backend.reportingAvailable && !window.backend.performanceAvailable
                                Layout.fillWidth: true
                                Layout.leftMargin: 8
                                Layout.rightMargin: 8
                                text: qsTr("Beim Senden werden Fehlercode, App-Version und Plattform übertragen. Deine IP-Adresse wird für die Verbindung verarbeitet.")
                            }
                            SettingAction {
                                visible: window.backend.reportConsent && window.backend.diagnosticMode !== "automatic"
                                enabled: window.backend.canReport
                                text: qsTr("Letzten Fehler melden")
                                onClicked: window.backend.sendReport()
                            }
                            SettingAction {
                                visible: window.backend.diagnosticMode === "manual"
                                enabled: window.backend.loadMilliseconds >= 0 && !window.backend.reportBusy
                                text: window.backend.loadMilliseconds >= 0
                                      ? qsTr("Ladezeit senden (%1 ms)").arg(window.backend.loadMilliseconds)
                                      : qsTr("Schulstundenplan öffnen, um die Ladezeit zu messen")
                                onClicked: window.backend.sendTiming()
                            }
                            Body {
                                Layout.fillWidth: true
                                Layout.leftMargin: 8
                                visible: window.backend.reportConsent && text.length > 0
                                text: window.backend.reportStatus
                            }
                        }
                    }
                }

                Item { Layout.preferredHeight: 5 }
            }
        }
    }
}
