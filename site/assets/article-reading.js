const toc = document.querySelector(".article-toc");
const summary = toc.querySelector("summary");
const wide = matchMedia("(min-width: 62rem)");
const chapterLinks = [...toc.querySelectorAll("a")];
const chapters = chapterLinks.map(link => ({
  link, heading: document.getElementById(decodeURIComponent(link.hash.slice(1))),
}));

function syncToc() {
  if (!wide.matches && toc.open && toc.contains(document.activeElement)) {
    summary.focus({ preventScroll: true });
  }
  toc.open = wide.matches;
}

syncToc();
wide.addEventListener("change", syncToc);
summary.addEventListener("click", () => wide.removeEventListener("change", syncToc));

function markChapter() {
  for (const { link } of chapters) {
    if (link.hash === location.hash) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  }
}

markChapter();
window.addEventListener("hashchange", markChapter);

const views = [...document.querySelectorAll("[data-reading-view]")];
const readingNav = document.querySelector(".reading-views");
const language = document.getElementById("switch-language");

function chapterAtReadingLine() {
  const header = readingNav ?? document.querySelector(".site-head");
  const edge = header.getBoundingClientRect().bottom;
  const selected = chapters.find(({ link }) => link.hash === location.hash);
  const selectedTop = selected?.heading?.getBoundingClientRect().top;
  if (selectedTop >= edge - 2 && selectedTop < innerHeight) return selected;
  const line = edge + 48;
  return chapters.findLast(({ heading }) => heading && heading.getBoundingClientRect().top <= line);
}

function updateReadingLinks() {
  const chapter = chapterAtReadingLine();
  for (const view of views) view.hash = chapter?.link.hash ?? "";
}

language.addEventListener("click", () => {
  if (!location.hash) language.hash = chapterAtReadingLine()?.link.hash ?? "";
}, { capture: true });

if (readingNav) {
  updateReadingLinks();
  readingNav.addEventListener("focusin", updateReadingLinks);
  readingNav.addEventListener("pointerdown", updateReadingLinks);
  readingNav.addEventListener("click", updateReadingLinks, { capture: true });
}
