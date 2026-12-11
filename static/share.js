/* Page visibility under About: Public (the default) or Private.
   Loads after script.js and reuses its helpers ($, el, api). */

(async function () {
  const anchor = $("about-view");
  if (!anchor) return;

  const panel = el("div", "share");
  const row = el("div", "switch-row");
  row.appendChild(el("span", "switch-label", "Page"));

  const group = el("div", "seg");
  group.setAttribute("role", "group");
  group.setAttribute("aria-label", "Page visibility");

  const pub = el("button", "", "Public");
  const priv = el("button", "", "Private");
  pub.type = "button";
  priv.type = "button";
  group.append(pub, priv);
  row.appendChild(group);

  const msg = el("p", "field-note");
  panel.append(row, msg);
  anchor.after(panel);

  function render(isPublic) {
    pub.setAttribute("aria-pressed", String(isPublic));
    priv.setAttribute("aria-pressed", String(!isPublic));
  }

  async function setVisibility(isPublic) {
    try {
      const data = await api("/api/profile", {
        method: "PUT",
        body: JSON.stringify({ is_public: isPublic }),
      });
      render(data.is_public);
      msg.textContent = "";
    } catch (err) {
      msg.textContent = err.message;
    }
  }

  pub.addEventListener("click", () => setVisibility(true));
  priv.addEventListener("click", () => setVisibility(false));

  try {
    const data = await api("/api/profile");
    render(data.is_public);
  } catch (err) {
    console.error(err);
  }
})();