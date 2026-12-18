const $ = (sel) => document.querySelector(sel);
const dialog = $("dialog");
const studio = $("#studio");
const picker = $("#picker");
const primary = $(".hero .source");
const headers = { "X-Local-Studio": "1" };
const recent = document.createElement("button");
recent.id = "recent";
document.body.append(recent);

for (const selector of [".cta", "body"]) {
  const copy = primary.cloneNode(true);
  copy.querySelectorAll(".edit,span").forEach((el) => el.remove());
  if (selector === "body") {
    copy.classList.add("floating");
    copy.hidden = true;
  }
  $(selector).append(copy);
}
let mode = "clip";
let source,
  current,
  busy = false;
let config = { captions: false, limit: 1024 ** 3 };
const settings = fetch("/api/config")
  .then((r) => r.json())
  .then((c) => (config = c))
  .catch(() => {});

function display(title, html) {
  $("#studioTitle").textContent = title;
  studio.innerHTML = html;
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}

$("#close").onclick = () => dialog.close();
dialog.onclose = () => {
  studio.querySelectorAll("video").forEach((v) => v.pause());
  if (current || busy) recent.hidden = false;
};
recent.hidden = true;
recent.onclick = () => {
  recent.hidden = true;
  if (!busy && current) {
    studio.innerHTML = '<progress max="100"></progress>';
    monitor().catch((e) => error(e.message));
  }
  dialog.showModal();
};

function error(message) {
  busy = false;
  display(
    "Couldn’t create your video",
    '<p role="alert"></p><button class="action">Try again</button>',
  );
  $("#studio p").textContent = message;
  $("#studio button").onclick = () => dialog.close();
  recent.textContent = "My clips";
  recent.hidden = true;
}

function pick(which) {
  if (busy) return recent.click();
  mode = which;
  picker.value = "";
  picker.click();
}
picker.onchange = () => {
  if (picker.files.length) options(picker.files[0]);
};
document.querySelectorAll(".source").forEach((form) => {
  form.querySelector(".upload").onclick = () => pick("clip");
  const start = (which) => {
    const link = form.querySelector("input").value.trim();
    if (!link) return pick(which);
    if (busy) return recent.click();
    mode = which;
    options(link);
  };
  form.onsubmit = (e) => {
    e.preventDefault();
    start("clip");
  };
  const edit = form.querySelector(".edit");
  if (edit)
    edit.onclick = () => {
      if (form.reportValidity()) start("edit");
    };
});
document
  .querySelectorAll(".start")
  .forEach((btn) => (btn.onclick = () => pick("clip")));
const drop = $("#drop");
document.addEventListener("dragover", (e) => {
  if (!e.dataTransfer.types.includes("Files")) return;
  e.preventDefault();
  drop.hidden = false;
});
document.addEventListener("dragleave", (e) => {
  if (!e.relatedTarget) drop.hidden = true;
});
document.addEventListener("drop", (e) => {
  e.preventDefault();
  drop.hidden = true;
  if (busy) return recent.click();
  mode = "clip";
  if (e.dataTransfer.files[0]) options(e.dataTransfer.files[0]);
});

async function options(file) {
  await settings;
  if (file.size > config.limit) return error("Choose a video of 1 GB or less.");
  if (typeof file === "string") {
    let url;
    try {
      url = new URL(file);
    } catch {
      return error("Enter a valid video link.");
    }
    if (url.protocol !== "https:" || url.username || url.password)
      return error("Use a public HTTPS video link without login details.");
    if (!isPlatform(url) && !/\.(mp4|webm|mov|mkv|m4v)$/i.test(url.pathname))
      return error(
        "Paste a YouTube, Vimeo or direct video URL, or upload a file.",
      );
  }
  source = file;
  const clip = mode === "clip";
  display(
    clip ? "Create short clips" : "Auto-edit your video",
    `
    <p class="filename"></p>
    <form id="options">
      <label>Aspect ratio
        <select name="ratio">
          <option value="9:16">9:16 · Vertical</option>
          <option value="1:1">1:1 · Square</option>
          <option value="16:9">16:9 · Landscape</option>
          <option value="original">Original ratio</option>
        </select>
      </label>
      <label>Captions
        <select name="captions">
          ${config.captions ? '<option value="white">English · White</option><option value="yellow">English · Yellow</option>' : ""}
          <option value="off">Off</option>
        </select>
      </label>
      ${clip ? '<label>Clip length<select name="length"><option value="15">15 seconds</option><option value="30" selected>30 seconds</option><option value="60">60 seconds</option></select></label><label>Maximum clips<select name="count"><option>1</option><option selected>3</option><option>5</option><option>10</option></select></label>' : ""}
      <p>${clip ? "Highlights are picked by motion and sound. Shorter videos may yield fewer clips." : "Keep the full video, up to 10 minutes. Choose a crop and caption style."} ${config.captions ? "" : "Run setup_model.py to enable English captions."}</p>
      <p>Processed on this server. Use footage you have permission to edit. No account or social posting.</p>
      <button class="action">${clip ? "Generate clips" : "Export video"}</button>
    </form>`,
  );
  $(".filename").textContent = file.name || new URL(file).hostname;
  if (!clip) $("#options select").value = "original";
  $("#options").onsubmit = (e) => {
    e.preventDefault();
    create(new URLSearchParams(new FormData(e.target)));
  };
}

