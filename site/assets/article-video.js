for (const button of document.querySelectorAll("[data-video-toggle]")) {
  const figure = button.closest(".library-video");
  const player = figure.querySelector("[data-video-player]");
  const status = figure.querySelector("[data-video-status]");
  let pending;

  function clearStatus() {
    clearTimeout(pending);
    status.textContent = "";
  }

  button.addEventListener("click", () => {
    const opening = player.hidden;
    if (opening) {
      const frame = document.createElement("iframe");
      frame.title = button.dataset.playerTitle;
      frame.referrerPolicy = "strict-origin-when-cross-origin";
      frame.allow = "encrypted-media; picture-in-picture; fullscreen";
      frame.allowFullscreen = true;
      frame.addEventListener("load", () => {
        if (frame.parentElement === player) clearStatus();
      }, { once: true });
      status.textContent = status.dataset.loading;
      pending = setTimeout(() => { status.textContent = status.dataset.waiting; }, 8000);
      frame.src = button.dataset.playerUrl;
      player.append(frame);
    } else {
      clearStatus();
      player.replaceChildren();
    }
    player.hidden = !opening;
    button.setAttribute("aria-expanded", String(opening));
    button.textContent = opening ? button.dataset.playerClose : button.dataset.playerOpen;
  });

  button.hidden = false;
}
