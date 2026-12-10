const form = document.querySelector("#library-search");
const results = document.querySelector("#library-results");
const status = document.querySelector("#library-status");
const title = document.querySelector("#results-title");
const entries = JSON.parse(document.querySelector("#library-data").textContent);
const byId = new Map(entries.map((entry) => [entry.id, entry]));
const rows = new Map(Array.from(results.children, (row) => [row.dataset.entryId, row]));
const resultLinks = new Map(Array.from(rows, ([id, row]) => {
  const link = row.querySelector("[data-catalog-link]");
  return [id, { link, path: link.getAttribute("href") }];
}));
const zh = form.dataset.locale === "zh";
const listRoot = zh ? "/zh/library/" : "/library/";
const sitePrefix = new URL(form.getAttribute("action"), location.href).pathname.slice(0, -listRoot.length);
const query = form.elements.namedItem("q");
const endDate = form.elements.namedItem("to");
const filterDetails = document.getElementById("library-filter-details");
const reset = document.getElementById("library-reset");
const filterNames = ["source", "kind", "from", "to"];
const languageLink = document.getElementById("switch-language");
const languageDraftKey = "hub-library-language-draft";
let appliedQuery = "";
let cleared;
let sequence = 0;
let indexReady;
let pending;

const normalize = (text) => String(text ?? "").normalize("NFKC").trim().toLocaleLowerCase();

function renderResults(matches) {
  const focused = results.contains(document.activeElement) ? document.activeElement : null;
  const focusedId = focused?.closest("[data-entry-id]")?.dataset.entryId;
  for (const row of Array.from(results.children)) {
    if (!matches.has(row.dataset.entryId)) row.remove();
  }
  let position = results.firstElementChild;
  for (const [id, match] of matches) {
    const row = rows.get(id);
    const { link, path } = resultLinks.get(id);
    const text = match.excerpt;
    link.setAttribute("href", match.path ? sitePrefix + match.path : path);
    link.toggleAttribute("data-return-to-listing-locale", Boolean(match.path) && match.locale !== form.dataset.locale);
    const existing = row.querySelector("[data-excerpt]");
    if (text && !existing) {
      const excerpt = document.createElement("p");
      excerpt.dataset.excerpt = "";
      excerpt.textContent = text;
      row.append(excerpt);
    } else if (text && existing.textContent !== text) {
      existing.textContent = text;
    } else if (!text) {
      existing?.remove();
    }
    if (row === position) {
      position = row.nextElementSibling;
    } else if (row.parentNode === results && typeof results.moveBefore === "function") {
      results.moveBefore(row, position);
    } else {
      results.insertBefore(row, position);
    }
  }
  if (focused && document.activeElement !== focused) {
    if (matches.has(focusedId)) focused.focus({ preventScroll: true });
    else query.focus({ preventScroll: true });
  }
}

function loadIndex() {
  indexReady ??= import(form.dataset.index).then(async (index) => {
    await index.options({ language: "zh" });
    return index;
  }).catch((error) => {
    indexReady = undefined;
    throw error;
  });
  return indexReady;
}

function setStatus(text, state = "") {
  status.dataset.state = state;
  if (status.textContent !== text) status.textContent = text;
}

function filterValues() {
  return filterNames.map(name => form.elements.namedItem(name).value);
}

function restoreFilters(values) {
  filterNames.forEach((name, index) => {
    form.elements.namedItem(name).value = values[index] ?? "";
  });
}

function syncReset() {
  const label = cleared ? reset.dataset.undo : reset.dataset.clear;
  if (reset.textContent !== label) reset.textContent = label;
  reset.hidden = !cleared && !query.value && !appliedQuery && !filterValues().some(Boolean);
  if (reset.hidden && document.activeElement === reset) query.focus({ preventScroll: true });
}

function rememberDraft() {
  const draft = query.value;
  const state = history.state;
  if (draft === (state?.librarySearchDraft ?? appliedQuery) && state?.librarySearchUndo === cleared) return;
  try {
    history.replaceState({ ...state, librarySearchDraft: draft, librarySearchUndo: cleared }, "");
  } catch (error) {
    if (error.name !== "SecurityError") throw error;
  }
}

languageLink.addEventListener("click", (event) => {
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  try {
    sessionStorage.setItem(languageDraftKey, JSON.stringify({ target: languageLink.href, draft: query.value, undo: cleared }));
  } catch {}
});

function readLanguageDraft() {
  try {
    const transfer = JSON.parse(sessionStorage.getItem(languageDraftKey));
    sessionStorage.removeItem(languageDraftKey);
    if (transfer?.target === location.href) return transfer;
  } catch {}
}

