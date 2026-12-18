/* =====================================================================
   SUA AM THANH: nhap audio/video, cat ghep, bo khoang lang (AI), loc tap am (AI),
   xuat file, chuyen sang Nhan ban giong
   ===================================================================== */
(function () {
  const SR = 48000;
  const COLORS = ["#6366f1", "#0ea5e9", "#10b981", "#f59e0b", "#ec4899", "#8b5cf6", "#14b8a6", "#f97316"];
  const fmtT = (t) => {
    t = Math.max(0, t || 0);
    const m = Math.floor(t / 60), s = t - m * 60;
    return `${m}:${s.toFixed(2).padStart(5, "0")}`;
  };
  const segLen = (s) => s.b - s.a;
  const total = (edl) => edl.reduce((x, s) => x + segLen(s), 0);

  /* --- thao tac tren EDL (danh sach doan) theo thoi gian tren dong thoi gian --- */
  function splitAt(edl, t) {
    const out = [];
    let pos = 0;
    for (const s of edl) {
      const L = segLen(s);
      if (t > pos + 0.005 && t < pos + L - 0.005) {
        const m = s.a + (t - pos);
        out.push({ ...s, b: m }, { ...s, a: m });
      } else out.push({ ...s });
      pos += L;
    }
    return out;
  }
  function removeRange(edl, A, B) {
    let e = splitAt(splitAt(edl, A), B);
    const out = [];
    let pos = 0;
    for (const s of e) {
      const L = segLen(s), mid = pos + L / 2;
      if (!(mid > A && mid < B)) out.push(s);
      pos += L;
    }
    return out;
  }
  function sliceRange(edl, A, B) {
    let e = splitAt(splitAt(edl, A), B);
    const out = [];
    let pos = 0;
    for (const s of e) {
      const L = segLen(s), mid = pos + L / 2;
      if (mid > A && mid < B) out.push(s);
      pos += L;
    }
    return out;
  }
  // Bo khoang lang: trong moi doan, khoang khong co tieng dai hon minSil -> rut con keep giay
  function removeGaps(edl, speech, minSil, keep) {
    const out = [];
    let cut = 0, spots = 0;
    for (const s of edl) {
      const reg = (speech[s.src] || {}).regions;
      if (!reg) { out.push({ ...s }); continue; }
      // cac khoang lang trong [a,b]
      const sil = [];
      let cur = s.a;
      for (const [x, y] of reg) {
        if (y <= s.a) continue;
        if (x >= s.b) break;
        if (x > cur) sil.push([cur, Math.min(x, s.b)]);
        cur = Math.max(cur, y);
      }
      if (cur < s.b) sil.push([cur, s.b]);
      let a = s.a;
      for (const [x, y] of sil) {
        if (y - x <= minSil) continue;
        const atStart = x <= s.a + 1e-3, atEnd = y >= s.b - 1e-3, h = keep / 2;
        // bo [r0, r1], giu lai mot nhip nghi ~keep giay (o mep doan chi giu nua ben co tieng)
        const r0 = atStart ? x : x + h, r1 = atEnd ? y : y - h;
        if (r1 - r0 < 0.02) continue;
        if (r0 > a + 0.005) out.push({ ...s, a, b: r0 });
        cut += r1 - r0; spots++;
        a = r1;
      }
      if (s.b - a > 0.01) out.push({ ...s, a, b: s.b });
    }
    return { edl: out, cut, spots };
  }

  pages.editor = {
    init(root) {
      this.sources = {};   // id -> {id,name,duration,buf(AudioBuffer),peaks,color}
      this.edl = [];
      this.undoS = []; this.redoS = [];
      this.cursor = 0; this.sel = null;     // sel = [A,B]
      this.view0 = 0; this.span = 0;         // cua so dang xem
      this.speech = {};
      this.ctx = null; this.nodes = []; this.playing = false;
      const sec = (id, ic, title, tip, body) => `<section class="ed-sec" id="${id}">
        <div class="ed-sec-h">${icon(ic)}<b>${title}</b>${infoIcon(tip)}</div><div class="ed-sec-b">${body}</div></section>`;
      root.innerHTML = `
        <div class="page-head"><div><h1>Sửa âm thanh</h1><p>Thả vào một hay nhiều file âm thanh hoặc video (MP4, MOV…) — phần mềm tự tách lấy tiếng. Cắt, ghép, sắp xếp các đoạn; tự bỏ khoảng lặng, lọc tạp âm, tách nhạc nền bằng AI; rồi xuất file hoặc chuyển thẳng sang Nhân bản giọng. Phím tắt: Space phát/dừng · V bật/tắt chọn vùng · Delete cắt · S tách · Ctrl+Z hoàn tác.</p></div>
          <div class="actions">
            <button class="btn" id="edPick">${icon("upload")} Thêm file</button>
            <button class="btn" id="edRec" title="Ghi âm bằng micro, bản ghi được thêm vào cuối">${icon("record")} Ghi âm</button>
            <button class="btn ghost" id="edClear" title="Xoá toàn bộ để làm lại">${icon("trash")}</button>
          </div></div>
        <input type="file" id="edFile" multiple accept="audio/*,video/*,.m4a,.aac,.wma,.mkv,.mts,.mov" hidden>
        <div class="ed-drop" id="edDrop">
          <div class="dz-ico">${icon("upload")}</div>
          <b>Kéo thả file âm thanh hoặc video vào đây</b>
          <div class="small muted">WAV, MP3, M4A, FLAC, OGG… · MP4, MOV, MKV, WEBM… (tự tách tiếng) · nhiều file sẽ được nối tiếp theo thứ tự</div>
          <button class="btn primary mt-s" id="edPick2">${icon("upload")} Chọn file</button>
        </div>
        <div id="edUp" class="ed-up"></div>
        <div class="ed-dropmask" id="edMask"><div>${icon("upload")}<b>Thả file để thêm vào cuối</b></div></div>
        <div id="edMain" class="ed-layout hidden">
          <div class="ed-left">
            <div class="card ed-tl">
              <div class="ed-bar">
                <div class="ed-grp">
                  <button class="btn primary sm ed-playbtn" id="edPlay" title="Phát / dừng (phím cách)">${icon("play")} Phát</button>
                  <span class="ed-time"><b id="edCur">0:00.00</b><span> / </span><span id="edTot">0:00.00</span></span>
                </div>
                <span class="grow"></span>
                <div class="ed-grp">
                  <button class="btn sm icon ghost" id="edUndo" title="Hoàn tác (Ctrl+Z)">${icon("undo")}</button>
                  <button class="btn sm icon ghost" id="edRedo" title="Làm lại (Ctrl+Y)">${icon("redo")}</button>
                </div>
                <div class="ed-grp ed-zoom">
                  <button class="btn sm icon ghost" id="edZoomOut" title="Thu nhỏ">−</button>
                  <button class="btn sm ghost" id="edFit" title="Xem toàn bộ">Vừa khung</button>
                  <button class="btn sm icon ghost" id="edZoomIn" title="Phóng to (Ctrl + lăn chuột)">+</button>
                </div>
              </div>
              <div class="ed-wave" id="edWave"><canvas></canvas><div class="ed-ph"></div></div>
              <input type="range" class="ed-scroll" id="edScroll" min="0" max="1000" value="0">
              <div class="small muted ed-wavehint" id="edWaveHint"></div>
              <div class="ed-bar ed-editbar">
                <div class="ed-grp">
                  <button class="btn sm ed-selbtn" id="edSelMode" title="Bật để kéo chuột trên sóng âm bôi đen một vùng (phím V). Tắt: kéo chuột để di chuyển kim phát">${icon("crop")} Chọn vùng</button>
                </div>
                <div class="ed-grp">
                  <button class="btn sm" id="edCut" title="Xoá đoạn đang chọn (Delete)">${icon("scissors")} Cắt bỏ</button>
                  <button class="btn sm" id="edKeep" title="Chỉ giữ lại đoạn đang chọn">${icon("crop")} Chỉ giữ</button>
                  <button class="btn sm" id="edSplit" title="Tách đôi tại con trỏ (S)">${icon("split")} Tách</button>
                  <button class="btn sm" id="edSil" title="Chèn khoảng lặng tại con trỏ">${icon("pause")} Khoảng lặng</button>
                </div>
                <div class="ed-grp ed-vol" title="Âm lượng của đoạn chọn (chưa chọn thì cả bài)">
                  <span class="small muted">Âm lượng</span>
                  <button class="btn sm ghost" id="edVolDn">−3 dB</button>
                  <button class="btn sm ghost" id="edVolUp">+3 dB</button>
                  <button class="btn sm ghost" id="edVol0" title="Đưa về như gốc">${icon("undo")}</button>
                </div>
                <span class="grow"></span>
                <span class="badge hidden" id="edSelB"></span>
                <span class="ed-spk-leg" id="edSpkLeg"></span>
              </div>
              <div class="ed-segs" id="edSegs"></div>
            </div>
          </div>
          <aside class="ed-side">
            <div class="card ed-panel">
              <div class="ed-scope" id="edScope"></div>
              <div id="edTabs"></div>
              <div class="ed-tab" data-t="clean">
                ${sec("edSecGaps", "scissors", "Bỏ khoảng trống", "AI (Silero VAD) nghe để tìm chỗ không có tiếng nói. Khoảng lặng dài hơn mức chọn được rút ngắn (giữ một nhịp nghỉ tự nhiên) hoặc cắt hẳn nếu để 0.",
                  `<div class="ed-form"><label>Lặng dài hơn</label><div class="ed-num"><input class="input sm" type="number" id="edMinSil" min="0.1" max="5" step="0.1" value="0.5"><span>giây</span></div>
                   <label>Rút còn</label><div class="ed-num"><input class="input sm" type="number" id="edKeepSil" min="0" max="2" step="0.05" value="0.25"><span>giây</span></div></div>
                   <button class="btn block" id="edGaps">${icon("scissors")} Bỏ khoảng trống</button><div class="small muted ed-res" id="edGapsRes"></div>`)}
                ${sec("edSecDn", "denoise", "Lọc tạp âm", "Dùng các mô hình ở trang Lọc ồn. MossFormer2 mạnh nhất (GPU), HarmoChrono nhẹ (CPU). Phục hồi giọng (Sidon) dựng lại phần giọng bị ồn che mất.",
                  `<div id="edDnModel" class="ed-full"></div>
                   <label class="ed-chk"><input type="checkbox" id="edDnRestore"> Phục hồi giọng bằng AI (Sidon)</label>
                   <label class="ed-chk"><input type="checkbox" id="edDnAuto" checked> Tự chọn bản nghe hay nhất</label>
                   <button class="btn block" id="edDn">${icon("denoise")} Lọc tạp âm</button><div id="edDnProg" class="ed-res"></div>`)}
                ${sec("edSecSep", "music", "Tách nhạc nền", "Mô hình AI Demucs (Meta) tách riêng giọng nói và nhạc nền / tiếng ồn nền. Lần đầu tải mô hình ~80 MB.",
                  `<div class="ed-form"><label>Giữ lại</label><div id="edSepKeep" class="ed-full"></div></div>
                   <button class="btn block" id="edSep">${icon("music")} Tách giọng</button><div id="edSepProg" class="ed-res"></div>`)}
              </div>
              <div class="ed-tab hidden" data-t="ana">
                ${sec("edSecBest", "star", "Đoạn giọng tốt nhất", "AI chấm độ sạch của giọng (DNSMOS) trên các đoạn nhiều tiếng nói, gợi ý đoạn hay nhất để làm giọng mẫu nhân bản.",
                  `<div class="ed-form"><label>Độ dài</label><div class="ed-num"><input class="input sm" type="number" id="edBestMin" min="5" max="30" value="8"><span>–</span><input class="input sm" type="number" id="edBestMax" min="6" max="40" value="15"><span>giây</span></div></div>
                   <button class="btn block" id="edBest">${icon("star")} Tìm đoạn tốt nhất</button><div id="edBestProg" class="ed-res"></div><div id="edBestRes"></div>`)}
                ${sec("edSecSpk", "users", "Người nói", "AI nhận diện ai đang nói ở từng đoạn (dấu vân giọng) và tô màu trên sóng âm; có thể chỉ giữ hoặc xoá giọng một người. Lần đầu tải mô hình ~400 MB.",
                  `<div class="ed-form"><label>Số người</label><div id="edSpkK" class="ed-full"></div></div>
                   <button class="btn block" id="edSpk">${icon("users")} Nhận diện người nói</button><div id="edSpkProg" class="ed-res"></div><div id="edSpkRes"></div>`)}
              </div>
            </div>
            <div class="card ed-export">
              <div class="ed-sec-h">${icon("download")}<b>Xuất file</b></div>
              <input class="input" id="edName" placeholder="Tên file, VD: Giọng chị Lan">
              <div class="ed-exp-row">
                <label class="ed-chk" title="Đưa độ to về −16 LUFS, đỉnh không quá −1 dB"><input type="checkbox" id="edNorm" checked> Chuẩn hoá âm lượng</label></div>
              <label class="ed-chk"><input type="checkbox" id="edFade"> Tăng/giảm dần ở đầu và cuối (0,3 giây)</label>
              <div class="ed-exp-btns">
                <button class="btn" id="edExport">${icon("download")} Xuất file</button>
                <button class="btn primary" id="edClone">${icon("mic")} Nhân bản giọng này</button>
              </div>
              <div id="edOut"></div>
            </div>
          </aside>
        </div>`;
      this.canvas = $("#edWave canvas");
      this.ph = $("#edWave .ed-ph");
      this.dnModel = segmented([["moss", "MossFormer2"], ["max", "HarmoChrono"]], LS.get("edDnModel", "moss"), (v) => LS.set("edDnModel", v));
      $("#edDnModel").appendChild(this.dnModel);
      this.sepKeep = segmented([["vocals", "Giọng nói"], ["music", "Nhạc nền"]], "vocals");
      $("#edSepKeep").appendChild(this.sepKeep);
      this.tabs = segmented([["clean", "Làm sạch"], ["ana", "Phân tích"]], LS.get("edTab", "clean"), (v) => {
        LS.set("edTab", v); $$(".ed-tab", root).forEach((t) => t.classList.toggle("hidden", t.dataset.t !== v));
      });
      $("#edTabs").appendChild(this.tabs);
      $$(".ed-tab", root).forEach((t) => t.classList.toggle("hidden", t.dataset.t !== this.tabs.value));
      this.spkK = segmented([["", "Tự động"], ["2", "2"], ["3", "3"], ["4", "4"]], "");
      $("#edSpkK").appendChild(this.spkK);
      this.best = null; this.spk = null; this.anaKey = "";
      this.selMode = false;
      // nhap file
      const inp = $("#edFile"), mask = $("#edMask");
      $("#edPick").onclick = () => inp.click();
      $("#edPick2").onclick = () => inp.click();
      inp.onchange = () => { this.addFiles([...inp.files]); inp.value = ""; };
      // keo tha file vao bat ky cho nao tren trang
      let dragN = 0;
      const isFile = (e) => [...(e.dataTransfer?.types || [])].includes("Files");
      root.addEventListener("dragenter", (e) => { if (!isFile(e)) return; dragN++; mask.classList.add("on"); });
      root.addEventListener("dragleave", () => { if (--dragN <= 0) { dragN = 0; mask.classList.remove("on"); } });
      root.addEventListener("dragover", (e) => { if (isFile(e)) e.preventDefault(); });
      root.addEventListener("drop", (e) => { if (!isFile(e)) return; e.preventDefault(); dragN = 0; mask.classList.remove("on"); this.addFiles([...e.dataTransfer.files]); });
      // cong cu
      $("#edPlay").onclick = () => this.togglePlay();
      $("#edCut").onclick = () => this.cutSel();
      $("#edKeep").onclick = () => this.keepSel();
      $("#edSplit").onclick = () => this.split();
      $("#edUndo").onclick = () => this.undo();
      $("#edRedo").onclick = () => this.redo();
      $("#edZoomIn").onclick = () => this.zoom(0.5);
      $("#edZoomOut").onclick = () => this.zoom(2);
      $("#edFit").onclick = () => { this.view0 = 0; this.span = Math.max(1, this.T); this.draw(); };
      $("#edScroll").oninput = (e) => { this.view0 = (Number(e.target.value) / 1000) * Math.max(0, this.T - this.span); this.draw(); };
      $("#edGaps").onclick = () => this.removeGaps();
      $("#edSil").onclick = () => this.insertSilence();
      $("#edRec").onclick = () => this.toggleRec();
      $("#edVolUp").onclick = () => this.setGain(3);
      $("#edVolDn").onclick = () => this.setGain(-3);
      $("#edVol0").onclick = () => this.setGain(0);
      $("#edSep").onclick = () => this.separate();
      $("#edBest").onclick = () => this.findBest();
      $("#edSpk").onclick = () => this.findSpeakers();
      $("#edSelMode").onclick = () => this.setSelMode(!this.selMode);
      this.setSelMode(false);
      $("#edDn").onclick = () => this.denoise();
      $("#edExport").onclick = () => this.export(false);
      $("#edClone").onclick = () => this.export(true);
      $("#edClear").onclick = async () => {
        if (!this.edl.length) return;
        if (!(await confirmDialog("Làm lại từ đầu?", "Xoá toàn bộ các đoạn đang sửa (file gốc của bạn không bị ảnh hưởng).", "Xoá", true))) return;
        this.stop(); this.edl = []; this.undoS = []; this.redoS = []; this.sel = null; this.cursor = 0;
        this.best = null; this.spk = null; this.renderBest(); this.renderSpk();
        this.changed(false); LS.set("edProject", null);
      };
      this.bindWave();
      this.keyH = (e) => this.onKey(e);
      new ResizeObserver(() => this.draw()).observe($("#edWave"));
      window.addEventListener("hashchange", () => { if (location.hash !== "#/editor") this.stop(); });
      this.restore();
    },
    show() {
      document.removeEventListener("keydown", this.keyH);
      document.addEventListener("keydown", this.keyH);
      setTimeout(() => this.draw(), 30);
    },
    hide() { document.removeEventListener("keydown", this.keyH); this.stop(); },

    get T() { return total(this.edl); },

    /* ---------------- luu / khoi phuc phien ---------------- */
    persist() {
      try {
        LS.set("edProject", { edl: this.edl, sources: Object.values(this.sources).map(({ id, name, duration }) => ({ id, name, duration })),
          name: $("#edName").value });
      } catch {}
    },
    async restore() {
      const p = LS.get("edProject", null);
      if (!p || !p.edl || !p.edl.length) { this.changed(false); return; }
      $("#edName").value = p.name || "";
      $("#edUp").innerHTML = `<div class="small muted"><span class="spin"></span> Đang mở lại phiên sửa trước…</div>`;
      try {
        for (const s of p.sources || []) if (p.edl.some((x) => x.src === s.id)) await this.loadSource(s);
        this.edl = p.edl.filter((x) => x.src === "silence" || this.sources[x.src]);
      } catch (e) { this.edl = []; }
      $("#edUp").innerHTML = "";
      this.span = Math.max(1, this.T); this.view0 = 0;
      this.changed(false);
    },

    /* ---------------- nguon am thanh ---------------- */
    ensureCtx() {
      if (!this.ctx) {
        const C = window.AudioContext || window.webkitAudioContext;
        try { this.ctx = new C({ sampleRate: SR }); } catch { this.ctx = new C(); }
        this.gain = this.ctx.createGain(); this.gain.connect(this.ctx.destination);
      }
      return this.ctx;
    },
    async loadSource(src) {
      const r = await fetch(fileUrl(`editor/${src.id}.wav`), { cache: "no-store" });
      if (!r.ok) throw new Error("Nguồn âm thanh không còn");
      const buf = await this.ensureCtx().decodeAudioData(await r.arrayBuffer());
      const d = buf.getChannelData(0), B = 256, n = Math.ceil(d.length / B);
      const mn = new Float32Array(n), mx = new Float32Array(n);
      for (let i = 0; i < n; i++) {
        let lo = 1, hi = -1;
        const e = Math.min(d.length, (i + 1) * B);
        for (let j = i * B; j < e; j++) { const v = d[j]; if (v < lo) lo = v; if (v > hi) hi = v; }
        mn[i] = lo; mx[i] = hi;
      }
      const color = COLORS[Object.keys(this.sources).length % COLORS.length];
      this.sources[src.id] = { ...src, buf, mn, mx, bsr: buf.sampleRate / B, color };
      return this.sources[src.id];
    },
    async addFiles(files) {
      if (!files.length) return;
      const box = $("#edUp");
      for (const f of files) {
        const row = h(`<div class="ed-uprow"><span class="spin"></span> <b>${esc(f.name)}</b> <span class="small muted">${/^video\//.test(f.type) || /\.(mp4|mov|mkv|webm|avi|mts)$/i.test(f.name) ? "đang tách âm thanh từ video…" : "đang đọc…"}</span></div>`);
        box.appendChild(row);
        try {
          const fd = new FormData(); fd.append("file", f, f.name);
          const r = await api.upload("/api/editor/import", fd);
          const s = await this.loadSource(r.source);
          this.push();
          this.edl.push({ src: s.id, a: 0, b: s.duration });
          if (!$("#edName").value.trim()) $("#edName").value = s.name.slice(0, 60);
          row.remove();
          this.span = Math.max(1, this.T); this.view0 = 0;
          this.changed();
          toast(`Đã thêm “${f.name}” (${fmtSec(s.duration)})${r.source.from_video ? " — đã tách tiếng từ video" : ""}`);
        } catch (e) {
          row.innerHTML = `${icon("alert")} <b>${esc(f.name)}</b> <span class="small" style="color:var(--err)">${esc(e.message)}</span>`;
          hydrateIcons(row);
          setTimeout(() => row.remove(), 9000);
        }
      }
    },

    /* ---------------- lich su thao tac ---------------- */
    push() { this.undoS.push(JSON.stringify(this.edl)); if (this.undoS.length > 80) this.undoS.shift(); this.redoS = []; },
    undo() { if (!this.undoS.length) return; this.redoS.push(JSON.stringify(this.edl)); this.edl = JSON.parse(this.undoS.pop()); this.sel = null; this.changed(); },
    redo() { if (!this.redoS.length) return; this.undoS.push(JSON.stringify(this.edl)); this.edl = JSON.parse(this.redoS.pop()); this.sel = null; this.changed(); },
    changed(save = true) {
      this.stop();
      const T = this.T;
      $("#edMain").classList.toggle("hidden", !this.edl.length);
      $("#edDrop").classList.toggle("hidden", !!this.edl.length);
      this.cursor = Math.min(this.cursor, T);
      if (this.sel && (this.sel[0] >= T)) this.sel = null;
      if (this.sel) this.sel[1] = Math.min(this.sel[1], T);
      if (!this.span || this.span > T) this.span = Math.max(1, T);
      this.view0 = Math.min(this.view0, Math.max(0, T - this.span));
      $("#edUndo").disabled = !this.undoS.length; $("#edRedo").disabled = !this.redoS.length;
      if ((this.best || this.spk) && this.anaKey !== JSON.stringify(this.edl)) {
        this.best = null; this.spk = null; this.renderBest(); this.renderSpk();
      }
      this.renderSegs(); this.draw();
      if (save) this.persist();
    },

    /* ---------------- chinh sua ---------------- */
    cutSel() {
      if (!this.sel) { toast("Hãy kéo chuột trên sóng âm để chọn đoạn cần cắt"); return; }
      const [A, B] = this.sel;
      this.push(); this.edl = removeRange(this.edl, A, B); this.cursor = A; this.sel = null; this.changed();
    },
    keepSel() {
      if (!this.sel) { toast("Hãy kéo chuột trên sóng âm để chọn đoạn cần giữ"); return; }
      const [A, B] = this.sel;
      this.push(); this.edl = sliceRange(this.edl, A, B); this.cursor = 0; this.sel = null; this.view0 = 0; this.span = this.T; this.changed();
    },
    split() {
      const t = this.cursor;
      if (t <= 0.01 || t >= this.T - 0.01) { toast("Đặt con trỏ vào giữa đoạn cần tách"); return; }
      this.push(); this.edl = splitAt(this.edl, t); this.changed();
    },
    async removeGaps() {
      const minSil = Math.max(0.1, Number($("#edMinSil").value) || 0.5), keep = Math.max(0, Number($("#edKeepSil").value) || 0);
      const ids = [...new Set(this.edl.map((s) => s.src))].filter((x) => x !== "silence");
      const res = $("#edGapsRes"), btn = $("#edGaps");
      btn.disabled = true;
      try {
        for (let i = 0; i < ids.length; i++) {
          if (this.speech[ids[i]]) continue;
          res.innerHTML = `<span class="spin"></span> AI đang nghe để tìm chỗ không có tiếng nói${ids.length > 1 ? ` (${i + 1}/${ids.length})` : ""}…`;
          this.speech[ids[i]] = await api.post("/api/editor/vad", { src: ids[i] });
        }
        const before = this.T, [A, B] = this.scopeRange();
        const r = removeGaps(sliceRange(this.edl, A, B), this.speech, minSil, keep);
        if (!r.spots) { res.textContent = `Không có khoảng lặng nào dài hơn ${String(minSil).replace(".", ",")} giây.`; return; }
        this.push();
        this.edl = [...sliceRange(this.edl, 0, A), ...r.edl, ...sliceRange(this.edl, B, this.T + 1)];
        this.sel = null; this.span = Math.max(1, this.T); this.view0 = 0; this.changed();
        const eng = Object.values(this.speech).some((s) => s.engine === "silero") ? "AI Silero VAD" : "bộ đo âm lượng";
        res.innerHTML = `Đã bỏ <b>${fmtNum(Math.round((before - this.T) * 10) / 10)} giây</b> ở ${r.spots} chỗ (${fmtSec(before)} → ${fmtSec(this.T)}) · dùng ${eng}. Không ưng thì bấm Hoàn tác.`;
      } catch (e) { res.textContent = ""; toast(e.message, "err"); }
      finally { btn.disabled = false; }
    },
    scopeRange() { return this.sel ? [this.sel[0], this.sel[1]] : [0, this.T]; },
    renderScope() {
      const el = $("#edScope");
      if (!el) return;
      el.innerHTML = this.sel
        ? `${icon("crop")}<span>Áp dụng cho <b>đoạn chọn</b> ${fmtT(this.sel[0])}–${fmtT(this.sel[1])}</span><button class="btn sm ghost" id="edScopeX" title="Bỏ chọn để áp dụng cho cả bài">Bỏ chọn</button>`
        : `${icon("wave")}<span>Áp dụng cho <b>toàn bộ</b> (${fmtSec(this.T)}) · kéo chọn trên sóng âm để chỉ xử lý một đoạn</span>`;
      el.classList.toggle("sel", !!this.sel);
      const x = $("#edScopeX"); if (x) x.onclick = () => { this.sel = null; this.draw(); };
    },
    async denoise() {
      const [A, B] = this.scopeRange();
      const part = sliceRange(this.edl, A, B);
      if (!part.length) return;
      const r = await this.runJob("/api/editor/denoise", { edl: part, model: this.dnModel.value, restore: $("#edDnRestore").checked ? "1" : "0",
        auto: $("#edDnAuto").checked ? "1" : "0", studio: "0", name: $("#edName").value.trim() || "am thanh" }, $("#edDnProg"), $("#edDn"));
      if (!r) return;
      const s = await this.loadSource(r.source);
      this.push();
      this.edl = [...sliceRange(this.edl, 0, A), { src: s.id, a: 0, b: s.duration }, ...sliceRange(this.edl, B, this.T + 1)];
      this.sel = A > 0 || B < this.T ? [A, A + s.duration] : null;
      this.changed();
      toast(`Đã lọc tạp âm (${r.chosen.label}). Không ưng thì bấm Hoàn tác.`, "ok", 6000);
    },
    async export(toClone, edlOverride) {
      if (!this.edl.length) return;
      const edl = edlOverride || this.edl;
      const name = $("#edName").value.trim() || "Âm thanh đã sửa";
      const btn = edlOverride ? $("#edBest") : toClone ? $("#edClone") : $("#edExport");
      btn.disabled = true;
      const old = btn.innerHTML;
      btn.innerHTML = `<span class="spin"></span> Đang xuất…`;
      try {
        const fade = $("#edFade").checked ? 0.3 : 0;
        const r = await api.post("/api/editor/export", { edl, name, format: "wav",
          normalize: $("#edNorm").checked, fade_in: fade, fade_out: fade });
        if (toClone) {
          const blob = await (await fetch(fileUrl(r.file), { cache: "no-store" })).blob();
          const file = new File([blob], name.replace(/[\\/:*?"<>|]+/g, " ").trim() + ".wav", { type: "audio/wav" });
          go("clone");
          for (let i = 0; i < 40 && !(pages.clone && pages.clone.loadFile && $("#clSrc")); i++) await sleep(50);
          await pages.clone.loadFile(file);
          const nm = $("#clName"); if (nm && !nm.value.trim()) nm.value = name.slice(0, 40);
          toast(r.duration >= 45 && pages.clone.mode !== "pro"
            ? `Đã chuyển sang Nhân bản giọng. Bản ghi dài ${Math.round(r.duration)} giây — nên chọn chế độ “Chuyên sâu” để giọng giống nhất.`
            : "Đã chuyển sang Nhân bản giọng — kiểm tra đoạn chọn rồi bấm tạo giọng như bình thường.", "ok", 8000);
          return;
        }
        const out = $("#edOut");
        out.innerHTML = "";
        const el = h(`<div class="result"><div class="row"><b>${esc(r.name)}</b><span class="badge">${esc(fmtSec(r.duration))}</span><span class="grow"></span>
          <button class="btn sm icon ghost" data-a="folder" title="Mở vị trí file">${icon("folder")}</button>
          <button class="btn sm" data-a="dl">${icon("download")} Tải về</button></div><div class="pl mt-s"></div></div>`);
        $(".pl", el).appendChild(new Player(fileUrl(r.file), { duration: r.duration }).el);
        $("[data-a=dl]", el).onclick = () => download(fileUrl(r.file, true));
        $("[data-a=folder]", el).onclick = () => openFolder(r.file);
        out.appendChild(el);
        toast("Đã xuất file — có trong mục Lịch sử", "ok");
      } catch (e) { toast(e.message, "err", 8000); }
      finally { btn.disabled = false; btn.innerHTML = old; }
    },

    /* ---------------- am luong, khoang lang, ghi am ---------------- */
    setGain(db) {
      if (!this.edl.length) return;
      const [A, B] = this.sel || [0, this.T];
      this.push();
      let e = splitAt(splitAt(this.edl, A), B), pos = 0;
      e = e.map((s) => {
        const L = segLen(s), mid = pos + L / 2;
        pos += L;
        if (mid > A && mid < B && s.src !== "silence") {
          const g = db === 0 ? 1 : Math.max(0.05, Math.min(8, (s.gain || 1) * Math.pow(10, db / 20)));
          return { ...s, gain: Math.round(g * 1000) / 1000 };
        }
        return s;
      });
      this.edl = e; this.changed();
      toast(db === 0 ? "Đã đưa âm lượng về như gốc" : `${db > 0 ? "Tăng" : "Giảm"} 3 dB ${this.sel ? "cho đoạn chọn" : "cho cả bài"}`, "ok", 1500);
    },
    async insertSilence() {
      const v = await promptDialog("Chèn khoảng lặng", "Độ dài (giây)", LS.get("edSilLen", "0.5"), { okText: "Chèn" });
      if (v == null) return;
      const d = Math.max(0.05, Math.min(30, Number(String(v).replace(",", ".")) || 0));
      if (!d) return;
      LS.set("edSilLen", String(d));
      const t = Math.min(this.cursor, this.T);
      this.push();
      const e = splitAt(this.edl, t);
      let pos = 0, i = 0;
      while (i < e.length && pos + segLen(e[i]) <= t + 1e-4) { pos += segLen(e[i]); i++; }
      e.splice(i, 0, { src: "silence", a: 0, b: d });
      this.edl = e; this.sel = [t, t + d]; this.changed();
    },
    async toggleRec() {
      const btn = $("#edRec");
      if (this.rec) {
        clearInterval(this.recTimer);
        const blob = await this.rec.stop();
        this.rec = null;
        btn.classList.remove("danger");
        btn.innerHTML = `${icon("record")} Ghi âm`;
        const f = new File([blob], `Ghi âm ${new Date().toLocaleTimeString("vi-VN").replace(/:/g, "-")}.webm`, { type: blob.type || "audio/webm" });
        this.addFiles([f]);
        return;
      }
      try {
        this.rec = new Recorder();
        await this.rec.start();
      } catch (e) { this.rec = null; toast("Không mở được micro: " + e.message, "err", 6000); return; }
      btn.classList.add("danger");
      const t0 = Date.now();
      const tick = () => { btn.innerHTML = `${icon("stop")} Dừng ghi (${fmtClock((Date.now() - t0) / 1000)})`; };
      tick(); this.recTimer = setInterval(tick, 500);
    },

    /* ---------------- tach giong khoi nhac nen ---------------- */
    async runJob(url, payload, progBox, btn) {
      btn.disabled = true;
      let job = null, cancelled = false, onCancel;
      const cancelP = new Promise((r) => { onCancel = r; });
      const pv = new ProgressView(progBox, { onCancel: async () => {
        if (!(await confirmCancel(job && job.title))) return false;
        // dung ngay tren giao dien; may chu dung o lan kiem tra tiep theo
        cancelled = true; cancelJob(job, { ask: false }); pv.remove(); btn.disabled = false; onCancel(null);
        return true;
      } });
      try {
        const r = await api.post(url, payload);
        if (cancelled) { if (r.job) cancelJob(r.job); return null; }
        if (r.result) { pv.remove(); return r.result; }
        job = r.job;
        const j = await Promise.race([pollJob(job, (x) => { job = x; if (!cancelled) pv.update(x); }), cancelP]);
        if (cancelled || !j) return null;
        pv.remove();
        return j.status === "done" ? j.result : null;
      } catch (e) { pv.remove(); if (!cancelled) toast(e.message, "err", 8000); return null; }
      finally { btn.disabled = false; }
    },
    async separate() {
      const [A, B] = this.scopeRange();
      const part = sliceRange(this.edl, A, B);
      if (!part.length) return;
      const r = await this.runJob("/api/editor/separate", { edl: part, name: $("#edName").value.trim() || "am thanh" }, $("#edSepProg"), $("#edSep"));
      if (!r) return;
      const keep = this.sepKeep.value;
      const src = await this.loadSource(keep === "music" ? r.music : r.vocals);
      this.push();
      this.edl = [...sliceRange(this.edl, 0, A), { src: src.id, a: 0, b: src.duration }, ...sliceRange(this.edl, B, this.T + 1)];
      this.sel = A > 0 || B < this.T ? [A, A + src.duration] : null;
      this.changed();
      toast(`Đã tách — đang giữ ${keep === "music" ? "nhạc nền" : "giọng nói"}. Không ưng thì bấm Hoàn tác.`, "ok", 6000);
    },

    /* ---------------- doan giong tot nhat ---------------- */
    async findBest() {
      const lo = Math.max(5, Number($("#edBestMin").value) || 8), hi = Math.max(lo + 1, Number($("#edBestMax").value) || 15);
      const key = JSON.stringify(this.edl);
      const r = await this.runJob("/api/editor/best", { edl: this.edl, min: lo, max: hi }, $("#edBestProg"), $("#edBest"));
      if (!r) return;
      this.best = r.best; this.anaKey = key;
      this.renderBest();
      if (this.best.length) { this.sel = [this.best[0].a, this.best[0].b]; this.cursor = this.sel[0]; this.ensureVisible(this.sel[0], this.sel[1]); this.draw(); }
    },
    renderBest() {
      const box = $("#edBestRes");
      if (!this.best) { box.innerHTML = ""; return; }
      if (!this.best.length) { box.innerHTML = `<div class="small muted">Không tìm thấy đoạn nào đủ nhiều tiếng nói.</div>`; return; }
      box.innerHTML = this.best.map((b, i) => `<div class="ed-best ed-best2" data-i="${i}">
        <div class="r1"><span class="badge ${i === 0 ? "ok" : ""}">${i === 0 ? "Tốt nhất" : "#" + (i + 1)}</span>
          <b>${fmtT(b.a)} → ${fmtT(b.b)}</b><span class="grow"></span>
          <button class="btn sm icon ghost" data-a="play" title="Nghe">${icon("play")}</button></div>
        <div class="r2"><span class="muted">${fmtSec(b.b - b.a)}${b.mos != null ? ` · độ sạch ${String(b.mos).replace(".", ",")}/5` : ""}</span><span class="grow"></span>
          <button class="btn sm ghost" data-a="sel">Chọn</button>
          <button class="btn sm primary" data-a="clone" title="Nhân bản giọng bằng đúng đoạn này">${icon("mic")} Nhân bản</button></div></div>`).join("");
      hydrateIcons(box);
      $$(".ed-best", box).forEach((el) => el.addEventListener("click", (e) => {
        const a = e.target.closest("[data-a]"); if (!a) return;
        const b = this.best[Number(el.dataset.i)];
        this.sel = [b.a, b.b]; this.cursor = b.a; this.ensureVisible(b.a, b.b); this.draw();
        if (a.dataset.a === "play") this.play(b.a, b.b);
        if (a.dataset.a === "clone") this.export(true, sliceRange(this.edl, b.a, b.b));
      }));
    },
    ensureVisible(a, b) {
      if (a < this.view0 || b > this.view0 + this.span) {
        this.span = Math.max(this.span, Math.min(this.T, (b - a) * 1.6));
        this.view0 = Math.max(0, Math.min(this.T - this.span, a - (this.span - (b - a)) / 2));
      }
    },

    /* ---------------- nguoi noi ---------------- */
    async findSpeakers() {
      const key = JSON.stringify(this.edl);
      const r = await this.runJob("/api/editor/speakers", { edl: this.edl, k: this.spkK.value }, $("#edSpkProg"), $("#edSpk"));
      if (!r) return;
      this.spk = r; this.anaKey = key;
      this.renderSpk(); this.draw();
    },
    spkColor(i) { return ["#ef4444", "#0ea5e9", "#22c55e", "#f59e0b", "#a855f7", "#ec4899"][i % 6]; },
    renderSpk() {
      const box = $("#edSpkRes"), leg = $("#edSpkLeg");
      if (!this.spk) { box.innerHTML = ""; leg.innerHTML = ""; return; }
      const tot = Array.from({ length: this.spk.speakers }, (_, i) => this.spk.segments.filter((s) => s.spk === i).reduce((x, s) => x + s.b - s.a, 0));
      leg.innerHTML = tot.map((_, i) => `<span><i style="background:${this.spkColor(i)}"></i>Người ${i + 1}</span>`).join("");
      box.innerHTML = `<div class="small muted mt-s">Tìm thấy <b>${this.spk.speakers}</b> người nói.</div>` + tot.map((d, i) => `<div class="ed-best" data-i="${i}">
        <span class="ed-spk-dot" style="background:${this.spkColor(i)}"></span><b class="small">Người ${i + 1}</b><span class="small muted">${fmtSec(d)}</span>
        <span class="grow"></span>
        <button class="btn sm icon ghost" data-a="play" title="Nghe thử">${icon("play")}</button>
        <button class="btn sm ghost" data-a="keep">Chỉ giữ</button>
        <button class="btn sm ghost danger" data-a="del">Xoá</button></div>`).join("");
      hydrateIcons(box);
      $$(".ed-best", box).forEach((el) => el.addEventListener("click", (e) => {
        const a = e.target.closest("[data-a]"); if (!a) return;
        const k = Number(el.dataset.i), segs = this.spk.segments.filter((s) => s.spk === k);
        if (a.dataset.a === "play") { const s0 = segs.reduce((m, s) => (s.b - s.a > m.b - m.a ? s : m), segs[0]); this.play(s0.a, Math.min(s0.b, s0.a + 8)); return; }
        this.push();
        if (a.dataset.a === "keep") {
          const pad = 0.08, out = [];
          segs.forEach((s) => out.push(...sliceRange(this.edl, Math.max(0, s.a - pad), Math.min(this.T, s.b + pad))));
          this.edl = out;
        } else {
          [...segs].sort((x, y) => y.a - x.a).forEach((s) => { this.edl = removeRange(this.edl, s.a, s.b); });
        }
        this.sel = null; this.view0 = 0; this.span = Math.max(1, this.T); this.changed();
        toast(a.dataset.a === "keep" ? `Đã chỉ giữ giọng Người ${k + 1}` : `Đã xoá giọng Người ${k + 1}`, "ok");
      }));
    },

    setSelMode(on) {
      this.selMode = on;
      const b = $("#edSelMode");
      b.classList.toggle("on", on);
      b.innerHTML = `${icon("crop")} ${on ? "Đang chọn vùng" : "Chọn vùng"}`;
      $("#edWave").classList.toggle("selmode", on);
      $("#edWaveHint").innerHTML = on
        ? "Kéo chuột trên sóng âm để <b>bôi đen một vùng</b> (Shift + bấm để nới vùng). Bấm lại nút “Đang chọn vùng” hoặc phím V để quay về kéo kim phát."
        : "Bấm hoặc giữ chuột kéo trên sóng âm để <b>di chuyển kim phát</b> tới vị trí bất kỳ, rồi bấm Phát (phím cách) để nghe từ đó. Muốn bôi đen một đoạn: bấm “Chọn vùng”.";
    },

    /* ---------------- the doan (keo tha doi thu tu) ---------------- */
    renderSegs() {
      const box = $("#edSegs");
      let pos = 0;
      box.innerHTML = this.edl.map((s, i) => {
        const sil = s.src === "silence";
        const src = sil ? { name: "Khoảng lặng", color: "#94a3b8" } : (this.sources[s.src] || {}), L = segLen(s);
        const db = s.gain && s.gain !== 1 ? Math.round(20 * Math.log10(s.gain)) : 0;
        const html = `<div class="ed-seg ${sil ? "sil" : ""}" draggable="true" data-i="${i}" style="--c:${src.color || "#888"}" title="${esc(src.name || "")}${sil ? "" : `: ${fmtT(s.a)} → ${fmtT(s.b)}`}">
          <span class="dot"></span><span class="nm">${sil ? "⏸ " : ""}${esc((src.name || "Đoạn").slice(0, 28))}</span><span class="du">${fmtSec(L)}</span>${db ? `<span class="badge">${db > 0 ? "+" : ""}${db} dB</span>` : ""}
          <button class="x" data-x="${i}" title="Xoá đoạn này">×</button></div>`;
        pos += L;
        return html;
      }).join("");
      $$(".ed-seg", box).forEach((el) => {
        el.addEventListener("click", (e) => {
          if (e.target.closest("[data-x]")) return;
          const i = Number(el.dataset.i);
          const a = total(this.edl.slice(0, i));
          this.sel = [a, a + segLen(this.edl[i])]; this.cursor = a; this.draw();
        });
        el.addEventListener("dragstart", (e) => { this.dragI = Number(el.dataset.i); e.dataTransfer.effectAllowed = "move"; el.classList.add("drag"); });
        el.addEventListener("dragend", () => el.classList.remove("drag"));
        el.addEventListener("dragover", (e) => { e.preventDefault(); el.classList.add("over"); });
        el.addEventListener("dragleave", () => el.classList.remove("over"));
        el.addEventListener("drop", (e) => {
          e.preventDefault(); el.classList.remove("over");
          const to = Number(el.dataset.i), from = this.dragI;
          if (from == null || from === to) return;
          this.push();
          const [m] = this.edl.splice(from, 1);
          this.edl.splice(to, 0, m);
          this.sel = null; this.changed();
        });
      });
      $$("[data-x]", box).forEach((b) => b.onclick = () => {
        this.push(); this.edl.splice(Number(b.dataset.x), 1); this.sel = null; this.changed();
      });
    },

    /* ---------------- song am ---------------- */
    t2x(t) { const W = this.canvas.clientWidth; return ((t - this.view0) / this.span) * W; },
    x2t(x) { const W = this.canvas.clientWidth; return Math.max(0, Math.min(this.T, this.view0 + (x / W) * this.span)); },
    zoom(f, at) {
      const T = this.T;
      if (!T) return;
      const c = at ?? (this.playing ? this.playT() : this.cursor);
      const ns = Math.max(0.5, Math.min(T, this.span * f));
      this.view0 = Math.max(0, Math.min(T - ns, c - (c - this.view0) * (ns / this.span)));
      this.span = ns; this.draw();
    },
    bindWave() {
      const wrap = $("#edWave");
      let down = null;
      wrap.addEventListener("mousedown", (e) => {
        if (!this.edl.length || e.button !== 0) return;
        e.preventDefault();
        const r = wrap.getBoundingClientRect(), t = this.x2t(e.clientX - r.left);
        if (e.shiftKey) {
          const a = this.sel ? this.sel[0] : this.cursor;
          this.sel = [Math.min(a, t), Math.max(a, t)]; this.draw(); return;
        }
        if (!this.selMode) {
          // Keo kim phat: di chuyen toi vi tri bat ky; dang phat thi tam dung, tha chuot phat tiep tu cho moi
          const wasPlaying = this.playing;
          if (wasPlaying) this.stop();
          this.cursor = t; wrap.classList.add("scrub"); this.draw();
          const move = (ev) => {
            const x = ev.clientX - r.left;
            this.cursor = this.x2t(x);
            // keo ra mep -> tu cuon
            if (x > r.width - 8 && this.view0 + this.span < this.T) this.view0 = Math.min(this.T - this.span, this.view0 + this.span * 0.02);
            if (x < 8 && this.view0 > 0) this.view0 = Math.max(0, this.view0 - this.span * 0.02);
            this.draw();
          };
          const up = () => {
            document.removeEventListener("mousemove", move); document.removeEventListener("mouseup", up);
            wrap.classList.remove("scrub");
            if (this.sel && (this.cursor < this.sel[0] || this.cursor >= this.sel[1])) this.sel = null;
            this.draw();
            if (wasPlaying) this.play(this.cursor, this.sel ? this.sel[1] : undefined);
          };
          document.addEventListener("mousemove", move); document.addEventListener("mouseup", up);
          return;
        }
        down = { t, x: e.clientX, moved: false };
        const move = (ev) => {
          const t2 = this.x2t(ev.clientX - r.left);
          if (Math.abs(ev.clientX - down.x) > 3) down.moved = true;
          if (down.moved) { this.sel = [Math.min(down.t, t2), Math.max(down.t, t2)]; this.draw(); }
        };
        const up = () => {
          document.removeEventListener("mousemove", move); document.removeEventListener("mouseup", up);
          if (!down.moved) { this.sel = null; this.cursor = down.t; if (this.playing) this.play(this.cursor); }
          else if (this.sel && this.sel[1] - this.sel[0] < 0.02) this.sel = null;
          else if (this.sel) this.cursor = this.sel[0];
          down = null; this.draw();
        };
        document.addEventListener("mousemove", move); document.addEventListener("mouseup", up);
      });
      wrap.addEventListener("wheel", (e) => {
        if (!this.edl.length) return;
        e.preventDefault();
        const r = wrap.getBoundingClientRect();
        if (e.ctrlKey || e.metaKey) this.zoom(e.deltaY > 0 ? 1.25 : 0.8, this.x2t(e.clientX - r.left));
        else { this.view0 = Math.max(0, Math.min(this.T - this.span, this.view0 + (e.deltaY + e.deltaX) / 800 * this.span)); this.draw(); }
      }, { passive: false });
    },
    draw() {
      const cv = this.canvas;
      if (!cv || !cv.isConnected) return;
      const W = cv.clientWidth, H = cv.clientHeight, dpr = window.devicePixelRatio || 1;
      if (!W) return;
      cv.width = W * dpr; cv.height = H * dpr;
      const g = cv.getContext("2d");
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      g.clearRect(0, 0, W, H);
      const T = this.T, mid = H / 2;
      $("#edTot").textContent = fmtT(T);
      $("#edCur").textContent = fmtT(this.playing ? this.playT() : this.cursor);
      const sk = (this.sel ? this.sel.join(",") : "") + "|" + T.toFixed(2);
      if (sk !== this.scopeKey) { this.scopeKey = sk; this.renderScope(); }
      const sb = $("#edSelB");
      sb.classList.toggle("hidden", !this.sel);
      if (this.sel) sb.textContent = `Đang chọn ${fmtT(this.sel[0])} → ${fmtT(this.sel[1])} (${fmtSec(this.sel[1] - this.sel[0])})`;
      const sc = $("#edScroll");
      sc.disabled = this.span >= T - 0.01;
      sc.value = T > this.span ? Math.round((this.view0 / (T - this.span)) * 1000) : 0;
      if (!T) return;
      // vung chon
      if (this.sel) {
        const x0 = this.t2x(this.sel[0]), x1 = this.t2x(this.sel[1]);
        g.fillStyle = "rgba(99,102,241,.14)"; g.fillRect(x0, 0, x1 - x0, H);
      }
      // song am tung doan
      let pos = 0;
      const v0 = this.view0, v1 = this.view0 + this.span;
      this.edl.forEach((s, i) => {
        const L = segLen(s), p0 = pos, p1 = pos + L;
        pos = p1;
        if (p1 < v0 || p0 > v1) return;
        const xa = Math.max(0, Math.floor(this.t2x(p0))), xb = Math.min(W, Math.ceil(this.t2x(p1)));
        if (s.src === "silence") {
          g.fillStyle = "rgba(148,163,184,.18)"; g.fillRect(xa, 0, xb - xa, H);
          g.fillStyle = "rgba(148,163,184,.8)"; g.fillRect(xa, mid, xb - xa, 1);
          if (i > 0) { g.fillStyle = "rgba(0,0,0,.35)"; g.fillRect(xa, 0, 1, H); }
          return;
        }
        const src = this.sources[s.src];
        if (!src) return;
        const gn = s.gain || 1;
        g.fillStyle = src.color + (i % 2 ? "1a" : "10");
        g.fillRect(xa, 0, xb - xa, H);
        g.fillStyle = src.color;
        for (let x = xa; x < xb; x++) {
          const t0 = this.x2t(x) - p0 + s.a, t1 = this.x2t(x + 1) - p0 + s.a;
          let b0 = Math.floor(t0 * src.bsr), b1 = Math.max(b0 + 1, Math.ceil(t1 * src.bsr));
          b0 = Math.max(0, b0); b1 = Math.min(src.mn.length, b1);
          let lo = 0, hi = 0;
          for (let k = b0; k < b1; k++) { if (src.mn[k] < lo) lo = src.mn[k]; if (src.mx[k] > hi) hi = src.mx[k]; }
          hi = Math.min(1, hi * gn); lo = Math.max(-1, lo * gn);
          const y0 = mid - hi * (mid - 4), y1 = mid - lo * (mid - 4);
          g.fillRect(x, y0, 1, Math.max(1, y1 - y0));
        }
        if (i > 0) { g.fillStyle = "rgba(0,0,0,.35)"; g.fillRect(xa, 0, 1, H); }
      });
      // dai mau nguoi noi
      if (this.spk) {
        for (const sg of this.spk.segments) {
          if (sg.b < v0 || sg.a > v1) continue;
          const xa = this.t2x(sg.a), xb = this.t2x(sg.b);
          g.fillStyle = this.spkColor(sg.spk); g.fillRect(xa, 0, Math.max(1, xb - xa), 5);
        }
      }
      // doan tot nhat
      if (this.best) this.best.forEach((b, i) => {
        const xa = this.t2x(b.a), xb = this.t2x(b.b);
        g.strokeStyle = i ? "rgba(34,197,94,.5)" : "rgba(34,197,94,.95)"; g.lineWidth = i ? 1 : 2;
        g.strokeRect(xa + 1, 7, xb - xa - 2, H - 22);
      });
      // con tro
      const cx = this.t2x(this.playing ? this.playT() : this.cursor);
      g.fillStyle = "#ef4444"; g.fillRect(cx - 0.75, 0, 2, H);
      g.beginPath(); g.moveTo(cx - 6, 0); g.lineTo(cx + 6, 0); g.lineTo(cx, 8); g.closePath(); g.fill();
      // thuoc thoi gian
      g.fillStyle = "rgba(100,110,130,.9)"; g.font = "10px system-ui";
      const step = [0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300].find((st) => (st / this.span) * W > 70) || 600;
      for (let t = Math.ceil(v0 / step) * step; t < v1; t += step) {
        const x = this.t2x(t);
        g.fillRect(x, H - 5, 1, 5);
        g.fillText(fmtT(t).replace(/\.00$/, ""), x + 3, H - 3);
      }
    },

    /* ---------------- phat ---------------- */
    playT() { return this.playFrom + (this.ctx.currentTime - this.playStart); },
    togglePlay() {
      if (this.playing) { const t = this.playT(); this.stop(); this.cursor = Math.min(t, this.T); this.draw(); return; }
      if (this.sel) {
        const inSel = this.cursor >= this.sel[0] && this.cursor < this.sel[1] - 0.02;
        this.play(inSel ? this.cursor : this.sel[0], this.sel[1]);
      } else this.play(this.cursor >= this.T - 0.05 ? 0 : this.cursor);
    },
    play(from, to) {
      this.stop();
      const ctx = this.ensureCtx();
      ctx.resume();
      to = to ?? this.T;
      const start = ctx.currentTime + 0.05;
      let pos = 0;
      for (const s of this.edl) {
        const L = segLen(s), p0 = pos, p1 = pos + L;
        pos = p1;
        if (p1 <= from || p0 >= to) continue;
        const src = this.sources[s.src];
        if (!src) continue;   // khoang lang: khong can phat gi
        const a = Math.max(p0, from), b = Math.min(p1, to);
        const n = ctx.createBufferSource();
        n.buffer = src.buf;
        if (s.gain && s.gain !== 1) { const gn = ctx.createGain(); gn.gain.value = s.gain; n.connect(gn); gn.connect(this.gain); }
        else n.connect(this.gain);
        n.start(start + (a - from), s.a + (a - p0), b - a);
        this.nodes.push(n);
      }
      this.playing = true; this.playFrom = from; this.playStart = start; this.playTo = to;
      $("#edPlay").innerHTML = `${icon("pause")} Dừng`;
      const tick = () => {
        if (!this.playing) return;
        const t = this.playT();
        if (t >= this.playTo) { this.stop(); this.cursor = this.sel ? this.sel[0] : Math.min(this.playTo, this.T); this.draw(); return; }
        if (t > this.view0 + this.span) { this.view0 = Math.min(this.T - this.span, t); }
        this.draw();
        this.raf = requestAnimationFrame(tick);
      };
      this.raf = requestAnimationFrame(tick);
    },
    stop() {
      this.nodes.forEach((n) => { try { n.stop(); } catch {} });
      this.nodes = [];
      if (this.playing) { this.playing = false; cancelAnimationFrame(this.raf); }
      const b = $("#edPlay"); if (b) b.innerHTML = `${icon("play")} Phát`;
    },
    onKey(e) {
      if (location.hash !== "#/editor" || !this.edl.length) return;
      const tag = (e.target.tagName || "").toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "select" || e.target.isContentEditable) return;
      if (e.code === "Space") { e.preventDefault(); this.togglePlay(); }
      else if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); this.cutSel(); }
      else if (e.key === "s" || e.key === "S") { if (!e.ctrlKey && !e.metaKey) { e.preventDefault(); this.split(); } }
      else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { e.preventDefault(); e.shiftKey ? this.redo() : this.undo(); }
      else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") { e.preventDefault(); this.redo(); }
      else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a") { e.preventDefault(); this.sel = [0, this.T]; this.draw(); }
      else if (e.key === "Escape") { this.sel = null; if (this.selMode) this.setSelMode(false); this.draw(); }
      else if ((e.key === "v" || e.key === "V") && !e.ctrlKey && !e.metaKey) { e.preventDefault(); this.setSelMode(!this.selMode); }
      else if (e.key === "Home") { this.cursor = 0; this.view0 = 0; this.draw(); }
      else if (e.key === "End") { this.cursor = this.T; this.view0 = Math.max(0, this.T - this.span); this.draw(); }
    },
  };
})();
