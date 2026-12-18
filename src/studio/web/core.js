/* BAMBOO Voice - thanh phan dung chung */
"use strict";

/* ---------------- Bieu tuong ---------------- */
const ICONS = {
  wave: "M4 10v4M8 6v12M12 3v18M16 7v10M20 10v4",
  type: "M4 7V5h16v2M9 19h6M12 5v14",
  mic: "M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3",
  redo: "M15 14l5-5-5-5M20 9H9.5a5.5 5.5 0 0 0 0 11H13",
  crop: "M6 2v14a2 2 0 0 0 2 2h14M18 22V8a2 2 0 0 0-2-2H2",
  split: "M12 3v18M5 8l-3 4 3 4M19 8l3 4-3 4",
  wave: "M2 12h2M6 8v8M10 5v14M14 8v8M18 10v4M22 12h-2",
  undo: "M9 14L4 9l5-5M4 9h10.5a5.5 5.5 0 0 1 0 11H11",
  sparkles: "M12 3l1.8 4.7 4.7 1.8-4.7 1.8L12 16l-1.8-4.7-4.7-1.8 4.7-1.8zM19 15l.8 2.2 2.2.8-2.2.8L19 21l-.8-2.2-2.2-.8 2.2-.8z",
  layers: "M12 3 2 8l10 5 10-5zM2 13l10 5 10-5M2 17.5l10 5 10-5",
  users: "M16 20v-1a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v1M9.5 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM21 20v-1a4 4 0 0 0-3-3.8M16 4.2a3.5 3.5 0 0 1 0 6.6",
  clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2",
  gear: "M4 6h9M17 6h3M15 4v4M4 12h3M11 12h9M9 10v4M4 18h11M19 18h1M17 16v4",
  play: "M7 4.5v15l13-7.5z",
  pause: "M6.5 4h4v16h-4zM13.5 4h4v16h-4z",
  download: "M12 3v12M7 10l5 5 5-5M4 20h16",
  folder: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
  trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5",
  edit: "M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4",
  star: "M12 3l2.8 5.7 6.2.9-4.5 4.4 1.1 6.2L12 17.3l-5.6 2.9 1.1-6.2L3 9.6l6.2-.9z",
  plus: "M12 5v14M5 12h14",
  upload: "M12 15V3M7 8l5-5 5 5M4 20h16",
  x: "M6 6l12 12M18 6 6 18",
  check: "M5 12.5l4.5 4.5L19 7",
  alert: "M12 8v5M12 16.5v.5M10.3 3.9 2.4 18a2 2 0 0 0 1.7 3h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z",
  copy: "M8 8h12v13H8zM5 16H4V3h12v2",
  more: "M12 5.5v.01M12 12v.01M12 18.5v.01",
  zap: "M13 2 4 14h7l-1 8 9-12h-7z",
  refresh: "M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7",
  record: "M12 18a6 6 0 1 0 0-12 6 6 0 0 0 0 12z",
  stop: "M6 6h12v12H6z",
  search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM20 20l-4-4",
  save: "M5 3h11l3 3v15H5zM8 3v5h7M8 21v-7h8v7",
  scissors: "M6 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM8.6 7.6 20 19M8.6 16.4 20 5",
  chevron: "M9 6l6 6-6 6",
  down: "M6 9l6 6 6-6",
  up: "M6 15l6-6 6 6",
  file: "M14 3H6v18h12V7zM14 3v4h4M9 13h6M9 17h6",
  eye: "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
  smile: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM8.5 14a4 4 0 0 0 7 0M9 9.5h.01M15 9.5h.01",
  sun: "M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10zM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4",
  moon: "M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z",
  dice: "M4 4h16v16H4zM8.5 8.5h.01M15.5 15.5h.01M15.5 8.5h.01M8.5 15.5h.01M12 12h.01",
  book: "M4 19V5a2 2 0 0 1 2-2h13v15H6a2 2 0 0 0-2 2 2 2 0 0 0 2 2h13",
  smile: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM8.5 14.5s1.3 2 3.5 2 3.5-2 3.5-2M9 9.5v.01M15 9.5v.01",
  info: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 11v5M12 8v.01",
  import: "M12 3v12M7 10l5 5 5-5M5 21h14",
  export: "M12 15V3M7 8l5-5 5 5M5 21h14",
  headphones: "M4 15v-3a8 8 0 0 1 16 0v3M4 15h3v5H4zM17 15h3v5h-3z",
  merge: "M6 3v6a6 6 0 0 0 6 6h6M15 12l3 3-3 3M6 21v-6",
  dup: "M8 8h12v12H8zM4 16V4h12",
  power: "M12 3v9M6.3 6.3a8 8 0 1 0 11.4 0",
  music: "M9 18V5l12-2v13M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0zM21 16a3 3 0 1 1-6 0 3 3 0 0 1 6 0z",
  sliders: "M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6",
  sparkle: "M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9zM19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8zM5 2l.6 1.4L7 4l-1.4.6L5 6l-.6-1.4L3 4l1.4-.6z",
  denoise: "M3 10v4M7 7v10M11 4v16M15 8v8M17.5 3.5l.7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7zM19 14v6M22 16v2",
  queue: "M4 6h16M4 12h16M4 18h10M18 16l3 2-3 2z",
};
function icon(name, cls = "") {
  const d = ICONS[name] || ICONS.info;
  return `<svg class="i ${cls}" viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`;
}
function hydrateIcons(root = document) {
  root.querySelectorAll("[data-icon]").forEach((el) => {
    el.innerHTML = icon(el.dataset.icon);
    el.removeAttribute("data-icon");
  });
  infoize(root);
}

