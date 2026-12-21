// swift drag.swift X1 Y1 X2 Y2: an OS-level mouse drag (CGEvent), in global screen points.
// Posting needs the Accessibility grant for the calling app; without it macOS drops the events.
import CoreGraphics
import Foundation
let a = CommandLine.arguments.dropFirst().compactMap { Double($0) }
let from = CGPoint(x: a[0], y: a[1]), to = CGPoint(x: a[2], y: a[3])
func post(_ t: CGEventType, _ p: CGPoint) {
    CGEvent(mouseEventSource: nil, mouseType: t, mouseCursorPosition: p, mouseButton: .left)?.post(tap: .cghidEventTap)
    usleep(60_000)
}
post(.mouseMoved, from)
post(.leftMouseDown, from)
for i in 1...20 {
    let f = Double(i) / 20
    post(.leftMouseDragged, CGPoint(x: from.x + (to.x - from.x) * f, y: from.y + (to.y - from.y) * f))
}
usleep(400_000)
post(.leftMouseUp, to)
print("posted drag \(from) -> \(to); AXIsProcessTrusted unknown from CoreGraphics alone")
