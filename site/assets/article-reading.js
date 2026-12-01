const toc = document.querySelector(".article-toc");
const summary = toc?.querySelector("summary");
const wide = matchMedia("(min-width: 62rem)");
const chapterLinks = [...(toc?.querySelectorAll("a") ?? [])];
const chapters = chapterLinks.map(link => ({
  link, heading: document.getElementById(decodeURIComponent(link.hash.slice(1))),
}));

function syncToc() {
  if (!wide.matches && toc.open && toc.contains(document.activeElement)) {
    summary.focus({ preventScroll: true });
  }
  toc.open = wide.matches;
}

if (toc) {
  syncToc();
  wide.addEventListener("change", syncToc);
}

const views = [...document.querySelectorAll("[data-reading-view]")];
const readingNav = document.querySelector(".reading-views");
const language = document.getElementById("switch-language");

function chapterAtReadingLine(preferVisibleAnchor = false) {
  const stickyReading = readingNav && getComputedStyle(readingNav).position === "sticky" ? readingNav : null;
  const header = stickyReading ?? document.querySelector(".site-head");
  const edge = Math.max(0, header.getBoundingClientRect().bottom);
  if (preferVisibleAnchor) {
    const selected = chapters.find(({ link }) => link.hash === location.hash);
    const top = selected?.heading?.getBoundingClientRect().top;
    if (top >= edge - 2 && top < innerHeight) return selected;
  }
  const line = Math.max(edge + 64, 128);
  return chapters.findLast(({ heading }) => heading && heading.getBoundingClientRect().top <= line);
}

let currentMarkedLink = null;
function markChapter(activeChapter) {
  const chapter = activeChapter === undefined
    ? (chapters.find(({ link }) => link.hash === location.hash) ?? chapterAtReadingLine(true))
    : activeChapter;
  const nextLink = chapter?.link ?? null;
  if (nextLink === currentMarkedLink) return;
  currentMarkedLink?.removeAttribute("aria-current");
  nextLink?.setAttribute("aria-current", "location");
  currentMarkedLink = nextLink;
}

markChapter();
window.addEventListener("hashchange", () => markChapter());

function updateReadingLinks() {
  const chapter = chapterAtReadingLine(true);
  for (const view of views) view.hash = chapter?.link.hash ?? "";
}

if (toc) {
  let lastChapter;
  let scrollFrame = 0;
  window.addEventListener("scroll", () => {
    if (scrollFrame) return;
    scrollFrame = requestAnimationFrame(() => {
      scrollFrame = 0;
      const visible = chapterAtReadingLine(true);
      lastChapter = chapterAtReadingLine() ?? lastChapter;
      markChapter(visible);
    });
  }, { passive: true });
  language.addEventListener("click", () => {
    const subsection = [...document.querySelectorAll(".reading-body [id]:not(h2)")]
      .find(element => `#${encodeURIComponent(element.id)}` === location.hash);
    const top = subsection?.getBoundingClientRect().top;
    if (top >= 0 && top < innerHeight) return;
    const chapter = chapterAtReadingLine() ?? lastChapter;
    if (chapter) language.hash = chapter.link.hash;
  }, { capture: true });
}

if (readingNav) {
  updateReadingLinks();
  readingNav.addEventListener("focusin", updateReadingLinks);
  readingNav.addEventListener("pointerdown", updateReadingLinks);
  readingNav.addEventListener("click", updateReadingLinks, { capture: true });
}

const essay = document.querySelector(".article-essay");
if (essay) {
  const key = `hub-library-essay:${essay.dataset.articleId}`;
  try {
    essay.open = sessionStorage.getItem(key) === "1";
  } catch {}
  essay.addEventListener("toggle", () => {
    try {
      if (essay.open) sessionStorage.setItem(key, "1");
      else sessionStorage.removeItem(key);
    } catch {}
  });
}
