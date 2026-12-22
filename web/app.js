/* MS-80 // Frontend WebView2 100% Local (Lista Virtualizada + OLED Dot-Matrix + Bridge Assíncrona) */
(() => {
  "use strict";

  const ROW_HEIGHT = 40;
  const POOL_SIZE = 28;

  const FORMATS = ["mp3", "wav", "flac", "m4a"];
  const BITRATES = ["320k", "192k", "128k", "auto"];
  const ENGINES = ["auto", "yt-dlp"];

  // -------------------------------------------------------------------------
  // Bitmap 5x7 Dot-Matrix para o visor OLED emoldurado
  // -------------------------------------------------------------------------
  const DOT_GLYPHS = {
    "0": [".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."],
    "1": ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "2": [".###.", "#...#", "....#", "..##.", ".#...", "#....", "#####"],
    "3": ["####.", "....#", "....#", ".###.", "....#", "....#", "####."],
    "4": ["...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."],
    "5": ["#####", "#....", "####.", "....#", "....#", "#...#", ".###."],
    "6": [".###.", "#....", "####.", "#...#", "#...#", "#...#", ".###."],
    "7": ["#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."],
    "8": [".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."],
    "9": [".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."],
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "G": [".####", "#....", "#....", "#..##", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "J": ["..###", "...#.", "...#.", "...#.", "#..#.", "#..#.", ".##.."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#...#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "Q": [".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#...#", "#.#.#", "##.##", "#...#"],
    "X": ["#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    ":": [".....", "..#..", "..#..", ".....", "..#..", "..#..", "....."],
    ".": [".....", ".....", ".....", ".....", ".....", "..#..", "..#.."],
    "/": ["....#", "...#.", "...#.", "..#..", ".#...", ".#...", "#...."],
    "%": ["##..#", "##.#.", "...#.", "..#..", ".#...", ".#.##", "#..##"],
    "-": [".....", ".....", ".....", ".###.", ".....", ".....", "....."],
    "_": [".....", ".....", ".....", ".....", ".....", ".....", "#####"],
    "+": [".....", "..#..", "..#..", "#####", "..#..", "..#..", "....."],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    "#": [".#.#.", "#####", ".#.#.", ".#.#.", "#####", ".#.#.", "....."],
    "[": [".###.", ".#...", ".#...", ".#...", ".#...", ".#...", ".###."],
    "]": [".###.", "...#.", "...#.", "...#.", "...#.", "...#.", ".###."],
    "(": ["..##.", ".#...", "#....", "#....", "#....", ".#...", "..##."],
    ")": [".##..", "...#.", "....#", "....#", "....#", "...#.", ".##.."],
    "·": [".....", ".....", ".....", "..#..", ".....", ".....", "....."],
    " ": [".....", ".....", ".....", ".....", ".....", ".....", "....."]
  };

  function sanitizeOledText(raw) {
    return String(raw || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toUpperCase();
  }

  function drawDotMatrixText(ctx, x, y, text, color, step, radius, alignRight = false, squareDots = false) {
    const upper = sanitizeOledText(text);
    const charW = 5 * step;
    const gap = step * 1.35;
    const totalW = upper.length * charW + Math.max(0, upper.length - 1) * gap;
    let cxStart = alignRight ? x - totalW : x;
    ctx.fillStyle = color;
    const side = radius * 2;

    for (let i = 0; i < upper.length; i++) {
      const glyph = DOT_GLYPHS[upper[i]] || DOT_GLYPHS[" "];
      for (let r = 0; r < 7; r++) {
        const rowStr = glyph[r];
        const cy = y + r * step + step * 0.5;
        for (let c = 0; c < 5; c++) {
          if (rowStr[c] === "#") {
            const cx = cxStart + c * step + step * 0.5;
            if (squareDots) {
              ctx.fillRect(cx - radius, cy - radius, side, side);
            } else {
              ctx.beginPath();
              ctx.arc(cx, cy, radius, 0, Math.PI * 2);
              ctx.fill();
            }
          }
        }
      }
      cxStart += charW + gap;
    }
    return totalW;
  }

  // -------------------------------------------------------------------------
  // Estado Global do Frontend
  // -------------------------------------------------------------------------
  const state = {
    theme: "field",
    mode: "audio",
    tracks: [],
    selectedIndex: -1,
    capacity: {
      mode: "audio",
      percent: 0,
      status_level: "ok",
      overflow_first_index: null,
      overflow_tracks_count: 0,
      track_count: 0,
      main_value: "00:00",
      limit_label: "/ 80:00 MIN",
      secondary_label: "0.0 MB",
      remaining_text: "LIVRE 80:00"
    },
    preview: {
      state: "stopped",
      track_id: null,
      filename: "",
      position_sec: 0,
      position_str: "00:00",
      duration_sec: 0,
      duration_str: "00:00",
      progress: 0
    },
    config: {
      download_dir: "",
      download_format: "mp3",
      download_bitrate: "320k",
      download_engine: "auto",
      auto_add_downloaded: true
    },
    isDownloading: false,
    isExporting: false,
    clearArmed: false,
    clearTimer: null,
    logVisible: false,
    lastStatusText: "READY · ADICIONE MUSICAS OU BAIXE VIA SPOTIFY / YOUTUBE",
    lastStatusLevel: "info",
    knobAngles: {
      mode: -35,
      tracks: 15,
      level: -120,
      finish: -30
    },
    oled: {
      displayPercent: 0,
      discAngle: 0,
      spinVel: 0,
      pulsePhase: 0,
      rafId: null
    },
    drag: {
      active: false,
      pointerId: null,
      srcIndex: -1,
      dstIndex: -1,
      autoScrollTimer: null,
      lastClientY: 0
    }
  };

  // -------------------------------------------------------------------------
  // Ponte Backend (pywebview nativo + fallback HTTP para --serve-test)
  // -------------------------------------------------------------------------
  function hasPywebview() {
    return Boolean(window.pywebview && window.pywebview.api);
  }

  async function apiCall(method, ...args) {
    if (hasPywebview()) {
      return await window.pywebview.api[method](...args);
    }
    const resp = await fetch(`/api/${method}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ args })
    });
    return await resp.json();
  }

  // -------------------------------------------------------------------------
  // Referências de Elementos DOM
  // -------------------------------------------------------------------------
  const dom = {};

  function cacheDom() {
    dom.speakerTile = document.getElementById("speakerTile");
    dom.oledCanvas = document.getElementById("oledCanvas");
    dom.powerLed = document.getElementById("powerLed");
    dom.titleDragBar = document.getElementById("titleDragBar");
    dom.btnWinMin = document.getElementById("btnWinMin");
    dom.btnWinMax = document.getElementById("btnWinMax");
    dom.btnWinClose = document.getElementById("btnWinClose");

    dom.previewStrip = document.getElementById("previewStrip");
    dom.previewToggleBtn = document.getElementById("previewToggleBtn");
    dom.previewStopBtn = document.getElementById("previewStopBtn");
    dom.iconPlayGlyph = document.getElementById("iconPlayGlyph");
    dom.playLed = document.getElementById("playLed");
    dom.previewName = document.getElementById("previewName");
    dom.previewSeekTrack = document.getElementById("previewSeekTrack");
    dom.previewSeekFill = document.getElementById("previewSeekFill");
    dom.previewTime = document.getElementById("previewTime");

    dom.encMode = document.getElementById("encMode");
    dom.encFormat = document.getElementById("encFormat");
    dom.encRate = document.getElementById("encRate");
    dom.encFinish = document.getElementById("encFinish");
    dom.knobModeCap = document.getElementById("knobModeCap");
    dom.knobFormatCap = document.getElementById("knobFormatCap");
    dom.knobRateCap = document.getElementById("knobRateCap");
    dom.knobFinishCap = document.getElementById("knobFinishCap");
    dom.valMode = document.getElementById("valMode");
    dom.valFormat = document.getElementById("valFormat");
    dom.valRate = document.getElementById("valRate");
    dom.valFinish = document.getElementById("valFinish");
    dom.overLed = document.getElementById("overLed");
    dom.engineLed = document.getElementById("engineLed");
    dom.syncLed = document.getElementById("syncLed");
    dom.logLed = document.getElementById("logLed");

    dom.engineBadge = document.getElementById("engineBadge");
    dom.downloadInput = document.getElementById("downloadInput");
    dom.btnFormat = document.getElementById("btnFormat");
    dom.btnBitrate = document.getElementById("btnBitrate");
    dom.btnEngine = document.getElementById("btnEngine");
    dom.btnPickDlDir = document.getElementById("btnPickDlDir");
    dom.btnDownload = document.getElementById("btnDownload");
    dom.iconDownloadGlyph = document.getElementById("iconDownloadGlyph");
    dom.lblDownloadBtn = document.getElementById("lblDownloadBtn");
    dom.chkAutoAdd = document.getElementById("chkAutoAdd");
    dom.btnMenuAutoAdd = document.getElementById("btnMenuAutoAdd");
    dom.tagAutoAdd = document.getElementById("tagAutoAdd");
    dom.dlProgressFill = document.getElementById("dlProgressFill");
    dom.dlStatusText = document.getElementById("dlStatusText");
    dom.btnToggleLog = document.getElementById("btnToggleLog");
    dom.lblToggleLog = document.getElementById("lblToggleLog");
    dom.logDrawer = document.getElementById("logDrawer");

    dom.btnGroupProj = document.getElementById("btnGroupProj");
    dom.popoverProj = document.getElementById("popoverProj");
    dom.btnGroupFile = document.getElementById("btnGroupFile");
    dom.popoverFile = document.getElementById("popoverFile");

    dom.btnAddFiles = document.getElementById("btnAddFiles");
    dom.btnAddFolder = document.getElementById("btnAddFolder");
    dom.btnClear = document.getElementById("btnClear");
    dom.dotClear = document.getElementById("dotClear");
    dom.lblClear = document.getElementById("lblClear");
    dom.btnOpenJson = document.getElementById("btnOpenJson");
    dom.btnSaveJson = document.getElementById("btnSaveJson");
    dom.btnExportTxt = document.getElementById("btnExportTxt");
    dom.btnExportM3u = document.getElementById("btnExportM3u");
    dom.btnExportFolder = document.getElementById("btnExportFolder");
    dom.lblExportFolder = document.getElementById("lblExportFolder");

    dom.trackHeader = document.getElementById("trackHeader");
    dom.listViewport = document.getElementById("listViewport");
    dom.virtualScroller = document.getElementById("virtualScroller");
    dom.virtualSpacer = document.getElementById("virtualSpacer");
    dom.virtualPool = document.getElementById("virtualPool");
    dom.emptyState = document.getElementById("emptyState");

    dom.statusDot = document.getElementById("statusDot");
    dom.statusText = document.getElementById("statusText");
    dom.btnOpenExportDir = document.getElementById("btnOpenExportDir");
    dom.dropOverlay = document.getElementById("dropOverlay");
  }

  function buildSpeakerGrille() {
    const frag = document.createDocumentFragment();
    for (let r = 0; r < 8; r++) {
      for (let c = 0; c < 8; c++) {
        const dot = document.createElement("span");
        const isCorner = (r === 0 || r === 7) && (c === 0 || c === 7);
        dot.className = isCorner ? "spk-hole corner-skip" : "spk-hole";
        frag.appendChild(dot);
      }
    }
    dom.speakerTile.appendChild(frag);
  }

  // -------------------------------------------------------------------------
  // Micro-feedbacks Físicos (~60 ms): Blink do Display, Detent de Knob, Teclas
  // -------------------------------------------------------------------------
  let blinkTimer = null;

  function triggerDisplayBlink() {
    if (!dom.oledCanvas) return;
    dom.oledCanvas.classList.add("is-blinking");
    if (blinkTimer) clearTimeout(blinkTimer);
    blinkTimer = setTimeout(() => {
      if (dom.oledCanvas) dom.oledCanvas.classList.remove("is-blinking");
      blinkTimer = null;
    }, 62);
  }

  function pulseKeySink(btnEl) {
    if (!btnEl) return;
    btnEl.classList.add("is-pressed");
    setTimeout(() => btnEl.classList.remove("is-pressed"), 75);
  }

  // -------------------------------------------------------------------------
  // Barra de Status (Zero pop-ups)
  // -------------------------------------------------------------------------
  function setStatus(message, level = "info", remember = true) {
    const msg = String(message || "").toUpperCase();
    if (remember) {
      state.lastStatusText = msg;
      state.lastStatusLevel = level;
    }
    if (dom.statusText) dom.statusText.textContent = msg;
    if (dom.statusDot) {
      dom.statusDot.classList.toggle("lit-orange", level === "error");
      dom.statusDot.classList.toggle("lit-amber", level === "warn");
      dom.statusDot.classList.toggle("lit-green", level === "ok");
    }
  }

  function restoreStatus() {
    setStatus(state.lastStatusText, state.lastStatusLevel, false);
  }

  // -------------------------------------------------------------------------
  // Visor OLED Dot-Matrix (Canvas High-DPI + Animação Sob Demanda)
  // -------------------------------------------------------------------------
  function drawOLED() {
    const canvas = dom.oledCanvas;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    if (rect.width < 20 || rect.height < 20) return;

    const dpr = window.devicePixelRatio || 1;
    const targetW = Math.round(rect.width * dpr);
    const targetH = Math.round(rect.height * dpr);
    if (canvas.width !== targetW || canvas.height !== targetH) {
      canvas.width = targetW;
      canvas.height = targetH;
    }

    const ctx = canvas.getContext("2d");
    ctx.save();
    ctx.scale(dpr, dpr);

    const w = rect.width;
    const h = rect.height;
    const cs = getComputedStyle(document.documentElement);
    const lcdBg = cs.getPropertyValue("--lcd-bg").trim() || "#121210";
    const lcdRim = cs.getPropertyValue("--lcd-inner-rim").trim() || "#262623";
    const lcdText = cs.getPropertyValue("--lcd-text").trim() || "#EFECE6";
    const lcdMuted = cs.getPropertyValue("--lcd-muted").trim() || "#7D7B75";
    const lcdTrack = cs.getPropertyValue("--lcd-track").trim() || "#242421";
    const lcdOk = cs.getPropertyValue("--lcd-ok").trim() || "#4CC38A";
    const lcdWarn = cs.getPropertyValue("--lcd-warn").trim() || "#E5A93C";
    const lcdOver = cs.getPropertyValue("--lcd-over").trim() || "#F2511B";
    const accent = cs.getPropertyValue("--accent").trim() || "#F2511B";

    const cap = state.capacity;
    const statusCol = cap.status_level === "over" ? lcdOver : (cap.status_level === "warn" ? lcdWarn : lcdOk);

    ctx.fillStyle = lcdBg;
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = lcdRim;
    ctx.lineWidth = 1;
    ctx.strokeRect(0.5, 0.5, w - 1, h - 1);

    // Mini disco vetorial à esquerda
    const cx = 42;
    const cy = h * 0.5;
    const rOuter = 24;
    ctx.strokeStyle = lcdTrack;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(cx, cy, rOuter, 0, Math.PI * 2);
    ctx.stroke();

    const pctRatio = Math.min(1, Math.max(0, state.oled.displayPercent / 100));
    if (pctRatio > 0.002) {
      ctx.strokeStyle = statusCol;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(cx, cy, rOuter, -Math.PI * 0.5, -Math.PI * 0.5 + pctRatio * Math.PI * 2);
      ctx.stroke();
    }

    const rDisc = 17;
    ctx.strokeStyle = lcdText;
    ctx.lineWidth = 1.15;
    ctx.beginPath();
    ctx.arc(cx, cy, rDisc, 0, Math.PI * 2);
    ctx.stroke();

    const isPlaying = state.preview.state === "playing";
    const isSync = state.isDownloading;
    [0, 120, 240].forEach((offset, idx) => {
      const rad = ((state.oled.discAngle + offset) * Math.PI) / 180;
      ctx.strokeStyle = (idx === 0 && (isPlaying || isSync)) ? accent : lcdMuted;
      ctx.lineWidth = 1.35;
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(rad) * 6.5, cy + Math.sin(rad) * 6.5);
      ctx.lineTo(cx + Math.cos(rad) * 14.5, cy + Math.sin(rad) * 14.5);
      ctx.stroke();
    });

    ctx.fillStyle = lcdBg;
    ctx.strokeStyle = lcdText;
    ctx.lineWidth = 1.15;
    ctx.beginPath();
    ctx.arc(cx, cy, 4.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();

    // Divisória interna
    const divX = 80;
    ctx.strokeStyle = lcdTrack;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(divX + 0.5, 10);
    ctx.lineTo(divX + 0.5, h - 10);
    ctx.stroke();

    const lx = divX + 14;
    const rx = w - 14;

    // BANDA 1: Capacidade total do CD em Dot-Matrix 5x7
    const valW = drawDotMatrixText(ctx, lx, 8, cap.main_value, lcdText, 2.7, 0.98, false, false);
    drawDotMatrixText(ctx, lx + valW + 10, 9, cap.limit_label, lcdMuted, 1.32, 0.56, false, true);
    drawDotMatrixText(ctx, lx + valW + 10, 20, cap.remaining_text, statusCol, 1.32, 0.56, false, true);

    // Lamp de status + contagem de faixas à direita (Banda 1)
    let lampText = "IDLE";
    let lampCol = lcdMuted;
    const pulseOn = (0.5 + 0.5 * Math.sin(state.oled.pulsePhase)) > 0.35;
    if (cap.status_level === "over") {
      lampText = "OVER";
      lampCol = pulseOn ? accent : lcdMuted;
    } else if (isSync) {
      lampText = "SYNC";
      lampCol = pulseOn ? accent : lcdMuted;
    } else if (isPlaying) {
      lampText = "PLAY";
      lampCol = accent;
    } else if (state.preview.state === "paused") {
      lampText = "PAUS";
      lampCol = lcdWarn;
    }
    drawDotMatrixText(ctx, rx, 8, lampText, lampCol, 1.6, 0.64, true, true);

    const trkPad = String(cap.track_count).padStart(2, "0");
    drawDotMatrixText(ctx, rx, 21, `${trkPad} TRK · ${cap.secondary_label}`, lcdMuted, 1.25, 0.52, true, true);

    // Divisória horizontal sutil entre Totais do CD e Inspetor da Faixa Selecionada
    ctx.strokeStyle = lcdTrack;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(lx, 35.5);
    ctx.lineTo(rx, 35.5);
    ctx.stroke();

    // BANDA 2: Tamanho (MB), formato e dados da faixa selecionada (exibidos SÓ no display!)
    const selTrack = (state.selectedIndex >= 0 && state.selectedIndex < state.tracks.length)
      ? state.tracks[state.selectedIndex]
      : null;

    if (selTrack) {
      const numStr = String(state.selectedIndex + 1).padStart(2, "0");
      const rawName = String(selTrack.filename || "");
      const dotPos = rawName.lastIndexOf(".");
      const extStr = (dotPos > 0 ? rawName.slice(dotPos + 1) : "AUD").toUpperCase();
      const stemRaw = dotPos > 0 ? rawName.slice(0, dotPos) : rawName;

      const isSelPreview = state.preview.track_id === selTrack.id && state.preview.state !== "stopped";
      const timeMeta = isSelPreview
        ? `${state.preview.position_str}/${selTrack.duration_str}`
        : selTrack.duration_str;
      const rightMeta = `${selTrack.size_str} · ${extStr} · ${timeMeta}`;

      const badgeW = drawDotMatrixText(ctx, lx, 42, `[${numStr}]`, accent, 1.38, 0.58, false, true);
      const rightW = drawDotMatrixText(ctx, rx, 42, rightMeta, lcdText, 1.35, 0.56, true, true);

      const availPx = Math.max(40, (rx - rightW - 14) - (lx + badgeW + 8));
      const maxChars = Math.max(6, Math.floor(availPx / (6.35 * 1.35)));
      const cleanStem = stemRaw.length > maxChars ? `${stemRaw.slice(0, maxChars - 2)}..` : stemRaw;
      drawDotMatrixText(ctx, lx + badgeW + 8, 42, cleanStem, lcdText, 1.35, 0.56, false, true);
    } else if (state.tracks.length > 0) {
      drawDotMatrixText(ctx, lx, 42, "SELECT TRACK FOR SIZE / FMT", lcdMuted, 1.3, 0.54, false, true);
      drawDotMatrixText(ctx, rx, 42, "44.1KHZ · 16B", lcdMuted, 1.3, 0.54, true, true);
    } else {
      drawDotMatrixText(ctx, lx, 42, "NO DISC TRACKS LOADED", lcdMuted, 1.3, 0.54, false, true);
      drawDotMatrixText(ctx, rx, 42, "CDR-80 / ISO", lcdMuted, 1.3, 0.54, true, true);
    }

    // BANDA 3: Barra fina OLED com marcador de 85%
    const bx0 = lx;
    const bx1 = rx;
    const bw = Math.max(60, bx1 - bx0);
    const by = h - 22;
    const bh = 4;

    ctx.fillStyle = lcdTrack;
    ctx.fillRect(bx0, by, bw, bh);
    if (pctRatio > 0.002) {
      ctx.fillStyle = statusCol;
      ctx.fillRect(bx0, by, bw * pctRatio, bh);
    }

    const m85 = bx0 + bw * 0.85;
    ctx.strokeStyle = lcdWarn;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(m85 + 0.5, by - 2);
    ctx.lineTo(m85 + 0.5, by + bh + 2);
    ctx.stroke();

    drawDotMatrixText(ctx, bx0, h - 12, "0", lcdMuted, 1.15, 0.48, false, true);
    drawDotMatrixText(ctx, bx0 + bw * 0.5 - 6, h - 12, "50", lcdMuted, 1.15, 0.48, false, true);
    drawDotMatrixText(ctx, bx0 + bw * 0.85 - 6, h - 12, "85", lcdWarn, 1.15, 0.48, false, true);
    drawDotMatrixText(ctx, bx1, h - 12, "100%", lcdMuted, 1.15, 0.48, true, true);

    ctx.restore();
  }

  function scheduleOledAnimation() {
    if (state.oled.rafId !== null) return;

    const step = () => {
      let keepRunning = false;
      const targetPct = Math.max(0, state.capacity.percent || 0);
      const diff = targetPct - state.oled.displayPercent;
      if (Math.abs(diff) > 0.08) {
        state.oled.displayPercent += diff * 0.22;
        keepRunning = true;
      } else if (state.oled.displayPercent !== targetPct) {
        state.oled.displayPercent = targetPct;
      }

      const isPlaying = state.preview.state === "playing";
      const targetVel = isPlaying ? 5.2 : (state.isDownloading ? 3.4 : 0);
      const vDiff = targetVel - state.oled.spinVel;
      if (Math.abs(vDiff) > 0.05) {
        state.oled.spinVel += vDiff * 0.14;
      } else {
        state.oled.spinVel = targetVel;
      }

      if (state.oled.spinVel > 0.06) {
        state.oled.discAngle = (state.oled.discAngle + state.oled.spinVel) % 360;
        keepRunning = true;
      }

      if (state.isDownloading || state.capacity.status_level === "over") {
        state.oled.pulsePhase = (state.oled.pulsePhase + 0.16) % (Math.PI * 2);
        keepRunning = true;
      }

      drawOLED();

      if (keepRunning) {
        state.oled.rafId = requestAnimationFrame(step);
      } else {
        state.oled.rafId = null;
      }
    };

    state.oled.rafId = requestAnimationFrame(step);
  }

  // -------------------------------------------------------------------------
  // Lista Virtualizada para 500+ Faixas (Pool fixo de 28 nós DOM)
  // -------------------------------------------------------------------------
  const poolRows = [];

  function initVirtualPool() {
    const frag = document.createDocumentFragment();
    for (let i = 0; i < POOL_SIZE; i++) {
      const el = document.createElement("div");
      el.className = "track-row track-grid hidden";
      el.dataset.slot = String(i);
      el.innerHTML = `
        <div class="row-marker"></div>
        <div class="col-handle" title="Arraste para reordenar">⠿</div>
        <div class="col-index">01</div>
        <div class="col-name-wrap">
          <span class="row-play-pip hidden" aria-hidden="true">▶</span>
          <span class="col-name"></span>
        </div>
        <div class="col-time">00:00</div>
        <div class="col-del"><button class="del-btn" type="button" title="Remover">✕</button></div>
        <div class="row-inline-progress"></div>
      `;

      const refs = {
        el,
        trackIndex: -1,
        trackId: -1,
        handle: el.querySelector(".col-handle"),
        indexLbl: el.querySelector(".col-index"),
        playPip: el.querySelector(".row-play-pip"),
        nameLbl: el.querySelector(".col-name"),
        timeLbl: el.querySelector(".col-time"),
        delBtn: el.querySelector(".del-btn"),
        inlineProg: el.querySelector(".row-inline-progress")
      };

      el.addEventListener("mouseenter", () => {
        const trk = state.tracks[refs.trackIndex];
        if (trk && !state.drag.active) setStatus(trk.path, "info", false);
      });
      el.addEventListener("mouseleave", () => {
        if (!state.drag.active) restoreStatus();
      });
      el.addEventListener("click", (ev) => {
        if (ev.target.closest("button") || ev.target.closest(".col-handle")) return;
        if (refs.trackIndex >= 0 && refs.trackIndex < state.tracks.length) {
          const changed = state.selectedIndex !== refs.trackIndex;
          state.selectedIndex = refs.trackIndex;
          renderVirtualList();
          drawOLED();
          if (changed) triggerDisplayBlink();
          const trk = state.tracks[refs.trackIndex];
          const num = String(refs.trackIndex + 1).padStart(2, "0");
          setStatus(`SEL · ${num} ${trk.filename} (${trk.size_str})`, "info");
        }
      });
      el.addEventListener("dblclick", (ev) => {
        if (ev.target.closest("button") || ev.target.closest(".col-handle")) return;
        if (refs.trackId > 0) {
          state.selectedIndex = refs.trackIndex;
          togglePreview(refs.trackId);
        }
      });

      refs.delBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        if (refs.trackId > 0) removeTrack(refs.trackId);
      });

      refs.handle.addEventListener("pointerdown", (ev) => startInternalDrag(ev, refs));

      poolRows.push(refs);
      frag.appendChild(el);
    }
    dom.virtualPool.appendChild(frag);
  }

  function syncHeaderScrollbarGutter() {
    if (!dom.virtualScroller || !dom.trackHeader) return;
    const sbWidth = Math.max(0, dom.virtualScroller.offsetWidth - dom.virtualScroller.clientWidth);
    dom.trackHeader.style.paddingRight = `${sbWidth}px`;
  }

  function renderVirtualList() {
    const total = state.tracks.length;
    dom.emptyState.classList.toggle("hidden", total > 0);
    dom.virtualSpacer.style.height = `${total * ROW_HEIGHT}px`;

    if (total === 0) {
      for (let s = 0; s < POOL_SIZE; s++) {
        poolRows[s].el.classList.add("hidden");
        poolRows[s].trackIndex = -1;
      }
      syncHeaderScrollbarGutter();
      return;
    }

    const scrollTop = dom.virtualScroller.scrollTop;
    const viewH = dom.virtualScroller.clientHeight || 400;
    const visibleCount = Math.ceil(viewH / ROW_HEIGHT);
    const overscan = 4;
    let firstIdx = Math.max(0, Math.floor(scrollTop / ROW_HEIGHT) - overscan);
    const maxStart = Math.max(0, total - POOL_SIZE);
    if (firstIdx > maxStart) firstIdx = maxStart;
    const endIdx = Math.min(total, firstIdx + Math.min(POOL_SIZE, visibleCount + overscan * 2 + 2));

    const padWidth = Math.max(2, String(total).length);
    const overflowStart = state.capacity.overflow_first_index;
    const activePreviewId = state.preview.track_id;
    const previewState = state.preview.state;
    const previewPct = (state.preview.progress || 0) * 100;

    let slot = 0;
    for (let idx = firstIdx; idx < endIdx && slot < POOL_SIZE; idx++, slot++) {
      const refs = poolRows[slot];
      const trk = state.tracks[idx];
      refs.trackIndex = idx;
      refs.trackId = trk.id;

      refs.el.classList.remove("hidden");
      refs.el.style.transform = `translateY(${idx * ROW_HEIGHT}px)`;

      const isSelected = state.selectedIndex === idx;
      const isOverflow = overflowStart !== null && overflowStart !== undefined && idx >= overflowStart;
      const isDragging = state.drag.active && state.drag.srcIndex === idx;
      const isDropTarget = state.drag.active && state.drag.dstIndex === idx && state.drag.dstIndex !== state.drag.srcIndex;

      refs.el.classList.toggle("is-selected", isSelected);
      refs.el.classList.toggle("is-overflow", isOverflow);
      refs.el.classList.toggle("is-dragging", isDragging);
      refs.el.classList.toggle("is-drop-target", isDropTarget);

      const isThisPreview = activePreviewId === trk.id && previewState !== "stopped";
      refs.el.classList.toggle("is-playing", isThisPreview);

      refs.indexLbl.textContent = String(idx + 1).padStart(padWidth, "0");
      refs.nameLbl.textContent = trk.filename;
      refs.timeLbl.textContent = trk.duration_str;

      if (refs.playPip) {
        refs.playPip.classList.toggle("hidden", !isThisPreview);
        refs.playPip.textContent = (isThisPreview && previewState === "playing") ? "▶" : "❚❚";
      }
      refs.inlineProg.style.width = isThisPreview ? `${previewPct.toFixed(1)}%` : "0%";
    }

    for (; slot < POOL_SIZE; slot++) {
      poolRows[slot].el.classList.add("hidden");
      poolRows[slot].trackIndex = -1;
      poolRows[slot].trackId = -1;
    }

    syncHeaderScrollbarGutter();
  }

  // -------------------------------------------------------------------------
  // Drag-and-Drop Interno (Reordenação Fluida na Lista Virtualizada)
  // -------------------------------------------------------------------------
  function computeDropIndexFromClientY(clientY) {
    const rect = dom.virtualScroller.getBoundingClientRect();
    const relY = clientY - rect.top + dom.virtualScroller.scrollTop;
    const rawIdx = Math.floor(relY / ROW_HEIGHT);
    return Math.max(0, Math.min(state.tracks.length - 1, rawIdx));
  }

  function startInternalDrag(ev, refs) {
    if (state.tracks.length < 2 || refs.trackIndex < 0) return;
    ev.preventDefault();
    state.drag.active = true;
    state.drag.pointerId = ev.pointerId;
    state.drag.srcIndex = refs.trackIndex;
    state.drag.dstIndex = refs.trackIndex;
    state.drag.lastClientY = ev.clientY;
    state.selectedIndex = refs.trackIndex;

    try {
      refs.handle.setPointerCapture(ev.pointerId);
    } catch (_) {}

    const onMove = (moveEv) => {
      if (!state.drag.active) return;
      state.drag.lastClientY = moveEv.clientY;
      const newDst = computeDropIndexFromClientY(moveEv.clientY);
      if (newDst !== state.drag.dstIndex) {
        state.drag.dstIndex = newDst;
        renderVirtualList();
      }
    };

    const onEnd = () => {
      if (!state.drag.active) return;
      const src = state.drag.srcIndex;
      const dst = state.drag.dstIndex;
      state.drag.active = false;
      if (state.drag.autoScrollTimer) {
        clearInterval(state.drag.autoScrollTimer);
        state.drag.autoScrollTimer = null;
      }
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onEnd);
      window.removeEventListener("pointercancel", onEnd);

      if (src >= 0 && dst >= 0 && src !== dst) {
        moveTrack(src, dst);
      } else {
        renderVirtualList();
      }
    };

    // Auto-scroll suave nas bordas do viewport durante arraste
    state.drag.autoScrollTimer = setInterval(() => {
      if (!state.drag.active) return;
      const rect = dom.virtualScroller.getBoundingClientRect();
      const y = state.drag.lastClientY;
      const edgeZone = 36;
      if (y < rect.top + edgeZone) {
        dom.virtualScroller.scrollTop -= 16;
        state.drag.dstIndex = computeDropIndexFromClientY(y);
        renderVirtualList();
      } else if (y > rect.bottom - edgeZone) {
        dom.virtualScroller.scrollTop += 16;
        state.drag.dstIndex = computeDropIndexFromClientY(y);
        renderVirtualList();
      }
    }, 24);

    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onEnd);
    window.addEventListener("pointercancel", onEnd);
    renderVirtualList();
  }

  // -------------------------------------------------------------------------
  // Ações de Capacidade, Tema, Modo e Lista
  // -------------------------------------------------------------------------
  function applyCapacity(cap) {
    if (!cap) return;
    state.capacity = cap;
    state.mode = cap.mode;

    if (dom.valMode) dom.valMode.textContent = cap.mode === "data" ? "700M" : "80M";
    if (dom.overLed) {
      dom.overLed.classList.toggle("lit-orange", cap.status_level === "over");
      dom.overLed.classList.toggle("is-pulsing", cap.status_level === "over");
      dom.overLed.classList.toggle("lit-amber", cap.status_level === "warn");
    }

    scheduleOledAnimation();
  }

  function applyTheme(themeName, persist = true) {
    const next = themeName === "xy" ? "xy" : "field";
    const changed = state.theme !== next;
    state.theme = next;
    document.documentElement.dataset.theme = next;
    dom.valFinish.textContent = next === "field" ? "FIELD" : "XY";
    state.knobAngles.finish = next === "field" ? -35 : 35;
    dom.knobFinishCap.style.transform = `rotate(${state.knobAngles.finish}deg)`;
    drawOLED();
    if (persist && changed) triggerDisplayBlink();
    restoreStatus();
    if (persist) {
      apiCall("set_theme", next).catch(() => {});
    }
  }

  async function moveTrack(srcIdx, dstIdx) {
    if (srcIdx === dstIdx || srcIdx < 0 || dstIdx < 0 || srcIdx >= state.tracks.length || dstIdx >= state.tracks.length) {
      return;
    }
    const [moved] = state.tracks.splice(srcIdx, 1);
    state.tracks.splice(dstIdx, 0, moved);

    if (state.selectedIndex === srcIdx) {
      state.selectedIndex = dstIdx;
    } else if (state.selectedIndex >= 0) {
      if (srcIdx < state.selectedIndex && state.selectedIndex <= dstIdx) state.selectedIndex -= 1;
      else if (dstIdx <= state.selectedIndex && state.selectedIndex < srcIdx) state.selectedIndex += 1;
    }

    renderVirtualList();
    setStatus(`SEQ · ${String(dstIdx + 1).padStart(2, "0")} ${moved.filename}`, "info");
    const res = await apiCall("move_track", srcIdx, dstIdx);
    if (res && res.capacity) {
      applyCapacity(res.capacity);
      renderVirtualList();
    }
  }

  async function removeTrack(trackId) {
    const idx = state.tracks.findIndex((t) => t.id === trackId);
    if (idx < 0) return;
    const removed = state.tracks.splice(idx, 1)[0];
    if (state.selectedIndex === idx) state.selectedIndex = -1;
    else if (state.selectedIndex > idx) state.selectedIndex -= 1;

    renderVirtualList();
    const res = await apiCall("remove_track", trackId);
    if (res) {
      if (res.capacity) applyCapacity(res.capacity);
      if (res.preview) applyPreviewStatus(res.preview);
      renderVirtualList();
      setStatus(`REMOVIDA · ${removed.filename}`, "info");
    }
  }

  async function handleClearClick() {
    if (state.tracks.length === 0) {
      setStatus("A LISTA JA ESTA VAZIA.", "info");
      return;
    }
    if (!state.clearArmed) {
      state.clearArmed = true;
      if (dom.lblClear) dom.lblClear.textContent = "SURE?";
      if (dom.dotClear) dom.dotClear.classList.add("lit-orange", "is-pulsing");
      setStatus("PRESSIONE A TECLA CLR NOVAMENTE PARA LIMPAR A LISTA.", "warn");
      state.clearTimer = setTimeout(resetClearButton, 3000);
      return;
    }
    resetClearButton();
    state.tracks = [];
    state.selectedIndex = -1;
    renderVirtualList();
    const res = await apiCall("clear_tracks");
    if (res) {
      if (res.capacity) applyCapacity(res.capacity);
      if (res.preview) applyPreviewStatus(res.preview);
    }
    setStatus("TRACKLIST LIMPA.", "ok");
  }

  function resetClearButton() {
    state.clearArmed = false;
    if (state.clearTimer) {
      clearTimeout(state.clearTimer);
      state.clearTimer = null;
    }
    if (dom.lblClear) dom.lblClear.textContent = "CLR";
    if (dom.dotClear) dom.dotClear.classList.remove("lit-orange", "is-pulsing");
  }

  // -------------------------------------------------------------------------
  // Prévia de Áudio com Progresso e Seek
  // -------------------------------------------------------------------------
  let previewPollTimer = null;

  function setPlayKeyGlyph(isPlaying) {
    if (!dom.iconPlayGlyph) return;
    if (isPlaying) {
      dom.iconPlayGlyph.innerHTML = '<rect x="4" y="3.5" width="2.8" height="9" rx="0.7" fill="currentColor"></rect><rect x="9.2" y="3.5" width="2.8" height="9" rx="0.7" fill="currentColor"></rect>';
    } else {
      dom.iconPlayGlyph.innerHTML = '<polygon points="4.5,3 13,8 4.5,13" fill="currentColor"></polygon>';
    }
  }

  function setDownloadKeyGlyph(isBusy) {
    if (!dom.iconDownloadGlyph) return;
    if (isBusy) {
      dom.iconDownloadGlyph.innerHTML = '<rect x="4" y="4" width="8" height="8" rx="1" fill="currentColor"></rect>';
    } else {
      dom.iconDownloadGlyph.innerHTML = '<path d="M8 3v7.5M4.8 7.6 8 10.9l3.2-3.3M3.5 13h9" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"></path>';
    }
  }

  function applyPreviewStatus(prev) {
    if (!prev) return;
    const wasPlaying = state.preview.state === "playing";
    state.preview = prev;

    const active = prev.state !== "stopped" && prev.track_id !== null;
    const isPlaying = active && prev.state === "playing";
    dom.previewStrip.classList.toggle("hidden", !active);

    setPlayKeyGlyph(isPlaying);
    if (dom.playLed) {
      dom.playLed.classList.toggle("lit-green", isPlaying);
      dom.playLed.classList.toggle("lit-amber", active && prev.state === "paused");
    }

    if (active) {
      dom.previewName.textContent = prev.filename || "—";
      dom.previewSeekFill.style.width = `${((prev.progress || 0) * 100).toFixed(1)}%`;
      dom.previewTime.textContent = `${prev.position_str} / ${prev.duration_str}`;
    } else if (wasPlaying) {
      setStatus("PREVIA FINALIZADA.", "info");
    }

    renderVirtualList();
    scheduleOledAnimation();
    ensurePreviewPolling();
  }

  function ensurePreviewPolling() {
    if (state.preview.state === "playing") {
      if (!previewPollTimer) {
        previewPollTimer = setInterval(async () => {
          try {
            const p = await apiCall("get_preview_status");
            applyPreviewStatus(p);
          } catch (_) {}
        }, 160);
      }
    } else if (previewPollTimer) {
      clearInterval(previewPollTimer);
      previewPollTimer = null;
    }
  }

  async function togglePreview(trackId) {
    const res = await apiCall("preview_toggle", trackId);
    if (res) {
      if (res.preview) applyPreviewStatus(res.preview);
      const lvl = res.state === "playing" ? "ok" : (res.state === "paused" ? "warn" : "error");
      if (res.message) setStatus(res.message, lvl);
    }
  }

  // -------------------------------------------------------------------------
  // Seletor Cíclico (FMT / RATE / ENG) & Download
  // -------------------------------------------------------------------------
  function setupCycleButton(btn, list, getVal, setVal, displayMap = null) {
    const render = () => {
      const cur = getVal();
      const text = displayMap && displayMap[cur] ? displayMap[cur] : String(cur).toUpperCase();
      btn.querySelector(".key-label").textContent = text;
    };
    const step = (delta) => {
      const idx = Math.max(0, list.indexOf(getVal()));
      const next = list[(idx + delta + list.length) % list.length];
      setVal(next);
      render();
      syncPrefs();
    };
    btn.addEventListener("click", () => step(1));
    btn.addEventListener("contextmenu", (e) => {
      e.preventDefault();
      step(-1);
    });
    return render;
  }

  function syncPrefs() {
    apiCall("update_preferences", {
      download_format: state.config.download_format,
      download_bitrate: state.config.download_bitrate,
      download_engine: state.config.download_engine,
      auto_add_downloaded: dom.chkAutoAdd.checked
    }).catch(() => {});
  }

  async function handleDownloadClick() {
    if (state.isDownloading) {
      dom.dlStatusText.textContent = "CANCELANDO...";
      setStatus("CANCEL · ENCERRANDO DOWNLOAD...", "warn");
      await apiCall("cancel_download");
      return;
    }

    const query = dom.downloadInput.value.trim();
    if (!query) {
      setStatus("COLE UM LINK DO SPOTIFY/YOUTUBE OU DIGITE O NOME DA MUSICA.", "warn");
      dom.downloadInput.focus();
      return;
    }

    dom.logDrawer.textContent = "";
    state.isDownloading = true;
    if (dom.lblDownloadBtn) dom.lblDownloadBtn.textContent = "STOP";
    if (dom.syncLed) dom.syncLed.classList.add("lit-orange", "is-pulsing");
    setDownloadKeyGlyph(true);
    dom.downloadInput.disabled = true;
    dom.dlProgressFill.classList.add("indeterminate");
    dom.dlProgressFill.style.width = "";
    dom.dlStatusText.textContent = "PREPARANDO...";
    scheduleOledAnimation();

    const res = await apiCall(
      "start_download",
      query,
      state.config.download_format,
      state.config.download_bitrate,
      state.config.download_engine,
      dom.chkAutoAdd.checked
    );
    if (!res || !res.started) {
      state.isDownloading = false;
      if (dom.lblDownloadBtn) dom.lblDownloadBtn.textContent = "GET";
      if (dom.syncLed) dom.syncLed.classList.remove("lit-orange", "is-pulsing");
      setDownloadKeyGlyph(false);
      dom.downloadInput.disabled = false;
      dom.dlProgressFill.classList.remove("indeterminate");
      if (res && res.message) setStatus(res.message, "warn");
      scheduleOledAnimation();
    } else {
      setStatus(`CAPTURE · BAIXANDO EM ${res.output_dir}`, "info");
    }
  }

  // -------------------------------------------------------------------------
  // Recebimento de Eventos Assíncronos do Backend Python
  // -------------------------------------------------------------------------
  function handleBackendEvent(ev) {
    const { type, payload } = ev;
    if (type === "engines_status") {
      const hasSpot = Boolean(payload.spotdl);
      const hasYt = Boolean(payload["yt-dlp"]);
      if (dom.engineLed) {
        dom.engineLed.classList.toggle("lit-green", hasSpot || hasYt);
        dom.engineLed.classList.toggle("lit-orange", !hasSpot && !hasYt);
      }
      if (hasSpot && hasYt) {
        dom.engineBadge.textContent = "SPOTDL · YT-DLP";
      } else if (hasSpot) {
        dom.engineBadge.textContent = "SPOTDL";
      } else if (hasYt) {
        dom.engineBadge.textContent = "YT-DLP";
      } else {
        dom.engineBadge.textContent = "OFFLINE";
      }
    } else if (type === "ingest_started") {
      if (payload.replaced) {
        state.tracks = [];
        state.selectedIndex = -1;
        renderVirtualList();
      }
      setStatus("LENDO METADADOS EM SEGUNDO PLANO...", "info", false);
    } else if (type === "tracks_batch") {
      if (Array.isArray(payload.tracks) && payload.tracks.length > 0) {
        for (let i = 0; i < payload.tracks.length; i++) {
          state.tracks.push(payload.tracks[i]);
        }
        if (payload.capacity) applyCapacity(payload.capacity);
        renderVirtualList();
      }
      setStatus(`CARREGANDO ${payload.done}/${payload.total} FAIXA(S)...`, "info", false);
    } else if (type === "ingest_done") {
      if (payload.capacity) applyCapacity(payload.capacity);
      renderVirtualList();
      const added = payload.added || 0;
      const skipped = payload.skipped || 0;
      if (added > 0 && skipped > 0) {
        setStatus(`${added} MUSICA(S) ADICIONADA(S). ${skipped} IGNORADA(S).`, "warn");
      } else if (added > 0) {
        setStatus(`${added} MUSICA(S) ADICIONADA(S).`, "ok");
      } else {
        setStatus(`NENHUM AUDIO VALIDO (${skipped} IGNORADO(S)).`, "warn");
      }
    } else if (type === "project_loaded") {
      if (!payload.ok) {
        setStatus(`ERRO AO ABRIR PROJETO: ${payload.error}`, "error");
        return;
      }
      state.tracks = payload.tracks || [];
      state.selectedIndex = -1;
      state.mode = payload.mode || "audio";
      state.knobAngles.mode = state.mode === "data" ? 35 : -35;
      dom.knobModeCap.style.transform = `rotate(${state.knobAngles.mode}deg)`;
      applyCapacity(payload.capacity);
      renderVirtualList();
      if (payload.missing_count > 0) {
        setStatus(`JSON · ${state.tracks.length} CARREGADA(S), ${payload.missing_count} AUSENTE(S).`, "warn");
      } else {
        setStatus(`JSON · ${state.tracks.length} FAIXA(S) CARREGADAS DE ${payload.filename}`, "ok");
      }
    } else if (type === "download_log") {
      dom.logDrawer.textContent += payload.line + "\n";
      dom.logDrawer.scrollTop = dom.logDrawer.scrollHeight;
    } else if (type === "download_progress") {
      if (payload.total > 0) {
        dom.dlProgressFill.classList.remove("indeterminate");
        const pct = Math.min(100, Math.max(0, (payload.done / payload.total) * 100));
        dom.dlProgressFill.style.width = `${pct.toFixed(1)}%`;
        dom.dlStatusText.textContent = `${payload.done}/${payload.total} · ${String(payload.summary || "").toUpperCase()}`;
      } else {
        const prefix = payload.done > 0 ? `${payload.done} DONE · ` : "";
        dom.dlStatusText.textContent = `${prefix}${String(payload.summary || "").toUpperCase()}`;
      }
    } else if (type === "download_finished") {
      state.isDownloading = false;
      if (dom.lblDownloadBtn) dom.lblDownloadBtn.textContent = "GET";
      if (dom.syncLed) {
        dom.syncLed.classList.remove("lit-orange", "is-pulsing");
        if (payload.success) {
          dom.syncLed.classList.add("lit-green");
          setTimeout(() => dom.syncLed && dom.syncLed.classList.remove("lit-green"), 1200);
        }
      }
      setDownloadKeyGlyph(false);
      dom.downloadInput.disabled = false;
      dom.dlProgressFill.classList.remove("indeterminate");
      dom.dlProgressFill.style.width = payload.success ? "100%" : "0%";
      scheduleOledAnimation();

      if (payload.cancelled) {
        dom.dlStatusText.textContent = "CANCELADO";
        setStatus(payload.message, "warn");
      } else if (!payload.success) {
        dom.dlStatusText.textContent = String(payload.message || "").toUpperCase();
        setStatus(`${payload.message} (ABRA LOG)`, "error");
        if (!state.logVisible) toggleLogDrawer();
      } else {
        dom.downloadInput.value = "";
        dom.dlStatusText.textContent = String(payload.message || "").toUpperCase();
        setStatus(payload.message, "ok");
      }
    } else if (type === "export_progress") {
      setStatus(`COPY ${payload.done}/${payload.total} · ${payload.name}`, "info", false);
    } else if (type === "export_finished") {
      state.isExporting = false;
      dom.btnExportFolder.disabled = false;
      if (dom.powerLed) dom.powerLed.classList.remove("is-pulsing");
      if (dom.lblExportFolder) dom.lblExportFolder.textContent = "EXPORT";
      if (!payload.ok) {
        setStatus(`ERRO AO EXPORTAR PASTA: ${payload.error}`, "error");
        return;
      }
      dom.btnOpenExportDir.classList.remove("hidden");
      if (payload.missing_count > 0) {
        setStatus(`EXPORT · ${payload.copied_count} COPIADA(S), ${payload.missing_count} AUSENTE(S).`, "warn");
      } else {
        setStatus(`READY FOR CDBURNERXP · ${payload.copied_count} FAIXA(S) EM: ${payload.dest_dir}`, "ok");
      }
    }
  }

  window.__onBackendEvents = (events) => {
    if (!Array.isArray(events)) return;
    for (let i = 0; i < events.length; i++) {
      handleBackendEvent(events[i]);
    }
  };

  function toggleLogDrawer() {
    state.logVisible = !state.logVisible;
    dom.logDrawer.classList.toggle("hidden", !state.logVisible);
    if (dom.logLed) dom.logLed.classList.toggle("lit-green", state.logVisible);
  }

  function closeAllPopovers() {
    if (dom.popoverProj) dom.popoverProj.classList.add("hidden");
    if (dom.popoverFile) dom.popoverFile.classList.add("hidden");
    if (dom.btnGroupProj) dom.btnGroupProj.classList.remove("is-open");
    if (dom.btnGroupFile) dom.btnGroupFile.classList.remove("is-open");
  }

  function syncAutoAddTag() {
    if (!dom.tagAutoAdd) return;
    const on = Boolean(dom.chkAutoAdd && dom.chkAutoAdd.checked);
    dom.tagAutoAdd.textContent = on ? "ON" : "OFF";
    dom.tagAutoAdd.classList.toggle("is-on", on);
  }

  // -------------------------------------------------------------------------
  // Eventos de UI, Janela Frameless e Explorer Drag-and-Drop
  // -------------------------------------------------------------------------
  function wireEvents(renderFmt, renderRate, renderEng) {
    // Arraste e controles da janela frameless
    dom.titleDragBar.addEventListener("mousedown", (ev) => {
      if (ev.button !== 0 || ev.target.closest("button")) return;
      apiCall("window_start_drag").catch(() => {});
    });
    dom.titleDragBar.addEventListener("dblclick", (ev) => {
      if (ev.target.closest("button")) return;
      apiCall("window_toggle_maximize").catch(() => {});
    });

    document.querySelectorAll(".resize-handle").forEach((el) => {
      el.addEventListener("mousedown", (ev) => {
        if (ev.button !== 0) return;
        ev.preventDefault();
        apiCall("window_start_resize", el.dataset.edge).catch(() => {});
      });
    });

    dom.btnWinMin.addEventListener("click", () => apiCall("window_minimize"));
    dom.btnWinMax.addEventListener("click", () => apiCall("window_toggle_maximize"));
    dom.btnWinClose.addEventListener("click", () => apiCall("window_close"));

    function flashEncoderDetent(plateEl, readoutEl) {
      if (!plateEl) return;
      const collar = plateEl.querySelector(".enc-collar");
      if (collar) {
        collar.classList.add("is-detent");
        setTimeout(() => collar.classList.remove("is-detent"), 65);
      }
      if (readoutEl) {
        readoutEl.classList.add("is-detent");
        setTimeout(() => readoutEl.classList.remove("is-detent"), 65);
      }
    }

    function bindRotaryEncoder(plateEl, capEl, readoutEl, getBaseAngle, onStep) {
      if (!plateEl || !capEl) return;
      const DETENT_PX = 18;
      let dragging = false;
      let suppressClick = false;
      let startX = 0;
      let startY = 0;
      let maxTravel = 0;
      let lastDetentSteps = 0;

      plateEl.addEventListener("pointerdown", (ev) => {
        if (ev.button !== 0) return;
        dragging = true;
        suppressClick = false;
        startX = ev.clientX;
        startY = ev.clientY;
        maxTravel = 0;
        lastDetentSteps = 0;
        plateEl.classList.add("is-dragging");
        try {
          plateEl.setPointerCapture(ev.pointerId);
        } catch (_) {}
      });

      plateEl.addEventListener("pointermove", (ev) => {
        if (!dragging) return;
        const dy = startY - ev.clientY;
        const dx = ev.clientX - startX;
        maxTravel = Math.max(maxTravel, Math.hypot(dx, dy));
        const combined = dy + dx * 0.65;
        const steps = combined >= 0 ? Math.floor(combined / DETENT_PX) : Math.ceil(combined / DETENT_PX);

        if (steps !== lastDetentSteps) {
          const delta = steps > lastDetentSteps ? 1 : -1;
          lastDetentSteps = steps;
          suppressClick = true;
          onStep(delta);
          flashEncoderDetent(plateEl, readoutEl);
        } else if (maxTravel > 3) {
          const remainder = combined - lastDetentSteps * DETENT_PX;
          const tensionDeg = Math.max(-7, Math.min(7, (remainder / DETENT_PX) * 7));
          capEl.style.transform = `rotate(${(getBaseAngle() + tensionDeg).toFixed(1)}deg)`;
        }
      });

      const endDrag = () => {
        if (!dragging) return;
        dragging = false;
        plateEl.classList.remove("is-dragging");
        capEl.style.transform = `rotate(${getBaseAngle()}deg)`;
        if (suppressClick) {
          setTimeout(() => { suppressClick = false; }, 40);
        }
      };

      plateEl.addEventListener("pointerup", endDrag);
      plateEl.addEventListener("pointercancel", endDrag);

      // Clique rápido sem arraste avança 1 detent (mantém acessibilidade e automação)
      plateEl.addEventListener("click", () => {
        if (suppressClick) {
          suppressClick = false;
          return;
        }
        onStep(1);
        flashEncoderDetent(plateEl, readoutEl);
      });

      plateEl.addEventListener("contextmenu", (ev) => {
        ev.preventDefault();
        onStep(-1);
        flashEncoderDetent(plateEl, readoutEl);
      });

      plateEl.addEventListener("wheel", (ev) => {
        ev.preventDefault();
        const dir = ev.deltaY < 0 ? 1 : -1;
        onStep(dir);
        flashEncoderDetent(plateEl, readoutEl);
      }, { passive: false });
    }

    function syncFormatKnob() {
      const idx = Math.max(0, FORMATS.indexOf(state.config.download_format));
      state.knobAngles.format = -54 + idx * 36;
      if (dom.knobFormatCap) dom.knobFormatCap.style.transform = `rotate(${state.knobAngles.format}deg)`;
      if (dom.valFormat) dom.valFormat.textContent = state.config.download_format.toUpperCase();
    }

    function syncRateKnob() {
      const idx = Math.max(0, BITRATES.indexOf(state.config.download_bitrate));
      state.knobAngles.rate = -54 + idx * 36;
      if (dom.knobRateCap) dom.knobRateCap.style.transform = `rotate(${state.knobAngles.rate}deg)`;
      if (dom.valRate) dom.valRate.textContent = state.config.download_bitrate.toUpperCase();
    }

    async function stepModeEncoder(dir) {
      const next = dir !== 0 ? (state.mode === "audio" ? "data" : "audio") : state.mode;
      state.knobAngles.mode = next === "data" ? 35 : -35;
      dom.knobModeCap.style.transform = `rotate(${state.knobAngles.mode}deg)`;
      triggerDisplayBlink();
      const res = await apiCall("set_mode", next);
      if (res && res.capacity) {
        applyCapacity(res.capacity);
        renderVirtualList();
        setStatus(next === "audio" ? "MODE · AUDIO 80 MIN" : "MODE · DATA 700 MB", "info");
      }
    }

    function stepFormatEncoder(dir) {
      const idx = Math.max(0, FORMATS.indexOf(state.config.download_format));
      const nextIdx = (idx + (dir >= 0 ? 1 : -1) + FORMATS.length) % FORMATS.length;
      state.config.download_format = FORMATS[nextIdx];
      syncFormatKnob();
      syncPrefs();
      triggerDisplayBlink();
      setStatus(`FORMAT · ${state.config.download_format.toUpperCase()}`, "info");
    }

    function stepRateEncoder(dir) {
      const idx = Math.max(0, BITRATES.indexOf(state.config.download_bitrate));
      const nextIdx = (idx + (dir >= 0 ? 1 : -1) + BITRATES.length) % BITRATES.length;
      state.config.download_bitrate = BITRATES[nextIdx];
      syncRateKnob();
      syncPrefs();
      triggerDisplayBlink();
      setStatus(`RATE · ${state.config.download_bitrate.toUpperCase()}`, "info");
    }

    function stepFinishEncoder() {
      const next = state.theme === "field" ? "xy" : "field";
      applyTheme(next, true);
      setStatus(next === "field" ? "FINISH · FIELD PORCELAIN" : "FINISH · XY CHARCOAL", "info");
    }

    bindRotaryEncoder(dom.encMode, dom.knobModeCap, dom.valMode, () => state.knobAngles.mode, stepModeEncoder);
    bindRotaryEncoder(dom.encFormat, dom.knobFormatCap, dom.valFormat, () => state.knobAngles.format || -54, stepFormatEncoder);
    bindRotaryEncoder(dom.encRate, dom.knobRateCap, dom.valRate, () => state.knobAngles.rate || -54, stepRateEncoder);
    bindRotaryEncoder(dom.encFinish, dom.knobFinishCap, dom.valFinish, () => state.knobAngles.finish, stepFinishEncoder);

    syncFormatKnob();
    syncRateKnob();

    // Popovers das teclas agrupadas (PROJ e FILE)
    if (dom.btnGroupProj) {
      dom.btnGroupProj.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const willOpen = dom.popoverProj.classList.contains("hidden");
        closeAllPopovers();
        if (willOpen) {
          dom.popoverProj.classList.remove("hidden");
          dom.btnGroupProj.classList.add("is-open");
        }
      });
    }
    if (dom.btnGroupFile) {
      dom.btnGroupFile.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const willOpen = dom.popoverFile.classList.contains("hidden");
        closeAllPopovers();
        if (willOpen) {
          syncAutoAddTag();
          dom.popoverFile.classList.remove("hidden");
          dom.btnGroupFile.classList.add("is-open");
        }
      });
    }
    if (dom.btnMenuAutoAdd) {
      dom.btnMenuAutoAdd.addEventListener("click", (ev) => {
        ev.stopPropagation();
        dom.chkAutoAdd.checked = !dom.chkAutoAdd.checked;
        syncAutoAddTag();
        syncPrefs();
        setStatus(`AUTO-ADD · ${dom.chkAutoAdd.checked ? "ON" : "OFF"}`, "info");
      });
    }
    document.addEventListener("click", (ev) => {
      if (!ev.target.closest(".popover-anchor")) {
        closeAllPopovers();
      }
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") {
        closeAllPopovers();
        return;
      }
      if (ev.target && (ev.target.tagName === "INPUT" || ev.target.tagName === "TEXTAREA")) {
        return;
      }
      if (ev.code === "Space" && state.tracks.length > 0) {
        ev.preventDefault();
        pulseKeySink(dom.previewToggleBtn);
        dom.previewToggleBtn.click();
      } else if ((ev.key === "ArrowDown" || ev.key === "ArrowUp") && state.tracks.length > 0) {
        ev.preventDefault();
        const delta = ev.key === "ArrowDown" ? 1 : -1;
        const cur = state.selectedIndex < 0 ? 0 : state.selectedIndex;
        const nextIdx = Math.max(0, Math.min(state.tracks.length - 1, cur + delta));
        if (nextIdx !== state.selectedIndex) {
          state.selectedIndex = nextIdx;
          const rowTop = nextIdx * ROW_HEIGHT;
          const rowBot = rowTop + ROW_HEIGHT;
          if (rowTop < dom.virtualScroller.scrollTop) {
            dom.virtualScroller.scrollTop = rowTop;
          } else if (rowBot > dom.virtualScroller.scrollTop + dom.virtualScroller.clientHeight) {
            dom.virtualScroller.scrollTop = rowBot - dom.virtualScroller.clientHeight;
          }
          renderVirtualList();
          drawOLED();
          triggerDisplayBlink();
          const trk = state.tracks[nextIdx];
          setStatus(`SEL · ${String(nextIdx + 1).padStart(2, "0")} ${trk.filename} (${trk.size_str})`, "info");
        }
      }
    });

    // Capture / Download
    dom.downloadInput.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") handleDownloadClick();
    });
    dom.chkAutoAdd.addEventListener("change", () => {
      syncAutoAddTag();
      syncPrefs();
    });
    dom.btnPickDlDir.addEventListener("mouseenter", () => {
      setStatus(`DIR · ${state.config.download_dir}`, "info", false);
    });
    dom.btnPickDlDir.addEventListener("mouseleave", restoreStatus);
    dom.btnPickDlDir.addEventListener("click", async () => {
      closeAllPopovers();
      const res = await apiCall("pick_download_dir");
      if (res && res.changed) {
        state.config.download_dir = res.path;
        setStatus(`DIR · ${res.path}`, "ok");
      }
    });
    dom.btnDownload.addEventListener("click", handleDownloadClick);
    dom.btnToggleLog.addEventListener("click", toggleLogDrawer);

    // Tecla física PLAY / STOP e Prévia Strip
    dom.previewToggleBtn.addEventListener("click", () => {
      if (state.preview.track_id && state.preview.state !== "stopped") {
        togglePreview(state.preview.track_id);
        return;
      }
      if (state.tracks.length === 0) {
        setStatus("ADICIONE UMA FAIXA PARA OUVIR A PREVIA.", "warn");
        return;
      }
      const targetIdx = state.selectedIndex >= 0 && state.selectedIndex < state.tracks.length ? state.selectedIndex : 0;
      state.selectedIndex = targetIdx;
      togglePreview(state.tracks[targetIdx].id);
    });
    dom.previewStopBtn.addEventListener("click", async () => {
      const res = await apiCall("preview_stop");
      if (res && res.preview) applyPreviewStatus(res.preview);
      setStatus("PREVIA INTERROMPIDA.", "info");
    });
    dom.previewSeekTrack.addEventListener("click", async (ev) => {
      if (!state.preview.duration_sec || state.preview.state === "stopped") return;
      const rect = dom.previewSeekTrack.getBoundingClientRect();
      const ratio = Math.min(1, Math.max(0, (ev.clientX - rect.left) / Math.max(1, rect.width)));
      const targetSec = ratio * state.preview.duration_sec;
      const res = await apiCall("preview_seek", targetSec);
      if (res && res.preview) applyPreviewStatus(res.preview);
    });

    // Teclas de Transporte e Saída
    dom.btnAddFiles.addEventListener("click", () => apiCall("pick_add_files"));
    dom.btnAddFolder.addEventListener("click", () => apiCall("pick_add_folder"));
    dom.btnClear.addEventListener("click", handleClearClick);

    dom.btnOpenJson.addEventListener("click", () => {
      closeAllPopovers();
      apiCall("open_project_dialog");
    });
    dom.btnSaveJson.addEventListener("click", async () => {
      closeAllPopovers();
      const res = await apiCall("save_project_dialog");
      if (res && res.ok) setStatus(`JSON · PROJETO SALVO: ${res.path}`, "ok");
      else if (res && res.message) setStatus(res.message, "error");
    });
    dom.btnExportTxt.addEventListener("click", async () => {
      closeAllPopovers();
      const res = await apiCall("export_txt_dialog");
      if (res && res.ok) setStatus(`TXT · ${res.count} FAIXA(S) SALVAS EM: ${res.path}`, "ok");
      else if (res && res.message) setStatus(res.message, "warn");
    });
    dom.btnExportM3u.addEventListener("click", async () => {
      closeAllPopovers();
      const res = await apiCall("export_m3u_dialog");
      if (res && res.ok) setStatus(`M3U · ${res.count} FAIXA(S) SALVAS EM: ${res.path}`, "ok");
      else if (res && res.message) setStatus(res.message, "warn");
    });
    dom.btnExportFolder.addEventListener("click", async () => {
      closeAllPopovers();
      if (state.tracks.length === 0) {
        setStatus("ADICIONE PELO MENOS UMA MUSICA ANTES DE EXPORTAR.", "warn");
        return;
      }
      if (state.isExporting) return;
      dom.btnOpenExportDir.classList.add("hidden");
      const res = await apiCall("export_ready_folder_dialog");
      if (res && res.started) {
        state.isExporting = true;
        dom.btnExportFolder.disabled = true;
        if (dom.powerLed) dom.powerLed.classList.add("is-pulsing");
        if (dom.lblExportFolder) dom.lblExportFolder.textContent = "BUSY";
        if (res.preview) applyPreviewStatus(res.preview);
      } else if (res && res.message) {
        setStatus(res.message, "warn");
      }
    });
    dom.btnOpenExportDir.addEventListener("click", () => apiCall("open_last_export_dir"));

    // Scroll virtualizado + ResizeObserver
    dom.virtualScroller.addEventListener("scroll", renderVirtualList, { passive: true });
    const ro = new ResizeObserver(() => {
      renderVirtualList();
      drawOLED();
    });
    ro.observe(dom.listViewport);
    ro.observe(dom.oledCanvas);

    // Overlay visual de Drag-and-Drop de arquivos do Windows Explorer
    let extDragDepth = 0;
    const hasFiles = (ev) => ev.dataTransfer && Array.from(ev.dataTransfer.types || []).includes("Files");

    window.addEventListener("dragenter", (ev) => {
      if (!hasFiles(ev)) return;
      ev.preventDefault();
      extDragDepth += 1;
      dom.dropOverlay.classList.remove("hidden");
    });
    window.addEventListener("dragover", (ev) => {
      if (!hasFiles(ev)) return;
      ev.preventDefault();
      ev.dataTransfer.dropEffect = "copy";
    });
    window.addEventListener("dragleave", (ev) => {
      if (!hasFiles(ev)) return;
      extDragDepth = Math.max(0, extDragDepth - 1);
      if (extDragDepth === 0) dom.dropOverlay.classList.add("hidden");
    });
    window.addEventListener("drop", (ev) => {
      extDragDepth = 0;
      dom.dropOverlay.classList.add("hidden");
      ev.preventDefault();
    });

    renderFmt();
    renderRate();
    renderEng();
  }

  // -------------------------------------------------------------------------
  // Suite de Benchmark Integrada para Critérios de Aceite da Etapa 1
  // -------------------------------------------------------------------------
  const frameMonitor = { active: false, lastTs: 0, deltas: [], rafId: null };

  window.__bench = {
    getStateSummary() {
      return {
        theme: state.theme,
        mode: state.mode,
        track_count: state.tracks.length,
        dom_pool_nodes: document.querySelectorAll(".track-row").length,
        visible_dom_rows: document.querySelectorAll(".track-row:not(.hidden)").length,
        preview: state.preview,
        capacity: state.capacity
      };
    },

    async measureThemeToggle() {
      const nextPaint = () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      await nextPaint();

      const t0 = performance.now();
      applyTheme("xy", false);
      // Força recalculo de estilos e layout imediato
      void document.body.offsetHeight;
      void getComputedStyle(dom.virtualScroller).backgroundColor;
      const syncXyMs = performance.now() - t0;
      await nextPaint();
      const paintXyMs = performance.now() - t0;

      const t1 = performance.now();
      applyTheme("field", false);
      void document.body.offsetHeight;
      void getComputedStyle(dom.virtualScroller).backgroundColor;
      const syncFieldMs = performance.now() - t1;
      await nextPaint();
      const paintFieldMs = performance.now() - t1;

      return {
        sync_xy_ms: Number(syncXyMs.toFixed(2)),
        paint_xy_ms: Number(paintXyMs.toFixed(2)),
        sync_field_ms: Number(syncFieldMs.toFixed(2)),
        paint_field_ms: Number(paintFieldMs.toFixed(2)),
        avg_paint_ms: Number(((paintXyMs + paintFieldMs) / 2).toFixed(2)),
        track_count: state.tracks.length,
        dom_row_nodes: document.querySelectorAll(".track-row").length
      };
    },

    async loadSyntheticAndMeasureScroll(count = 550) {
      const data = await apiCall("load_synthetic_tracks_for_benchmark", count);
      state.tracks = data.tracks || [];
      applyCapacity(data.capacity);
      renderVirtualList();

      const maxScroll = Math.max(1, dom.virtualScroller.scrollHeight - dom.virtualScroller.clientHeight);
      const steps = 45;
      const renderTimes = [];
      const frameTimes = [];
      let prevFrame = performance.now();

      for (let i = 1; i <= steps; i++) {
        await new Promise((resolve) => {
          requestAnimationFrame((now) => {
            frameTimes.push(now - prevFrame);
            prevFrame = now;
            dom.virtualScroller.scrollTop = Math.round((maxScroll * i) / steps);
            const r0 = performance.now();
            renderVirtualList();
            void dom.virtualPool.offsetHeight;
            renderTimes.push(performance.now() - r0);
            resolve();
          });
        });
      }

      const sortedRender = [...renderTimes].sort((a, b) => a - b);
      const sortedFrames = frameTimes.slice(1).sort((a, b) => a - b);
      const avg = (arr) => arr.reduce((a, b) => a + b, 0) / Math.max(1, arr.length);
      const p95 = (arr) => arr[Math.min(arr.length - 1, Math.floor(arr.length * 0.95))] || 0;

      return {
        total_tracks: state.tracks.length,
        dom_row_nodes: document.querySelectorAll(".track-row").length,
        render_avg_ms: Number(avg(renderTimes).toFixed(3)),
        render_p95_ms: Number(p95(sortedRender).toFixed(3)),
        render_max_ms: Number((sortedRender[sortedRender.length - 1] || 0).toFixed(3)),
        frame_avg_ms: Number(avg(sortedFrames).toFixed(2)),
        frame_p95_ms: Number(p95(sortedFrames).toFixed(2)),
        estimated_fps: Number((1000 / Math.max(1, avg(sortedFrames))).toFixed(1))
      };
    },

    startFrameMonitor() {
      frameMonitor.active = true;
      frameMonitor.deltas = [];
      frameMonitor.lastTs = performance.now();
      const loop = (now) => {
        if (!frameMonitor.active) return;
        frameMonitor.deltas.push(now - frameMonitor.lastTs);
        frameMonitor.lastTs = now;
        frameMonitor.rafId = requestAnimationFrame(loop);
      };
      frameMonitor.rafId = requestAnimationFrame(loop);
      return true;
    },

    stopFrameMonitor() {
      frameMonitor.active = false;
      if (frameMonitor.rafId) cancelAnimationFrame(frameMonitor.rafId);
      const arr = frameMonitor.deltas.slice(1);
      const maxGap = arr.length ? Math.max(...arr) : 0;
      const avgGap = arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : 0;
      return {
        frames_sampled: arr.length,
        avg_frame_ms: Number(avgGap.toFixed(2)),
        max_frame_ms: Number(maxGap.toFixed(2)),
        track_count: state.tracks.length
      };
    }
  };

  // -------------------------------------------------------------------------
  // Boot Inicial
  // -------------------------------------------------------------------------
  async function boot() {
    cacheDom();
    buildSpeakerGrille();
    initVirtualPool();

    const renderFmt = () => {
      if (dom.btnFormat) dom.btnFormat.querySelector(".key-label").textContent = state.config.download_format.toUpperCase();
      if (dom.valFormat) dom.valFormat.textContent = state.config.download_format.toUpperCase();
    };
    const renderRate = () => {
      if (dom.btnBitrate) dom.btnBitrate.querySelector(".key-label").textContent = state.config.download_bitrate.toUpperCase();
      if (dom.valRate) dom.valRate.textContent = state.config.download_bitrate.toUpperCase();
    };
    const renderEng = setupCycleButton(
      dom.btnEngine,
      ENGINES,
      () => state.config.download_engine,
      (v) => { state.config.download_engine = v; },
      { "auto": "AUTO", "yt-dlp": "YT-DLP" }
    );

    wireEvents(renderFmt, renderRate, renderEng);
    drawOLED();

    const connectBackend = async () => {
      const init = await apiCall("get_initial_state");
      if (!init) return;
      state.config = Object.assign(state.config, init.config || {});
      dom.chkAutoAdd.checked = Boolean(state.config.auto_add_downloaded);
      renderFmt();
      renderRate();
      renderEng();

      applyTheme(init.theme || "field", false);
      state.tracks = init.tracks || [];
      applyCapacity(init.capacity);
      if (init.preview) applyPreviewStatus(init.preview);
      renderVirtualList();

      // No modo --serve-test (sem pywebview push), faz polling leve de eventos
      if (!hasPywebview()) {
        setInterval(async () => {
          try {
            const evs = await apiCall("poll_events");
            if (Array.isArray(evs) && evs.length) window.__onBackendEvents(evs);
          } catch (_) {}
        }, 80);
      }
      window.__appReady = true;
    };

    if (hasPywebview()) {
      await connectBackend();
    } else {
      let connected = false;
      window.addEventListener("pywebviewready", () => {
        if (!connected) {
          connected = true;
          connectBackend();
        }
      });
      // Fallback para modo HTTP --serve-test
      setTimeout(() => {
        if (!connected && !hasPywebview()) {
          connected = true;
          connectBackend().catch(() => {});
        }
      }, 120);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
