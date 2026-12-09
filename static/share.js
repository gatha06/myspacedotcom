/* Page visibility: a simple Private / Public switch under About.
   Loads after script.js and reuses its helpers ($, el, api). */

(async function () {
  const anchor = $("about-view");
  if (!anchor) return;

  const panel = el("div", "share");
  const group = el("div", "seg");
  group.setAttribute("role", "group");
  group.setAttribute("aria-label", "Page visibility");

  const priv = el("button", "", "Private");
  const pub = el("button", "", "Public");
  priv.type = "button";
  pub.type = "button";
  group.append(priv, pub);

  const msg = el("p", "field-note");
  panel.append(group, msg);
  anchor.after(panel);

  function render(isPublic) {
    priv.setAttribute("aria-pressed", String(!isPublic));
    pub.setAttribute("aria-pressed", String(isPublic));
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

  priv.addEventListener("click", () => setVisibility(false));
  pub.addEventListener("click", () => setVisibility(true));

  try {
    const data = await api("/api/profile");
    render(data.is_public);
  } catch (err) {
    console.error(err);
  }
})();