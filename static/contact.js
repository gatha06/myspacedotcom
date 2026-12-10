/* "Send a message" box on a public page.
   Loads after public.js and reuses its helpers ($, el, username).
   It adds the section by itself, and only when messages are on. */

(async function () {
  const anchor = document.getElementById("guestbook");
  if (!anchor) return;

  let viewer = null;
  let profile = null;
  try {
    const [meRes, pubRes] = await Promise.all([
      fetch("/api/me"),
      fetch(`/api/public/${encodeURIComponent(username)}`),
    ]);
    viewer = (await meRes.json()).user;
    if (pubRes.ok) profile = (await pubRes.json()).profile;
  } catch (err) {
    console.error(err);
    return;
  }

  if (!profile || !profile.accept_messages) return;   // messages are off
  if (viewer && viewer.username === username) return;  // you can't message yourself

  const name = profile.display_name || profile.username;

  const rule = el("div", "rule");
  rule.setAttribute("aria-hidden", "true");
  rule.appendChild(el("span"));

  const section = el("section", "block split");
  section.id = "contact";

  const side = el("div", "side");
  const heading = el("h2");
  heading.append("Send a ", el("em", "", "message"));
  side.append(heading, el("p", "sub", `just between us. only ${name} will see it.`));

  const content = el("div", "content");

  if (viewer) {
    const form = el("form", "form");
    const text = el("textarea");
    text.rows = 4;
    text.maxLength = 1000;
    text.required = true;
    text.placeholder = "Write your message...";
    text.setAttribute("aria-label", "Your message");

    const button = el("button", "btn", "Send message");
    button.type = "submit";
    const status = el("p", "hint");
    status.setAttribute("role", "status");

    form.append(text, button);
    content.append(form, status);

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const body = text.value.trim();
      if (!body) return;

      button.disabled = true;
      try {
        const res = await fetch(`/api/messages/${encodeURIComponent(username)}`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ body }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.error || "Something went wrong");

        status.className = "hint";
        status.textContent = "Sent. Thanks for reaching out.";
        form.reset();
      } catch (err) {
        status.className = "error";
        status.textContent = err.message;
      } finally {
        button.disabled = false;
      }
    });
  } else {
    const prompt = el("p", "hint");
    const link = el("a", "", "Log in");
    link.href = "/login?next=" + encodeURIComponent("/u/" + username);
    prompt.append(link, " to send a private message.");
    content.appendChild(prompt);
  }

  section.append(side, content);
  anchor.after(rule, section);
})();