/* ---------------- Chu thich (i): re chuot moi hien, giao dien gon ---------------- */
function infoIcon(text) {
  if (!text) return "";
  const t = String(text).replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
  return `<i class="info-i" tabindex="0" data-tip="${t}">${icon("info")}</i>`;
}
// Doi cac dong giai thich (.hint, mo ta dau trang) thanh bieu tuong (i)
function infoize(root = document) {
  if (!root || !root.querySelectorAll) return;
  root.querySelectorAll(".hint:not([id]):not(.keep)").forEach((el) => {
    const text = el.textContent.replace(/\s+/g, " ").trim();
    if (!text) { el.remove(); return; }
    const field = el.closest(".field");
    const label = field && [...field.children].find((c) => c.tagName === "LABEL" && !c.classList.contains("switch"));
    if (label && !label.querySelector(".info-i")) {
      const b = label.querySelector("b[id]");  // giu so lieu (vd "85%") nam cuoi nhan
      if (b) b.insertAdjacentHTML("beforebegin", infoIcon(text)); else label.insertAdjacentHTML("beforeend", infoIcon(text));
    } else el.insertAdjacentHTML("beforebegin", infoIcon(text));
    el.remove();
  });
  // Chu phu sau tieu de the ("— giai thich...") -> (i)
  root.querySelectorAll(".card-title .sub").forEach((el) => {
    const text = el.textContent.trim();
    if (!text.startsWith("—")) return;
    el.insertAdjacentHTML("beforebegin", infoIcon(text.replace(/^—\s*/, "").replace(/^./, (c) => c.toUpperCase())));
    el.remove();
  });
  root.querySelectorAll(".page-head p:not(.keep)").forEach((p) => {
    const h = p.parentElement && p.parentElement.querySelector("h1");
    const text = p.textContent.replace(/\s+/g, " ").trim();
    if (h && text && !h.querySelector(".info-i")) h.insertAdjacentHTML("beforeend", infoIcon(text));
    p.remove();
  });
}
(() => {
  let box = null, cur = null;
  const hide = () => { if (box) box.classList.remove("on"); cur = null; };
  const show = (el) => {
    if (!box) { box = document.createElement("div"); box.className = "tipbox"; document.body.appendChild(box); }
    cur = el;
    box.textContent = el.dataset.tip;
    box.classList.add("on");
    const r = el.getBoundingClientRect(), bw = box.offsetWidth, bh = box.offsetHeight;
    let x = Math.min(Math.max(8, r.left + r.width / 2 - bw / 2), window.innerWidth - bw - 8);
    let y = r.bottom + 8;
    if (y + bh > window.innerHeight - 8) y = r.top - bh - 8;
    box.style.left = x + "px"; box.style.top = Math.max(8, y) + "px";
  };
  document.addEventListener("mouseover", (e) => { const el = e.target.closest && e.target.closest("[data-tip]"); if (el && el !== cur) show(el); else if (!el && cur) hide(); });
  document.addEventListener("focusin", (e) => { const el = e.target.closest && e.target.closest("[data-tip]"); if (el) show(el); });
  document.addEventListener("focusout", hide);
  window.addEventListener("scroll", hide, true);
})();

