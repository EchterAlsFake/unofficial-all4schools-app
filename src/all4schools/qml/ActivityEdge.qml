pragma ComponentBehavior: Bound

import QtQuick

// Inset strokes and native outline geometry adapted from Porn Fetch.
Item {
    id: edge
    required property bool active
    required property bool reducedMotion
    required property bool animationAllowed
    required property bool highContrast
    required property color accentColor
    property var outline: ({})
    property real cornerRadius: 0
    property real pulse: 0.35
    property bool showing: false
    readonly property int glowWidth: 8
    readonly property int lineWidth: highContrast ? 3 : 1
    readonly property bool hasOutline: outline && outline.width > 0 && outline.height > 0
                                       && outline.corners && outline.corners.length === 4

    onOutlineChanged: outlineCanvas.requestPaint()
    onAccentColorChanged: outlineCanvas.requestPaint()
    onHighContrastChanged: outlineCanvas.requestPaint()

    Accessible.ignored: true
    clip: true
    opacity: showing ? 1 : 0
    visible: opacity > 0

    onActiveChanged: {
        activationDelay.stop()
        if (active)
            activationDelay.start()
        else
            showing = false
    }
    Component.onCompleted: {
        if (active)
            activationDelay.start()
    }

    Timer {
        id: activationDelay
        interval: 280
        onTriggered: edge.showing = edge.active
    }

    Behavior on opacity {
        id: opacityTransition
        enabled: !edge.reducedMotion && edge.animationAllowed
        NumberAnimation { duration: opacityTransition.targetValue === 0 ? 1200 : 240; easing.type: Easing.InOutSine }
    }

    SequentialAnimation on pulse {
        running: edge.showing && !edge.reducedMotion && !edge.highContrast && edge.animationAllowed
        loops: Animation.Infinite
        NumberAnimation { to: 1; duration: 1400; easing.type: Easing.InOutSine }
        NumberAnimation { to: 0.35; duration: 1800; easing.type: Easing.InOutSine }
    }

    function glowOpacity(position: real): real {
        if (position <= 0.625)
            return 1 - 0.15 * position / 0.625
        const tail = (position - 0.625) / 0.375
        return 0.85 * Math.pow(Math.max(0, 1 - tail), 2)
    }

    Item {
        anchors.fill: parent
        opacity: edge.highContrast ? 1 : edge.reducedMotion ? 0.75 : edge.pulse

        Repeater {
            model: edge.highContrast || edge.hasOutline ? 0 : edge.glowWidth
            Rectangle {
                required property int index
                anchors.fill: parent
                anchors.margins: index
                radius: Math.max(0, edge.cornerRadius - index)
                color: "transparent"
                border.width: 1
                border.color: edge.accentColor
                opacity: 0.65 * edge.glowOpacity(index / edge.glowWidth)
            }
        }

        Rectangle {
            anchors.fill: parent
            visible: !edge.hasOutline
            radius: edge.cornerRadius
            color: "transparent"
            border.width: edge.lineWidth
            border.color: edge.accentColor
        }

        Canvas {
            id: outlineCanvas
            anchors.fill: parent
            visible: edge.hasOutline
            onWidthChanged: requestPaint()
            onHeightChanged: requestPaint()
            onVisibleChanged: requestPaint()

            onPaint: {
                const ctx = getContext("2d")
                ctx.reset()
                if (!edge.hasOutline || width <= 0 || height <= 0)
                    return

                const sx = width / edge.outline.width
                const sy = height / edge.outline.height
                const scale = Math.min(sx, sy)
                const corners = edge.outline.corners.map(c => ({x: c.x * sx, y: c.y * sy, radius: c.radius * scale}))
                function stroke(inset, opacity, thickness) {
                    ctx.beginPath()
                    for (let i = 0; i < 4; i++) {
                        const c = corners[i]
                        const r = Math.max(0, c.radius - inset)
                        const x = c.radius > 0 ? c.x : c.x + (i === 0 || i === 3 ? inset : -inset)
                        const y = c.radius > 0 ? c.y : c.y + (i < 2 ? inset : -inset)
                        const angle = Math.PI + i * Math.PI / 2
                        const startX = x + r * Math.cos(angle)
                        const startY = y + r * Math.sin(angle)
                        if (i === 0)
                            ctx.moveTo(startX, startY)
                        else
                            ctx.lineTo(startX, startY)
                        if (r > 0)
                            ctx.arc(x, y, r, angle, angle + Math.PI / 2)
                    }
                    ctx.closePath()
                    ctx.strokeStyle = edge.accentColor
                    ctx.globalAlpha = opacity
                    ctx.lineWidth = thickness
                    ctx.stroke()
                }

                if (!edge.highContrast) {
                    for (let layer = 0; layer < edge.glowWidth; layer++)
                        stroke(layer + 0.5, 0.65 * edge.glowOpacity(layer / edge.glowWidth), 1)
                }
                stroke(edge.lineWidth / 2, 1, edge.lineWidth)
            }
        }
    }
}
