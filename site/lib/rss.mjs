const xml = (value) => String(value ?? "")
  .replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\uFFFE\uFFFF]/g, "")
  .replace(/[<>&"']/g, (char) => ({
    "<": "&lt;", ">": "&gt;", "&": "&amp;", '"': "&quot;", "'": "&apos;",
  })[char]);

const timestamp = (value) => {
  const parsed = Date.parse(value);
  return Number.isFinite(parsed) ? parsed : Number.NEGATIVE_INFINITY;
};

export function renderFeed({ title, link, self, description, entries, articleUrl, sourceTitle }) {
  const rows = [...entries].sort((a, b) =>
    timestamp(b.first_published) - timestamp(a.first_published) ||
    String(b.first_published ?? "").localeCompare(String(a.first_published ?? "")) ||
    a.id.localeCompare(b.id));
  const items = rows.map((item) => [
    "    <item>",
    `      <title>${xml(item.title)}</title>`,
    `      <link>${xml(articleUrl(item))}</link>`,
    `      <guid isPermaLink="false">urn:azhou:source-library:${item.id}</guid>`,
    `      <pubDate>${new Date(item.first_published).toUTCString()}</pubDate>`,
    `      <category>${xml(sourceTitle(item))}</category>`,
    `      <description>${xml(item.note)}</description>`,
    "    </item>",
  ].join("\n"));
  return [
    '<?xml version="1.0" encoding="utf-8"?>',
    '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
    "  <channel>",
    `    <title>${xml(title)}</title>`,
    `    <link>${xml(link)}</link>`,
    `    <description>${xml(description)}</description>`,
    `    <atom:link href="${xml(self)}" rel="self" type="application/rss+xml"/>`,
    ...items,
    "  </channel>",
    "</rss>",
    "",
  ].join("\n");
}