/* ---------------- Tien ich ---------------- */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function h(html) {
  const t = document.createElement("template");
  t.innerHTML = html.trim();
  hydrateIcons(t.content);
  return t.content.firstElementChild;
}
function fmtClock(sec) {
  if (!isFinite(sec) || sec < 0) sec = 0;
  const m = Math.floor(sec / 60), s = Math.floor(sec % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}
function fmtSec(sec) {
  if (sec == null || !isFinite(sec)) return "";
  if (sec < 60) return `${(Math.round(sec * 10) / 10).toLocaleString("vi-VN")} giây`;
  const m = Math.floor(sec / 60), s = Math.round(sec % 60);
  return `${m} phút ${s ? s + " giây" : ""}`.trim();
}
function fmtNum(n) { return Number(n || 0).toLocaleString("vi-VN"); }
function fmtWhen(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (isNaN(d)) return iso;
  const p = (x) => String(x).padStart(2, "0");
  return `${p(d.getHours())}:${p(d.getMinutes())} · ${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()}`;
}
function dayLabel(iso) {
  const d = new Date(iso);
  if (isNaN(d)) return "Trước đó";
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const dd = new Date(d); dd.setHours(0, 0, 0, 0);
  const diff = Math.round((today - dd) / 86400000);
  if (diff === 0) return "Hôm nay";
  if (diff === 1) return "Hôm qua";
  return `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")}/${d.getFullYear()}`;
}
function debounce(fn, ms = 300) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}
function fileUrl(rel, dl = false) {
  return `/api/file?p=${encodeURIComponent(rel)}${dl ? "&dl=1" : ""}`;
}
function voiceAudioUrl(name, kind = "preview") {
  return `/api/voices/${encodeURIComponent(name)}/audio/${kind}?t=${state.voiceStamp}`;
}
function download(url) {
  const a = document.createElement("a");
  a.href = url; a.download = "";
  document.body.appendChild(a); a.click(); a.remove();
}
function autoGrow(ta, max = 520) {
  ta.style.height = "auto";
  ta.style.height = Math.min(ta.scrollHeight + 2, max) + "px";
}
// Chi gian ra khi chu tran (khong thu nho o nguoi dung da keo to)
function growOnly(ta, max = 520) {
  if (ta.scrollHeight > ta.clientHeight + 1 && ta.clientHeight < max) ta.style.height = Math.min(ta.scrollHeight + 2, max) + "px";
}
const SOURCE_LABEL = { clone: "Nhân bản", design: "Thiết kế", auto: "Tự động" };
const QUALITY = [["fast", "Nhanh"], ["balanced", "Cân bằng"], ["standard", "Chuẩn"]];
const AUTO = "__auto__";

const PALETTE = [
  ["#6366f1", "#8b5cf6"], ["#0ea5e9", "#6366f1"], ["#10b981", "#0ea5e9"], ["#f59e0b", "#ef4444"],
  ["#ec4899", "#8b5cf6"], ["#14b8a6", "#22c55e"], ["#f97316", "#ec4899"], ["#64748b", "#334155"],
];
function hashStr(s) { let x = 0; for (const c of s || "") x = (x * 31 + c.codePointAt(0)) >>> 0; return x; }
function initials(name) {
  const w = (name || "?").replace(/[^\p{L}\p{N}\s]/gu, " ").trim().split(/\s+/).filter(Boolean);
  const s = w.length > 1 ? w[0][0] + w[w.length - 1][0] : (w[0] || "?").slice(0, 2);
  return s.toUpperCase();
}
function avatar(name, cls = "") {
  if (name === AUTO) return `<span class="avatar ${cls}" style="background:linear-gradient(135deg,#94a3b8,#64748b)">${icon("dice")}</span>`;
  const [a, b] = PALETTE[hashStr(name) % PALETTE.length];
  return `<span class="avatar ${cls}" style="background:linear-gradient(135deg,${a},${b})">${esc(initials(name))}</span>`;
}

/* ---------------- Su kien & trang thai ---------------- */
const bus = {
  map: {},
  on(ev, fn) { (this.map[ev] = this.map[ev] || []).push(fn); },
  emit(ev, data) { (this.map[ev] || []).forEach((fn) => { try { fn(data); } catch (e) { console.error(e); } }); },
};
const state = { meta: null, settings: {}, voices: [], status: {}, voiceStamp: Date.now(), languages: [] };

