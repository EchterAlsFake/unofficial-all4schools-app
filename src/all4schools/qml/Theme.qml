import QtQuick

QtObject {
    required property bool dark
    required property bool highContrast
    property string accentChoice: "purple"

    function primaryColors(choice: string): var {
        // Fill, hover, pressed. The same roles are used for the labeled swatches.
        switch (choice) {
        case "blue":
            return highContrast ? (dark ? ["#d0e4ff", "#e1efff", "#b4d3fa"] : ["#12396a", "#10305a", "#0c2546"])
                                : (dark ? ["#adcaff", "#bfd7ff", "#9abbf4"] : ["#2459a6", "#214e92", "#19427e"])
        case "teal":
            return highContrast ? (dark ? ["#bcf8e8", "#d3fff2", "#a0e5d4"] : ["#004c42", "#004038", "#00352e"])
                                : (dark ? ["#9cdccc", "#b0eadb", "#8bcbb9"] : ["#00665a", "#00594f", "#004e45"])
        default:
            return highContrast ? (dark ? ["#ead9ff", "#f3eaff", "#dbc5fa"] : ["#41206e", "#37175f", "#2d134b"])
                                : (dark ? ["#c6b6f5", "#d4c3fa", "#bba4ee"] : ["#6038a5", "#553391", "#4c2787"])
        }
    }

    readonly property var primary: primaryColors(accentChoice)
    readonly property string defaultSubjectColor: qsTr("Standard")
    readonly property var subjectColors: [
        { value: "red", title: qsTr("Rot"), ink: dark ? "#ff9ca7" : "#ad293c" },
        { value: "orange", title: qsTr("Orange"), ink: dark ? "#ffa66b" : "#9c420d" },
        { value: "gold", title: qsTr("Gold"), ink: dark ? "#eaca54" : "#775d00" },
        { value: "green", title: qsTr("Grün"), ink: dark ? "#a4d77d" : "#2b6b32" },
        { value: "teal", title: qsTr("Petrol"), ink: dark ? "#68d8c6" : "#006b66" },
        { value: "blue", title: qsTr("Blau"), ink: dark ? "#87b7fc" : "#255ca6" },
        { value: "purple", title: qsTr("Violett"), ink: dark ? "#c5a6fa" : "#623aae" },
        { value: "pink", title: qsTr("Rosa"), ink: dark ? "#f1a0d4" : "#a13577" }
    ]

    function subjectColor(choice: string): var {
        return subjectColors.find(color => color.value === choice)
            || { value: "", title: defaultSubjectColor, ink: "transparent" }
    }

    readonly property color paper: highContrast ? (dark ? "#000000" : "#ffffff")
                                               : (dark ? "#15171b" : "#f6f7f9")
    readonly property color card: highContrast ? paper : (dark ? "#1e2228" : "#ffffff")
    readonly property color ink: highContrast ? (dark ? "#ffffff" : "#000000")
                                             : (dark ? "#f2f3f5" : "#1c2028")
    readonly property color muted: highContrast ? ink : (dark ? "#b7bec8" : "#505863")
    readonly property color line: highContrast ? ink : (dark ? "#929ba8" : "#616976")
    readonly property color divider: highContrast ? line : (dark ? "#353b44" : "#dfe3e9")
    readonly property color accent: primary[0]
    readonly property color accentInk: dark ? "#141821" : "#ffffff"
    readonly property color accentHover: primary[1]
    readonly property color accentPressed: primary[2]
    readonly property color hover: highContrast ? selection : (dark ? "#272c33" : "#f0f2f5")
    readonly property color selection: highContrast ? (dark ? "#252525" : "#ececec")
                                                   : (dark ? "#303741" : "#e7ebf0")
    readonly property color successInk: highContrast ? (dark ? "#b4fac8" : "#174924")
                                                     : (dark ? "#8dd7a6" : "#226136")
    readonly property color cancelledInk: highContrast ? (dark ? "#ffb5ba" : "#710d29")
                                                       : (dark ? "#ffb8c6" : "#8e2341")
    readonly property color cancelledSurface: highContrast ? card : (dark ? "#39262d" : "#fcebf0")
    readonly property color changedInk: highContrast ? (dark ? "#ffe899" : "#573000")
                                                     : (dark ? "#ffdb92" : "#784207")
    readonly property color changedSurface: highContrast ? card : (dark ? "#372e20" : "#fbf0dc")
}
