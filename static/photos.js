/* Photo dump: photos are uploaded to the server, and your favorites can be pinned.
   Loads after script.js and reuses its helpers ($, el, api, loadData, saveData, removeBlock). */

const photoGrid = $("photo-grid");
const photosError = $("photos-error");
const lightbox = $("lightbox");

let photos = [];

// Pinned photos first, then newest first
function sortedPhotos() {
  return [...photos].sort(
    (a, b) => ((b.pinned || 0) - (a.pinned || 0)) || (b.id - a.id)
  );
}

// Shrink a picture and turn it into a JPEG before uploading
function shrinkImage(file, maxSize = 1600) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Could not read the file."));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error("That file isn't a readable image."));
      img.onload = () => {
        const scale = Math.min(1, maxSize / Math.max(img.width, img.height));
        const canvas = document.createElement("canvas");
        canvas.width = Math.round(img.width * scale);
        canvas.height = Math.round(img.height * scale);
        const ctx = canvas.getContext("2d");
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        canvas.toBlob(
          (blob) => (blob ? resolve(blob) : reject(new Error("Could not process the image."))),
          "image/jpeg",
          0.82
        );
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
}

async function uploadPhoto(blob) {
  const form = new FormData();
  form.append("photo", blob, "photo.jpg");
  const res = await fetch("/api/photos", { method: "POST", body: form });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || "Upload failed");
  return data;
}

async function togglePin(photo) {
  const wantPinned = !photo.pinned;
  try {
    await api(`/api/blocks/${photo.id}/pin`, {
      method: "PUT",
      body: JSON.stringify({ pinned: wantPinned }),
    });
    photo.pinned = wantPinned ? 1 : 0;
    photosError.textContent = "";
    renderPhotos();
  } catch (err) {
    photosError.textContent = err.message;
  }
}

function renderPhotos() {
  photoGrid.innerHTML = "";

  sortedPhotos().forEach((photo, index) => {
    const li = el("li", "shot");
    const src = `/photos/${photo.id}`;

    const open = el("button", "open");
    open.type = "button";
    open.setAttribute("aria-label", `View photo ${index + 1}`);
    const img = el("img");
    img.src = src;
    img.alt = `Photo ${index + 1}`;
    img.loading = "lazy";
    open.appendChild(img);
    open.addEventListener("click", () => {
      $("lightbox-img").src = src;
      if (!lightbox.open) lightbox.showModal(); // Esc closes it automatically
    });

    const pin = el("button", "pin", photo.pinned ? "★" : "☆");
    pin.type = "button";
    pin.setAttribute("aria-pressed", String(Boolean(photo.pinned)));
    pin.setAttribute("aria-label", photo.pinned ? "Unpin photo" : "Pin photo to the top");
    pin.title = photo.pinned ? "Unpin" : "Pin to the top";
    pin.addEventListener("click", () => togglePin(photo));

    const rm = el("button", "rm", "Remove");
    rm.type = "button";
    rm.setAttribute("aria-label", `Remove photo ${index + 1}`);
    rm.addEventListener("click", async () => {
      if (!confirm("Remove this photo?")) return;
      if (await removeBlock(photo.id, photosError)) {
        photos = photos.filter((p) => p.id !== photo.id);
        renderPhotos();
      }
    });

    li.append(open, pin, rm);
    photoGrid.appendChild(li);
  });
}

async function loadPhotos() {
  try {
    const blocks = await api("/api/blocks");
    photos = blocks.filter((b) => b.type === "photo");
  } catch (err) {
    console.error(err);
  }
  renderPhotos();
}

$("photo-input").addEventListener("change", async (event) => {
  photosError.textContent = "";
  const files = Array.from(event.target.files);
  let skipped = 0;

  for (const file of files) {
    if (!file.type.startsWith("image/")) {
      skipped++;
      continue;
    }
    try {
      const block = await uploadPhoto(await shrinkImage(file));
      photos.unshift(block);
      renderPhotos();
    } catch (err) {
      console.error(err);
      photosError.textContent = err.message;
      break;
    }
  }

  if (skipped > 0 && !photosError.textContent) {
    photosError.textContent = `${skipped} file(s) skipped because they weren't images.`;
  }
  event.target.value = "";
});

$("lightbox-close").addEventListener("click", () => lightbox.close());
lightbox.addEventListener("click", (event) => {
  if (event.target === lightbox) lightbox.close();
});

// One-time move of photos that were saved in this browser by the older version
async function importOldPhotos() {
  const old = loadData("photos", []);
  if (old.length === 0) return;

  photosError.textContent = `Moving ${old.length} older photo(s) to your account...`;
  const remaining = [...old];

  for (const item of [...old].reverse()) { // oldest first, so the order stays the same
    try {
      const blob = await (await fetch(item.src)).blob();
      await uploadPhoto(blob);
      remaining.splice(remaining.indexOf(item), 1);
      saveData("photos", remaining);
    } catch (err) {
      console.error(err);
      photosError.textContent = "Some older photos couldn't be moved. They're still saved in this browser.";
      return;
    }
  }
  photosError.textContent = "";
}

(async () => {
  await importOldPhotos();
  await loadPhotos();
})();