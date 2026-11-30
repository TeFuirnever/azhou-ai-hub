const back = document.querySelector("[data-catalog-return]");
const list = document.querySelector("[data-catalog-list]");
const catalog = back?.dataset.catalogReturn ?? list?.dataset.catalogList;
const language = document.getElementById("switch-language");
const transferKey = `hub-${catalog}-reading-context`;
const draftKey = `hub-${catalog}-language-draft`;
const focusKey = `hub-${catalog}-return-focus`;
const historyKey = `${catalog}Return`;

const sameTab = (event) =>
  event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey;
const withoutHash = (url) => url.split("#")[0];

function sendContext(target, context) {
  try {
    sessionStorage.setItem(transferKey, JSON.stringify({ from: location.href, to: target.href, context }));
  } catch {}
}

function receiveContext() {
  try {
    const transfer = JSON.parse(sessionStorage.getItem(transferKey));
    if (transfer?.to !== location.href) return;
    sessionStorage.removeItem(transferKey);
    if (withoutHash(transfer.from) === withoutHash(document.referrer)) return transfer.context;
  } catch {}
}

function trackGuideLinks() {
  if (!list) return;
  list.addEventListener("click", event => {
    const link = event.target.closest("[data-catalog-link]");
    if (!link || !sameTab(event)) return;
    sendContext(link, {
      listing: location.href,
      entryKey: window.navigation?.currentEntry?.key,
      entryId: link.closest("[data-entry-id]").dataset.entryId,
      returnToListingLocale: link.hasAttribute("data-return-to-listing-locale"),
      draft: document.getElementById(list.dataset.query)?.value,
      undo: list.dataset.undo ? history.state?.[list.dataset.undo] : undefined,
    });
  });

  function restoreFocus() {
    let context;
    try {
      context = JSON.parse(sessionStorage.getItem(focusKey));
      if (context?.target !== location.href) return;
      sessionStorage.removeItem(focusKey);
    } catch { return; }
    if (typeof context.entryId !== "string") return;
    const focusResult = () => {
      if (document.activeElement !== document.body && document.activeElement !== document.documentElement) return;
      list.querySelector(`[data-entry-id="${CSS.escape(context.entryId)}"] [data-catalog-link]`)?.focus();
    };
    if (list.getAttribute("aria-busy") !== "true") {
      focusResult();
      return;
    }
    const observer = new MutationObserver(() => {
      if (list.getAttribute("aria-busy") === "true") return;
      observer.disconnect();
      focusResult();
    });
    observer.observe(list, { attributes: true, attributeFilter: ["aria-busy"] });
  }
  const restoreAfterNavigation = () => requestAnimationFrame(restoreFocus);
  if (document.readyState === "complete") restoreAfterNavigation();
  window.addEventListener("pageshow", restoreAfterNavigation);
}

function guideReturn() {
  const root = new URL(back.href);
  const otherRoot = new URL(back.dataset.otherCatalog, root);

  function listing(value) {
    let url;
    try { url = new URL(value); } catch { return; }
    if (url.origin !== root.origin) return;
    for (const base of [root, otherRoot]) {
      if (!url.pathname.startsWith(base.pathname)) continue;
      const relative = url.pathname.slice(base.pathname.length);
      if (!relative || (back.dataset.sourceLabel && /^sources\/[a-z0-9-]+\/$/.test(relative))) return { url, relative, base };
    }
  }

  const saved = receiveContext() ?? history.state?.[historyKey];
  const origin = listing(saved?.listing);
  const referrerListing = listing(document.referrer);
  const source = origin ?? referrerListing;
  if (!source) return;

  const context = origin ? saved : { listing: source.url.href, returnToListingLocale: source.base.href !== root.href };
  const target = new URL(source.relative, context.returnToListingLocale ? source.base : root);
  target.search = source.url.search;
  target.hash = source.url.hash;
  back.href = target.href;
  if (source.relative) back.textContent = back.dataset.sourceLabel;
  else if (target.search) back.textContent = back.dataset.resultsLabel;
  const keepContext = () => {
    try { history.replaceState({ ...history.state, [historyKey]: context }, ""); } catch {}
  };
  keepContext();
  window.addEventListener("hashchange", keepContext);

  function restoreDraft() {
    if (typeof context.draft !== "string") return;
    try {
      sessionStorage.setItem(draftKey, JSON.stringify({ target: target.href, draft: context.draft, undo: context.undo }));
    } catch {}
  }

  back.addEventListener("click", event => {
    if (!sameTab(event)) return;
    const navigation = window.navigation;
    const index = navigation?.currentEntry?.index;
    const entries = navigation?.entries() ?? [];
    let previous = entries.find(entry =>
      entry.key === context.entryKey && entry.url === target.href && entry.index < index);
    if (!context.entryKey && referrerListing?.url.pathname === target.pathname) {
      previous = entries.find(entry => entry.index === index - 1 && entry.url &&
        withoutHash(entry.url) === withoutHash(target.href));
    }
    if (typeof context.entryId === "string") {
      try {
        sessionStorage.setItem(focusKey, JSON.stringify({
          target: previous?.url ?? target.href,
          entryId: context.entryId,
        }));
      } catch {}
    }
    if (!previous) {
      restoreDraft();
      return;
    }
    event.preventDefault();
    navigation.traverseTo(previous.key).committed.catch(() => {
      restoreDraft();
      location.assign(target.href);
    });
  });
  for (const link of [language, ...document.querySelectorAll("[data-reading-view]")]) {
    link.addEventListener("click", event => {
      if (sameTab(event)) sendContext(link, link === language ? { ...context, returnToListingLocale: false } : context);
    });
  }
}

if (back) guideReturn();
else trackGuideLinks();
