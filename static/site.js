const $ = (s) => document.querySelector(s);
const all = (s) => [...document.querySelectorAll(s)];
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
const desktop = matchMedia("(min-width: 992px)");
const centered =
  new URLSearchParams(location.search).get("layout") === "center";
document.body.classList.toggle("center", centered);
const media = "https://public.cdn.opus.pro/assets/homepage/";
const film = $(".film video");
const chapters = all(".chapters button");
const phrases = [
  "10 viral clips",
  "scroll-stopping Reels",
  "a polished interview",
  "a week of posts",
  "brand presence",
];
const phrase = $("#phrase");

function setPhrase(i) {
  if (phrase.textContent === phrases[i]) return;
  phrase.textContent = phrases[i];
  fitPhrase();
  if (!reduced)
    phrase.animate(
      [
        { opacity: 0, transform: "translateY(.35em)", filter: "blur(8px)" },
        { opacity: 1, transform: "none", filter: "blur(0)" },
      ],
      { duration: 760, easing: "cubic-bezier(.22,1,.36,1)" },
    );
}

function chooseFilm() {
  const side = desktop.matches && !centered;
  const url = media + "hero-video-" + (side ? "left" : "center") + "-aligned";
  film.poster = url + "-poster.jpg";
  film.src = url + ".mp4";
  film.muted = true;
  if (!reduced) film.play().catch(() => {});
}
chooseFilm();
desktop.addEventListener("change", chooseFilm);
film.addEventListener("timeupdate", () => {
  const t = film.currentTime;
  const active = chapters.findLastIndex((btn) => t >= Number(btn.dataset.time));
  chapters.forEach((btn, i) => btn.setAttribute("aria-pressed", i === active));
  if (desktop.matches && !centered && !reduced) {
    setPhrase(t < 4.483 ? 2 : t < 8.85 ? 0 : t < 16.25 ? 1 : t < 20.45 ? 3 : 4);
  }
});
chapters.forEach(
  (btn) =>
    (btn.onclick = () => {
      film.currentTime = Number(btn.dataset.time) + 0.05;
      film.play().catch(() => {});
    }),
);
if (!reduced)
  setInterval(() => {
    if ((!desktop.matches || centered || film.error) && !document.hidden)
      setPhrase((phrases.indexOf(phrase.textContent) + 1) % phrases.length);
  }, 3400);
function fitPhrase() {
  phrase.style.fontSize = "";
  if (!desktop.matches && phrase.scrollWidth > phrase.clientWidth) {
    const size = parseFloat(getComputedStyle(phrase).fontSize);
    phrase.style.fontSize =
      (size * phrase.clientWidth) / phrase.scrollWidth + "px";
  }
}
function mobileCopy() {
  fitPhrase();
  $(".hero input").placeholder =
    innerWidth <= 680
      ? "Drop a YouTube link or upload a file"
      : "Drop a video link or upload a file";
}
mobileCopy();
window.addEventListener("resize", mobileCopy);

const data = await fetch("/static/page.json").then((r) => r.json());
function add(parent, tag, text, className) {
  const item = document.createElement(tag);
  if (text) item.textContent = text;
  if (className) item.className = className;
  parent.append(item);
  return item;
}
function picture(parent, url) {
  const img = add(parent, "img");
  img.alt = "";
  img.loading = "lazy";
  img.src = url;
}
function links(parent, items) {
  for (const [label, url] of items) add(parent, "a", label).href = url;
}
const nav = $("#nav");
const burger = $(".hamburger");
function openMenu(menu) {
  all(".menu").forEach((el) => {
    el.classList.toggle("open", el === menu);
    el.firstChild.setAttribute("aria-expanded", el === menu);
  });
}
for (const [label, items] of Object.entries(data.menus).reverse()) {
  const menu = document.createElement("div");
  menu.className = "menu";
  const btn = add(menu, "button", label);
  btn.setAttribute("aria-expanded", false);
  links(add(menu, "div"), items);
  nav.prepend(menu);
  btn.onclick = (e) =>
    openMenu(
      menu.matches(".open") && (!desktop.matches || !e.detail) ? null : menu,
    );
  menu.onmouseenter = () => desktop.matches && openMenu(menu);
  menu.onmouseleave = () => desktop.matches && openMenu(null);
}
function toggleNav(open) {
  openMenu(null);
  nav.classList.toggle("open", open);
  burger.setAttribute("aria-expanded", open);
}
burger.onclick = () => toggleNav(!nav.matches(".open"));
document.addEventListener("click", (e) => {
  if (!e.target.closest(".hamburger,nav")) toggleNav(false);
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") toggleNav(false);
});
for (const [name, items] of Object.entries(data.footer)) {
  const col = add($("#links"), "div");
  add(col, "strong", name);
  links(col, items);
}
for (let n = 0; n < 2; n++) {
  for (const [name, count, url] of data.creators) {
    const card = add($("#people"), "article");
    picture(add(card, "b"), url);
    add(card, "strong", name);
    add(card, "span", count);
  }
  for (const url of data.companies.toReversed()) picture($("#brands"), url);
}
for (const [title, body, url] of data.teams) {
  const card = add($("#teams"), "article");
  picture(card, url);
  add(card, "h3", title);
  add(card, "p", body);
}
for (const [question, answer] of data.faq) {
  const section = add($("#faq"), "details");
  section.name = "faq";
  add(section, "summary", question);
  add(section, "p", answer);
  if (question.includes("more questions"))
    links(section, [["Help center ↗", "https://help.opus.pro/"]]);
}
const tabs = all(".reviewTabs button");
tabs.forEach(
  (tab, i) =>
    (tab.onclick = () => {
      tabs.forEach((t) => t.setAttribute("aria-pressed", tab === t));
      $("#reviews").replaceChildren();
      for (let n = 0; n < 4; n++) {
        for (const [quote, name, url] of data.reviews[i]) {
          const item = add($("#reviews"), "article", quote);
          picture(add(item, "p", name), url);
        }
      }
    }),
);
tabs[0].click();

