/* Projects: cards for the things you've built.
   Loads after script.js and reuses its helpers ($, el, api, removeBlock, cleanUrl). */

const projectGrid = $("project-grid");
const projectsError = $("projects-error");
let projects = [];

function renderProjects() {
  projectGrid.innerHTML = "";

  projects.forEach((item) => {
    const li = el("li", "project");
    li.appendChild(el("h3", "", item.title));
    if (item.content) li.appendChild(el("p", "", item.content));

    const tags = item.tags ? item.tags.split(",") : [];
    if (tags.length > 0) {
      const row = el("ul", "tags");
      tags.forEach((tag) => row.appendChild(el("li", "", tag)));
      li.appendChild(row);
    }

    if (/^https?:\/\//.test(item.url)) {
      const link = el("a", "project-link", "View project");
      link.href = item.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      li.appendChild(link);
    }

    const rm = el("button", "rm", "Remove");
    rm.type = "button";
    rm.addEventListener("click", async () => {
      if (!confirm("Remove this project?")) return;
      if (await removeBlock(item.id, projectsError)) {
        projects = projects.filter((p) => p.id !== item.id);
        renderProjects();
      }
    });
    li.appendChild(rm);

    projectGrid.appendChild(li);
  });
}

$("project-form").addEventListener("submit", async (event) => {
  event.preventDefault();

  const title = $("project-title").value.trim();
  if (!title) return;

  const rawLink = $("project-link").value.trim();
  const url = rawLink ? cleanUrl(rawLink) : "";
  if (rawLink && !url) {
    projectsError.textContent = "That link doesn't look right. Try something like github.com/you/project.";
    return;
  }

  try {
    const block = await api("/api/blocks", {
      method: "POST",
      body: JSON.stringify({
        type: "project",
        title,
        content: $("project-desc").value.trim(),
        tags: $("project-tags").value,
        url,
      }),
    });
    projectsError.textContent = "";
    projects.unshift(block);
    renderProjects();
    event.target.reset();
    $("project-title").focus();
  } catch (err) {
    projectsError.textContent = err.message;
  }
});

async function loadProjects() {
  try {
    const blocks = await api("/api/blocks");
    projects = blocks.filter((b) => b.type === "project");
  } catch (err) {
    console.error(err);
  }
  renderProjects();
}

loadProjects();