/* ---------------- API ---------------- */
async function handle(r) {
  let d = null;
  try { d = await r.json(); } catch { throw new Error(`Máy chủ không phản hồi đúng (mã ${r.status})`); }
  if (!r.ok || (d && d.ok === false)) throw new Error((d && d.error) || `Lỗi ${r.status}`);
  return d;
}
const api = {
  get: (url) => fetch(url, { cache: "no-store" }).then(handle),
  post: (url, data) => fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data || {}) }).then(handle),
  upload: (url, fd) => fetch(url, { method: "POST", body: fd }).then(handle),
  del: (url) => fetch(url, { method: "DELETE" }).then(handle),
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// Tac vu nguoi dung da xac nhan huy: giao dien dung ngay, khong doi may chu bao ve
const CANCELLED_JOBS = new Set();
function confirmCancel(title) {
  return modal({
    title: "Hủy tác vụ?",
    body: `<p style="margin:0">${title ? `<b>${esc(title)}</b><br>` : ""}Tác vụ này đang chạy. Nếu hủy, phần đang làm dở sẽ bị bỏ và không được lưu lại. Các việc đang chờ phía sau sẽ chạy tiếp ngay.</p>`,
    foot: `<button class="btn" data-v="0">Tiếp tục chạy</button><button class="btn danger" data-v="1">${icon("x")} Hủy tác vụ</button>`,
    onMount: (bg, close) => {
      $$("[data-v]", bg).forEach((b) => b.addEventListener("click", () => close(b.dataset.v === "1")));
      $("[data-v='0']", bg).focus();
    },
  }).then((v) => !!v);
}
async function cancelJob(job, { ask = true } = {}) {
  if (!job || !job.id) return false;
  if (ask && !(await confirmCancel(job.title))) return false;
  CANCELLED_JOBS.add(job.id);
  try { await api.post(`/api/jobs/${job.id}/cancel`); } catch {}
  toast("Đã hủy tác vụ", "ok", 1800);
  return true;
}
async function pollJob(job, onUpdate) {
  let j = job;
  let fails = 0;
  for (;;) {
    if (j && CANCELLED_JOBS.has(j.id)) return { ...j, status: "cancelled", message: "Đã hủy" };
    onUpdate && onUpdate(j);
    if (j.status === "done") return j;
    if (j.status === "error") throw Object.assign(new Error(j.error || "Có lỗi xảy ra"), { job: j });
    if (j.status === "cancelled") return j;
    await sleep(j.status === "queued" ? 700 : 450);
    try { j = await api.get(`/api/jobs/${j.id}`); fails = 0; }
    catch (e) { if (++fails > 20) throw new Error("Mất kết nối tới máy chủ BAMBOO Voice"); }
  }
}
async function loadVoices(origin) {
  state.voices = await api.get("/api/voices");
  state.voiceStamp = Date.now();
  $("#navVoiceCount").textContent = state.voices.length;
  bus.emit("voices", state.voices);
  // dong bo thu vien giong giua cac luong
  try {
    if (typeof EMBED !== "undefined" && EMBED) { if (origin !== "parent") parent.postMessage({ t: "voices" }, "*"); }
    else if (typeof PT !== "undefined") Object.values(PT.frames).forEach((f) => { if (f.dataset.id !== origin && f.contentWindow) f.contentWindow.postMessage({ t: "voices" }, "*"); });
  } catch {}
  return state.voices;
}
function findVoice(name) { return state.voices.find((v) => v.name === name); }

/* ---------------- Thong bao & hop thoai ---------------- */
function toast(msg, type = "ok", ms = 3500) {
  const el = h(`<div class="toast ${type}">${icon(type === "err" ? "alert" : "check")}<div>${esc(msg)}</div></div>`);
  $("#toasts").appendChild(el);
  setTimeout(() => { el.style.opacity = "0"; el.style.transition = "opacity .3s"; setTimeout(() => el.remove(), 300); }, ms);
}
function modal({ title, body = "", foot = "", wide = false, onMount }) {
  return new Promise((resolve) => {
    const bg = h(`<div class="modal-bg"><div class="modal ${wide ? "wide" : ""}" role="dialog">
      <div class="modal-head">${esc(title)}</div><div class="modal-body"></div><div class="modal-foot"></div></div></div>`);
    const b = $(".modal-body", bg), f = $(".modal-foot", bg);
    if (typeof body === "string") b.innerHTML = body; else b.appendChild(body);
    if (typeof foot === "string") f.innerHTML = foot; else f.appendChild(foot);
    hydrateIcons(bg);
    const close = (v) => { bg.remove(); document.removeEventListener("keydown", onKey); resolve(v); };
    const onKey = (e) => { if (e.key === "Escape") close(null); };
    document.addEventListener("keydown", onKey);
    bg.addEventListener("mousedown", (e) => { if (e.target === bg) close(null); });
    document.body.appendChild(bg);
    onMount && onMount(bg, close);
  });
}
function confirmDialog(title, text, okText = "Đồng ý", danger = false) {
  return modal({
    title, body: `<p>${esc(text)}</p>`,
    foot: `<button class="btn" data-v="0">Hủy</button><button class="btn ${danger ? "danger" : "primary"}" data-v="1">${esc(okText)}</button>`,
    onMount: (bg, close) => {
      $$("[data-v]", bg).forEach((b) => b.addEventListener("click", () => close(b.dataset.v === "1")));
      $("[data-v='1']", bg).focus();
    },
  }).then((v) => !!v);
}
function promptDialog(title, label, value = "", { okText = "Lưu", multiline = false, hint = "" } = {}) {
  return modal({
    title,
    body: `<div class="field"><label>${esc(label)}</label>${multiline
      ? `<textarea class="input" rows="4"></textarea>` : `<input class="input">`}${hint ? `<span class="hint">${esc(hint)}</span>` : ""}</div>`,
    foot: `<button class="btn" data-v="0">Hủy</button><button class="btn primary" data-v="1">${esc(okText)}</button>`,
    onMount: (bg, close) => {
      const inp = $(".input", bg);
      inp.value = value;
      setTimeout(() => { inp.focus(); inp.select && inp.select(); }, 20);
      $("[data-v='0']", bg).onclick = () => close(null);
      $("[data-v='1']", bg).onclick = () => close(inp.value);
      inp.addEventListener("keydown", (e) => { if (e.key === "Enter" && !multiline) close(inp.value); });
    },
  });
}

