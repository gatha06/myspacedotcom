/* Page settings under About: Private / Public, and Messages On / Off.
   Loads after script.js and reuses its helpers ($, el, api). */

(async function () {
  const anchor = $("about-view");
  if (!anchor) return;

  const panel = el("div", "share");
  const msg = el("p", "field-note");

  // Builds one labelled two-button switch
  function makeSwitch(name, offLabel, onLabel) {
    const row = el("div", "switch-row");
    row.appendChild(el("span", "switch-label", name));

    const group = el("div", "seg");
    group.setAttribute("role", "group");
    group.setAttribute("aria-label", name);

    const off = el("button", "", offLabel);
    const on = el("button", "", onLabel);
    off.type = "button";
    on.type = "button";
    group.append(off, on);
    row.appendChild(group);

    return { row, off, on };
  }

  const visibility = makeSwitch("Page", "Private", "Public");
  const messages = makeSwitch("Messages", "Off", "On");
  panel.append(visibility.row, messages.row, msg);
  anchor.after(panel);

  function render(profile) {
    visibility.off.setAttribute("aria-pressed", String(!profile.is_public));
    visibility.on.setAttribute("aria-pressed", String(profile.is_public));
    messages.off.setAttribute("aria-pressed", String(!profile.accept_messages));
    messages.on.setAttribute("aria-pressed", String(profile.accept_messages));
  }

  async function update(change) {
    try {
      const data = await api("/api/profile", {
        method: "PUT",
        body: JSON.stringify(change),
      });
      render(data);
      msg.textContent = "";
    } catch (err) {
      msg.textContent = err.message;
    }
  }

  visibility.off.addEventListener("click", () => update({ is_public: false }));
  visibility.on.addEventListener("click", () => update({ is_public: true }));
  messages.off.addEventListener("click", () => update({ accept_messages: false }));
  messages.on.addEventListener("click", () => update({ accept_messages: true }));

  try {
    render(await api("/api/profile"));
  } catch (err) {
    console.error(err);
  }
})();