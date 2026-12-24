export function workbenchLocale(...candidates) {
  for (const candidate of candidates) {
    if (typeof candidate !== "string" || !candidate.trim()) continue;
    const locale = candidate.trim().replace(/_/g, "-").split(".")[0];
    if (/^(?:C|POSIX)$/i.test(locale)) return "en-US";
    try {
      const language = new Intl.Locale(locale).language;
      return language === "zh" ? "zh-CN" : "en-US";
    } catch {}
  }
  return "en-US";
}
