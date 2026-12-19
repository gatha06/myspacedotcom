/* Projects on the public page.
   Loads after public.js and reuses its helpers ($, el, username, safeHref). */

(async function () {
  try {
    const res = await fetch(`/api/public/${encodeURIComponent(username)}`);
    if (!res.ok) return;

    const data = await res.json();
    const items = data.blocks.filter((b) => b.type === "project");
    if (items.length === 0) return;

    const grid = $("p-projects-grid");
    items.forEach((item) => {
      const li = el("li", "project");
      li.appendChild(el("h3", "", item.title));
      if (item.content) li.appendChild(el("p", "", item.content));

      const tags = item.tags ? item.tags.split(",") : [];
      if (tags.length > 0) {
        const row = el("ul", "tags");
        tags.forEach((tag) => row.appendChild(el("li", "", tag)));
        li.appendChild(row);
      }

      const href = item.url ? safeHref(item.url) : null;
      if (href) {
        const link = el("a", "project-link", "View project");
        link.href = href;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        li.appendChild(link);
      }

      grid.appendChild(li);
    });

    $("p-projects").hidden = false;
  } catch (err) {
    console.error(err);
  }
})();