/* Photo viewer arrows: go to the previous or next photo.
   Works on your dashboard and on public pages. It reads the photos from the
   grid on screen, so the order always matches what you see (pinned first). */

(function () {
  const dialog = document.getElementById("lightbox");
  const image = document.getElementById("lightbox-img");
  if (!dialog || !image) return;

  const prev = document.createElement("button");
  prev.type = "button";
  prev.className = "lightbox-nav prev";
  prev.setAttribute("aria-label", "Previous photo");
  prev.textContent = "‹";

  const next = document.createElement("button");
  next.type = "button";
  next.className = "lightbox-nav next";
  next.setAttribute("aria-label", "Next photo");
  next.textContent = "›";

  const count = document.createElement("p");
  count.className = "lightbox-count";
  count.setAttribute("aria-live", "polite");

  dialog.append(prev, next, count);

  let sources = [];
  let index = 0;

  function show() {
    image.src = sources[index];
    count.textContent = `${index + 1} / ${sources.length}`;
    const many = sources.length > 1;
    prev.hidden = !many;
    next.hidden = !many;
    count.hidden = !many;
    if (!dialog.open) dialog.showModal();
  }

  function step(direction) {
    if (sources.length < 2) return;
    index = (index + direction + sources.length) % sources.length;
    show();
  }

  // When a photo in a grid is clicked, remember the whole grid
  document.addEventListener("click", (event) => {
    const button = event.target.closest(".dump .open");
    if (!button) return;

    const images = [...button.closest(".dump").querySelectorAll(".open img")];
    sources = images.map((img) => img.getAttribute("src"));
    index = Math.max(0, images.indexOf(button.querySelector("img")));
    show();
  });

  prev.addEventListener("click", () => step(-1));
  next.addEventListener("click", () => step(1));

  // Left and right arrow keys
  document.addEventListener("keydown", (event) => {
    if (!dialog.open) return;
    if (event.key === "ArrowLeft") step(-1);
    if (event.key === "ArrowRight") step(1);
  });

  // Swipe on touch screens
  let startX = null;
  dialog.addEventListener("touchstart", (event) => {
    startX = event.changedTouches[0].clientX;
  }, { passive: true });
  dialog.addEventListener("touchend", (event) => {
    if (startX === null) return;
    const dx = event.changedTouches[0].clientX - startX;
    startX = null;
    if (Math.abs(dx) > 50) step(dx < 0 ? 1 : -1);
  });
})();