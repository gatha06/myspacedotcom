/* Inbox: private messages people send you from your public page.
   Loads after script.js and reuses its helpers ($, el, api, dbDate).
   It adds the section, a contents entry and a nav link by itself. */

(function () {
  const main = document.querySelector("main");
  if (!main) return;

  // ----- Build the section -----
  const toc = document.querySelector(".toc ol");
  const number = String((toc ? toc.children.length : 6) + 1).padStart(2, "0");

  const rule = el("div", "rule");
  rule.setAttribute("aria-hidden", "true");
  rule.appendChild(el("span"));

  const section = el("section", "block split");
  section.id = "inbox";

  const side = el("div", "side");
  const heading = el("h2");
  heading.append("My ", el("em", "", "inbox"));
  side.append(
    el("span", "num", number),
    heading,
    el("p", "sub", "private messages from visitors.")
  );

  const content = el("div", "content");
  const error = el("p", "error");
  error.setAttribute("role", "alert");
  const list = el("ul", "notes");
  content.append(error, list);

  section.append(side, content);
  main.append(rule, section);

  // ----- Contents entry and nav link -----
  if (toc) {
    const li = el("li");
    const a = el("a");
    a.href = "#inbox";
    const go = el("span", "go", "→");
    go.setAttribute("aria-hidden", "true");
    a.append(el("span", "n", number), el("span", "t", "Inbox"), go);
    li.appendChild(a);
    toc.appendChild(li);
  }

  const navLink = el("a", "", "Inbox");
  navLink.href = "#inbox";
  const nav = document.querySelector(".nav nav");
  const account = document.querySelector('.nav nav a[href="/login"]');
  if (nav) {
    if (account) account.before(navLink);
    else nav.appendChild(navLink);
  }

  function updateBadge(unread) {
    navLink.textContent = unread > 0 ? `Inbox · ${unread}` : "Inbox";
  }

  // ----- Show the messages -----
  let messages = [];

  function render() {
    list.innerHTML = "";

    messages.forEach((m) => {
      const li = el("li", m.is_read ? "note" : "note unread");
      if (!m.is_read) li.appendChild(el("span", "new-tag", "New"));

      li.appendChild(el("p", "", m.body));
      li.appendChild(el("time", "", `${m.sender} · ${dbDate(m.created_at)}`));

      if (m.sender_public) {
        const visit = el("a", "project-link", "Visit their page");
        visit.href = `/u/${encodeURIComponent(m.sender_username)}`;
        li.appendChild(visit);
      }

      const rm = el("button", "rm", "Remove");
      rm.type = "button";
      rm.addEventListener("click", async () => {
        if (!confirm("Delete this message?")) return;
        try {
          await api(`/api/inbox/${m.id}`, { method: "DELETE" });
          messages = messages.filter((x) => x.id !== m.id);
          render();
        } catch (err) {
          error.textContent = err.message;
        }
      });
      li.appendChild(rm);

      list.appendChild(li);
    });
  }

  async function load() {
    try {
      messages = await api("/api/inbox");
    } catch (err) {
      console.error(err);
      error.textContent = err.message;
      return;
    }

    render();
    const unread = messages.filter((m) => !m.is_read).length;
    updateBadge(unread);

    // Mark everything as read once you've actually scrolled to the inbox
    if (unread > 0 && "IntersectionObserver" in window) {
      const observer = new IntersectionObserver(
        (entries) => {
          if (!entries.some((e) => e.isIntersecting)) return;
          observer.disconnect();
          api("/api/inbox/read", { method: "PUT" })
            .then(() => updateBadge(0))
            .catch((err) => console.error(err));
        },
        { threshold: 0.3 }
      );
      observer.observe(section);
    }
  }

  load();
})();