function isPlatform(url) {
  return [
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
    "vimeo.com",
    "www.vimeo.com",
    "player.vimeo.com",
  ].includes(url.host);
}

async function directFile(url) {
  let response;
  try {
    response = await fetch(url, {
      credentials: "omit",
      referrerPolicy: "no-referrer",
    });
  } catch {
    throw Error(
      "This host blocks browser downloads. Upload the video from your device instead.",
    );
  }
  if (!response.ok) throw Error("Could not read the direct video link.");
  const reader = response.body.getReader();
  let size = 0;
  const data = [];
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > config.limit) {
      reader.cancel();
      throw Error("Video exceeds 1 GB.");
    }
    data.push(value);
  }
  return new Blob(data);
}

async function api(url, init = {}) {
  const r = await fetch(url, {
    ...init,
    headers: { ...headers, ...init.headers },
  });
  const result = await r.json();
  if (!r.ok)
    throw Error(
      typeof result.detail === "string"
        ? result.detail
        : "Invalid video settings.",
    );
  return result;
}

async function create(params) {
  busy = true;
  recent.textContent = "Processing…";
  display(
    "Preparing video",
    '<progress max="100"></progress><p aria-live="polite">You can close this window and return while we work.</p>',
  );
  try {
    let body = source;
    if (typeof source === "string" && !isPlatform(new URL(source)))
      body = await directFile(source);
    const type =
      typeof body === "string" ? "text/plain" : "application/octet-stream";
    const result = await api("/api/jobs?" + params, {
      method: "POST",
      body,
      headers: { "Content-Type": type },
    });
    current = result.id;
    sessionStorage.setItem("project", current);
    source = null;
    await monitor();
  } catch (e) {
    error(e.message);
  }
}
async function monitor() {
  busy = true;
  const path = "/api/jobs/" + current;
  while (true) {
    const job = await api(path);
    if (job.status === "failed") {
      current = null;
      sessionStorage.removeItem("project");
      await api(path, { method: "DELETE" }).catch(() => {});
      throw Error(job.message);
    }
    if (job.status === "ready") {
      busy = false;
      recent.textContent = "My clips";
      $("#studioTitle").textContent =
        job.clips.length === 1 ? "Your video is ready" : "Your clips are ready";
      studio.innerHTML =
        '<div class="outputs"></div><p>Download your files before closing the server. Exports are temporary.</p><button id="again" class="action">New video</button><button id="remove">Delete these files</button>';
      for (const { number, start, length, subtitles } of job.clips) {
        const item = document.createElement("article");
        const base = path + "/" + number;
        item.innerHTML = `<video controls playsinline preload="metadata" src="${base}.mp4"></video>
          <h3>Clip ${number}</h3><p>${time(start)} – ${time(start + length)}</p>
          <a href="${base}.mp4" download="clip-${number}.mp4">Download MP4 ↓</a>
          ${subtitles ? `<a href="${base}.srt" download="clip-${number}.srt">Captions ↓</a>` : ""}`;
        $(".outputs").append(item);
      }
      $("#again").onclick = () => {
        dialog.close();
        pick("clip");
      };
      $("#remove").onclick = async () => {
        try {
          await api(path, { method: "DELETE" });
          sessionStorage.removeItem("project");
          current = null;
          recent.hidden = true;
          dialog.close();
          studio.replaceChildren();
        } catch (e) {
          error(e.message);
        }
      };
      return;
    }
    $("#studioTitle").textContent = job.message + "…";
    $("progress").value = job.progress;
    await new Promise((resolve) => setTimeout(resolve, 850));
  }
}
function time(seconds) {
  return (
    Math.floor(seconds / 60) +
    ":" +
    String(Math.floor(seconds % 60)).padStart(2, "0")
  );
}
current = sessionStorage.getItem("project");
if (current) {
  studio.innerHTML = '<progress max="100"></progress>';
  recent.hidden = false;
  recent.textContent = "Processing…";
  monitor().catch(() => {
    busy = false;
    current = null;
    sessionStorage.removeItem("project");
    recent.hidden = true;
    dialog.close();
  });
}