/* ---------------- Trinh phat ---------------- */
let currentAudio = null;
class Player {
  constructor(src, { small = false, duration = null } = {}) {
    this.src = src;
    this.el = h(`<div class="player ${small ? "sm" : ""}">
      <button class="pbtn" title="Phát / Tạm dừng">${icon("play")}</button>
      <div class="bar"><div class="fill"></div></div>
      <span class="t">${duration ? fmtClock(duration) : "0:00"}</span></div>`);
    this.el._player = this;
    this.btn = $(".pbtn", this.el);
    this.fill = $(".fill", this.el);
    this.t = $(".t", this.el);
    this.duration = duration;
    this.audio = null;
    this.btn.onclick = () => this.toggle();
    $(".bar", this.el).addEventListener("mousedown", (e) => this.seek(e));
  }
  ensure() {
    if (this.audio) return this.audio;
    const a = new Audio();
    a.preload = "auto";
    a.src = this.src;
    a.addEventListener("timeupdate", () => this.render());
    a.addEventListener("loadedmetadata", () => { this.duration = a.duration; this.render(); });
    a.addEventListener("play", () => { this.btn.innerHTML = icon("pause"); });
    a.addEventListener("pause", () => { this.btn.innerHTML = icon("play"); });
    a.addEventListener("ended", () => { this.btn.innerHTML = icon("play"); });
    a.addEventListener("error", () => { this.t.textContent = "Lỗi tải"; });
    this.audio = a;
    return a;
  }
  render() {
    const a = this.audio;
    if (!a) return;
    const d = a.duration || this.duration || 0;
    this.fill.style.width = d ? `${(a.currentTime / d) * 100}%` : "0";
    this.t.textContent = this.el.classList.contains("sm") ? fmtClock(d - a.currentTime) : `${fmtClock(a.currentTime)} / ${fmtClock(d)}`;
  }
  toggle() {
    const a = this.ensure();
    if (a.paused) {
      if (currentAudio && currentAudio !== a) currentAudio.pause();
      currentAudio = a;
      a.play().catch(() => toast("Không phát được âm thanh", "err"));
    } else a.pause();
  }
  play() { const a = this.ensure(); if (a.paused) this.toggle(); }
  seek(e) {
    const a = this.ensure();
    const r = e.currentTarget.getBoundingClientRect();
    const go = () => { if (a.duration) { a.currentTime = ((e.clientX - r.left) / r.width) * a.duration; this.render(); } };
    if (a.readyState >= 1) go(); else a.addEventListener("loadedmetadata", go, { once: true });
  }
}
function quickPlay(url) {
  if (currentAudio) currentAudio.pause();
  const a = new Audio(url);
  currentAudio = a;
  a.play().catch(() => toast("Không phát được âm thanh", "err"));
  return a;
}

