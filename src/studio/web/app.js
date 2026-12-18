/* BAMBOO Voice - cac trang */
"use strict";

function tagHtml(t) { return esc(t); }
// ---- Thoi luong muc tieu / hau ky / nhac nen (dung chung cho Doc van ban, Hang loat, the ket qua)
const MASTER_OPTS = [["none", "Không xử lý"], ["social", "TikTok / Reels / Facebook (−14 LUFS)"], ["youtube", "YouTube (−14 LUFS)"],
  ["ads", "Quảng cáo — to, rõ (−12 LUFS)"], ["podcast", "Podcast (−16 LUFS)"], ["audiobook", "Sách nói (−18 LUFS)"]];
const MASTER_SHORT = { social: "TikTok/Reels", youtube: "YouTube", ads: "Quảng cáo", podcast: "Podcast", audiobook: "Sách nói" };
const UNDER_OPTS = [["-8", "−8 dB (nhạc rõ)"], ["-10", "−10 dB"], ["-12", "−12 dB (khuyên dùng)"], ["-15", "−15 dB"], ["-18", "−18 dB (nhạc rất nhỏ)"]];
const TARGETS = [["0", "Tắt"], ["15", "15 giây"], ["30", "30 giây"], ["45", "45 giây"], ["60", "60 giây"], ["c", "Tùy chỉnh…"]];
function opts(list, sel) { return list.map(([v, l]) => `<option value="${v}" ${String(v) === String(sel) ? "selected" : ""}>${esc(l)}</option>`).join(""); }
async function loadMusic() { try { state.music = await api.get("/api/music"); } catch { state.music = state.music || []; } return state.music; }
function musicOptions(sel) {
  return `<option value="">Không ghép nhạc</option>` + (state.music || []).map((m) => `<option value="${esc(m.name)}" ${m.name === sel ? "selected" : ""}>${esc(m.name)}</option>`).join("");
}
// Khoi tuy chon "Ban ghep" (prefix: doc/ba). Tra ve ham doc gia tri.
function outputOptsHtml(pf, dflt) {
  const tg = String(dflt.target_sec || 0);
  const custom = tg !== "0" && !TARGETS.some(([v]) => v === tg);
  return `<div class="field"><label>Thời lượng mục tiêu${pf === "ba" ? " (mỗi đoạn)" : ""}</label>
      <div class="row" style="gap:6px"><select class="input grow" id="${pf}Target">${opts(TARGETS, custom ? "c" : tg)}</select>
      <input class="input ${custom ? "" : "hidden"}" style="width:90px" type="number" min="3" max="600" step="1" id="${pf}TargetN" value="${custom ? tg : 45}" title="giây"></div>
      <span class="hint">Tự chỉnh tốc độ (±10%) và khoảng nghỉ để vừa thời lượng; dư nhiều sẽ gợi ý câu nên bỏ.</span></div>
    <div class="field"><label>Hậu kỳ</label><select class="input" id="${pf}Master">${opts(MASTER_OPTS, dflt.master || "none")}</select>
      <span class="hint">Lọc trầm, giảm tiếng xì, nén, chuẩn độ to theo nền tảng. Nghe so sánh trước/sau ở kết quả.</span></div>
    <div class="field"><label>Nhạc nền</label>
      <div class="row" style="gap:6px"><select class="input grow" id="${pf}Music">${musicOptions(dflt.music)}</select>
        <button class="btn icon" id="${pf}MusicUp" title="Thêm bài nhạc (MP3, WAV, FLAC, OGG)">${icon("upload")}</button></div>
      <div class="row ${dflt.music ? "" : "hidden"}" style="gap:6px;margin-top:6px" id="${pf}MusicRow">
        <span class="small muted">Nhạc dưới giọng</span><select class="input sm grow" id="${pf}Under">${opts(UNDER_OPTS, String(dflt.under_db ?? -12))}</select></div>
      <input type="file" id="${pf}MusicFile" accept="audio/*,.mp3,.wav,.flac,.ogg" hidden>
      <span class="hint">Xuất thêm bản có nhạc: nhạc tự nhỏ khi có giọng, tự lên khi hết giọng, lặp nếu bài ngắn, mờ dần ở cuối.</span></div>`;
}
function bindOutputOpts(pf, lsKey) {
  const save = () => LS.set(lsKey, readOutputOpts(pf));
  $(`#${pf}Target`).onchange = (e) => { $(`#${pf}TargetN`).classList.toggle("hidden", e.target.value !== "c"); save(); };
  $(`#${pf}TargetN`).onchange = save;
  $(`#${pf}Master`).onchange = save;
  $(`#${pf}Under`).onchange = save;
  $(`#${pf}Music`).onchange = (e) => { $(`#${pf}MusicRow`).classList.toggle("hidden", !e.target.value); save(); };
  $(`#${pf}MusicUp`).onclick = () => $(`#${pf}MusicFile`).click();
  $(`#${pf}MusicFile`).onchange = async (e) => {
    const f = e.target.files[0]; e.target.value = "";
    if (!f) return;
    const fd = new FormData(); fd.append("file", f, f.name);
    try {
      const r = await api.upload("/api/music", fd);
      await loadMusic();
      document.querySelectorAll("select[id$='Music']").forEach((sel) => { const v = sel.value; sel.innerHTML = musicOptions(v); });
      $(`#${pf}Music`).value = r.name; $(`#${pf}MusicRow`).classList.remove("hidden"); save();
      toast(`Đã thêm bài “${r.name}” vào thư viện nhạc`);
    } catch (er) { toast(er.message, "err", 6000); }
  };
}
function readOutputOpts(pf) {
  const tv = $(`#${pf}Target`).value;
  const target = tv === "c" ? Math.max(0, Number($(`#${pf}TargetN`).value) || 0) : Number(tv);
  const file = $(`#${pf}Music`).value;
  return { target_sec: target || 0, master: $(`#${pf}Master`).value, music: file ? { file, under_db: Number($(`#${pf}Under`).value) } : null };
}
/* "Luong": moi chuc nang (Doc van ban, Nhan ban, Thiet ke, Sua am thanh, Loc on) mo duoc nhieu ban chay doc lap.
   Luong 1 = trang chinh; cac luong khac = 1 khung (iframe) chay rieng trang do (?luong=<id>&page=<trang>). */
const EMBED = (() => { const q = new URLSearchParams(location.search); return q.get("luong") ? { id: q.get("luong"), page: q.get("page") || "doc" } : null; })();
const LS_DRAFT = /^(docText|emText|edProject|edWordsSrc)$/;   // ban nhap: moi luong co rieng, khong lay cua luong 1
const LS = {
  key(k) { return EMBED ? `ovs.L${EMBED.id}.${k}` : "ovs." + k; },
  get(k, d) {
    try {
      let v = localStorage.getItem(this.key(k));
      if (v == null && EMBED && !LS_DRAFT.test(k)) v = localStorage.getItem("ovs." + k);   // luong moi: dung thiet lap cua luong 1
      return v == null ? d : JSON.parse(v);
    } catch { return d; }
  },
  set(k, v) { try { localStorage.setItem(this.key(k), JSON.stringify(v)); } catch {} },
};
const pages = {};
// Cau duoc doc bang OmniVoice? (Cai dat chon OmniVoice, chua tai Drama-3, hoac giong tu dong/thiet ke)
function usesOmni(voice) {
  const st = state.settings || {};
  return (st.tts_engine || "drama") === "omni" || !(state.meta && state.meta.drama_ready) || !voice || voice === AUTO;
}
let currentPage = null;

function go(page) {
  if (EMBED && page !== EMBED.page) { parent.postMessage({ t: "go", page }, "*"); return; }
  location.hash = "#/" + page;
}
function useVoice(name) {
  if (EMBED && EMBED.page !== "doc") { parent.postMessage({ t: "useVoice", name }, "*"); return; }
  go("doc");
  setTimeout(() => { pages.doc.picker.set(name); $("#docText").focus(); }, 30);
}
async function openFolder(what) {
  try { await api.post("/api/open", { what }); } catch (e) { toast(e.message, "err"); }
}
function switchRow(id, label, sub, checked) {
  return `<label class="switch"><input type="checkbox" id="${id}" ${checked ? "checked" : ""}><span class="tr"></span>
    <span class="txt">${esc(label)}${sub ? infoIcon(sub) : ""}</span></label>`;
}
async function saveVoiceFromAudio({ file, text, source, instruct = "", language = "", suggested = "" }) {
  let name = await promptDialog("Lưu giọng vào thư viện", "Tên giọng", suggested, {
    hint: "Lần sau chỉ cần chọn tên này là dùng được ngay, không phải phân tích lại.",
  });
  if (name == null) return null;
  name = name.trim();
  if (!name) { toast("Hãy nhập tên giọng", "err"); return null; }
  let overwrite = false;
  if (findVoice(name)) {
    overwrite = await confirmDialog("Trùng tên", `Đã có giọng “${name}”. Ghi đè giọng cũ?`, "Ghi đè", true);
    if (!overwrite) return null;
  }
  try {
    const r = await api.post("/api/voices/from-audio", { file, text, name, source, instruct, language, overwrite });
    toast("Đang lưu giọng…");
    const j = await pollJob(r.job);
    if (j.status !== "done") return null;
    await loadVoices();
    toast(`Đã lưu giọng “${j.result.name}” vào thư viện`);
    return j.result.name;
  } catch (e) { toast(e.message, "err", 6000); return null; }
}

/* =====================================================================
   DOC VAN BAN
   ===================================================================== */
/* Cai dat / trang thai model Drama-3 (dung o Doc van ban va Cai dat) */
function gb(b) { return (b / 1024 ** 3).toFixed(1).replace(".", ",") + " GB"; }
class DramaSetup {
  constructor(box, { manage = false, onStatus = null } = {}) {
    this.box = box; this.manage = manage; this.onStatus = onStatus;
    this.refresh();
  }
  async refresh() {
    clearTimeout(this.timer);
    if (!this.box.isConnected) return;
    let s;
    try { s = await api.get("/api/emotion/status"); } catch (e) { return; }
    this.st = s;
    if (state.meta) state.meta.drama_ready = !!s.installed;
    state.emoDirs = Object.fromEntries((s.directions || []).map((d) => [d.vi, d.tag]));
    this.onStatus && this.onStatus(s);
    const box = this.box, dl = s.download;
    if (s.installed) {
      box.innerHTML = this.manage ? `<div class="row" style="gap:10px;flex-wrap:wrap">
          <span class="badge ok">${icon("check")} Đã cài</span>
          <span class="small muted grow">${s.running ? "Đang chạy trên GPU, tạo giọng sẽ nhanh. Tự trả GPU sau 10 phút không dùng." : "Đang nghỉ. Lần tạo đầu sẽ nạp model vào GPU (khoảng 1–3 phút)."}</span>
          ${s.running ? `<button class="btn sm" data-d="release">${icon("power")} Trả GPU</button>` : ""}
          <button class="btn sm ghost" data-d="folder">${icon("folder")} Thư mục model</button></div>
          <p class="small muted" style="margin:8px 0 0">Giấy phép model Drama-3: Fish Audio Research License (nghiên cứu / phi thương mại). Dùng cho quảng cáo, bán hàng cần giấy phép thương mại của Fish Audio.</p>` : "";
      box.classList.toggle("hidden", !this.manage);
      if (s.running && this.manage) this.timer = setTimeout(() => this.refresh(), 15000);
    } else {
      box.classList.remove("hidden");
      const warn = [];
      if (!s.platform_ok) warn.push("Chỉ chạy trên Windows hoặc Linux có card NVIDIA.");
      else if (!s.gpu) warn.push("Không thấy card NVIDIA — model này bắt buộc chạy trên GPU NVIDIA RTX 20xx trở lên.");
      else if (!s.gpu_ok) warn.push(`Card ${esc(s.gpu.name)} quá cũ (cần RTX 20xx trở lên).`);
      if (s.ram_gb && s.ram_gb < 16) warn.push(`Máy có ${String(s.ram_gb).replace(".", ",")} GB RAM — model cần khoảng 10 GB RAM trống, nên có 16 GB trở lên.`);
      const need = (s.total_bytes - s.have_bytes) / 1024 ** 3 + 1;
      if (s.disk_free_gb != null && s.disk_free_gb < need) warn.push(`Ổ đĩa còn trống ${String(s.disk_free_gb).replace(".", ",")} GB, cần khoảng ${need.toFixed(0)} GB.`);
      const running = dl && dl.running;
      const pct = running && dl.total ? Math.min(100, (dl.done / dl.total) * 100) : (s.have_bytes / s.total_bytes) * 100;
      box.innerHTML = `${this.manage ? "" : `<div class="card-title">${icon("download")} Cài model đọc giọng Drama-3 (một lần)</div>`}
        <p class="small" style="margin:0 0 10px">Mọi giọng đọc được tạo bằng model Drama-3 (có cảm xúc). Cần tải engine Orbiq và model bản nén 2-bit, tổng khoảng <b>${gb(s.total_bytes)}</b>. Tải bị ngắt thì bấm lại để tải tiếp, không mất phần đã tải.</p>
        <div class="small muted">Máy bạn: ${s.gpu ? `${esc(s.gpu.name)} · ${String(s.gpu.vram).replace(".", ",")} GB VRAM` : "không thấy GPU NVIDIA"}${s.ram_gb ? ` · RAM ${String(s.ram_gb).replace(".", ",")} GB` : ""}${s.disk_free_gb != null ? ` · ổ đĩa trống ${String(s.disk_free_gb).replace(".", ",")} GB` : ""}</div>
        ${warn.length ? `<div class="banner warn mt-s">${warn.join("<br>")}</div>` : ""}
        <div class="banner info mt-s">${icon("info")} <span><b>Giấy phép:</b> model Drama-3 dùng Fish Audio Research License — chỉ cho nghiên cứu / phi thương mại. Dùng cho video quảng cáo, bán hàng cần mua giấy phép thương mại của Fish Audio. Engine Orbiq mã nguồn mở Apache-2.0.</span></div>
        ${running || s.have_bytes ? `<div class="mt"><div class="row small"><span>${esc(running ? dl.label : "Đã tải một phần")}</span><span class="grow"></span><b>${running ? `${gb(dl.done)} / ${gb(dl.total || 0)}` : `${gb(s.have_bytes)} / ${gb(s.total_bytes)}`}</b></div><div class="pbar"><div style="width:${pct.toFixed(1)}%"></div></div></div>` : ""}
        ${dl && dl.error && !running ? `<div class="banner err mt-s">${esc(dl.error)}</div>` : ""}
        <div class="row mt">${running ? `<button class="btn" data-d="cancel">${icon("x")} Tạm dừng tải</button>`
          : `<button class="btn primary" data-d="install" ${!s.gpu_ok && !s.mock ? "disabled" : ""}>${icon("download")} ${s.have_bytes ? "Tải tiếp" : "Tải & cài đặt"}</button>`}
          <span class="grow"></span><button class="btn ghost sm" data-d="folder">${icon("folder")} Thư mục model</button></div>`;
      if (running) this.timer = setTimeout(() => this.refresh(), 1000);
    }
    hydrateIcons(box);
    box.onclick = async (e) => {
      const b = e.target.closest("[data-d]"); if (!b) return;
      const a = b.dataset.d;
      if (a === "install") { await api.post("/api/emotion/install", {}); setTimeout(() => this.refresh(), 300); }
      if (a === "cancel") { await api.post("/api/emotion/cancel", {}); setTimeout(() => this.refresh(), 600); }
      if (a === "folder") openFolder(this.st.folder);
      if (a === "release") { await api.post("/api/emotion/release", {}); toast("Đã trả GPU"); this.refresh(); }
    };
  }
}

pages.doc = {
  init(root) {
    const st = state.settings;
    root.innerHTML = `
      <div class="page-head"><div><h1>Đọc văn bản</h1><p>Chọn giọng trong thư viện, nhập nội dung (có thể kèm cảm xúc: vui, buồn, hào hứng, cười, thở dài…) rồi bấm tạo. Mọi giọng đọc bằng model Drama-3, chạy hoàn toàn trên máy.</p></div></div>
      <div id="docBanner"></div>
      <div class="card hidden" id="docDrama"></div>
      <div class="grid-2">
        <div class="stack">
          <div class="card editor">
            <div class="em-auto doc-auto">
              <button class="btn sm primary-soft" id="docAuto">${icon("sparkles")} AI tự chèn cảm xúc</button>
              <div id="docStyle"></div>
              <label class="em-chk"><input type="checkbox" id="docExtras"> Thêm cười, ngừng, nhấn mạnh</label>
              <i class="info-i" tabindex="0" data-tip="AI đọc từng câu (từ ngữ, dấu chấm than, câu hỏi, lời mời ghé…) và chèn cảm xúc hợp với thể loại bạn chọn, đặt ở đầu câu. Thẻ cũ sẽ được thay bằng kết quả mới; bấm Hoàn tác để lấy lại bản trước. Bạn vẫn sửa tay thoải mái.">${icon("info")}</i>
              <button class="btn sm ghost" id="docRules" title="Tự chỉnh quy tắc AI dùng để chèn cảm xúc">${icon("gear")} Quy tắc</button>
              <span class="grow"></span><button class="btn sm ghost hidden" id="docUndo">${icon("undo")} Hoàn tác</button>
            </div>
            <textarea id="docText" placeholder="Nhập hoặc dán nội dung cần đọc vào đây…&#10;&#10;Ví dụ: [hào hứng] Chào cả nhà! Hôm nay Tân Á có một mẫu sofa cực xịn. [ấm áp] Ngồi lên là thấy êm, [cười] ai cũng muốn ngồi mãi.&#10;Số, ngày tháng, giờ, đơn vị (kg, m², %), tiền (500k, 12.500.000đ) được tự đọc đúng kiểu tiếng Việt."></textarea>
            <div class="editor-bar">
              <button class="btn sm ghost" id="docEmoBtn">${icon("smile")} Chèn cảm xúc</button>
              <button class="btn sm ghost" id="docPrevBtn">${icon("eye")} Xem cách đọc</button>
              <button class="btn sm ghost" id="docClear">${icon("x")} Xóa</button>
              <span class="info" id="docInfo"></span>
            </div>
            <div class="doc-emo hidden" id="docEmo">
              <div class="emo-bar"><span class="lbl">Cảm xúc <i class="info-i" tabindex="0" data-tip="Đặt con trỏ vào chỗ muốn đổi cảm xúc rồi bấm. Cảm xúc [ ] có tác dụng từ chỗ đó tới cảm xúc tiếp theo.">${icon("info")}</i></span><div class="emo-chips" id="docDirs"></div></div>
              <div class="emo-bar"><span class="lbl">Âm thanh</span><div class="emo-chips" id="docSounds"></div></div>
              <div class="emo-bar"><span class="lbl">Chỉ đổi vài chữ <i class="info-i" tabindex="0" data-tip="Bôi đen vài chữ rồi bấm để chỉ những chữ đó đổi cách đọc.">${icon("info")}</i></span><div class="emo-chips" id="docPaired"></div></div>
              <div class="emo-bar"><span class="lbl">Tự mô tả</span><div class="row" style="gap:8px;flex:1"><input class="input" id="docCustom" placeholder="VD: giọng MC livestream sôi nổi" style="flex:1"><button class="btn sm" id="docCustomBtn">${icon("plus")} Chèn</button></div></div>
            </div>
            <div id="docPreview"></div>
          </div>
          <div id="docProgress" class="mt"></div>
          <div id="docResHead" class="reshead hidden"><span class="cnt"></span><span class="grow"></span>
            <button class="btn sm ghost" id="docFoldAll">${icon("down")} Thu gọn tất cả</button>
            <button class="btn sm ghost" id="docHideOld">${icon("x")} Ẩn các phiên cũ</button></div>
          <div id="docResults" class="mt"></div>
        </div>
        <div class="stack">
          <div class="card">
            <div class="field"><label>Giọng đọc</label><div id="docPicker"></div>
              <span class="hint"><a href="#/library">Quản lý thư viện giọng</a> · <a href="#/clone">Thêm giọng mới</a></span></div>
            <div class="field"><label>Tốc độ đọc</label>
              <div class="range"><input type="range" id="docSpeed" min="0.5" max="1.6" step="0.05" value="1"><span class="val" id="docSpeedV">1,00×</span>
              <button class="btn sm icon ghost" id="docSpeedReset" title="Về mặc định">${icon("refresh")}</button></div></div>
            <div class="field"><label style="display:flex;align-items:center;gap:6px">Độ biến hoá <i class="info-i" tabindex="0" data-tip="Thấp: đọc ổn định, ít bất ngờ. Cao: cảm xúc phóng khoáng hơn nhưng dễ lệch giọng. Khuyên dùng 0,5.">${icon("info")}</i></label>
              <div class="range"><input type="range" id="docTemp" min="0.2" max="0.9" step="0.05"><span class="val" id="docTempV"></span></div></div>
            <div class="field"><label>Chất giọng</label><div id="docTone"></div><span class="hint">Ấm hơn: dày, trầm ấm · Sáng hơn: trong, rõ chữ hơn.</span></div>
            ${outputOptsHtml("doc", Object.assign({ target_sec: 0, master: "none" }, (() => { const o = LS.get("docOut", {}); return { target_sec: o.target_sec, master: o.master, music: o.music && o.music.file, under_db: o.music && o.music.under_db }; })()))}
            <div class="field"><label>Số bản tạo</label><div id="docVariants"></div><span class="hint">Mỗi lần đọc một khác. Tạo 2–4 bản cả bài để nghe so sánh rồi chọn bản ưng nhất.</span></div>
            <div class="field">${switchRow("docNorm", "Đọc số kiểu tiếng Việt", "Số, ngày, giờ, đơn vị, tiền tệ + từ điển phát âm", st.normalize)}</div>
            <div class="field">${switchRow("docSplit", "Sửa được từng câu", "Câu nào chưa ổn thì tạo lại riêng câu đó", LS.get("docSplit", true))}</div>
            <div class="field doc-srt">
              ${switchRow("docSrtOn", "Tải kèm phụ đề .srt", "Bấm Tải về sẽ tải cả file âm thanh lẫn phụ đề cùng tên, kéo thẳng vào CapCut", LS.get("docSrtOn", false))}
              <div class="doc-srt-opt">
                <div id="docSrtLines"></div>
                <div class="em-srt-w"><span>Tối đa</span><input type="number" class="input" id="docSrtN" min="1" max="20" step="1" value="${st.sub_words || 7}"><span>từ mỗi dòng</span></div>
              </div>
            </div>
            <details class="adv"><summary>${icon("chevron")} Tùy chọn nâng cao</summary>
              <div class="field"><label>Ngôn ngữ</label><select class="input" id="docLang">${languageOptions(st.language)}</select></div>
              <div class="field"><label>Khoảng nghỉ giữa các câu (ms)</label><input class="input" id="docPause" type="number" min="0" max="3000" step="50" value="${LS.get("docPause", 600)}">
                <span class="hint">Khi bật “Sửa được từng câu”. Xuống dòng sẽ nghỉ dài gấp đôi.</span></div>
              <div class="field"><label>Hạt giống (seed)</label>
                <div class="row"><input class="input grow" id="docSeed" type="number" placeholder="Ngẫu nhiên"><button class="btn icon" id="docSeedClear" title="Ngẫu nhiên">${icon("dice")}</button></div>
                <span class="hint">Cùng seed + cùng nội dung = cách đọc gần giống nhau. Để trống để mỗi lần đọc tự nhiên khác nhau.</span></div>
            </details>
            <button class="btn primary big mt" id="docGo">${icon("wave")} Tạo giọng nói <kbd>${state.meta.platform === "mac" ? "⌘+Enter" : "Ctrl+Enter"}</kbd></button>
          </div>
        </div>
      </div>`;
    this.picker = new VoicePicker({ value: LS.get("docVoice", AUTO), allowAuto: false, onChange: (v) => LS.set("docVoice", v) });
    $("#docPicker").appendChild(this.picker.el);
    bindOutputOpts("doc", "docOut");
    this.variants = segmented([["1", "1 bản"], ["2", "2"], ["3", "3"], ["4", "4"]], String(LS.get("docVariants", "1")), (v) => LS.set("docVariants", v));
    $("#docVariants").appendChild(this.variants);
    loadMusic().then(() => { const sel = $("#docMusic"); if (sel) { const v = (LS.get("docOut", {}).music || {}).file || ""; sel.innerHTML = musicOptions(v); $("#docMusicRow").classList.toggle("hidden", !sel.value); } });
    this.tone = segmented([["natural", "Tự nhiên"], ["warm", "Ấm hơn"], ["bright", "Sáng hơn"]], st.tone || "natural");
    $("#docTone").appendChild(this.tone);
    const tp = $("#docTemp");
    tp.value = LS.get("emTemp", 0.5);
    const showT = () => { $("#docTempV").textContent = Number(tp.value).toFixed(2).replace(".", ","); };
    tp.oninput = () => { showT(); LS.set("emTemp", tp.value); };
    showT();
    // phu de
    const saveSub = debounce(async () => {
      const n = Math.max(1, Math.min(20, parseInt($("#docSrtN").value, 10) || 7));
      try { const r = await api.post("/api/settings", { sub_lines: this.srtLines.value, sub_words: n }); state.settings = r.settings; } catch (e) { /* */ }
    }, 300);
    this.srtLines = segmented([["line1", "1 dòng"], ["line2", "2 dòng"], ["line3", "3 dòng"]], st.sub_lines || "line1", saveSub);
    this.srtLines.classList.add("sm");
    $("#docSrtLines").appendChild(this.srtLines);
    $("#docSrtN").addEventListener("input", saveSub);
    const syncSrt = () => { $(".doc-srt").classList.toggle("on", $("#docSrtOn").checked); LS.set("docSrtOn", $("#docSrtOn").checked); };
    $("#docSrtOn").addEventListener("change", syncSrt);
    syncSrt();
    // cam xuc
    $("#docDirs").innerHTML = EMO_PRESETS.map(([k, e]) => `<button class="emo-chip" data-dir="${esc(k)}">${e} ${esc(k[0].toUpperCase() + k.slice(1))}</button>`).join("");
    $("#docSounds").innerHTML = EMO_SOUNDS.map(([k, e]) => `<button class="emo-chip snd" data-snd="${esc(k)}">${e} ${esc(k[0].toUpperCase() + k.slice(1))}</button>`).join("");
    $("#docPaired").innerHTML = EMO_PAIRED.map(([k, l]) => `<button class="emo-chip pair" data-pair="${esc(k)}">${esc(l)}</button>`).join("");
    $("#docEmo").addEventListener("click", (e) => {
      const b = e.target.closest(".emo-chip");
      if (!b) return;
      if (b.dataset.dir) this.insert(`[${b.dataset.dir}] `, true);
      else if (b.dataset.snd) this.insert(` [${b.dataset.snd}] `);
      else if (b.dataset.pair) this.wrap(b.dataset.pair);
    });
    const emoOpen = (on) => { $("#docEmo").classList.toggle("hidden", !on); $("#docEmoBtn").classList.toggle("on", on); LS.set("docEmoOpen", on); };
    emoOpen(LS.get("docEmoOpen", true));
    $("#docEmoBtn").onclick = () => emoOpen($("#docEmo").classList.contains("hidden"));
    $("#docCustomBtn").onclick = () => { const v = $("#docCustom").value.trim().replace(/[\[\]]/g, ""); if (v) { this.insert(`[${v}] `, true); $("#docCustom").value = ""; } };
    $("#docCustom").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); $("#docCustomBtn").click(); } });
    this.style = styleSelect(LS.get("emStyle", "ban_hang"), (v) => LS.set("emStyle", v));
    $("#docStyle").appendChild(this.style);
    $("#docExtras").checked = LS.get("emExtras", true);
    $("#docExtras").onchange = () => LS.set("emExtras", $("#docExtras").checked);
    $("#docAuto").onclick = () => this.autoTag();
    $("#docRules").onclick = () => openEmotionRules();
    $("#docUndo").onclick = () => {
      if (this.undoText == null) return;
      const ta0 = $("#docText"); ta0.value = this.undoText; this.undoText = null;
      ta0.dispatchEvent(new Event("input")); $("#docUndo").classList.add("hidden");
    };
    this.drama = new DramaSetup($("#docDrama"), { onStatus: (s) => {
      const cus = (s.custom_emotions || []).map((k) => `<button class="emo-chip custom" data-dir="${esc(k)}">✨ ${esc(k[0].toUpperCase() + k.slice(1))}</button>`).join("");
      $$("#docDirs .custom").forEach((b) => b.remove());
      if (cus) $("#docDirs").insertAdjacentHTML("beforeend", cus);
    } });
    const ta = $("#docText");
    ta.value = LS.get("docText", "");
    const info = () => {
      const plain = ta.value.replace(TAG_RE_G, " ").trim();
      const n = plain.length;
      const words = plain ? plain.split(/\s+/).length : 0;
      $("#docInfo").textContent = n ? `${fmtNum(n)} ký tự · ${fmtNum(words)} từ · ≈ ${fmtClock(words / 2.6)} âm thanh` : "";
      LS.set("docText", ta.value);
    };
    ta.addEventListener("input", debounce(info, 200));
    ta.addEventListener("input", () => { $("#docPreview").innerHTML = ""; });
    info();
    ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); this.generate(); } });
    $("#docSpeed").addEventListener("input", (e) => { $("#docSpeedV").textContent = Number(e.target.value).toFixed(2).replace(".", ",") + "×"; });
    $("#docSpeedReset").onclick = () => { $("#docSpeed").value = 1; $("#docSpeed").dispatchEvent(new Event("input")); };
    $("#docSeedClear").onclick = () => { $("#docSeed").value = ""; };
    $("#docClear").onclick = () => { ta.value = ""; info(); ta.focus(); };
    $("#docGo").onclick = () => this.generate();
    $("#docSplit").addEventListener("change", (e) => LS.set("docSplit", e.target.checked));
    $("#docPause").addEventListener("change", (e) => LS.set("docPause", Number(e.target.value) || 0));
    $("#docPrevBtn").onclick = () => this.previewText();
    $("#docFoldAll").onclick = () => this.collapseOld();
    $("#docHideOld").onclick = () => {
      const cards = $$("#docResults .result");
      cards.slice(1).forEach((c) => { $$(".player", c).forEach((pl) => pl._player && pl._player.audio && pl._player.audio.pause()); c.remove(); });
      this.updateResHead();
      toast("Đã ẩn các phiên cũ — xem lại trong mục Lịch sử");
    };
    this.results = [];
  },
  async autoTag() {
    const ta = $("#docText"), before = ta.value;
    if (!before.replace(TAG_RE_G, "").trim()) { toast("Hãy nhập nội dung trước", "err"); ta.focus(); return; }
    try {
      const r = await api.post("/api/emotion/autotag", { text: before, style: this.style.value, extras: $("#docExtras").checked });
      this.undoText = before;
      ta.value = r.text; ta.dispatchEvent(new Event("input"));
      $("#docUndo").classList.remove("hidden");
      const s = r.stats, bits = [`${s.directions} cảm xúc`];
      if (s.sounds) bits.push(`${s.sounds} âm thanh`);
      if (s.emphasis) bits.push(`${s.emphasis} chỗ nhấn mạnh`);
      toast(`Đã chèn ${bits.join(", ")} cho ${s.sentences} câu — nghe thử rồi chỉnh tay nếu cần`, "ok");
    } catch (e) { toast(e.message, "err"); }
  },
  insert(txt, atStart) {
    const ta = $("#docText"), a = ta.selectionStart, b = ta.selectionEnd, v = ta.value;
    let pre = v.slice(0, a);
    if (atStart && pre && !/\s$/.test(pre)) pre += " ";
    ta.value = pre + txt + v.slice(b);
    const pos = (pre + txt).length;
    ta.focus(); ta.setSelectionRange(pos, pos);
    ta.dispatchEvent(new Event("input"));
  },
  wrap(tag) {
    const ta = $("#docText"), a = ta.selectionStart, b = ta.selectionEnd, v = ta.value;
    if (a === b) { toast("Hãy bôi đen vài chữ cần đổi cách đọc rồi bấm lại"); ta.focus(); return; }
    ta.value = v.slice(0, a) + `<${tag}>` + v.slice(a, b) + `</${tag}>` + v.slice(b);
    ta.focus(); ta.setSelectionRange(b + tag.length * 2 + 5, b + tag.length * 2 + 5);
    ta.dispatchEvent(new Event("input"));
  },
  /* Mo mot ban da tao (tu Lich su): dua TOAN BO noi dung (kem the cam xuc, gom ca cau da sua) vao o soan thao,
     chon lai giong/toc do/do bien hoa da dung, va hien ket qua de nghe & sua tung cau. */
  openProject(p) {
    const segs = p.segments || [];
    const text = segs.length
      ? segs.map((s, i) => s.text + (i < segs.length - 1 ? (s.gap === "para" ? "\n" : " ") : "")).join("")
      : (p.text || "");
    const ta = $("#docText");
    ta.value = text;
    ta.dispatchEvent(new Event("input"));
    if (p.voice && findVoice(p.voice)) this.picker.set(p.voice);
    if (p.speed) { $("#docSpeed").value = p.speed; $("#docSpeed").dispatchEvent(new Event("input")); }
    if (p.temperature != null && $("#docTemp")) { $("#docTemp").value = p.temperature; $("#docTemp").dispatchEvent(new Event("input")); }
    if (p.language != null && $("#docLang")) $("#docLang").value = p.language;
    this.addProject(p);
    (ta.closest(".card") || ta).scrollIntoView({ behavior: "smooth", block: "start" });
    toast("Đã mở bản đã tạo: nội dung đầy đủ ở ô soạn thảo, nghe và sửa từng câu ở bên dưới");
  },
  reuse(it) {
    if (it.text) { $("#docText").value = it.text; $("#docText").dispatchEvent(new Event("input")); }
    if (it.voice && findVoice(it.voice)) this.picker.set(it.voice);
    toast("Đã đưa nội dung vào ô soạn thảo");
  },
  srtQuery() { return `mode=${encodeURIComponent(this.srtLines ? this.srtLines.value : "line1")}&n=${encodeURIComponent($("#docSrtN") ? $("#docSrtN").value : 7)}`; },
  show() { this.renderBanner(); },
  renderBanner() {
    const s = state.status, el = $("#docBanner");
    if (!el) return;
    if (s.error) el.innerHTML = `<div class="banner err">${icon("alert")} Không nạp được model: ${esc(s.error)}</div>`;
    else if (s.ready === false) el.innerHTML = `<div class="banner"><span class="spin"></span> ${esc(s.status || "Đang nạp model")} — bạn vẫn có thể soạn nội dung, yêu cầu sẽ tự chạy khi sẵn sàng.</div>`;
    else el.innerHTML = "";
  },
  async previewText() {
    const text = $("#docText").value.trim();
    if (!text) return toast("Hãy nhập nội dung trước", "err");
    try {
      const r = await api.post("/api/normalize", { text, language: $("#docLang").value, normalize: $("#docNorm").checked, quality: "standard" });
      $("#docPreview").innerHTML = `<div class="preview-text"><div class="lbl">PHẦN MỀM SẼ ĐỌC NHƯ SAU${r.estimate ? ` · ước tính tạo trong ${esc(fmtSec(r.estimate))}` : ""}</div>${esc(r.text)}</div>`;
    } catch (e) { toast(e.message, "err"); }
  },
  request(extra = {}) {
    const seed = $("#docSeed").value.trim();
    return Object.assign({
      text: $("#docText").value.trim(), voice: this.picker.value, language: $("#docLang").value,
      speed: parseFloat($("#docSpeed").value), quality: "standard", format: "wav", temperature: parseFloat($("#docTemp").value),
      normalize: $("#docNorm").checked, duration: null, seed: seed === "" ? null : Number(seed), tone: this.tone.value,
    }, readOutputOpts("doc"), extra);
  },
  async generate(extra = {}) {
    if (this.busy) return;
    const req = this.request(extra);
    if (!req.text) { toast("Hãy nhập nội dung cần đọc", "err"); $("#docText").focus(); return; }
    this.busy = true;
    $("#docGo").disabled = true;
    let job = null;
    const pv = new ProgressView($("#docProgress"), { onCancel: () => cancelJob(job) });
    try {
      const split = $("#docSplit").checked && !req.duration;
      if (!req.voice || req.voice === AUTO || !findVoice(req.voice)) { toast("Hãy chọn một giọng trong thư viện (chưa có thì vào Nhân bản giọng)", "err", 6000); return; }
      if (split) { req.pause_ms = Number($("#docPause").value) || 0; req.variants = Number(this.variants.value) || 1; }
      else if (req.target_sec) toast("Thời lượng mục tiêu và nhạc nền chỉ áp dụng khi bật “Sửa được từng câu”", "ok", 5000);
      const r = await api.post(split ? "/api/project" : "/api/tts", req);
      job = r.job;
      const j = await pollJob(job, (x) => { job = x; pv.update(x); });
      pv.remove();
      if (j.status === "cancelled") toast("Đã hủy", "ok");
      else if (j.result && j.result.type === "variants") this.addVariants(j.result.projects);
      else if (j.result && j.result.type === "project") this.addProject(j.result, true);
      else this.addResult(j.result, req);
    } catch (e) {
      pv.remove();
      toast(e.message, "err", 7000);
    } finally {
      this.busy = false;
      $("#docGo").disabled = false;
    }
  },
  bindResults() {
    const box = $("#docResults");
    if (box.dataset.bound) return;
    box.dataset.bound = "1";
    box.addEventListener("click", (e) => {
      const t = e.target.closest("[data-t]");
      if (!t) return;
      const card = t.closest(".result");
      if (t.dataset.t === "fold") card.classList.toggle("collapsed");
      if (t.dataset.t === "close") {
        $$(".player", card).forEach((pl) => pl._player && pl._player.audio && pl._player.audio.pause());
        card.remove();
        toast("Đã ẩn phiên này — xem lại bất cứ lúc nào trong mục Lịch sử");
      }
      this.updateResHead();
    });
  },
  collapseOld() {
    $$("#docResults .result").forEach((c) => c.classList.add("collapsed"));
  },
  updateResHead() {
    const n = $$("#docResults .result").length;
    const head = $("#docResHead");
    if (!head) return;
    head.classList.toggle("hidden", n < 2);
    $(".cnt", head).textContent = `${n} phiên gần đây`;
  },
  addProject(project, autoplay = false) {
    const box = $("#docResults");
    this.bindResults();
    this.collapseOld();
    $$(".result.latest", box).forEach((x) => x.classList.remove("latest"));
    const old = $(`[data-project="${CSS.escape(project.id)}"]`, box);
    if (old) old.remove();
    const card = new ProjectCard(project, this);
    box.prepend(card.el);
    while (box.children.length > 6) box.lastElementChild.remove();
    this.updateResHead();
    if (autoplay) card.player.play();
    card.el.scrollIntoView({ behavior: "smooth", block: "nearest" });
  },
  addVariants(list) {
    const box = $("#docResults");
    this.bindResults();
    this.collapseOld();
    $$(".result.latest", box).forEach((x) => x.classList.remove("latest"));
    const card = h(`<div class="result latest variants"><div class="rtools"><button class="btn sm icon ghost" data-t="close" title="Ẩn">${icon("x")}</button></div>
      <div class="txt"><b>${list.length} phiên bản</b> — nghe lần lượt rồi bấm <b>Giữ bản này</b> ở bản ưng nhất (các bản còn lại vẫn xem được trong Lịch sử)</div>
      <div class="vlist">${list.map((p, k) => `<div class="vrow" data-k="${k}">
        <b class="vno">Bản ${k + 1}</b><div class="pl grow"></div>
        <span class="small muted">${esc(fmtSec(p.duration))}${p.sim != null ? ` · giống ${p.sim}%` : ""}${p.fit ? ` · mục tiêu ${p.fit.target}s` : ""}</span>
        <button class="btn sm primary" data-keep="${k}">${icon("check")} Giữ bản này</button></div>`).join("")}</div></div>`);
    hydrateIcons(card);
    const players = list.map((p, k) => {
      const pl = new Player(fileUrl(p.final) + "&r=" + p.rev, { duration: p.duration });
      $(`.vrow[data-k="${k}"] .pl`, card).appendChild(pl.el);
      pl.ensure().addEventListener("play", () => players.forEach((o) => o !== pl && o.audio && o.audio.pause()));
      return pl;
    });
    card.onclick = (e) => {
      const b = e.target.closest("[data-keep]");
      if (!b) return;
      players.forEach((o) => o.audio && o.audio.pause());
      card.remove();
      this.addProject(list[Number(b.dataset.keep)], false);
      toast(`Đã giữ bản ${Number(b.dataset.keep) + 1} — có thể sửa từng câu như bình thường`);
    };
    box.prepend(card);
    this.updateResHead();
    card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  },
  addResult(res, req) {
    const box = $("#docResults");
    this.bindResults();
    this.collapseOld();
    $$(".result.latest", box).forEach((x) => x.classList.remove("latest"));
    const vname = res.voice || (res.mode === "design" ? "Giọng thiết kế" : "Giọng tự động");
    const card = h(`<div class="result latest"><div class="rtools"><button class="btn sm icon ghost" data-t="fold" title="Thu gọn / mở rộng">${icon("down")}</button><button class="btn sm icon ghost" data-t="close" title="Ẩn phiên này (vẫn xem lại được trong Lịch sử)">${icon("x")}</button></div>
      <div class="txt">${esc(req.text)}</div>
      <div class="pl"></div>
      <div class="info">
        <span class="badge p">${esc(vname)}</span>
        <span class="badge">${esc(fmtSec(res.duration))} âm thanh</span>
        <span class="badge ok" title="Thời gian tạo">${icon("zap")} tạo trong ${esc(fmtSec(res.elapsed))}${res.voice ? " · không phân tích lại" : ""}</span>
        ${res.sim != null ? `<span class="badge ${scoreCls(res.sim)}" title="Độ giống so với giọng thật">giống ${res.sim}%</span>` : ""}
        <span class="badge" title="Bấm để dùng lại seed này">seed ${res.seed}</span>
        <span class="sp"></span>
        ${res.mode !== "clone" ? `<button class="btn sm" data-a="save">${icon("save")} Lưu giọng này</button>` : ""}
        <button class="btn sm icon ghost" data-a="again" title="Tạo lại (đọc khác đi)">${icon("refresh")}</button>
        <button class="btn sm icon ghost" data-a="folder" title="Mở vị trí file">${icon("folder")}</button>
        <button class="btn sm" data-a="dl">${icon("download")} Tải về</button>
      </div></div>`);
    const p = new Player(fileUrl(res.file), { duration: res.duration });
    $(".pl", card).appendChild(p.el);
    card.addEventListener("click", async (e) => {
      const a = e.target.closest("[data-a]")?.dataset.a;
      const seedB = e.target.closest(".badge");
      if (seedB && seedB.textContent.startsWith("seed")) { $("#docSeed").value = res.seed; $("details.adv").open = true; toast("Đã điền seed vào tùy chọn nâng cao"); return; }
      if (a === "dl") download(fileUrl(res.file, true));
      if (a === "folder") openFolder(res.file);
      if (a === "again") this.generate({ text: req.text, seed: null });
      if (a === "save") {
        const n = await saveVoiceFromAudio({ file: res.file, text: res.text_used, source: res.mode, instruct: res.instruct, language: req.language, suggested: "Giọng mới" });
        if (n) this.picker.set(n);
      }
    });
    box.prepend(card);
    while (box.children.length > 8) box.lastElementChild.remove();
    this.updateResHead();
    p.play();
  },
};

/* ---------------- The ket qua sua tung cau ---------------- */
class ProjectCard {
  constructor(p, page) {
    this.p = p;
    this.page = page;
    this.busy = new Set();
    this.el = h(`<div class="result latest proj" data-project="${esc(p.id)}"></div>`);
    this.render();
    this.resume();
  }
  // Lay lai cac cau dang tao lai o nen (sau khi dong/mo lai bang sua hoac tai lai trang)
  async resume() {
    let jobs = [];
    try { jobs = await api.get("/api/jobs"); } catch { return; }
    for (const j of jobs) {
      const m = j.meta || {};
      if (j.kind !== "regen" || m.project !== this.p.id || !(j.status === "queued" || j.status === "running")) continue;
      if (this.busy.has(m.index)) continue;
      this.busy.add(m.index);
      this.render(true);
      this.onBusy && this.onBusy(this);
      this.awaitRegen(m.index, j);
    }
  }
  get id() { return encodeURIComponent(this.p.id); }
  render(keepTime = false) {
    const p = this.p;
    const t = keepTime && this.player && this.player.audio ? this.player.audio.currentTime : 0;
    const wasOpen = this.el.querySelector("details.segs") ? this.el.querySelector("details.segs").open : true;
    const edits = p.segments.reduce((s, x) => s + Math.max(0, (x.versions || []).filter((v) => !v.auto_fix).length - 1), 0);
    const errs = p.segments.filter((x) => !(x.versions || []).length).length;
    const ext = (p.final || "").endsWith(".mp3") ? "mp3" : "wav";
    this.el.innerHTML = `<div class="rtools"><button class="btn sm icon ghost" data-t="fold" title="Thu gọn / mở rộng">${icon("down")}</button><button class="btn sm icon ghost" data-t="close" title="Ẩn phiên này (vẫn xem lại được trong Lịch sử)">${icon("x")}</button></div>
      <div class="txt">${tagHtml(p.text)}</div>
      <div class="pl"></div>
      <div class="info">
        <span class="badge p">${esc(p.voice || "Giọng tự động")}</span>
        <span class="badge">${esc(fmtSec(p.duration))} · ${p.segments.length} câu</span>
        ${p.sim != null ? `<span class="badge ${scoreCls(p.sim)}" title="Độ giống trung bình so với giọng thật">giống ${p.sim}%</span>` : ""}
        ${p.elapsed ? `<span class="badge ok">${icon("zap")} tạo trong ${esc(fmtSec(p.elapsed))}${p.voice ? " · không phân tích lại" : ""}</span>` : ""}
        ${p.auto_fixed ? `<span class="badge ok" title="Phần mềm nghe lại thấy thiếu chữ hoặc lệch nhịp và đã tự tạo lại">${icon("check")} tự sửa ${p.auto_fixed} câu</span>` : ""}
        ${p.pace_fixed ? `<span class="badge ok" title="Các câu đọc nhanh/chậm bất thường so với cả đoạn đã được tự tạo lại đúng nhịp">${icon("check")} tự chỉnh nhịp ${p.pace_fixed} câu</span>` : ""}
        ${this.offPace() ? `<span class="badge warn" title="Các câu này đọc nhanh/chậm hơn hẳn các câu khác — bấm Tạo lại để chỉnh đúng nhịp">${icon("alert")} ${this.offPace()} câu lệch nhịp</span>` : ""}
        ${this.flagged() ? `<span class="badge warn" title="Các câu này có thể vẫn thiếu chữ, xem bên dưới">${icon("alert")} ${this.flagged()} câu cần xem lại</span>` : ""}
        ${edits ? `<span class="badge">đã thay ${edits} câu</span>` : ""}
        ${errs ? `<span class="badge err">${errs} câu lỗi</span>` : ""}
        ${p.fit ? `<span class="badge ${Math.abs(p.fit.diff) <= 0.5 ? "ok" : "warn"}" title="Thời lượng mục tiêu — khoảng nghỉ đang dùng ${p.fit.gap} ms">${icon("clock")} mục tiêu ${p.fit.target}s · thực tế ${fmtNum(p.fit.actual)}s${Math.abs(p.fit.diff) > 0.05 ? ` (${p.fit.diff > 0 ? "+" : ""}${fmtNum(p.fit.diff)}s)` : ""}</span>` : ""}
        ${p.master_info ? `<span class="badge p" title="Hậu kỳ: ${esc((MASTER_OPTS.find((x) => x[0] === p.master) || [])[1] || "")} · đỉnh ${p.master_info.peak_db} dB">${icon("sliders")} ${esc(MASTER_SHORT[p.master] || p.master)} · ${fmtNum(p.master_info.lufs)} LUFS</span>` : ""}
        <span class="sp"></span>
        ${p.raw ? `<button class="btn sm ghost" data-a="ab" title="Nghe bản chưa qua hậu kỳ để so sánh">${icon("play")} Bản chưa hậu kỳ</button>` : ""}
        ${!p.voice ? `<button class="btn sm" data-a="savevoice">${icon("save")} Lưu giọng này</button>` : ""}
        <button class="btn sm icon ghost" data-a="folder" title="Mở thư mục">${icon("folder")}</button>
        <div class="vp" style="position:relative"><button class="btn sm" data-a="srtmenu" title="Phụ đề kiểu CapCut: mỗi dòng ngắn, khớp lời đọc">${icon("file")} Phụ đề ${icon("down")}</button></div>
        <button class="btn sm primary" data-a="dl">${icon("download")} Tải về (1 file)</button>
      </div>
      ${this.extrasHtml()}
      <details class="segs" ${wasOpen ? "open" : ""}><summary>${icon("chevron")} Sửa từng câu <span class="muted small">— câu nào chưa ổn, bấm ${icon("refresh")} để tạo lại. Câu mới được đọc nối tiếp câu liền trước nên giữ đúng tông giọng và nhịp; bản hoàn chỉnh tự cập nhật</span></summary>
        <div class="pausebar"><span>${icon("clock")} Khoảng nghỉ giữa các câu của đoạn này</span>
          <input class="input sm" type="number" min="0" max="5000" step="50" data-p="pause" value="${this.gapShown()}"><span class="small muted">ms</span>
          <button class="btn sm" data-p="apply">Áp dụng</button>
          ${p.fit && p.fit.auto_gap ? `<span class="small" style="color:var(--primary-ink)">· đang tự co giãn theo thời lượng mục tiêu (bấm Áp dụng để đặt cố định)</span>` : ""}
          <span class="small muted">· khoảng lặng thật giữa 2 câu · 300 = nhanh gọn · 600 = tự nhiên · 900 = chậm rãi · chỗ xuống đoạn nghỉ gấp đôi</span></div>
        <div class="optbar">
          <span>${icon("sliders")} Bản ghép</span>
          <label class="small muted">Mục tiêu</label><input class="input sm" type="number" min="0" max="600" step="1" data-o="target" value="${p.target_sec || ""}" placeholder="tắt" style="width:70px"><span class="small muted">giây</span>
          <select class="input sm" data-o="master" style="width:auto">${opts(MASTER_OPTS, p.master || "none")}</select>
          <select class="input sm" data-o="music" style="width:auto;max-width:200px">${musicOptions((p.music || {}).file || "")}</select>
          <select class="input sm" data-o="under" style="width:auto">${opts(UNDER_OPTS, String((p.music || {}).under_db ?? -12))}</select>
          <button class="btn sm" data-o="apply">Áp dụng</button>
          <span class="small muted">· chỉ ghép lại, không tạo lại giọng</span></div>
        <div class="seglist">${p.segments.map((s, i) => this.segHtml(s, i)).join("")}</div></details>`;
    hydrateIcons(this.el);
    this.player = new Player(fileUrl(p.final) + "&r=" + p.rev, { duration: p.duration });
    $(".pl", this.el).appendChild(this.player.el);
    if (p.final_music) {
      const mp = new Player(fileUrl(p.final_music) + "&r=" + p.rev, { small: true, duration: p.music_duration });
      $(".mpl", this.el).appendChild(mp.el);
    }
    if (t) { const a = this.player.ensure(); a.addEventListener("loadedmetadata", () => { a.currentTime = t; }, { once: true }); }
    this.player.ensure().addEventListener("timeupdate", () => this.highlight());
    this.bind();
  }
  extrasHtml() {
    const p = this.p;
    let h1 = "";
    if (p.final_music || p.music_error) {
      h1 += `<div class="musicrow">${icon("music")} <b>Bản có nhạc nền</b> <span class="small muted">${esc((p.music || {}).file || "")} · nhạc ${(p.music || {}).under_db ?? -12} dB dưới giọng</span>
        ${p.final_music ? `<div class="mpl grow"></div><button class="btn sm" data-a="dlm">${icon("download")} Tải bản có nhạc</button>` : `<span class="small" style="color:var(--err)">${esc(p.music_error)}</span>`}</div>`;
    }
    const f = p.fit;
    if (f && f.suggest && f.suggest.length && f.diff > 0.4) {
      h1 += `<div class="fitwarn">${icon("alert")} <span>Dài hơn mục tiêu <b>${fmtNum(f.diff)} giây</b> dù đã rút khoảng nghỉ còn ${f.gap} ms. Gợi ý bỏ:</span>
        ${f.suggest.map((i) => `<span class="sug">câu ${i + 1}: “${esc(tagHtml(this.p.segments[i].text).slice(0, 60))}${this.p.segments[i].text.length > 60 ? "…" : ""}” <button class="btn sm ghost danger" data-del="${i}">${icon("trash")} Bỏ câu này</button></span>`).join("")}</div>`;
    } else if (f && f.diff < -1.5) {
      h1 += `<div class="fitwarn">${icon("alert")} <span>Ngắn hơn mục tiêu <b>${fmtNum(-f.diff)} giây</b> dù đã kéo dài khoảng nghỉ tới ${f.gap} ms — có thể thêm nội dung hoặc đọc chậm hơn (tốc độ đọc).</span></div>`;
    }
    return h1;
  }
  showPace() { return usesOmni(this.p.voice); }   // Drama-3: khong do/chinh nhip tung cau
  offPace() {
    if (!this.showPace()) return 0;
    return this.p.segments.filter((s) => s.pace_dev != null && Math.abs(s.pace_dev) >= 20).length;
  }
  flagged() {
    return this.p.segments.filter((s) => { const v = (s.versions || [])[s.active || 0]; return v && v.check && !v.check.ok; }).length;
  }
  segHtml(s, i) {
    const n = (s.versions || []).length;
    const cur = n ? s.versions[s.active || 0] : null;
    const chk = cur && cur.check;
    const busy = this.busy.has(i);
    return `<div class="srow ${busy ? "busy" : ""} ${!n ? "bad" : ""}" data-i="${i}">
      <span class="sn">${i + 1}</span>
      <div class="stx"><div class="st-text" title="Bấm để nghe từ câu này">${tagHtml(s.text)}</div>
        <textarea class="input hidden" rows="2">${esc(s.text)}</textarea>
        ${s.error ? `<div class="small" style="color:var(--err)">${esc(s.error)}</div>` : ""}
        ${chk && !chk.ok ? `<div class="miss">${icon("alert")} Có thể thiếu: ${chk.missing.map((m) => `<b>“${esc(m)}”</b>`).join(", ") || "một vài chữ"}
          <span class="muted"> · AI nghe được: “${esc(chk.heard)}”</span>
          <div class="muted">Mẹo: bấm ${icon("edit")} để viết lại câu (thêm dấu phẩy trước chữ bị mất, tách câu, viết số thành chữ) rồi tạo lại.</div></div>` : ""}</div>
      <div class="sact">
        ${busy ? `<span class="badge p"><span class="spin" style="width:11px;height:11px"></span> Đang tạo lại…</span>` : `
        ${chk && chk.ok ? `<span class="okmark" title="Đã nghe lại: đủ chữ">${icon("check")}</span>` : ""}
        ${cur && cur.sim != null ? `<span class="simtag ${scoreCls(cur.sim)}" title="Độ giống so với giọng thật">${cur.sim}%</span>` : ""}
        ${cur && cur.pace_fix ? `<span class="badge ok" title="Bản này được tự tạo lại vì bản đầu đọc nhanh/chậm bất thường">chỉnh nhịp</span>`
          : cur && cur.auto_fix ? `<span class="badge ok" title="Bản này được tự tạo lại vì bản đầu thiếu chữ hoặc lệch nhịp">tự sửa</span>` : ""}
        ${this.showPace() && s.pace_dev != null && Math.abs(s.pace_dev) >= 20 ? `<span class="badge warn" title="So với nhịp trung bình của cả đoạn. Bấm Tạo lại để chỉnh đúng nhịp.">${s.pace_dev > 0 ? "nhanh" : "chậm"} hơn ${Math.abs(s.pace_dev)}%</span>` : ""}
        ${s.tempo && Math.abs(s.tempo - 1) > 0.01 ? `<span class="badge" title="Tốc độ riêng bạn đã chỉnh cho câu này">tốc độ ${s.tempo > 1 ? "+" : "−"}${Math.round(Math.abs(s.tempo - 1) * 100)}%</span>` : ""}
        ${n ? `<button class="btn sm icon ghost" data-s="play" title="Nghe riêng câu này">${icon("play")}</button>` : ""}
        ${n > 1 ? `<span class="ver"><button class="btn sm icon ghost" data-s="prev" ${s.active === 0 ? "disabled" : ""} title="Bản trước">‹</button>
          <span class="small" title="Bản đang dùng">Bản ${s.active + 1}/${n}</span>
          <button class="btn sm icon ghost" data-s="next" ${s.active >= n - 1 ? "disabled" : ""} title="Bản sau">›</button></span>` : ""}
        <button class="btn sm icon ghost" data-s="edit" title="Sửa chữ rồi tạo lại">${icon("edit")}</button>
        ${usesOmni(this.p.voice) ? `<span class="tempo"><button class="btn sm ghost" data-s="slower" title="Đọc chậm hơn ~10% (tạo lại câu này)">Chậm</button><button class="btn sm ghost" data-s="faster" title="Đọc nhanh hơn ~10% (tạo lại câu này)">Nhanh</button></span>` : ""}
        <button class="btn sm ${chk && !chk.ok ? "primary" : ""}" data-s="regen" title="Tạo lại câu này — tự nghe lại và đổi cách đọc nếu vẫn thiếu chữ">${icon("refresh")} Tạo lại</button>
        <button class="btn sm icon ghost danger" data-s="del" title="Xóa câu này khỏi đoạn">${icon("trash")}</button>`}
      </div></div>`;
  }
  highlight() {
    const a = this.player.audio;
    if (!a) return;
    const t = a.currentTime;
    $$(".srow", this.el).forEach((row) => {
      const s = this.p.segments[+row.dataset.i];
      row.classList.toggle("now", !a.paused && s.end != null && t >= s.start && t < s.end);
    });
  }
  // Ban cu: moi cau con kem ~0,4 giay lang o 2 dau -> hien so tuong duong de bam Ap dung khong bi doi nhip
  gapShown() {
    if (this.p.fit && this.p.fit.auto_gap) return this.p.fit.gap;
    const g = this.p.pause_ms ?? 250; return this.p.gap_exact ? g : Math.round((g + 400) / 50) * 50;
  }
  async setPause(v) {
    v = Math.max(0, Math.min(5000, Math.round(Number(v) || 0)));
    if (v === this.gapShown() && this.p.gap_exact) return;
    const btn = $("[data-p='apply']", this.el);
    if (btn) { btn.disabled = true; btn.innerHTML = `<span class="spin"></span>`; }
    try {
      const r = await api.post(`/api/project/${this.id}/pause`, { pause_ms: v });
      this.p = r.project;
      this.render(true);
      this.onChange && this.onChange(this.p);
      toast(`${this.label || ""}Đã đặt khoảng nghỉ ${v} ms và ghép lại bản hoàn chỉnh`);
    } catch (e) { toast(e.message, "err"); this.render(true); }
  }
  async deleteSeg(i) {
    if (this.busy.size) return toast("Đang có câu được tạo lại trong đoạn này — chờ xong rồi hãy xóa câu", "err", 6000);
    const s = this.p.segments[i];
    if (!(await confirmDialog("Xóa câu này?", `Câu ${i + 1}: “${s.text}” sẽ bị xóa khỏi đoạn, phần còn lại tự ghép lại thành 1 file.`, "Xóa câu", true))) return;
    try {
      const r = await api.post(`/api/project/${this.id}/delete-seg`, { index: i });
      this.p = r.project;
      this.render(true);
      this.onChange && this.onChange(this.p);
      toast(`${this.label || ""}Đã xóa câu ${i + 1} và ghép lại bản hoàn chỉnh`);
    } catch (e) { toast(e.message, "err", 6000); }
  }
  async setOpts(body, msg) {
    const btn = $("[data-o='apply']", this.el);
    if (btn) { btn.disabled = true; btn.innerHTML = `<span class="spin"></span>`; }
    try {
      const r = await api.post(`/api/project/${this.id}/opts`, body);
      this.p = r.project;
      this.render(true);
      this.onChange && this.onChange(this.p);
      toast(`${this.label || ""}${msg}`);
    } catch (e) { toast(e.message, "err", 6000); this.render(true); }
  }
  bind() {
    const mr = $(".musicrow", this.el);
    if (mr) mr.onclick = (e) => { if (e.target.closest("[data-a='dlm']")) download(fileUrl(this.p.final_music, true)); };
    const fw = $(".fitwarn", this.el);
    if (fw) fw.onclick = (e) => { const b = e.target.closest("[data-del]"); if (b) this.deleteSeg(Number(b.dataset.del)); };
    const ob = $(".optbar", this.el);
    if (ob) {
      $("[data-o='apply']", ob).onclick = () => {
        const t = Number($("[data-o='target']", ob).value) || 0;
        const f = $("[data-o='music']", ob).value;
        this.setOpts({ target_sec: t, master: $("[data-o='master']", ob).value,
          music: f ? { file: f, under_db: Number($("[data-o='under']", ob).value) } : null }, "Đã ghép lại theo tùy chọn mới");
      };
    }
    const pb = $(".pausebar", this.el);
    if (pb) {
      const inp = $("[data-p='pause']", pb);
      $("[data-p='apply']", pb).onclick = () => this.setPause(inp.value);
      inp.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); this.setPause(inp.value); } });
    }
    this.el.querySelector(".info").addEventListener("click", async (e) => {
      const a = e.target.closest("[data-a]")?.dataset.a;
      const ext = (this.p.final || "").endsWith(".mp3") ? "mp3" : "wav";
      if (a === "dl") {
        download(`/api/project/${this.id}/export?fmt=${ext}`);
        if (this.page === pages.doc && $("#docSrtOn") && $("#docSrtOn").checked) setTimeout(() => download(`/api/project/${this.id}/srt?${pages.doc.srtQuery()}`), 600);
      }
      if (a === "dl2") download(`/api/project/${this.id}/export?fmt=${ext === "wav" ? "mp3" : "wav"}`);
      if (a === "folder") openFolder("outputs/" + this.p.id);
      if (a === "srt") download(`/api/project/${this.id}/srt${this.page === pages.doc ? "?" + pages.doc.srtQuery() : ""}`);
      if (a === "ab") quickPlay(fileUrl(this.p.raw) + "&r=" + this.p.rev);
      if (a === "srtmenu") {
        const b = e.target.closest("[data-a]");
        e.stopPropagation();
        const old = $(".srtmenu", this.el); if (old) { old.remove(); return; }
        const m = h(`<div class="menu srtmenu" style="top:34px;right:0">
          <button data-f="srt">${icon("file")} Phụ đề .srt <span class="muted small" style="margin-left:auto">CapCut, Premiere</span></button>
          <button data-f="vtt">${icon("file")} Phụ đề .vtt <span class="muted small" style="margin-left:auto">web, YouTube</span></button>
          <button data-f="ass">${icon("file")} Phụ đề .ass <span class="muted small" style="margin-left:auto">có sẵn kiểu chữ</span></button></div>`);
        b.parentElement.appendChild(m);
        m.onclick = (ev) => { const x = ev.target.closest("[data-f]"); if (x) { download(`/api/project/${this.id}/srt?fmt=${x.dataset.f}${this.page === pages.doc ? "&" + pages.doc.srtQuery() : ""}`); m.remove(); } };
        setTimeout(() => document.addEventListener("click", function off(ev) { if (!m.contains(ev.target)) { m.remove(); document.removeEventListener("click", off); } }), 0);
      }
      if (a === "savevoice") {
        let name = await promptDialog("Lưu giọng vào thư viện", "Tên giọng", "Giọng mới", { hint: "Lần sau chọn tên này là dùng ngay giọng này." });
        if (name == null || !name.trim()) return;
        try {
          const r = await api.post(`/api/project/${this.id}/save-voice`, { name: name.trim() });
          await loadVoices(); toast(`Đã lưu giọng “${r.name}”`);
          this.page.picker.set(r.name);
        } catch (er) { toast(er.message, "err", 6000); }
      }
    });
    $$(".srow", this.el).forEach((row) => {
      const i = +row.dataset.i;
      const s = this.p.segments[i];
      $(".st-text", row).onclick = () => {
        if (s.start == null) return;
        const a = this.player.ensure();
        const go = () => { a.currentTime = s.start; this.player.play(); };
        if (a.readyState >= 1) go(); else a.addEventListener("loadedmetadata", go, { once: true });
      };
      row.addEventListener("click", (e) => {
        const k = e.target.closest("[data-s]")?.dataset.s;
        if (!k) return;
        if (k === "play") { const v = s.versions[s.active]; quickPlay(fileUrl(v.file)); }
        if (k === "prev" || k === "next") this.select(i, s.active + (k === "next" ? 1 : -1));
        if (k === "edit") {
          const ta = $("textarea", row);
          const show = ta.classList.contains("hidden");
          ta.classList.toggle("hidden", !show);
          $(".st-text", row).classList.toggle("hidden", show);
          if (show) { ta.focus(); ta.selectionStart = ta.value.length; }
        }
        if (k === "del") return this.deleteSeg(i);
        if (k === "regen" || k === "faster" || k === "slower") {
          const ta = $("textarea", row);
          this.regen(i, ta.classList.contains("hidden") ? null : ta.value, k === "regen" ? null : k);
        }
      });
      $("textarea", row).addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); this.regen(i, e.target.value); }
        if (e.key === "Escape") { e.target.classList.add("hidden"); $(".st-text", row).classList.remove("hidden"); }
      });
    });
  }
  async select(i, v) {
    try {
      const r = await api.post(`/api/project/${this.id}/select`, { index: i, version: v });
      this.p = r.project;
      this.render(true);
      this.onChange && this.onChange(this.p);
    } catch (e) { toast(e.message, "err"); }
  }
  async regen(i, text, tempo = null) {
    if (this.busy.has(i)) return;
    this.busy.add(i);
    this.render(true);
    this.onBusy && this.onBusy(this);
    try {
      const r = await api.post(`/api/project/${this.id}/regen`, { index: i, text, tempo });
      await this.awaitRegen(i, r.job);
    } catch (e) {
      this.busy.delete(i);
      this.render(true);
      this.onBusy && this.onBusy(this);
      toast(e.message, "err", 6000);
    }
  }
  async awaitRegen(i, job) {
    try {
      const j = await pollJob(job);
      this.busy.delete(i);
      this.onBusy && this.onBusy(this);
      if (j.status === "done") {
        this.p = j.result;
        // Giu trang thai cac cau khac dang tao lai
        this.render(true);
        this.onChange && this.onChange(this.p);
        const s = this.p.segments[i];
        const c = s.versions[s.active].check;
        const L = this.label || "";
        if (this.showPace() && s.pace_dev != null && Math.abs(s.pace_dev) >= 20 && !(c && !c.ok)) toast(`${L}Câu ${i + 1} vẫn ${s.pace_dev > 0 ? "nhanh" : "chậm"} hơn các câu khác ${Math.abs(s.pace_dev)}% — thử bấm “${s.pace_dev > 0 ? "Chậm" : "Nhanh"}”, hoặc gộp câu này với câu bên cạnh.`, "err", 9000);
        else if (c && !c.ok) toast(`${L}Câu ${i + 1} vẫn có thể thiếu “${c.missing.join(", ")}”. Hãy thử sửa chữ (thêm dấu phẩy, tách câu) rồi tạo lại.`, "err", 8000);
        else toast(`${L}Đã thay câu ${i + 1}${c ? " (đã nghe lại: đủ chữ)" : ""} — bản hoàn chỉnh đã cập nhật`);
        if (this.autoPlay !== false && this.el.isConnected) quickPlay(fileUrl(s.versions[s.active].file));
      } else this.render(true);
    } catch (e) {
      this.busy.delete(i);
      this.render(true);
      this.onBusy && this.onBusy(this);
      toast(e.message, "err", 6000);
    }
  }
}

/* =====================================================================
   NHAN BAN GIONG
   ===================================================================== */
function slugName(s) { return String(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d").replace(/Đ/g, "D").replace(/[^A-Za-z0-9]+/g, "_").slice(0, 20); }
function scoreCls(v) { return v == null ? "" : v >= 90 ? "ok" : v >= 80 ? "mid" : "low"; }
/* ---------------- Nhan ban hang loat ---------------- */
const batchClone = {
  rows: [], nextId: 1, timer: null, root: null, sig: null,
  mount(root) {
    if (this.root !== root || !root.childElementCount) this.render(root);
    this.root = root;
    this.refresh();
    clearInterval(this.timer);
    this.timer = setInterval(() => { if (currentPage === "clone" && !root.classList.contains("hidden")) this.refresh(); else this.stop(); }, 2000);
  },
  stop() { clearInterval(this.timer); this.timer = null; },
  render(root) {
    this.root = root;
    this.sig = null;
    const st = state.settings;
    root.innerHTML = `
      <div class="grid-2">
        <div class="stack">
          <div class="card"><div class="card-title"><span class="step">1</span> Thêm file giọng <span class="sub">— mỗi file là giọng của 1 người</span></div>
            <div class="drop" id="cbDrop"><span class="big-ico">${icon("upload")}</span><b>Kéo thả nhiều file vào đây hoặc bấm để chọn</b>
              <span>WAV, MP3, M4A, FLAC hoặc video MP4/MOV · file dài ≥ 45 giây tự chọn chế độ Chuyên sâu</span>
              <input type="file" accept="audio/*,video/*,.m4a,.mp4,.mov,.mkv,.webm" multiple hidden></div>
            <div id="cbRows" class="mt"></div>
          </div>
          <div class="card" id="cbPending"></div>
        </div>
        <div class="stack">
          <div class="card"><div class="card-title"><span class="step">2</span> Thiết lập chung</div>
            <div class="field"><label>Ngôn ngữ của giọng mẫu</label><select class="input" id="cbLang">${languageOptions(st.language)}</select></div>
            <div class="field"><label>Câu đọc thử</label><textarea class="input" id="cbPreview" rows="2"></textarea></div>
            <div class="field">${switchRow("cbDenoise", "Khử ồn giọng mẫu", "Lọc tạp âm, tiếng vang trước khi phân tích (HarmoChrono — đổi mô hình trong Cài đặt)", LS.get("cbDenoise", false))}</div>
            <button class="btn primary big mt" id="cbGo">${icon("sparkles")} Bắt đầu training</button>
            <p class="small muted" style="margin:8px 0 0">Mẹo: muốn chạy qua đêm rồi tự tắt máy, vào mục <a href="#/queue">Hàng đợi</a> chọn “Khi tất cả chạy xong: Tắt máy tính”.</p>
          </div>
          <div class="card" id="cbRunning"></div>
        </div>
      </div>`;
    $("#cbPreview", root).value = st.preview_text;
    const dz = $("#cbDrop", root), inp = $("input", dz);
    dz.onclick = () => inp.click();
    inp.onchange = () => { this.addFiles([...inp.files]); inp.value = ""; };
    dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("over"); });
    dz.addEventListener("dragleave", () => dz.classList.remove("over"));
    dz.addEventListener("drop", (e) => { e.preventDefault(); dz.classList.remove("over"); this.addFiles([...e.dataTransfer.files]); });
    $("#cbDenoise", root).onchange = (e) => LS.set("cbDenoise", e.target.checked);
    $("#cbGo", root).onclick = () => this.start();
    this.renderRows();
  },
  addFiles(files) {
    files = files.filter((f) => /^(audio|video)\//.test(f.type) || /\.(wav|mp3|m4a|flac|ogg|aac|mp4|mov|mkv|webm)$/i.test(f.name));
    if (!files.length) return toast("Không có file âm thanh/video hợp lệ", "err");
    for (const f of files) {
      const row = { id: this.nextId++, file: f, name: f.name.replace(/\.[^.]+$/, "").replace(/[_]+/g, " ").trim().slice(0, 60), mode: "quick", ref: "", ed: null };
      this.rows.push(row);
      this.buildRow(row);
      this.loadWave(row);
    }
    this.renderRows();
  },
  buildRow(r) {
    r.el = h(`<div class="cbrow" data-id="${r.id}">
        <div class="row" style="gap:8px">
          <label class="small" style="font-weight:600;white-space:nowrap">Tên giọng</label>
          <input class="input sm grow" data-f="name" value="${esc(r.name)}" placeholder="VD: Trúc - review" maxlength="60">
          <select class="input sm" data-f="mode" style="width:130px"><option value="quick">Nhanh</option><option value="pro">Chuyên sâu</option></select>
          <button class="btn sm ghost" data-a="ref" title="Lời thoại của đoạn chọn (không bắt buộc)">${icon("type")} <span>Lời thoại</span></button>
          <button class="btn sm icon ghost" data-a="del" title="Bỏ file này">${icon("x")}</button>
        </div>
        <div class="small muted ell" style="margin:6px 0 4px">${icon("file")} ${esc(r.file.name)} <span class="fdur"></span></div>
        <div class="cbwave"><div class="row small muted"><span class="spin"></span> Đang đọc file…</div></div>
        <div class="wave-info hidden"><span class="badge selb"></span>
          <button class="btn sm" data-a="play">${icon("play")} Nghe đoạn chọn</button>
          <button class="btn sm" data-a="best">${icon("scissors")} Tự chọn ~10 giây tốt nhất</button>
          <button class="btn sm ghost" data-a="all">Chọn toàn bộ</button></div>
        <textarea class="input mt-s hidden" data-f="ref" rows="3" placeholder="Dán lời thoại của đoạn đã chọn (đúng chính tả). Chế độ Chuyên sâu: lời thoại cả bản ghi. Để trống: tự nhận dạng."></textarea>
      </div>`);
    const el = r.el;
    $("[data-f='mode']", el).value = r.mode;
    el.addEventListener("input", (e) => {
      const f = e.target.dataset.f;
      if (!f) return;
      r[f] = e.target.value;
      if (f === "ref") $("[data-a='ref']", el).classList.toggle("ghost", !r.ref.trim());
    });
    el.addEventListener("change", (e) => {
      if (e.target.dataset.f !== "mode") return;
      r.mode = e.target.value;
      r.modeTouched = true;
      if (r.ed) { if (r.mode === "pro") r.ed.selectAll(); else r.ed.autoBest(); }
    });
    el.addEventListener("click", (e) => {
      const b = e.target.closest("[data-a]"); if (!b) return;
      const a = b.dataset.a, ed = r.ed;
      if (a === "del") { ed && ed.stopPlay(); this.rows = this.rows.filter((x) => x !== r); this.renderRows(); }
      if (a === "ref") { const ta = $("textarea", el); ta.classList.toggle("hidden"); if (!ta.classList.contains("hidden")) ta.focus(); }
      if (!ed) return;
      if (a === "play") { this.rows.forEach((x) => x !== r && x.ed && x.ed.playing && x.ed.stopPlay()); ed.playing ? ed.stopPlay() : ed.playSel(); }
      if (a === "best") ed.autoBest();
      if (a === "all") ed.selectAll();
    });
  },
  async loadWave(r) {
    const ed = new WaveEditor(() => this.onSel(r));
    const box = $(".cbwave", r.el);
    try { await ed.load(r.file); }
    catch (e) {
      box.innerHTML = `<div class="small" style="color:var(--warn)">${icon("alert")} Không hiện được sóng âm của file này — sẽ gửi nguyên file để phân tích.</div>`;
      return;
    }
    r.ed = ed;
    box.innerHTML = "";
    box.appendChild(ed.el);
    $(".wave-info", r.el).classList.remove("hidden");
    $(".fdur", r.el).textContent = "· " + fmtClock(ed.duration);
    if (ed.duration >= 45 && !r.modeTouched) { r.mode = "pro"; $("[data-f='mode']", r.el).value = "pro"; }
    const pro = $("[data-f='mode'] option[value='pro']", r.el);
    pro.disabled = ed.duration < 20;
    if (r.mode === "pro") ed.selectAll();
    requestAnimationFrame(() => ed.draw());
    this.onSel(r);
  },
  onSel(r) {
    const ed = r.ed, b = $(".selb", r.el);
    if (!ed || !b) return;
    const L = ed.selLen;
    const warn = r.mode === "pro" ? L < 20 ? " (quá ngắn — cần ≥ 20 giây)" : L < 60 ? " (nên ≥ 1 phút)" : "" : L < 3 ? " (quá ngắn)" : L > 15 ? " (dài — tạo giọng sẽ chậm hơn)" : "";
    b.className = "badge selb " + (warn ? "warn" : "ok");
    b.textContent = `Dùng ${fmtClock(ed.start)}–${fmtClock(ed.end)} · ${fmtSec(L)}${warn}`;
    const pb = $("[data-a='play']", r.el);
    pb.innerHTML = ed.playing ? `${icon("stop")} Dừng` : `${icon("play")} Nghe đoạn chọn`;
  },
  renderRows() {
    const box = $("#cbRows", this.root || document);
    if (!box) return;
    $("#cbGo", this.root).innerHTML = `${icon("sparkles")} Bắt đầu training${this.rows.length ? " " + this.rows.length + " giọng" : ""}`;
    box.innerHTML = "";
    if (!this.rows.length) return;
    box.appendChild(h(`<div class="small muted" style="margin-bottom:6px"><b>${this.rows.length} file</b> — đặt tên cho từng giọng, kéo chuột trên sóng âm để chọn đoạn dùng làm mẫu (kéo hai mép để chỉnh), dán lời thoại nếu có.</div>`));
    for (const r of this.rows) { box.appendChild(r.el); if (r.ed) requestAnimationFrame(() => r.ed.draw()); }
  },
  async start() {
    if (!this.rows.length) return toast("Hãy thêm file giọng trước", "err");
    if (this.rows.some((r) => !r.ed && $(".cbwave .spin", r.el))) return toast("Đang đọc file, chờ một chút…", "err");
    const names = this.rows.map((r) => r.name.trim());
    if (names.some((n) => !n)) return toast("Có file chưa đặt tên giọng", "err");
    const dup = names.find((n, i) => names.findIndex((m) => m.toLowerCase() === n.toLowerCase()) !== i);
    if (dup) return toast(`Trùng tên “${dup}” — hãy đặt tên khác nhau`, "err");
    for (const r of this.rows) {
      if (!r.ed) continue;
      if (r.ed.selLen < 3) return toast(`“${r.name}”: đoạn chọn quá ngắn (cần ít nhất 3 giây)`, "err");
      if (r.mode === "pro" && r.ed.selLen < 20) return toast(`“${r.name}”: chế độ Chuyên sâu cần chọn ít nhất 20 giây`, "err");
    }
    const btn = $("#cbGo", this.root);
    btn.disabled = true;
    let n = 0;
    const total = this.rows.length;
    try {
      for (const r of [...this.rows]) {
        btn.innerHTML = `<span class="spin"></span> Đang gửi giọng ${n + 1}/${total}…`;
        r.ed && r.ed.stopPlay();
        const fd = new FormData();
        if (r.ed) fd.append("audio", await r.ed.exportWav(), (r.file.name.replace(/\.[^.]+$/, "") || "mau") + ".wav");
        else fd.append("audio", r.file, r.file.name);
        fd.append("name", r.name.trim());
        fd.append("mode", r.mode);
        fd.append("ref_text", r.ref.trim());
        fd.append("language", $("#cbLang", this.root).value);
        fd.append("preview_text", $("#cbPreview", this.root).value.trim());
        fd.append("denoise", $("#cbDenoise", this.root).checked ? "1" : "0");
        fd.append("auto_trim", r.ed ? "0" : "1");  // da tu chon doan tren song am
        await api.upload("/api/clone-batch", fd);
        this.rows = this.rows.filter((x) => x !== r);
        n++;
        this.renderRows();
      }
      toast(`Đã xếp ${n} giọng vào hàng training — chạy lần lượt từng giọng`);
    } catch (e) { toast(e.message, "err", 7000); }
    finally { btn.disabled = false; this.renderRows(); this.refresh(); }
  },
  async refresh() {
    if (!this.root) return;
    let jobs = [], pend = [];
    try { [jobs, pend] = await Promise.all([api.get("/api/jobs"), api.get("/api/voices?pending=1")]); } catch { return; }
    const tr = jobs.filter((j) => j.kind === "clone" && (j.title || "").startsWith("Training giọng"));
    const act = tr.filter((j) => j.status === "queued" || j.status === "running").reverse();
    const failed = tr.filter((j) => j.status === "error").slice(0, 5);
    const run = $("#cbRunning", this.root);
    run.innerHTML = `<div class="card-title">${icon("queue")} Đang training <span class="sub">(${act.length})</span></div>
      ${act.length ? act.map((j) => `<div class="qrow"><div class="grow" style="min-width:0">
          <div class="row" style="gap:8px"><b class="ell">${esc(j.title.replace("Training giọng ", ""))}</b><span class="badge ${j.status === "running" ? "p" : ""}">${j.status === "running" ? "Đang chạy" : "Đang chờ"}</span></div>
          <div class="small muted ell">${esc(j.message || "")}</div>
          ${j.status === "running" ? `<div class="pbar" style="margin-top:6px"><div style="width:${Math.max(3, (j.progress || 0) * 100)}%"></div></div>` : ""}</div>
          <button class="btn sm ghost danger" data-c="${j.id}" data-t="${esc(j.title || "")}" title="Hủy tác vụ này">${icon("x")}</button></div>`).join("")
        : `<div class="small muted">Chưa có giọng nào đang training.</div>`}
      ${failed.map((j) => `<div class="small" style="color:var(--err);margin-top:6px">${icon("alert")} ${esc(j.title.replace("Training giọng ", ""))}: ${esc(j.error || "lỗi")}</div>`).join("")}`;
    hydrateIcons(run);
    run.onclick = async (e) => { const b = e.target.closest("[data-c]"); if (b) { await cancelJob({ id: b.dataset.c, title: b.dataset.t || "" }); this.refresh(); } };
    const sig = pend.map((v) => v.name + (v.sim_score ?? "")).join("|");
    if (sig !== this.sig) { this.sig = sig; this.renderPending(pend); }
  },
  renderPending(pend) {
    const box = $("#cbPending", this.root);
    box.innerHTML = `<div class="card-title">${icon("check")} Chờ duyệt <span class="sub">(${pend.length}) — nghe thử, đọc thử rồi lưu vào thư viện</span>
        ${pend.length > 1 ? `<button class="btn sm" id="cbSaveAll" style="margin-left:auto">${icon("check")} Lưu tất cả</button>` : ""}</div>
      ${pend.length ? `<div class="pendgrid">${pend.map((v) => `<div class="pend" data-v="${esc(v.name)}">
          <div class="row" style="gap:8px">${avatar(v.name)}<input class="input sm grow" data-f="nn" value="${esc(v.name)}" maxlength="60" title="Đổi tên trước khi lưu"></div>
          <div class="row" style="gap:6px;margin:8px 0;flex-wrap:wrap">
            ${v.sim_score != null ? `<span class="badge ${scoreCls(v.sim_score)}">giống ${v.sim_score}%</span>` : ""}
            ${v.pro ? `<span class="badge p">chuyên sâu</span>` : `<span class="badge">nhanh</span>`}
            <span class="small muted ell" title="${esc(v.batch_file)}">${esc(v.batch_file)}</span></div>
          <div class="pl"></div>
          <div class="small muted" style="margin:6px 0 4px">Nghe giọng gốc: <a href="#" data-a="ref">phát đoạn mẫu</a></div>
          <div class="row" style="gap:6px"><input class="input sm grow" data-f="try" placeholder="Gõ câu bất kỳ để đọc thử…"><button class="btn sm" data-a="try">${icon("play")} Đọc thử</button></div>
          <div class="tryres"></div>
          <div class="row mt-s" style="gap:6px"><button class="btn sm primary grow" data-a="save">${icon("check")} Lưu vào thư viện</button>
            <button class="btn sm ghost danger" data-a="drop">${icon("trash")} Bỏ</button></div>
        </div>`).join("")}</div>`
        : `<div class="small muted">Chưa có giọng nào chờ duyệt. Giọng training xong sẽ hiện ở đây.</div>`}`;
    hydrateIcons(box);
    $$(".pend", box).forEach((el) => {
      const p = new Player(voiceAudioUrl(el.dataset.v, "preview") + "&r=" + Date.now(), { small: true });
      $(".pl", el).appendChild(p.el);
    });
    box.onclick = async (e) => {
      if (e.target.id === "cbSaveAll" || e.target.closest("#cbSaveAll")) {
        let k = 0;
        for (const el of $$(".pend", box)) { if (await this.approve(el, true)) k++; }
        toast(`Đã lưu ${k} giọng vào thư viện`); this.sig = ""; this.refresh(); loadVoices();
        return;
      }
      const b = e.target.closest("[data-a]"); if (!b) return;
      e.preventDefault();
      const el = b.closest(".pend"), name = el.dataset.v;
      if (b.dataset.a === "ref") quickPlay(voiceAudioUrl(name, "ref") + "&r=" + Date.now());
      if (b.dataset.a === "save") { if (await this.approve(el)) { this.sig = ""; this.refresh(); loadVoices(); } }
      if (b.dataset.a === "drop") {
        if (!(await confirmDialog("Bỏ giọng này?", `Giọng “${name}” sẽ bị xóa, không lưu vào thư viện.`, "Bỏ giọng", true))) return;
        await api.del(`/api/voices/${encodeURIComponent(name)}`);
        this.sig = ""; this.refresh();
      }
      if (b.dataset.a === "try") this.tryRead(el, name, b);
    };
    box.onkeydown = (e) => { if (e.key === "Enter" && e.target.dataset.f === "try") $("[data-a='try']", e.target.closest(".pend")).click(); };
  },
  async approve(el, quiet = false) {
    const name = el.dataset.v, nn = $("[data-f='nn']", el).value.trim() || name;
    try {
      const r = await api.post(`/api/voices/${encodeURIComponent(name)}/approve`, { new_name: nn });
      if (!quiet) toast(`Đã lưu “${r.name}” vào thư viện`);
      return true;
    } catch (er) { toast(er.message, "err", 6000); return false; }
  },
  async tryRead(el, name, btn) {
    const text = $("[data-f='try']", el).value.trim() || $("#cbPreview", this.root).value.trim() || state.settings.preview_text;
    btn.disabled = true;
    const old = btn.innerHTML;
    btn.innerHTML = `<span class="spin"></span>`;
    try {
      const st = state.settings;
      const r = await api.post("/api/tts", { text, voice: name, language: $("#cbLang", this.root).value, quality: st.quality, format: "wav", normalize: true, speed: 1 });
      const j = await pollJob(r.job, (x) => { if (x.status === "queued") btn.innerHTML = `<span class="spin"></span> chờ`; });
      if (j.status === "done") {
        const box = $(".tryres", el);
        box.innerHTML = "";
        const p = new Player(fileUrl(j.result.file), { small: true, duration: j.result.duration });
        box.appendChild(p.el);
        if (j.result.sim != null) box.appendChild(h(`<span class="badge ${scoreCls(j.result.sim)}" style="margin-left:6px">giống ${j.result.sim}%</span>`));
        p.btn.click();
      }
    } catch (er) { toast(er.message, "err", 6000); }
    finally { btn.disabled = false; btn.innerHTML = old; }
  },
};

/* =====================================================================
   EQ RIENG CHO GIONG — nghe thu truc tiep (Web Audio, 48 kHz, cung cong thuc voi may chu)
   ===================================================================== */
const EQ_BANDS = [
  [100, "lowshelf", "100", "Trầm sâu: độ dày, tiếng ù"],
  [200, "peaking", "200", "Ấm, dày giọng"],
  [400, "peaking", "400", "Đục, nghe như nói trong hộp"],
  [800, "peaking", "800", "Giọng mũi"],
  [1600, "peaking", "1,6k", "Rõ chữ"],
  [3200, "peaking", "3,2k", "Nổi giọng, gần mic"],
  [6400, "peaking", "6,4k", "Chói, tiếng xì (s, x)"],
  [10000, "highshelf", "10k", "Sáng, thoáng"],
];
const EQ_Q = 1.2;
const EQ_PRESETS = [
  ["flat", "Phẳng", [0, 0, 0, 0, 0, 0, 0, 0]],
  ["warm", "Ấm áp", [3, 2.5, 0, -1, 0, 0, -1.5, -2]],
  ["clear", "Trong trẻo", [-2, -1, -1.5, 0, 1, 2.5, 2, 3]],
  ["thick", "Dày giọng", [3.5, 3, 1, 0, -1, 0, 0, 0]],
  ["speech", "Rõ lời", [-3, -1, -2, 0, 2, 3, 1, 1]],
  ["deess", "Giảm chói", [0, 0, 0, 0, 0, -1, -4, -3]],
  ["demud", "Giảm ù, đục", [-6, -3, -2.5, 0, 0, 0, 0, 0]],
  ["radio", "Radio", [-12, -6, 0, 2, 3, 2, -6, -12]],
];

class EqPanel {
  constructor({ src, eq = null, onChange = null }) {
    this.src = src;
    this.onChange = onChange;
    this.gains = (eq && eq.bands ? eq.bands : [0, 0, 0, 0, 0, 0, 0, 0]).map(Number);
    this.preset = (eq && eq.preset) || this.matchPreset();
    this.bypass = false;
    this.el = h(`<div class="eqp">
      <div class="eqp-top">
        <button class="btn sm primary" data-e="play">${icon("play")} Nghe thử</button>
        <div class="eqp-ab"></div>
        <label class="small muted eqp-loop"><input type="checkbox" checked> Lặp lại</label>
        <span class="grow"></span>
        <span class="small muted eqp-st"><span class="spin"></span> Đang tải giọng…</span>
      </div>
      <div class="eqp-presets"></div>
      <div class="eqp-graph"><canvas></canvas></div>
      <div class="eqp-bands">${EQ_BANDS.map(([, , lbl, tip], i) => `<div class="eqp-b" title="${esc(tip)} — bấm đúp để về 0">
        <span class="v">0</span><input type="range" min="-12" max="12" step="0.5" value="0" data-i="${i}" aria-label="${esc(lbl)} Hz">
        <b>${lbl}</b><small>${esc(tip.split(":")[0].split(",")[0])}</small></div>`).join("")}</div>
    </div>`);
    this.ab = segmented([["eq", "Có EQ"], ["raw", "Giọng gốc"]], "eq", (v) => this.setBypass(v === "raw"));
    $(".eqp-ab", this.el).appendChild(this.ab);
    const pr = $(".eqp-presets", this.el);
    pr.innerHTML = EQ_PRESETS.map(([k, l]) => `<button type="button" class="chip" data-p="${k}">${esc(l)}</button>`).join("");
    pr.addEventListener("click", (e) => { const b = e.target.closest("[data-p]"); if (b) this.applyPreset(b.dataset.p); });
    $$(".eqp-b input", this.el).forEach((inp) => {
      inp.addEventListener("input", () => this.setGain(+inp.dataset.i, +inp.value, true));
      inp.addEventListener("dblclick", () => this.setGain(+inp.dataset.i, 0, true));
    });
    $("[data-e='play']", this.el).onclick = () => (this.node ? this.stop() : this.play());
    this.loopEl = $(".eqp-loop input", this.el);
    this.loopEl.onchange = () => { if (this.node) this.node.loop = this.loopEl.checked; };
    this.canvas = $("canvas", this.el);
    this.ro = new ResizeObserver(() => this.draw());
    this.ro.observe($(".eqp-graph", this.el));
    this.syncUI();
    this.init();
  }
  async init() {
    try {
      this.ctx = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 48000 });
      this.filters = EQ_BANDS.map(([f, type]) => {
        const n = this.ctx.createBiquadFilter();
        n.type = type; n.frequency.value = f; n.Q.value = EQ_Q;
        return n;
      });
      for (let i = 0; i < this.filters.length - 1; i++) this.filters[i].connect(this.filters[i + 1]);
      this.norm = this.ctx.createGain();
      this.filters[this.filters.length - 1].connect(this.norm);
      this.norm.connect(this.ctx.destination);
      this.applyGains();
      this.draw();
      const buf = await (await fetch(this.src)).arrayBuffer();
      this.buf = await this.ctx.decodeAudioData(buf);
      this.rms0 = EqPanel.rms(this.buf);
      $(".eqp-st", this.el).textContent = `Đoạn đọc thử · ${fmtSec(this.buf.duration)}`;
      this.renorm();
    } catch (e) {
      $(".eqp-st", this.el).innerHTML = `<span style="color:var(--err)">Không tải được giọng đọc thử</span>`;
    }
  }
  static rms(buf) {
    let s = 0, n = 0, pk = 0;
    for (let c = 0; c < buf.numberOfChannels; c++) {
      const d = buf.getChannelData(c);
      for (let i = 0; i < d.length; i++) { s += d[i] * d[i]; const a = Math.abs(d[i]); if (a > pk) pk = a; }
      n += d.length;
    }
    return { rms: Math.sqrt(s / Math.max(1, n)), peak: pk };
  }
  matchPreset() {
    const p = EQ_PRESETS.find(([, , g]) => g.every((x, i) => Math.abs(x - this.gains[i]) < 0.05));
    return p ? p[0] : "custom";
  }
  applyPreset(k) {
    const p = EQ_PRESETS.find((x) => x[0] === k);
    if (!p) return;
    this.gains = p[2].slice();
    this.preset = k;
    this.syncUI();
    this.applyGains();
    this.changed();
  }
  setGain(i, g, fromUser = false) {
    this.gains[i] = g;
    this.preset = this.matchPreset();
    if (fromUser) this.syncUI();
    this.applyGains();
    this.changed();
  }
  setBypass(v) { this.bypass = v; this.applyGains(); this.renorm(); this.draw(); }
  applyGains() {
    if (!this.filters) return;
    const t = this.ctx.currentTime;
    this.filters.forEach((f, i) => f.gain.setTargetAtTime(this.bypass ? 0 : this.gains[i], t, 0.015));
  }
  syncUI() {
    $$(".eqp-b", this.el).forEach((b, i) => {
      const g = this.gains[i];
      $("input", b).value = g;
      $(".v", b).textContent = (g > 0 ? "+" : "") + String(g).replace(".", ",");
      b.classList.toggle("on", Math.abs(g) >= 0.05);
    });
    $$(".eqp-presets .chip", this.el).forEach((c) => c.classList.toggle("on", c.dataset.p === this.preset));
    this.draw();
  }
  changed() {
    this.draw();
    clearTimeout(this._nt);
    this._nt = setTimeout(() => this.renorm(), 140);
    this.onChange && this.onChange(this.value());
  }
  isFlat() { return this.gains.every((g) => Math.abs(g) < 0.05); }
  value() { return this.isFlat() ? null : { bands: this.gains.slice(), preset: this.preset }; }
  async renorm() {
    // Giu do to nhu giong goc (giong may chu) -> so sanh cong bang, khong bi "to hon nghe hay hon"
    if (!this.buf || !this.norm) return;
    if (this.bypass || this.isFlat()) { this.norm.gain.setTargetAtTime(1, this.ctx.currentTime, 0.02); return; }
    const tok = (this._tok = (this._tok || 0) + 1);
    try {
      const off = new OfflineAudioContext(1, this.buf.length, 48000);
      const s = off.createBufferSource();
      s.buffer = this.buf;
      let last = s;
      EQ_BANDS.forEach(([f, type], i) => {
        const n = off.createBiquadFilter();
        n.type = type; n.frequency.value = f; n.Q.value = EQ_Q; n.gain.value = this.gains[i];
        last.connect(n); last = n;
      });
      last.connect(off.destination);
      s.start();
      const out = await off.startRendering();
      if (tok !== this._tok) return;
      const r1 = EqPanel.rms(out);
      let g = r1.rms > 1e-6 ? this.rms0.rms / r1.rms : 1;
      if (r1.peak * g > 0.98) g = 0.98 / r1.peak;
      this.norm.gain.setTargetAtTime(g, this.ctx.currentTime, 0.03);
    } catch (e) { /* bo qua */ }
  }
  play() {
    if (!this.buf) return toast("Giọng đọc thử chưa tải xong", "err");
    if (currentAudio) currentAudio.pause();
    if (this.ctx.state === "suspended") this.ctx.resume();
    const n = this.ctx.createBufferSource();
    n.buffer = this.buf;
    n.loop = this.loopEl.checked;
    n.connect(this.filters[0]);
    n.onended = () => { if (this.node === n) { this.node = null; this.renderBtn(); } };
    n.start();
    this.node = n;
    this.renderBtn();
  }
  stop() {
    if (this.node) { const n = this.node; this.node = null; try { n.stop(); } catch (e) { /* */ } }
    this.renderBtn();
  }
  renderBtn() {
    $("[data-e='play']", this.el).innerHTML = this.node ? `${icon("stop")} Dừng` : `${icon("play")} Nghe thử`;
  }
  draw() {
    const cv = this.canvas, box = cv.parentElement;
    const W = box.clientWidth, H = box.clientHeight || 150;
    if (!W) return;
    const dpr = window.devicePixelRatio || 1;
    cv.width = W * dpr; cv.height = H * dpr;
    cv.style.width = W + "px"; cv.style.height = H + "px";
    const g = cv.getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const cs = getComputedStyle(document.documentElement);
    const col = (v) => cs.getPropertyValue(v).trim();
    const fmin = 50, fmax = 12000, L = Math.log(fmax / fmin);
    const X = (f) => (Math.log(f / fmin) / L) * W;
    const Y = (db) => H / 2 - (db / 14) * (H / 2 - 8);
    g.clearRect(0, 0, W, H);
    g.font = "10.5px " + col("--font");
    g.lineWidth = 1;
    for (const db of [-12, -6, 0, 6, 12]) {
      g.strokeStyle = db === 0 ? col("--border-strong") : col("--border");
      g.beginPath(); g.moveTo(0, Y(db) + 0.5); g.lineTo(W, Y(db) + 0.5); g.stroke();
      g.fillStyle = col("--faint");
      g.fillText((db > 0 ? "+" : "") + db + " dB", 4, Y(db) - 3);
    }
    for (const [f, lbl] of [[100, "100"], [1000, "1k"], [10000, "10k"]]) {
      g.strokeStyle = col("--border");
      g.beginPath(); g.moveTo(X(f) + 0.5, 0); g.lineTo(X(f) + 0.5, H); g.stroke();
      g.fillStyle = col("--faint");
      g.fillText(lbl, X(f) + 4, H - 4);
    }
    // duong dap tuyen tong (tinh bang chinh bo loc cua trinh duyet)
    const N = Math.max(64, Math.floor(W / 2));
    const fr = new Float32Array(N);
    for (let i = 0; i < N; i++) fr[i] = fmin * Math.exp((L * i) / (N - 1));
    const tot = new Float32Array(N);
    if (this.filters) {
      const mag = new Float32Array(N), ph = new Float32Array(N);
      this.filters.forEach((f, k) => {
        if (Math.abs(this.gains[k]) < 0.05) return;
        const tmp = this.ctx.createBiquadFilter();
        tmp.type = f.type; tmp.frequency.value = f.frequency.value; tmp.Q.value = EQ_Q; tmp.gain.value = this.gains[k];
        tmp.getFrequencyResponse(fr, mag, ph);
        for (let i = 0; i < N; i++) tot[i] += 20 * Math.log10(Math.max(1e-6, mag[i]));
      });
    }
    const pc = this.bypass ? col("--faint") : col("--primary");
    g.beginPath();
    for (let i = 0; i < N; i++) { const x = X(fr[i]), y = Y(Math.max(-14, Math.min(14, tot[i]))); i ? g.lineTo(x, y) : g.moveTo(x, y); }
    g.strokeStyle = pc; g.lineWidth = 2.2; g.stroke();
    g.lineTo(W, Y(0)); g.lineTo(0, Y(0)); g.closePath();
    g.globalAlpha = 0.12; g.fillStyle = pc; g.fill(); g.globalAlpha = 1;
    EQ_BANDS.forEach(([f], k) => {
      let db = 0;
      const idx = Math.round((Math.log(f / fmin) / L) * (N - 1));
      if (idx >= 0 && idx < N) db = tot[idx];
      g.beginPath(); g.arc(X(f), Y(db), Math.abs(this.gains[k]) >= 0.05 ? 4 : 3, 0, Math.PI * 2);
      g.fillStyle = Math.abs(this.gains[k]) >= 0.05 ? pc : col("--surface"); g.fill();
      g.strokeStyle = pc; g.lineWidth = 1.5; g.stroke();
    });
  }
  destroy() {
    this.stop();
    try { this.ro.disconnect(); } catch (e) { /* */ }
    try { this.ctx && this.ctx.close(); } catch (e) { /* */ }
  }
}

function freeVoiceName(base) {
  if (!findVoice(base)) return base;
  for (let i = 2; i < 100; i++) if (!findVoice(`${base} ${i}`)) return `${base} ${i}`;
  return base;
}

/* Khung chinh EQ + luu vao thu vien. Tra ve { el, destroy } */
function eqEditor(voiceName, { eq = null, onSaved = null, onClose = null } = {}) {
  const v = findVoice(voiceName) || {};
  const cur = eq || v.eq || null;
  const el = h(`<div class="eqed">
    <div class="eq-host"></div>
    <div class="tip mt-s small">EQ được áp vào <b>mọi file tạo bằng giọng này</b>: Đọc văn bản, Tạo hàng loạt, Giọng cảm xúc. Phần phân tích giọng giữ nguyên, nên không phải nhân bản lại. File đã tạo trước đó không bị đổi.</div>
    <div class="eqed-save">
      <label class="eqed-opt"><input type="radio" name="eqsv" value="new" checked>
        <span><b>Lưu thành giọng mới</b><input class="input" maxlength="60" placeholder="Tên giọng mới"></span></label>
      <label class="eqed-opt"><input type="radio" name="eqsv" value="this">
        <span><b>Áp dụng vào chính giọng “${esc(voiceName)}”</b><small class="muted">Thay âm sắc của giọng này${cur ? " (thay EQ đang có)" : ""}</small></span></label>
      <div class="row mt-s"><button class="btn primary" data-e="save">${icon("save")} Lưu vào thư viện</button>
        ${onClose ? `<button class="btn ghost" data-e="close">Đóng</button>` : ""}
        <span class="small muted grow eqed-msg"></span></div>
    </div></div>`);
  const nameIn = $(".eqed-opt input.input", el);
  const baseName = voiceName.replace(/\s*\(EQ(?: \d+)?\)$/i, "");
  nameIn.value = freeVoiceName(`${baseName} (EQ)`.slice(0, 60));
  nameIn.addEventListener("focus", () => { $("input[value='new']", el).checked = true; });
  const panel = new EqPanel({ src: voiceAudioUrl(voiceName, "raw") + "&r=" + Date.now(), eq: cur });
  $(".eq-host", el).appendChild(panel.el);
  let busy = false;
  $("[data-e='save']", el).onclick = async () => {
    if (busy) return;
    const mode = $("input[name='eqsv']:checked", el).value;
    const val = panel.value();
    let save_as = null, overwrite = false;
    if (mode === "new") {
      save_as = nameIn.value.trim();
      if (!save_as) { nameIn.focus(); return toast("Hãy đặt tên cho giọng mới", "err"); }
      if (save_as.toLowerCase() === voiceName.toLowerCase()) save_as = null;
      else if (findVoice(save_as)) {
        overwrite = await confirmDialog("Trùng tên", `Thư viện đã có giọng “${save_as}”. Ghi đè bằng giọng mới?`, "Ghi đè", true);
        if (!overwrite) return;
      }
      if (save_as && !val && !await confirmDialog("EQ đang phẳng", "Bạn chưa chỉnh dải nào. Vẫn lưu một bản sao giọng không có EQ?", "Vẫn lưu")) return;
    }
    busy = true;
    const btn = $("[data-e='save']", el);
    btn.disabled = true;
    try {
      const r = await api.post(`/api/voices/${encodeURIComponent(voiceName)}/eq`, { eq: val, save_as, overwrite });
      await loadVoices();
      toast(save_as ? `Đã lưu giọng mới “${r.name}” vào thư viện` : (val ? `Đã áp EQ cho giọng “${r.name}”` : `Đã bỏ EQ của giọng “${r.name}”`), "ok");
      $(".eqed-msg", el).innerHTML = `${icon("check")} Đã lưu “${esc(r.name)}”`;
      if (save_as) nameIn.value = freeVoiceName(`${baseName} (EQ)`.slice(0, 60));
      onSaved && onSaved(r);
    } catch (e) { toast(e.message, "err", 7000); }
    finally { busy = false; btn.disabled = false; }
  };
  if (onClose) $("[data-e='close']", el).onclick = () => onClose();
  return { el, panel, destroy: () => panel.destroy() };
}
ICONS.eq = "M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6";

pages.clone = {
  init(root) {
    const st = state.settings;
    root.innerHTML = `
      <div class="page-head"><div><h1>Nhân bản giọng</h1><p>Giọng được phân tích <b>một lần duy nhất</b> rồi lưu vào thư viện để dùng mãi.</p></div></div>
      <div class="card modecard"><div class="row" style="gap:16px;flex-wrap:nowrap">
        <div class="cl-modeseg" id="clModeSeg"></div>
        <i class="info-i" tabindex="0" id="clModeHint" data-tip="">${icon("info")}</i></div></div>
      <div id="clBatch" class="hidden mt"></div>
      <div class="grid-2 mt" id="clSingle">
        <div class="stack">
          <div class="card"><div class="card-title"><span class="step">1</span> Giọng mẫu <span class="sub">— file âm thanh, video hoặc ghi âm trực tiếp</span></div>
            <div id="clSrc"></div></div>
          <div class="card" id="clStep2"><div class="card-title"><span class="step">2</span> <span id="clRefTitle">Lời thoại của đoạn mẫu</span> <span class="sub">— giúp nhân bản chính xác hơn</span></div>
            <textarea class="input" id="clRef" rows="3" placeholder="Để trống: phần mềm tự nhận dạng khi lưu. Hoặc bấm “Tự nhận dạng” để xem trước và sửa lại cho đúng."></textarea>
            <div class="row mt-s"><button class="btn sm" id="clAsr">${icon("wand")} Tự nhận dạng lời</button>
              <span class="small muted grow" id="clRefHint"></span></div>
          </div>
        </div>
        <div class="stack">
          <div class="card"><div class="card-title"><span class="step" id="clStepN">3</span> Lưu vào thư viện</div>
            <div class="field"><label>Tên giọng</label><input class="input" id="clName" placeholder="VD: Trúc - giọng review" maxlength="60"></div>
            <div class="field"><label>Ngôn ngữ của giọng mẫu</label><select class="input" id="clLang">${languageOptions(st.language)}</select></div>
            <div class="field"><label>Câu đọc thử</label><textarea class="input" id="clPreview" rows="3"></textarea></div>
            <div class="field"><label>Ghi chú (không bắt buộc)</label><input class="input" id="clNote" placeholder="VD: dùng cho video sản phẩm"></div>
            <div class="field" id="clTrimRow">${switchRow("clTrim", "Tự rút gọn giọng mẫu dài", "Đoạn > 15 giây sẽ được cắt còn ~10 giây để mỗi lần tạo nhanh hơn", st.auto_trim)}</div>
            <div class="field">${switchRow("clDenoise", "Khử ồn giọng mẫu", "Lọc tạp âm, tiếng vang trước khi phân tích (HarmoChrono — đổi mô hình trong Cài đặt)", false)}</div>
            <button class="btn primary big mt" id="clGo">${icon("sparkles")} Phân tích & lưu giọng</button>
          </div>
          <div id="clProgress" class="mt"></div>
          <div id="clResult" class="mt"></div>
        </div>
      </div>`;
    $("#clPreview").value = st.preview_text;
    this.editor = null;
    this.refFor = null;
    this.mode = LS.get("cloneMode", "quick");
    this.modeSeg = segmented([["quick", "Nhanh · 5–15 giây"], ["pro", "Chuyên sâu · 1–10 phút"], ["batch", "Hàng loạt · nhiều giọng"]], this.mode, (v) => this.setMode(v));
    $("#clModeSeg").appendChild(this.modeSeg);
    this.setMode(this.mode, true);
    $("#clAsr").onclick = () => this.transcribe();
    $("#clGo").onclick = () => this.save();
    $("#clRef").addEventListener("input", () => { this.refFor = this.selKey(); this.refHint(); });
  },
  setMode(v, first = false) {
    LS.set("cloneMode", v);
    const isBatch = v === "batch";
    $("#clSingle").classList.toggle("hidden", isBatch);
    $("#clBatch").classList.toggle("hidden", !isBatch);
    if (isBatch) {
      this.mode = v;
      $("#clModeHint").dataset.tip = "Hàng loạt: thả nhiều file giọng (mỗi file là 1 người), đặt tên rồi bấm Bắt đầu. Máy training lần lượt từng giọng — bạn có thể làm việc khác hoặc để chạy qua đêm. Giọng xong nằm ở mục Chờ duyệt: nghe thử, đọc thử rồi bấm Lưu.";
      batchClone.mount($("#clBatch"));
      return;
    }
    batchClone.stop();
    this.mode = v;
    const pro = v === "pro";
    $("#clModeHint").dataset.tip = pro
      ? "Chuyên sâu: đưa vào 1–10 phút giọng của một người. Phần mềm tự cắt câu, loại đoạn ồn/lẫn giọng khác, lấy dấu vân giọng từ toàn bộ bản ghi rồi thử nhiều đoạn mẫu và chấm điểm % giống để giữ đoạn tốt nhất. Mất khoảng 3–8 phút."
      : "Nhanh: 5–15 giây giọng rõ ràng là đủ, xong trong khoảng 10–30 giây. Muốn giống nhất hãy dùng chế độ Chuyên sâu.";
    $("#clTrimRow").classList.toggle("hidden", pro);
    $("#clRefTitle").textContent = pro ? "Lời thoại của bản ghi" : "Lời thoại của đoạn mẫu";
    $("#clRef").placeholder = pro
      ? "Không bắt buộc. Dán kịch bản/lời thoại của cả bản ghi (đúng chính tả), hoặc bấm “Tự nhận dạng lời” rồi sửa lại. Phần mềm sẽ khớp từng đoạn mẫu với lời thoại này để AI phân tích giọng chuẩn hơn."
      : "Để trống: phần mềm tự nhận dạng khi lưu. Hoặc bấm “Tự nhận dạng” để xem trước và sửa lại cho đúng.";
    if (!first) { $("#clRef").value = ""; this.refFor = null; }
    this.refHint();
    $("#clGo").innerHTML = pro ? `${icon("sparkles")} Phân tích chuyên sâu & lưu giọng` : `${icon("sparkles")} Phân tích & lưu giọng`;
    if (pro && !first && $("#clDenoise")) $("#clDenoise").checked = true;
    if (!first) { this.editor = null; this.renderEmpty(); }
    else this.renderEmpty();
  },
  show() { if (this.mode === "batch") batchClone.mount($("#clBatch")); },
  hide() { batchClone.stop(); if (this.eqEd) this.eqEd.panel.stop(); },
  selKey() { return this.editor ? `${this.editor.start.toFixed(2)}-${this.editor.end.toFixed(2)}` : null; },
  refHint() {
    const el = $("#clRefHint");
    if (this.mode === "pro") {
      el.innerHTML = infoIcon("Lời thoại cả bản ghi, đúng thứ tự. Đoạn nào không khớp sẽ tự dùng lời nhận dạng.");
      return;
    }
    if ($("#clRef").value.trim() && this.refFor && this.refFor !== this.selKey()) {
      el.innerHTML = `<span style="color:var(--warn)">Bạn đã đổi đoạn chọn — hãy nhận dạng lại hoặc xóa lời thoại để tự nhận dạng.</span>`;
    } else el.innerHTML = infoIcon("Lời thoại phải khớp đúng với đoạn đã chọn.");
  },
  renderEmpty() {
    const box = $("#clSrc");
    box.innerHTML = "";
    const drop = h(`<div><div class="drop" id="clDrop"><span class="big-ico">${icon("upload")}</span>
        <b>Kéo thả file vào đây hoặc bấm để chọn</b>
        <span>WAV, MP3, M4A, FLAC, OGG hoặc video MP4/MOV · ${this.mode === "pro" ? "<b>1–10 phút</b> giọng của một người, càng đa dạng ngữ điệu càng tốt" : "tốt nhất 5–12 giây, rõ tiếng, không nhạc nền"}</span>
        <input type="file" accept="audio/*,video/*,.m4a,.mp4,.mov,.mkv,.webm" hidden></div>
      <div class="row mt" style="justify-content:center"><span class="muted small">hoặc</span>
        <button class="btn" id="clRecBtn">${icon("record")} Ghi âm bằng micro</button>
        <span class="small muted">Mẹo ${infoIcon("Mẹo để nhân bản giống nhất: một người nói, không nhạc nền, không tiếng vang. Giọng tự nhiên, đúng phong cách bạn muốn (review, kể chuyện, quảng cáo…). " + (this.mode === "pro" ? "Chế độ chuyên sâu: bản ghi càng sạch và càng nhiều câu khác nhau (hỏi, cảm thán, kể) thì phần mềm chọn được mẫu càng giống." : "5–12 giây là đủ. Giọng mẫu càng dài thì mỗi lần tạo càng chậm."))}</span></div></div>`);
    box.appendChild(drop);
    const dz = $("#clDrop", drop), inp = $("input", dz);
    dz.onclick = () => inp.click();
    inp.onchange = () => inp.files[0] && this.loadFile(inp.files[0]);
    dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("over"); });
    dz.addEventListener("dragleave", () => dz.classList.remove("over"));
    dz.addEventListener("drop", (e) => { e.preventDefault(); dz.classList.remove("over"); e.dataTransfer.files[0] && this.loadFile(e.dataTransfer.files[0]); });
    $("#clRecBtn", drop).onclick = () => this.record();
  },
  async record() {
    const rec = new Recorder();
    try { await rec.start(); } catch (e) { toast("Không mở được micro: " + (e.message || e.name), "err", 6000); return; }
    const box = $("#clSrc");
    box.innerHTML = "";
    const el = h(`<div><div class="rec"><span class="rdot"></span><span>Đang ghi âm… <span id="clRecT">0:00</span></span>
      <span class="grow"></span><button class="btn sm" id="clRecStop">${icon("stop")} Dừng & dùng đoạn này</button>
      <button class="btn sm ghost" id="clRecCancel">Hủy</button></div>
      <p class="small muted">Hãy đọc tự nhiên một đoạn 8–12 giây, ví dụ: “${esc(state.settings.preview_text)}”</p></div>`);
    box.appendChild(el);
    const tm = setInterval(() => { $("#clRecT").textContent = fmtClock((Date.now() - rec.t0) / 1000); }, 250);
    $("#clRecStop").onclick = async () => { clearInterval(tm); const b = await rec.stop(); this.loadFile(new File([b], "Ghi âm " + new Date().toLocaleTimeString("vi-VN") + ".webm", { type: b.type })); };
    $("#clRecCancel").onclick = async () => { clearInterval(tm); await rec.stop(); this.renderEmpty(); };
  },
  async loadFile(file) {
    const box = $("#clSrc");
    box.innerHTML = `<div class="row"><span class="spin"></span> Đang đọc file…</div>`;
    const ed = new WaveEditor(() => this.onSel());
    try { await ed.load(file); }
    catch (e) {
      toast("Không đọc được file này. Hãy thử file WAV/MP3 hoặc video MP4 khác.", "err", 6000);
      this.renderEmpty();
      return;
    }
    this.editor = ed;
    this.file = file;
    box.innerHTML = "";
    const el = h(`<div><div class="file-chip">${icon("file")}<b>${esc(file.name)}</b><span class="badge">${esc(fmtSec(ed.duration))}</span>
      <span class="grow"></span><button class="btn sm ghost" id="clChange">${icon("refresh")} Đổi file</button></div>
      <div id="clWave"></div>
      <div class="wave-info"><span class="badge" id="clSelB"></span>
        <button class="btn sm" id="clPlay">${icon("play")} Nghe đoạn chọn</button>
        <button class="btn sm" id="clBest">${icon("scissors")} Tự chọn ~10 giây tốt nhất</button>
        <button class="btn sm ghost" id="clAll">Chọn toàn bộ</button></div>
      <p class="small muted" style="margin:8px 0 0">Kéo chuột trên sóng âm để chọn đoạn, kéo hai mép để chỉnh. Chỉ đoạn được tô màu mới được dùng làm giọng mẫu.</p></div>`);
    box.appendChild(el);
    $("#clWave", el).appendChild(ed.el);
    requestAnimationFrame(() => ed.draw());
    $("#clChange").onclick = () => { ed.stopPlay(); this.editor = null; this.renderEmpty(); };
    $("#clPlay").onclick = () => (ed.playing ? ed.stopPlay() : ed.playSel());
    $("#clBest").onclick = () => ed.autoBest();
    $("#clAll").onclick = () => ed.selectAll();
    if (!$("#clName").value.trim()) {
      const base = file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").trim();
      $("#clName").value = base.startsWith("Ghi âm") ? "" : base.slice(0, 40);
    }
    if (this.mode === "pro") {
      ed.selectAll();
      if (ed.duration < 60) toast(`Bản ghi chỉ ${Math.round(ed.duration)} giây — chế độ chuyên sâu cho kết quả tốt nhất với 1–10 phút.`, "err", 6000);
      if (ed.duration > 600) toast("Bản ghi dài hơn 10 phút — chỉ 10 phút đầu (hoặc đoạn bạn chọn) được dùng.", "ok", 6000);
    }
    this.onSel();
    if (this.mode !== "pro" && ed.duration > 15) toast(`File dài ${Math.round(ed.duration)} giây — đã tự chọn đoạn ~10 giây tốt nhất. Bạn có thể kéo để chỉnh.`);
  },
  onSel() {
    const ed = this.editor;
    if (!ed) return;
    const b = $("#clSelB");
    if (b) {
      const L = ed.selLen;
      if (this.mode === "pro") {
        b.className = "badge " + (L >= 60 && L <= 600 ? "ok" : "warn");
        b.textContent = `Dùng ${fmtClock(ed.start)}–${fmtClock(ed.end)} · ${fmtSec(L)}${L < 20 ? " (quá ngắn)" : L < 60 ? " (nên ≥ 1 phút)" : L > 600 ? " (chỉ dùng 10 phút)" : ""}`;
      } else {
        b.className = "badge " + (L >= 3 && L <= 15 ? "ok" : "warn");
        b.textContent = `Đoạn chọn ${fmtClock(ed.start)}–${fmtClock(ed.end)} · ${fmtSec(L)}${L < 3 ? " (hơi ngắn)" : L > 15 ? " (hơi dài)" : ""}`;
      }
    }
    const pb = $("#clPlay");
    if (pb) pb.innerHTML = ed.playing ? `${icon("stop")} Dừng` : `${icon("play")} Nghe đoạn chọn`;
    this.refHint();
  },
  async transcribe() {
    if (!this.editor) return toast("Hãy chọn giọng mẫu trước", "err");
    const btn = $("#clAsr");
    if (this.asrJob) { await cancelJob(this.asrJob); return; }     // dang chay -> bam lai = huy
    const old = btn.innerHTML;
    btn.innerHTML = `<span class="spin"></span> Đang nhận dạng… <span class="small muted">(bấm để hủy)</span>`;
    try {
      const fd = new FormData();
      fd.append("audio", await this.editor.exportWav(), "mau.wav");
      fd.append("language", $("#clLang").value);
      if (this.mode === "pro") fd.append("full", "1");
      const r = await api.upload("/api/transcribe", fd);
      this.asrJob = r.job;
      const j = await pollJob(r.job, (x) => { this.asrJob = x; if (x.status === "queued" || this.mode === "pro") btn.innerHTML = `<span class="spin"></span> ${esc(x.message || "Đang nhận dạng…")} <span class="small muted">(bấm để hủy)</span>`; });
      if (j.status === "done") {
        if (!(j.result.text || "").trim()) {
          toast("Không nghe rõ lời nói trong đoạn đã chọn (có thể toàn tiếng lặng, nhạc hoặc tiếng ồn). Hãy chọn đoạn có giọng nói rõ, hoặc tự gõ lời thoại.", "err", 9000);
          return;
        }
        $("#clRef").value = j.result.text;
        this.refFor = this.selKey();
        this.refHint();
        toast("Đã nhận dạng xong — hãy kiểm tra và sửa nếu cần");
      }
    } catch (e) { toast(e.message, "err", 6000); }
    finally { this.asrJob = null; btn.disabled = false; btn.innerHTML = old; }
  },
  async save() {
    if (this.busy) return;
    if (!this.editor) return toast("Hãy tải lên hoặc ghi âm giọng mẫu trước", "err");
    const name = $("#clName").value.trim();
    if (!name) { $("#clName").focus(); return toast("Hãy đặt tên cho giọng", "err"); }
    if (this.editor.selLen < 1) return toast("Đoạn chọn quá ngắn", "err");
    if (this.mode === "pro" && this.editor.selLen < 20) return toast("Chế độ chuyên sâu cần ít nhất 20 giây (tốt nhất 1–10 phút).", "err");
    let overwrite = false;
    if (findVoice(name)) {
      overwrite = await confirmDialog("Trùng tên", `Thư viện đã có giọng “${name}”. Ghi đè bằng giọng mới?`, "Ghi đè", true);
      if (!overwrite) return;
    }
    let ref = $("#clRef").value.trim();
    if (ref && this.mode !== "pro" && this.refFor && this.refFor !== this.selKey()) {
      const ok = await confirmDialog("Lời thoại có thể không khớp", "Bạn đã đổi đoạn chọn sau khi nhập lời thoại. Bỏ lời thoại cũ và để phần mềm tự nhận dạng lại?", "Tự nhận dạng lại");
      if (ok) ref = "";
    }
    this.busy = true;
    $("#clGo").disabled = true;
    this.editor.stopPlay();
    let job = null;
    const pv = new ProgressView($("#clProgress"), { onCancel: () => cancelJob(job) });
    $("#clResult").innerHTML = "";
    try {
      const fd = new FormData();
      fd.append("audio", await this.editor.exportWav(), "mau.wav");
      fd.append("name", name);
      fd.append("ref_text", ref);
      fd.append("language", $("#clLang").value);
      fd.append("preview_text", $("#clPreview").value.trim());
      fd.append("note", $("#clNote").value.trim());
      fd.append("auto_trim", $("#clTrim").checked ? "1" : "0");
      fd.append("overwrite", overwrite ? "1" : "0");
      fd.append("denoise", $("#clDenoise").checked ? "1" : "0");
      const r = await api.upload(this.mode === "pro" ? "/api/clone-pro" : "/api/clone", fd);
      job = r.job;
      const j = await pollJob(job, (x) => { job = x; pv.update(x); });
      pv.remove();
      if (j.status !== "done") { toast("Đã hủy"); return; }
      await loadVoices();
      this.showResult(j.result);
    } catch (e) { pv.remove(); toast(e.message, "err", 7000); }
    finally { this.busy = false; $("#clGo").disabled = false; }
  },
  showResult(r) {
    const el = h(`<div class="result latest">
      <div class="row" style="margin-bottom:10px">${avatar(r.name, "lg")}<div class="grow"><b style="font-size:15px">Đã lưu giọng “${esc(r.name)}”</b>
        <div class="small muted">Phân tích mất ${esc(fmtSec(r.analyze_sec))} (chỉ 1 lần). Từ nay chọn giọng này là tạo ngay, không phân tích lại.</div></div></div>
      <div class="pl"></div>
      ${r.score != null ? `<div class="scorebar mt-s"><span class="sc ${scoreCls(r.score)}">${r.score}%</span><div><b>Độ giống so với giọng thật</b>
        <div class="small muted">So với chính người đó nói một đoạn khác (100% = giống như người thật nói lại).${r.segments ? ` Đã phân tích ${r.segments} câu trong bản ghi.` : ""}</div></div></div>` : ""}
      ${r.candidates && r.candidates.length ? `<details class="adv"><summary>${icon("chevron")} Các đoạn mẫu đã thử (${r.candidates.length}) — đã chọn: ${esc(r.chosen)}</summary>
        <div class="stab">${r.candidates.map((c) => `<div><span>${esc(c.label)}${c.script ? ` <span class="small muted">· khớp lời thoại</span>` : ""}</span><b>${c.score}%</b></div>`).join("")}</div></details>` : ""}
      ${r.notes && r.notes.length ? `<div class="tip mt-s">${r.notes.map(esc).join("<br>")}</div>` : ""}
      <div class="small muted mt-s"><b>Lời thoại mẫu:</b> ${esc(r.ref_text)}</div>
      <div class="row mt"><button class="btn primary" data-a="use">${icon("type")} Đọc văn bản với giọng này</button>
        <button class="btn" data-a="eq">${icon("eq")} Chỉnh EQ giọng này</button>
        <button class="btn" data-a="new">${icon("plus")} Nhân bản giọng khác</button></div>
      <div class="cl-eq hidden"><div class="cl-eq-head">${icon("eq")}<div class="grow"><b>Chỉnh âm sắc (EQ)</b>
        <div class="small muted">Nghe thử, kéo các dải để giọng ấm hơn, trong hơn, bớt chói… (nghe thay đổi ngay khi kéo), rồi lưu thành một giọng trong thư viện.</div></div></div>
        <div class="cl-eq-body"></div></div></div>`);
    const p = new Player(fileUrl(r.preview) + "&t=" + Date.now());
    $(".pl", el).appendChild(p.el);
    this.closeEq();
    const openEq = () => {
      const box = $(".cl-eq", el);
      if (!box.classList.contains("hidden")) { box.scrollIntoView({ behavior: "smooth", block: "nearest" }); return; }
      if (p.audio) p.audio.pause();
      this.eqEd = eqEditor(r.name, {
        onClose: () => { this.closeEq(); box.classList.add("hidden"); },
        onSaved: (x) => { $("[data-a='use']", el).onclick = (ev) => { ev.stopPropagation(); useVoice(x.name); };
          $("[data-a='use']", el).innerHTML = `${icon("type")} Đọc văn bản với “${esc(x.name)}”`; },
      });
      $(".cl-eq-body", box).appendChild(this.eqEd.el);
      box.classList.remove("hidden");
      setTimeout(() => box.scrollIntoView({ behavior: "smooth", block: "nearest" }), 60);
    };
    el.addEventListener("click", (e) => {
      const a = e.target.closest("[data-a]")?.dataset.a;
      if (a === "use") useVoice(r.name);
      if (a === "eq") openEq();
      if (a === "new") { this.closeEq(); this.editor = null; this.renderEmpty(); $("#clName").value = ""; $("#clRef").value = ""; $("#clNote").value = ""; $("#clResult").innerHTML = ""; }
    });
    $("#clResult").innerHTML = "";
    $("#clResult").appendChild(el);
    p.play();
  },
  closeEq() { if (this.eqEd) { this.eqEd.destroy(); this.eqEd = null; } },
};
ICONS.wand = "M15 4V2M15 16v-2M8 9h2M20 9h2M17.8 11.8 19 13M17.8 6.2 19 5M3 21l9-9M12.2 6.2 11 5";

/* =====================================================================
   THIET KE GIONG
   ===================================================================== */
pages.design = {
  init(root) {
    const st = state.settings;
    const sel = (id, opts) => `<select class="input" id="${id}">${opts.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("")}</select>`;
    root.innerHTML = `
      <div class="page-head"><div><h1>Thiết kế giọng</h1><p>Tạo một giọng hoàn toàn mới từ mô tả (giới tính, độ tuổi, cao độ…) — không cần giọng mẫu. Ưng giọng nào thì lưu lại để dùng ổn định về sau.</p></div></div>
      <div class="grid-2 cols-left">
        <div class="stack"><div class="card">
          <div class="field"><label>Giới tính</label><div id="dsGender"></div></div>
          <div class="field"><label>Độ tuổi</label>${sel("dsAge", [["", "Tự động"], ["child", "Trẻ em"], ["teenager", "Thiếu niên"], ["young adult", "Thanh niên"], ["middle-aged", "Trung niên"], ["elderly", "Người cao tuổi"]])}</div>
          <div class="field"><label>Cao độ giọng</label>${sel("dsPitch", [["", "Tự động"], ["very low pitch", "Rất trầm"], ["low pitch", "Trầm"], ["moderate pitch", "Vừa"], ["high pitch", "Cao"], ["very high pitch", "Rất cao"]])}</div>
          <div class="field">${switchRow("dsWhisper", "Giọng thì thầm", "", false)}</div>
          <div class="field"><label>Chất giọng tiếng Anh</label>${sel("dsAccent", [["", "Không chọn"], ["american accent", "Mỹ"], ["british accent", "Anh"], ["australian accent", "Úc"], ["canadian accent", "Canada"], ["indian accent", "Ấn Độ"], ["korean accent", "Hàn Quốc"], ["japanese accent", "Nhật Bản"], ["chinese accent", "Trung Quốc"], ["russian accent", "Nga"], ["portuguese accent", "Bồ Đào Nha"]])}
            <span class="hint">Chỉ có tác dụng khi đọc tiếng Anh.</span></div>
          <div class="field"><label>Ngôn ngữ</label><select class="input" id="dsLang">${languageOptions(st.language)}</select></div>
          <div class="field"><label>Câu đọc thử</label><textarea class="input" id="dsText" rows="3"></textarea></div>
          <div class="field"><label>Số phương án</label><div id="dsCount"></div></div>
          <button class="btn primary big mt" id="dsGo">${icon("sparkles")} Tạo giọng</button>
          <div class="tip mt">Thiết kế giọng được huấn luyện chủ yếu với tiếng Anh và tiếng Trung; với tiếng Việt kết quả có thể chưa đều. Hãy tạo nhiều phương án, giọng nào ưng thì bấm <b>Lưu</b> — giọng đã lưu luôn giữ nguyên khi dùng lại.</div>
        </div></div>
        <div class="stack"><div id="dsProgress"></div><div id="dsList"></div></div>
      </div>`;
    this.gender = segmented([["", "Tự động"], ["male", "Nam"], ["female", "Nữ"]], "");
    $("#dsGender").appendChild(this.gender);
    this.count = segmented([["1", "1"], ["2", "2"], ["3", "3"], ["4", "4"]], "2");
    $("#dsCount").appendChild(this.count);
    $("#dsText").value = st.preview_text;
    $("#dsGo").onclick = () => this.generate();
    this.renderEmpty();
  },
  renderEmpty() {
    $("#dsList").innerHTML = `<div class="card empty"><span class="big-ico">${icon("sparkles")}</span><b>Chưa có phương án nào</b>Chọn đặc điểm giọng ở bên trái rồi bấm “Tạo giọng”.</div>`;
  },
  instruct() {
    return [this.gender.value, $("#dsAge").value, $("#dsPitch").value, $("#dsWhisper").checked ? "whisper" : "", $("#dsAccent").value].filter(Boolean).join(", ");
  },
  describe(ins) {
    const map = { male: "Nam", female: "Nữ", child: "Trẻ em", teenager: "Thiếu niên", "young adult": "Thanh niên", "middle-aged": "Trung niên", elderly: "Cao tuổi",
      "very low pitch": "Rất trầm", "low pitch": "Trầm", "moderate pitch": "Cao độ vừa", "high pitch": "Cao", "very high pitch": "Rất cao", whisper: "Thì thầm" };
    return ins ? ins.split(", ").map((x) => map[x] || x.replace(" accent", "")).join(" · ") : "Ngẫu nhiên";
  },
  async generate() {
    if (this.busy) return;
    this.busy = true;
    $("#dsGo").disabled = true;
    let job = null;
    const pv = new ProgressView($("#dsProgress"), { onCancel: () => cancelJob(job) });
    try {
      const r = await api.post("/api/design", { instruct: this.instruct(), text: $("#dsText").value.trim(), language: $("#dsLang").value, count: Number(this.count.value) });
      job = r.job;
      const j = await pollJob(job, (x) => { job = x; pv.update(x); });
      pv.remove();
      if (j.status === "done") this.showCands(j.result.candidates);
    } catch (e) { pv.remove(); toast(e.message, "err", 7000); }
    finally { this.busy = false; $("#dsGo").disabled = false; }
  },
  showCands(cands) {
    const list = $("#dsList");
    if ($(".empty", list)) list.innerHTML = "";
    const group = h(`<div class="card" style="margin-bottom:14px"><div class="card-title">${icon("sparkles")} ${esc(this.describe(cands[0]?.instruct))}
      <span class="sub">· ${new Date().toLocaleTimeString("vi-VN")}</span></div></div>`);
    cands.forEach((c, i) => {
      const el = h(`<div class="result"><div class="row"><b>Phương án ${i + 1}</b><span class="badge">seed ${c.seed}</span><span class="grow"></span>
        <button class="btn sm primary" data-a="save">${icon("save")} Lưu vào thư viện</button></div><div class="pl mt-s"></div></div>`);
      const p = new Player(fileUrl(c.file), { duration: c.duration });
      $(".pl", el).appendChild(p.el);
      $("[data-a=save]", el).onclick = async () => {
        const n = await saveVoiceFromAudio({ file: c.file, text: c.text, source: "design", instruct: c.instruct, language: c.language, suggested: this.describe(c.instruct).replace(/ · /g, " ") });
        if (n) { $("[data-a=save]", el).outerHTML = `<span class="badge ok">${icon("check")} Đã lưu “${esc(n)}”</span>`; }
      };
      group.appendChild(el);
    });
    list.prepend(group);
    if (cands[0]) setTimeout(() => $(".pbtn", group)?.click(), 50);
  },
};

/* =====================================================================
   GIONG CAM XUC (Fish Audio Drama-3 qua Orbiq Engine)
   ===================================================================== */
const EMO_PRESETS = [
  ["vui vẻ", "😊"], ["hào hứng", "🤩"], ["ấm áp", "🤗"], ["nhẹ nhàng", "🍃"], ["thuyết phục", "💼"], ["kể chuyện", "📖"],
  ["nghiêm túc", "🧐"], ["ngạc nhiên", "😮"], ["tò mò", "🤔"], ["xúc động", "🥹"], ["trầm buồn", "😔"], ["tức giận", "😠"],
  ["hài hước", "😜"], ["truyền cảm hứng", "🔥"], ["bí ẩn", "🕯️"], ["dõng dạc", "🎤"], ["thân mật", "☕"],
];
const EMO_SOUNDS = [["cười", "😄"], ["cười khẽ", "🙂"], ["thở dài", "😮‍💨"], ["hít thở", "💨"], ["ngừng ngắn", "⏸"], ["ngừng dài", "⏹"]];
const EMO_PAIRED = [["nhấn mạnh", "Nhấn mạnh"], ["thì thầm", "Thì thầm"], ["chậm", "Đọc chậm"], ["nhanh", "Đọc nhanh"], ["nhẹ", "Nói nhẹ"], ["dứt khoát", "Dứt khoát"]];

/* The loai noi dung cho "AI tu chen cam xuc" */
const EM_STYLES = [
  ["Bán hàng & dịch vụ", [
    ["ban_hang", "Bán hàng", "Hào hứng, thuyết phục; nhấn mạnh giá, ưu đãi, lời kêu gọi mua"],
    ["review", "Review", "Vui vẻ, ấm áp, chân thật như đang dùng thử sản phẩm"],
    ["tu_van", "Tư vấn, CSKH", "Ấm áp, lịch sự, rõ ràng; không chèn tiếng cười"],
    ["mc_su_kien", "MC, sự kiện", "Dõng dạc, trang trọng, sôi nổi kiểu dẫn chương trình, khai trương"],
  ]],
  ["Kể chuyện", [
    ["ke_chuyen", "Kể chuyện", "Giọng kể truyền cảm, ấm áp, có lúc xúc động"],
    ["tam_su", "Tâm sự", "Nhẹ nhàng, chậm rãi, sâu lắng"],
    ["tom_tat_phim", "Tóm tắt phim", "Kể chuyện có cao trào: tò mò, hồi hộp, bất ngờ"],
    ["kinh_di", "Kinh dị, bí ẩn", "Trầm, chậm, căng thẳng, có lúc thì thầm; không chèn tiếng cười"],
    ["thieu_nhi", "Truyện thiếu nhi", "Kể chuyện vui tươi, ngạc nhiên, ấm áp cho trẻ em"],
  ]],
  ["Chia sẻ & giải trí", [
    ["vlog", "Vlog đời thường", "Thân mật như nói chuyện với bạn, vui vẻ, đôi lúc hài hước"],
    ["podcast", "Podcast", "Trò chuyện thân mật, tò mò, nhẹ nhàng"],
    ["huong_dan", "Hướng dẫn, mẹo", "Thân mật, rõ ràng, nghiêm túc ở chỗ cần lưu ý"],
    ["hai_huoc", "Hài hước", "Tinh nghịch, trêu đùa, nhiều tiếng cười"],
    ["truyen_cam_hung", "Truyền cảm hứng", "Truyền động lực, nâng đỡ, giàu cảm xúc"],
    ["tin_tuc", "Tin tức, thông báo", "Nghiêm túc, rõ ràng, khách quan; không chèn tiếng cười"],
  ]],
];
const TAG_RE = /\[[^\[\]\n]{1,80}\]|<\/?[a-zA-ZÀ-ỹ ]{2,20}>/;
const TAG_RE_G = new RegExp(TAG_RE.source, "g");
function styleName(k) { const x = EM_STYLES.flatMap(([, xs]) => xs).find((y) => y[0] === k); return x ? x[1] : ""; }
function styleOptions(value, noneLabel) {
  return (noneLabel != null ? `<option value="">${esc(noneLabel)}</option>` : "") + EM_STYLES.map(([g, xs]) =>
    `<optgroup label="${esc(g)}">${xs.map(([k, l, d]) => `<option value="${k}" title="${esc(d)}" ${k === value ? "selected" : ""}>${esc(l)}</option>`).join("")}</optgroup>`).join("");
}
function styleSelect(value, onChange) {
  const all = EM_STYLES.flatMap(([, xs]) => xs);
  if (!all.some((x) => x[0] === value)) value = "ban_hang";
  const el = h(`<label class="em-style"><span class="small muted">Thể loại</span><select class="input sm">${EM_STYLES.map(([g, xs]) =>
    `<optgroup label="${esc(g)}">${xs.map(([k, l, d]) => `<option value="${k}" title="${esc(d)}">${esc(l)}</option>`).join("")}</optgroup>`).join("")}</select>
    <i class="info-i" tabindex="0">${icon("info")}</i></label>`);
  const sel = $("select", el), tip = $(".info-i", el);
  const sync = () => { const x = all.find((y) => y[0] === sel.value); tip.dataset.tip = x ? `${x[1]}: ${x[2]}` : ""; };
  sel.value = value;
  sync();
  sel.onchange = () => { sync(); onChange && onChange(sel.value); };
  Object.defineProperty(el, "value", { get: () => sel.value });
  return el;
}

/* ---------- Bang quy tac chen cam xuc (AI tu chen) ---------- */
async function openEmotionRules() {
  let data;
  try { data = await api.get("/api/emotion/rules"); } catch (e) { toast(e.message, "err"); return false; }
  let R = JSON.parse(JSON.stringify(data.rules));
  const D = data.defaults, STY = data.styles;
  const BUILTIN = new Set(Object.keys(D.emotions));
  const cap = (k) => (k ? k[0].toUpperCase() + k.slice(1) : "");
  const W = (arr) => (arr || []).join(", ");
  const P = (txt) => txt.split(/[,\n]/).map((x) => x.trim()).filter(Boolean);
  const emoOpts = (sel, none) => (none ? `<option value="">${esc(none)}</option>` : "") +
    Object.keys(R.emotions).map((k) => `<option value="${esc(k)}" ${k === sel ? "selected" : ""}>${esc(cap(k))}</option>`).join("");
  const TAGS = ["[cười]", "[cười khẽ]", "[thở dài]", "[hít thở]", "[ngừng ngắn]", "[ngừng dài]", "<nhấn mạnh>", "<thì thầm>",
    "<chậm>", "<nhanh>", "<nhẹ>", "<dứt khoát>", ...Object.keys(R.emotions).map((k) => `[${k}]`)];
  const sw = (id, on, label, tip) => `<label class="rl-sw"><input type="checkbox" id="${id}" ${on ? "checked" : ""}> ${esc(label)}${tip ? " " + infoIcon(tip) : ""}</label>`;
  const body = h(`<div class="rules">
    <div id="rlTabs"></div>
    <div class="rl-pane" data-p="emo">
      <p class="small muted">Câu có chứa từ khoá nào thì đọc bằng cảm xúc đó (câu khớp nhiều từ của cảm xúc nào hơn thì chọn cảm xúc đó). Phân cách từ khoá bằng dấu phẩy.</p>
      <table class="rl-table"><thead><tr><th style="width:150px">Cảm xúc</th><th>Từ khoá kích hoạt</th><th style="width:210px">Mô tả cho model ${infoIcon("Không bắt buộc. Cách đọc mô tả bằng tiếng Anh giúp Drama-3 hiểu chính xác hơn, ví dụ: warm, slightly amused. Để trống thì dùng mô tả có sẵn (hoặc chính tên cảm xúc).")}</th><th style="width:34px"></th></tr></thead><tbody id="rlEmo"></tbody></table>
      <button class="btn sm mt-s" id="rlAddEmo">${icon("plus")} Thêm cảm xúc mới</button>
      <div class="rl-grid mt">
        <div class="field"><label>Câu hỏi (kết thúc bằng “?”)</label><select class="input" id="rlQ">${emoOpts(R.question_emotion, "Không ưu tiên")}</select></div>
        <div class="field"><label>Câu cảm thán (kết thúc bằng “!”)</label><select class="input" id="rlX">${emoOpts(R.exclaim_emotion, "Không ưu tiên")}</select></div>
      </div>
    </div>
    <div class="rl-pane hidden" data-p="style">
      <p class="small muted">Cảm xúc mở bài, cảm xúc dùng khi câu không khớp từ khoá nào (chèn lại sau mỗi 3 câu), và các cảm xúc được ưu tiên hơn cho từng phong cách.</p>
      <table class="rl-table"><thead><tr><th style="width:110px">Phong cách</th><th style="width:150px">Mở bài</th><th style="width:150px">Mặc định</th><th>Ưu tiên</th><th style="width:150px">Câu kết (lời mời)</th></tr></thead><tbody id="rlSty"></tbody></table>
      <div class="field mt"><label>Từ khoá nhận biết câu kết / lời mời ${infoIcon("Câu cuối bài có các từ này sẽ được đọc bằng cảm xúc ở cột 'Câu kết'.")}</label><textarea class="input" rows="2" id="rlClose"></textarea></div>
    </div>
    <div class="rl-pane hidden" data-p="snd">
      <p class="small muted">Áp dụng khi tích “Thêm cười, ngừng, nhấn mạnh giá”.</p>
      <div class="rl-card">${sw("rlLaugh", R.sounds.laugh.on, "Cười ở cuối câu khen / hào hứng có dấu “!”")}
        <div class="field"><label>Câu có từ</label><textarea class="input" rows="2" id="rlLaughW"></textarea></div>
        <div class="field"><label>Từ gây cười to [cười] (còn lại là [cười khẽ])</label><input class="input" id="rlLaughBig"></div>
        <div class="rl-grid"><div class="field"><label>Tối đa 1 lần cười mỗi … câu</label><input class="input" type="number" min="1" max="20" id="rlEvery" style="width:90px"></div>
        <div class="field">${sw("rlLaughClose", R.sounds.laugh.closing, "Cười khẽ ở câu chào kết (…nhé!)")}</div></div></div>
      <div class="rl-card">${sw("rlSigh", R.sounds.sigh.on, "Thở dài trước câu than thở / nói về vấn đề", "Tự bỏ qua khi từ bị phủ định, ví dụ “không thấy mỏi”.")}
        <div class="field"><label>Câu có từ</label><textarea class="input" rows="2" id="rlSighW"></textarea></div></div>
      <div class="rl-card">${sw("rlBreath", R.sounds.breath.on, "Hít thở trước câu sắp tiết lộ điều đặc biệt")}
        <div class="field"><label>Câu có từ</label><textarea class="input" rows="2" id="rlBreathW"></textarea></div></div>
      <div class="rl-card rl-grid">${sw("rlPauseQ", R.sounds.pause_after_question, "Ngừng ngắn sau câu hỏi")}
        <div class="field"><label>Khoảng cách tối thiểu giữa 2 âm thanh (câu)</label><input class="input" type="number" min="1" max="10" id="rlGap" style="width:90px"></div></div>
      <div class="rl-card">${sw("rlEmph", R.emphasis.on, "Nhấn mạnh 1 cụm quan trọng nhất mỗi câu")}
        <div class="rl-grid">${sw("rlEmNum", R.emphasis.numbers, "Con số ưu đãi (giảm 30%, chỉ 5 triệu…)")}${sw("rlEmInt", R.emphasis.intensifiers, "siêu/cực/quá + tính từ")}${sw("rlEmSup", R.emphasis.superlative, "“… nhất”")}</div>
        <div class="field"><label>Luôn nhấn mạnh các từ</label><input class="input" id="rlEmW"></div></div>
    </div>
    <div class="rl-pane hidden" data-p="custom">
      <p class="small muted">Quy tắc của riêng bạn, được ưu tiên hơn quy tắc tự động. Ví dụ: câu có “Tân Á” → bao quanh bằng &lt;nhấn mạnh&gt;; câu có “cảm ơn” → chèn [xúc động] ở đầu câu.</p>
      <table class="rl-table"><thead><tr><th style="width:34px"></th><th>Khi câu có từ</th><th style="width:170px">Chèn</th><th style="width:160px">Vị trí</th><th style="width:34px"></th></tr></thead><tbody id="rlCus"></tbody></table>
      <datalist id="rlTagList">${TAGS.map((t) => `<option value="${esc(t)}">`).join("")}</datalist>
      <button class="btn sm mt-s" id="rlAddCus">${icon("plus")} Thêm quy tắc</button>
    </div>
  </div>`);
  const tabs = segmented([["emo", "Cảm xúc"], ["style", "Phong cách"], ["snd", "Âm thanh & nhấn mạnh"], ["custom", "Quy tắc riêng"]], "emo",
    (v) => $$(".rl-pane", body).forEach((p) => p.classList.toggle("hidden", p.dataset.p !== v)));
  $("#rlTabs", body).appendChild(tabs);
  const renderEmo = () => {
    $("#rlEmo", body).innerHTML = Object.entries(R.emotions).map(([k, v]) => `<tr data-k="${esc(k)}">
      <td>${BUILTIN.has(k) ? `<b>${esc(cap(k))}</b>` : `<input class="input sm" data-f="name" value="${esc(k)}">`}</td>
      <td><textarea class="input sm" rows="1" data-f="words">${esc(W(v.words))}</textarea></td>
      <td><input class="input sm" data-f="model" value="${esc(v.model || "")}" placeholder="${esc(BUILTIN.has(k) ? (state.emoDirs || {})[k] || "" : "VD: warm, slightly amused")}"></td>
      <td>${BUILTIN.has(k) ? "" : `<button class="btn sm icon ghost danger" data-del title="Xoá cảm xúc này">${icon("trash")}</button>`}</td></tr>`).join("");
    if (body.isConnected) requestAnimationFrame(() => $$("#rlEmo textarea", body).forEach((t) => growOnly(t, 160)));
  };
  const renderSty = () => {
    $("#rlSty", body).innerHTML = Object.entries(R.styles).map(([k, v]) => `<tr data-k="${k}"><td><b>${esc(STY[k] || k)}</b></td>
      <td><select class="input sm" data-f="opener">${emoOpts(v.opener, "Không")}</select></td>
      <td><select class="input sm" data-f="default">${emoOpts(v.default, "Không")}</select></td>
      <td><div class="rl-pref">${Object.keys(R.emotions).map((e) => `<label><input type="checkbox" value="${esc(e)}" ${v.prefer.includes(e) ? "checked" : ""}>${esc(cap(e))}</label>`).join("")}</div></td>
      <td><select class="input sm" data-f="closing">${emoOpts(R.closing.emotion[k], "Không")}</select></td></tr>`).join("");
  };
  const renderCus = () => {
    $("#rlCus", body).innerHTML = R.custom.map((c, i) => `<tr data-i="${i}">
      <td><input type="checkbox" data-f="on" ${c.on !== false ? "checked" : ""} title="Bật / tắt"></td>
      <td><input class="input sm" data-f="words" value="${esc(W(c.words))}" placeholder="VD: Tân Á, showroom"></td>
      <td><input class="input sm" data-f="tag" list="rlTagList" value="${esc(c.tag)}" placeholder="[cười] hoặc <nhấn mạnh>"></td>
      <td><select class="input sm" data-f="pos"><option value="start" ${c.pos === "start" ? "selected" : ""}>Đầu câu</option><option value="end" ${c.pos === "end" ? "selected" : ""}>Cuối câu</option><option value="wrap" ${c.pos === "wrap" ? "selected" : ""}>Bao quanh từ (thẻ &lt;…&gt;)</option></select></td>
      <td><button class="btn sm icon ghost danger" data-del>${icon("trash")}</button></td></tr>`).join("") ||
      `<tr><td colspan="5" class="small muted" style="padding:12px">Chưa có quy tắc riêng.</td></tr>`;
  };
  // doc lai du lieu tu form vao R
  const collect = () => {
    const em = {};
    $$("#rlEmo tr", body).forEach((tr) => {
      const old = tr.dataset.k, nm = (($("[data-f=name]", tr) || {}).value || old).trim().toLowerCase();
      if (!nm) return;
      em[nm] = { words: P($("[data-f=words]", tr).value), model: $("[data-f=model]", tr).value.trim() };
    });
    R.emotions = em;
    R.question_emotion = $("#rlQ", body).value; R.exclaim_emotion = $("#rlX", body).value;
    $$("#rlSty tr", body).forEach((tr) => {
      const k = tr.dataset.k;
      R.styles[k] = { ...R.styles[k], opener: $("[data-f=opener]", tr).value, default: $("[data-f=default]", tr).value,
        prefer: $$(".rl-pref input:checked", tr).map((x) => x.value) };
      R.closing.emotion[k] = $("[data-f=closing]", tr).value;
    });
    R.closing.words = P($("#rlClose", body).value);
    const so = R.sounds;
    so.laugh = { on: $("#rlLaugh", body).checked, words: P($("#rlLaughW", body).value), big_words: P($("#rlLaughBig", body).value),
      every: Number($("#rlEvery", body).value) || 3, closing: $("#rlLaughClose", body).checked };
    so.sigh = { on: $("#rlSigh", body).checked, words: P($("#rlSighW", body).value) };
    so.breath = { on: $("#rlBreath", body).checked, words: P($("#rlBreathW", body).value) };
    so.pause_after_question = $("#rlPauseQ", body).checked;
    so.min_gap = Number($("#rlGap", body).value) || 2;
    R.emphasis = { on: $("#rlEmph", body).checked, numbers: $("#rlEmNum", body).checked, intensifiers: $("#rlEmInt", body).checked,
      superlative: $("#rlEmSup", body).checked, words: P($("#rlEmW", body).value) };
    R.custom = $$("#rlCus tr[data-i]", body).map((tr) => ({ on: $("[data-f=on]", tr).checked, words: P($("[data-f=words]", tr).value),
      tag: $("[data-f=tag]", tr).value.trim(), pos: $("[data-f=pos]", tr).value }));
  };
  const fill = () => {
    renderEmo(); renderSty(); renderCus();
    $("#rlQ", body).innerHTML = emoOpts(R.question_emotion, "Không ưu tiên"); $("#rlX", body).innerHTML = emoOpts(R.exclaim_emotion, "Không ưu tiên");
    $("#rlClose", body).value = W(R.closing.words);
    $("#rlLaugh", body).checked = R.sounds.laugh.on; $("#rlLaughW", body).value = W(R.sounds.laugh.words);
    $("#rlLaughBig", body).value = W(R.sounds.laugh.big_words); $("#rlEvery", body).value = R.sounds.laugh.every;
    $("#rlLaughClose", body).checked = R.sounds.laugh.closing;
    $("#rlSigh", body).checked = R.sounds.sigh.on; $("#rlSighW", body).value = W(R.sounds.sigh.words);
    $("#rlBreath", body).checked = R.sounds.breath.on; $("#rlBreathW", body).value = W(R.sounds.breath.words);
    $("#rlPauseQ", body).checked = R.sounds.pause_after_question; $("#rlGap", body).value = R.sounds.min_gap;
    $("#rlEmph", body).checked = R.emphasis.on; $("#rlEmNum", body).checked = R.emphasis.numbers;
    $("#rlEmInt", body).checked = R.emphasis.intensifiers; $("#rlEmSup", body).checked = R.emphasis.superlative;
    $("#rlEmW", body).value = W(R.emphasis.words);
    hydrateIcons(body);
  };
  body.addEventListener("click", (e) => {
    const del = e.target.closest("[data-del]");
    if (del) {
      collect();
      const tr = del.closest("tr");
      if (tr.dataset.i != null) { R.custom.splice(Number(tr.dataset.i), 1); }
      else { delete R.emotions[tr.dataset.k]; }
      fill();
    }
  });
  $("#rlAddEmo", body).onclick = () => { collect(); let n = "cảm xúc mới", i = 2; while (R.emotions[n]) n = `cảm xúc mới ${i++}`; R.emotions[n] = { words: [], model: "" }; fill(); $$("#rlEmo [data-f=name]", body).pop()?.select(); };
  $("#rlAddCus", body).onclick = () => { collect(); R.custom.push({ on: true, words: [], tag: "", pos: "start" }); fill(); $$("#rlCus [data-f=words]", body).pop()?.focus(); };
  fill();
  return modal({
    title: "Quy tắc chèn cảm xúc", wide: true, body,
    foot: `<button class="btn ghost" data-a="reset">${icon("undo")} Khôi phục mặc định</button><span class="grow"></span><button class="btn" data-a="cancel">Huỷ</button><button class="btn primary" data-a="save">${icon("check")} Lưu quy tắc</button>`,
    onMount: (bg, close) => {
      bg.querySelector(".modal").classList.add("rules-modal");
      const grow = () => $$("#rlEmo textarea", bg).forEach((t) => growOnly(t, 160));
      requestAnimationFrame(grow);
      tabs.addEventListener("click", () => requestAnimationFrame(grow));
      $("[data-a=cancel]", bg).onclick = () => close(false);
      $("[data-a=reset]", bg).onclick = async () => {
        if (!(await confirmDialog("Khôi phục quy tắc mặc định?", "Mọi chỉnh sửa trong bảng quy tắc (kể cả cảm xúc và quy tắc riêng bạn đã thêm) sẽ bị xoá.", "Khôi phục", true))) return;
        R = JSON.parse(JSON.stringify(D)); fill(); toast("Đã đưa về mặc định — bấm Lưu để áp dụng");
      };
      $("[data-a=save]", bg).onclick = async () => {
        collect();
        try { const r = await api.post("/api/emotion/rules", { rules: R }); toast("Đã lưu quy tắc. Lần bấm “AI tự chèn cảm xúc” tới sẽ dùng quy tắc này.", "ok"); close(true); }
        catch (e) { toast(e.message, "err"); }
      };
    },
  });
}

/* =====================================================================
   LOC ON (HarmoChrono)
   ===================================================================== */
pages.denoise = {
  init(root) {
    root.innerHTML = `
      <div class="page-head"><div><h1>Lọc ồn</h1><p>Tách giọng nói khỏi tạp âm: tiếng xe, quạt, gió, tiếng người xung quanh, tiếng vang phòng. Lọc bằng <b>MossFormer2</b> (mạnh nhất) hoặc <b>HarmoChrono</b> (nhẹ, chạy CPU), rồi phục hồi giọng bằng AI và hoàn thiện như thu trong studio.</p></div></div>
      <div class="grid-2 cols-left">
        <div class="stack"><div class="card">
          <div class="drop" id="dnDrop"><span class="big-ico">${icon("upload")}</span><b>Kéo thả file âm thanh / video vào đây</b>
            <span class="small muted">hoặc bấm để chọn · chọn được nhiều file<br>WAV, MP3, FLAC, M4A, MP4, MOV…</span></div>
          <input type="file" id="dnFile" multiple accept="audio/*,video/*,.m4a,.aac,.wma,.mkv,.mts" hidden>
          <div id="dnPending" class="mt-s"></div>
          <div class="field mt"><label>Chất lượng mô hình <i class="info-i" tabindex="0" id="dnModelTip" data-tip="">${icon("info")}</i></label><div id="dnModel"></div></div>
          <div class="field"><label>Độ mạnh</label><div id="dnStrength"></div>
            <span class="hint">Chuẩn: lọc 1 lượt (khuyên dùng). Mạnh: lọc thêm 1 lượt cho tạp âm dày đặc (gấp đôi thời gian) — có thể làm mất tiếng nói nhỏ / ở xa.</span></div>
          <div class="field"><label style="display:flex;justify-content:space-between">Mức lọc <b id="dnLevelV"></b></label>
            <input type="range" id="dnLevel" min="0" max="100" step="5" style="width:100%;accent-color:var(--primary)">
            <span class="hint">100% = lọc tối đa. Giọng bị mỏng / méo thì giảm còn 70–85% để giữ chút không khí tự nhiên.</span></div>
          <div class="field">${switchRow("dnRestore", "Phục hồi giọng bằng AI (Sidon)", "Dựng lại phần giọng bị ồn che mất (hài âm, phụ âm) cho giọng đầy đặn, rõ chữ. Chạy GPU, có thể làm màu giọng hơi khác — vẫn giữ bản “chỉ lọc ồn” để nghe so sánh.", LS.get("dnRestore", true))}</div>
          <div class="field">${switchRow("dnStudio", "Hoàn thiện giọng studio", "Lọc tiếng ù điện / quạt, làm sạch khoảng lặng, bớt đục, tăng độ rõ chữ, bù thân giọng, nén nhẹ cho giọng đầy và đều, chuẩn −16 LUFS", LS.get("dnStudio", true))}</div>
          <div class="field">${switchRow("dnAuto", "Tự chọn bản tốt nhất", "Tạo vài phương án (chỉ lọc ồn, giữ chút tiếng gốc, phục hồi AI, giọng studio…) rồi chấm điểm chất lượng bằng DNSMOS (Microsoft) và tự chọn bản điểm cao nhất — không bao giờ ra bản tệ hơn", LS.get("dnAuto", true))}</div>
          <div class="field">${switchRow("dnVideo", "Xuất kèm video đã thay tiếng", "Với file video: tạo thêm 1 bản video giữ nguyên hình, thay bằng tiếng đã lọc (kéo thẳng vào CapCut)", LS.get("dnVideo", true))}</div>
          <button class="btn primary big mt" id="dnGo" disabled>${icon("denoise")} Lọc ồn</button>
          <div class="small muted mt" id="dnInfo"></div>
        </div></div>
        <div class="stack">
          <div class="row" id="dnHead" style="margin-bottom:8px"><b class="grow">Kết quả đã lọc <span class="muted" id="dnCount"></span></b>
            <button class="btn sm ghost hidden" id="dnClearAll">${icon("trash")} Xoá tất cả</button></div>
          <div id="dnList"></div>
        </div>
      </div>`;
    this.files = [];
    this.cards = new Map();
    const st = state.settings || {};
    const MODEL_HINT = { moss: "MossFormer2 (Alibaba): mô hình lọc ồn mạnh nhất, giữ giọng đầy đặn ngay cả khi ồn rất nặng. Chạy GPU, lần đầu tải mô hình. Dùng được cho mục đích thương mại (Apache-2.0).",
      max: "HarmoChrono FP32: nhẹ, chạy CPU (lọc được trong lúc tạo giọng). Hợp với ồn nhẹ – vừa; ồn nặng sẽ làm giọng mỏng. Giấy phép phi thương mại.",
      pro: "HarmoChrono INT8: nhanh hơn ~25%, kém hơn FP32 với tiếng người nói xung quanh.",
      base: "HarmoChrono Base: nhanh nhất, lọc nhẹ tay." };
    const setHint = (v) => { $("#dnModelTip").dataset.tip = MODEL_HINT[v] || ""; };
    this.model = segmented([["moss", "Mạnh nhất"], ["max", "Harmo FP32"], ["pro", "Harmo INT8"], ["base", "Nhanh"]], LS.get("dnModel3", "moss"),
      (v) => { LS.set("dnModel3", v); setHint(v); this.show(); });
    $("#dnModel").appendChild(this.model);
    setHint(this.model.value);
    this.strength = segmented([["1", "Chuẩn"], ["2", "Mạnh – lọc 2 lượt"]], LS.get("dnStrength", "1"), (v) => LS.set("dnStrength", v));
    $("#dnStrength").appendChild(this.strength);
    const lv = $("#dnLevel");
    lv.value = LS.get("dnLevel", 100);
    const showLv = () => { $("#dnLevelV").textContent = lv.value + "%"; };
    showLv();
    lv.oninput = () => { showLv(); LS.set("dnLevel", Number(lv.value)); };
    $("#dnRestore").onchange = (e) => { LS.set("dnRestore", e.target.checked); this.show(); };
    $("#dnStudio").onchange = (e) => LS.set("dnStudio", e.target.checked);
    $("#dnAuto").onchange = (e) => LS.set("dnAuto", e.target.checked);
    $("#dnVideo").onchange = (e) => LS.set("dnVideo", e.target.checked);
    const dz = $("#dnDrop");
    dz.onclick = () => $("#dnFile").click();
    $("#dnFile").onchange = (e) => { this.add([...e.target.files]); e.target.value = ""; };
    dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("over"); });
    dz.addEventListener("dragleave", () => dz.classList.remove("over"));
    dz.addEventListener("drop", (e) => { e.preventDefault(); dz.classList.remove("over"); this.add([...e.dataTransfer.files]); });
    $("#dnGo").onclick = () => this.run();
    $("#dnClearAll").onclick = () => this.clearAll();
    this.loadList();
  },
  async show() {
    try {
      const s = await api.get("/api/denoise/status");
      const m = this.model ? this.model.value : "moss";
      const need = [];
      if (m === "moss") {
        if (!s.moss) need.push("cài thư viện + tải mô hình MossFormer2 (vài trăm MB)");
      } else {
        const size = { max: 92, pro: 27, base: 16 }[m];
        if (!s.packages) need.push("cài thư viện (~15 MB)");
        if (!s.models[m]) need.push(`tải mô hình (~${size} MB)`);
      }
      if ($("#dnRestore")?.checked && s.sidon === false) need.push("tải mô hình phục hồi Sidon (~1 GB)");
      $("#dnInfo").innerHTML = need.length ? `${icon("info")} Lần đầu với lựa chọn này sẽ ${need.join(" và ")} — cần Internet, chỉ một lần.`
        : `${icon("check")} Mô hình đã sẵn sàng, chạy hoàn toàn trên máy (không cần Internet).`;
      hydrateIcons($("#dnInfo"));
    } catch { /* bo qua */ }
  },
  async loadList() {
    let list = [];
    try { list = await api.get("/api/denoise/list"); } catch { /* bo qua */ }
    const box = $("#dnList");
    box.innerHTML = "";
    this.cards.clear();
    // cu nhat truoc -> prepend -> moi nhat nam tren cung
    list.slice().reverse().forEach((r) => this.addCard(r));
    this.updateHead();
  },
  updateHead() {
    const n = $$(".dn-item", $("#dnList")).length;
    const done = [...this.cards.values()].length;
    $("#dnCount").textContent = n ? `(${n})` : "";
    $("#dnClearAll").classList.toggle("hidden", !done);
    if (!n) this.renderEmpty();
    else { const e = $(".empty", $("#dnList")); if (e) e.remove(); }
  },
  add(list) {
    const ok = list.filter((f) => f.size > 1000);
    if (ok.length < list.length) toast("Bỏ qua file trống hoặc hỏng", "err");
    for (const f of ok) if (!this.files.some((x) => x.name === f.name && x.size === f.size)) this.files.push(f);
    this.renderPending();
  },
  renderPending() {
    const box = $("#dnPending");
    box.innerHTML = this.files.map((f, i) => `<div class="row small" style="padding:4px 2px;gap:8px">${icon(/^video\//.test(f.type) || /\.(mp4|mov|mkv|m4v|avi|mts|webm)$/i.test(f.name) ? "play" : "wave")}
      <span class="grow" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(f.name)}">${esc(f.name)}</span>
      <span class="muted">${(f.size / 1048576).toFixed(1)} MB</span><button class="btn sm icon ghost" data-i="${i}" title="Bỏ file này">${icon("x")}</button></div>`).join("");
    hydrateIcons(box);
    $$("[data-i]", box).forEach((b) => (b.onclick = () => { this.files.splice(Number(b.dataset.i), 1); this.renderPending(); }));
    $("#dnGo").disabled = !this.files.length;
    $("#dnGo").innerHTML = `${icon("denoise")} Lọc ồn${this.files.length > 1 ? ` ${this.files.length} file` : ""}`;
    hydrateIcons($("#dnGo"));
  },
  renderEmpty() {
    if ($(".empty", $("#dnList"))) return;
    $("#dnList").innerHTML = `<div class="card empty"><span class="big-ico">${icon("denoise")}</span><b>Chưa có file nào</b>Thêm file âm thanh hoặc video ở bên trái rồi bấm “Lọc ồn”. Kết quả có nút nghe so sánh trước / sau.</div>`;
  },
  run() {
    const files = this.files.splice(0);
    this.renderPending();
    const opts = { model: this.model.value, strength: this.strength.value, level: $("#dnLevel").value,
      restore: $("#dnRestore").checked ? "1" : "0", studio: $("#dnStudio").checked ? "1" : "0", auto: $("#dnAuto").checked ? "1" : "0", video: $("#dnVideo").checked ? "1" : "0" };
    (async () => { for (const f of files) await this.one(f, opts); })();
  },
  label(r) {
    const m = { moss: "MossFormer2", max: "Harmo FP32", pro: "Harmo INT8", base: "Nhanh" }[r.model] || r.model || "";
    return [m, r.passes === 2 || r.strength === "2" ? "Mạnh" : "", r.level != null ? `mức ${Math.round(r.level)}%` : "",
      r.restore === true || r.restore === "1" ? "Phục hồi AI" : "", r.studio === true || r.studio === "1" ? "Studio" : "",
      r.auto === true || r.auto === "1" ? "Tự chọn" : ""].filter(Boolean).join(" · ");
  },
  newCard(name, sub) {
    const card = h(`<div class="card dn-item" style="margin-bottom:12px"><div class="card-title">${icon("denoise")} <span class="dn-name grow" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap"></span>
      <span class="sub dn-sub"></span><button class="btn sm icon ghost dn-del hidden" title="Xoá kết quả này">${icon("trash")}</button></div><div class="dn-body"></div></div>`);
    $(".dn-name", card).textContent = name;
    $(".dn-sub", card).textContent = sub ? "· " + sub : "";
    $("#dnList").prepend(card);
    hydrateIcons(card);
    return card;
  },
  addCard(r) {
    const card = this.newCard(r.name, this.label(r));
    this.showResult(card, r);
    return card;
  },
  async one(f, opts) {
    const card = this.newCard(f.name, this.label({ ...opts, level: Number(opts.level) }));
    this.updateHead();
    let job = null;
    const pv = new ProgressView($(".dn-body", card), { onCancel: () => cancelJob(job) });
    try {
      const fd = new FormData();
      fd.append("file", f);
      Object.entries(opts).forEach(([k, v]) => fd.append(k, v));
      $(".m", pv.el).textContent = `Đang gửi file (${(f.size / 1048576).toFixed(1)} MB)…`;
      const r = await api.upload("/api/denoise", fd);
      job = r.job;
      const j = await pollJob(job, (x) => { job = x; pv.update(x); });
      pv.remove();
      if (j.status !== "done") { card.remove(); this.updateHead(); toast(`Đã hủy lọc “${f.name}”`); return; }
      this.showResult(card, j.result);
      this.show();
    } catch (e) {
      pv.remove();
      $(".dn-body", card).innerHTML = `<div class="small" style="color:var(--err)">${icon("alert")} ${esc(e.message)}</div>`;
      const del = $(".dn-del", card); del.classList.remove("hidden"); del.title = "Bỏ thông báo lỗi này";
      del.onclick = () => { card.remove(); this.updateHead(); };
      hydrateIcons(card);
    }
  },
  showResult(card, r) {
    const body = $(".dn-body", card);
    const when = r.created ? new Date(r.created).toLocaleString("vi-VN", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" }) : "";
    body.innerHTML = `<div class="small muted" style="margin-bottom:8px">${r.duration ? esc(fmtSec(r.duration)) + " âm thanh" : ""}${r.elapsed ? " · lọc trong " + esc(fmtSec(r.elapsed)) : ""}${when ? " · " + esc(when) : ""}</div>
      ${r.orig ? `<div class="dn-ab"><div class="small" style="margin-bottom:4px"><b>Trước</b> <span class="muted">(bản gốc)</span></div><div class="pa"></div></div>` : ""}
      ${r.plain ? `<div class="dn-ab mt-s"><div class="small" style="margin-bottom:4px"><b>Chỉ lọc ồn</b> <span class="muted">(${r.model === "moss" ? "MossFormer2" : "HarmoChrono"})</span></div><div class="pc"></div></div>` : ""}
      <div class="dn-ab mt-s"><div class="small" style="margin-bottom:4px"><b>Sau</b> <span class="muted">(${r.chosen ? esc(r.chosen.label.charAt(0).toLowerCase() + r.chosen.label.slice(1)) : [r.plain ? "lọc ồn + phục hồi giọng AI" : "đã lọc ồn", r.studio ? "giọng studio" : ""].filter(Boolean).join(" + ")})</span></div><div class="pb"></div></div>
      <div class="row mt" style="flex-wrap:wrap;gap:8px">
        <button class="btn sm primary" data-a="wav">${icon("download")} Tải âm thanh (.wav)</button>
        ${r.video ? `<button class="btn sm primary" data-a="video">${icon("download")} Tải video đã thay tiếng</button>` : ""}
        ${r.plain ? `<button class="btn sm" data-a="plain">${icon("download")} Tải bản chỉ lọc ồn</button>` : ""}
        ${!r.restore && !r.plain ? `<button class="btn sm" data-a="restore" data-tip="Dựng lại phần giọng bị ồn che mất cho đầy đặn, rõ chữ — chạy tiếp từ bản vừa lọc, không phải lọc lại. Bản hiện tại được giữ để nghe so sánh.">${icon("sparkle")} Phục hồi giọng bằng AI</button>` : ""}
        <button class="btn sm" data-a="folder">${icon("folder")} Mở thư mục</button></div>
      ${r.is_video && !r.video ? `<div class="small muted mt-s">Không ghép lại được video (định dạng không hỗ trợ) — dùng file .wav và thay tiếng trong CapCut.</div>` : ""}`;
    if (r.orig) $(".pa", body).appendChild(new Player(fileUrl(r.orig), { duration: r.duration }).el);
    if (r.plain) $(".pc", body).appendChild(new Player(fileUrl(r.plain), { duration: r.duration }).el);
    $(".pb", body).appendChild(new Player(fileUrl(r.file), { duration: r.duration }).el);
    hydrateIcons(body);
    body.onclick = (e) => {
      const a = e.target.closest("[data-a]")?.dataset.a;
      if (a === "wav") download(fileUrl(r.file, true));
      if (a === "video") download(fileUrl(r.video, true));
      if (a === "plain") download(fileUrl(r.plain, true));
      if (a === "restore") this.restore(r, card);
      if (a === "folder") openFolder(r.video || r.file);
    };
    this.cards.set(r.file, card);
    const del = $(".dn-del", card);
    del.classList.remove("hidden");
    del.onclick = () => this.remove(r, card);
    this.updateHead();
  },
  async restore(r, card) {
    const body = $(".dn-body", card);
    this.stopAudio(card);
    const keep = body.innerHTML;
    body.innerHTML = "";
    let job = null;
    const pv = new ProgressView(body, { onCancel: () => cancelJob(job) });
    try {
      const res = await api.post("/api/denoise/restore", { file: r.file });
      job = res.job;
      const j = await pollJob(job, (x) => { job = x; pv.update(x); });
      pv.remove();
      if (j.status !== "done") { body.innerHTML = keep; this.showResult(card, r); toast("Đã hủy phục hồi"); return; }
      const nr = { ...r, ...j.result };
      $(".dn-sub", card).textContent = "· " + this.label(nr);
      this.showResult(card, nr);
      toast("Đã phục hồi giọng xong");
    } catch (e) {
      pv.remove();
      this.showResult(card, r);
      toast(e.message, "err");
    }
  },
  stopAudio(card) { $$(".player", card).forEach((p) => p._player?.audio?.pause()); },
  async remove(r, card) {
    const extra = r.video ? " và video đã thay tiếng" : "";
    if (!(await confirmDialog("Xoá kết quả lọc ồn?", `Xoá file đã lọc của “${r.name}”${extra}. File gốc của bạn không bị ảnh hưởng.`, "Xoá", true))) return;
    try {
      this.stopAudio(card);
      await api.post("/api/denoise/delete", { file: r.file });
      card.remove();
      this.cards.delete(r.file);
      this.updateHead();
      toast("Đã xoá");
    } catch (e) { toast(e.message, "err"); }
  },
  async clearAll() {
    const files = [...this.cards.keys()];
    if (!files.length) return;
    if (!(await confirmDialog("Xoá tất cả kết quả lọc ồn?", `Xoá ${files.length} file đã lọc (kèm video đã thay tiếng nếu có). File gốc của bạn không bị ảnh hưởng.`, "Xoá tất cả", true))) return;
    try {
      this.cards.forEach((c) => this.stopAudio(c));
      const r = await api.post("/api/denoise/delete", { files });
      this.cards.forEach((c) => c.remove());
      this.cards.clear();
      this.updateHead();
      toast(`Đã xoá ${files.length} kết quả`);
    } catch (e) { toast(e.message, "err"); this.loadList(); }
  },
};

/* =====================================================================
   HANG LOAT
   ===================================================================== */
pages.batch = {
  // Moi "dot" (the) = 1 danh sach + thiet lap + tien trinh + ket qua rieng, chay doc lap trong Hang doi
  get rows() { return this.tab().rows; },
  set rows(v) { this.tab().rows = v; },
  get job() { return this.tab().job || null; },
  set job(v) { this.tab().job = v; },
  get lastResult() { return this.tab().lastResult || null; },
  set lastResult(v) { this.tab().lastResult = v; },
  tab(id) { const k = id || this.cur; return this.tabs.find((t) => t.id === k) || this.tabs[0]; },
  newTab(rows = [], opts = null) {
    let n = 1;
    while (this.tabs.some((t) => t.id === "t" + n)) n++;
    const t = { id: "t" + n, rows, opts, job: null, lastResult: null };
    this.tabs.push(t);
    return t;
  },
  tabLabel(t) {
    const o = t.id === this.cur && $("#baTitle") ? { title: $("#baTitle").value } : (t.opts || {});
    return (o.title || "").trim() || `Đợt ${this.tabs.indexOf(t) + 1}`;
  },
  renderTabs() {
    const box = $("#baTabs");
    if (!box) return;
    box.innerHTML = this.tabs.map((t) => {
      const j = t.job, st = j ? j.status : "";
      const dot = st === "running" ? `<span class="spin" style="width:10px;height:10px"></span>`
        : st === "paused" ? `<span class="tdot warn" title="Tạm dừng"></span>`
        : st === "queued" ? `<span class="tdot" title="Đang chờ trong Hàng đợi${j.pos ? " (vị trí " + j.pos + ")" : ""}"></span>`
        : t.lastResult ? `<span class="tdot ok" title="Đã xong"></span>` : "";
      const n = t.rows.filter((r) => r.text.trim()).length;
      return `<button class="ba-tab ${t.id === this.cur ? "on" : ""}" data-tab="${t.id}" title="${esc(this.tabLabel(t))}">${dot}<span class="nm">${esc(this.tabLabel(t))}</span><small>${n}</small>
        ${this.tabs.length > 1 ? `<span class="x" data-close="${t.id}" title="Đóng đợt này">${icon("x")}</span>` : ""}</button>`;
    }).join("") + `<button class="ba-tab add" data-add="1" title="Tạo một đợt mới độc lập (danh sách, thiết lập riêng). Có thể chạy trong khi đợt khác đang chạy">${icon("plus")} Đợt mới</button>`;
    hydrateIcons(box);
  },
  snapshotTab() {
    const t = this.tab();
    if (!t || !$("#baTitle")) return;
    t.opts = Object.assign(this.batchOptions(), { srt: $("#baSrt").checked, merge: $("#baMerge").checked });
  },
  resetOptions() {
    $("#baTitle").value = "";
    if ($("#baMaster")) $("#baMaster").value = "none";
    if ($("#baTarget")) { $("#baTarget").value = "0"; $("#baTargetN") && $("#baTargetN").classList.add("hidden"); }
    if ($("#baMusic")) { $("#baMusic").value = ""; $("#baMusicRow") && $("#baMusicRow").classList.add("hidden"); }
  },
  switchTab(id) {
    if (id === this.cur) return;
    this.snapshotTab();
    this.cur = id;
    this.selected = new Set();
    this.emoSnap = null;
    this.resetOptions();
    const t = this.tab();
    if (t.opts) this.applyOptions(t.opts);
    $$("#baProgress > [data-tab], #baResult > [data-tab]").forEach((x) => x.classList.toggle("hidden", x.dataset.tab !== this.cur));
    this.render(); this.syncRun(); this.renderTabs(); this.save();
  },
  async closeTab(id) {
    const t = this.tab(id);
    if (t.job && ["running", "queued", "paused"].includes(t.job.status)) return toast("Đợt này đang chạy hoặc đang chờ — hãy dừng nó trước khi đóng", "err", 6000);
    if (t.rows.some((r) => r.text.trim()) && !(await confirmDialog("Đóng đợt này?", `Đóng “${this.tabLabel(t)}” và bỏ danh sách của nó. File đã tạo vẫn còn trong Lịch sử.`, "Đóng", true))) return;
    const i = this.tabs.indexOf(t);
    this.tabs.splice(i, 1);
    $$(`#baProgress > [data-tab="${id}"], #baResult > [data-tab="${id}"]`).forEach((x) => x.remove());
    if (this.cur === id) { this.cur = null; this.switchTab(this.tabs[Math.max(0, i - 1)].id); }
    this.renderTabs(); this.save();
  },
  box(kind, t = this.tab()) {
    const root = $(kind === "prog" ? "#baProgress" : "#baResult");
    let b = $(`:scope > [data-tab="${t.id}"]`, root);
    if (!b) { b = h(`<div data-tab="${t.id}"></div>`); root.appendChild(b); }
    b.classList.toggle("hidden", t.id !== this.cur);
    return b;
  },
  syncRun() {
    const t = this.tab(), j = t.job, active = j && ["running", "queued", "paused"].includes(j.status);
    $("#baStop").classList.toggle("hidden", !active);
    $("#baStop").disabled = false;
    $("#baGo").innerHTML = active ? `${icon(j.status === "queued" ? "clock" : "layers")} ${j.status === "queued" ? "Đang chờ trong Hàng đợi" : "Đang chạy…"}` : `${icon("layers")} Chạy hàng loạt`;
    $("#baGo").disabled = !!active;
    const other = this.tabs.some((x) => x !== t && x.job && ["running", "paused"].includes(x.job.status));
    $("#baGoHint").textContent = !active && other ? "Đang có đợt khác chạy — đợt này sẽ được xếp vào Hàng đợi (chỉnh thứ tự ưu tiên ở mục Hàng đợi)." : "";
    this.summary();
  },
  init(root) {
    const st = state.settings;
    this.tabs = LS.get("baTabs", null);
    if (!Array.isArray(this.tabs) || !this.tabs.length) {
      this.tabs = [];
      const ses = LS.get("batchSessions", null);   // du lieu cua ban thu nghiem truoc (nhieu dot)
      if (ses && Array.isArray(ses.list) && ses.list.length) {
        ses.list.forEach((x) => { const t = this.newTab(Array.isArray(x.rows) ? x.rows : [], x.opts || null); t.lastResult = x.lastResult || null; if (x.id === ses.cur) LS.set("baTab", t.id); });
      } else {
        const old = LS.get("batchRows", []);
        this.newTab(Array.isArray(old) ? old : []);
      }
    }
    this.tabs.forEach((t) => {
      t.rows = Array.isArray(t.rows) ? t.rows : [];
      t.rows.forEach((r) => { if (r.status === "running" || r.status === "queued") r.status = ""; });
      t.job = null;
    });
    this.cur = LS.get("baTab", this.tabs[0].id);
    if (!this.tabs.some((t) => t.id === this.cur)) this.cur = this.tabs[0].id;
    // id dong duy nhat tren moi dot (de cap nhat dung dong khi nhieu dot cung chay)
    const seen = new Set();
    let mx = 0;
    this.tabs.forEach((t) => t.rows.forEach((r) => { mx = Math.max(mx, r.id || 0); }));
    this.nextId = mx + 1;
    this.tabs.forEach((t) => t.rows.forEach((r) => { if (!r.id || seen.has(r.id)) r.id = this.nextId++; seen.add(r.id); }));
    this.selected = new Set();
    root.innerHTML = `
      <div class="page-head"><div><h1>Tạo hàng loạt</h1><p>Thêm nhiều đoạn nội dung, mỗi đoạn chọn một giọng riêng, rồi chạy một lần. Mỗi giọng chỉ nạp một lần cho cả đợt.</p></div></div>
      <div id="baResume"></div>
      <div class="ba-tabs" id="baTabs"></div>
      <div class="toolbar">
        <button class="btn" id="baAdd">${icon("plus")} Thêm dòng</button>
        <button class="btn" id="baPaste">${icon("copy")} Dán nhiều đoạn</button>
        <button class="btn" id="baDialog">${icon("users")} Kịch bản hội thoại</button>
        <button class="btn" id="baImport" title="Nhập .txt/.docx/.csv/.srt, hoặc file danh sách đã xuất từ BAMBOO Voice">${icon("import")} Nhập từ file</button>
        <button class="btn" id="baOpenRun" title="Mở lại kết quả của một đợt đã chạy (nghe, tải, sửa từng câu, tạo lại) vào một thẻ">${icon("folder")} Mở đợt đã chạy</button>
        <button class="btn" id="baExport" title="Lưu cả danh sách (nội dung, giọng, nhân vật, thiết lập) ra file .txt để mở lại trên máy khác">${icon("export")} Xuất danh sách .txt</button>
        <input type="file" id="baFile" accept=".txt,.docx,.csv,.tsv,.srt,.xlsx" hidden>
        <span class="grow"></span>
        <div class="ba-setall">
          <span class="small muted" id="baSelInfo">Đặt giọng cho tất cả:</span>
          <select class="input sm" id="baVoiceAll"></select>
          <button class="btn" id="baApply">Áp dụng</button>
          <button class="btn ghost danger icon" id="baClear" title="Xóa toàn bộ danh sách">${icon("trash")}</button>
        </div>
      </div>
      <div class="bwrap"><table class="btable"><thead><tr>
        <th class="chk"><input type="checkbox" id="baChkAll"></th><th class="num">#</th><th class="txtcol">Nội dung cần đọc</th>
        <th style="width:190px">Giọng</th><th style="width:76px">Tốc độ</th><th style="width:150px">Tên file</th><th class="st">Kết quả</th><th class="act"></th>
      </tr></thead><tbody id="baBody"></tbody></table>
      <div id="baEmpty"></div></div>
      <div class="card mt ba-emo hidden" id="baEmo">
        <div class="row ba-emo-head">${icon("smile")}<div class="grow"><b>Cảm xúc theo giọng</b>
          <div class="small muted">Chọn thể loại cho từng giọng, AI sẽ đọc từng đoạn và tự gắn thẻ cảm xúc, tiếng cười, khoảng ngừng, nhấn mạnh hợp với thể loại đó.</div></div>
          <i class="info-i" tabindex="0" data-tip="Mỗi giọng một 'nhãn' thể loại (VD: giọng Trúc = Bán hàng, giọng Linh = Tâm sự). Bấm 'AI gắn cảm xúc' để chèn thẻ vào nội dung các dòng (nếu đang chọn dòng thì chỉ các dòng đó). Thẻ hiện ngay trong ô nội dung, bạn sửa tay thoải mái. Thẻ cũ trong dòng sẽ được thay bằng kết quả mới. Quy tắc chèn chỉnh ở trang Đọc văn bản → Quy tắc. Chỉ có tác dụng với giọng đọc bằng Drama-3.">${icon("info")}</i></div>
        <div class="ba-emo-list"></div>
        <div class="small ba-emo-warn hidden"></div>
        <div class="row mt-s ba-emo-foot">
          <button class="btn primary-soft" data-e="tag">${icon("sparkles")} AI gắn cảm xúc</button>
          <button class="btn ghost" data-e="strip" title="Xóa hết thẻ cảm xúc trong nội dung">${icon("x")} Gỡ thẻ</button>
          <button class="btn ghost hidden" data-e="undo">${icon("undo")} Hoàn tác</button>
          <span class="grow"></span>
          ${switchRow("baEmoAuto", "Tự gắn khi bấm Chạy (dòng chưa có thẻ)", "", LS.get("baEmoAuto", true))}
        </div>
      </div>
      <div class="card mt">
        <div class="opts">
          <div class="field"><label>Tên đợt</label><input class="input" id="baTitle" placeholder="VD: Video tuần 49"></div>
          <div class="field"><label>Ngôn ngữ</label><select class="input" id="baLang">${languageOptions(st.language)}</select></div>
          <div class="field"><label style="display:flex;align-items:center;gap:6px">Độ biến hoá <i class="info-i" tabindex="0" data-tip="Thấp: đọc ổn định, ít bất ngờ. Cao: cảm xúc phóng khoáng hơn nhưng dễ lệch giọng. Khuyên dùng 0,5.">${icon("info")}</i></label>
            <div class="range"><input type="range" id="baTemp" min="0.2" max="0.9" step="0.05" value="${LS.get("emTemp", 0.5)}"><span class="val" id="baTempV"></span></div></div>
          <div class="field"><label>Chất giọng</label><div id="baTone"></div></div>
          <div class="field"><label>Khoảng nghỉ giữa các câu</label>
            <div class="row" style="gap:6px;flex-wrap:nowrap"><input class="input" style="width:120px" type="number" id="baSentPause" min="0" max="3000" step="50" value="${LS.get("baSentPause", LS.get("docPause", 600))}"><span class="small muted">ms</span></div>
            <span class="hint">Khoảng lặng thật giữa 2 câu trong mỗi đoạn (300 = nhanh gọn, 600 = tự nhiên, 900 = chậm rãi)</span></div>
        </div>
        <div class="grid-3 mt">${outputOptsHtml("ba", (() => { const o = LS.get("baOut", {}); return { target_sec: o.target_sec, master: o.master, music: o.music && o.music.file, under_db: o.music && o.music.under_db }; })())}</div>
        <div class="row mt" style="gap:22px">
          ${switchRow("baMerge", "Ghép tất cả thành 1 file", "", LS.get("baMerge", false))}
          <div class="row" id="baMergeOpts"><span class="small">Nghỉ giữa các đoạn</span><input class="input sm" type="number" id="baPause" min="0" max="5000" step="100" style="width:80px"><span class="small muted">ms</span></div>
          ${switchRow("baSrt", "Xuất phụ đề .srt", "", LS.get("baSrt", true))}
          ${switchRow("baNorm", "Đọc số kiểu tiếng Việt", "", st.normalize)}
          ${switchRow("baSpk", "Ghi tên nhân vật trong phụ đề", "", LS.get("baSpk", true))}
        </div>
        <div class="small muted" id="baMergeHint" style="margin-top:8px">ⓘ Bật “Ghép tất cả thành 1 file” để dùng: Nghỉ giữa các đoạn, Xuất phụ đề .srt, Ghi tên nhân vật trong phụ đề.</div>
        <div class="row mt" style="border-top:1px solid var(--border);padding-top:14px">
          <div class="bsum grow" id="baSum"></div>
          <button class="btn ghost hidden" id="baRetry">${icon("refresh")} Chạy lại các đoạn lỗi</button>
          <button class="btn danger hidden" id="baStop">${icon("stop")} Dừng</button>
          <button class="btn primary" id="baGo" style="height:42px;padding:0 22px">${icon("layers")} Chạy hàng loạt</button>
        </div>
        <div class="small muted" id="baGoHint" style="text-align:right;margin-top:6px"></div>
      </div>
      <div id="baProgress" class="mt"></div>
      <div id="baResult" class="mt"></div>`;
    const btp = $("#baTemp");
    const showBT = () => { $("#baTempV").textContent = Number(btp.value).toFixed(2).replace(".", ","); };
    btp.oninput = () => { showBT(); LS.set("emTemp", btp.value); };
    showBT();
    this.tone = segmented([["natural", "Tự nhiên"], ["warm", "Ấm"], ["bright", "Sáng"]], st.tone || "natural");
    $("#baTone").appendChild(this.tone);
    $("#baSpk").onchange = (e) => LS.set("baSpk", e.target.checked);
    $("#baDialog").onclick = () => this.dialogDialog();
    bindOutputOpts("ba", "baOut");
    loadMusic().then(() => { const sel = $("#baMusic"); if (sel) { const v = (LS.get("baOut", {}).music || {}).file || ""; sel.innerHTML = musicOptions(v); $("#baMusicRow").classList.toggle("hidden", !sel.value); } });
    $("#baSentPause").addEventListener("change", (e) => LS.set("baSentPause", Math.max(0, Math.min(3000, Number(e.target.value) || 0))));
    $("#baPause").value = st.pause_ms;
    $("#baAdd").onclick = () => { this.addRows([{ text: "" }]); const tas = $$("#baBody textarea"); tas[tas.length - 1]?.focus(); };
    $("#baPaste").onclick = () => this.pasteDialog();
    $("#baImport").onclick = () => $("#baFile").click();
    $("#baExport").onclick = () => this.exportList();
    $("#baOpenRun").onclick = () => this.openRunDialog();
    $("#baFile").onchange = (e) => { const f = e.target.files[0]; e.target.value = ""; f && this.importFile(f); };
    $("#baApply").onclick = () => this.applyVoice();
    $("#baClear").onclick = async () => {
      if (!this.rows.length) return;
      if (await confirmDialog("Xóa danh sách", `Xóa toàn bộ ${this.rows.length} dòng trong danh sách? (File đã tạo vẫn còn trong Lịch sử)`, "Xóa", true)) {
        this.rows = []; this.selected.clear(); this.render(); this.save(); this.box("res").innerHTML = ""; this.lastResult = null;
      }
    };
    $("#baChkAll").onchange = (e) => { this.selected = new Set(e.target.checked ? this.rows.map((r) => r.id) : []); this.render(); };
    $("#baMerge").onchange = (e) => { LS.set("baMerge", e.target.checked); this.syncMerge(); };
    $("#baSrt").onchange = (e) => { LS.set("baSrt", e.target.checked); this.syncMerge(); };
    $("#baGo").onclick = () => this.run();
    $("#baEmoAuto").onchange = (e) => LS.set("baEmoAuto", e.target.checked);
    $("#baEmo").addEventListener("click", (e) => {
      const b = e.target.closest("[data-e]"); if (!b) return;
      if (b.dataset.e === "tag") this.emoTag();
      if (b.dataset.e === "strip") this.emoStrip();
      if (b.dataset.e === "undo") this.emoUndo();
    });
    $("#baEmo").addEventListener("change", (e) => {
      const row = e.target.closest("[data-v]"); if (!row) return;
      const m = LS.get("baEmo", {}), v = row.dataset.v;
      m[v] = { style: $("select", row).value, extras: $("input[type=checkbox]", row).checked };
      LS.set("baEmo", m);
      this.renderEmo();
      $$("#baBody tr[data-id]").forEach((tr) => { const r = this.rows.find((x) => x.id === +tr.dataset.id); if (r && r.voice === v) this.renderEmoLbl(r, tr); });
    });
    $("#baStop").onclick = async () => {
      const t = this.tab();
      if (!(await cancelJob(t.job))) return;
      $("#baStop").disabled = true;
    };
    $("#baRetry").onclick = () => this.run(true);
    bus.on("voices", () => this.refreshVoiceSelects());
    bus.on("renamed", ({ old, name }) => { this.tabs.forEach((t) => t.rows.forEach((r) => { if (r.voice === old) r.voice = name; })); this.save(); this.render(); });
    $("#baTabs").addEventListener("click", (e) => {
      const c = e.target.closest("[data-close]");
      if (c) { e.stopPropagation(); this.closeTab(c.dataset.close); return; }
      if (e.target.closest("[data-add]")) {
        this.snapshotTab();
        const t = this.newTab([], { sentence_pause_ms: Number($("#baSentPause").value) || 600, temperature: parseFloat($("#baTemp").value) });
        this.switchTab(t.id);
        toast("Đã tạo đợt mới — thêm nội dung rồi bấm Chạy. Đợt này chạy độc lập với các đợt khác.");
        return;
      }
      const b = e.target.closest("[data-tab]");
      if (b) this.switchTab(b.dataset.tab);
    });
    $("#baTitle").addEventListener("input", debounce(() => { this.renderTabs(); this.snapshotTab(); this.save(); }, 300));
    const t0 = this.tab();
    if (t0.opts) this.applyOptions(t0.opts);
    this.syncMerge();
    this.render();
    this.renderTabs();
    this.syncRun();
    this.reattach();
  },
  async openRunDialog() {
    let list = [];
    try { list = await api.get("/api/batch/recent"); } catch (e) { return toast(e.message, "err"); }
    if (!list.length) return toast("Chưa có đợt nào đã chạy");
    const stTxt = { done: ["ok", "Xong"], running: ["warn", "Chưa xong"], stopped: ["warn", "Đã dừng"] };
    const body = h(`<div class="ba-runs">${list.map((b, i) => {
      const st = b.ok >= b.count ? stTxt.done : (stTxt[b.state] || ["warn", "Chưa xong"]);
      return `<button class="ba-run" data-i="${i}"><div class="grow" style="min-width:0"><b class="ell">${esc(b.title)}</b>
        <div class="small muted ell">${esc(fmtWhen(b.time))} · ${esc((b.voices || []).join(", "))}</div></div>
        <span class="badge ${st[0]}">${st[1]} ${b.ok}/${b.count}</span></button>`;
    }).join("")}</div>`);
    const pick = await modal({
      title: "Mở đợt đã chạy", body, wide: true,
      foot: `<span class="small muted grow">Kết quả được mở vào một thẻ mới: nghe, tải, sửa từng câu, tạo lại như vừa chạy xong.</span><button class="btn" data-v="0">Đóng</button>`,
      onMount: (bg, close) => {
        $$(".ba-run", bg).forEach((b) => { b.onclick = () => close(list[Number(b.dataset.i)]); });
        $("[data-v='0']", bg).onclick = () => close(null);
      },
    });
    if (pick) this.openRun(pick.folder);
  },
  async openRun(folder) {
    let m;
    try { m = await api.get(`/api/batch/${encodeURIComponent(folder)}/info`); } catch (e) { return toast(e.message, "err"); }
    const open = this.tabs.find((t) => t.rows.length && t.rows.every((r) => r.folder === folder));
    if (open) { this.switchTab(open.id); return toast("Đợt này đang mở ở thẻ hiện tại"); }
    const rows = (m.items || []).map((it, k) => ({
      id: this.nextId++, text: it.text || "", voice: it.voice || AUTO, speed: it.speed || 1, name: it.name || "", speaker: it.speaker || "",
      status: it.status === "done" && it.file ? "done" : it.status === "error" ? "error" : "", error: it.error || null,
      file: it.file || null, duration: it.duration, project: it.project || null, flagged: it.flagged || 0,
      auto_fixed: it.auto_fixed || 0, final_music: it.final_music || null, folder, bIndex: k,
    }));
    const o = m.options || {};
    const opts = Object.assign({}, o, o.proj || {}, { title: m.title || "" });
    this.snapshotTab();
    const cur = this.tab();
    const t = !cur.rows.some((r) => r.text.trim()) && !(cur.job && ["running", "queued", "paused"].includes(cur.job.status)) ? cur : this.newTab([], null);
    t.rows = rows; t.opts = opts;
    const ok = rows.filter((r) => r.status === "done").length;
    t.lastResult = ok ? { folder, ok, failed: rows.filter((r) => r.status === "error").length, merged: m.merged || null, srt: m.srt || null,
      merged_music: m.merged_music || null, duration: m.duration || rows.reduce((x, r) => x + (r.duration || 0), 0), elapsed: m.elapsed || 0 } : null;
    if (t === cur) {
      this.selected = new Set(); this.emoSnap = null;
      this.resetOptions(); this.applyOptions(opts);
      this.render(); this.syncRun(); this.renderTabs(); this.save();
    } else this.switchTab(t.id);
    if (t.lastResult) this.showResult(t.lastResult, true, t);
    toast(`Đã mở “${m.title || folder}”: ${ok}/${rows.length} đoạn có kết quả`, "ok", 5000);
  },
  async reattach() {
    // Mo lai trang khi cac dot van dang chay -> tiep tuc theo doi
    for (const t of this.tabs) {
      if (!t.jobId) continue;
      let j;
      try { j = await api.get(`/api/jobs/${t.jobId}`); j = j.job || j; } catch { t.jobId = null; continue; }
      if (!j || !["running", "queued", "paused"].includes(j.status)) { t.jobId = null; continue; }
      const rows = (t.runIds || []).map((id) => t.rows.find((r) => r.id === id)).filter(Boolean);
      this.track(t, j, rows);
    }
  },
  syncMerge() {
    const on = $("#baMerge").checked;
    const srtOn = on && $("#baSrt").checked;
    const lock = (el, enabled, tip) => {
      el.classList.toggle("is-locked", !enabled);
      el.title = enabled ? "" : tip;
      $$("input,select,button", el).forEach((x) => { x.disabled = !enabled; });
    };
    const tipMerge = "Chỉ dùng khi bật “Ghép tất cả thành 1 file”";
    lock($("#baMergeOpts"), on, tipMerge);
    lock($("#baSrt").closest(".switch"), on, tipMerge);
    lock($("#baSpk").closest(".switch"), srtOn, on ? "Chỉ dùng khi bật “Xuất phụ đề .srt”" : tipMerge);
    $("#baMergeHint").classList.toggle("hidden", on);
  },
  show() { this.refreshVoiceSelects(); this.checkUnfinished(); },
  async checkUnfinished() {
    let list = [];
    try { list = await api.get("/api/batch/unfinished"); } catch { return; }
    const box = $("#baResume");
    if (!box) return;
    box.innerHTML = list.map((u) => `<div class="banner resume" data-f="${esc(u.folder || "")}" data-p="${esc(u.pending || "")}">${icon("alert")}
        <span class="grow"><b>Đợt “${esc(u.title || "")}” chưa chạy xong</b> (máy tắt / mất điện / ứng dụng bị đóng) — ${u.pending ? `đang chờ chạy, ${u.count} đoạn` : `đã xong ${u.done}/${u.count} đoạn`}.</span>
        <button class="btn sm primary" data-r="go">${icon("play")} Chạy tiếp</button><button class="btn sm ghost" data-r="no">Bỏ qua</button></div>`).join("");
    hydrateIcons(box);
    box.onclick = async (e) => {
      const b = e.target.closest("[data-r]"); if (!b) return;
      const el = b.closest(".resume");
      const body = el.dataset.p ? { pending: el.dataset.p } : { folder: el.dataset.f };
      try {
        if (b.dataset.r === "go") {
          await api.post("/api/batch/resume", body);
          toast("Đã xếp đợt này vào hàng đợi — chạy tiếp các đoạn còn lại. Theo dõi ở mục Hàng đợi.", "ok", 6000);
        } else await api.post("/api/batch/dismiss", body);
      } catch (er) { toast(er.message, "err"); }
      el.remove();
    };
  },
  save: debounce(function () {
    const B = pages.batch;
    const pick = ({ id, text, voice, speed, name, status, file, duration, error, folder, bIndex, check, project, flagged, auto_fixed, speaker, open, final_music }) => ({ id, text, voice, speed, name, status, file, duration, error, folder, bIndex, check, project, flagged, auto_fixed, speaker, open, final_music });
    if ($("#baTitle")) B.snapshotTab();
    LS.set("baTabs", B.tabs.map((t) => ({ id: t.id, rows: t.rows.map(pick), opts: t.opts, lastResult: t.lastResult, jobId: t.job && ["running", "queued", "paused"].includes(t.job.status) ? t.job.id : null, runIds: t.runIds })));
    LS.set("baTab", B.cur);
    B.renderTabs();
  }, 300),
  defaultVoice() { return LS.get("baDefaultVoice", pages.doc.picker ? pages.doc.picker.value : AUTO); },
  addRows(items, voice) {
    for (const it of items) {
      let v = it.voice === AUTO ? AUTO : it.voice ? (state.voices.find((x) => x.name.toLowerCase() === String(it.voice).toLowerCase())?.name || null) : null;
      this.rows.push({ id: this.nextId++, text: it.text || "", voice: v || voice || this.defaultVoice(), speed: it.speed || 1, name: it.name || "", status: "", speaker: it.speaker || "" });
    }
    this.render(); this.save();
  },
  refreshVoiceSelects() {
    const all = $("#baVoiceAll");
    if (!all) return;
    const cur = all.value || this.defaultVoice();
    all.innerHTML = voiceOptions(cur);
    $$("#baBody tr[data-id]").forEach((tr) => {
      const r = this.rows.find((x) => x.id === +tr.dataset.id);
      if (r) $("select", tr).innerHTML = voiceOptions(r.voice) + (r.voice !== AUTO && !findVoice(r.voice) ? `<option selected value="${esc(r.voice)}">⚠ ${esc(r.voice)} (không còn)</option>` : "");
    });
    this.summary();
  },
  rowHtml(r, i) {
    const missing = r.voice !== AUTO && !findVoice(r.voice);
    return `<tr data-id="${r.id}" class="${this.selected.has(r.id) ? "sel" : ""}">
      <td class="chk"><input type="checkbox" ${this.selected.has(r.id) ? "checked" : ""}></td>
      <td class="num">${i + 1}</td>
      <td>${r.speaker ? `<div class="spk">${icon("users")} ${esc(r.speaker)}</div>` : ""}<textarea class="input" data-f="text" rows="1" placeholder="Nhập nội dung…">${esc(r.text)}</textarea></td>
      <td><select class="input" data-f="voice">${voiceOptions(r.voice)}${missing ? `<option selected value="${esc(r.voice)}">⚠ ${esc(r.voice)} (không còn)</option>` : ""}</select><div class="emo-lbl"></div></td>
      <td><input class="input sm" data-f="speed" type="number" min="0.5" max="1.6" step="0.05" value="${r.speed || 1}"></td>
      <td><input class="input sm" data-f="name" placeholder="Tự động" value="${esc(r.name || "")}"></td>
      <td class="st"></td>
      <td class="act"><button class="btn sm icon ghost" data-a="dup" title="Nhân đôi dòng">${icon("dup")}</button><button class="btn sm icon ghost" data-a="del" title="Xóa dòng">${icon("x")}</button></td></tr>`;
  },
  render() {
    const body = $("#baBody");
    body.innerHTML = this.rows.map((r, i) => this.rowHtml(r, i)).join("");
    hydrateIcons(body);
    $$("tr", body).forEach((tr) => {
      const r = this.rows.find((x) => x.id === +tr.dataset.id);
      this.renderStatus(r, tr);
      this.renderEmoLbl(r, tr);
      autoGrow($("textarea", tr));
      tr.addEventListener("input", (e) => {
        const f = e.target.dataset.f;
        if (!f) return;
        r[f] = f === "speed" ? parseFloat(e.target.value) || 1 : e.target.value;
        if (f === "text") growOnly(e.target);
        if (r.status === "done" && r.file && !r.edited && f !== "name") { r.edited = true; this.renderStatus(r, tr); }
        this.save(); this.summary();
      });
      tr.addEventListener("change", (e) => {
        if (e.target.type === "checkbox") {
          e.target.checked ? this.selected.add(r.id) : this.selected.delete(r.id);
          tr.classList.toggle("sel", e.target.checked);
          this.selInfo();
        }
        if (e.target.dataset.f === "voice") { LS.set("baDefaultVoice", e.target.value); this.save(); this.renderEmoLbl(r, tr); this.renderEmo(); }
      });
      tr.addEventListener("click", (e) => {
        const a = e.target.closest("[data-a]")?.dataset.a;
        if (a === "del") { this.rows = this.rows.filter((x) => x !== r); this.selected.delete(r.id); this.render(); this.save(); }
        if (a === "dup") { const idx = this.rows.indexOf(r); this.rows.splice(idx + 1, 0, Object.assign({}, r, { id: this.nextId++, status: "", file: null })); this.render(); this.save(); }
      });
    });
    $("#baEmpty").innerHTML = this.rows.length ? "" : `<div class="empty"><span class="big-ico">${icon("layers")}</span><b>Danh sách trống</b>
      Bấm “Thêm dòng”, “Dán nhiều đoạn” hoặc “Nhập từ file” (.txt, .docx, .xlsx, .csv, .srt) để bắt đầu.</div>`;
    $("#baChkAll").checked = this.rows.length > 0 && this.selected.size === this.rows.length;
    this.selInfo();
    this.summary();
    this.renderEmo();
  },
  /* ---- cam xuc theo giong ---- */
  emoOf(voice) {
    const m = LS.get("baEmo", {})[voice];
    return { style: "", extras: true, ...(m || {}) };
  },
  emoVoices() {
    const seen = new Map();
    this.rows.forEach((r) => { if (r.text.trim()) seen.set(r.voice, (seen.get(r.voice) || 0) + 1); });
    return seen;
  },
  renderEmoLbl(r, tr) {
    const el = tr && $(".emo-lbl", tr);
    if (!el) return;
    const e = this.emoOf(r.voice), nm = styleName(e.style);
    const has = TAG_RE.test(r.text);
    el.innerHTML = !usesOmni(r.voice) && (nm || has)
      ? `${icon("smile")} ${nm ? esc(nm) : "Có thẻ cảm xúc"}${nm && !has ? ` <span class="muted">· chưa gắn</span>` : ""}` : "";
  },
  renderEmo() {
    const box = $("#baEmo");
    if (!box) return;
    const vs = this.emoVoices();
    box.classList.toggle("hidden", !vs.size);
    if (!vs.size) return;
    const list = $(".ba-emo-list", box);
    list.innerHTML = [...vs.entries()].map(([v, n]) => {
      const omni = usesOmni(v), e = this.emoOf(v);
      const nm = v === AUTO ? "Giọng tự động" : v;
      return `<div class="ba-emo-row ${omni ? "off" : ""}" data-v="${esc(v)}">
        <span class="ba-emo-v"><b>${esc(nm)}</b><small class="muted">${n} dòng</small></span>
        <select class="input sm" ${omni ? "disabled" : ""}>${styleOptions(omni ? "" : e.style, "Không gắn cảm xúc")}</select>
        <label class="em-chk small"><input type="checkbox" ${e.extras ? "checked" : ""} ${omni ? "disabled" : ""}> Cười, ngừng, nhấn mạnh</label>
        ${omni ? `<span class="small muted">${v === AUTO ? "Giọng tự động đọc bằng OmniVoice, không có cảm xúc" : "Đọc bằng OmniVoice, không có cảm xúc"}</span>` : ""}</div>`;
    }).join("");
    const st = state.settings || {};
    const warn = $(".ba-emo-warn", box);
    const why = !(state.meta && state.meta.drama_ready) ? "Chưa cài model Drama-3. Vào Cài đặt → Model Drama-3 để tải, sau đó cảm xúc mới có tác dụng." : "";
    warn.textContent = why;
    warn.classList.toggle("hidden", !why);
    $("[data-e=undo]", box).classList.toggle("hidden", !this.emoSnap);
  },
  emoTargets() {
    const rows = this.rows.filter((r) => r.text.trim() && (!this.selected.size || this.selected.has(r.id)));
    return rows;
  },
  async emoTag(rows = null, quiet = false) {
    rows = (rows || this.emoTargets()).filter((r) => !usesOmni(r.voice) && this.emoOf(r.voice).style);
    if (!rows.length) {
      if (!quiet) toast(usesOmni("x") ? "Cảm xúc chỉ dùng được khi đọc bằng Drama-3" : "Hãy chọn thể loại cho ít nhất một giọng ở bảng “Cảm xúc theo giọng”", "err", 6000);
      return 0;
    }
    const items = rows.map((r) => { const e = this.emoOf(r.voice); return { text: r.text, style: e.style, extras: e.extras }; });
    let res;
    try { res = await api.post("/api/emotion/autotag-batch", { items }); }
    catch (e) { toast(e.message, "err"); return 0; }
    if (!quiet) this.emoSnap = this.rows.map((r) => [r.id, r.text]);
    let nd = 0, ns = 0, n = 0;
    rows.forEach((r, i) => {
      const x = res.items[i];
      if (!x || x.text === r.text) return;
      r.text = x.text; n++;
      if (x.stats) { nd += x.stats.directions; ns += x.stats.sounds; }
      if (r.status === "done" && r.file) r.edited = true;
    });
    this.render(); this.save();
    if (!quiet) toast(`Đã gắn cảm xúc cho ${n} dòng: ${nd} lần đổi cảm xúc, ${ns} âm thanh (cười, ngừng, thở)`, "ok", 6000);
    return n;
  },
  emoStrip() {
    const rows = this.emoTargets().filter((r) => TAG_RE.test(r.text));
    if (!rows.length) return toast("Các dòng chưa có thẻ cảm xúc nào");
    this.emoSnap = this.rows.map((r) => [r.id, r.text]);
    rows.forEach((r) => {
      r.text = r.text.replace(TAG_RE_G, " ").replace(/[ \t]{2,}/g, " ").replace(/ +([,.!?…])/g, "$1").trim();
      if (r.status === "done" && r.file) r.edited = true;
    });
    this.render(); this.save();
    toast(`Đã gỡ thẻ cảm xúc ở ${rows.length} dòng`);
  },
  emoUndo() {
    if (!this.emoSnap) return;
    const m = new Map(this.emoSnap);
    this.rows.forEach((r) => { if (m.has(r.id)) r.text = m.get(r.id); });
    this.emoSnap = null;
    this.render(); this.save();
    toast("Đã hoàn tác");
  },
  selInfo() {
    const n = this.selected.size;
    $("#baSelInfo").textContent = n ? `Đặt giọng cho ${n} dòng đã chọn:` : "Đặt giọng cho tất cả:";
  },
  renderStatus(r, tr) {
    tr = tr || $(`#baBody tr[data-id="${r.id}"]`);
    if (!tr) return;
    const td = $(".st", tr);
    tr.classList.toggle("running", r.status === "running");
    if (r.status === "running") td.innerHTML = `<span class="badge p"><span class="spin" style="width:11px;height:11px"></span> Đang tạo…</span>`;
    else if (r.status === "queued") td.innerHTML = `<span class="badge">Đang chờ</span>`;
    else if (r.status === "regen") td.innerHTML = `<span class="badge p"><span class="spin" style="width:11px;height:11px"></span> Đang tạo lại…</span>`;
    else if (r.status === "error") {
      td.innerHTML = `<span class="badge err" title="${esc(r.error || "")}">${icon("alert")} Lỗi</span><div class="small muted" style="margin-top:4px">${esc((r.error || "").slice(0, 90))}</div>`;
      const rg = h(`<button class="btn sm" style="margin-top:4px">${icon("refresh")} Tạo lại</button>`); rg.onclick = () => this.redoRow(r); td.appendChild(rg);
    }
    else if (r.status === "done" && r.file) {
      td.innerHTML = "";
      const p = new Player(fileUrl(r.file) + "&r=" + (r.duration || 0), { small: true, duration: r.duration });
      const wrap = h(`<div class="row" style="flex-wrap:nowrap;gap:4px"></div>`);
      wrap.appendChild(p.el);
      const dl = h(`<button class="btn sm icon ghost" title="Tải về">${icon("download")}</button>`);
      dl.onclick = () => download(fileUrl(r.file, true));
      wrap.appendChild(dl);
      if (r.final_music) {
        const dm = h(`<button class="btn sm icon ghost" title="Tải bản có nhạc nền">${icon("music")}</button>`);
        dm.onclick = () => download(fileUrl(r.final_music, true));
        wrap.appendChild(dm);
      }
      const rg = h(`<button class="btn sm icon ghost regen-btn" title="Tạo lại cả đoạn này (theo nội dung, giọng, tốc độ hiện tại)">${icon("refresh")}</button>`);
      rg.onclick = () => this.redoRow(r);
      wrap.appendChild(rg);
      td.appendChild(wrap);
      if (r.status === "done") {
        const eb = h(`<button class="btn sm ${r.flagged ? "primary" : ""}" style="margin-top:6px">${icon("edit")} Sửa từng câu${r.flagged ? ` · ${r.flagged} câu cần xem` : ""}</button>`);
        eb.onclick = () => this.editSentences(r);
        td.appendChild(eb);
        const card = r.project && this.cards && this.cards.get(r.project);
        if (card && card.busy.size) td.appendChild(h(`<div class="badge p" style="margin-top:6px"><span class="spin" style="width:11px;height:11px"></span> Đang tạo lại ${card.busy.size} câu</div>`));
      }
      if (r.edited) td.appendChild(h(`<div class="small" style="color:var(--warn);margin-top:2px">Đã sửa nội dung / giọng — bấm ${icon("refresh")} để tạo lại</div>`));
      else if (r.auto_fixed) td.appendChild(h(`<div class="small" style="color:var(--ok);margin-top:4px">${icon("check")} đã tự sửa ${r.auto_fixed} câu thiếu chữ</div>`));
    } else td.innerHTML = `<span class="small muted">—</span>`;
  },
  summary() {
    const rows = this.rows.filter((r) => r.text.trim());
    const voices = new Set(rows.map((r) => r.voice));
    const chars = rows.reduce((s, r) => s + r.text.trim().length, 0);
    const done = rows.filter((r) => r.status === "done").length, err = rows.filter((r) => r.status === "error").length;
    $("#baSum").innerHTML = rows.length
      ? `<span><b>${rows.length}</b> đoạn</span><span><b>${voices.size}</b> giọng</span><span><b>${fmtNum(chars)}</b> ký tự</span>
         ${done ? `<span style="color:var(--ok)"><b>${done}</b> đã xong</span>` : ""}${err ? `<span style="color:var(--err)"><b>${err}</b> lỗi</span>` : ""}`
      : `<span>Chưa có nội dung</span>`;
    const jb = this.job;
    $("#baRetry").classList.toggle("hidden", !(err && !(jb && ["running", "queued", "paused"].includes(jb.status))));
  },
  applyVoice() {
    const v = $("#baVoiceAll").value;
    const target = this.selected.size ? this.rows.filter((r) => this.selected.has(r.id)) : this.rows;
    target.forEach((r) => { r.voice = v; });
    LS.set("baDefaultVoice", v);
    this.render(); this.save();
    toast(`Đã đặt giọng cho ${target.length} dòng`);
  },
  dialogDialog() {
    const sample = "Khách: Chào em, anh muốn xem mẫu sofa cho phòng khách khoảng hai mươi mét vuông.\nTư vấn: Dạ em chào anh, phòng khách như vậy anh tham khảo bộ sofa góc chữ L này nhé.\nKhách: Bộ này ngồi êm thật, giá bao nhiêu em?";
    const body = h(`<div><div class="field"><label>Kịch bản (mỗi dòng: Tên nhân vật: lời thoại)</label>
        <textarea class="input" rows="9" placeholder="${esc(sample)}"></textarea></div>
      <div class="field"><label>Gán giọng cho từng nhân vật</label><div class="dmap small muted">Dán kịch bản để hiện danh sách nhân vật.</div></div>
      <div class="field">${switchRow("dlgReplace", "Thay thế danh sách hiện tại", "", true)}</div>
      <p class="small muted" style="margin:0">Phần mềm sẽ bật sẵn “Ghép tất cả thành 1 file” và “Xuất phụ đề .srt” (có tên nhân vật) để ra một file hội thoại hoàn chỉnh.</p></div>`);
    const foot = h(`<div class="row"><span class="small muted cnt grow"></span><button class="btn" data-v="0">Hủy</button><button class="btn primary" data-v="1">Tạo danh sách</button></div>`);
    const ta = $("textarea", body);
    const map = LS.get("dlgVoices", {});
    let parsed = [];
    const parse = () => {
      parsed = [];
      let last = null;
      for (const raw of ta.value.replace(/\r\n/g, "\n").split("\n")) {
        const line = raw.trim();
        if (!line) continue;
        const m = line.match(/^([^:：]{1,30})[:：]\s*(.+)$/);
        if (m) { last = m[1].trim(); parsed.push({ speaker: last, text: m[2].trim() }); }
        else if (last && parsed.length) parsed[parsed.length - 1].text += " " + line;
        else parsed.push({ speaker: "", text: line });
      }
      const speakers = [...new Set(parsed.map((x) => x.speaker).filter(Boolean))];
      const box = $(".dmap", body);
      if (!speakers.length) { box.innerHTML = "Dán kịch bản để hiện danh sách nhân vật."; }
      else {
        // Tu gan giong: nhan vat da gap -> giong cu; nhan vat moi -> lan luot cac giong chua dung trong thu vien
        const lib = state.voices.map((v) => v.name);
        const used = new Set();
        const pick = {};
        speakers.forEach((sp) => { if (map[sp] && (map[sp] === AUTO || lib.includes(map[sp]))) { pick[sp] = map[sp]; used.add(map[sp]); } });
        speakers.forEach((sp) => {
          if (pick[sp]) return;
          const free = lib.find((n) => !used.has(n));
          pick[sp] = free || (lib.length ? lib[speakers.indexOf(sp) % lib.length] : AUTO);
          used.add(pick[sp]);
        });
        box.innerHTML = speakers.map((sp) => `<div class="row" style="margin-bottom:6px"><b style="width:140px;color:var(--text)">${esc(sp)}</b>
          <select class="input sm grow" data-sp="${esc(sp)}">${voiceOptions(pick[sp])}</select>
          <span class="small">${parsed.filter((x) => x.speaker === sp).length} câu</span></div>`).join("");
      }
      $(".cnt", foot).textContent = parsed.length ? `${parsed.length} lượt thoại · ${speakers.length} nhân vật` : "";
    };
    ta.addEventListener("input", debounce(parse, 200));
    modal({
      title: "Kịch bản hội thoại nhiều nhân vật", body, foot, wide: true,
      onMount: (bg, close) => {
        setTimeout(() => ta.focus(), 20);
        $("[data-v='0']", foot).onclick = () => close(null);
        $("[data-v='1']", foot).onclick = () => {
          parse();
          if (!parsed.length) return toast("Chưa có lời thoại nào", "err");
          $$("[data-sp]", body).forEach((sel) => { map[sel.dataset.sp] = sel.value; });
          LS.set("dlgVoices", map);
          if ($("#dlgReplace", body).checked) { this.rows = []; this.selected.clear(); }
          this.addRows(parsed.map((x, i) => ({ text: x.text, speaker: x.speaker, voice: map[x.speaker] || this.defaultVoice(),
            name: x.speaker ? `${slugName(x.speaker)}` : "" })));
          this.rows.forEach((r) => { if (r.speaker && map[r.speaker]) r.voice = map[r.speaker]; });
          if (!$("#baMerge").checked) $("label.switch:has(#baMerge)").click();
          if (!$("#baSrt").checked) { $("#baSrt").checked = true; LS.set("baSrt", true); } this.syncMerge();
          if (!$("#baTitle").value.trim()) $("#baTitle").value = "Hội thoại " + new Date().toLocaleDateString("vi-VN");
          this.render(); this.save();
          close(true);
          toast(`Đã tạo ${parsed.length} lượt thoại — bấm “Chạy hàng loạt” để ra 1 file hội thoại`);
        };
      },
    });
  },
  pasteDialog() {
    const body = h(`<div><div class="field"><label>Nội dung</label><textarea class="input" rows="10" placeholder="Dán nội dung vào đây…"></textarea></div>
      <div class="field"><label>Cách chia đoạn</label><div class="mode"></div></div>
      <div class="field"><label>Giọng cho các đoạn này</label><select class="input vsel">${voiceOptions(this.defaultVoice())}</select></div>
      <div class="field">${switchRow("baReplace", "Thay thế danh sách hiện tại", "", false)}</div></div>`);
    const mode = segmented([["line", "Mỗi dòng 1 đoạn"], ["paragraph", "Mỗi đoạn văn (cách dòng trống)"]], "line");
    $(".mode", body).appendChild(mode);
    const foot = h(`<div class="row"><span class="small muted cnt"></span><button class="btn" data-v="0">Hủy</button><button class="btn primary" data-v="1">Thêm</button></div>`);
    const ta = $("textarea", body);
    const count = () => {
      const t = ta.value.replace(/\r\n/g, "\n");
      const n = mode.value === "paragraph" ? t.split(/\n\s*\n/).filter((x) => x.trim()).length : t.split("\n").filter((x) => x.trim()).length;
      $(".cnt", foot).textContent = n ? `${n} đoạn` : "";
      $("[data-v='1']", foot).textContent = n ? `Thêm ${n} đoạn` : "Thêm";
    };
    ta.addEventListener("input", count);
    mode.addEventListener("click", count);
    modal({
      title: "Dán nhiều đoạn", body, foot, wide: true,
      onMount: (bg, close) => {
        setTimeout(() => ta.focus(), 20);
        $("[data-v='0']", foot).onclick = () => close(null);
        $("[data-v='1']", foot).onclick = async () => {
          const r = await api.post("/api/split", { text: ta.value, mode: mode.value });
          if (!r.items.length) return toast("Chưa có nội dung", "err");
          if ($("#baReplace", body).checked) { this.rows = []; this.selected.clear(); }
          this.addRows(r.items, $(".vsel", body).value);
          close(true);
          toast(`Đã thêm ${r.items.length} đoạn`);
        };
      },
    });
  },
  exportList() {
    const rows = this.rows.filter((r) => r.text.trim());
    if (!rows.length) return toast("Danh sách đang trống", "err");
    const o = this.batchOptions();
    const voiceName = (v) => (v === AUTO ? "(tự động)" : v);
    const out = [
      "#OMNIVOICE-HANGLOAT v1",
      `# Danh sách tạo hàng loạt — xuất từ BAMBOO Voice lúc ${new Date().toLocaleString("vi-VN")} · ${rows.length} đoạn`,
      "# Cách dùng: BAMBOO Voice → Tạo hàng loạt → Nhập từ file → chọn file này.",
      "# Có thể sửa nội dung bằng Notepad; giữ nguyên các dòng bắt đầu bằng @.",
      "@thiet-lap " + JSON.stringify(o),
      "",
    ];
    rows.forEach((r, i) => {
      out.push(`@doan ${i + 1}`);
      out.push(`@giong ${voiceName(r.voice)}`);
      if (r.speaker) out.push(`@nhan-vat ${r.speaker}`);
      if (Number(r.speed) && Number(r.speed) !== 1) out.push(`@toc-do ${r.speed}`);
      if (r.name) out.push(`@ten-file ${r.name}`);
      r.text.replace(/\r\n/g, "\n").split("\n").forEach((ln) => out.push(ln.startsWith("@") || ln.startsWith("\\@") ? "\\" + ln : ln));
      out.push("");
    });
    const blob = new Blob(["\ufeff" + out.join("\r\n")], { type: "text/plain;charset=utf-8" });
    const base = (o.title || "Danh sach hang loat").replace(/[\\/:*?"<>|]+/g, " ").trim().slice(0, 60);
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${base} - ${new Date().toLocaleDateString("vi-VN").replace(/\//g, "-")}.txt`;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    toast(`Đã xuất ${rows.length} đoạn ra file “${a.download}” (thư mục Tải về)`, "ok", 5000);
  },
  parseList(txt) {
    const lines = txt.replace(/^\ufeff/, "").replace(/\r\n?/g, "\n").split("\n");
    if (!/^#OMNIVOICE-HANGLOAT/.test(lines[0] || "")) return null;
    let opts = null, cur = null;
    const items = [];
    const flush = () => { if (cur) { cur.text = cur.lines.join("\n").trim(); delete cur.lines; if (cur.text) items.push(cur); } };
    for (const ln of lines.slice(1)) {
      if (ln.startsWith("#") && !cur) continue;
      const m = ln.match(/^@([a-z-]+)\s?(.*)$/);
      if (m) {
        const [, k, v] = m;
        if (k === "thiet-lap") { try { opts = JSON.parse(v); } catch {} }
        else if (k === "doan") { flush(); cur = { lines: [], voice: AUTO, speed: 1, name: "", speaker: "" }; }
        else if (cur && k === "giong") cur.voice = v.trim() === "(tự động)" ? AUTO : v.trim();
        else if (cur && k === "nhan-vat") cur.speaker = v.trim();
        else if (cur && k === "toc-do") cur.speed = Math.max(0.5, Math.min(2, Number(v) || 1));
        else if (cur && k === "ten-file") cur.name = v.trim();
        continue;
      }
      if (cur) cur.lines.push(ln.startsWith("\\@") || ln.startsWith("\\\\@") ? ln.slice(1) : ln);
    }
    flush();
    return { opts, items };
  },
  applyOptions(o) {
    if (!o) return;
    const setSw = (id, v) => { if (v != null && $(id)) $(id).checked = !!v; };
    if (o.title != null) $("#baTitle").value = o.title;
    if (o.language != null && $(`#baLang option[value="${o.language}"]`)) $("#baLang").value = o.language;
    if (o.temperature != null) { $("#baTemp").value = o.temperature; $("#baTemp").dispatchEvent(new Event("input")); }
    if (o.tone) this.tone.set(o.tone);
    if (o.master && $("#baMaster")) $("#baMaster").value = o.master;
    if (o.target_sec != null && $("#baTarget")) {
      const tv = String(o.target_sec || 0);
      if (TARGETS.some(([v]) => v === tv)) { $("#baTarget").value = tv; $("#baTargetN").classList.add("hidden"); }
      else { $("#baTarget").value = "c"; $("#baTargetN").value = tv; $("#baTargetN").classList.remove("hidden"); }
    }
    if (o.music && o.music.file && $("#baMusic")) {
      if (!(state.music || []).some((m) => m.name === o.music.file)) toast(`Máy này chưa có bài nhạc “${o.music.file}” trong thư viện nhạc`, "err", 7000);
      else { $("#baMusic").value = o.music.file; $("#baUnder").value = String(o.music.under_db ?? -12); $("#baMusicRow").classList.remove("hidden"); }
    }
    if (o.pause_ms != null) $("#baPause").value = o.pause_ms;
    if (o.sentence_pause_ms != null) { $("#baSentPause").value = o.sentence_pause_ms; LS.set("baSentPause", o.sentence_pause_ms); }
    setSw("#baMerge", o.merge); setSw("#baSrt", o.srt); setSw("#baNorm", o.normalize); setSw("#baSpk", o.srt_speaker);
    LS.set("baMerge", $("#baMerge").checked); LS.set("baSrt", $("#baSrt").checked); LS.set("baSpk", $("#baSpk").checked);
    this.syncMerge();
  },
  async importList(f, parsed) {
    let replace = true;
    if (this.rows.some((r) => r.text.trim())) {
      const foot = h(`<div class="row"><button class="btn" data-v="0">Hủy</button><button class="btn" data-v="2">Thêm vào cuối</button><button class="btn primary" data-v="1">Thay thế danh sách</button></div>`);
      const ans = await modal({ title: "Nhập danh sách", body: h(`<p style="margin:0">File “${esc(f.name)}” có <b>${parsed.items.length} đoạn</b>. Danh sách hiện tại đang có ${this.rows.length} dòng.</p>`), foot,
        onMount: (bg, close) => { $$("[data-v]", foot).forEach((b) => (b.onclick = () => close(b.dataset.v))); } });
      if (ans === "0" || ans == null) return;
      replace = ans === "1";
    }
    const lib = new Set(state.voices.map((v) => v.name));
    const missing = new Set();
    const items = parsed.items.map((it) => {
      if (it.voice !== AUTO && !lib.has(it.voice)) { missing.add(it.voice); return { ...it, voice: this.defaultVoice() }; }
      return it;
    });
    if (replace) { this.rows = []; this.selected.clear(); this.box("res").innerHTML = ""; this.lastResult = null; }
    this.addRows(items);
    if (replace) this.applyOptions(parsed.opts);
    this.render(); this.save();
    toast(`Đã nhập ${items.length} đoạn từ “${f.name}”`);
    if (missing.size) toast(`Máy này chưa có giọng: ${[...missing].join(", ")} — các đoạn đó tạm dùng giọng mặc định. Hãy nhân bản/nhập giọng rồi chọn lại.`, "err", 12000);
  },
  async importFile(f) {
    if (/\.txt$/i.test(f.name)) {
      try {
        const parsed = this.parseList(await f.text());
        if (parsed) {
          if (!parsed.items.length) return toast("File danh sách không có đoạn nào", "err");
          return this.importList(f, parsed);
        }
      } catch {}
    }
    const fd = new FormData();
    fd.append("file", f);
    fd.append("mode", "line");
    try {
      const r = await api.upload("/api/parse-file", fd);
      if (!r.items.length) return toast("Không tìm thấy nội dung trong file", "err");
      this.addRows(r.items);
      toast(`Đã nhập ${r.items.length} đoạn từ “${f.name}”`);
    } catch (e) { toast(e.message, "err", 6000); }
  },
  batchOptions() {
    return {
      title: $("#baTitle").value.trim(), language: $("#baLang").value, quality: "standard", format: "wav",
      temperature: parseFloat($("#baTemp").value),
      merge: $("#baMerge").checked, pause_ms: Number($("#baPause").value) || 0, srt: $("#baSrt").checked, normalize: $("#baNorm").checked,
      check: false, tone: this.tone.value, srt_speaker: $("#baSpk").checked,
      sentence_pause_ms: Math.max(0, Math.min(3000, Number($("#baSentPause").value) || 0)),
      ...readOutputOpts("ba"),
    };
  },
  async autoEmoBeforeRun(rows) {
    if (!$("#baEmoAuto") || !$("#baEmoAuto").checked) return;
    const need = rows.filter((r) => !TAG_RE.test(r.text) && !usesOmni(r.voice) && this.emoOf(r.voice).style);
    if (!need.length) return;
    const n = await this.emoTag(need, true);
    if (n) toast(`AI đã gắn cảm xúc cho ${n} dòng trước khi chạy`, "ok", 5000);
  },
  async run(retryOnly = false) {
    const t = this.tab();
    if (t.job && ["running", "queued", "paused"].includes(t.job.status)) return toast("Đợt này đang chạy — bấm “Đợt mới” để tạo thêm một đợt khác", "err", 6000);
    await this.autoEmoBeforeRun(t.rows.filter((r) => r.text.trim() && (!retryOnly || r.status === "error")));
    let rows = t.rows.filter((r) => r.text.trim());
    if (retryOnly) rows = rows.filter((r) => r.status === "error");
    if (!rows.length) return toast("Chưa có nội dung nào để chạy", "err");
    const missing = rows.filter((r) => r.voice !== AUTO && !findVoice(r.voice));
    if (missing.length) return toast(`${missing.length} dòng đang chọn giọng không còn trong thư viện — hãy chọn lại.`, "err", 6000);
    const autoN = rows.filter((r) => r.voice === AUTO).length;
    if (autoN && autoN === rows.length && rows.length > 1) {
      if (!(await confirmDialog("Giọng tự động", "Tất cả các dòng đang dùng “Giọng tự động”, mỗi đoạn sẽ ra một giọng khác nhau. Vẫn chạy?", "Vẫn chạy"))) return;
    }
    rows.forEach((r) => { r.status = "queued"; r.file = null; r.error = null; this.renderStatus(r); });
    if (this.cards) this.cards.clear();
    const options = this.batchOptions();
    if (!options.title) options.title = this.tabLabel(t);
    const items = rows.map((r) => ({ text: r.text, voice: r.voice, speed: r.speed, name: r.name, speaker: r.speaker }));
    this.box("res", t).innerHTML = "";
    t.lastResult = null;
    try {
      const r = await api.post("/api/batch", { items, options });
      t.runIds = rows.map((x) => x.id);
      const j0 = r.job;
      if (j0.status === "queued") toast(`Đã xếp “${options.title}” vào Hàng đợi — sẽ tự chạy khi tới lượt (chỉnh thứ tự ưu tiên ở mục Hàng đợi)`, "ok", 6000);
      this.track(t, j0, rows);
    } catch (e) {
      rows.forEach((r) => { r.status = ""; this.renderStatus(r); });
      toast(e.message, "err", 7000);
    }
  },
  async track(t, job, rows) {
    t.job = job;
    this.save(); this.renderTabs(); if (t.id === this.cur) this.syncRun();
    const pv = new ProgressView(this.box("prog", t), { onCancel: () => cancelJob(t.job) });
    let lastSt = "";
    try {
      const j = await pollJob(job, (x) => {
        t.job = x;
        pv.update(x);
        if (x.items) x.items.forEach((it, k) => {
          const row = rows[k];
          if (!row) return;
          const st = it.status;
          if (row.status !== st || row.file !== it.file) {
            Object.assign(row, { status: st, file: it.file, duration: it.duration, error: it.error, project: it.project, flagged: it.flagged, auto_fixed: it.auto_fixed, final_music: it.final_music });
            this.renderStatus(row);
          }
        });
        if (x.status !== lastSt) { lastSt = x.status; this.renderTabs(); if (t.id === this.cur) this.syncRun(); }
        if (t.id === this.cur) this.summary();
      });
      t.job = j;
      pv.remove();
      rows.forEach((r) => { if (r.status === "queued" || r.status === "running") { r.status = ""; this.renderStatus(r); } });
      if (j.status === "done") {
        rows.forEach((r, k) => { r.folder = j.result.folder; r.bIndex = k; r.edited = false; this.renderStatus(r); });
        t.lastResult = j.result;
        this.showResult(j.result, t.id !== this.cur, t);
        if (t.id !== this.cur) toast(`“${this.tabLabel(t)}” đã chạy xong ${j.result.ok} đoạn`, "ok", 6000);
      } else if (j.status === "cancelled") toast(`Đã dừng “${this.tabLabel(t)}”`);
    } catch (e) {
      pv.remove();
      rows.forEach((r) => { if (r.status === "queued" || r.status === "running") { r.status = ""; this.renderStatus(r); } });
      toast(e.message, "err", 7000);
    } finally {
      if (t.job && !["running", "queued", "paused"].includes(t.job.status)) t.job = null;
      t.runIds = null;
      this.save(); this.renderTabs();
      if (t.id === this.cur) this.syncRun();
    }
  },
  async editSentences(r) {
    if (!r.project) {
      if (!(await confirmDialog("Chuẩn bị sửa từng câu", "Đoạn này được tạo bằng bản cũ nên chưa chia theo từng câu. Phần mềm sẽ tạo lại đoạn này theo từng câu (đọc nối mạch, tự kiểm tra thiếu chữ) rồi mở bảng sửa. Tiếp tục?", "Tạo lại & mở"))) return;
      const ok = r.folder != null ? await this.regenRow(r) : await this.runSingle(r);
      if (!ok || !r.project) return;
    }
    let card;
    try { card = await this.getCard(r); }
    catch (e) { return toast(e.message, "err"); }
    const holder = h(`<div class="pmodal"></div>`);
    holder.appendChild(card.el);
    card.render(true);
    card.resume();
    await modal({
      title: `Sửa từng câu — đoạn ${(r.bIndex ?? this.rows.indexOf(r)) + 1}${r.name ? " (" + r.name + ")" : ""}`, body: holder, wide: true,
      foot: `<span class="small muted grow">Câu đang tạo lại vẫn chạy tiếp khi đóng cửa sổ — mở lại để xem kết quả. File của đoạn${this.lastResult && this.lastResult.merged ? " và file ghép tất cả" : ""} tự cập nhật.</span><button class="btn primary" data-v="1">Xong</button>`,
      onMount: (bg, close) => { $("[data-v='1']", bg).onclick = () => close(true); },
    });
    $$("audio", card.el).forEach((a) => a.pause());
    if (card.player && card.player.audio) card.player.audio.pause();
    card.el.remove();  // giu lai the (trang thai cau dang tao lai) de lan sau mo tiep
    this.renderStatus(r);
  },
  // Bang sua tung cau nam ngay duoi dong, giu nguyen khi dong/mo (cau dang tao lai van chay tiep va hien lai dung trang thai)
  async getCard(r) {
    this.cards = this.cards || new Map();
    let card = this.cards.get(r.project);
    if (card) return card;
    const p = await api.get(`/api/project/${encodeURIComponent(r.project)}`);
    card = this.cards.get(r.project);
    if (card) return card;
    card = new ProjectCard(p, pages.doc);
    card.el.classList.remove("latest");
    card.el.classList.add("inbatch");
    card.autoPlay = false;
    card.label = `Đoạn ${(r.bIndex ?? this.rows.indexOf(r)) + 1}${r.name ? " (" + r.name + ")" : ""}: `;
    card.onBusy = () => this.renderStatus(r);
    card.onChange = (np) => {
      const sync = np.batch_sync;
      if (!sync) return;
      const it = sync.item;
      Object.assign(r, { file: it.file, duration: it.duration, flagged: it.flagged, status: "done", edited: false, final_music: it.final_music });
      if (np.text && np.text !== r.text) {
        r.text = np.text;
        const ta = $(`#baBody tr[data-id="${r.id}"] textarea[data-f="text"]`);
        if (ta) { ta.value = r.text; autoGrow(ta); }
        this.summary();
      }
      this.renderStatus(r); this.save();
      if (this.lastResult && this.lastResult.folder === sync.folder && sync.merged) {
        Object.assign(this.lastResult, { merged: sync.merged, srt: sync.srt, duration: sync.duration, merged_music: sync.merged_music, rev: Date.now() });
        this.showResult(this.lastResult, true);
      }
    };
    this.cards.set(r.project, card);
    return card;
  },
  async runSingle(r) {
    r.status = "regen"; this.renderStatus(r);
    try {
      const options = Object.assign(this.batchOptions(), { merge: false, title: "" });
      const res = await api.post("/api/batch", { items: [{ text: r.text, voice: r.voice, speed: r.speed, name: r.name }], options });
      const j = await pollJob(res.job);
      const it = (j.items || [])[0];
      if (j.status === "done" && it && it.status === "done") {
        Object.assign(r, { status: "done", file: it.file, duration: it.duration, project: it.project, flagged: it.flagged, folder: j.result.folder, bIndex: 0, edited: false, final_music: it.final_music });
        this.renderStatus(r); this.save();
        return true;
      }
      r.status = it && it.status === "error" ? "error" : "done"; r.error = it && it.error;
    } catch (e) { r.status = "done"; toast(e.message, "err", 6000); }
    this.renderStatus(r); this.save();
    return false;
  },
  async redoRow(r) {
    if (r.status === "regen" || r.status === "running") return false;
    if (!r.text.trim()) { toast("Đoạn này chưa có nội dung", "err"); return false; }
    if (r.status === "done" && !r.edited &&
        !(await confirmDialog("Tạo lại đoạn này?", `Tạo lại toàn bộ đoạn ${this.rows.indexOf(r) + 1}${r.name ? " (" + r.name + ")" : ""} với giọng “${r.voice === AUTO ? "Tự động" : r.voice}”. Bản hiện tại sẽ được thay bằng bản mới.`, "Tạo lại"))) return false;
    const ok = r.folder != null ? await this.regenRow(r) : await this.runSingle(r);
    if (ok) toast(`Đã tạo lại đoạn ${this.rows.indexOf(r) + 1}`);
    return ok;
  },
  async regenRow(r) {
    if (r.status === "regen") return false;
    const prev = r.status;
    r.status = "regen"; this.renderStatus(r);
    try {
      const res = await api.post(`/api/batch/${encodeURIComponent(r.folder)}/regen`, { index: r.bIndex, text: r.text, voice: r.voice, speed: r.speed, name: r.name });
      const j = await pollJob(res.job);
      if (j.status === "done") {
        Object.assign(r, { status: "done", file: j.result.item.file, duration: j.result.item.duration, error: null, edited: false, final_music: j.result.item.final_music,
          project: j.result.item.project, flagged: j.result.item.flagged, auto_fixed: j.result.item.auto_fixed });
        // Ca doan vua tao lai -> bang sua tung cau phai nap lai ban moi
        if (this.cards && r.project) { const c = this.cards.get(r.project); if (c) c.el.remove(); this.cards.delete(r.project); }
        if (this.lastResult && this.lastResult.folder === r.folder && j.result.merged) {
          Object.assign(this.lastResult, { merged: j.result.merged, srt: j.result.srt, duration: j.result.duration, rev: Date.now() });
          this.lastResult.ok = this.rows.filter((x) => x.folder === r.folder && x.status === "done").length;
          this.lastResult.failed = this.rows.filter((x) => x.folder === r.folder && x.status === "error").length;
          this.showResult(this.lastResult, true);
        }
        toast(`Đã tạo lại đoạn ${r.bIndex + 1}${j.result.merged ? " và cập nhật file ghép" : ""}`);
        this.renderStatus(r); this.save(); this.summary();
        return true;
      } else r.status = prev;
    } catch (e) { r.status = prev; toast(e.message, "err", 6000); }
    this.renderStatus(r); this.save(); this.summary();
    return false;
  },
  showResult(res, quiet = false, tab = this.tab()) {
    const el = h(`<div class="result latest">
      <div class="row"><span class="avatar" style="background:var(--ok)">${icon("check")}</span><div class="grow"><b style="font-size:15px">Hoàn tất ${res.ok} đoạn${res.failed ? ` · ${res.failed} đoạn lỗi` : ""}</b>
      <div class="small muted">Tổng ${esc(fmtSec(res.duration))} âm thanh · chạy trong ${esc(fmtSec(res.elapsed))}</div></div>
      <button class="btn" data-a="folder">${icon("folder")} Mở thư mục</button>
      <button class="btn primary" data-a="zip">${icon("download")} Tải tất cả (.zip)</button></div>
      ${res.merged ? `<div class="mt"><div class="small muted" style="margin-bottom:6px">${icon("merge")} File ghép tất cả</div><div class="pl"></div>
        <div class="row mt-s"><button class="btn sm" data-a="dlm">${icon("download")} Tải file ghép</button>${res.merged_music ? `<button class="btn sm" data-a="dlmm">${icon("music")} Tải file ghép có nhạc</button>` : ""}${res.srt ? `<button class="btn sm" data-a="srt">${icon("file")} Tải phụ đề .srt</button>` : ""}</div></div>` : ""}</div>`);
    if (res.merged) { const p = new Player(fileUrl(res.merged) + (res.rev ? "&r=" + res.rev : ""), { duration: res.duration }); $(".pl", el).appendChild(p.el); }
    el.addEventListener("click", (e) => {
      const a = e.target.closest("[data-a]")?.dataset.a;
      if (a === "folder") openFolder("outputs/" + res.folder);
      if (a === "zip") download(`/api/batch/${encodeURIComponent(res.folder)}/zip`);
      if (a === "dlm") download(fileUrl(res.merged, true));
      if (a === "dlmm") download(fileUrl(res.merged_music, true));
      if (a === "srt") download(fileUrl(res.srt, true));
    });
    const rb = this.box("res", tab);
    rb.innerHTML = "";
    rb.appendChild(el);
    if (res.merged) el.appendChild(h(`<div class="small muted mt-s">Đoạn nào chưa ổn: bấm <b>Sửa từng câu</b> để thay riêng câu lỗi, hoặc ${icon("refresh")} để tạo lại cả đoạn — file ghép và phụ đề tự cập nhật.</div>`));
    if (!quiet && tab.id === this.cur) el.scrollIntoView({ behavior: "smooth", block: "nearest" });
  },
};

/* =====================================================================
   THU VIEN GIONG
   ===================================================================== */
pages.library = {
  init(root) {
    root.innerHTML = `
      <div class="page-head"><div><h1>Thư viện giọng</h1><p>Các giọng đã phân tích và lưu sẵn — chọn là dùng ngay, không phải phân tích lại.</p></div>
        <div class="actions"><button class="btn" id="lbImport" title="Nạp giọng từ file .omnivoice.zip xuất ở máy khác">${icon("import")} Nhập giọng</button><input type="file" id="lbFile" accept=".zip" hidden multiple>
        <button class="btn" id="lbExportAll" title="Gói tất cả giọng vào 1 file để mang sang máy khác">${icon("export")} Xuất tất cả</button>
        <button class="btn ghost" id="lbFolder" title="Mở thư mục chứa giọng">${icon("folder")}</button>
        <a class="btn primary" href="#/clone">${icon("plus")} Nhân bản giọng mới</a></div></div>
      <div class="toolbar"><div class="search">${icon("search")}<input class="input" id="lbQ" placeholder="Tìm theo tên, ghi chú, lời thoại…"></div>
        <div id="lbFilter" style="width:auto"></div></div>
      <div id="lbGrid"></div>`;
    this.filter = segmented([["all", "Tất cả"], ["fav", "★ Yêu thích"], ["clone", "Nhân bản"], ["design", "Thiết kế"], ["auto", "Tự động"]], "all", () => this.render());
    this.filter.style.width = "auto";
    $("#lbFilter").appendChild(this.filter);
    $("#lbQ").addEventListener("input", debounce(() => this.render(), 150));
    $("#lbImport").onclick = () => $("#lbFile").click();
    $("#lbFile").onchange = (e) => { const fs = [...e.target.files]; e.target.value = ""; this.importFiles(fs); };
    $("#lbFolder").onclick = () => openFolder("voices");
    $("#lbExportAll").onclick = () => this.exportVoices(null);
    // keo tha file .zip vao trang de nhap
    root.addEventListener("dragover", (e) => { if ([...(e.dataTransfer?.types || [])].includes("Files")) { e.preventDefault(); root.classList.add("lb-over"); } });
    root.addEventListener("dragleave", (e) => { if (!root.contains(e.relatedTarget)) root.classList.remove("lb-over"); });
    root.addEventListener("drop", (e) => {
      if (![...(e.dataTransfer?.types || [])].includes("Files")) return;
      e.preventDefault(); root.classList.remove("lb-over");
      const fs = [...e.dataTransfer.files].filter((f) => /\.zip$/i.test(f.name));
      if (!fs.length) { toast("Chỉ nhận file giọng .omnivoice.zip", "err"); return; }
      this.importFiles(fs);
    });
    bus.on("voices", () => { if (currentPage === "library") this.render(); });
  },
  show() { loadVoices(); },
  render() {
    const q = $("#lbQ").value.toLowerCase().trim();
    const f = this.filter.value;
    const vs = state.voices.filter((v) => (f === "all" || (f === "fav" ? v.favorite : v.source === f))
      && (!q || [v.name, v.note, v.ref_text].join(" ").toLowerCase().includes(q)));
    const grid = $("#lbGrid");
    if (!state.voices.length) {
      grid.innerHTML = `<div class="card empty"><span class="big-ico">${icon("users")}</span><b>Thư viện chưa có giọng nào</b>
        Nhân bản giọng từ một đoạn ghi âm, hoặc thiết kế giọng mới rồi lưu lại.<div class="row mt" style="justify-content:center">
        <a class="btn primary" href="#/clone">${icon("mic")} Nhân bản giọng</a><a class="btn" href="#/design">${icon("sparkles")} Thiết kế giọng</a></div></div>`;
      return;
    }
    if (!vs.length) { grid.innerHTML = `<div class="empty">Không có giọng nào phù hợp.</div>`; return; }
    grid.innerHTML = `<div class="vgrid"></div>`;
    const g = $(".vgrid", grid);
    const cached = state.status.cached_voices || [];
    for (const v of vs) {
      const card = h(`<div class="vcard">
        <div class="vcard-head">${avatar(v.name, "lg")}<div class="meta">
          <div class="name"><span title="${esc(v.name)}">${esc(v.name)}</span><button class="btn sm icon ghost" data-a="rename" title="Đổi tên">${icon("edit")}</button></div>
          <div class="tags"><span class="badge p">${esc(SOURCE_LABEL[v.source] || "Nhân bản")}</span>
            ${v.ref_sec ? `<span class="badge ${v.ref_sec > 15 ? "warn" : ""}" title="Độ dài giọng mẫu">mẫu ${String(v.ref_sec).replace(".", ",")}s</span>` : ""}
            ${v.sim_score != null ? `<span class="badge ${scoreCls(v.sim_score)}" title="Độ giống so với giọng thật">giống ${v.sim_score}%</span>` : ""}
            ${v.pro ? `<span class="badge p" title="Nhân bản chuyên sâu từ bản ghi dài">chuyên sâu</span>` : ""}
            ${v.eq ? `<span class="badge p eq-badge" data-a="eq" title="Giọng có EQ riêng${v.eq.preset && v.eq.preset !== "custom" ? " (" + esc((EQ_PRESETS.find((x) => x[0] === v.eq.preset) || [, ""])[1]) + ")" : ""} — bấm để chỉnh">${icon("eq")} EQ</span>` : ""}
            ${cached.includes(v.name) ? `<span class="badge ok" title="Đang nằm sẵn trong bộ nhớ GPU">${icon("zap")} sẵn sàng</span>` : ""}
            ${v.use_count ? `<span class="badge" title="Số lần đã dùng">${v.use_count} lần</span>` : ""}</div></div>
          <button class="btn sm icon ghost star ${v.favorite ? "on" : ""}" data-a="fav" title="Yêu thích">${icon("star")}</button>
          <button class="btn sm icon ghost" data-a="menu" title="Thêm">${icon("more")}</button></div>
        <div class="ref ${v.ref_text ? "editable" : ""}" ${v.ref_text ? `data-a="reftext" title="Bấm để sửa lời thoại mẫu: ${esc(v.ref_text)}"` : ""}>${v.ref_text ? "“" + esc(v.ref_text) + "”" + `<span class="ref-ed">${icon("edit")}</span>` : `<span class="muted">${esc(v.instruct || "")}</span>`}</div>
        ${v.note ? `<div class="note">${esc(v.note)}</div>` : ""}
        ${v.ref_sec > 15 ? `<div class="small" style="color:var(--warn)">Giọng mẫu dài ${Math.round(v.ref_sec)} giây làm mỗi lần tạo chậm hơn. <a href="#" data-a="opt">Tối ưu ngay</a></div>` : ""}
        <div class="pl"></div>
        <div class="vcard-foot"><button class="btn sm primary grow" data-a="use">${icon("type")} Đọc với giọng này</button>
          <button class="btn sm" data-a="batch" title="Thêm vào hàng loạt">${icon("layers")}</button>
          <button class="btn sm" data-a="export" title="Xuất giọng ra file để dùng ở máy khác">${icon("export")}</button></div></div>`);
      const p = new Player(voiceAudioUrl(v.name), { small: true });
      $(".pl", card).appendChild(p.el);
      card.addEventListener("click", (e) => {
        const a = e.target.closest("[data-a]")?.dataset.a;
        if (!a) return;
        e.preventDefault();
        this.action(a, v, e);
      });
      g.appendChild(card);
    }
  },
  async action(a, v, e) {
    if (a === "use") return useVoice(v.name);
    if (a === "batch") { LS.set("baDefaultVoice", v.name); go("batch"); setTimeout(() => { pages.batch.addRows([{ text: "" }], v.name); $$("#baBody textarea").pop()?.focus(); }, 50); return; }
    if (a === "fav") { await api.post(`/api/voices/${encodeURIComponent(v.name)}/update`, { favorite: !v.favorite }); return loadVoices(); }
    if (a === "rename") return this.rename(v);
    if (a === "opt") return this.optimize(v);
    if (a === "menu") return this.menu(v, e);
    if (a === "reftext") return this.editRef(v);
    if (a === "export") return this.exportVoices([v.name]);
    if (a === "eq") return this.editEq(v);
  },
  async editEq(v) {
    let ed = null;
    await modal({
      title: `Chỉnh EQ — ${v.name}`, wide: true, body: h(`<div class="eq-modal"></div>`),
      foot: `<span class="small muted grow">Bấm đúp vào một thanh để đưa dải đó về 0.</span>`,
      onMount: (bg, close) => {
        ed = eqEditor(v.name, { onClose: () => close(null), onSaved: (r) => { if (r.name === v.name) close(r); } });
        $(".eq-modal", bg).appendChild(ed.el);
      },
    });
    ed && ed.destroy();
  },
  async editRef(v) {
    const body = h(`<div>
      <p class="small muted" style="margin:0 0 10px">Gõ <b>đúng từng chữ</b> người trong giọng mẫu đã nói (kể cả cách đọc số: “một mét tư”…). Lời thoại khớp với tiếng giúp giọng nhân bản chuẩn hơn, nhất là khi dùng Drama-3.</p>
      <div class="er-pl"></div>
      <textarea class="input mt-s" rows="4" style="width:100%"></textarea>
      <div class="small muted mt-s">Lời thoại cũ được thay hẳn. Không cần nhân bản lại giọng.</div></div>`);
    if (v.has_ref) $(".er-pl", body).appendChild(new Player(voiceAudioUrl(v.name, "ref")).el);
    const ta = $("textarea", body);
    ta.value = v.ref_text || "";
    const r = await modal({
      title: `Sửa lời thoại mẫu — ${v.name}`, body,
      foot: `<button class="btn" data-v="0">Hủy</button><button class="btn primary" data-v="1">${icon("check")} Lưu</button>`,
      onMount: (bg, close) => {
        $("[data-v='0']", bg).onclick = () => close(null);
        $("[data-v='1']", bg).onclick = () => close(ta.value);
        setTimeout(() => { ta.focus(); }, 30);
      },
    });
    if (r == null || r.trim() === (v.ref_text || "").trim()) return;
    try {
      await api.post(`/api/voices/${encodeURIComponent(v.name)}/update`, { ref_text: r });
      toast(`Đã lưu lời thoại mẫu mới cho “${v.name}”`, "ok");
      loadVoices();
    } catch (e) { toast(e.message, "err", 7000); }
  },
  async exportVoices(names) {
    try {
      const r = names && names.length === 1
        ? await api.get(`/api/voices/${encodeURIComponent(names[0])}/export?save=1`)
        : await api.post("/api/voices/export-all", { names: names || [] });
      const kb = r.size > 1048576 ? `${(r.size / 1048576).toFixed(1).replace(".", ",")} MB` : `${Math.round(r.size / 1024)} KB`;
      const body = h(`<div>
        <p style="margin:0 0 8px">Đã đóng gói <b>${r.voices.length} giọng</b>${r.voices.length <= 6 ? ` (${esc(r.voices.join(", "))})` : ""} vào file:</p>
        <div class="file-chip">${icon("file")}<b>${esc(r.name)}</b><span class="badge">${kb}</span></div>
        <ol class="small muted" style="margin:12px 0 0;padding-left:18px;line-height:1.7">
          <li>Chép file này sang máy khác (USB, Zalo, Google Drive…).</li>
          <li>Trên máy mới, mở BAMBOO Voice → <b>Thư viện giọng</b> → <b>Nhập giọng</b> (hoặc kéo thả file vào trang).</li>
          <li>Giọng dùng được ngay, không phải nhân bản lại.</li></ol></div>`);
      await modal({
        title: "Xuất giọng", body,
        foot: `<button class="btn" data-v="dl">${icon("download")} Tải về</button><button class="btn primary" data-v="open">${icon("folder")} Mở thư mục chứa file</button>`,
        onMount: (bg, close) => {
          $("[data-v='dl']", bg).onclick = () => { download(fileUrl(r.file, true)); close(true); };
          $("[data-v='open']", bg).onclick = () => { openFolder(r.file); close(true); };
        },
      });
    } catch (e) { toast(e.message, "err", 7000); }
  },
  menu(v, e) {
    e.stopPropagation();
    $$(".menu").forEach((m) => m.remove());
    const card = e.target.closest(".vcard");
    const m = h(`<div class="menu" style="right:10px;top:48px">
      <button data-m="rename">${icon("edit")} Đổi tên</button>
      <button data-m="note">${icon("book")} ${v.note ? "Sửa ghi chú" : "Thêm ghi chú"}</button>
      ${v.ref_text ? `<button data-m="reftext">${icon("edit")} Sửa lời thoại mẫu</button>` : ""}
      <button data-m="eq">${icon("eq")} ${v.eq ? "Chỉnh EQ" : "Chỉnh EQ (âm sắc)"}</button>
      ${v.has_ref ? `<button data-m="ref">${icon("headphones")} Nghe giọng mẫu gốc</button>` : ""}
      ${v.ref_sec > 15 && v.has_ref ? `<button data-m="opt">${icon("zap")} Tối ưu tốc độ tạo</button>` : ""}
      <button data-m="score">${icon("check")} ${v.sim_score != null ? "Chấm điểm lại độ giống" : "Chấm điểm độ giống"}</button>
      <button data-m="export">${icon("export")} Xuất giọng (mang sang máy khác)</button>
      <hr><button data-m="del" class="danger">${icon("trash")} Xóa giọng</button></div>`);
    card.appendChild(m);
    m.addEventListener("click", async (ev) => {
      const k = ev.target.closest("[data-m]")?.dataset.m;
      if (!k) return;
      m.remove();
      if (k === "rename") this.rename(v);
      if (k === "note") {
        const n = await promptDialog("Ghi chú cho giọng", "Ghi chú", v.note || "", { multiline: true });
        if (n != null) { await api.post(`/api/voices/${encodeURIComponent(v.name)}/update`, { note: n.trim() }); loadVoices(); }
      }
      if (k === "ref") quickPlay(voiceAudioUrl(v.name, "ref"));
      if (k === "opt") this.optimize(v);
      if (k === "export") this.exportVoices([v.name]);
      if (k === "reftext") this.editRef(v);
      if (k === "eq") this.editEq(v);
      if (k === "score") {
        try {
          const r = await api.post(`/api/voices/${encodeURIComponent(v.name)}/score`);
          toast("Đang chấm điểm độ giống (đọc thử rồi so với giọng thật)…");
          const j = await pollJob(r.job);
          if (j.status === "done") { toast(`“${v.name}”: giống ${j.result.score}% so với giọng thật`, "ok", 6000); loadVoices(); }
        } catch (er) { toast(er.message, "err", 7000); }
      }
      if (k === "del") {
        if (await confirmDialog("Xóa giọng", `Xóa giọng “${v.name}” khỏi thư viện? (Giọng được chuyển vào thư mục voices\\.da_xoa, có thể khôi phục thủ công.)`, "Xóa", true)) {
          try { await api.del(`/api/voices/${encodeURIComponent(v.name)}`); toast(`Đã xóa “${v.name}”`); loadVoices(); }
          catch (er) { toast(er.message, "err"); }
        }
      }
    });
    setTimeout(() => document.addEventListener("click", () => m.remove(), { once: true }), 0);
  },
  async rename(v) {
    const n = await promptDialog("Đổi tên giọng", "Tên mới", v.name);
    if (n == null || !n.trim() || n.trim() === v.name) return;
    try {
      const r = await api.post(`/api/voices/${encodeURIComponent(v.name)}/rename`, { new_name: n.trim() });
      toast(`Đã đổi tên thành “${r.name}”`);
      bus.emit("renamed", { old: v.name, name: r.name });
      if (pages.doc.picker && pages.doc.picker.value === v.name) pages.doc.picker.set(r.name);
      await loadVoices();
    } catch (e) { toast(e.message, "err"); }
  },
  async optimize(v) {
    if (!(await confirmDialog("Tối ưu tốc độ tạo", `Giọng mẫu của “${v.name}” dài ${Math.round(v.ref_sec)} giây. Phần mềm sẽ tự cắt còn ~10 giây ở chỗ ngắt nghỉ tự nhiên và phân tích lại (bản gốc vẫn được giữ). Mỗi lần tạo sau sẽ nhanh hơn rõ rệt.`, "Tối ưu"))) return;
    try {
      const r = await api.post(`/api/voices/${encodeURIComponent(v.name)}/optimize`);
      toast("Đang tối ưu giọng…");
      const j = await pollJob(r.job);
      if (j.status === "done") { toast(j.result.message, "ok", 6000); loadVoices(); }
    } catch (e) { toast(e.message, "err", 6000); }
  },
  async importFiles(files) {
    for (const f of files) {
      const fd = new FormData();
      fd.append("file", f);
      try {
        const r = await api.upload("/api/voices/import", fd);
        const parts = [];
        if (r.imported.length) parts.push(`Đã nhập ${r.imported.length} giọng: ${r.imported.join(", ")}`);
        if (r.skipped && r.skipped.length) parts.push(`Đã có sẵn (bỏ qua): ${r.skipped.join(", ")}`);
        toast(parts.join(" · "), "ok", 7000);
        if (r.errors && r.errors.length) toast(r.errors.join(" · "), "err", 9000);
      }
      catch (e) { toast(`${f.name}: ${e.message}`, "err", 6000); }
    }
    loadVoices();
  },
};

/* =====================================================================
   HANG DOI
   ===================================================================== */
const KIND_LABEL = { tts: "Đọc văn bản", batch: "Hàng loạt", clone: "Nhân bản", design: "Thiết kế", regen: "Tạo lại", asr: "Nhận dạng", save_voice: "Lưu giọng", optimize: "Tối ưu giọng", score: "Chấm điểm", move: "Chuyển thư mục" };
(function migrateGap() {
  try {
    if (LS.get("gapExactMigrated", false)) return;
    for (const k of ["docPause", "baSentPause"]) { const v = LS.get(k, null); if (v != null) LS.set(k, Math.round((Number(v) + 400) / 50) * 50); }
    LS.set("gapExactMigrated", true);
  } catch {}
})();
pages.queue = {
  init(root) {
    root.innerHTML = `
      <div class="page-head"><div><h1>Hàng đợi</h1><p>Các việc được xếp hàng và chạy lần lượt. Có thể thêm nhiều đợt hàng loạt rồi để máy chạy qua đêm.</p></div></div>
      <div class="card"><div class="row" style="gap:10px 16px;flex-wrap:wrap"><b>Khi tất cả chạy xong:</b><div id="quAfter" style="width:520px;max-width:100%"></div></div>
        <p class="small muted" style="margin:8px 0 0" id="quAfterHint"></p></div>
      <div id="quList" class="mt"></div>`;
    this.after = segmented([["none", "Không làm gì"], ["notify", "Báo cho tôi"], ["shutdown", "Tắt máy tính"], ["sleep", "Cho máy ngủ"]], state.status.after_done || "none", (v) => this.setAfter(v));
    $("#quAfter").appendChild(this.after);
    this.hint();
  },
  hint() {
    const v = this.after.value;
    $("#quAfterHint").textContent = {
      none: "Không làm gì thêm.",
      notify: "Hiện thông báo và phát âm báo khi chạy xong (giữ cửa sổ BAMBOO Voice mở hoặc thu nhỏ).",
      shutdown: "Máy tự tắt 2 phút sau khi việc cuối cùng chạy xong (có nút hủy). Chỉ áp dụng 1 lần, sau đó tự về “Không làm gì”.",
      sleep: "Máy tự chuyển sang chế độ ngủ 1 phút sau khi chạy xong. Chỉ áp dụng 1 lần.",
    }[v];
  },
  async setAfter(v) {
    if (v === "notify" && window.Notification && Notification.permission === "default") { try { await Notification.requestPermission(); } catch {} }
    if (v === "shutdown" && !(await confirmDialog("Tự tắt máy", "Khi tất cả việc trong hàng đợi chạy xong, máy tính sẽ tự tắt sau 2 phút. Hãy lưu các tài liệu đang mở khác. Đồng ý?", "Đồng ý", true))) { this.after.set(state.status.after_done || "none"); return; }
    try {
      const r = await api.post("/api/after-done", { mode: v });
      state.status.after_done = v;
      toast(r.warning || "Đã lưu lựa chọn", r.warning ? "ok" : "ok", r.warning ? 6000 : 2000);
    } catch (e) { toast(e.message, "err"); }
    this.hint();
  },
  show() { this.after.set(state.status.after_done || "none"); this.hint(); this.load(); clearInterval(this.timer); this.timer = setInterval(() => { if (currentPage === "queue") this.load(); else clearInterval(this.timer); }, 1500); },
  async load() {
    let jobs = [];
    try { jobs = await api.get("/api/jobs"); } catch { return; }
    if (this.busyMove) return;
    const box = $("#quList");
    const isActive = (j) => ["queued", "running", "paused"].includes(j.status);
    const active = jobs.filter(isActive);
    const done = jobs.filter((j) => !isActive(j)).slice(0, 15);
    const lanes = [["worker", "Hàng chính (GPU)"], ["side-worker", "Hàng phụ (lọc ồn trên CPU)"]];
    const row = (j, opt = {}) => {
      const st = { queued: ["", "Đang chờ"], running: ["p", "Đang chạy"], paused: ["warn", "Tạm dừng"], done: ["ok", "Xong"], error: ["err", "Lỗi"], cancelled: ["", "Đã hủy"] }[j.status] || ["", j.status];
      const q = j.status === "queued";
      const ctl = q ? `<div class="q-ctl">
          <button class="btn sm icon ghost" data-m="up" data-id="${j.id}" title="Lên 1 bậc" ${opt.first ? "disabled" : ""}>${icon("up")}</button>
          <button class="btn sm icon ghost" data-m="down" data-id="${j.id}" title="Xuống 1 bậc" ${opt.last ? "disabled" : ""}>${icon("down")}</button>
          ${opt.first ? "" : `<button class="btn sm ghost" data-m="top" data-id="${j.id}" title="Đưa lên đầu hàng chờ, chạy ngay sau tác vụ đang chạy">Lên đầu</button>`}
          ${opt.busy ? `<button class="btn sm primary-soft" data-m="now" data-id="${j.id}" title="Tạm dừng tác vụ đang chạy, chạy tác vụ này ngay; xong sẽ tự chạy tiếp tác vụ bị tạm dừng">${icon("zap")} Ưu tiên chạy ngay</button>` : ""}
        </div>` : "";
      return `<div class="qrow ${j.status === "paused" ? "paused" : ""} ${opt.nested ? "nested" : ""}">
        ${q ? `<span class="q-pos">${j.pos || ""}</span>` : `<span class="ico">${icon(j.kind === "batch" ? "layers" : j.kind === "clone" ? "mic" : j.status === "paused" ? "pause" : "wave")}</span>`}
        <div class="grow" style="min-width:0"><div class="row" style="gap:8px"><b class="ell">${esc(j.title || KIND_LABEL[j.kind] || j.kind)}</b><span class="badge ${st[0]}">${st[1]}</span>
          <span class="small muted">${esc(KIND_LABEL[j.kind] || "")}${j.elapsed && !q ? " · " + fmtClock(j.elapsed) : ""}</span></div>
          <div class="small muted ell">${esc(j.status === "error" ? j.error || "" : j.message || "")}</div>
          ${j.status === "running" || j.status === "paused" ? `<div class="pbar ${j.status === "paused" ? "paused" : ""}" style="margin-top:6px"><div style="width:${Math.max(3, (j.progress || 0) * 100)}%"></div></div>` : ""}</div>
        ${ctl}
        ${isActive(j) ? `<button class="btn sm ghost danger" data-c="${j.id}" data-t="${esc(j.title || "")}">${icon("x")} ${q ? "Bỏ" : "Hủy"}</button>` : ""}</div>`;
    };
    const laneHtml = ([lane, label]) => {
      const js = active.filter((j) => (j.lane || "worker") === lane);
      if (!js.length) return "";
      const running = js.filter((j) => j.status === "running");
      const paused = js.filter((j) => j.status === "paused").sort((x, y) => x.created - y.created);
      const queued = js.filter((j) => j.status === "queued").sort((x, y) => (x.pos || 99) - (y.pos || 99));
      const busy = running.length > 0;
      return `<div class="q-lane"><div class="q-lane-h">${esc(label)}</div>
        ${running.map((j) => row(j, { nested: paused.length > 0 })).join("")}
        ${paused.length ? `<div class="q-sub">Tạm dừng, sẽ tự chạy tiếp khi tác vụ ưu tiên xong</div>${paused.reverse().map((j) => row(j)).join("")}` : ""}
        ${queued.length ? `<div class="q-sub">Đang chờ, chạy theo thứ tự từ trên xuống</div>${queued.map((j, i) => row(j, { first: i === 0, last: i === queued.length - 1, busy })).join("")}` : ""}
      </div>`;
    };
    const lanesHtml = lanes.map(laneHtml).join("");
    box.innerHTML = `<div class="card"><div class="card-title">Đang chạy & chờ <span class="sub">(${active.length})</span>
        <i class="info-i" tabindex="0" data-tip="Đổi thứ tự bằng các nút ▲ ▼ hoặc 'Lên đầu'. 'Ưu tiên chạy ngay' sẽ tạm dừng tác vụ đang chạy ở điểm dừng an toàn kế tiếp (xong câu / đoạn đang làm, phần đã làm được giữ nguyên), chạy tác vụ được ưu tiên, xong thì tự chạy tiếp tác vụ cũ từ đúng chỗ đã dừng.">${icon("info")}</i></div>
        ${lanesHtml || `<div class="small muted">Không có việc nào đang chạy. Thêm đợt mới ở mục <a href="#/batch">Tạo hàng loạt</a> — bấm “Chạy” khi đang có đợt khác chạy sẽ tự xếp hàng.</div>`}</div>
      ${done.length ? `<div class="card"><div class="card-title">Gần đây</div>${done.map((j) => row(j)).join("")}</div>` : ""}`;
    box.onclick = async (e) => {
      const b = e.target.closest("[data-c]");
      if (b) { if (await cancelJob({ id: b.dataset.c, title: b.dataset.t || "" })) this.load(); return; }
      const m = e.target.closest("[data-m]");
      if (m && !m.disabled) {
        this.busyMove = true;
        try {
          await api.post(`/api/jobs/${m.dataset.id}/move`, { to: m.dataset.m });
          if (m.dataset.m === "now") toast("Tác vụ đang chạy sẽ tạm dừng ở điểm dừng an toàn kế tiếp để chạy tác vụ này, xong sẽ tự chạy tiếp.", "ok", 6000);
        } catch (er) { toast(er.message, "err"); }
        this.busyMove = false;
        this.load();
      }
    };
  },
};

/* =====================================================================
   LICH SU
   ===================================================================== */
pages.history = {
  init(root) {
    root.innerHTML = `
      <div class="page-head"><div><h1>Lịch sử</h1><p>Tất cả file đã tạo, lưu trong thư mục <b>outputs</b>.</p></div>
        <div class="actions"><button class="btn" id="hsFolder">${icon("folder")} Mở thư mục kết quả</button>
          <button class="btn danger" id="hsClear">${icon("trash")} Xoá toàn bộ lịch sử</button></div></div>
      <div class="toolbar"><div class="search">${icon("search")}<input class="input" id="hsQ" placeholder="Tìm theo nội dung hoặc tên giọng…"></div>
        <button class="btn ghost" id="hsReload">${icon("refresh")} Làm mới</button></div>
      <div id="hsList"></div>`;
    $("#hsFolder").onclick = () => openFolder("outputs");
    $("#hsReload").onclick = () => this.load();
    $("#hsClear").onclick = () => this.clearAll();
    $("#hsQ").addEventListener("input", debounce(() => this.load(), 250));
  },
  show() { this.load(); },
  async clearAll() {
    let all;
    try { all = await api.get("/api/history?q="); } catch (e) { toast(e.message, "err"); return; }
    if (!all.length) { toast("Lịch sử đang trống"); return; }
    const files = all.filter((i) => i.type === "single").length, other = all.length - files;
    const parts = [files && `${files} file giọng`, other && `${other} bản đọc văn bản / lô hàng loạt`].filter(Boolean).join(" và ");
    if (!(await confirmDialog("Xoá toàn bộ lịch sử?", `Xoá vĩnh viễn ${parts} trong thư mục outputs. Không thể khôi phục. Thư viện giọng và kết quả Lọc ồn không bị ảnh hưởng.`, "Xoá toàn bộ", true))) return;
    try {
      document.querySelectorAll("#hsList audio").forEach((a) => { try { a.pause(); } catch {} });
      const r = await api.post("/api/history/clear", {});
      toast(`Đã xoá ${r.deleted} mục`);
    } catch (e) { toast(e.message, "err"); }
    this.load();
  },
  async load() {
    const list = $("#hsList");
    let items;
    try { items = await api.get("/api/history?q=" + encodeURIComponent($("#hsQ").value)); }
    catch (e) { list.innerHTML = `<div class="banner err">${esc(e.message)}</div>`; return; }
    if (!items.length) {
      list.innerHTML = `<div class="card empty"><span class="big-ico">${icon("clock")}</span><b>${$("#hsQ").value ? "Không tìm thấy kết quả" : "Chưa có file nào"}</b>Các file giọng nói bạn tạo sẽ hiện ở đây.</div>`;
      return;
    }
    list.innerHTML = "";
    let lastDay = null;
    const wrap = h(`<div class="hlist"></div>`);
    list.appendChild(wrap);
    for (const it of items) {
      const d = dayLabel(it.time);
      if (d !== lastDay) { wrap.appendChild(h(`<div class="day">${esc(d)}</div>`)); lastDay = d; }
      wrap.appendChild(it.type === "batch" ? this.batchItem(it) : it.type === "project" ? this.projectItem(it) : this.singleItem(it));
    }
  },
  projectItem(it) {
    const el = h(`<div class="hitem"><span class="ico">${icon("type")}</span>
      <div><div class="txt" title="${esc(it.text)}">${esc(it.text)}</div>
        <div class="sub"><span>${esc(it.voice || "Giọng tự động")}</span><span>${it.count} câu${it.edits ? ` · đã sửa ${it.edits} lần` : ""}</span><span>${esc(fmtWhen(it.time))}</span>
        <a href="#" data-a="edit">Xem chi tiết</a></div></div>
      <div class="pl"></div>
      <div class="acts"><button class="btn sm icon ghost" data-a="edit" title="Xem chi tiết: mở trong Đọc văn bản với toàn bộ nội dung và thẻ cảm xúc">${icon("eye")}</button>
        <button class="btn sm icon ghost" data-a="folder" title="Mở thư mục">${icon("folder")}</button>
        <button class="btn sm icon ghost" data-a="dl" title="Tải về">${icon("download")}</button>
        <button class="btn sm icon ghost danger" data-a="del" title="Xóa">${icon("trash")}</button></div></div>`);
    if (it.file) $(".pl", el).appendChild(new Player(fileUrl(it.file), { small: true, duration: it.duration }).el);
    el.addEventListener("click", async (e) => {
      const a = e.target.closest("[data-a]")?.dataset.a;
      if (!a) return;
      e.preventDefault();
      if (a === "edit") {
        try {
          const p = await api.get(`/api/project/${encodeURIComponent(it.id)}`);
          go("doc");
          setTimeout(() => pages.doc.openProject(p), 40);
        } catch (er) { toast(er.message, "err"); }
      }
      if (a === "folder") openFolder("outputs/" + it.id);
      if (a === "dl") download(`/api/project/${encodeURIComponent(it.id)}/export?fmt=${it.file && it.file.endsWith(".mp3") ? "mp3" : "wav"}`);
      if (a === "del" && await confirmDialog("Xóa bản ghi", "Xóa bản ghi này cùng tất cả các câu đã tạo?", "Xóa", true)) {
        await api.post("/api/history/delete", { ids: [it.id] }); el.remove();
      }
    });
    return el;
  },
  singleItem(it) {
    const mode = { clone: "Nhân bản", design: "Thiết kế", auto: "Tự động", emotion: "Giọng cảm xúc", editor: "Sửa âm thanh" }[it.mode] || "";
    const el = h(`<div class="hitem"><span class="ico">${icon("wave")}</span>
      <div><div class="txt" title="${esc(it.text)}">${esc(it.text)}</div>
        <div class="sub"><span>${esc(it.voice || mode || "—")}${it.mode === "emotion" ? " · cảm xúc" : ""}</span><span>${esc(fmtWhen(it.time))}</span>${it.elapsed ? `<span>tạo trong ${esc(fmtSec(it.elapsed))}</span>` : ""}</div></div>
      <div class="pl"></div>
      <div class="acts"><button class="btn sm icon ghost" data-a="reuse" title="Dùng lại nội dung & giọng này">${icon("refresh")}</button>
        <button class="btn sm icon ghost" data-a="folder" title="Mở vị trí file">${icon("folder")}</button>
        <button class="btn sm icon ghost" data-a="dl" title="Tải về">${icon("download")}</button>
        <button class="btn sm icon ghost danger" data-a="del" title="Xóa">${icon("trash")}</button></div></div>`);
    $(".pl", el).appendChild(new Player(fileUrl(it.file), { small: true, duration: it.duration }).el);
    el.addEventListener("click", async (e) => {
      const a = e.target.closest("[data-a]")?.dataset.a;
      if (a === "dl") download(fileUrl(it.file, true));
      if (a === "folder") openFolder(it.file);
      if (a === "reuse" && it.mode === "emotion") { go("doc"); setTimeout(() => pages.doc.reuse && pages.doc.reuse(it), 60); return; }
      if (a === "reuse") {
        go("doc");
        setTimeout(() => {
          $("#docText").value = it.text; $("#docText").dispatchEvent(new Event("input"));
          if (it.voice && findVoice(it.voice)) pages.doc.picker.set(it.voice); else if (!it.voice) pages.doc.picker.set(AUTO);
          if (it.speed) { $("#docSpeed").value = it.speed; $("#docSpeed").dispatchEvent(new Event("input")); }
          if (it.language != null) $("#docLang").value = it.language;
        }, 30);
      }
      if (a === "del" && await confirmDialog("Xóa file", "Xóa vĩnh viễn file âm thanh này?", "Xóa", true)) {
        await api.post("/api/history/delete", { ids: [it.id] }); el.remove();
      }
    });
    return el;
  },
  batchItem(it) {
    const el = h(`<div class="hitem"><span class="ico b">${icon("layers")}</span>
      <div><div class="txt"><b>${esc(it.title)}</b></div>
        <div class="sub"><span>${it.ok}/${it.count} đoạn</span><span>${esc(fmtSec(it.duration))}</span><span>${esc(fmtWhen(it.time))}</span>
        <a href="#" data-a="detail">Xem chi tiết</a></div></div>
      <div class="pl"></div>
      <div class="acts"><button class="btn sm icon ghost" data-a="folder" title="Mở thư mục">${icon("folder")}</button>
        <button class="btn sm icon ghost" data-a="zip" title="Tải tất cả (.zip)">${icon("download")}</button>
        <button class="btn sm icon ghost danger" data-a="del" title="Xóa cả đợt">${icon("trash")}</button></div></div>`);
    if (it.merged) $(".pl", el).appendChild(new Player(fileUrl(it.merged), { small: true, duration: it.duration }).el);
    else $(".pl", el).innerHTML = `<span class="small muted">Không ghép file</span>`;
    el.addEventListener("click", async (e) => {
      const a = e.target.closest("[data-a]")?.dataset.a;
      if (!a) return;
      e.preventDefault();
      if (a === "folder") openFolder("outputs/" + it.id);
      if (a === "zip") download(`/api/batch/${encodeURIComponent(it.id)}/zip`);
      if (a === "del" && await confirmDialog("Xóa đợt hàng loạt", `Xóa toàn bộ ${it.count} file của đợt “${it.title}”?`, "Xóa", true)) {
        await api.post("/api/history/delete", { ids: [it.id] }); el.remove();
      }
      if (a === "detail") {
        const old = $(".hdetail", el);
        if (old) { old.remove(); return; }
        const m = await api.get(`/api/history/batch/${encodeURIComponent(it.id)}`);
        const det = h(`<div class="hdetail"></div>`);
        (m.items || []).forEach((x, i) => {
          const r = h(`<div class="r"><span class="muted">${i + 1}</span><span title="${esc(x.text)}">${esc(x.text.slice(0, 120))} <span class="muted small">· ${esc(x.voice === AUTO ? "Tự động" : x.voice)}</span></span><span class="p"></span></div>`);
          if (x.file) $(".p", r).appendChild(new Player(fileUrl(x.file), { small: true, duration: x.duration }).el);
          else $(".p", r).innerHTML = `<span class="badge err">Lỗi</span>`;
          det.appendChild(r);
        });
        el.appendChild(det);
      }
    });
    return el;
  },
};

/* =====================================================================
   CAI DAT
   ===================================================================== */
pages.settings = {
  init(root) {
    const st = state.settings;
    root.innerHTML = `
      <div class="page-head"><div><h1>Cài đặt</h1><p>Các thay đổi được lưu tự động.</p></div></div>
      <div class="set-grid">
        <div class="stack">
          <div class="card"><div class="card-title">${icon("gear")} Mặc định khi tạo giọng</div>
            <div class="field"><label>Ngôn ngữ</label><select class="input" id="stLang">${languageOptions(st.language)}</select></div>
            <div class="field"><label>Câu đọc thử mặc định</label><textarea class="input" id="stPreview" rows="2"></textarea></div>
            <div class="field">${switchRow("stTrim", "Tự rút gọn giọng mẫu dài khi nhân bản", "Giọng mẫu > 15 giây được cắt còn ~10 giây", st.auto_trim)}</div>
            <div class="field">${switchRow("stSim", "Chấm điểm % giống khi nhân bản giọng", "So với dấu vân giọng thật (lần đầu tải mô hình chấm điểm ~400 MB)", st.check_similarity !== false)}</div>
            <div class="field"><label>Chất giọng mặc định</label><div id="stTone"></div></div>
            <p class="small muted" style="margin:4px 0 0">Mọi giọng đọc tạo bằng model Drama-3, chất lượng Chuẩn, file WAV.</p>
          </div>
          <div class="card"><div class="card-title">${icon("sparkles")} Model Drama-3 (giọng cảm xúc)</div><div id="stDrama"><div class="small muted">Đang kiểm tra…</div></div></div>
          <div class="card"><div class="card-title">${icon("file")} Phụ đề</div>
            <div class="field"><label>Số dòng mỗi lần hiện</label><div id="stSubLines"></div></div>
            <div class="field"><label>Số từ tối đa mỗi dòng</label><input class="input" type="number" min="1" max="20" id="stSubWords" value="${st.sub_words || 7}" style="width:120px">
              <span class="hint">Áp dụng cho phụ đề của Đọc văn bản và Tạo hàng loạt. Ngắt theo cụm nghĩa, ưu tiên dấu phẩy, dấu chấm, không tách đôi từ ghép, tên riêng.</span></div>
            <div class="field"><label>Định dạng mặc định</label><div id="stSubFmt"></div></div>
          </div>
          <div class="card"><div class="card-title">${icon("denoise")} Khử ồn giọng mẫu</div>
            <div class="field"><label>Mô hình khi bật “Khử ồn giọng mẫu” lúc nhân bản giọng</label><div id="stDnEngine"></div>
              <span class="hint">HarmoChrono: nhẹ (~27–92 MB), chạy CPU, không chiếm GPU, giữ chất giọng gốc. Sidon: phục hồi mạnh hơn với bản ghi rất kém nhưng nặng (~1 GB) và có thể làm đổi màu giọng.</span></div>
            <div class="field"><label>Mô hình lọc</label><div id="stDnModel"></div></div>
            <div class="field"><label style="display:flex;justify-content:space-between">Mức lọc <b id="stDnLevelV">${st.denoise_level ?? 100}%</b></label>
              <input type="range" id="stDnLevel" min="40" max="100" step="5" value="${st.denoise_level ?? 100}" style="width:100%;accent-color:var(--primary)"></div>
          </div>
          <div class="card"><div class="card-title">${icon("type")} Đọc số tiếng Việt</div>
            <div class="field">${switchRow("stNorm", "Tự chuyển số, ngày, giờ, đơn vị thành chữ", "", st.normalize)}</div>
            <div class="field"><label>Hàng nghìn</label><div id="stThousand"></div></div>
            <div class="field"><label>Số có hàng chục bằng 0 (105)</label><div id="stOdd"></div></div>
            <div class="field"><label>Thử ngay</label><input class="input" id="stTest" value="Giá 1.250.000đ, giảm 15% đến 17h30 ngày 12/3/2026. Gọi 0901 234 567.">
              <div class="preview-text" id="stTestOut"></div></div>
          </div>
          <div class="card"><div class="card-title">${icon("layers")} Tạo hàng loạt</div>
            <div class="field"><label>Khoảng nghỉ mặc định khi ghép file (ms)</label><input class="input" type="number" id="stPause" min="0" max="5000" step="100"></div>
          </div>
        </div>
        <div class="stack">
          <div class="card"><div class="card-title">${icon("book")} Từ điển phát âm ${infoIcon("Thay từ viết tắt, mã sản phẩm, tên riêng bằng cách đọc đúng. Ví dụ: ATT98 → A tê tê chín tám, Freeship → Phờ ri síp. Không phân biệt chữ hoa/thường, chỉ thay khi trùng nguyên từ.")}</div>
            <div id="stDict"></div>
            <div class="row mt-s"><button class="btn sm" id="stDictAdd">${icon("plus")} Thêm từ</button><span class="grow"></span>
              <button class="btn sm primary" id="stDictSave">${icon("save")} Lưu từ điển</button></div>
            <div id="stSuggest"></div>
          </div>
          <div class="card" id="stStorage"><div class="card-title">${icon("folder")} Dung lượng ổ đĩa
              <span class="grow"></span><button class="btn sm ghost" id="stStoreRefresh">${icon("refresh")} Tính lại</button></div>
            <div id="stStoreBody"><div class="row small muted"><span class="spin"></span> Đang tính dung lượng…</div></div></div>
          <div class="card"><div class="card-title">${icon("sun")} Giao diện</div><div id="stTheme"></div></div>
          <div class="card"><div class="card-title">${icon("download")} Cập nhật phần mềm</div><div id="stUpd"><div class="row small muted"><span class="spin"></span> Đang kiểm tra…</div></div></div>
          <div class="card"><div class="card-title">${icon("info")} Thông tin</div>
            <div class="kv"><span>Phiên bản</span><b>BAMBOO Voice ${esc(state.meta.version)}</b>
              <span>Thiết bị</span><b id="stDev">${esc(state.status.device || "")}</b>
              <span>Thư mục dữ liệu</span><code>${esc(state.meta.data_dir)}</code></div>
            <div class="row mt"><button class="btn sm" data-o="voices">${icon("folder")} Thư mục giọng</button>
              <button class="btn sm" data-o="outputs">${icon("folder")} Thư mục kết quả</button><button class="btn sm" data-o="data">${icon("folder")} Thư mục cài đặt</button></div>
            <p class="small muted" style="margin:10px 0 0">Đọc giọng: Fish Audio Drama-3 qua Orbiq Engine · Nhân bản & phân tích giọng: OmniVoice (k2-fsa, Apache-2.0) · Nhận dạng lời: Whisper large-v3-turbo.</p>
          </div>
        </div>
      </div>`;
    const save = debounce(() => this.save(), 400);
    this.renderUpdate();
    this.drama = new DramaSetup($("#stDrama"), { manage: true });
    this.th = segmented([["nghìn", "nghìn (một nghìn)"], ["ngàn", "ngàn (một ngàn)"]], st.thousand, () => { save(); this.test(); }); $("#stThousand").appendChild(this.th);
    this.od = segmented([["lẻ", "lẻ (một trăm lẻ năm)"], ["linh", "linh (một trăm linh năm)"]], st.odd, () => { save(); this.test(); }); $("#stOdd").appendChild(this.od);
    this.theme = segmented([["light", "Sáng"], ["dark", "Tối"]], st.theme, (v) => { applyTheme(v); save(); }); $("#stTheme").appendChild(this.theme);
    this.subLines = segmented([["line1", "1 dòng"], ["line2", "2 dòng"], ["line3", "3 dòng"]], st.sub_lines || "line1", save); $("#stSubLines").appendChild(this.subLines);
    this.subFmt = segmented([["srt", ".srt"], ["vtt", ".vtt"], ["ass", ".ass"]], st.sub_format || "srt", save); $("#stSubFmt").appendChild(this.subFmt);
    $("#stSubWords").addEventListener("change", save);
    this.dnEngine = segmented([["harmo", "Lọc ồn (khuyên dùng)"], ["sidon", "Sidon"]], st.denoise_engine || "harmo", save); $("#stDnEngine").appendChild(this.dnEngine);
    this.dnModel = segmented([["moss", "MossFormer2 (mạnh nhất, GPU)"], ["max", "Harmo FP32"], ["pro", "Harmo INT8"], ["base", "Nhanh"]], st.denoise_model || "max", save); $("#stDnModel").appendChild(this.dnModel);
    $("#stDnLevel").oninput = (e) => { $("#stDnLevelV").textContent = e.target.value + "%"; };
    $("#stDnLevel").addEventListener("change", save);
    this.toneDef = segmented([["natural", "Tự nhiên"], ["warm", "Ấm hơn"], ["bright", "Sáng hơn"]], st.tone || "natural", save); $("#stTone").appendChild(this.toneDef);
    $("#stPreview").value = st.preview_text;
    $("#stPause").value = st.pause_ms;
    ["stLang", "stPreview", "stPause", "stTrim", "stNorm", "stSim"].forEach((id) => { $("#" + id).addEventListener("input", save); $("#" + id).addEventListener("change", save); });
    $("#stNorm").addEventListener("change", () => this.test());
    $("#stTest").addEventListener("input", debounce(() => this.test(), 300));
    $$("[data-o]", root).forEach((b) => { b.onclick = () => openFolder(b.dataset.o); });
    this.dict = (state.meta.dictionary || []).slice();
    this.renderDict();
    $("#stDictAdd").onclick = () => { this.readDict(); this.dict.push({ from: "", to: "" }); this.renderDict(); $$("#stDict input").slice(-2)[0].focus(); };
    $("#stDictSave").onclick = () => this.saveDict();
    this.test();
  },
  renderDict() {
    const box = $("#stDict");
    box.innerHTML = this.dict.length ? this.dict.map((d, i) => `<div class="dict-row" data-i="${i}"><input class="input sm" data-k="from" value="${esc(d.from)}" placeholder="Chữ viết">
      <span class="arr">→</span><input class="input sm" data-k="to" value="${esc(d.to)}" placeholder="Cách đọc"><button class="btn sm icon ghost" data-del="${i}">${icon("x")}</button></div>`).join("")
      : `<div class="small muted">Chưa có từ nào.</div>`;
    hydrateIcons(box);
    $$("[data-del]", box).forEach((b) => { b.onclick = () => { this.readDict(); this.dict.splice(+b.dataset.del, 1); this.renderDict(); }; });
  },
  readDict() {
    this.dict = $$("#stDict .dict-row").map((r) => ({ from: $("[data-k=from]", r).value, to: $("[data-k=to]", r).value }));
  },
  async saveDict() {
    this.readDict();
    try {
      const r = await api.post("/api/dictionary", { entries: this.dict });
      this.dict = r.dictionary; state.meta.dictionary = r.dictionary; this.renderDict(); this.test();
      toast(`Đã lưu từ điển (${r.dictionary.length} từ)`);
    } catch (e) { toast(e.message, "err"); }
  },
  async save() {
    const data = {
      language: $("#stLang").value, preview_text: $("#stPreview").value.trim() || state.settings.preview_text,
      auto_trim: $("#stTrim").checked, normalize: $("#stNorm").checked, thousand: this.th.value, odd: this.od.value,
      pause_ms: Number($("#stPause").value) || 0, theme: this.theme.value,
      check_similarity: $("#stSim").checked,
      tone: this.toneDef.value, sub_lines: this.subLines.value, sub_format: this.subFmt.value,
      denoise_engine: this.dnEngine.value, denoise_model: this.dnModel.value, denoise_level: Number($("#stDnLevel").value),
      sub_words: Math.max(1, Math.min(20, Number($("#stSubWords").value) || 7)), auto_delete_days: Number($("#stAutoDel")?.value ?? state.settings.auto_delete_days ?? 0),
    };
    try { const r = await api.post("/api/settings", data); state.settings = r.settings; toast("Đã lưu cài đặt", "ok", 1500); }
    catch (e) { toast(e.message, "err"); }
  },
  async test() {
    try {
      await sleep(450);
      const r = await api.post("/api/normalize", { text: $("#stTest").value, language: "vi", normalize: $("#stNorm").checked });
      $("#stTestOut").textContent = r.text;
    } catch {}
  },
  show() { if ($("#stDev")) $("#stDev").textContent = state.status.device || ""; this.loadStorage(); this.loadSuggest(); },
  async loadSuggest() {
    const box = $("#stSuggest");
    if (!box) return;
    let list = [];
    try { list = await api.get("/api/dict-suggest"); } catch {}
    if (!list.length) { box.innerHTML = ""; return; }
    box.innerHTML = `<div class="sugg"><div class="lbl">${icon("alert")} Từ hay bị AI đọc thiếu — nên thêm cách đọc vào từ điển</div>
      ${list.map((x) => `<div class="row sg" data-w="${esc(x.word)}"><b class="grow">“${esc(x.word)}”</b><span class="small muted">${x.count} lần</span>
        <button class="btn sm" data-sg="add">${icon("plus")} Thêm cách đọc</button><button class="btn sm ghost" data-sg="ign" title="Bỏ qua từ này">${icon("x")}</button></div>`).join("")}</div>`;
    hydrateIcons(box);
    box.onclick = async (e) => {
      const b = e.target.closest("[data-sg]");
      if (!b) return;
      const w = b.closest("[data-w]").dataset.w;
      if (b.dataset.sg === "ign") { await api.post("/api/dict-suggest/ignore", { word: w }); this.loadSuggest(); return; }
      const how = await promptDialog(`Cách đọc cho “${w}”`, "Viết lại theo cách đọc (VD: tách dấu, thêm dấu phẩy, viết số thành chữ)", w,
        { okText: "Thêm vào từ điển", hint: "Mẹo: chữ hay bị nuốt thường đọc rõ hơn khi tách ra, ví dụ “sô pha” → “sô-pha”, “ATT98” → “A tê tê chín tám”." });
      if (how == null || !how.trim()) return;
      this.readDict();
      this.dict.push({ from: w, to: how.trim() });
      this.renderDict();
      await this.saveDict();
      this.loadSuggest();
    };
  },
  async loadStorage() {
    const body = $("#stStoreBody");
    if (!body) return;
    $("#stStoreRefresh").onclick = () => { body.innerHTML = `<div class="row small muted"><span class="spin"></span> Đang tính dung lượng…</div>`; this.loadStorage(); };
    let d;
    try { d = await api.get("/api/storage"); } catch (e) { body.innerHTML = `<div class="small" style="color:var(--err)">${esc(e.message)}</div>`; return; }
    const gb = (b) => b >= 1e9 ? (b / 1e9).toFixed(1).replace(".", ",") + " GB" : b >= 1e6 ? Math.round(b / 1e6) + " MB" : Math.round(b / 1e3) + " KB";
    const onC = /^c:/i.test(d.out_dir);
    const cleanable = (d.items.find((x) => x.key === "cache")?.size || 0) + d.temp + d.old_versions + (d.items.find((x) => x.key === "webview")?.size || 0) * 0.6;
    body.innerHTML = `
      ${d.disks.map((k) => `<div class="small" style="margin-bottom:6px">Ổ <b>${esc(k.drive)}</b>: còn trống <b>${gb(k.free)}</b> / ${gb(k.total)}
        <div class="pbar" style="margin-top:4px"><div style="width:${Math.round((1 - k.free / k.total) * 100)}%"></div></div></div>`).join("")}
      <div class="stab">${d.items.map((x) => `<div><span>${esc(x.label)}</span><b>${gb(x.size)}</b></div>`).join("")}
        <div><span>Bản cũ của các câu đã tạo lại</span><b>${gb(d.old_versions)}</b></div></div>
      <div class="field mt"><label>Thư mục lưu kết quả ${state.meta.platform === "mac" ? "" : onC ? `<span class="badge warn">đang ở ổ C</span>` : `<span class="badge ok">không dùng ổ C</span>`}</label>
        <div class="small muted" style="word-break:break-all">${esc(d.out_dir)}</div>
        <span class="hint">Đây là phần duy nhất lớn dần theo thời gian. Model và thư viện có dung lượng cố định.${state.meta.platform === "mac" ? " Có thể chọn ổ cứng gắn ngoài (thư mục trong /Volumes)." : ""}</span>
        <div class="row mt-s">${d.drives.filter((x) => !/^c/i.test(x.drive)).map((x) => `<button class="btn sm" data-drive="${esc(x.drive)}">Ổ ${esc(state.meta.platform === "mac" ? x.drive.replace(/^\/Volumes\//, "") : x.drive)} (trống ${gb(x.free)})</button>`).join("")}</div>
        <div class="row mt-s"><input class="input grow" id="stOutDir" placeholder="${state.meta.platform === "mac" ? "VD: /Volumes/Ổ ngoài/OmniVoice-KetQua" : "VD: D:\\OmniVoice-KetQua"}">
          <button class="btn primary" id="stMove">Chuyển</button></div>
        <label class="switch mt-s"><input type="checkbox" id="stMoveOld" checked><span class="tr"></span><span class="txt">Chuyển luôn các file đã tạo trước đây sang thư mục mới</span></label>
      </div>
      <div class="field"><label>Tự xóa kết quả cũ</label>
        <select class="input" id="stAutoDel">${[[0, "Không bao giờ"], [30, "Cũ hơn 30 ngày"], [60, "Cũ hơn 60 ngày"], [90, "Cũ hơn 90 ngày"], [180, "Cũ hơn 180 ngày"]].map(([v, l]) => `<option value="${v}" ${Number(state.settings.auto_delete_days || 0) === v ? "selected" : ""}>${l}</option>`).join("")}</select>
        <span class="hint">Giọng trong thư viện không bao giờ bị xóa tự động.</span></div>
      <div class="row mt"><button class="btn" id="stClean">${icon("trash")} Dọn dẹp ngay (giải phóng ~${gb(cleanable)})</button></div>
      <p class="small muted" style="margin:8px 0 0">Dọn dẹp xóa: bộ nhớ tạm của lần cài đặt, file tạm, bộ nhớ đệm cửa sổ, nhật ký và các bản cũ không dùng của những câu đã tạo lại. Không ảnh hưởng giọng đã lưu và các file kết quả.</p>
      <div class="slim-box mt" id="stSlim"><div class="row small muted"><span class="spin"></span> Đang kiểm tra phần không dùng…</div></div>`;
    hydrateIcons(body);
    this.loadSlim(gb);
    $$("[data-drive]", body).forEach((b) => { b.onclick = () => { $("#stOutDir").value = b.dataset.drive + (state.meta.platform === "mac" ? "/OmniVoice-KetQua" : "\\OmniVoice-KetQua"); }; });
    $("#stAutoDel").onchange = () => this.save();
    $("#stMove").onclick = async () => {
      const path = $("#stOutDir").value.trim();
      if (!path) return toast("Hãy chọn ổ hoặc nhập thư mục mới", "err");
      if (!(await confirmDialog("Đổi thư mục lưu kết quả", `Từ nay file tạo ra sẽ lưu vào:\n${path}${$("#stMoveOld").checked ? "\n\nCác file cũ sẽ được chuyển sang (có thể mất vài phút)." : ""}`, "Chuyển"))) return;
      try {
        const r = await api.post("/api/storage/move", { path, move_old: $("#stMoveOld").checked });
        toast("Đang chuyển thư mục…");
        const j = await pollJob(r.job);
        if (j.status === "done") { toast(`Đã chuyển xong (${j.result.moved} mục). Kết quả mới sẽ lưu ở ${j.result.out_dir}`, "ok", 6000); state.settings.output_dir = j.result.out_dir; this.loadStorage(); }
      } catch (e) { toast(e.message, "err", 7000); }
    };
    $("#stClean").onclick = async () => {
      if (!(await confirmDialog("Dọn dẹp", "Xóa bộ nhớ tạm, nhật ký và các bản cũ không dùng của những câu đã tạo lại? Giọng đã lưu và các file kết quả được giữ nguyên.", "Dọn dẹp"))) return;
      try {
        const r = await api.post("/api/storage/clean", { what: ["cache", "temp", "versions", "logs", "webview"] });
        toast(`Đã giải phóng ${gb(r.freed)}`);
        this.loadStorage();
      } catch (e) { toast(e.message, "err"); }
    };
  },
  async renderUpdate(force) {
    const box = $("#stUpd");
    if (!box) return;
    let u;
    try { u = force ? await api.post("/api/update/check", {}) : await api.get("/api/update"); } catch (e) { box.innerHTML = `<p class="small muted">${esc(e.message)}</p>`; return; }
    state.update = u;
    const when = u.last_check ? new Date(u.last_check * 1000).toLocaleString("vi-VN") : "chưa kiểm tra";
    const lv = u.latest && u.latest.version;
    box.innerHTML = `<div class="kv"><span>Đang dùng</span><b>${esc(u.current)}</b>
        <span>Bản mới nhất</span><b>${lv ? esc(lv) : "—"}${u.available ? ` <span class="badge ok2">có bản mới</span>` : lv ? ` <span class="small muted">(đã là bản mới nhất)</span>` : ""}</b>
        <span>Kiểm tra lần cuối</span><span>${esc(when)}</span></div>
      ${u.error ? `<p class="small" style="color:var(--err);margin:8px 0 0">${icon("alert")} ${esc(u.error)}</p>` : ""}
      <div class="row mt">
        <button class="btn sm" id="stUpdCheck">${icon("refresh")} Kiểm tra ngay</button>
        ${u.available ? `<button class="btn sm primary" id="stUpdGo">${icon("download")} Cập nhật lên ${esc(lv)}</button>` : ""}
        ${u.has_prev ? `<button class="btn sm ghost" id="stUpdBack">${icon("undo")} Quay về bản trước${u.prev_version ? ` (${esc(u.prev_version)})` : ""}</button>` : ""}
      </div>
      <div class="sw-row mt-s"><label class="switch"><input type="checkbox" id="stUpdAuto" ${u.auto ? "checked" : ""}><span></span></label>
        <span>Tự kiểm tra bản mới (khi mở và mỗi 6 giờ)</span></div>
      <details class="mt-s"><summary class="small muted">Nguồn cập nhật</summary>
        <div class="field mt-s"><label>Repo GitHub</label><input class="input" id="stUpdRepo" placeholder="PhamTienThao/bamboo-voice" value="${esc((state.settings.update_repo || ""))}">
          <span class="hint">Để trống là dùng ${esc(u.repo)}.</span></div>
        <div class="field"><label>Mã truy cập GitHub (chỉ cần nếu repo riêng tư)</label><input class="input" type="password" id="stUpdTok" value="${esc(state.settings.update_token || "")}" autocomplete="off"></div>
      </details>`;
    hydrateIcons(box);
    $("#stUpdCheck").onclick = async () => { $("#stUpdCheck").disabled = true; await this.renderUpdate(true); const x = state.update; if (x && !x.error) toast(x.available ? `Có bản mới ${x.latest.version}` : "Bạn đang dùng bản mới nhất", "ok"); };
    if ($("#stUpdGo")) $("#stUpdGo").onclick = () => openUpdateDialog(u);
    if ($("#stUpdBack")) $("#stUpdBack").onclick = async () => {
      if (!(await confirmDialog("Quay về bản trước", `Đưa BAMBOO Voice về bản ${u.prev_version || "trước"} rồi khởi động lại? Giọng, file đã tạo và cài đặt không bị ảnh hưởng.`, "Quay về"))) return;
      try { await api.post("/api/update/rollback", {}); waitRestart("Đang quay về bản trước…"); } catch (e) { toast(e.message, "err"); }
    };
    const saveSrc = debounce(async () => {
      try {
        const r = await api.post("/api/settings", { update_repo: $("#stUpdRepo").value.trim(), update_token: $("#stUpdTok").value.trim(), update_auto: $("#stUpdAuto").checked });
        state.settings = r.settings;
      } catch (e) { toast(e.message, "err"); }
    }, 500);
    $("#stUpdAuto").onchange = saveSrc; $("#stUpdRepo").oninput = saveSrc; $("#stUpdTok").oninput = saveSrc;
  },
  async loadSlim(gb) {
    const box = $("#stSlim");
    if (!box) return;
    let d;
    try { d = await api.get("/api/storage/slim"); } catch (e) { box.innerHTML = ""; return; }
    const now = d.groups.filter((g) => g.size > 0 && g.key !== "fp16");
    const fp = d.groups.find((g) => g.key === "fp16" && g.size > 0);
    const nowSum = now.reduce((a, g) => a + g.size, 0);
    box.innerHTML = `<div class="slim-head">${icon("sparkles")} <b>Tối ưu dung lượng phần mềm</b></div>
      <p class="small muted" style="margin:4px 0 8px">Bỏ những phần đi kèm thư viện và model mà BAMBOO Voice không bao giờ dùng khi chạy. Phần mềm tự làm việc này mỗi lần khởi động; mọi tính năng giữ nguyên.</p>
      ${now.length || fp ? `<div class="slim-list">${[...now, ...(fp ? [fp] : [])].map((g) => `<div class="slim-row"><div><b>${esc(g.label)}</b><div class="small muted">${esc(g.desc)}</div></div><span class="slim-sz">${gb(g.size)}</span></div>`).join("")}</div>
        <div class="row mt-s">${now.length ? `<button class="btn primary-soft" id="stSlimGo">${icon("trash")} Tối ưu ngay (giải phóng ~${gb(nowSum)})</button>` : ""}
        ${fp ? `<span class="small muted">Phần “${esc(fp.label)}” sẽ tự làm ở lần khởi động lại tới.</span>` : ""}</div>`
        : `<div class="small" style="color:var(--ok)">${icon("check")} Đã gọn: không còn phần thừa.${d.freed_total ? ` Đã giải phóng tổng cộng ${gb(d.freed_total)}.` : ""}</div>`}`;
    hydrateIcons(box);
    const go = $("#stSlimGo");
    if (go) go.onclick = async () => {
      go.disabled = true; go.innerHTML = `<span class="spin"></span> Đang tối ưu…`;
      try {
        const r = await api.post("/api/storage/slim", {});
        toast(`Đã giải phóng ${gb(r.freed)}`, "ok", 6000);
        this.loadStorage();
      } catch (e) { toast(e.message, "err"); go.disabled = false; }
    };
  },
};

/* =====================================================================
   KHOI DONG
   ===================================================================== */
function applyTheme(t) {
  document.documentElement.dataset.theme = t === "dark" ? "dark" : "light";
  LS.set("theme", t);
}
const MULTI = ["doc", "clone", "design", "editor", "denoise"];
/* Thanh "Dot" duoi tieu de moi trang (Doc van ban, Nhan ban, Thiet ke, Sua am thanh, Loc on).
   Trang chinh giu trang thai; cac dot phu chay trong khung rieng va hien cung thanh nay (nhan lenh qua postMessage). */
function ptabsHtml(T, busy) {
  const dot = (k) => busy[k] > 0 ? `<span class="spin" style="width:10px;height:10px"></span>` : "";
  const one = (id, label, closable) => `<button class="ba-tab ${T.cur === id ? "on" : ""}" data-pt="${id}" title="${esc(label)} — bấm đúp để đổi tên">${dot(id === "main" ? "main:" + T.page : id)}<span class="nm">${esc(label)}</span>${closable ? `<span class="x" data-px="${id}" title="Đóng đợt này">${icon("x")}</span>` : ""}</button>`;
  return one("main", T.mainName || "Đợt 1", false)
    + T.list.map((t) => one(t.id, t.name || `Đợt ${t.n}`, true)).join("")
    + `<button class="ba-tab add" data-padd="1" title="Mở thêm một đợt của chức năng này: nội dung, thiết lập, kết quả riêng; chạy độc lập và tự xếp vào Hàng đợi (chỉnh ưu tiên ở mục Hàng đợi)">${icon("plus")} Đợt mới</button>`;
}
function mountPtabs(root, T, busy, send) {
  if (!root) return;
  let bar = $(":scope > .ptabs", root);
  if (!bar) {
    bar = h(`<div class="ba-tabs ptabs"></div>`);
    const head = $(":scope > .page-head", root) || $(".page-head", root);
    if (head) head.after(bar); else root.prepend(bar);
    bar.addEventListener("click", (e) => {
      const x = e.target.closest("[data-px]");
      if (x) { e.stopPropagation(); send("close", x.dataset.px); return; }
      if (e.target.closest("[data-padd]")) { send("add"); return; }
      const b = e.target.closest("[data-pt]");
      if (b && !b.classList.contains("on")) send("switch", b.dataset.pt);
    });
    bar.addEventListener("dblclick", (e) => { const b = e.target.closest("[data-pt]"); if (b) send("rename", b.dataset.pt); });
  }
  bar.innerHTML = ptabsHtml(T, busy);
  hydrateIcons(bar);
}
let PT_FRAME_STATE = null;   // (trong dot phu) trang thai thanh do trang chinh gui sang
const PT = {
  get() { const d = LS.get("ptabs", {}); return d && typeof d === "object" ? d : {}; },
  of(p) { const d = this.get(); return Object.assign({ cur: "main", list: [] }, d[p] || {}, { page: p }); },
  put(p, v) { const d = this.get(); const x = Object.assign({}, v); delete x.page; d[p] = x; LS.set("ptabs", d); },
  busy: {},      // khoa (main:<trang> | id dot) -> so tien trinh dang chay
  frames: {},
  render(p) {
    if (!MULTI.includes(p)) return;
    const T = this.of(p);
    mountPtabs($("#page-" + p), T, this.busy, (a, id) => this.act(p, a, id));
    Object.values(this.frames).forEach((f) => {
      if (f.dataset.page === p && f.contentWindow) f.contentWindow.postMessage({ t: "ptabs", T, busy: this.busy }, "*");
    });
  },
  act(p, a, id) {
    if (a === "add") return this.add(p);
    if (a === "close") return this.close(p, id);
    if (a === "rename") return this.rename(p, id);
    if (a === "switch") { const T = this.of(p); T.cur = id; this.put(p, T); route(); }
  },
  show(p) {
    const T = this.of(p);
    const cur = MULTI.includes(p) && T.cur !== "main" && T.list.some((t) => t.id === T.cur) ? T.cur : "main";
    Object.values(this.frames).forEach((f) => f.classList.toggle("hidden", !(cur !== "main" && f.dataset.id === cur)));
    $("#main").classList.toggle("framed", cur !== "main");
    if (cur !== "main") {
      $$(".page").forEach((x) => x.classList.add("hidden"));
      if (!this.frames[cur]) {
        const f = h(`<iframe class="pframe" data-id="${cur}" data-page="${p}" src="/?luong=${encodeURIComponent(cur)}&page=${p}#/${p}"></iframe>`);
        $("#pframes").appendChild(f);
        this.frames[cur] = f;
      }
    }
    return cur === "main";
  },
  async add(p) {
    const T = this.of(p);
    const seq = (LS.get("ptabSeq", 1) || 1) + 1;
    LS.set("ptabSeq", seq);
    const used = new Set(T.list.map((t) => t.n));
    let n = 2; while (used.has(n)) n++;
    const t = { id: `${p}${seq}`, n };
    T.list.push(t); T.cur = t.id;
    this.put(p, T);
    route();
  },
  async close(p, id) {
    const T = this.of(p), t = T.list.find((x) => x.id === id);
    if (!t) return;
    if (this.busy[id] > 0 && !(await confirmDialog("Đóng đợt đang chạy?", `“${t.name || "Đợt " + t.n}” đang có tác vụ chạy. Tác vụ vẫn chạy tiếp trong Hàng đợi và kết quả vẫn lưu trong Lịch sử, nhưng sẽ không hiện lại ở đợt này. Đóng?`, "Đóng đợt", true))) return;
    T.list = T.list.filter((x) => x.id !== id);
    if (T.cur === id) T.cur = "main";
    this.put(p, T);
    if (this.frames[id]) { this.frames[id].remove(); delete this.frames[id]; }
    delete this.busy[id];
    try { Object.keys(localStorage).filter((k) => k.startsWith(`ovs.L${id}.`)).forEach((k) => localStorage.removeItem(k)); } catch {}
    route();
  },
  async rename(p, id) {
    const T = this.of(p);
    const t = id === "main" ? null : T.list.find((x) => x.id === id);
    if (id !== "main" && !t) return;
    const cur = id === "main" ? (T.mainName || "Đợt 1") : (t.name || `Đợt ${t.n}`);
    const v = await promptDialog("Đổi tên đợt", "Tên đợt", cur);
    if (v == null) return;
    if (id === "main") T.mainName = v.trim() || ""; else t.name = v.trim() || "";
    this.put(p, T); this.render(p);
  },
  setBusy(key, d) {
    this.busy[key] = Math.max(0, (this.busy[key] || 0) + d);
    MULTI.forEach((p) => { if ($("#page-" + p) && $("#page-" + p).dataset.ready) this.render(p); });
  },
};
function route() {
  const page = (location.hash.replace(/^#\/?/, "").split("?")[0]) || "doc";
  let p = pages[page] ? page : "doc";
  if (EMBED) {
    if (p !== EMBED.page) { parent.postMessage({ t: "go", page: p }, "*"); history.replaceState(null, "", `#/${EMBED.page}`); p = EMBED.page; }
  } else if (!PT.show(p)) {
    $$(".nav a").forEach((a) => a.classList.toggle("active", a.dataset.page === p));
    currentPage = p;
    return;
  }
  $$(".page").forEach((s) => s.classList.toggle("hidden", s.id !== "page-" + p));
  $$(".nav a").forEach((a) => a.classList.toggle("active", a.dataset.page === p));
  const root = $("#page-" + p);
  if (!root.dataset.ready) { pages[p].init(root); root.dataset.ready = "1"; hydrateIcons(root); }
  if (!EMBED) PT.render(p);
  else if (PT_FRAME_STATE) mountPtabs(root, PT_FRAME_STATE.T, PT_FRAME_STATE.busy, (a, id) => parent.postMessage({ t: "ptab", a, id }, "*"));
  currentPage = p;
  pages[p].show && pages[p].show();
  $("#main").scrollTop = 0;
}
async function pollStatus() {
  try {
    const s = await api.get("/api/status");
    const wasReady = state.status.ready;
    state.status = s;
    const dot = $("#sysDot");
    dot.className = "dot " + (s.error ? "err" : !s.ready || s.current ? "busy" : "ok");
    $("#sysStatus").textContent = s.error ? "Lỗi nạp model" : s.current ? "Đang xử lý" : s.status;
    $("#sysDev").textContent = s.device || "";
    const q = $("#sysQueue");
    if (s.current && !CANCELLED_JOBS.has(s.current.id)) {
      q.classList.remove("hidden");
      const key = s.current.id + "|" + s.pending;
      if (q.dataset.k !== key) {
        q.dataset.k = key;
        q.innerHTML = `<span class="t">${esc(s.current.title)}${s.pending > 1 ? ` · ${s.pending - 1} việc đang chờ` : ""}</span>
          <button class="sys-x" title="Hủy tác vụ đang chạy">${icon("x")}</button>`;
        $(".sys-x", q).onclick = () => cancelJob(s.current);
      }
    } else { q.classList.add("hidden"); q.dataset.k = ""; }
    if (pages.doc.renderBanner && (wasReady !== s.ready || s.error)) pages.doc.renderBanner();
    if (s.update_ready && !$("#updBar")) showUpdateBar();
    const qc = $("#navQueueCount");
    if (qc) { qc.textContent = s.pending; qc.classList.toggle("hidden", !s.pending); }
    handleShutdownBanner(s);
    if (state.lastIdle != null && s.idle_event && s.idle_event !== state.lastIdle && s.after_done === "notify" && !s.pending) notifyDone();
    state.lastIdle = s.idle_event || 0;
  } catch {
    $("#sysDot").className = "dot err";
    $("#sysStatus").textContent = "Mất kết nối máy chủ";
    $("#sysDev").textContent = "Hãy mở lại BAMBOO Voice";
  }
  setTimeout(pollStatus, state.status.ready ? 2500 : 1200);
}
function handleShutdownBanner(s) {
  let bar = $("#sdBar");
  if (s.shutdown_in == null) { if (bar) bar.remove(); return; }
  if (!bar) {
    bar = h(`<div id="sdBar" class="updbar danger">${icon("power")}<span></span><button class="btn sm primary" id="sdCancel">Hủy tắt máy</button></div>`);
    $("#main").prepend(bar);
    $("#sdCancel").onclick = async () => { await api.post("/api/cancel-shutdown"); bar.remove(); toast("Đã hủy tắt máy"); };
  }
  $("span", bar).innerHTML = `<b>Đã chạy xong hàng đợi.</b> Máy tính sẽ ${state.status.after_done === "sleep" ? "ngủ" : "tắt"} sau <b>${s.shutdown_in} giây</b>.`;
}
function notifyDone() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    [660, 880, 990].forEach((f, i) => { const o = ctx.createOscillator(), g = ctx.createGain(); o.frequency.value = f; o.connect(g); g.connect(ctx.destination);
      g.gain.setValueAtTime(0.0001, ctx.currentTime + i * 0.18); g.gain.exponentialRampToValueAtTime(0.25, ctx.currentTime + i * 0.18 + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + i * 0.18 + 0.3); o.start(ctx.currentTime + i * 0.18); o.stop(ctx.currentTime + i * 0.18 + 0.32); });
  } catch {}
  try { if (window.Notification && Notification.permission === "granted") new Notification("BAMBOO Voice", { body: "Đã chạy xong tất cả việc trong hàng đợi.", icon: "/static/logo.png" }); } catch {}
  toast("Đã chạy xong tất cả việc trong hàng đợi", "ok", 8000);
}
function showUpdateBar() {
  const bar = h(`<div id="updBar" class="updbar">${icon("refresh")}<span><b>Đã có bản cập nhật mới.</b> Khởi động lại để dùng các tính năng mới (mất khoảng 20 giây).</span>
    <button class="btn sm primary" id="updGo">Khởi động lại ngay</button><button class="btn sm ghost" id="updLater">Để sau</button></div>`);
  $("#main").prepend(bar);
  $("#updLater").onclick = () => bar.remove();
  $("#updGo").onclick = () => restartApp();
}
/* ---- Cap nhat tu GitHub ---- */
async function checkUpdateBanner() {
  if (EMBED) return;
  try {
    const u = await api.get("/api/update");
    state.update = u;
    if (!u.available || u.skipped || $("#ghBar") || (u.job && u.job.running)) return;
    const v = u.latest.version;
    if (sessionStorage.getItem("ghLater") === v) return;
    const bar = h(`<div id="ghBar" class="updbar">${icon("download")}<span><b>Có bản BAMBOO Voice ${esc(v)}</b> (đang dùng ${esc(u.current)}).
      ${u.latest.notes && u.latest.notes.length ? esc(String(u.latest.notes[0]).slice(0, 90)) : ""}</span>
      <button class="btn sm primary" id="ghGo">Xem & cập nhật</button><button class="btn sm ghost" id="ghLater">Để sau</button></div>`);
    $("#main").prepend(bar);
    hydrateIcons(bar);
    $("#ghLater").onclick = () => { sessionStorage.setItem("ghLater", v); bar.remove(); };
    $("#ghGo").onclick = () => openUpdateDialog(u);
  } catch { /* */ }
}
function openUpdateDialog(u) {
  const L = u.latest || {};
  const notes = (L.notes || []).map((n) => `<li>${esc(n)}</li>`).join("");
  modal({
    title: `Cập nhật BAMBOO Voice ${L.version}`,
    body: `<p class="small muted" style="margin-top:0">Đang dùng ${esc(u.current)}${L.date ? ` · bản mới phát hành ${esc(L.date)}` : ""}</p>
      ${notes ? `<b>Có gì mới</b><ul class="upd-notes">${notes}</ul>` : ""}
      <p class="small muted">Phần mềm sẽ tải bản mới (vài MB), chạy thử, sao lưu bản hiện tại rồi tự khởi động lại (khoảng 1 phút).
      Giọng, file đã tạo, model và cài đặt giữ nguyên. Nếu bản mới lỗi, bạn có thể quay về bản trước trong Cài đặt.</p>`,
    foot: `<button class="btn" data-v="skip">Bỏ qua bản này</button><span class="grow"></span><button class="btn" data-v="0">Để sau</button><button class="btn primary" data-v="1">${icon("download")} Cập nhật ngay</button>`,
    onMount: (bg, close) => { $$("[data-v]", bg).forEach((b) => b.addEventListener("click", () => close(b.dataset.v))); },
  }).then(async (v) => {
    if (v === "skip") { await api.post("/api/update/skip", { version: L.version }); $("#ghBar") && $("#ghBar").remove(); toast("Sẽ không nhắc bản này nữa"); return; }
    if (v !== "1") return;
    if (state.status.current && !(await confirmDialog("Cập nhật", "Đang có việc chạy dở, việc đó sẽ bị dừng khi khởi động lại. Vẫn cập nhật?", "Cập nhật", true))) return;
    try { await api.post("/api/update/apply", {}); } catch (e) { toast(e.message, "err"); return; }
    runUpdateProgress(L.version);
  });
}
async function runUpdateProgress(ver) {
  const ov = h(`<div class="modal-bg"><div class="modal" style="padding:26px;min-width:340px">
    <b>Đang cập nhật lên ${esc(ver)}</b><div class="small muted mt-s" id="upMsg">Chuẩn bị…</div>
    <div class="pbar mt-s"><div id="upBar" style="width:2%"></div></div><div id="upErr"></div></div></div>`);
  document.body.appendChild(ov);
  for (let i = 0; i < 1800; i++) {
    let u;
    try { u = await api.get("/api/update"); } catch { break; }  // may chu da tat -> dang khoi dong lai
    const j = u.job || {};
    $("#upMsg").textContent = j.step || "…";
    $("#upBar").style.width = `${Math.max(2, Math.round((j.progress || 0) * 100))}%`;
    if (j.error) {
      $("#upErr").innerHTML = `<p class="small" style="color:var(--err)">${esc(j.error)}</p><div class="row" style="justify-content:flex-end"><button class="btn sm" id="upClose">Đóng</button></div>`;
      $("#upClose").onclick = () => ov.remove();
      return;
    }
    if (j.done) break;
    await sleep(800);
  }
  ov.remove();
  waitRestart(`Đang khởi động BAMBOO Voice ${ver}…`);
}
async function waitRestart(msg) {
  const ov = h(`<div class="modal-bg"><div class="modal" style="padding:28px;text-align:center"><div class="spin" style="margin:0 auto 12px;width:26px;height:26px"></div>
    <b>${esc(msg)}</b><div class="small muted" id="rsMsg">Đang tắt bản cũ</div></div></div>`);
  document.body.appendChild(ov);
  await sleep(3000);
  for (let i = 0; i < 180; i++) {
    try { const st = await api.get("/api/status"); $("#rsMsg").textContent = st.status || "Đang nạp model"; if (st.ready || i > 20) { location.reload(); return; } }
    catch { $("#rsMsg").textContent = "Đang khởi động bản mới…"; }
    await sleep(1000);
  }
  location.reload();
}
async function restartApp() {
  if (state.status.current && !(await confirmDialog("Khởi động lại", "Đang có việc chạy dở, việc đó sẽ bị dừng. Vẫn khởi động lại?", "Khởi động lại", true))) return;
  const ov = h(`<div class="modal-bg"><div class="modal" style="padding:28px;text-align:center"><div class="spin" style="margin:0 auto 12px;width:26px;height:26px"></div>
    <b>Đang khởi động lại BAMBOO Voice…</b><div class="small muted" id="rsMsg">Đang tắt bản cũ</div></div></div>`);
  document.body.appendChild(ov);
  try { await api.post("/api/restart"); } catch {}
  await sleep(2500);
  for (let i = 0; i < 180; i++) {
    try { const st = await api.get("/api/status"); $("#rsMsg").textContent = st.status || "Đang nạp model"; if (st.ready || i > 20) { location.reload(); return; } }
    catch { $("#rsMsg").textContent = "Đang khởi động bản mới…"; }
    await sleep(1000);
  }
  location.reload();
}
async function boot() {
  if (EMBED) document.body.classList.add("embed");
  window.addEventListener("message", (e) => {
    const m = e.data || {};
    if (EMBED) {
      if (m.t === "voices") loadVoices("parent");
      if (m.t === "ptabs") {
        PT_FRAME_STATE = m;
        const root = $("#page-" + EMBED.page);
        if (root && root.dataset.ready) mountPtabs(root, m.T, m.busy, (a, id) => parent.postMessage({ t: "ptab", a, id }, "*"));
      }
      return;
    }
    const src = Object.values(PT.frames).find((f) => f.contentWindow === e.source);
    if (m.t === "go") go(m.page);
    if (m.t === "useVoice") { const T = PT.of("doc"); T.cur = "main"; PT.put("doc", T); useVoice(m.name); }
    if (m.t === "voices") loadVoices(src ? src.dataset.id : "frame");
    if (m.t === "busy" && src) PT.setBusy(src.dataset.id, m.d);
    if (m.t === "ptab" && src) PT.act(src.dataset.page, m.a, m.id);
    if (m.t === "hello" && src) PT.render(src.dataset.page);
  });
  applyTheme(LS.get("theme", "light"));
  hydrateIcons();
  for (let i = 0; ; i++) {
    try { state.meta = await api.get("/api/meta"); break; }
    catch { if (i > 60) { document.body.innerHTML = "<p style='padding:40px'>Không kết nối được máy chủ BAMBOO Voice.</p>"; return; } await sleep(1000); }
  }
  state.settings = state.meta.settings;
  state.languages = state.meta.languages;
  applyTheme(state.settings.theme);
  try { state.status = await api.get("/api/status"); } catch {}
  await loadVoices();
  window.addEventListener("hashchange", route);
  $("#quitBtn").onclick = async () => {
    const busy = state.status.current ? "\n\nĐang có việc chạy dở, việc đó sẽ bị dừng." : "";
    if (!(await confirmDialog("Thoát BAMBOO Voice", "Tắt hẳn ứng dụng và giải phóng bộ nhớ GPU? Lần sau mở lại từ biểu tượng BAMBOO Voice." + busy, "Thoát", true))) return;
    try { await api.post("/api/shutdown"); } catch {}
    document.body.innerHTML = `<div style="display:grid;place-items:center;height:100vh;font-family:Segoe UI,system-ui;color:#6a7184;text-align:center">
      <div><div style="font-size:20px;color:#171a24;font-weight:600;margin-bottom:6px">Đã tắt BAMBOO Voice</div>Bạn có thể đóng cửa sổ này.</div></div>`;
    setTimeout(() => window.close(), 800);
  };
  if (EMBED) parent.postMessage({ t: "hello" }, "*");
  route();
  pollStatus();
  if (!EMBED) { setTimeout(checkUpdateBanner, 4000); setInterval(checkUpdateBanner, 30 * 60 * 1000); }
}
// Bao cho thanh "Luong" biet luong nao dang chay (hien vong xoay tren the luong)
function progressHook(container, d) {
  if (EMBED) { parent.postMessage({ t: "busy", d }, "*"); return; }
  const pg = container && container.closest ? container.closest(".page") : null;
  if (pg) PT.setBusy("main:" + pg.id.replace("page-", ""), d);
}
boot();
