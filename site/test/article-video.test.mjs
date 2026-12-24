import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { parseHTML } from "../lib/dom.cjs";

test("an official player responds immediately, times out with a fallback, and can be closed", () => {
  const { document, window } = parseHTML(`
    <figure class="library-video">
      <button hidden aria-expanded="false" data-video-toggle data-player-open="Open" data-player-close="Close"
        data-player-title="Official video" data-player-url="https://www.youtube-nocookie.com/embed/M7lc1UVf-VE">Open</button>
      <a href="https://www.youtube.com/watch?v=M7lc1UVf-VE">Watch on YouTube</a>
      <p role="status" data-video-status data-loading="Loading" data-waiting="Watch on YouTube if needed"></p>
      <div data-video-player hidden></div>
    </figure>`);
  const script = readFileSync(new URL("../assets/article-video.js", import.meta.url), "utf8");
  const timers = new Map();
  let nextId = 0;
  new Function("document", "setTimeout", "clearTimeout", script)(
    document, callback => { timers.set(++nextId, callback); return nextId; }, id => timers.delete(id),
  );
  const button = document.querySelector("button");
  const status = document.querySelector("[role=status]");
  const frame = () => document.querySelector("iframe");
  assert.equal(button.hidden, false);
  assert.equal(frame(), null);
  assert.equal(status.textContent, "");
  button.click();
  assert.equal(button.getAttribute("aria-expanded"), "true");
  assert.equal(status.textContent, "Loading");
  assert.equal(frame().getAttribute("src"), "https://www.youtube-nocookie.com/embed/M7lc1UVf-VE");
  timers.get(1)();
  assert.equal(status.textContent, "Watch on YouTube if needed");
  const closed = frame();
  button.click();
  assert.equal(frame(), null);
  assert.equal(status.textContent, "");
  assert.equal(timers.size, 0);
  assert.equal(button.getAttribute("aria-expanded"), "false");
  assert.ok(document.querySelector("a").getAttribute("href").startsWith("https://www.youtube.com/watch"));
  button.click();
  closed.dispatchEvent(new window.Event("load"));
  assert.equal(status.textContent, "Loading");
  frame().dispatchEvent(new window.Event("load"));
  assert.equal(status.textContent, "");
  assert.equal(timers.size, 0);
});
