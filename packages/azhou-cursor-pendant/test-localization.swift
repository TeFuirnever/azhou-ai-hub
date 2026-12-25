import Foundation

let args = CommandLine.arguments
precondition(args.count >= 2, "Usage: AzhouCursorPendant <en|zh-Hans> -AppleLanguages '(language)'")
let bundle = Bundle.main
let expected = args[1]
let english = [
    "Azhou Cursor Pendant": "Azhou Cursor Pendant",
    "Pause Following": "Pause Following",
    "Quit Azhou Cursor Pendant": "Quit Azhou Cursor Pendant",
    "Reduce Motion is enabled": "Reduce Motion is enabled",
    "Resume Following": "Resume Following",
]
let chinese = [
    "Azhou Cursor Pendant": "阿舟跟随挂件",
    "Pause Following": "暂停跟随",
    "Quit Azhou Cursor Pendant": "退出阿舟跟随挂件",
    "Reduce Motion is enabled": "系统已开启「减少动态效果」",
    "Resume Following": "恢复跟随",
]
let strings = expected == "zh-Hans" ? chinese : english
precondition(bundle.bundleIdentifier == "lab.azhou.cursor-pendant")
precondition(bundle.object(forInfoDictionaryKey: "CFBundleExecutable") as? String == "AzhouCursorPendant")
precondition(bundle.preferredLocalizations.first == expected, "Expected \(expected); got \(bundle.preferredLocalizations)")
precondition(bundle.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String == strings["Azhou Cursor Pendant"])
for (key, value) in strings {
    precondition(NSLocalizedString(key, comment: "") == value, "Wrong translation for \(key)")
}
print("PASS \(Locale.preferredLanguages) -> \(expected): menu, accessibility and display-name copy")
