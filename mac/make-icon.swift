// Renders the app icon as a 1024 px PNG: a dark rounded square with a rising bar chart and a check mark.
import AppKit

let size: CGFloat = 1024
let image = NSImage(size: NSSize(width: size, height: size))
image.lockFocus()
let rect = NSRect(x: 100, y: 100, width: 824, height: 824)
let bg = NSBezierPath(roundedRect: rect, xRadius: 185, yRadius: 185)
NSGradient(starting: NSColor(red: 0.13, green: 0.14, blue: 0.18, alpha: 1), ending: NSColor(red: 0.07, green: 0.07, blue: 0.09, alpha: 1))!.draw(in: bg, angle: -90)
let blue = NSColor(red: 0.42, green: 0.66, blue: 1, alpha: 1)
for (i, h) in [180.0, 290.0, 400.0].enumerated() {
    blue.withAlphaComponent(0.35 + 0.25 * Double(i)).setFill()
    NSBezierPath(roundedRect: NSRect(x: 250 + Double(i) * 150, y: 280, width: 110, height: h), xRadius: 26, yRadius: 26).fill()
}
let check = NSBezierPath()
check.move(to: NSPoint(x: 560, y: 640))
check.line(to: NSPoint(x: 650, y: 550))
check.line(to: NSPoint(x: 800, y: 740))
check.lineWidth = 56
check.lineCapStyle = .round
check.lineJoinStyle = .round
NSColor(red: 0.91, green: 0.76, blue: 0.35, alpha: 1).setStroke()
check.stroke()
image.unlockFocus()
let rep = NSBitmapImageRep(data: image.tiffRepresentation!)!
try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
