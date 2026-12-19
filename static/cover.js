/* Cover: a counts line and the latest project, note and photo.
   Loads after script.js and reuses its helpers ($, el, api).
   It reads your content when the page loads. */

(async function () {
  let blocks = [];
  try {
    blocks = await api("/api/blocks"); // the server sends newest first
  } catch (err) {
    console.error(err);
    return;
  }

  const ofType = (type) => blocks.filter((b) => b.type === type);
  const projects = ofType("project");
  const notes = ofType("note");
  const photos = ofType("photo");

  // Counts line, for example "2 projects · 5 notes · 12 photos"
  const parts = [];
  function count(n, one, many) {
    if (n > 0) parts.push(`${n} ${n === 1 ? one : many}`);
  }
  count(projects.length, "project", "projects");
  count(notes.length, "note", "notes");
  count(photos.length, "photo", "photos");

  if (parts.length > 0) {
    $("cover-stats").textContent = parts.join(" · ");
    $("cover-stats").hidden = false;
  }

  // "Latest" cards (a card is left out when there's nothing for it)
  const list = $("latest-list");

  function addCard(href, label, build) {
    const li = el("li");
    const a = el("a", "latest-card");
    a.href = href;
    a.appendChild(el("span", "latest-label", label));
    build(a);
    li.appendChild(a);
    list.appendChild(li);
  }

  if (projects[0]) {
    addCard("#projects", "Latest project", (a) => {
      a.appendChild(el("strong", "", projects[0].title));
      if (projects[0].content) a.appendChild(el("span", "latest-text", projects[0].content));
    });
  }

  if (notes[0]) {
    addCard("#notes", "Latest note", (a) => {
      if (notes[0].title) a.appendChild(el("strong", "", notes[0].title));
      a.appendChild(el("span", "latest-text", notes[0].content));
    });
  }

  if (photos[0]) {
    addCard("#photos", "Latest photo", (a) => {
      a.classList.add("has-photo");
      const img = el("img");
      img.src = `/photos/${photos[0].id}`;
      img.alt = "";
      img.loading = "lazy";
      a.appendChild(img);
    });
  }

  $("cover-latest").hidden = list.children.length === 0;
})();