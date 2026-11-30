for (const button of document.querySelectorAll("[data-video-toggle]")) {
  const player = button.closest(".library-video").querySelector("[data-video-player]");

  button.addEventListener("click", () => {
    const opening = player.hidden;
    if (opening) {
      const frame = document.createElement("iframe");
      frame.title = button.dataset.playerTitle;
      frame.referrerPolicy = "strict-origin-when-cross-origin";
      frame.allow = "encrypted-media; picture-in-picture; fullscreen";
      frame.allowFullscreen = true;
      frame.src = button.dataset.playerUrl;
      player.append(frame);
    } else {
      player.replaceChildren();
    }
    player.hidden = !opening;
    button.setAttribute("aria-expanded", String(opening));
    button.textContent = opening ? button.dataset.playerClose : button.dataset.playerOpen;
  });

  button.hidden = false;
}
