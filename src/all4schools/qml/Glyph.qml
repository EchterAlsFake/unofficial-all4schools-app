import QtQuick

Canvas {
    id: glyph
    required property string name
    required property color ink
    implicitWidth: 20
    implicitHeight: 20
    Accessible.ignored: true

    onNameChanged: requestPaint()
    onInkChanged: requestPaint()
    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        ctx.scale(width / 24, height / 24)
        ctx.strokeStyle = ink
        ctx.lineWidth = 1.7
        ctx.lineCap = "round"
        ctx.lineJoin = "round"
        ctx.beginPath()
        switch (name) {
        case "calendar":
            ctx.roundedRect(3, 5, 18, 16, 3, 3)
            ctx.moveTo(3, 10); ctx.lineTo(21, 10)
            ctx.moveTo(8, 3); ctx.lineTo(8, 7)
            ctx.moveTo(16, 3); ctx.lineTo(16, 7)
            break
        case "grades":
            ctx.roundedRect(5, 3, 14, 18, 2, 2)
            ctx.moveTo(9, 8); ctx.lineTo(15, 8)
            ctx.moveTo(9, 12); ctx.lineTo(15, 12)
            ctx.moveTo(9, 16); ctx.lineTo(13, 16)
            break
        case "absences":
            ctx.roundedRect(4, 5, 16, 16, 2, 2)
            ctx.roundedRect(8, 3, 8, 4, 1, 1)
            ctx.moveTo(8, 12); ctx.lineTo(16, 12)
            ctx.moveTo(8, 16); ctx.lineTo(13, 16)
            break
        case "lab":
            ctx.moveTo(9, 3); ctx.lineTo(15, 3)
            ctx.moveTo(10, 3); ctx.lineTo(10, 9); ctx.lineTo(4.5, 18)
            ctx.quadraticCurveTo(3.5, 21, 6, 21); ctx.lineTo(18, 21)
            ctx.quadraticCurveTo(20.5, 21, 19.5, 18); ctx.lineTo(14, 9); ctx.lineTo(14, 3)
            ctx.moveTo(7.5, 14); ctx.lineTo(16.5, 14)
            break
        case "account":
            ctx.arc(12, 8, 3.5, 0, Math.PI * 2)
            ctx.moveTo(5, 20); ctx.bezierCurveTo(5, 12, 19, 12, 19, 20)
            break
        case "settings":
            ctx.moveTo(4, 7); ctx.lineTo(20, 7)
            ctx.moveTo(4, 17); ctx.lineTo(20, 17)
            ctx.moveTo(9, 4); ctx.lineTo(9, 10)
            ctx.moveTo(15, 14); ctx.lineTo(15, 20)
            break
        case "back":
            ctx.moveTo(15, 5); ctx.lineTo(8, 12); ctx.lineTo(15, 19)
            break
        case "next":
            ctx.moveTo(9, 5); ctx.lineTo(16, 12); ctx.lineTo(9, 19)
            break
        case "external":
            ctx.moveTo(13, 5); ctx.lineTo(19, 5); ctx.lineTo(19, 11)
            ctx.moveTo(19, 5); ctx.lineTo(10, 14)
            ctx.moveTo(10, 6); ctx.lineTo(5, 6); ctx.lineTo(5, 19)
            ctx.lineTo(18, 19); ctx.lineTo(18, 14)
            break
        }
        ctx.stroke()
    }
}
