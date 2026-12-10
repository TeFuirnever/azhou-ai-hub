import CoreGraphics
import CursorPendantMotion
import Testing

@Test func followsWithFortyMillisecondEaseOut() {
    let screen = CGRect(x: 0, y: 0, width: 1200, height: 800)
    let start = CGPoint(x: 400, y: 300)
    let end = CGPoint(x: 500, y: 300)
    var motion = PendantMotion(pointer: start, screen: screen, time: 0)

    #expect(motion.update(pointer: start, time: 0).pivot.x == 438)
    #expect(motion.update(pointer: end, time: 0).pivot.x == 438)
    let halfway = motion.update(pointer: end, time: 0.020)

    #expect(abs(halfway.pivot.x - 506.46) < 0.05)
    #expect(motion.update(pointer: end, time: 0.040).pivot.x == 538)
}

@Test func swingUsesTheChosenReturnSpeedAndSettles() {
    let screen = CGRect(x: 0, y: 0, width: 3000, height: 800)
    let start = CGPoint(x: 200, y: 300)
    let end = CGPoint(x: 350, y: 300)
    var motion = PendantMotion(pointer: start, screen: screen, time: 0)

    #expect(motion.update(pointer: end, time: 0.016).angle == 0)
    let angle = motion.update(pointer: end, time: 0.032).angle

    #expect(abs(angle - (-2.326)) < 0.01)
    var peak = abs(angle)
    for frame in 3..<24 {
        let pointer = CGPoint(x: 200 + 100 * frame, y: 300)
        peak = max(peak, abs(motion.update(pointer: pointer, time: Double(frame) * 0.016).angle))
    }
    #expect(peak == 20)
    let last = CGPoint(x: 2500, y: 300)
    for frame in 24..<180 {
        _ = motion.update(pointer: last, time: Double(frame) * 0.016)
    }
    #expect(motion.update(pointer: last, time: 2.9).angle == 0)
}

@Test func flipsInsideAnOffsetDisplay() {
    let screen = CGRect(x: -1600, y: -300, width: 1600, height: 900)
    let pointer = CGPoint(x: -3, y: -294)
    var motion = PendantMotion(pointer: pointer, screen: screen, time: 0)
    let pose = motion.update(pointer: pointer, time: 0)

    #expect(pose.pivot.x < pointer.x)
    #expect(pose.pivot.y > pointer.y)
    #expect(screen.contains(pose.pivot))
}

@Test func reversingVisibilityStartsAtTheVisibleOpacity() {
    var visibility = PendantVisibility()
    visibility.setVisible(true, at: 0)
    let halfOpen = visibility.opacity(at: 0.080)
    #expect(halfOpen > 0.9 && halfOpen < 1)

    visibility.setVisible(false, at: 0.080)
    #expect(visibility.opacity(at: 0.080) == halfOpen)
    let closing = visibility.opacity(at: 0.160)

    visibility.setVisible(true, at: 0.160)
    #expect(visibility.opacity(at: 0.160) == closing)
    #expect(visibility.opacity(at: 0.321) == 1)
}

@Test func ownsTheTopPixelAndStackedDisplaySeam() {
    let upper = CGRect(x: 0, y: 0, width: 1512, height: 982)
    let lower = CGRect(x: 0, y: -900, width: 1512, height: 900)
    let topPixel = CGPoint(x: 100, y: 982)
    let seam = CGPoint(x: 100, y: 0)

    #expect(PendantMotion.screenContains(topPixel, on: upper))
    #expect(!PendantMotion.screenContains(seam, on: upper))
    #expect(PendantMotion.screenContains(seam, on: lower))
    #expect(!PendantMotion.screenContains(CGPoint(x: 1512, y: 982), on: upper))
}