/* ---------------- Chon giong ---------------- */
class VoicePicker {
  constructor({ value = AUTO, onChange = null, allowAuto = true } = {}) {
    this.value = value;
    this.onChange = onChange;
    this.allowAuto = allowAuto;
    this.el = h(`<div class="vp"><button type="button" class="vp-btn"></button></div>`);
    this.btn = $(".vp-btn", this.el);
    this.btn.onclick = (e) => { e.stopPropagation(); this.pop ? this.close() : this.open(); };
    bus.on("voices", () => { if (this.value !== AUTO && !findVoice(this.value)) this.value = AUTO; this.renderBtn(); });
    this.renderBtn();
  }
  label(name) {
    if (name === AUTO) return ["Giọng tự động", "Mỗi lần tạo là một giọng ngẫu nhiên"];
    const v = findVoice(name);
    if (!v) return [name, "Không còn trong thư viện"];
    return [v.name, `${SOURCE_LABEL[v.source] || "Nhân bản"}${v.ref_sec ? " · mẫu " + String(v.ref_sec).replace(".", ",") + "s" : ""}${state.status.cached_voices?.includes(v.name) ? " · ⚡ sẵn sàng" : ""}${v.note ? " · " + v.note : ""}`];
  }
  renderBtn() {
    const [a, b] = this.label(this.value);
    this.btn.innerHTML = `${avatar(this.value)}<span class="meta"><b>${esc(a)}</b><span>${esc(b)}</span></span>${icon("down")}`;
  }
  set(v, silent = false) {
    this.value = v || AUTO;
    this.renderBtn();
    if (!silent && this.onChange) this.onChange(this.value);
  }
  open() {
    const pop = h(`<div class="vp-pop"><input class="input" placeholder="Tìm giọng…"><div class="vp-list"></div></div>`);
    this.pop = pop;
    this.el.appendChild(pop);
    const inp = $("input", pop), list = $(".vp-list", pop);
    const render = () => {
      const q = inp.value.toLowerCase().trim();
      const vs = state.voices.filter((v) => !q || v.name.toLowerCase().includes(q) || (v.note || "").toLowerCase().includes(q));
      let html = "";
      if (vs.length) {
        html += `<div class="vp-group">Thư viện giọng (${vs.length})</div>`;
        for (const v of vs) {
          const [, sub] = this.label(v.name);
          html += `<div class="vp-item ${v.name === this.value ? "sel" : ""}" data-v="${esc(v.name)}">${avatar(v.name)}
            <span class="meta"><b>${v.favorite ? "★ " : ""}${esc(v.name)}</b><span>${esc(sub)}</span></span>
            <button class="btn sm icon ghost" data-play="${esc(v.name)}" title="Nghe thử">${icon("play")}</button></div>`;
        }
      } else if (q) html += `<div class="vp-empty">Không có giọng nào khớp “${esc(q)}”</div>`;
      else html += `<div class="vp-empty">Thư viện chưa có giọng nào.<br><a href="#/clone">Nhân bản giọng đầu tiên →</a></div>`;
      if (this.allowAuto && !q) {
        html += `<div class="vp-group">Khác</div><div class="vp-item ${this.value === AUTO ? "sel" : ""}" data-v="${AUTO}">${avatar(AUTO)}
          <span class="meta"><b>Giọng tự động</b><span>Không cần giọng mẫu · mỗi lần một giọng khác</span></span></div>`;
      }
      list.innerHTML = html;
    };
    render();
    inp.addEventListener("input", render);
    inp.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { const f = $(".vp-item", list); if (f) { this.set(f.dataset.v); this.close(); } }
    });
    list.addEventListener("click", (e) => {
      const pb = e.target.closest("[data-play]");
      if (pb) { e.stopPropagation(); quickPlay(voiceAudioUrl(pb.dataset.play)); return; }
      const it = e.target.closest(".vp-item");
      if (it) { this.set(it.dataset.v); this.close(); }
    });
    pop.addEventListener("click", (e) => e.stopPropagation());
    setTimeout(() => inp.focus(), 10);
    this._outside = () => this.close();
    document.addEventListener("click", this._outside);
  }
  close() {
    if (this.pop) this.pop.remove();
    this.pop = null;
    document.removeEventListener("click", this._outside);
  }
}
function voiceOptions(selected, allowAuto = true) {
  let o = "";
  if (allowAuto) o += `<option value="${AUTO}" ${selected === AUTO ? "selected" : ""}>🎲 Giọng tự động</option>`;
  for (const v of state.voices) o += `<option value="${esc(v.name)}" ${v.name === selected ? "selected" : ""}>${v.favorite ? "★ " : ""}${esc(v.name)}</option>`;
  return o;
}
function languageOptions(selected) {
  return state.languages.map(([c, n]) => `<option value="${c}" ${c === selected ? "selected" : ""}>${esc(n)}</option>`).join("");
}
function segmented(options, value, onChange) {
  const el = h(`<div class="seg">${options.map(([v, l]) => `<button type="button" data-v="${v}" class="${String(v) === String(value) ? "on" : ""}">${esc(l)}</button>`).join("")}</div>`);
  el.value = value;
  el.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    $$("button", el).forEach((x) => x.classList.toggle("on", x === b));
    el.value = b.dataset.v;
    onChange && onChange(el.value);
  });
  el.set = (v) => { el.value = v; $$("button", el).forEach((x) => x.classList.toggle("on", x.dataset.v === String(v))); };
  return el;
}

/* ---------------- Tien trinh cong viec ---------------- */
class ProgressView {
  constructor(container, { onCancel = null, cancelText = "Hủy" } = {}) {
    this.el = h(`<div class="progress"><div class="msg"><span class="spin"></span><span class="m">Đang gửi yêu cầu…</span>
      <span class="el"></span>${onCancel ? `<button class="btn sm ghost">${esc(cancelText)}</button>` : ""}</div>
      <div class="pbar indet"><div></div></div></div>`);
    if (container._pv && container._pv !== this) container._pv.remove();
    container._pv = this;
    container.innerHTML = "";
    container.appendChild(this.el);
    this.container = container;
    if (typeof progressHook === "function") progressHook(container, 1);
    if (onCancel) $("button", this.el).onclick = async () => {
      const ok = await onCancel();
      if (ok !== false) this.cancelling();
    };
    this.t0 = Date.now();
    this.timer = setInterval(() => this.tick(), 250);
  }
  tick() {
    const el = (Date.now() - this.t0) / 1000;
    $(".el", this.el).textContent = fmtClock(el);
    if (this.job && this.job.status === "running" && this.job.eta && this.job.kind !== "batch") {
      const runEl = this.job.elapsed + (Date.now() - this.lastUpdate) / 1000;
      const pct = Math.min(96, (runEl / this.job.eta) * 100);
      const bar = $(".pbar", this.el);
      bar.classList.remove("indet");
      bar.firstElementChild.style.width = pct + "%";
    }
  }
  update(job) {
    this.job = job;
    this.lastUpdate = Date.now();
    $(".m", this.el).textContent = job.message || "Đang xử lý…";
    const bar = $(".pbar", this.el);
    if (job.kind === "batch" || (job.progress > 0 && !job.eta)) {
      bar.classList.remove("indet");
      bar.firstElementChild.style.width = Math.max(3, job.progress * 100) + "%";
    }
  }
  cancelling() {
    $(".m", this.el).textContent = "Đang hủy…";
    const b = $("button", this.el); if (b) b.disabled = true;
  }
  stop() { clearInterval(this.timer); }
  remove() {
    this.stop(); this.el.remove();
    if (!this._hooked && typeof progressHook === "function") { this._hooked = true; progressHook(this.container, -1); }
  }
}