function preview(parent, name) {
  const v = add(parent, "video");
  v.loop = v.muted = v.playsInline = true;
  v.dataset.src = media + name + ".mp4";
  if (!name.endsWith("speech-cleanup"))
    v.dataset.poster = media + name + "-poster.webp";
  return v;
}
const strip = $(".carousel");
data.features.forEach((heading, i) => {
  const card = add(strip, "article");
  add(card, "h3", heading);
  if (i === 1) {
    const comp = add(card, "div", null, "compare");
    preview(comp, "compare-card/before");
    preview(comp, "compare-card/after");
    add(comp, "i");
    const range = add(comp, "input");
    range.type = "range";
    range.setAttribute("aria-label", "Compare raw and polished footage");
    range.oninput = () => comp.style.setProperty("--x", range.value + "%");
  } else {
    const names = ["clips", null, "pipeline", "brand", "speech-cleanup"];
    const v = preview(card, "carousel/" + names[i]);
    if (!i && innerWidth <= 680) {
      v.dataset.src = media + "carousel/clips-m.mp4";
      v.dataset.poster = media + "carousel/clips-poster-m.webp";
    }
  }
});

const buttons = [],
  videos = [];
for (const [name, body] of data.workflow) {
  const btn = add($(".stepList"), "button", name);
  add(btn, "span", body);
  btn.onclick = () => showStep(buttons.indexOf(btn));
  buttons.push(btn);
  videos.push(
    preview($(".stepFilms"), "hit-record/hit-record-" + name.toLowerCase()),
  );
}
function showStep(selected) {
  buttons.forEach((btn, i) => {
    btn.setAttribute("aria-pressed", i === selected);
    videos[i].classList.toggle("active", i === selected);
  });
}
showStep(0);
const lazy = new IntersectionObserver((entries) => {
  for (const { isIntersecting, target: v } of entries) {
    if (!isIntersecting) {
      v.pause();
      continue;
    }
    if (!v.src) {
      v.src = v.dataset.src;
      if (v.dataset.poster) v.poster = v.dataset.poster;
    }
    if (!reduced) v.play().catch(() => {});
  }
});
all("video[data-src]").forEach((v) => lazy.observe(v));

const [prev, next] = all(".arrows button");
function arrows() {
  prev.disabled = strip.scrollLeft <= 1;
  next.disabled = strip.scrollLeft + strip.clientWidth >= strip.scrollWidth - 1;
}
prev.onclick = () => strip.scrollBy({ left: -376, behavior: "smooth" });
next.onclick = () => strip.scrollBy({ left: 376, behavior: "smooth" });
strip.onscroll = arrows;
arrows();

const reel = $(".reel"),
  workflow = $(".workflow");
function fraction(section) {
  return Math.min(
    1,
    Math.max(
      0,
      (120 - section.getBoundingClientRect().top) /
        (section.offsetHeight - innerHeight),
    ),
  );
}
let last = 0;
function follow() {
  if (desktop.matches && !reduced) {
    const progress = fraction(reel);
    if (progress > 0 && progress < 1)
      strip.scrollLeft = progress * (strip.scrollWidth - strip.clientWidth);
    const current = Math.round(4 * fraction(workflow));
    if (current !== last) {
      showStep(current);
      last = current;
    }
  }
  const floating = $(".floating");
  if (floating)
    floating.hidden =
      $("#editor").getBoundingClientRect().top > innerHeight ||
      $(".cta").getBoundingClientRect().top < innerHeight ||
      !desktop.matches;
}
window.addEventListener("scroll", follow, { passive: true });
follow();

// Load the official Rive runtime only when the editor demonstration is in view.
const editor = $("#editor");
const watch = new IntersectionObserver(
  ([entry]) => {
    if (!entry.isIntersecting) return;
    watch.disconnect();
    const script = document.createElement("script");
    script.crossOrigin = "anonymous";
    script.integrity =
      "sha384-zf1R2eu9vW/7HPtc0oXGe8sjrWN0/O76ybLt4emO+xNimvmTMGiwIc68FYIKYaoo";
    script.src = "https://cdn.jsdelivr.net/npm/@rive-app/canvas@2.61.0/rive.js";
    function fallback() {
      editor.replaceChildren();
      const v = preview(editor, "carousel/clips");
      lazy.observe(v);
    }
    script.onerror = fallback;
    script.onload = () => {
      const demo = new window.rive.Rive({
        src: "https://public.cdn.opus.pro/assets/editor_new.riv",
        canvas: $("#editor canvas"),
        autoplay: !reduced,
        stateMachines: "State Machine 1",
        onLoadError: fallback,
        onLoad() {
          const resize = () => demo.resizeDrawingSurfaceToCanvas();
          resize();
          new ResizeObserver(resize).observe(editor);
        },
      });
    };
    document.head.append(script);
  },
  { rootMargin: "500px" },
);
watch.observe(editor);