@Test func edgePlacementSlidesAndDoesNotOscillateAcrossTheSwitch() {
    let screen = CGRect(x: 0, y: 0, width: 400, height: 300)
    var motion = PendantMotion(pointer: CGPoint(x: 320, y: 150), screen: screen, time: 0)
    func settled(_ x: CGFloat, _ time: Double, _ motion: inout PendantMotion) -> CGPoint {
        let pointer = CGPoint(x: x, y: 150)
        _ = motion.update(pointer: pointer, time: time)
        return motion.update(pointer: pointer, time: time + 0.041).pivot
    }
    #expect(settled(330, 0.1, &motion).x == 366)
    #expect(settled(345, 0.2, &motion).x == 366)
    _ = motion.update(pointer: CGPoint(x: 347, y: 150), time: 0.3)
    let halfway = motion.update(pointer: CGPoint(x: 347, y: 150), time: 0.32).pivot.x
    #expect(halfway < 366 && halfway > 309)
    #expect(motion.update(pointer: CGPoint(x: 347, y: 150), time: 0.34).pivot.x == 309)
    #expect(settled(344, 0.4, &motion).x == 306)
    #expect(settled(338, 0.5, &motion).x == 366)
}

@Test func verticalEdgeSlidesAndReturnsOnlyWithExtraRoom() {
    let screen = CGRect(x: 0, y: 0, width: 400, height: 300)
    var motion = PendantMotion(pointer: CGPoint(x: 150, y: 100), screen: screen, time: 0)
    func settled(_ y: CGFloat, _ time: Double, _ motion: inout PendantMotion) -> CGPoint {
        let pointer = CGPoint(x: 150, y: y)
        _ = motion.update(pointer: pointer, time: time)
        return motion.update(pointer: pointer, time: time + 0.041).pivot
    }
    #expect(settled(62, 0.1, &motion).y == 52)
    #expect(settled(55, 0.2, &motion).y == 121)
    #expect(settled(60, 0.3, &motion).y == 126)
    #expect(settled(64, 0.4, &motion).y == 52)
}

@Test func reactionsBlinkOnlyAtRestAndHugOnlyAfterDragging() {
    let start = CGPoint(x: 50, y: 50)
    var reaction = PendantReaction(pointer: start, time: 0)
    #expect(reaction.update(pointer: start, pressed: false, time: 1.49) == .idle)
    #expect(reaction.update(pointer: start, pressed: false, time: 1.5) == .blink)
    #expect(reaction.update(pointer: start, pressed: false, time: 1.63) == .idle)
    #expect(reaction.update(pointer: start, pressed: false, time: 5.5) == .blink)
    #expect(reaction.update(pointer: start, pressed: false, time: 5.63) == .idle)
    #expect(reaction.update(pointer: start, pressed: true, time: 6) == .idle)
    #expect(reaction.update(pointer: start, pressed: false, time: 6.1) == .idle)
    let moved = CGPoint(x: 56, y: 50)
    #expect(reaction.update(pointer: start, pressed: true, time: 8) == .idle)
    #expect(reaction.update(pointer: moved, pressed: true, time: 8.1) == .idle)
    #expect(reaction.update(pointer: moved, pressed: false, time: 8.2) == .hug)
    #expect(reaction.update(pointer: CGPoint(x: 57, y: 50), pressed: false, time: 8.3) == .hug)
    #expect(reaction.update(pointer: moved, pressed: true, time: 8.4) == .idle)
    #expect(reaction.update(pointer: moved, pressed: false, time: 8.5) == .idle)
    #expect(reaction.update(pointer: moved, pressed: false, time: 8.71) == .idle)
    #expect(reaction.update(pointer: moved, pressed: false, time: 10) == .blink)
}

@Test func dragCanBeDetectedFromTheReleaseSample() {
    let start = CGPoint(x: 50, y: 50)
    var reaction = PendantReaction(pointer: start, time: 0)
    _ = reaction.update(pointer: start, pressed: true, time: 1)
    #expect(reaction.update(pointer: CGPoint(x: 55, y: 50), pressed: false, time: 1.1) == .hug)
}

@Test func bottomEdgeRemainsInsideScreen() {
    let screen = CGRect(x: 0, y: 0, width: 1200, height: 800)
    #expect(PendantMotion.screenContains(CGPoint(x: 200, y: screen.minY), on: screen))
    #expect(PendantMotion.screenContains(CGPoint(x: screen.minX, y: screen.minY), on: screen))
    #expect(!PendantMotion.screenContains(CGPoint(x: 200, y: screen.minY - 0.5), on: screen))
}