async function search(updateUrl = true) {
  const current = ++sequence;
  clearTimeout(pending);
  const term = normalize(appliedQuery);
  const filters = filterValues();
  const [source, kind, from, to] = filters;
  syncReset();
  if (from && to && from > to) {
    rememberDraft();
    endDate.setAttribute("aria-invalid", "true");
    endDate.setAttribute("aria-describedby", status.id);
    results.removeAttribute("aria-busy");
    setStatus(zh ? "结束日期须在起始日期当日或之后。" :
      "Choose an end date on or after the start date.", "error");
    return;
  }
  endDate.removeAttribute("aria-invalid");
  endDate.removeAttribute("aria-describedby");
  const filtered = term || source || kind || from || to;
  const eligible = (entry) => entry && rows.has(entry.id) && (!source || entry.sources.includes(source)) &&
    (!kind || entry.kind === kind) && (!from || entry.published?.slice(0, 10) >= from) &&
    (!to || entry.published?.slice(0, 10) <= to);
  const params = new URLSearchParams();
  if (appliedQuery) params.set("q", appliedQuery);
  filterNames.forEach((name, index) => {
    if (filters[index]) params.set(name, filters[index]);
  });
  const alternate = new URL(languageLink.href);
  alternate.search = params.toString();
  if (languageLink.href !== alternate.href) languageLink.href = alternate.href;
  if (updateUrl) {
    const next = location.pathname + (params.size ? "?" + params : "") + location.hash;
    if (next !== location.pathname + location.search + location.hash ||
        history.state?.librarySearchDraft !== query.value || history.state?.librarySearchUndo !== cleared) {
      try {
        history.replaceState({ ...history.state, librarySearchDraft: query.value, librarySearchUndo: cleared }, "", next);
      } catch (error) {
        if (error.name !== "SecurityError") throw error;
      }
    }
  }

  const matches = new Map();
  let indexUnavailable = false;
  try {
    if (term) {
      results.setAttribute("aria-busy", "true");
      pending = setTimeout(() => {
        if (current === sequence) setStatus(zh ? "正在搜索…" : "Searching…", "pending");
      }, 200);
      try {
        const index = await loadIndex();
        if (current !== sequence) return;
        const response = await index.search(term);
        if (current !== sequence) return;
        const hits = await Promise.all(response.results.map((hit) => hit.data()));
        if (current !== sequence) return;
        for (const result of hits) {
          const path = new URL(result.url, location.origin).pathname;
          const article = path.match(/((\/zh)?\/library\/articles\/([a-f0-9]{24})\/(?:(original|translation)\/)?)$/);
          if (!article) continue;
          const [, articlePath, chinesePath, id, variant] = article;
          const locale = chinesePath ? "zh" : "en";
          const preference = (locale === form.dataset.locale ? 2 : 0) + (variant ? 0 : 1);
          if (eligible(byId.get(id)) && preference > (matches.get(id)?.preference ?? -1)) {
            const excerpt = new DOMParser().parseFromString(result.excerpt, "text/html");
            matches.set(id, { excerpt: excerpt.body.textContent, locale, path: articlePath, preference });
          }
        }
      } catch {
        indexUnavailable = true;
      }
    }
    if (current !== sequence) return;
    clearTimeout(pending);
    for (const entry of entries) {
      if (!eligible(entry) || matches.has(entry.id)) continue;
      const localNote = (zh ? entry.note : entry.noteEn) ?? "";
      const otherNote = (zh ? entry.noteEn : entry.note) ?? "";
      if (!term || normalize(`${entry.title ?? ""} ${localNote}`).includes(term)) {
        matches.set(entry.id, { excerpt: term ? localNote : "" });
      } else if (otherNote && normalize(otherNote).includes(term)) {
        matches.set(entry.id, { excerpt: otherNote, locale: zh ? "en" : "zh",
          path: `${zh ? "" : "/zh"}/library/articles/${entry.id}/` });
      }
    }
    const heading = filtered ? (zh ? "搜索结果" : "Search results") : (zh ? "选文" : "Selections");
    if (title.textContent !== heading) title.textContent = heading;
    renderResults(matches);
  } finally {
    if (current === sequence) results.removeAttribute("aria-busy");
  }
  const count = zh ? `${matches.size} 条结果` : `${matches.size} ${matches.size === 1 ? "result" : "results"}`;
  if (indexUnavailable) {
    const fallback = zh
      ? (matches.size ? `标题和导读中找到 ${count}。` : "标题和导读中没有匹配。")
      : (matches.size ? `${count} in titles and notes.` : "No matches in titles or notes.");
    setStatus((zh ? "正文搜索暂不可用。" : "Full-text search is unavailable. ") + fallback, "error");
  } else if (!matches.size) {
    setStatus(zh ? "没有匹配的选文。试试更短的关键词，或放宽筛选条件。" :
      "No matching selections. Try fewer words or clear some filters.", "empty");
  } else if (filtered) {
    setStatus(count, "done");
  } else {
    setStatus("", "");
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  cleared = undefined;
  appliedQuery = query.value.trim();
  search();
});
query.addEventListener("input", () => {
  cleared = undefined;
  rememberDraft();
  syncReset();
});
form.addEventListener("change", ({ target }) => {
  if (!filterNames.includes(target.name)) return;
  cleared = undefined;
  appliedQuery = query.value.trim();
  search();
});
reset.addEventListener("click", () => {
  if (cleared) {
    ({ draft: query.value, query: appliedQuery } = cleared);
    restoreFilters(cleared.filters);
    cleared = undefined;
  } else {
    cleared = { draft: query.value, query: appliedQuery, filters: filterValues() };
    query.value = appliedQuery = "";
    restoreFilters([]);
  }
  search();
});
function restoreSearch() {
  const params = new URLSearchParams(location.search);
  const transfer = readLanguageDraft();
  cleared = history.state?.librarySearchUndo ?? transfer?.undo;
  appliedQuery = params.get("q") ?? "";
  query.value = history.state?.librarySearchDraft ?? transfer?.draft ?? appliedQuery;
  rememberDraft();
  restoreFilters(filterNames.map(name => params.get(name)));
  if (filterValues().some(Boolean)) filterDetails.open = true;
  search(false);
}
window.addEventListener("popstate", restoreSearch);
restoreSearch();
form.hidden = false;
