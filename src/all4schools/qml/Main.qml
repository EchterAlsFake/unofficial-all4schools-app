pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

ApplicationWindow {
    id: window
    required property QtObject backend
    property int page: 0
    readonly property QtObject appearance: backend.appearance
    readonly property bool showingTimetable: backend.hasProvider && page === 0
    readonly property bool railLayout: width >= 760 && height >= 360
    readonly property bool twoColumnSettings: railLayout && width >= 1000
    readonly property int pageInset: railLayout ? 28 : 16
    readonly property real textScale: Math.max(1, font.pixelSize > 0 ? font.pixelSize / 12 : font.pointSize / 9)
    readonly property bool compactLargeText: !railLayout && width < 500 && textScale >= 1.4
    readonly property string biometricTitle: backend.biometricMethod === "faceID" ? qsTr("Face ID")
        : backend.biometricMethod === "touchID" ? qsTr("Touch ID") : qsTr("Biometrisches Entsperren")
    readonly property string biometricAction: backend.biometricMethod === "faceID" ? qsTr("Mit Face ID entsperren")
        : backend.biometricMethod === "touchID" ? qsTr("Mit Touch ID entsperren") : qsTr("Biometrisch entsperren")
    readonly property string biometricSetupAction: backend.biometricMethod === "faceID" ? qsTr("Mit Face ID schützen")
        : backend.biometricMethod === "touchID" ? qsTr("Mit Touch ID schützen") : qsTr("Mit Biometrie schützen")
    readonly property var destinations: !backend.hasProvider
        ? [{page: 0, title: qsTr("Schulkonto"), icon: "account"}, {page: 2, title: qsTr("Einstellungen"), icon: "settings"}]
        : backend.demoMode
        ? [{page: 0, title: qsTr("Stundenplan"), icon: "calendar"}, {page: 1, title: qsTr("Noten"), icon: "grades"},
           {page: 2, title: qsTr("Einstellungen"), icon: "settings"}]
        : [{page: 0, title: qsTr("Stundenplan"), icon: "calendar"}, {page: 2, title: qsTr("Einstellungen"), icon: "settings"}]

    Theme {
        id: theme
        dark: window.appearance.theme === "dark"
              || (window.appearance.theme === "system" && Application.styleHints.colorScheme === Qt.Dark)
        highContrast: window.appearance.highContrast
        accentChoice: window.appearance.accent
    }

    width: 412
    height: 780
    minimumWidth: 320
    visible: true
    title: qsTr("Schulplan")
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

    component LoginField: TextField {
        id: field
        implicitHeight: Math.max(48, Math.round(48 * window.textScale))
        leftPadding: 12
        rightPadding: 12
        color: theme.ink
        placeholderTextColor: theme.muted
        font.pixelSize: Math.round(16 * window.textScale)
        selectByMouse: true
        background: Rectangle {
            radius: 10
            color: theme.paper
            border.color: field.activeFocus ? theme.ink : theme.line
            border.width: field.activeFocus ? 3 : theme.highContrast ? 2 : 1
        }
    }

    Connections {
        target: window.backend
        function onAccountChanged() { window.page = 0 }
    }

    component ChoiceButton: AppButton {
        Layout.preferredWidth: 1
        Accessible.checkable: true
        Accessible.checked: active
    }

    component DestinationButton: AppButton {
        id: destination
        required property var modelData
        objectName: modelData.page === 2 ? "settingsTab" : modelData.page === 0 ? "homeTab" : "gradesTab"
        Layout.fillWidth: true
        Layout.preferredWidth: window.compactLargeText && active ? 196 : 48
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
        ToolTip.visible: window.compactLargeText && !active && hovered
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
                visible: !window.compactLargeText || destination.active
                Layout.fillWidth: true
                text: destination.text
                color: theme.ink
                font: destination.font
                horizontalAlignment: window.railLayout ? Text.AlignLeft : Text.AlignHCenter
                wrapMode: Text.Wrap
                maximumLineCount: 2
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
        clip: true
        contentWidth: availableWidth
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        ScrollBar.vertical.policy: window.appearance.reduceMotion ? ScrollBar.AlwaysOn : ScrollBar.AsNeeded
        ScrollBar.vertical.visible: contentHeight > availableHeight + 1

        function scrollToTop() {
            contentItem.cancelFlick()
            contentItem.contentY = contentItem.originY
        }

        Binding {
            target: viewport.contentItem
            property: "boundsBehavior"
            value: Flickable.StopAtBounds
            when: window.appearance.reduceMotion
        }
        Binding {
            target: viewport.contentItem
            property: "flickDeceleration"
            value: 100000
            when: window.appearance.reduceMotion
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
        reducedMotion: window.appearance.reduceMotion
        animationAllowed: canRender && window.visibility !== Window.Minimized && window.visibility !== Window.Hidden
        onShowingChanged: {
            if (showing)
                toolbar.Accessible.announce(qsTr("Netzwerk aktiv"), Accessible.Polite)
        }
    }

    Dialog {
        id: forgetDialog
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(parent.width - 32, 420)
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
        contentItem: ColumnLayout {
            Body {
                Layout.fillWidth: true
                text: qsTr("Beim nächsten Anmelden brauchst du wieder deinen Benutzernamen und dein Schulpasswort.")
            }
        }
        footer: Item {
            implicitHeight: dialogActions.implicitHeight + 16
            RowLayout {
                id: dialogActions
                anchors.fill: parent
                anchors.leftMargin: 16
                anchors.rightMargin: 16
                anchors.bottomMargin: 16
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
        contentItem: RowLayout {
            spacing: 10
            Label {
                Layout.leftMargin: 16
                Layout.fillWidth: true
                text: window.page === 2 ? qsTr("Einstellungen")
                      : window.page === 1 ? qsTr("Noten")
                      : window.showingTimetable ? qsTr("Stundenplan") : qsTr("Schulplan")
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
                Layout.rightMargin: 10
                visible: window.showingTimetable && !window.backend.demoMode
                text: qsTr("Aktualisieren")
                quiet: true
                enabled: !window.backend.timetableBusy
                onClicked: window.backend.load()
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
        ColumnLayout {
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.margins: 12
            spacing: 6
            Repeater {
                model: rail.visible ? window.destinations : []
                delegate: DestinationButton {}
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
                    flickDeceleration: window.appearance.reduceMotion ? 100000 : 1500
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
                AppScroll {
                    id: lessonScroll
                    objectName: "timetableScroll"
                    Layout.fillWidth: true
                    Layout.fillHeight: true

                    ColumnLayout {
                        width: lessonScroll.availableWidth
                        spacing: 8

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
                                        Accessible.name: status ? qsTr("%1, %2").arg(status).arg(modelData.subject)
                                                          : modelData.subject
                                        Accessible.description: [qsTr("%1 bis %2").arg(modelData.starts).arg(modelData.ends),
                                                                 location, modelData.note].filter(value => value).join(". ")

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
                                                    text: lesson.modelData.starts
                                                    color: theme.ink
                                                    font.pixelSize: Math.round(15 * window.textScale)
                                                    font.weight: Font.DemiBold
                                                }
                                                Body { text: lesson.modelData.ends; font.pixelSize: Math.round(13 * window.textScale) }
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
                                                        Layout.fillWidth: true
                                                        text: lesson.modelData.subject
                                                        textFormat: Text.PlainText
                                                        color: theme.ink
                                                        font.pixelSize: Math.round(16 * window.textScale)
                                                        font.weight: Font.DemiBold
                                                        wrapMode: Text.Wrap
                                                    }
                                                    Label {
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
                                                    Layout.fillWidth: true
                                                    visible: text.length > 0
                                                    text: lesson.location
                                                }
                                                Body {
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
                width: Math.min(scroll.availableWidth - 2 * window.pageInset, window.twoColumnSettings ? 980 : 720)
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
                    readonly property bool enteringCredentials: !unlocking && !offering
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
                            text: signInCard.unlocking ? qsTr("Gespeicherten Zugang entsperren")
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
                            visible: !signInCard.biometricFirst && !signInCard.enteringCredentials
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
                            text: window.backend.loginError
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
                            visible: signInCard.enteringCredentials
                            text: qsTr("Deine Zugangsdaten werden direkt an dein Schulportal gesendet.")
                        }
                        AppButton {
                            id: signInButton
                            objectName: "portalSignInButton"
                            Layout.fillWidth: true
                            primary: true
                            enabled: !window.backend.loginBusy && !window.backend.biometricsBusy
                                     && (signInCard.unlocking ? (signInCard.biometricFirst || vaultPassphrase.text.length > 0)
                                     : signInCard.saving ? signInCard.secretConfirmed : signInCard.choosing
                                       || (username.text.trim().length > 0 && password.text.length > 0))
                            text: window.backend.loginBusy ? (signInCard.saving ? qsTr("Einrichtung läuft …") : qsTr("Anmeldung läuft …"))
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
                        }

                        SettingsGroup {
                            title: qsTr("Barrierefreiheit")
                            PreferenceSwitch {
                                objectName: "highContrastSwitch"
                                Layout.fillWidth: true
                                text: qsTr("Hoher Kontrast")
                                checked: window.appearance.highContrast
                                onToggled: window.appearance.highContrast = checked
                            }
                            SettingDivider {}
                            PreferenceSwitch {
                                objectName: "reduceMotionSwitch"
                                Layout.fillWidth: true
                                text: qsTr("Bewegung reduzieren")
                                checked: window.appearance.reduceMotion
                                onToggled: window.appearance.reduceMotion = checked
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
                            Body {
                                Layout.fillWidth: true
                                Layout.leftMargin: 8
                                Layout.rightMargin: 8
                                Layout.bottomMargin: 6
                                text: Qt.platform.os === "android" || Qt.platform.os === "ios"
                                    ? qsTr("Prüft deinen Stundenplan alle 5 Minuten, solange die App geöffnet ist und du angemeldet bist.")
                                    : qsTr("Prüft deinen Stundenplan alle 5 Minuten, solange Schulplan läuft und du angemeldet bist.")
                            }
                            SettingDivider {
                                visible: window.backend.backgroundMonitoringAvailable && window.backend.notificationsEnabled
                            }
                            PreferenceSwitch {
                                objectName: "backgroundMonitoring"
                                Layout.fillWidth: true
                                visible: window.backend.backgroundMonitoringAvailable && window.backend.notificationsEnabled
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
                                visible: window.backend.backgroundMonitoringAvailable && window.backend.notificationsEnabled
                                text: !window.backend.hasProvider || window.backend.demoMode
                                    ? qsTr("Melde dich mit deinem Schulkonto an, um die Prüfung im Hintergrund zu starten.")
                                    : Qt.platform.os === "android"
                                        ? qsTr("Ein dauerhafter Android-Hinweis zeigt die laufende Prüfung. Beende sie dort oder entferne Schulplan aus den zuletzt verwendeten Apps.")
                                        : qsTr("Beim Schließen des Fensters bleibt Schulplan in der Systemleiste. Dort kannst du das Fenster öffnen oder die Prüfung beenden.")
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
                            PreferenceSwitch {
                                visible: window.backend.reportingAvailable
                                Layout.fillWidth: true
                                text: qsTr("Fehlerberichte erlauben")
                                checked: window.backend.reportConsent
                                onToggled: window.backend.setReportConsent(checked)
                            }
                            Body {
                                visible: window.backend.reportingAvailable
                                Layout.fillWidth: true
                                Layout.leftMargin: 8
                                Layout.rightMargin: 8
                                Layout.bottomMargin: 8
                                text: qsTr("Beim Senden werden Fehlercode, App-Version und Plattform übertragen. Deine IP-Adresse wird für die Verbindung verarbeitet.")
                            }
                            SettingAction {
                                visible: window.backend.reportConsent
                                enabled: window.backend.canReport
                                text: qsTr("Letzten Fehler melden")
                                onClicked: window.backend.sendReport()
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