/* ---------------- WAV ---------------- */
function encodeWav(samples, sr) {
  const buf = new ArrayBuffer(44 + samples.length * 2);
  const v = new DataView(buf);
  const w = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
  w(0, "RIFF"); v.setUint32(4, 36 + samples.length * 2, true); w(8, "WAVE"); w(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, sr, true);
  v.setUint32(28, sr * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, "data");
  v.setUint32(40, samples.length * 2, true);
  let o = 44;
  for (let i = 0; i < samples.length; i++, o += 2) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    v.setInt16(o, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return new Blob([buf], { type: "audio/wav" });
}

/* ---------------- Trinh cat song am ---------------- */
class WaveEditor {
  constructor(onChange) {
    this.onChange = onChange;
    this.el = h(`<div><div class="wave-wrap"><canvas></canvas><div class="wave-sel"></div><div class="wave-head hidden"></div>
      <div class="wave-handle" data-h="s"></div><div class="wave-handle" data-h="e"></div></div></div>`);
    this.wrap = $(".wave-wrap", this.el);
    this.canvas = $("canvas", this.el);
    this.selEl = $(".wave-sel", this.el);
    this.head = $(".wave-head", this.el);
    this.hs = $("[data-h=s]", this.el);
    this.he = $("[data-h=e]", this.el);
    this.data = null; this.sr = 0; this.start = 0; this.end = 0;
    this.bind();
    new ResizeObserver(() => this.draw()).observe(this.wrap);
  }
  get duration() { return this.data ? this.data.length / this.sr : 0; }
  get selLen() { return Math.max(0, this.end - this.start); }
  async load(blob) {
    const ab = await blob.arrayBuffer();
    const Ctx = window.AudioContext || window.webkitAudioContext;
    const ctx = new Ctx();
    let buf;
    try { buf = await ctx.decodeAudioData(ab); }
    finally { ctx.close(); }
    const n = buf.length, ch = buf.numberOfChannels;
    const mono = new Float32Array(n);
    for (let c = 0; c < ch; c++) { const d = buf.getChannelData(c); for (let i = 0; i < n; i++) mono[i] += d[i] / ch; }
    this.data = mono; this.sr = buf.sampleRate;
    this.start = 0; this.end = this.duration;
    if (this.duration > 15) this.autoBest(); else this.changed();
    this.draw();
  }
  bind() {
    let mode = null, anchor = 0;
    const tAt = (x) => {
      const r = this.wrap.getBoundingClientRect();
      return Math.max(0, Math.min(this.duration, ((x - r.left) / r.width) * this.duration));
    };
    this.wrap.addEventListener("mousedown", (e) => {
      if (!this.data) return;
      e.preventDefault();
      const hh = e.target.dataset.h;
      if (hh) mode = hh;
      else { mode = "new"; anchor = tAt(e.clientX); this.start = this.end = anchor; }
      const move = (ev) => {
        const t = tAt(ev.clientX);
        if (mode === "s") this.start = Math.min(t, this.end - 0.3);
        else if (mode === "e") this.end = Math.max(t, this.start + 0.3);
        else { this.start = Math.min(anchor, t); this.end = Math.max(anchor, t); }
        this.drawSel();
      };
      const up = () => {
        document.removeEventListener("mousemove", move);
        document.removeEventListener("mouseup", up);
        if (this.end - this.start < 0.3) { this.start = 0; this.end = this.duration; }
        mode = null; this.drawSel(); this.changed();
      };
      document.addEventListener("mousemove", move);
      document.addEventListener("mouseup", up);
    });
  }
  changed() { this.drawSel(); this.onChange && this.onChange(this); }
  draw() {
    const c = this.canvas, r = this.wrap.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    c.width = Math.max(1, r.width * dpr); c.height = Math.max(1, r.height * dpr);
    const g = c.getContext("2d");
    g.clearRect(0, 0, c.width, c.height);
    if (!this.data) return;
    const W = c.width, H = c.height, mid = H / 2;
    const step = this.data.length / W;
    const col = getComputedStyle(document.documentElement).getPropertyValue("--primary").trim() || "#4f46e5";
    g.fillStyle = col;
    let peak = 0.01;
    for (let i = 0; i < this.data.length; i += 64) peak = Math.max(peak, Math.abs(this.data[i]));
    for (let x = 0; x < W; x++) {
      let mn = 1, mx = -1;
      const a = Math.floor(x * step), b = Math.min(this.data.length, Math.floor((x + 1) * step));
      for (let i = a; i < b; i += Math.max(1, Math.floor((b - a) / 40))) { const s = this.data[i]; if (s < mn) mn = s; if (s > mx) mx = s; }
      if (mx < mn) continue;
      const y1 = mid - (mx / peak) * mid * 0.92, y2 = mid - (mn / peak) * mid * 0.92;
      g.globalAlpha = 0.85;
      g.fillRect(x, y1, Math.max(1, dpr * 0.8), Math.max(1, y2 - y1));
    }
    this.drawSel();
  }
  drawSel() {
    if (!this.data) return;
    const d = this.duration;
    const l = (this.start / d) * 100, w = ((this.end - this.start) / d) * 100;
    this.selEl.style.left = l + "%"; this.selEl.style.width = w + "%";
    this.hs.style.left = l + "%"; this.he.style.left = (l + w) + "%";
  }
  selectAll() { this.start = 0; this.end = this.duration; this.changed(); }
  autoBest(minS = 6, maxS = 12) {
    const d = this.data, sr = this.sr;
    if (!d) return;
    if (this.duration <= maxS) { this.selectAll(); return; }
    let peak = 0; for (let i = 0; i < d.length; i += 32) peak = Math.max(peak, Math.abs(d[i]));
    const thr = peak * 0.06;
    let s = 0; while (s < d.length && Math.abs(d[s]) < thr) s++;
    s = Math.max(0, s - Math.floor(0.1 * sr));
    const hop = Math.floor(0.02 * sr);
    let best = s + Math.floor(10 * sr), bestE = Infinity;
    for (let p = s + Math.floor(minS * sr); p < Math.min(d.length - hop, s + Math.floor(maxS * sr)); p += hop) {
      let e = 0; for (let i = p; i < p + hop; i++) e += d[i] * d[i];
      if (e < bestE) { bestE = e; best = p + hop / 2; }
    }
    this.start = s / sr; this.end = Math.min(this.duration, best / sr);
    this.changed();
  }
  playSel() {
    this.stopPlay();
    if (!this.data) return;
    const Ctx = window.AudioContext || window.webkitAudioContext;
    const ctx = new Ctx();
    const a = Math.floor(this.start * this.sr), b = Math.floor(this.end * this.sr);
    const buf = ctx.createBuffer(1, b - a, this.sr);
    buf.copyToChannel(this.data.subarray(a, b), 0);
    const src = ctx.createBufferSource();
    src.buffer = buf; src.connect(ctx.destination); src.start();
    const t0 = ctx.currentTime;
    this.playing = { ctx, src };
    this.head.classList.remove("hidden");
    const anim = () => {
      if (!this.playing) return;
      const t = this.start + (ctx.currentTime - t0);
      this.head.style.left = (t / this.duration) * 100 + "%";
      if (t < this.end) requestAnimationFrame(anim);
    };
    anim();
    src.onended = () => this.stopPlay();
    this.onChange && this.onChange(this);
  }
  stopPlay() {
    if (this.playing) { try { this.playing.src.stop(); } catch {} this.playing.ctx.close(); }
    this.playing = null;
    this.head.classList.add("hidden");
    this.onChange && this.onChange(this);
  }
  async exportWav(targetSr = 24000) {
    const a = Math.floor(this.start * this.sr), b = Math.floor(this.end * this.sr);
    const seg = this.data.slice(a, b);
    if (this.sr === targetSr) return encodeWav(seg, targetSr);
    const len = Math.ceil((seg.length * targetSr) / this.sr);
    const off = new OfflineAudioContext(1, len, targetSr);
    const buf = off.createBuffer(1, seg.length, this.sr);
    buf.copyToChannel(seg, 0);
    const src = off.createBufferSource();
    src.buffer = buf; src.connect(off.destination); src.start();
    const out = await off.startRendering();
    return encodeWav(out.getChannelData(0), targetSr);
  }
}

/* ---------------- Ghi am ---------------- */
class Recorder {
  async start() {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    const types = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];
    const mime = types.find((t) => window.MediaRecorder && MediaRecorder.isTypeSupported(t)) || "";
    this.rec = new MediaRecorder(this.stream, mime ? { mimeType: mime } : undefined);
    this.chunks = [];
    this.rec.ondataavailable = (e) => e.data.size && this.chunks.push(e.data);
    this.rec.start(250);
    this.t0 = Date.now();
  }
  stop() {
    return new Promise((resolve) => {
      this.rec.onstop = () => {
        this.stream.getTracks().forEach((t) => t.stop());
        resolve(new Blob(this.chunks, { type: this.rec.mimeType || "audio/webm" }));
      };
      this.rec.stop();
    });
  }
}
