"""Self-contained zero-CDN interactive HTML replay report template (Obsidian Carbon edition, EN/ZH bilingual)."""

from __future__ import annotations

HTML_REPORT_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>pyxray Diagnostic Replay Report — __TITLE__</title>
<style>
  :root {
    --bg: #09090b;
    --surface: #111114;
    --surface-sub: #0d0d10;
    --surface-hover: #18181b;
    --border: rgba(255, 255, 255, 0.08);
    --border-soft: rgba(255, 255, 255, 0.055);
    --text: #f4f4f5;
    --text-2: #a1a1aa;
    --text-3: #71717a;
    --biz: #10b981;
    --fw: #60a5fa;
    --io: #f59e0b;
    --block: #f43f5e;
    --idle: #27272a;
    --mono: "JetBrains Mono", "SFMono-Regular", Menlo, Monaco, Consolas, monospace;
    --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
  }
  * { box-sizing: border-box; }
  html, body {
    margin: 0; padding: 0;
    background: var(--bg); color: var(--text);
    font-family: var(--sans); font-size: 13.5px; line-height: 1.55;
    -webkit-font-smoothing: antialiased;
  }
  .mono { font-family: var(--mono); font-variant-numeric: tabular-nums; }
  .topbar {
    position: sticky; top: 0; z-index: 30;
    background: rgba(9, 9, 11, 0.9); backdrop-filter: blur(12px);
    border-bottom: 1px solid var(--border);
  }
  .topbar-inner {
    max-width: 1440px; margin: 0 auto; padding: 0 24px; height: 56px;
    display: flex; align-items: center; justify-content: space-between; gap: 24px;
  }
  .brand { font-size: 17px; font-weight: 700; letter-spacing: -0.025em; white-space: nowrap; }
  .nav-tabs {
    display: inline-flex; align-items: center; gap: 4px;
    background: var(--surface); border: 1px solid var(--border);
    padding: 3px; border-radius: 9px;
  }
  .nav-tab {
    border: 0; background: transparent; color: var(--text-2);
    padding: 6px 14px; border-radius: 6px; font-size: 12.5px; font-weight: 500;
    cursor: pointer; white-space: nowrap; transition: background 140ms, color 140ms;
  }
  .nav-tab:hover { color: var(--text); }
  .nav-tab.active { background: #27272a; color: #fafafa; }
  .top-right { display: flex; align-items: center; gap: 12px; }
  .lang-btn {
    border: 1px solid var(--border); background: var(--surface); color: #e4e4e7;
    padding: 4px 10px; border-radius: 7px; font-size: 12px; font-weight: 600;
    cursor: pointer; white-space: nowrap; transition: background 140ms, border-color 140ms;
  }
  .lang-btn:hover { background: #27272a; border-color: rgba(255, 255, 255, 0.2); }
  .container { max-width: 1440px; margin: 0 auto; padding: 24px 24px 56px; display: flex; flex-direction: column; gap: 20px; }

  .card {
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 12px; box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.035);
    overflow: hidden;
  }
  .hero-verdict { padding: 24px; position: relative; }
  .hero-verdict.critical { background-image: radial-gradient(620px 180px at 8% 0%, rgba(244, 63, 94, 0.09), transparent 72%); }
  .hero-verdict.warning { background-image: radial-gradient(620px 180px at 8% 0%, rgba(245, 158, 11, 0.08), transparent 72%); }
  .hero-verdict.healthy { background-image: radial-gradient(620px 180px at 8% 0%, rgba(16, 185, 129, 0.08), transparent 72%); }
  .hero-top { display: flex; flex-wrap: wrap; align-items: flex-start; justify-content: space-between; gap: 24px; }
  .hero-left { max-width: 780px; }
  .hero-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 12px; color: var(--text-2); margin-bottom: 8px; }
  .hero-meta .sep { color: #3f3f46; }
  .hero-title { margin: 0 0 8px; font-size: 22px; font-weight: 600; letter-spacing: -0.02em; color: #fafafa; line-height: 1.3; }
  .hero-summary { margin: 0; font-size: 13.5px; color: var(--text-2); line-height: 1.6; }

  .kpi-strip { display: grid; grid-template-columns: repeat(4, minmax(92px, auto)); gap: 0; }
  .kpi-cell { padding: 2px 16px; border-left: 1px solid var(--border); }
  .kpi-cell:first-child { border-left: 0; padding-left: 0; }
  .kpi-cell:last-child { padding-right: 0; }
  .kpi-label { font-size: 11px; color: var(--text-3); margin-bottom: 2px; white-space: nowrap; }
  .kpi-val { font-size: 18px; font-weight: 600; color: #f4f4f5; white-space: nowrap; }
  .kpi-sub { font-size: 11px; color: var(--text-3); white-space: nowrap; }

  .level-critical { color: #fb7185; }
  .level-warning { color: #fbbf24; }
  .level-healthy { color: #34d399; }

  .findings-grid {
    margin-top: 20px; padding-top: 20px; border-top: 1px solid var(--border-soft);
    display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px;
  }
  .finding-card {
    background: rgba(11, 11, 14, 0.92); border: 1px solid var(--border);
    border-radius: 9px; padding: 14px 16px; display: flex; flex-direction: column; justify-content: space-between; gap: 10px;
  }
  .finding-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; font-size: 13px; font-weight: 600; color: #f4f4f5; }
  .meter { height: 4px; width: 100%; border-radius: 999px; background: #27272a; overflow: hidden; margin: 6px 0; }
  .meter-fill { height: 100%; border-radius: 999px; }
  .finding-detail { font-size: 12px; color: var(--text-2); margin: 0; line-height: 1.55; }
  .finding-foot {
    padding-top: 10px; border-top: 1px solid var(--border-soft);
    display: flex; align-items: center; justify-content: space-between; gap: 10px; font-size: 11.5px; color: #d4d4d8;
  }
  .jump-btn {
    border: 0; background: transparent; color: #fafafa; font-size: 11.5px; font-weight: 500;
    cursor: pointer; white-space: nowrap; padding: 0;
  }
  .jump-btn:hover { text-decoration: underline; }

  .panel-header {
    padding: 14px 20px; border-bottom: 1px solid var(--border-soft);
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px;
  }
  .panel-title { font-size: 14px; font-weight: 600; margin: 0; color: #f4f4f5; }
  .panel-sub { font-size: 12px; color: var(--text-3); margin-left: 10px; }
  .legend { display: flex; flex-wrap: wrap; gap: 16px; font-size: 12px; color: var(--text-2); }
  .legend-item { display: inline-flex; align-items: center; gap: 6px; }
  .swatch { width: 10px; height: 10px; border-radius: 3px; display: inline-block; }

  .swimlane-wrap { position: relative; overflow-x: auto; background: #0a0a0d; }
  #swimlaneCanvas { display: block; width: 100%; cursor: pointer; }
  .tooltip {
    position: fixed; pointer-events: none; z-index: 60; display: none;
    background: rgba(17, 17, 20, 0.96); backdrop-filter: blur(10px);
    border: 1px solid rgba(255, 255, 255, 0.14); border-radius: 8px;
    padding: 10px 12px; font-size: 12px; max-width: 360px; box-shadow: 0 14px 36px rgba(0, 0, 0, 0.55);
  }

  .player-bar {
    padding: 14px 20px; background: var(--surface-sub); border-top: 1px solid var(--border-soft);
    display: flex; flex-wrap: wrap; align-items: center; gap: 12px;
  }
  .btn {
    border: 1px solid var(--border); background: var(--surface-hover); color: #e4e4e7;
    padding: 6px 12px; border-radius: 7px; font-size: 12px; font-weight: 500;
    cursor: pointer; white-space: nowrap; transition: background 140ms, border-color 140ms;
  }
  .btn:hover { background: #27272a; border-color: rgba(255, 255, 255, 0.16); }
  .btn-primary { background: #f4f4f5; border-color: #f4f4f5; color: #09090b; font-weight: 600; }
  .btn-primary:hover { background: #ffffff; }
  .btn.active { background: #27272a; border-color: rgba(255, 255, 255, 0.24); color: #fafafa; }
  .speed-group { display: inline-flex; background: var(--bg); border: 1px solid var(--border); padding: 2px; border-radius: 7px; }
  .speed-btn { border: 0; background: transparent; color: var(--text-3); padding: 4px 8px; border-radius: 5px; font-size: 11.5px; cursor: pointer; }
  .speed-btn.active { background: #27272a; color: #fafafa; font-weight: 600; }
  .scrubber { flex: 1; min-width: 180px; accent-color: #f4f4f5; cursor: pointer; }

  .filter-bar {
    padding: 12px 20px; background: var(--surface-sub); border-bottom: 1px solid var(--border-soft);
    display: flex; flex-wrap: wrap; align-items: center; gap: 14px;
  }
  .search-input {
    flex: 1; min-width: 240px; background: var(--bg); border: 1px solid var(--border);
    color: var(--text); border-radius: 7px; padding: 7px 12px; font-size: 12.5px;
  }
  .search-input:focus { outline: none; border-color: rgba(255, 255, 255, 0.35); }
  .checkbox-label { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: #d4d4d8; cursor: pointer; white-space: nowrap; }

  .ide-split { display: grid; grid-template-columns: 340px 1fr; min-height: 360px; }
  @media (max-width: 960px) { .ide-split { grid-template-columns: 1fr; } }
  .ide-rail { border-right: 1px solid var(--border-soft); background: #0c0c0f; max-height: 520px; overflow-y: auto; }
  .rail-proc { padding: 12px; border-bottom: 1px solid var(--border-soft); }
  .rail-proc-head { display: flex; justify-content: space-between; gap: 8px; padding: 0 8px 8px; font-size: 11px; color: var(--text-2); }
  .rail-thread {
    display: block; width: 100%; text-align: left; border: 0; background: transparent; color: #d4d4d8;
    padding: 8px 10px; border-radius: 7px; cursor: pointer; margin-bottom: 3px; transition: background 120ms;
  }
  .rail-thread:hover { background: rgba(255, 255, 255, 0.035); }
  .rail-thread.active { background: rgba(255, 255, 255, 0.085); color: #fafafa; }
  .rail-thread-top { display: flex; justify-content: space-between; gap: 8px; font-size: 12px; font-weight: 500; }
  .rail-thread-fn { font-size: 11px; color: var(--text-3); margin-top: 3px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

  .ide-detail { padding: 20px; background: var(--bg); }
  .detail-head {
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-start; gap: 14px;
    padding-bottom: 14px; margin-bottom: 14px; border-bottom: 1px solid var(--border-soft);
  }
  .st-0 { color: #34d399; }
  .st-1 { color: #fbbf24; }
  .st-2, .st-4, .st-5 { color: #fb7185; }
  .st-3 { color: #71717a; }

  .stack-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 4px; }
  .stack-frame {
    display: flex; align-items: baseline; justify-content: space-between; gap: 14px;
    padding: 7px 12px; border-radius: 6px; font-size: 12px;
  }
  .stack-frame.biz { background: rgba(16, 185, 129, 0.085); color: #f4f4f5; }
  .stack-frame.fw { color: #bfdbfe; }
  .stack-frame.io { background: rgba(245, 158, 11, 0.09); color: #fef3c7; }
  .stack-frame.lock { background: rgba(244, 63, 94, 0.12); color: #ffe4e6; }
  .stack-frame.std { color: var(--text-3); }
  .stack-frame.changed { box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.35); }
  .frame-depth { color: #52525b; font-size: 11px; margin-right: 10px; user-select: none; }
  .frame-tag { font-size: 11px; color: var(--text-3); white-space: nowrap; }
  .changed-mark { color: #fafafa; font-size: 11px; font-weight: 500; margin-left: 8px; text-decoration: underline; }
  .collapse-btn { border: 0; background: transparent; color: var(--text-2); cursor: pointer; font-size: 12px; padding: 8px 2px 0; }
  .collapse-btn:hover { color: #fafafa; }

  .flame-container { overflow-x: auto; background: #0a0a0d; padding: 16px 20px; }
  table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
  th, td { text-align: left; padding: 11px 16px; border-bottom: 1px solid var(--border-soft); }
  th { color: var(--text-3); font-weight: 500; font-size: 11.5px; background: var(--surface-sub); }
  td.num, th.num { text-align: right; }
  tr:hover td { background: rgba(255, 255, 255, 0.02); }
  .pct-bar-wrap { display: inline-flex; align-items: center; gap: 10px; }
  .pct-bar { width: 76px; height: 5px; border-radius: 999px; background: #27272a; overflow: hidden; display: inline-block; }
  .pct-bar-fill { height: 100%; background: #e4e4e7; border-radius: 999px; }
  .hidden { display: none !important; }
  .empty-box { padding: 36px; text-align: center; color: var(--text-3); font-size: 12.5px; }
  .mem-grid { display: grid; grid-template-columns: 7fr 5fr; gap: 20px; }
  @media (max-width: 1024px) { .mem-grid { grid-template-columns: 1fr; } }
  .stack-bar { height: 11px; width: 100%; border-radius: 6px; background: #18181b; overflow: hidden; display: flex; gap: 2px; margin-bottom: 16px; }
  .mem-cat-row { margin-bottom: 12px; }
  .mem-cat-top { display: flex; justify-content: space-between; align-items: center; gap: 10px; font-size: 12.5px; }
  .mem-cat-desc { font-size: 11.5px; color: var(--text-3); margin: 2px 0 0 16px; }
  .consumer-row {
    padding: 18px 20px; border-bottom: 1px solid var(--border-soft);
    display: flex; justify-content: space-between; align-items: flex-start; gap: 20px; flex-wrap: wrap;
  }
  .consumer-row:last-child { border-bottom: 0; }
  .consumer-row:hover { background: rgba(255, 255, 255, 0.015); }
  .consumer-main { flex: 1; min-width: 280px; }
  .consumer-side { width: 184px; text-align: right; flex-shrink: 0; }
  .filter-pills { display: inline-flex; background: var(--bg); border: 1px solid var(--border); padding: 2px; border-radius: 7px; gap: 2px; }
  .filter-pill { border: 0; background: transparent; color: var(--text-2); padding: 4px 10px; border-radius: 5px; font-size: 11.5px; cursor: pointer; white-space: nowrap; }
  .filter-pill.active { background: #27272a; color: #fafafa; font-weight: 500; }

  .topo-card.fullscreen {
    position: fixed; inset: 0; z-index: 80; border-radius: 0; border: 0;
    display: flex; flex-direction: column; background: #09090b;
  }
  .topo-subbar {
    padding: 8px 20px; background: #0d0d10; border-bottom: 1px solid var(--border-soft);
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; font-size: 11.5px;
  }
  .topo-select {
    background: #0b0b0e; border: 1px solid var(--border); color: #d4d4d8;
    border-radius: 7px; padding: 5px 10px; font-size: 11.5px; font-family: var(--mono); cursor: pointer;
  }
  .topo-select:focus { outline: none; border-color: rgba(255,255,255,0.28); }
  .topo-stage {
    position: relative; height: 560px; overflow: hidden; user-select: none; touch-action: none;
    background-color: #07070a;
    background-image: radial-gradient(circle at 1px 1px, rgba(255,255,255,0.065) 1px, transparent 0);
    background-size: 24px 24px; cursor: grab;
  }
  .topo-card.fullscreen .topo-stage { flex: 1; height: auto; min-height: 0; }
  .topo-stage.panning { cursor: grabbing; }
  .topo-stage::before {
    content: ""; position: absolute; inset: 0; pointer-events: none;
    background: radial-gradient(ellipse 70% 45% at 50% 0%, rgba(255,255,255,0.028), transparent 70%);
  }
  .topo-hint {
    position: absolute; top: 12px; left: 14px; pointer-events: none; z-index: 5;
    font-size: 11px; color: #71717a; background: rgba(11,11,14,0.82); backdrop-filter: blur(8px);
    border: 1px solid rgba(255,255,255,0.07); border-radius: 6px; padding: 4px 10px;
  }
  .topo-hover {
    position: absolute; top: 12px; right: 14px; pointer-events: none; z-index: 6; display: none;
    max-width: 340px; background: rgba(17,17,20,0.95); backdrop-filter: blur(10px);
    border: 1px solid rgba(255,255,255,0.12); border-radius: 8px; padding: 10px 12px;
    box-shadow: 0 12px 32px rgba(0,0,0,0.55);
  }
  .topo-dock {
    position: absolute; bottom: 14px; left: 14px; z-index: 6;
    display: inline-flex; align-items: center; gap: 3px; padding: 4px;
    background: rgba(17,17,20,0.92); backdrop-filter: blur(10px);
    border: 1px solid rgba(255,255,255,0.1); border-radius: 9px; box-shadow: 0 10px 28px rgba(0,0,0,0.45);
  }
  .topo-hud-btn {
    border: 0; background: transparent; color: #d4d4d8; height: 30px; min-width: 30px; padding: 0 9px;
    border-radius: 6px; font-size: 12px; font-weight: 500; cursor: pointer; white-space: nowrap;
    display: inline-flex; align-items: center; justify-content: center; transition: background 120ms, color 120ms;
  }
  .topo-hud-btn:hover { background: rgba(255,255,255,0.09); color: #ffffff; }
  .topo-dock-sep { width: 1px; height: 16px; background: rgba(255,255,255,0.1); margin: 0 3px; }
  .topo-minimap {
    position: absolute; bottom: 14px; right: 14px; z-index: 6; padding: 6px;
    background: rgba(11,11,15,0.92); backdrop-filter: blur(10px);
    border: 1px solid rgba(255,255,255,0.1); border-radius: 9px; box-shadow: 0 10px 28px rgba(0,0,0,0.45);
  }
  @media (max-width: 640px) { .topo-minimap { display: none; } }
</style>
</head>
<body>
<header class="topbar">
  <div class="topbar-inner">
    <div class="brand">pyxray</div>
    <div class="nav-tabs" role="tablist">
      <button id="tabReplay" class="nav-tab active" role="tab" aria-selected="true">Timeline Replay</button>
      <button id="tabMemory" class="nav-tab" role="tab" aria-selected="false">Real Memory Forensics</button>
      <button id="tabFlame" class="nav-tab" role="tab" aria-selected="false">60s Flamegraph &amp; Hotspots</button>
    </div>
    <div class="top-right">
      <div class="mono" id="headerClock" style="font-size:12px;color:var(--text-2);white-space:nowrap;">0.0s / 0.0s</div>
      <button id="btnLang" class="lang-btn" type="button" aria-label="Switch language to Chinese">中文</button>
    </div>
  </div>
</header>

<main class="container">
  <section class="card hero-verdict" id="diagBanner"></section>

  <section id="viewReplay" style="display:flex;flex-direction:column;gap:20px;">
    <div class="card">
      <div class="panel-header">
        <div>
          <span class="panel-title" id="lblSwimlaneTitle">Multi-Thread Activity Timeline</span>
          <span class="panel-sub" id="lblSwimlaneSub">Click or drag any moment to scrub replay; click a thread row to inspect stack</span>
        </div>
        <div class="legend" id="swimlaneLegend">
          <span class="legend-item"><span class="swatch" style="background:var(--biz)"></span><span id="legBiz">Business Code</span></span>
          <span class="legend-item"><span class="swatch" style="background:var(--fw)"></span><span id="legFw">Framework</span></span>
          <span class="legend-item"><span class="swatch" style="background:var(--io)"></span><span id="legIo">DB / Net IO</span></span>
          <span class="legend-item"><span class="swatch" style="background:var(--block)"></span><span id="legBlock">Lock / Loop Blocked</span></span>
          <span class="legend-item"><span class="swatch" style="background:#3f3f46"></span><span id="legIdle">Idle</span></span>
        </div>
      </div>
      <div class="swimlane-wrap">
        <canvas id="swimlaneCanvas" height="240"></canvas>
      </div>
      <div class="player-bar">
        <button id="btnPlay" class="btn btn-primary" aria-label="Play or pause replay">Play</button>
        <button id="btnPrev" class="btn" aria-label="Previous frame">Prev</button>
        <button id="btnNext" class="btn" aria-label="Next frame">Next</button>
        <input id="scrubber" class="scrubber" type="range" min="0" max="0" value="0" aria-label="Timeline scrubber" />
        <span id="timeLabel" class="mono" style="font-size:12px;min-width:112px;text-align:right;">0.0s / 0.0s</span>
        <div class="speed-group" id="speedGroup" aria-label="Playback speed">
          <button class="speed-btn mono" data-speed="0.5">0.5x</button>
          <button class="speed-btn mono active" data-speed="1">1x</button>
          <button class="speed-btn mono" data-speed="2">2x</button>
          <button class="speed-btn mono" data-speed="5">5x</button>
        </div>
        <button id="btnLoop" class="btn active" aria-pressed="true">Loop: On</button>
      </div>
    </div>

    <div class="card topo-card" id="topologyCard">
      <div class="panel-header">
        <div>
          <span class="panel-title" id="lblTopoTitle">Concurrent Process · Thread · Call-Stack Live Topology</span>
          <span class="panel-sub mono" id="topoMetaLabel"></span>
        </div>
        <div style="display:flex;flex-wrap:wrap;align-items:center;gap:10px;">
          <div class="filter-pills" id="topoFilterGroup">
            <button type="button" class="filter-pill active" data-tfilter="all" id="btnTopoFilterAll">All Processes</button>
            <button type="button" class="filter-pill" data-tfilter="active" id="btnTopoFilterActive">Active Only</button>
            <button type="button" class="filter-pill" data-tfilter="alerts" id="btnTopoFilterAlerts">Alerts Only</button>
          </div>
          <select id="topoProcSelect" class="topo-select" aria-label="Jump to process"></select>
          <button type="button" id="btnTopoFullscreen" class="btn" aria-label="Expand fullscreen">Expand fullscreen</button>
        </div>
      </div>
      <div class="topo-subbar">
        <div class="legend" style="gap:14px;">
          <span class="legend-item"><span class="swatch" style="background:#10b981;border-radius:999px;width:8px;height:8px;"></span><span id="legTopoBiz">CPU / Business</span></span>
          <span class="legend-item"><span class="swatch" style="background:#f59e0b;border-radius:999px;width:8px;height:8px;"></span><span id="legTopoIo">DB / Net IO</span></span>
          <span class="legend-item"><span class="swatch" style="background:#f43f5e;border-radius:999px;width:8px;height:8px;"></span><span id="legTopoBlock">Blocked / Lock / Stuck</span></span>
          <span class="legend-item"><span class="swatch" style="background:#52525b;border-radius:999px;width:8px;height:8px;"></span><span id="legTopoIdle">Idle Wait ↻</span></span>
        </div>
        <div style="display:flex;flex-wrap:wrap;align-items:center;gap:14px;">
          <label class="checkbox-label"><input id="chkTopoIdle" type="checkbox" checked /> <span id="lblTopoIdle">Show idle threads</span></label>
          <label class="checkbox-label"><input id="chkTopoCompact" type="checkbox" /> <span id="lblTopoCompact">Compact stacks</span></label>
          <label class="checkbox-label"><input id="chkTopoLibs" type="checkbox" /> <span id="lblTopoLibs">Show Python / pip libs</span></label>
        </div>
      </div>
      <div class="topo-stage" id="topologyViewport">
        <div id="topologyWrap" style="width:100%;height:100%;"></div>
        <div class="topo-hint" id="topoHint">Drag to pan · Scroll to zoom · Click node to inspect</div>
        <div class="topo-hover" id="topoHover"></div>
        <div class="topo-dock" data-topo-hud="1">
          <button type="button" class="topo-hud-btn mono" id="btnTopoZoomOut" aria-label="Zoom out">−</button>
          <button type="button" class="topo-hud-btn mono" id="btnTopoZoomReset" aria-label="Reset to 100%" style="min-width:50px;">100%</button>
          <button type="button" class="topo-hud-btn mono" id="btnTopoZoomIn" aria-label="Zoom in">+</button>
          <span class="topo-dock-sep" aria-hidden="true"></span>
          <button type="button" class="topo-hud-btn" id="btnTopoFit" aria-label="Fit to view">Fit to view</button>
          <button type="button" class="topo-hud-btn" id="btnTopoFocus" aria-label="Focus active node">Focus active</button>
        </div>
        <div class="topo-minimap" id="topoMinimapWrap" data-topo-hud="1"></div>
      </div>
      <div id="topologyFoot" style="padding:12px 20px;background:#0d0d10;border-top:1px solid var(--border-soft);font-size:12px;display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px;"></div>
    </div>

    <div class="card">
      <div class="panel-header">
        <div>
          <span class="panel-title" id="lblStackTitle">Process → Thread → Call-Stack Snapshot</span>
          <span class="panel-sub mono" id="snapMetaLabel"></span>
        </div>
      </div>
      <div class="filter-bar">
        <input id="searchInput" class="search-input" type="search" placeholder="Search function, file path, or tag (e.g. views.py / requests / lock)..." />
        <label class="checkbox-label"><input id="chkActiveOnly" type="checkbox" /> <span id="lblActiveOnly">Active threads only</span></label>
        <label class="checkbox-label"><input id="chkBusinessOnly" type="checkbox" /> <span id="lblBizOnly">Business frames only</span></label>
      </div>
      <div id="processTree"></div>
    </div>
  </section>

  <section id="viewMemory" class="hidden" style="display:flex;flex-direction:column;gap:20px;"></section>

  <section id="viewFlame" class="hidden" style="display:flex;flex-direction:column;gap:20px;">
    <div class="card">
      <div class="panel-header">
        <div>
          <span class="panel-title" id="lblFlameTitle">60s Aggregated Call-Stack Flamegraph</span>
          <span class="panel-sub" id="flameSubtitle">Click any frame block to focus zoom</span>
        </div>
        <div style="display:flex;flex-wrap:wrap;align-items:center;gap:12px;">
          <label class="checkbox-label"><input id="chkFlameAppOnly" type="checkbox" checked /> <span id="lblFlameAppOnly">Prioritize app code (hide Python / pip)</span></label>
          <button id="btnResetFlame" class="btn">Reset Zoom</button>
        </div>
      </div>
      <div class="flame-container" id="flameGraph"></div>
    </div>

    <div class="card">
      <div class="panel-header">
        <div>
          <h3 class="panel-title" id="lblHotspotsTitle">Top Time-Consuming Hotspots (Window Summary)</h3>
          <span class="panel-sub" id="lblHotspotsSub" style="margin-left:0;display:block;margin-top:2px;">Showing your application code &amp; direct blocking causes first</span>
        </div>
        <label class="checkbox-label"><input id="chkHotspotsShowLibs" type="checkbox" /> <span id="lblHotspotsShowLibs">Include Python / pip frames</span></label>
      </div>
      <div style="overflow-x:auto;">
        <table>
          <thead>
            <tr>
              <th id="thFuncLoc">Function &amp; Location</th>
              <th id="thLayer">Layer</th>
              <th id="thSelf" class="num">Self Samples</th>
              <th id="thTotal" class="num">Total Samples</th>
              <th id="thPct" class="num">Active Share</th>
            </tr>
          </thead>
          <tbody id="hotspotBody"></tbody>
        </table>
      </div>
    </div>
  </section>
</main>

<div id="tooltip" class="tooltip"></div>
<script id="pyxray-i18n" type="application/json">__I18N_JSON__</script>
<script id="pyxray-data" type="application/json">__PAYLOAD_JSON__</script>
<script>
(function() {
  "use strict";
  var I18N = JSON.parse(document.getElementById("pyxray-i18n").textContent || "{}");
  var DATA = JSON.parse(document.getElementById("pyxray-data").textContent || "{}");
  var STRINGS = DATA.strings || [];
  var FRAMES = DATA.frames || [];
  var PROCESSES = DATA.processes || [];
  var THREADS = DATA.threads || [];
  var SNAPSHOTS = DATA.snapshots || [];
  var META = DATA.meta || {};
  var DIAG = DATA.diagnostics || { findings: [], hotspots: [] };
  var MEMORY = DATA.memory || null;
  var memoryFilter = "all";
  var activeTab = "replay";

  var lang = (function() {
    try {
      var saved = localStorage.getItem("pyxray_lang");
      return saved === "zh" ? "zh" : "en";
    } catch (e) {
      return "en";
    }
  })();

  function t(key, vars) {
    var dict = I18N[lang] || I18N.en || {};
    var str = dict[key];
    if (str == null) str = (I18N.en && I18N.en[key]) || key;
    if (vars) {
      Object.keys(vars).forEach(function(k) {
        str = str.split("{" + k + "}").join(String(vars[k]));
      });
    }
    return str;
  }

  function pickText(obj, field) {
    if (!obj) return "";
    if (obj.i18n && obj.i18n[lang] && obj.i18n[lang][field] != null) return obj.i18n[lang][field];
    return obj[field] != null ? obj[field] : "";
  }

  function tSubTag(raw) {
    if (!raw) return "";
    var map = I18N.subTags || {};
    return (map[raw] && map[raw][lang]) ? map[raw][lang] : raw;
  }

  function tState(st) {
    var map = I18N.threadStates || {};
    var entry = map[String(st)];
    return entry ? (entry[lang] || entry.en) : t("unknownState");
  }

  function tLoop(st) {
    var map = I18N.loopLabels || {};
    var key = (st === 5 || st === 4 || st === 2 || st === 3) ? String(st) : "active";
    var entry = map[key];
    return entry ? (entry[lang] || entry.en) : "";
  }

  function tMemPattern(code, fallback) {
    var map = I18N.memoryPatterns || {};
    var entry = map[code];
    return entry ? (entry[lang] || entry.en) : (fallback || "");
  }

  var CAT_COLORS = { 0: "#10b981", 1: "#60a5fa", 2: "#f59e0b", 3: "#f59e0b", 4: "#f43f5e", 5: "#52525b", 6: "#232329" };
  var CAT_CLASS = { 0: "biz", 1: "fw", 2: "io", 3: "io", 4: "lock", 5: "std", 6: "std" };

  var currentIndex = 0;
  var selectedThreadKey = null;
  var playing = false;
  var speed = 1;
  var loop = true;
  var timer = null;
  var searchQuery = "";
  var activeOnly = false;
  var businessOnly = false;
  var expandedStdlib = {};
  var flameRootFilter = "";

  // Start on first interesting alert frame if present
  for (var si = 0; si < SNAPSHOTS.length; si++) {
    var thMap = SNAPSHOTS[si].th || {};
    var foundHot = Object.keys(thMap).some(function(k) {
      var st = thMap[k][0];
      return st === 5 || st === 4 || st === 2;
    });
    if (foundHot) { currentIndex = si; break; }
  }
  for (var fi = 0; fi < (DIAG.findings || []).length; fi++) {
    if (DIAG.findings[fi].affectedThread) { selectedThreadKey = DIAG.findings[fi].affectedThread; break; }
  }

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function decodeFrame(fid) {
    var f = FRAMES[fid];
    if (!f) return { id: fid, file: "", func: "<unknown>", line: 0, cat: 5, subTag: "" };
    return { id: fid, file: STRINGS[f[0]] || "", func: STRINGS[f[1]] || "", line: f[2] || 0, cat: f[3] != null ? f[3] : 5, subTag: STRINGS[f[4]] || "" };
  }

  function isSystemOrPipFrame(fr) {
    if (!fr) return true;
    return fr.cat !== 0 && fr.cat !== 2 && fr.cat !== 3 && fr.cat !== 4;
  }

  function pickPrimaryUserFrame(frames) {
    for (var i = 0; i < frames.length; i++) { if (frames[i].cat === 0) return frames[i]; }
    for (var j = 0; j < frames.length; j++) {
      if (frames[j].cat === 4 || frames[j].cat === 2 || frames[j].cat === 3) return frames[j];
    }
    return frames[0] || null;
  }

  function filterAppFocusedChain(callerToCallee, includeLibs) {
    if (includeLibs || !callerToCallee.length) return { frames: callerToCallee, hiddenLibCount: 0 };
    var biz = callerToCallee.filter(function(f) { return f.cat === 0; });
    var causeLeaf = null;
    for (var i = callerToCallee.length - 1; i >= 0; i--) {
      var c = callerToCallee[i].cat;
      if (c === 4 || c === 2 || c === 3) { causeLeaf = callerToCallee[i]; break; }
    }
    var kept;
    if (biz.length) kept = causeLeaf ? biz.concat([causeLeaf]) : biz;
    else if (causeLeaf) kept = [causeLeaf];
    else kept = callerToCallee.slice(-1);
    return { frames: kept, hiddenLibCount: Math.max(0, callerToCallee.length - kept.length) };
  }

  function fmtSec(ms) { return (ms / 1000).toFixed(1) + "s"; }

  function cellColor(st, domCat) {
    if (st === 2 || st === 4 || st === 5) return "#f43f5e";
    if (st === 3) return "#232329";
    return CAT_COLORS[domCat] || "#3f3f46";
  }

  function roundRect(ctx, x, y, w, h, r) {
    var rad = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + rad, y);
    ctx.lineTo(x + w - rad, y);
    ctx.quadraticCurveTo(x + w, y, x + w, y + rad);
    ctx.lineTo(x + w, y + h - rad);
    ctx.quadraticCurveTo(x + w, y + h, x + w - rad, y + h);
    ctx.lineTo(x + rad, y + h);
    ctx.quadraticCurveTo(x, y + h, x, y + h - rad);
    ctx.lineTo(x, y + rad);
    ctx.quadraticCurveTo(x, y, x + rad, y);
    ctx.closePath();
    ctx.fill();
  }

  function applyStaticI18n() {
    var dur = Math.round(META.durationSec || 60);
    document.documentElement.lang = lang === "zh" ? "zh-CN" : "en";
    document.title = "pyxray " + t("reportHtmlSuffix") + " — " + (META.serviceName || "Python Service");
    document.getElementById("tabReplay").textContent = t("tabTimeline");
    document.getElementById("tabMemory").textContent = t("tabMemory");
    document.getElementById("tabFlame").textContent = t("tabFlame", { sec: dur });
    var btnLang = document.getElementById("btnLang");
    btnLang.textContent = t("langSwitchBtn");
    btnLang.setAttribute("aria-label", t("langSwitchAria"));

    document.getElementById("lblSwimlaneTitle").textContent = t("swimlaneTitle");
    document.getElementById("lblSwimlaneSub").textContent = t("swimlaneSub");
    document.getElementById("legBiz").textContent = t("legendBiz");
    document.getElementById("legFw").textContent = t("legendFw");
    document.getElementById("legIo").textContent = t("legendIo");
    document.getElementById("legBlock").textContent = t("legendBlock");
    document.getElementById("legIdle").textContent = t("legendIdle");

    var btnPlay = document.getElementById("btnPlay");
    btnPlay.textContent = playing ? t("btnPause") : t("btnPlay");
    btnPlay.setAttribute("aria-label", t("ariaPlay"));
    var btnPrev = document.getElementById("btnPrev");
    btnPrev.textContent = t("btnPrev");
    btnPrev.setAttribute("aria-label", t("ariaPrev"));
    var btnNext = document.getElementById("btnNext");
    btnNext.textContent = t("btnNext");
    btnNext.setAttribute("aria-label", t("ariaNext"));
    document.getElementById("scrubber").setAttribute("aria-label", t("ariaScrubber"));
    document.getElementById("speedGroup").setAttribute("aria-label", t("ariaSpeedGroup"));
    document.getElementById("btnLoop").textContent = loop ? t("loopOn") : t("loopOff");

    document.getElementById("lblTopoTitle").textContent = t("topoTitle");
    document.getElementById("legTopoBiz").textContent = t("topoLegendBiz");
    document.getElementById("legTopoIo").textContent = t("topoLegendIo");
    document.getElementById("legTopoBlock").textContent = t("topoLegendBlock");
    document.getElementById("legTopoIdle").textContent = t("topoLegendIdle");
    document.getElementById("lblTopoIdle").textContent = t("topoShowIdle");
    document.getElementById("lblTopoCompact").textContent = t("topoCompactChains");
    document.getElementById("lblTopoLibs").textContent = t("topoShowSystemLibs");
    document.getElementById("btnTopoFilterAll").textContent = t("topoFilterAll");
    document.getElementById("btnTopoFilterActive").textContent = t("topoFilterActive");
    document.getElementById("btnTopoFilterAlerts").textContent = t("topoFilterAlerts");
    document.getElementById("topoHint").textContent = t("topoHintPanZoom");
    document.getElementById("btnTopoZoomOut").setAttribute("aria-label", t("topoZoomOut"));
    document.getElementById("btnTopoZoomOut").title = t("topoZoomOut");
    document.getElementById("btnTopoZoomReset").setAttribute("aria-label", t("topoZoomReset"));
    document.getElementById("btnTopoZoomReset").title = t("topoZoomReset");
    document.getElementById("btnTopoZoomIn").setAttribute("aria-label", t("topoZoomIn"));
    document.getElementById("btnTopoZoomIn").title = t("topoZoomIn");
    document.getElementById("btnTopoFit").textContent = t("topoFitView");
    document.getElementById("btnTopoFit").setAttribute("aria-label", t("topoFitView"));
    document.getElementById("btnTopoFocus").textContent = t("topoFocusActive");
    document.getElementById("btnTopoFocus").setAttribute("aria-label", t("topoFocusActive"));
    var fsBtn = document.getElementById("btnTopoFullscreen");
    fsBtn.textContent = topoFullscreen ? t("topoFullscreenExit") : t("topoFullscreenEnter");
    fsBtn.setAttribute("aria-label", topoFullscreen ? t("topoFullscreenExit") : t("topoFullscreenEnter"));

    document.getElementById("lblStackTitle").textContent = t("stackTitle");
    document.getElementById("searchInput").placeholder = t("searchPlaceholder");
    document.getElementById("lblActiveOnly").textContent = t("chkActiveOnly");
    document.getElementById("lblBizOnly").textContent = t("chkBusinessOnly");

    document.getElementById("lblFlameTitle").textContent = t("flameTitle", { sec: dur });
    document.getElementById("lblFlameAppOnly").textContent = t("flameAppOnly");
    document.getElementById("btnResetFlame").textContent = t("flameResetZoom");
    document.getElementById("lblHotspotsTitle").textContent = t("hotspotsTitle");
    document.getElementById("lblHotspotsSub").textContent = flameAppOnly ? t("hotspotsAppFocused") : "";
    document.getElementById("lblHotspotsShowLibs").textContent = t("hotspotsShowLibs");
    document.getElementById("thFuncLoc").textContent = t("colFuncLoc");
    document.getElementById("thLayer").textContent = t("colLayer");
    document.getElementById("thSelf").textContent = t("colSelf");
    document.getElementById("thTotal").textContent = t("colTotal");
    document.getElementById("thPct").textContent = t("colActivePct");
  }

  function renderHeroAndDiag() {
    var banner = document.getElementById("diagBanner");
    var lvl = DIAG.healthLevel || "healthy";
    banner.className = "card hero-verdict " + lvl;
    var lvlClass = lvl === "critical" ? "level-critical" : (lvl === "warning" ? "level-warning" : "level-healthy");
    var lvlText = lvl === "critical" ? t("healthCritical") : (lvl === "warning" ? t("healthWarning") : t("healthHealthy"));

    var comp = META.compressionStats || {};
    var savedPct = comp.rawFrameRefs ? ((1 - comp.uniqueFrames / comp.rawFrameRefs) * 100).toFixed(1) + "%" : "-";
    var critCnt = (DIAG.findings || []).filter(function(f) { return f.severity === "critical"; }).length;

    var cardsHtml = (DIAG.findings || []).slice(0, 6).map(function(f) {
      var isC = f.severity === "critical";
      var isW = f.severity === "warning";
      var sevTxt = isC ? t("sevCritical") : (isW ? t("sevWarning") : t("sevInfo"));
      var sevCls = isC ? "level-critical" : (isW ? "level-warning" : "level-healthy");
      var barCol = isC ? "#f43f5e" : (isW ? "#f59e0b" : "#10b981");
      var pct = Math.max(4, Math.min(100, f.ratioPct || 0));
      var fTitle = pickText(f, "title");
      var fDetail = pickText(f, "detail");
      var fSuggestion = pickText(f, "suggestion");
      var jumpHtml = f.affectedThread
        ? "<button class='jump-btn' data-jump='" + esc(f.affectedThread) + "'>" + esc(t("btnLocate")) + " ↗</button>"
        : ((f.category === "memory_accumulation" || f.category === "memory_duplication")
          ? "<button class='jump-btn' data-open-mem='1'>" + esc(t("btnMemForensics")) + " ↗</button>"
          : "");
      return "<article class='finding-card'>" +
        "<div>" +
        "<div class='finding-head'><span>" + esc(fTitle) + "</span><span class='mono " + sevCls + "' style='white-space:nowrap;'>" + esc(sevTxt) + (f.ratioPct ? " · " + f.ratioPct + "%" : "") + "</span></div>" +
        (f.ratioPct ? "<div class='meter'><div class='meter-fill' style='width:" + pct + "%;background:" + barCol + "'></div></div>" : "") +
        "<p class='finding-detail'>" + esc(fDetail) + "</p>" +
        "</div>" +
        "<div class='finding-foot'><span style='overflow:hidden;text-overflow:ellipsis;white-space:nowrap;' title='" + esc(t("adviceTooltipPrefix") + fSuggestion) + "'><span style='color:#71717a;'>" + esc(t("advicePrefix")) + "</span>" + esc(fSuggestion) + "</span>" + jumpHtml + "</div>" +
        "</article>";
    }).join("");

    var memSum = MEMORY && MEMORY.summary ? MEMORY.summary : null;
    var kpi4Html = memSum
      ? "<div class='kpi-cell'><div class='kpi-label'>" + esc(t("kpiRealPss")) + "</div><div class='kpi-val mono'>" + esc(memSum.realPssMb.toFixed(1)) + " MB</div><div class='kpi-sub mono'>" + esc(t("kpiApparentRss", { val: Math.round(memSum.totalRssMb) })) + (memSum.windowDeltaMb >= 2 ? " <span class='level-critical'>+" + esc(memSum.windowDeltaMb.toFixed(1)) + "M</span>" : "") + "</div></div>"
      : "<div class='kpi-cell'><div class='kpi-label'>" + esc(t("kpiFrameDedup")) + "</div><div class='kpi-val mono'>" + esc(savedPct) + "</div><div class='kpi-sub mono'>" + esc(comp.uniqueFrames || 0) + "/" + esc(comp.rawFrameRefs || 0) + "</div></div>";

    var headline = pickText(DIAG, "summaryHeadline") || t("reportHtmlSuffix");
    var summary = pickText(DIAG, "plainSummary") || "";

    banner.innerHTML =
      "<div class='hero-top'>" +
      "<div class='hero-left'>" +
      "<div class='hero-meta'>" +
      "<span class='" + lvlClass + "' style='font-weight:600;'>" + esc(lvlText) + "</span><span class='sep'>·</span>" +
      "<span style='color:#d4d4d8;'>" + esc(META.framework) + "</span><span class='sep'>·</span>" +
      "<span>" + esc(META.serverType) + "</span><span class='sep'>·</span>" +
      "<span>" + esc(t("autoDiscovery", { mode: META.discoveryMode || "" })) + "</span><span class='sep'>·</span>" +
      "<span class='mono'>Python " + esc(META.pythonVersion) + "</span>" +
      "</div>" +
      "<h1 class='hero-title'>" + esc(META.serviceName) + " — " + esc(headline) + "</h1>" +
      "<p class='hero-summary'>" + esc(summary) + "</p>" +
      "</div>" +
      "<div class='kpi-strip'>" +
      "<div class='kpi-cell'><div class='kpi-label'>" + esc(t("kpiWindow")) + "</div><div class='kpi-val mono'>" + esc(META.durationSec) + "s</div><div class='kpi-sub mono'>" + esc(t("kpiSnapshots", { n: META.totalSnapshots || 0 })) + "</div></div>" +
      "<div class='kpi-cell'><div class='kpi-label'>" + esc(t("kpiProcThread")) + "</div><div class='kpi-val mono'>" + esc(META.processCount) + " / " + esc(META.totalThreadCount) + "</div><div class='kpi-sub'>" + esc(t("kpiFullTree")) + "</div></div>" +
      "<div class='kpi-cell'><div class='kpi-label'>" + esc(t("kpiCritAlerts")) + "</div><div class='kpi-val mono " + (critCnt > 0 ? "level-critical" : "level-healthy") + "'>" + esc(t("kpiCritCount", { n: critCnt })) + "</div><div class='kpi-sub'>" + esc(t("kpiTotalFindings", { n: (DIAG.findings || []).length })) + "</div></div>" +
      kpi4Html +
      "</div></div>" +
      (cardsHtml ? "<div class='findings-grid'>" + cardsHtml + "</div>" : "");

    banner.querySelectorAll("[data-jump]").forEach(function(btn) {
      btn.addEventListener("click", function() {
        var tk = btn.getAttribute("data-jump");
        selectedThreadKey = tk;
        switchTab("replay");
        for (var i = 0; i < SNAPSHOTS.length; i++) {
          var e = SNAPSHOTS[i].th[tk];
          if (e && e[0] !== 3) { stopPlayback(); setIndex(i); break; }
        }
      });
    });
    banner.querySelectorAll("[data-open-mem]").forEach(function(btn) {
      btn.addEventListener("click", function() { switchTab("memory"); });
    });
  }

  var canvas = document.getElementById("swimlaneCanvas");
  var ctx = canvas.getContext("2d");
  var LEFT_LABEL_W = 248;
  var ROW_H = 34;
  var TOP_AXIS_H = 34;

  function drawSwimlane() {
    if (!ctx) return;
    var wrap = canvas.parentElement;
    var cssW = Math.max(760, wrap.clientWidth - 2);
    var cssH = TOP_AXIS_H + Math.max(1, THREADS.length) * ROW_H + 12;
    var dpr = window.devicePixelRatio || 1;
    canvas.width = Math.floor(cssW * dpr);
    canvas.height = Math.floor(cssH * dpr);
    canvas.style.width = cssW + "px";
    canvas.style.height = cssH + "px";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    ctx.fillStyle = "#0a0a0d";
    ctx.fillRect(0, 0, cssW, cssH);

    var plotW = cssW - LEFT_LABEL_W - 22;
    var n = Math.max(1, SNAPSHOTS.length);
    var cellW = plotW / n;
    var maxMs = SNAPSHOTS.length ? SNAPSHOTS[SNAPSHOTS.length - 1].t : 0;

    ctx.fillStyle = "#111114";
    ctx.fillRect(0, 0, cssW, TOP_AXIS_H);
    ctx.strokeStyle = "rgba(255,255,255,0.07)";
    ctx.beginPath();
    ctx.moveTo(0, TOP_AXIS_H - 0.5); ctx.lineTo(cssW, TOP_AXIS_H - 0.5);
    ctx.moveTo(LEFT_LABEL_W - 8.5, 0); ctx.lineTo(LEFT_LABEL_W - 8.5, cssH);
    ctx.stroke();

    ctx.fillStyle = "#71717a";
    ctx.font = "500 11px " + getComputedStyle(document.body).getPropertyValue("--sans");
    ctx.fillText(t("swimlaneAxisTitle"), 16, 21);

    var ticks = 6;
    for (var tk = 0; tk <= ticks; tk++) {
      var x = LEFT_LABEL_W + (plotW * tk) / ticks;
      var tVal = (maxMs * tk) / ticks;
      ctx.fillStyle = "#71717a";
      ctx.font = "400 11px " + getComputedStyle(document.body).getPropertyValue("--mono");
      ctx.fillText(fmtSec(tVal), Math.min(cssW - 44, x + 3), 21);
      ctx.strokeStyle = "rgba(255,255,255,0.04)";
      ctx.beginPath(); ctx.moveTo(Math.round(x) + 0.5, TOP_AXIS_H); ctx.lineTo(Math.round(x) + 0.5, cssH); ctx.stroke();
    }

    var procRole = {};
    PROCESSES.forEach(function(p) { procRole[p.pid] = p.role; });

    for (var r = 0; r < THREADS.length; r++) {
      var th = THREADS[r];
      var y = TOP_AXIS_H + r * ROW_H;
      var isSel = selectedThreadKey === th.key;
      if (isSel) { ctx.fillStyle = "rgba(255,255,255,0.045)"; ctx.fillRect(0, y, cssW, ROW_H); }
      else if (r % 2 === 1) { ctx.fillStyle = "rgba(255,255,255,0.012)"; ctx.fillRect(0, y, cssW, ROW_H); }

      ctx.strokeStyle = "rgba(255,255,255,0.035)";
      ctx.beginPath(); ctx.moveTo(0, y + ROW_H - 0.5); ctx.lineTo(cssW, y + ROW_H - 0.5); ctx.stroke();

      var rShort = procRole[th.pid] === "Master" ? "M" : "W";
      ctx.fillStyle = rShort === "M" ? "#71717a" : "#a1a1aa";
      ctx.font = "500 11px " + getComputedStyle(document.body).getPropertyValue("--mono");
      ctx.fillText("#" + th.pid + " " + rShort, 16, y + 21);

      var tName = th.name.length > 19 ? th.name.slice(0, 18) + "…" : th.name;
      ctx.fillStyle = isSel ? "#fafafa" : (th.isMain ? "#e4e4e7" : "#a1a1aa");
      ctx.font = (th.isMain || isSel ? "600 " : "400 ") + "11.5px " + getComputedStyle(document.body).getPropertyValue("--mono");
      ctx.fillText(tName, 92, y + 21);

      var segStart = 0;
      while (segStart < SNAPSHOTS.length) {
        var e0 = SNAPSHOTS[segStart].th[th.key];
        if (!e0) { segStart++; continue; }
        var col = cellColor(e0[0], e0[2]);
        var isIdle = e0[0] === 3;
        var segEnd = segStart + 1;
        while (segEnd < SNAPSHOTS.length) {
          var en = SNAPSHOTS[segEnd].th[th.key];
          if (!en || cellColor(en[0], en[2]) !== col) break;
          segEnd++;
        }
        var sx = LEFT_LABEL_W + segStart * cellW;
        var sw = Math.max(2.5, (segEnd - segStart) * cellW - 2);
        var bh = isIdle ? 10 : 18;
        var by = y + (ROW_H - bh) / 2;
        ctx.fillStyle = col;
        roundRect(ctx, sx, by, sw, bh, isIdle ? 2 : 4);
        if (!isIdle && sw > 8) {
          ctx.fillStyle = "rgba(255,255,255,0.14)";
          ctx.fillRect(sx + 2, by + 1, sw - 4, 1.2);
        }
        segStart = segEnd;
      }
    }

    if (SNAPSHOTS.length > 0) {
      var px = LEFT_LABEL_W + (currentIndex + 0.5) * cellW;
      ctx.strokeStyle = "rgba(250,250,250,0.92)";
      ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.moveTo(px, TOP_AXIS_H - 6); ctx.lineTo(px, cssH); ctx.stroke();
      var badge = fmtSec(SNAPSHOTS[currentIndex].t);
      ctx.font = "600 10.5px " + getComputedStyle(document.body).getPropertyValue("--mono");
      var bw = ctx.measureText(badge).width + 12;
      var bx = Math.max(LEFT_LABEL_W, Math.min(cssW - bw - 4, px - bw / 2));
      ctx.fillStyle = "#fafafa";
      roundRect(ctx, bx, 6, bw, 20, 4);
      ctx.fillStyle = "#09090b";
      ctx.fillText(badge, bx + 6, 19.5);
      ctx.lineWidth = 1;
    }
  }

  function renderTree() {
    var container = document.getElementById("processTree");
    if (!SNAPSHOTS.length) { container.innerHTML = "<div class='empty-box'>" + esc(t("noSnapshots")) + "</div>"; return; }
    var snap = SNAPSHOTS[currentIndex];
    var prevSnap = currentIndex > 0 ? SNAPSHOTS[currentIndex - 1] : null;
    var maxMs = SNAPSHOTS[SNAPSHOTS.length - 1].t;
    var clockStr = fmtSec(snap.t) + " / " + fmtSec(maxMs);
    document.getElementById("timeLabel").textContent = clockStr;
    document.getElementById("headerClock").textContent = clockStr;
    document.getElementById("snapMetaLabel").textContent = t("topoSnapMeta", { idx: currentIndex + 1, total: SNAPSHOTS.length, sec: fmtSec(snap.t) });
    document.getElementById("scrubber").value = String(currentIndex);

    var q = searchQuery.trim().toLowerCase();
    var filtered = [];
    PROCESSES.forEach(function(proc) {
      var pm = snap.p[String(proc.pid)] || [0, 0, 0, 0, 0, "S"];
      var ths = [];
      THREADS.filter(function(tItem) { return tItem.pid === proc.pid; }).forEach(function(th) {
        var entry = snap.th[th.key];
        if (!entry) return;
        if (activeOnly && entry[0] === 3) return;
        var decoded = (entry[1] || []).map(decodeFrame);
        if (q) {
          var hit = th.name.toLowerCase().indexOf(q) !== -1 || decoded.some(function(fr) {
            return fr.file.toLowerCase().indexOf(q) !== -1 || fr.func.toLowerCase().indexOf(q) !== -1 || fr.subTag.toLowerCase().indexOf(q) !== -1 || tSubTag(fr.subTag).toLowerCase().indexOf(q) !== -1;
          });
          if (!hit) return;
        }
        ths.push({ th: th, st: entry[0], frames: businessOnly ? decoded.filter(function(f) { return f.cat === 0; }) : decoded });
      });
      if (ths.length) filtered.push({ proc: proc, pm: pm, ths: ths });
    });

    if (!filtered.length) {
      container.innerHTML = "<div class='empty-box'>" + esc(t("noMatchedThreads")) + "</div>";
      return;
    }

    var focused = null;
    filtered.forEach(function(p) {
      p.ths.forEach(function(tItem) { if (tItem.th.key === selectedThreadKey) focused = { p: p, t: tItem }; });
    });
    if (!focused) {
      filtered.forEach(function(p) {
        p.ths.forEach(function(tItem) { if (!focused && tItem.st !== 3) focused = { p: p, t: tItem }; });
      });
    }
    if (!focused) focused = { p: filtered[0], t: filtered[0].ths[0] };
    selectedThreadKey = focused.t.th.key;

    var railHtml = filtered.map(function(p) {
      var btns = p.ths.map(function(tItem) {
        var isAct = tItem.th.key === selectedThreadKey;
        var primaryFr = pickPrimaryUserFrame(tItem.frames);
        var topFn = primaryFr ? primaryFr.func + "()" : t("idleWait");
        return "<button class='rail-thread" + (isAct ? " active" : "") + "' data-select='" + esc(tItem.th.key) + "'>" +
          "<div class='rail-thread-top'><span class='mono'>" + esc(tItem.th.name) + "</span><span class='st-" + tItem.st + "' style='font-size:11px;'>" + esc(tState(tItem.st)) + "</span></div>" +
          "<div class='rail-thread-fn mono'>" + esc(topFn) + "</div></button>";
      }).join("");
      return "<div class='rail-proc'><div class='rail-proc-head mono'><span>[" + esc(p.proc.role) + "] PID " + esc(p.proc.pid) + "</span><span>" + esc(p.pm[0]) + "% · " + esc(p.pm[1]) + "MB</span></div>" + btns + "</div>";
    }).join("");

    var ft = focused.t;
    var fp = focused.p;
    var prevIds = {};
    if (prevSnap && prevSnap.th[ft.th.key]) {
      (prevSnap.th[ft.th.key][1] || []).forEach(function(id) { prevIds[id] = true; });
    }
    var isExp = !!expandedStdlib[ft.th.key];
    var hasBizOrCause = ft.frames.some(function(f) { return f.cat === 0 || f.cat === 2 || f.cat === 3 || f.cat === 4; });
    var hiddenStd = 0;
    var framesHtml = "";
    ft.frames.forEach(function(fr, idx) {
      var low = !businessOnly && isSystemOrPipFrame(fr) && (hasBizOrCause || idx > 0);
      if (low && !isExp) { hiddenStd++; return; }
      var changed = prevSnap && !prevIds[fr.id];
      var num = idx < 10 ? "0" + idx : String(idx);
      framesHtml += "<li class='stack-frame " + (CAT_CLASS[fr.cat] || "std") + (changed ? " changed" : "") + "'>" +
        "<span class='mono'><span class='frame-depth'>#" + num + "</span><strong>" + esc(fr.func) + "()</strong> " +
        "<span style='color:#a1a1aa;margin-left:8px;'>" + esc(fr.file) + ":" + esc(fr.line) + "</span>" +
        (changed ? "<span class='changed-mark'>" + esc(t("changedFrame")) + "</span>" : "") + "</span>" +
        "<span class='frame-tag'>" + esc(tSubTag(fr.subTag)) + "</span></li>";
    });

    var toggleBtn = hiddenStd > 0
      ? "<button class='collapse-btn' data-expand='" + esc(ft.th.key) + "'>▸ " + esc(t("expandLibFrames", { n: hiddenStd })) + "</button>"
      : (isExp ? "<button class='collapse-btn' data-expand='" + esc(ft.th.key) + "'>▾ " + esc(t("collapseLibFrames")) + "</button>" : "");

    var detailHtml =
      "<div class='detail-head'>" +
      "<div><div class='mono' style='font-size:14px;font-weight:600;color:#fafafa;'>" + esc(ft.th.name) +
      " <span style='color:#71717a;font-weight:400;font-size:12px;'>TID " + esc(ft.th.tid) + "</span> · " +
      "<span class='st-" + ft.st + "' style='font-size:12px;'>" + esc(tState(ft.st)) + "</span></div>" +
      "<div class='mono' style='font-size:11px;color:#71717a;margin-top:4px;'>[" + esc(fp.proc.role) + "] PID " + esc(fp.proc.pid) + " — " + esc(fp.proc.cmdline) + "</div></div>" +
      "<div class='mono' style='font-size:12px;color:#a1a1aa;display:flex;gap:14px;flex-wrap:wrap;'>" +
      "<span>CPU <strong style='color:#f4f4f5'>" + esc(fp.pm[0]) + "%</strong></span>" +
      "<span>PSS <strong style='color:#34d399'>" + esc(fp.pm[6] != null ? fp.pm[6] : fp.pm[1]) + " MB</strong></span>" +
      "<span>RSS <strong style='color:#f4f4f5'>" + esc(fp.pm[1]) + " MB</strong></span>" +
      "<span>FD <strong style='color:#f4f4f5'>" + esc(fp.pm[3]) + "</strong></span>" +
      "<span>TCP <strong style='color:#f4f4f5'>" + esc(fp.pm[4]) + "</strong></span></div></div>" +
      "<ol class='stack-list'>" + (framesHtml || "<li class='stack-frame std'>" + esc(t("noBizFrames")) + "</li>") + "</ol>" + toggleBtn;

    container.innerHTML = "<div class='ide-split'><div class='ide-rail'>" + railHtml + "</div><div class='ide-detail'>" + detailHtml + "</div></div>";

    container.querySelectorAll("[data-select]").forEach(function(btn) {
      btn.addEventListener("click", function() {
        selectedThreadKey = btn.getAttribute("data-select");
        drawSwimlane();
        renderTopology();
        renderTree();
      });
    });
    container.querySelectorAll("[data-expand]").forEach(function(btn) {
      btn.addEventListener("click", function() {
        var k = btn.getAttribute("data-expand");
        expandedStdlib[k] = !expandedStdlib[k];
        renderTree();
      });
    });
  }

  var flameAppOnly = true;

  function renderFlamegraph() {
    var root = { name: t("rootCellTitle", { sec: Math.round(META.durationSec || 60) }), value: 0, cat: 1, children: {} };
    SNAPSHOTS.forEach(function(snap) {
      Object.keys(snap.th).forEach(function(k) {
        var entry = snap.th[k];
        if (entry[0] === 3) return;
        var fids = (entry[1] || []).slice().reverse();
        if (!fids.length) return;
        var decoded = fids.map(decodeFrame);
        var ordered = flameAppOnly ? filterAppFocusedChain(decoded, false).frames : decoded;
        if (!ordered.length) return;
        if (flameRootFilter) {
          var hit = ordered.some(function(fr) {
            return (fr.func + " " + fr.file).toLowerCase().indexOf(flameRootFilter.toLowerCase()) !== -1;
          });
          if (!hit) return;
        }
        root.value++;
        var node = root;
        ordered.forEach(function(fr) {
          var label = fr.func + " (" + fr.file.split("/").slice(-1)[0] + ":" + fr.line + ")";
          if (!node.children[label]) node.children[label] = { name: label, func: fr.func, value: 0, cat: fr.cat, children: {} };
          node = node.children[label];
          node.value++;
        });
      });
    });

    var rows = [];
    function collect(node, depth, xStart, width) {
      if (!rows[depth]) rows[depth] = [];
      rows[depth].push({ node: node, x: xStart, w: width });
      var offset = xStart;
      Object.keys(node.children).map(function(k) { return node.children[k]; })
        .sort(function(a, b) { return b.value - a.value; })
        .forEach(function(child) {
          var cw = node.value > 0 ? (child.value / node.value) * width : 0;
          if (cw >= 0.4) collect(child, depth + 1, offset, cw);
          offset += cw;
        });
    }
    if (root.value > 0) collect(root, 0, 0, 100);

    var svgW = 1140, rowH = 28, svgH = Math.max(100, rows.length * rowH + 16);
    var rects = "";
    rows.forEach(function(row, depth) {
      var y = svgH - (depth + 1) * rowH - 6;
      row.forEach(function(cell) {
        var px = (cell.x / 100) * svgW;
        var pw = Math.max(3, (cell.w / 100) * svgW - 2);
        var fill = depth === 0 ? "#18181b" : (CAT_COLORS[cell.node.cat] || "#3f3f46");
        var maxChars = Math.floor((pw - 14) / 7.8);
        var txt = maxChars >= 5 ? (cell.node.name.length > maxChars ? cell.node.name.slice(0, maxChars - 1) + "…" : cell.node.name) : "";
        rects += "<g class='flame-cell' data-func='" + esc(cell.node.func || "") + "' style='cursor:pointer'>" +
          "<title>" + esc(t("flameTooltipSamples", { name: cell.node.name, n: cell.node.value })) + "</title>" +
          "<rect x='" + px.toFixed(1) + "' y='" + y + "' width='" + pw.toFixed(1) + "' height='" + (rowH - 4) + "' rx='4' fill='" + fill + "' fill-opacity='" + (depth === 0 ? "1" : "0.88") + "' stroke='rgba(255,255,255,0.08)' stroke-width='0.75' />" +
          (txt ? "<text x='" + (px + 7).toFixed(1) + "' y='" + (y + 16) + "' fill='#fafafa' font-size='11' font-family='monospace'>" + esc(txt) + "</text>" : "") +
          "</g>";
      });
    });

    document.getElementById("flameSubtitle").textContent =
      t("flameSub", { n: root.value }) + (flameRootFilter ? t("flameFocused", { fn: flameRootFilter }) : "");
    document.getElementById("lblHotspotsSub").textContent = flameAppOnly ? t("hotspotsAppFocused") : "";
    document.getElementById("flameGraph").innerHTML = root.value > 0
      ? "<svg viewBox='0 0 " + svgW + " " + svgH + "' style='width:100%;min-width:760px;height:auto;display:block;'>" + rects + "</svg>"
      : "<div class='empty-box'>" + esc(t("flameEmpty")) + "</div>";

    document.querySelectorAll(".flame-cell").forEach(function(g) {
      g.addEventListener("click", function() {
        var fn = g.getAttribute("data-func") || "";
        if (fn) { flameRootFilter = fn; renderFlamegraph(); }
      });
    });

    var allHs = DIAG.hotspots || [];
    var hsList = allHs;
    if (flameAppOnly) {
      var appHs = allHs.filter(function(h) {
        var c = h.category || "";
        return c !== "Framework" && c !== "框架处理" && c !== "Stdlib / 3rd-Party" && c !== "标准库/第三方库" && c !== "Idle Wait" && c !== "空闲等待";
      });
      hsList = appHs.length ? appHs : allHs;
    }

    document.getElementById("hotspotBody").innerHTML = hsList.map(function(h) {
      var w = Math.max(4, Math.min(100, h.pct || 0));
      return "<tr>" +
        "<td class='mono'><strong>" + esc(h.func) + "()</strong><div style='color:#71717a;font-size:11px;'>" + esc(h.file) + ":" + esc(h.line) + "</div></td>" +
        "<td style='color:#a1a1aa;'>" + esc(tSubTag(h.subTag || h.category)) + "</td>" +
        "<td class='num mono' style='color:#a1a1aa;'>" + esc(h.selfSamples) + "</td>" +
        "<td class='num mono'>" + esc(h.totalSamples) + "</td>" +
        "<td class='num mono'><span class='pct-bar-wrap'><span class='pct-bar'><span class='pct-bar-fill' style='width:" + w + "%'></span></span><strong style='color:#fafafa;min-width:44px;text-align:right;'>" + esc(h.pct) + "%</strong></span></td>" +
        "</tr>";
    }).join("") || "<tr><td colspan='5' class='empty-box'>" + esc(flameAppOnly ? t("hotspotsEmptyApp") : t("noHotspots")) + "</td></tr>";
  }

  var showTopoIdle = true;
  var topoCompact = false;
  var showTopoLibs = false;
  var topoFilterMode = "all";
  var topoFullscreen = false;
  var topoTf = { x: 0, y: 0, scale: 1 };
  var topoLayoutCache = { totalW: 980, totalH: 420, placedProcs: [] };
  var topoHasFitted = false;
  var topoPanState = { active: false, startX: 0, startY: 0, ox: 0, oy: 0, moved: false };
  var topoMmDragging = false;
  var TOPO_MM_W = 188, TOPO_MM_H = 104;
  function clipStr(s, n) {
    s = String(s || "");
    return s.length <= n ? s : s.slice(0, Math.max(1, n - 1)) + "…";
  }
  function describeDoing(st, frames) {
    var top = frames[0];
    var biz = null;
    for (var i = 0; i < frames.length; i++) { if (frames[i].cat === 0) { biz = frames[i]; break; } }
    var fn = biz ? biz.func + "()" : (top ? top.func + "()" : "");
    if (lang === "zh") {
      if (st === 5) {
        if (frames.some(function(f) { return f.file.indexOf("requests") !== -1 || f.file.indexOf("urllib3") !== -1; })) {
          return "事件循环阻塞：同步 HTTP 请求卡住主循环（" + fn + "）";
        }
        if (frames.some(function(f) { return f.file.indexOf("time.sleep") !== -1 || f.func === "sleep"; })) {
          return "事件循环阻塞：主线程执行同步 sleep（" + fn + "）";
        }
        return "事件循环阻塞：主线程被同步操作卡住（" + fn + "）";
      }
      if (st === 4) return "疑似卡死：连续停留在 " + fn + " 未推进";
      if (st === 2 || frames.some(function(f) { return f.cat === 4; })) return "锁竞争等待：阻塞在线程锁获取（" + fn + "）";
      if (st === 3) {
        if (frames.some(function(f) { return f.file.indexOf("arbiter") !== -1; })) return "主控进程轮询守护 Worker 心跳";
        if (frames.some(function(f) { return f.file.indexOf("selectors") !== -1 || f.file.indexOf("asyncio") !== -1; })) return "事件循环空闲，等待新请求到达";
        return "线程池空闲待命，等待任务分发";
      }
      if (frames.some(function(f) { return f.cat === 2; })) return "数据库 IO 等待：执行 SQL 查询（" + fn + "）";
      if (frames.some(function(f) { return f.cat === 3; })) return "网络/外部 IO 等待：等待下游接口响应（" + fn + "）";
      if (biz) return "CPU 执行业务逻辑：" + biz.func + "()";
      return top ? "框架调度处理：" + tSubTag(top.subTag || top.func) + "()" : tState(st);
    }

    if (st === 5) {
      if (frames.some(function(f) { return f.file.indexOf("requests") !== -1 || f.file.indexOf("urllib3") !== -1; })) {
        return "Loop blocked: sync HTTP request (" + fn + ")";
      }
      if (frames.some(function(f) { return f.file.indexOf("time.sleep") !== -1 || f.func === "sleep"; })) {
        return "Loop blocked: sync sleep on main loop (" + fn + ")";
      }
      return "Loop blocked: sync call stalled (" + fn + ")";
    }
    if (st === 4) return "Suspected stuck on " + fn;
    if (st === 2 || frames.some(function(f) { return f.cat === 4; })) return "Lock wait: acquiring thread lock (" + fn + ")";
    if (st === 3) {
      if (frames.some(function(f) { return f.file.indexOf("arbiter") !== -1; })) return "Master polling worker heartbeats";
      if (frames.some(function(f) { return f.file.indexOf("selectors") !== -1 || f.file.indexOf("asyncio") !== -1; })) return "Event loop idle, awaiting requests";
      return "Worker pool idle, awaiting tasks";
    }
    if (frames.some(function(f) { return f.cat === 2; })) return "DB IO wait: executing SQL (" + fn + ")";
    if (frames.some(function(f) { return f.cat === 3; })) return "Net IO wait: awaiting HTTP (" + fn + ")";
    if (biz) return "Running business logic: " + biz.func + "()";
    return top ? "Framework dispatch: " + tSubTag(top.subTag || top.func) : tState(st);
  }

  function topoStateStroke(st) {
    if (st === 5 || st === 4 || st === 2) return "#f43f5e";
    if (st === 1) return "#f59e0b";
    if (st === 0) return "#10b981";
    return "#3f3f46";
  }
  function topoStateText(st) {
    if (st === 5 || st === 4 || st === 2) return "#fb7185";
    if (st === 1) return "#fbbf24";
    if (st === 0) return "#34d399";
    return "#71717a";
  }
  function topoCatColor(cat) {
    if (cat === 0) return "#10b981";
    if (cat === 1) return "#60a5fa";
    if (cat === 2 || cat === 3) return "#f59e0b";
    if (cat === 4) return "#f43f5e";
    return "#71717a";
  }

  function clampScale(s) { return Math.max(0.2, Math.min(2.8, isFinite(s) ? s : 1)); }

  function getTopoStageSize() {
    var el = document.getElementById("topologyViewport");
    if (!el) return { w: 1180, h: 560 };
    var r = el.getBoundingClientRect();
    return { w: Math.max(320, r.width || 1180), h: Math.max(260, r.height || 560) };
  }

  function applyTopoTransform() {
    var world = document.getElementById("topoWorld");
    if (world) world.setAttribute("transform", "translate(" + topoTf.x.toFixed(2) + "," + topoTf.y.toFixed(2) + ") scale(" + topoTf.scale.toFixed(4) + ")");
    var stage = document.getElementById("topologyViewport");
    if (stage) {
      var step = Math.max(14, Math.min(48, 24 * topoTf.scale));
      stage.style.backgroundSize = step.toFixed(1) + "px " + step.toFixed(1) + "px";
      stage.style.backgroundPosition = (topoTf.x % step).toFixed(1) + "px " + (topoTf.y % step).toFixed(1) + "px";
      stage.setAttribute("data-zoom", String(Math.round(topoTf.scale * 100)));
      stage.setAttribute("data-pan-x", String(Math.round(topoTf.x)));
      stage.setAttribute("data-pan-y", String(Math.round(topoTf.y)));
    }
    var zBtn = document.getElementById("btnTopoZoomReset");
    if (zBtn) zBtn.textContent = Math.round(topoTf.scale * 100) + "%";
    updateTopoMinimapRect();
  }

  function updateTopoMinimapRect() {
    var vpRect = document.getElementById("topoMmViewport");
    if (!vpRect) return;
    var sz = getTopoStageSize();
    var cW = topoLayoutCache.totalW, cH = topoLayoutCache.totalH;
    var ms = Math.min(TOPO_MM_W / cW, TOPO_MM_H / cH);
    var ox = (TOPO_MM_W - cW * ms) / 2;
    var oy = (TOPO_MM_H - cH * ms) / 2;
    var rawX = ox + (-topoTf.x / topoTf.scale) * ms;
    var rawY = oy + (-topoTf.y / topoTf.scale) * ms;
    var rawW = (sz.w / topoTf.scale) * ms;
    var rawH = (sz.h / topoTf.scale) * ms;
    var x1 = Math.max(0, Math.min(TOPO_MM_W - 10, rawX));
    var y1 = Math.max(0, Math.min(TOPO_MM_H - 10, rawY));
    var x2 = Math.max(x1 + 10, Math.min(TOPO_MM_W, rawX + rawW));
    var y2 = Math.max(y1 + 10, Math.min(TOPO_MM_H, rawY + rawH));
    vpRect.setAttribute("x", x1.toFixed(1));
    vpRect.setAttribute("y", y1.toFixed(1));
    vpRect.setAttribute("width", (x2 - x1).toFixed(1));
    vpRect.setAttribute("height", (y2 - y1).toFixed(1));
  }

  function topoZoomAt(nextScale, cx, cy) {
    var ns = clampScale(nextScale);
    if (Math.abs(ns - topoTf.scale) < 0.0001) return;
    var wx = (cx - topoTf.x) / topoTf.scale;
    var wy = (cy - topoTf.y) / topoTf.scale;
    topoTf = { scale: ns, x: cx - wx * ns, y: cy - wy * ns };
    applyTopoTransform();
  }

  function topoFitView() {
    var sz = getTopoStageSize();
    var cW = topoLayoutCache.totalW, cH = topoLayoutCache.totalH;
    var pad = 32;
    var s = clampScale(Math.min((sz.w - pad * 2) / cW, (sz.h - pad * 2) / cH, 1.05));
    topoTf = { scale: s, x: (sz.w - cW * s) / 2, y: Math.max(16, (sz.h - cH * s) / 2) };
    applyTopoTransform();
  }

  function topoFocusNode(targetPid, targetTk) {
    var sz = getTopoStageSize();
    var procs = topoLayoutCache.placedProcs || [];
    for (var i = 0; i < procs.length; i++) {
      var pp = procs[i];
      if (targetTk) {
        for (var j = 0; j < pp.threads.length; j++) {
          var pt = pp.threads[j];
          if (pt.data.th.key === targetTk) {
            var rx = Math.min(pp.x, pt.x) - 24, ry = pp.y - 12;
            var rw = Math.max(pp.x + pp.w, pt.x + pt.w) - Math.min(pp.x, pt.x) + 48;
            var rh = pt.bottomY - pp.y + 32;
            var sc = clampScale(Math.min(1.05, (sz.w * 0.72) / rw, (sz.h * 0.72) / rh));
            topoTf = { scale: Math.max(0.5, sc), x: sz.w / 2 - (rx + rw / 2) * Math.max(0.5, sc), y: sz.h / 2 - (ry + rh / 2) * Math.max(0.5, sc) };
            applyTopoTransform();
            return;
          }
        }
      }
      if (targetPid != null && pp.proc.pid === targetPid) {
        var sc2 = clampScale(Math.min(1.0, (sz.w * 0.78) / pp.boxW, (sz.h * 0.78) / pp.boxH));
        topoTf = { scale: Math.max(0.45, sc2), x: sz.w / 2 - (pp.boxX + pp.boxW / 2) * Math.max(0.45, sc2), y: sz.h / 2 - (pp.boxY + pp.boxH / 2) * Math.max(0.45, sc2) };
        applyTopoTransform();
        return;
      }
    }
    topoFitView();
  }

  function renderTopology(forceFit) {
    var wrap = document.getElementById("topologyWrap");
    var mmWrap = document.getElementById("topoMinimapWrap");
    var foot = document.getElementById("topologyFoot");
    var metaLbl = document.getElementById("topoMetaLabel");
    var procSel = document.getElementById("topoProcSelect");
    var hoverBox = document.getElementById("topoHover");
    if (!wrap || !SNAPSHOTS.length) return;
    var snap = SNAPSHOTS[currentIndex];
    var prevSnap = currentIndex > 0 ? SNAPSHOTS[currentIndex - 1] : null;

    var memByPid = {};
    if (MEMORY && MEMORY.processes) {
      MEMORY.processes.forEach(function(mp) { memByPid[mp.pid] = mp; });
    }

    var PROC_W = 264, PROC_H = 126, TH_W = 224, TH_H = 82, TH_GAP = 34;
    var ENC_PAD_X = 28, ENC_PAD_TOP = 24, ENC_PAD_BOT = 24, PROC_GAP = 64;
    var FR_W = 204, FR_H = 46, FR_GAP = 14, PAD_X = 48;
    var PROC_Y = 56, TH_Y = PROC_Y + PROC_H + 58, FR_Y0 = TH_Y + TH_H + 34;

    var allModels = [];
    var focusedProc = null, focusedTh = null;

    PROCESSES.forEach(function(proc, pIdx) {
      var pm = snap.p[String(proc.pid)] || [0, 0, 0, 0, 0, "S"];
      var mRow = memByPid[proc.pid] || null;
      var rss = pm[1] || 0;
      var pss = (pm[6] != null && pm[6] > 0) ? pm[6] : (mRow ? mRow.pssMb : rss);
      var allTh = THREADS.filter(function(tItem) { return tItem.pid === proc.pid; }).map(function(th) {
        var entry = snap.th[th.key];
        var st = entry ? entry[0] : 3;
        var fids = entry ? (entry[1] || []) : [];
        var decoded = fids.map(decodeFrame);
        var prevE = prevSnap ? prevSnap.th[th.key] : null;
        var prevMap = {};
        if (prevE && prevE[1]) prevE[1].forEach(function(id) { prevMap[id] = true; });
        var sameTop = !!(prevE && prevE[1] && prevE[1].length && fids.length && prevE[1][0] === fids[0] && prevE[0] === st);
        var isLoop = st === 3 || st === 4 || st === 5 || st === 2 || sameTop;
        var loopLbl = tLoop(st);
        var c2c = decoded.slice().reverse();
        var maxChain = st === 3 ? 1 : (topoCompact ? 2 : (showTopoLibs ? 6 : 4));
        var chosen;
        if (st === 3) chosen = c2c.slice(-1);
        else if (showTopoLibs) chosen = c2c.slice(-maxChain);
        else chosen = filterAppFocusedChain(c2c, false).frames.slice(-maxChain);
        var chain = chosen.map(function(fr) {
          return { fr: fr, changed: !!(prevSnap && !prevMap[fr.id]) };
        });
        var hiddenCnt = Math.max(0, decoded.length - chain.length);
        var primary = pickPrimaryUserFrame(decoded);
        var doing = describeDoing(st, decoded);
        var obj = {
          th: th, st: st, stLabel: tState(st), doing: doing,
          isLoop: isLoop, loopLbl: loopLbl,
          topFunc: primary ? primary.func + "()" : t("idleWait"),
          topLoc: primary ? primary.file.split("/").slice(-2).join("/") + ":" + primary.line : "",
          chain: chain, hiddenCnt: hiddenCnt
        };
        if (th.key === selectedThreadKey) { focusedProc = proc; focusedTh = obj; }
        return obj;
      });
      var hasCrit = allTh.some(function(x) { return x.st === 5 || x.st === 4 || x.st === 2; });
      var hasIo = allTh.some(function(x) { return x.st === 1; });
      var hasAct = allTh.some(function(x) { return x.st !== 3; });
      var sev = hasCrit ? "critical" : (hasIo ? "warning" : (hasAct ? "active" : "idle"));
      var accent = hasCrit ? "#f43f5e" : (hasIo ? "#f59e0b" : (hasAct ? "#10b981" : "#52525b"));
      var lead = allTh.find(function(x) { return x.st === 5 || x.st === 4 || x.st === 2; }) || allTh.find(function(x) { return x.st !== 3; }) || allTh[0];
      allModels.push({
        idx: pIdx, proc: proc, pm: pm, mRow: mRow, rss: rss, pss: pss,
        cpu: pm[0] || 0, fds: pm[3] || 0, tcps: pm[4] || 0, nTh: pm[2] || allTh.length,
        memDelta: mRow ? mRow.deltaMb : 0, memPatCode: mRow ? mRow.patternCode : "healthy",
        memPatLabel: tMemPattern(mRow ? mRow.patternCode : "healthy", mRow ? pickText(mRow, "patternLabel") : ""),
        summary: lead ? lead.doing : t("idleWait"), sev: sev, accent: accent, allTh: allTh
      });
    });

    if (procSel) {
      procSel.innerHTML = "<option value=''>" + esc(t("topoAllProcsJump")) + "</option>" + allModels.map(function(m) {
        var tag = m.proc.role === "Master" ? "M" : ("P" + m.idx);
        return "<option value='" + m.proc.pid + "'>" + tag + " · [" + esc(m.proc.role) + "] PID " + m.proc.pid + " (" + m.cpu.toFixed(0) + "% CPU · " + m.pss.toFixed(0) + "M)</option>";
      }).join("");
    }

    var visModels = allModels.filter(function(m) {
      if (topoFilterMode === "alerts") return m.sev === "critical" || m.sev === "warning";
      if (topoFilterMode === "active") return m.sev !== "idle";
      return true;
    });

    var cursorX = PAD_X, maxBottom = TH_Y + TH_H + 72, totalVisTh = 0;
    var placedProcs = [];

    visModels.forEach(function(m) {
      var visTh = showTopoIdle ? m.allTh : m.allTh.filter(function(x) { return x.st !== 3 || x.th.key === selectedThreadKey; });
      if (!visTh.length) visTh = m.allTh.slice(0, 1);
      totalVisTh += visTh.length;

      var thTotalW = visTh.length * TH_W + Math.max(0, visTh.length - 1) * TH_GAP;
      var innerW = Math.max(PROC_W, thTotalW);
      var boxW = innerW + ENC_PAD_X * 2;
      var boxX = cursorX;
      var px = boxX + (boxW - PROC_W) / 2;
      var pcx = px + PROC_W / 2;
      var tx = boxX + (boxW - thTotalW) / 2;
      var gMaxBot = TH_Y + TH_H + 14;
      var pThs = [];

      visTh.forEach(function(tobj) {
        var tcx = tx + TH_W / 2;
        var fy = FR_Y0;
        var frs = [];
        tobj.chain.forEach(function(step) {
          frs.push({ x: tcx - FR_W / 2, y: fy, w: FR_W, h: FR_H, step: step });
          fy += FR_H + FR_GAP;
        });
        var tBot = frs.length ? (frs[frs.length - 1].y + FR_H + (tobj.hiddenCnt > 0 ? 24 : 8)) : (TH_Y + TH_H + 10);
        gMaxBot = Math.max(gMaxBot, tBot);
        pThs.push({ x: tx, y: TH_Y, w: TH_W, h: TH_H, cx: tcx, data: tobj, frames: frs, bottomY: tBot });
        tx += TH_W + TH_GAP;
      });

      var boxY = PROC_Y - ENC_PAD_TOP;
      var boxH = gMaxBot - boxY + ENC_PAD_BOT;
      maxBottom = Math.max(maxBottom, boxY + boxH + 40);

      placedProcs.push({
        x: px, y: PROC_Y, w: PROC_W, h: PROC_H, cx: pcx,
        boxX: boxX, boxY: boxY, boxW: boxW, boxH: boxH,
        idx: m.idx, proc: m.proc, cpu: m.cpu, rss: m.rss, pss: m.pss,
        fds: m.fds, tcps: m.tcps, nTh: m.nTh, memDelta: m.memDelta,
        memPatCode: m.memPatCode, memPatLabel: m.memPatLabel,
        summary: m.summary, sev: m.sev, accent: m.accent, threads: pThs
      });
      cursorX += boxW + PROC_GAP;
    });

    if (metaLbl) {
      metaLbl.textContent = t("topoSnapMeta", { idx: currentIndex + 1, total: SNAPSHOTS.length, sec: fmtSec(snap.t) }) +
        " · " + t("topoVisibleCount", { procs: placedProcs.length, threads: totalVisTh });
    }

    var totalW = Math.max(980, placedProcs.length ? (cursorX - PROC_GAP + PAD_X) : 980);
    var totalH = Math.max(420, maxBottom);
    topoLayoutCache = { totalW: totalW, totalH: totalH, placedProcs: placedProcs };

    if (!placedProcs.length) {
      wrap.innerHTML = "<div class='empty-box' style='height:100%;display:flex;align-items:center;justify-content:center;'>" + esc(t("topoEmptyFiltered")) + "</div>";
      if (mmWrap) mmWrap.innerHTML = "";
      return;
    }

    var worldSvg = "";
    // 0. Process Swim-Group Enclosures
    placedProcs.forEach(function(pp) {
      var tag = pp.proc.role === "Master" ? "M" : ("P" + pp.idx);
      var fill = pp.sev === "critical" ? "rgba(244,63,94,0.028)" : "rgba(255,255,255,0.014)";
      var stroke = pp.sev === "critical" ? pp.accent : "#ffffff";
      var sop = pp.sev === "critical" ? 0.24 : 0.065;
      worldSvg += "<rect x='" + pp.boxX + "' y='" + pp.boxY + "' width='" + pp.boxW + "' height='" + pp.boxH + "' rx='18' fill='" + fill + "' stroke='" + stroke + "' stroke-opacity='" + sop + "' stroke-width='1'/>" +
        "<text x='" + (pp.boxX + 16) + "' y='" + (pp.boxY + 17) + "' fill='#52525b' font-size='10' font-weight='600' font-family='monospace'>" + tag + " · " + esc(pp.proc.role) + " · " + pp.threads.length + "T</text>";
    });

    // 1. Horizontal Concurrency Bus Connectors
    for (var pi = 0; pi < placedProcs.length - 1; pi++) {
      var a = placedProcs[pi], b = placedProcs[pi + 1];
      var x1 = a.x + a.w, x2 = b.x, cy = a.y + a.h / 2, mx = (x1 + x2) / 2;
      var clbl = a.proc.role === "Master" ? t("topoMasterConn") : t("topoWorkerConn");
      var bw = Math.max(76, clbl.length * 6.8 + 20);
      worldSvg += "<line x1='" + (x1 + 4) + "' y1='" + cy + "' x2='" + (x2 - 4) + "' y2='" + cy + "' stroke='rgba(255,255,255,0.2)' stroke-width='1.5'" + (a.proc.role === "Master" ? " stroke-dasharray='5 4'" : "") + "/>" +
        "<circle cx='" + (x1 + 2) + "' cy='" + cy + "' r='3' fill='#27272a' stroke='rgba(255,255,255,0.3)' stroke-width='1'/>" +
        "<circle cx='" + (x2 - 2) + "' cy='" + cy + "' r='3' fill='#27272a' stroke='rgba(255,255,255,0.3)' stroke-width='1'/>" +
        "<rect x='" + (mx - bw / 2) + "' y='" + (cy - 12) + "' width='" + bw + "' height='24' rx='6' fill='#111115' stroke='rgba(255,255,255,0.12)'/>" +
        "<text x='" + mx + "' y='" + (cy + 4) + "' text-anchor='middle' fill='#d4d4d8' font-size='10.5' font-weight='600'>" + esc(clbl) + "</text>";
    }

    // 2. Branching Edges & Self-loops & Vertical Call Chains
    placedProcs.forEach(function(pp) {
      pp.threads.forEach(function(pt) {
        var st = pt.data.st;
        var isSel = selectedThreadKey === pt.data.th.key;
        var col = topoStateStroke(st);
        var mk = (st === 5 || st === 4 || st === 2) ? "url(#aCrit)" : (st === 1 ? "url(#aWarn)" : (st === 0 ? "url(#aBiz)" : "url(#aMuted)"));
        var sy = pp.y + pp.h, ey = pt.y - 3, my = sy + (ey - sy) * 0.52;
        worldSvg += "<circle cx='" + pp.cx + "' cy='" + sy + "' r='3' fill='#18181b' stroke='" + col + "' stroke-width='1.1'/>" +
          "<path d='M" + pp.cx + " " + sy + " C" + pp.cx + " " + my + "," + pt.cx + " " + my + "," + pt.cx + " " + ey + "' fill='none' stroke='" + col + "' stroke-width='" + (isSel ? 2.2 : (st === 3 ? 1.15 : 1.7)) + "' stroke-opacity='" + (isSel ? 0.98 : (st === 3 ? 0.4 : 0.8)) + "' marker-end='" + mk + "'/>";
        if (pt.data.isLoop) {
          worldSvg += "<path d='M" + pt.x + " " + (pt.y + 22) + " C" + (pt.x - 22) + " " + (pt.y + 12) + "," + (pt.x - 22) + " " + (pt.y + 68) + "," + (pt.x - 2) + " " + (pt.y + 58) + "' fill='none' stroke='" + col + "' stroke-width='1.35'" + (st === 3 ? " stroke-dasharray='3 3' stroke-opacity='0.5'" : " stroke-opacity='0.88'") + " marker-end='" + mk + "'/>";
        }
        pt.frames.forEach(function(pf, idx) {
          var fy1 = idx === 0 ? pt.y + pt.h : pt.frames[idx - 1].y + pt.frames[idx - 1].h;
          var fy2 = pf.y - 3;
          var fc = topoCatColor(pf.step.fr.cat);
          var fmk = pf.step.fr.cat === 4 ? "url(#aCrit)" : ((pf.step.fr.cat === 2 || pf.step.fr.cat === 3) ? "url(#aWarn)" : (pf.step.fr.cat === 0 ? "url(#aBiz)" : "url(#aMuted)"));
          worldSvg += "<line x1='" + pt.cx + "' y1='" + fy1 + "' x2='" + pt.cx + "' y2='" + fy2 + "' stroke='" + fc + "' stroke-opacity='" + (isSel ? 0.9 : 0.62) + "' stroke-width='" + (isSel ? 1.7 : 1.35) + "' marker-end='" + fmk + "'/>";
        });
      });
    });

    // 3. Process Cards (Dual CPU + PSS Bars)
    placedProcs.forEach(function(pp) {
      var tag = pp.proc.role === "Master" ? "M" : ("P" + pp.idx);
      var cpuW = Math.min(100, Math.max(2, pp.cpu));
      var memRatio = pp.rss > 0 ? Math.min(100, Math.max(8, (pp.pss / pp.rss) * 100)) : 50;
      var firstKey = pp.threads[0] ? pp.threads[0].data.th.key : "";
      var hoverTitle = "[" + pp.proc.role + "] PID " + pp.proc.pid;
      var hoverSub = "CPU " + pp.cpu.toFixed(1) + "% · PSS " + pp.pss.toFixed(1) + " MB · RSS " + pp.rss.toFixed(1) + " MB";
      worldSvg += "<g class='topo-click' data-tk='" + esc(firstKey) + "' data-pid='" + pp.proc.pid + "' data-htitle='" + esc(hoverTitle) + "' data-hsub='" + esc(hoverSub) + "' data-hdet='" + esc(pp.summary + " — " + pp.proc.cmdline) + "' data-hcol='" + pp.accent + "' style='cursor:pointer'>" +
        "<rect x='" + pp.x + "' y='" + pp.y + "' width='" + pp.w + "' height='" + pp.h + "' rx='12' fill='url(#pCardBg)' stroke='" + pp.accent + "' stroke-opacity='0.5' stroke-width='1.2'/>" +
        "<rect x='" + (pp.x + 14) + "' y='" + pp.y + "' width='" + (pp.w - 28) + "' height='2.5' rx='1.25' fill='" + pp.accent + "'/>" +
        "<circle cx='" + (pp.x + 24) + "' cy='" + (pp.y + 25) + "' r='12' fill='#18181d' stroke='" + pp.accent + "' stroke-opacity='0.8' stroke-width='1.25'/>" +
        "<text x='" + (pp.x + 24) + "' y='" + (pp.y + 29) + "' text-anchor='middle' fill='#fafafa' font-size='10.5' font-weight='700' font-family='monospace'>" + tag + "</text>" +
        "<text x='" + (pp.x + 44) + "' y='" + (pp.y + 24) + "' fill='#fafafa' font-size='12.5' font-weight='600' font-family='monospace'>[" + esc(pp.proc.role) + "] PID " + esc(pp.proc.pid) + "</text>" +
        "<text x='" + (pp.x + 44) + "' y='" + (pp.y + 40) + "' fill='#a1a1aa' font-size='10.5'>" + esc(clipStr(pp.summary, lang === "en" ? 31 : 22)) + "</text>" +
        "<text x='" + (pp.x + 14) + "' y='" + (pp.y + 64) + "' fill='#71717a' font-size='10' font-family='monospace'>CPU</text>" +
        "<text x='" + (pp.x + 44) + "' y='" + (pp.y + 64) + "' fill='" + (pp.cpu >= 60 ? "#fb7185" : "#f4f4f5") + "' font-size='10.5' font-weight='600' font-family='monospace'>" + pp.cpu.toFixed(1) + "%</text>" +
        "<rect x='" + (pp.x + 92) + "' y='" + (pp.y + 57) + "' width='" + (pp.w - 106) + "' height='5.5' rx='2.75' fill='#23232a'/>" +
        "<rect x='" + (pp.x + 92) + "' y='" + (pp.y + 57) + "' width='" + (((pp.w - 106) * cpuW) / 100).toFixed(1) + "' height='5.5' rx='2.75' fill='" + (pp.cpu >= 60 ? "#f43f5e" : "#10b981") + "'/>" +
        "<text x='" + (pp.x + 14) + "' y='" + (pp.y + 84) + "' fill='#71717a' font-size='10' font-family='monospace'>PSS</text>" +
        "<text x='" + (pp.x + 44) + "' y='" + (pp.y + 84) + "' fill='#fafafa' font-size='10.5' font-weight='600' font-family='monospace'>" + pp.pss.toFixed(0) + "M</text>" +
        "<rect x='" + (pp.x + 92) + "' y='" + (pp.y + 77) + "' width='" + (pp.w - 106) + "' height='5.5' rx='2.75' fill='#23232a'/>" +
        "<rect x='" + (pp.x + 92) + "' y='" + (pp.y + 77) + "' width='" + (((pp.w - 106) * memRatio) / 100).toFixed(1) + "' height='5.5' rx='2.75' fill='" + (pp.memDelta >= 4 ? "#f43f5e" : "#38bdf8") + "'/>" +
        "<line x1='" + (pp.x + 14) + "' y1='" + (pp.y + 96) + "' x2='" + (pp.x + pp.w - 14) + "' y2='" + (pp.y + 96) + "' stroke='rgba(255,255,255,0.06)'/>" +
        "<text x='" + (pp.x + 14) + "' y='" + (pp.y + 113) + "' fill='#71717a' font-size='10' font-family='monospace'>" + esc(t("topoProcMetrics", { th: pp.nTh, fd: pp.fds, tcp: pp.tcps })) + "</text>" +
        (pp.memDelta >= 4 ? "<text x='" + (pp.x + pp.w - 14) + "' y='" + (pp.y + 113) + "' text-anchor='end' fill='#fb7185' font-size='10' font-weight='600' font-family='monospace'>+" + pp.memDelta.toFixed(0) + "M</text>" : "") +
        "</g>";
    });

    // 4. Thread Nodes & App-Prioritized Call-Stack Nodes
    placedProcs.forEach(function(pp) {
      pp.threads.forEach(function(pt) {
        var d = pt.data, st = d.st, col = topoStateStroke(st), tcol = topoStateText(st);
        var isSel = selectedThreadKey === d.th.key;
        worldSvg += "<g class='topo-click' data-tk='" + esc(d.th.key) + "' data-pid='" + pp.proc.pid + "' data-htitle='" + esc(d.th.name + " (TID " + d.th.tid + ")") + "' data-hsub='" + esc(d.stLabel + " · " + d.topFunc + " · " + d.topLoc) + "' data-hdet='" + esc(d.doing) + "' data-hcol='" + col + "' style='cursor:pointer'>" +
          "<rect x='" + pt.x + "' y='" + pt.y + "' width='" + pt.w + "' height='" + pt.h + "' rx='10' fill='" + (isSel ? "#1a1a21" : "url(#tCardBg)") + "' stroke='" + (isSel ? "#fafafa" : col) + "' stroke-opacity='" + (isSel ? 0.85 : (st === 3 ? 0.35 : 0.72)) + "' stroke-width='" + (isSel ? 1.75 : 1.1) + "'/>" +
          "<circle cx='" + (pt.x + 14) + "' cy='" + (pt.y + 21) + "' r='4' fill='" + col + "'/>" +
          "<text x='" + (pt.x + 24) + "' y='" + (pt.y + 25) + "' fill='" + (st === 3 ? "#a1a1aa" : "#fafafa") + "' font-size='11.5' font-weight='600' font-family='monospace'>" + esc(clipStr(d.th.name, 16)) + "</text>" +
          "<text x='" + (pt.x + pt.w - 11) + "' y='" + (pt.y + 25) + "' text-anchor='end' fill='" + tcol + "' font-size='10' font-weight='600'>" + esc(clipStr(d.stLabel, lang === "en" ? 16 : 10)) + "</text>" +
          "<text x='" + (pt.x + 12) + "' y='" + (pt.y + 47) + "' fill='" + (st === 3 ? "#71717a" : "#e4e4e7") + "' font-size='10.5'>" + esc(clipStr(d.doing, lang === "en" ? 30 : 21)) + "</text>" +
          "<text x='" + (pt.x + 12) + "' y='" + (pt.y + 67) + "' fill='#71717a' font-size='10' font-family='monospace'>" + esc(clipStr(d.topFunc + (d.isLoop ? " · " + d.loopLbl : ""), lang === "en" ? 32 : 25)) + "</text>" +
          "</g>";

        pt.frames.forEach(function(pf, idx) {
          var fr = pf.step.fr, fc = topoCatColor(fr.cat);
          var isLeaf = idx === pt.frames.length - 1 && st !== 3;
          var sf = fr.file.split("/").slice(-1)[0] || fr.file;
          var bg = fr.cat === 4 ? "rgba(244,63,94,0.13)" : (fr.cat === 0 ? "rgba(16,185,129,0.10)" : ((fr.cat === 2 || fr.cat === 3) ? "rgba(245,158,11,0.10)" : "#0e0e13"));
          var fTag = fr.subTag ? tSubTag(fr.subTag) : (isLeaf ? t("topoLeafTag") : "");
          worldSvg += "<g class='topo-click' data-tk='" + esc(d.th.key) + "' data-pid='" + pp.proc.pid + "' data-htitle='" + esc(fr.func + "()") + "' data-hsub='" + esc(fr.file + ":" + fr.line) + "' data-hdet='" + esc(fTag || t("topoLeafTag")) + "' data-hcol='" + fc + "' style='cursor:pointer'>" +
            "<rect x='" + pf.x + "' y='" + pf.y + "' width='" + pf.w + "' height='" + pf.h + "' rx='8' fill='" + bg + "' stroke='" + (pf.step.changed ? "#fafafa" : fc) + "' stroke-opacity='" + (pf.step.changed ? 0.72 : (isLeaf ? 0.85 : 0.35)) + "' stroke-width='" + (pf.step.changed || isLeaf ? 1.35 : 1) + "'/>" +
            "<circle cx='" + (pf.x + 11) + "' cy='" + (pf.y + 15) + "' r='2.8' fill='" + fc + "'/>" +
            "<text x='" + (pf.x + 20) + "' y='" + (pf.y + 18.5) + "' fill='#f4f4f5' font-size='11' font-weight='" + (fr.cat === 0 || isLeaf ? 600 : 500) + "' font-family='monospace'>" + esc(clipStr(fr.func + "()", 23)) + "</text>" +
            "<text x='" + (pf.x + 11) + "' y='" + (pf.y + 36) + "' fill='#71717a' font-size='9.5' font-family='monospace'>" + esc(clipStr(sf + ":" + fr.line, 19)) + "</text>" +
            "<text x='" + (pf.x + pf.w - 9) + "' y='" + (pf.y + 36) + "' text-anchor='end' fill='" + fc + "' font-size='9.5' font-weight='500'>" + esc(clipStr(fTag, lang === "en" ? 14 : 10)) + "</text>" +
            "</g>";
        });

        if (d.hiddenCnt > 0 && pt.frames.length) {
          var lastF = pt.frames[pt.frames.length - 1];
          var capTxt = showTopoLibs ? t("topoMoreFrames", { n: d.hiddenCnt }) : t("topoHiddenLibFrames", { n: d.hiddenCnt });
          worldSvg += "<text x='" + pt.cx + "' y='" + (lastF.y + lastF.h + 15) + "' text-anchor='middle' fill='#71717a' font-size='9.5' font-family='monospace'>" + esc(capTxt) + "</text>";
        }
      });
    });

    var svg = "<svg width='100%' height='100%' style='display:block;' role='img' aria-label='" + esc(t("topoAria")) + "'>" +
      "<defs>" +
      "<linearGradient id='pCardBg' x1='0' y1='0' x2='0' y2='1'><stop offset='0%' stop-color='#16161b'/><stop offset='100%' stop-color='#101014'/></linearGradient>" +
      "<linearGradient id='tCardBg' x1='0' y1='0' x2='0' y2='1'><stop offset='0%' stop-color='#141419'/><stop offset='100%' stop-color='#0e0e12'/></linearGradient>" +
      "<marker id='aMuted' viewBox='0 0 10 10' refX='8' refY='5' markerWidth='6' markerHeight='6' orient='auto-start-reverse'><path d='M0 1.5 L8.5 5 L0 8.5z' fill='#52525b'/></marker>" +
      "<marker id='aBiz' viewBox='0 0 10 10' refX='8' refY='5' markerWidth='6' markerHeight='6' orient='auto-start-reverse'><path d='M0 1.5 L8.5 5 L0 8.5z' fill='#10b981'/></marker>" +
      "<marker id='aWarn' viewBox='0 0 10 10' refX='8' refY='5' markerWidth='6' markerHeight='6' orient='auto-start-reverse'><path d='M0 1.5 L8.5 5 L0 8.5z' fill='#f59e0b'/></marker>" +
      "<marker id='aCrit' viewBox='0 0 10 10' refX='8' refY='5' markerWidth='6' markerHeight='6' orient='auto-start-reverse'><path d='M0 1.5 L8.5 5 L0 8.5z' fill='#f43f5e'/></marker>" +
      "</defs><g id='topoWorld'>" + worldSvg + "</g></svg>";
    wrap.innerHTML = svg;

    // Render Interactive Radar Minimap
    if (mmWrap) {
      var ms = Math.min(TOPO_MM_W / totalW, TOPO_MM_H / totalH);
      var ox = (TOPO_MM_W - totalW * ms) / 2, oy = (TOPO_MM_H - totalH * ms) / 2;
      var mmItems = "";
      placedProcs.forEach(function(pp) {
        mmItems += "<rect x='" + pp.boxX + "' y='" + pp.boxY + "' width='" + pp.boxW + "' height='" + pp.boxH + "' rx='14' fill='rgba(255,255,255,0.04)' stroke='rgba(255,255,255,0.12)' stroke-width='" + (1 / ms).toFixed(2) + "'/>" +
          "<rect x='" + pp.x + "' y='" + pp.y + "' width='" + pp.w + "' height='" + pp.h + "' rx='10' fill='" + pp.accent + "' fill-opacity='0.78'/>";
        pp.threads.forEach(function(pt) {
          mmItems += "<rect x='" + pt.x + "' y='" + pt.y + "' width='" + pt.w + "' height='" + pt.h + "' rx='8' fill='" + topoStateStroke(pt.data.st) + "' fill-opacity='" + (pt.data.st === 3 ? 0.35 : 0.85) + "'/>";
          pt.frames.forEach(function(pf) {
            mmItems += "<rect x='" + pf.x + "' y='" + pf.y + "' width='" + pf.w + "' height='" + pf.h + "' rx='6' fill='" + topoCatColor(pf.step.fr.cat) + "' fill-opacity='0.5'/>";
          });
        });
      });
      mmWrap.innerHTML = "<svg id='topoMinimapSvg' width='" + TOPO_MM_W + "' height='" + TOPO_MM_H + "' style='display:block;border-radius:4px;cursor:crosshair;' role='img' aria-label='" + esc(t("topoMinimapAria")) + "'>" +
        "<rect width='" + TOPO_MM_W + "' height='" + TOPO_MM_H + "' fill='#07070a' rx='4'/>" +
        "<g transform='translate(" + ox.toFixed(2) + "," + oy.toFixed(2) + ") scale(" + ms.toFixed(4) + ")'>" + mmItems + "</g>" +
        "<rect id='topoMmViewport' x='0' y='0' width='40' height='30' rx='3' fill='rgba(250,250,250,0.09)' stroke='#fafafa' stroke-opacity='0.85' stroke-width='1.25'/>" +
        "</svg>";
      var mmSvg = document.getElementById("topoMinimapSvg");
      if (mmSvg) {
        var panFromMm = function(ev) {
          var r = mmSvg.getBoundingClientRect();
          var wx = (ev.clientX - r.left - ox) / ms;
          var wy = (ev.clientY - r.top - oy) / ms;
          var sz = getTopoStageSize();
          topoTf = { scale: topoTf.scale, x: sz.w / 2 - wx * topoTf.scale, y: sz.h / 2 - wy * topoTf.scale };
          applyTopoTransform();
        };
        mmSvg.addEventListener("pointerdown", function(ev) { ev.stopPropagation(); topoMmDragging = true; mmSvg.setPointerCapture(ev.pointerId); panFromMm(ev); });
        mmSvg.addEventListener("pointermove", function(ev) { if (!topoMmDragging) return; ev.stopPropagation(); panFromMm(ev); });
        mmSvg.addEventListener("pointerup", function(ev) { topoMmDragging = false; if (mmSvg.hasPointerCapture(ev.pointerId)) mmSvg.releasePointerCapture(ev.pointerId); });
      }
    }

    wrap.querySelectorAll(".topo-click").forEach(function(g) {
      g.addEventListener("click", function(ev) {
        if (topoPanState.moved) return;
        ev.stopPropagation();
        var tk = g.getAttribute("data-tk");
        if (tk) { selectedThreadKey = tk; drawSwimlane(); renderTopology(false); renderTree(); }
      });
      g.addEventListener("dblclick", function(ev) {
        ev.stopPropagation();
        var pid = parseInt(g.getAttribute("data-pid"), 10);
        var tk = g.getAttribute("data-tk");
        if (tk) { selectedThreadKey = tk; drawSwimlane(); renderTopology(false); renderTree(); }
        topoFocusNode(isNaN(pid) ? null : pid, tk || null);
      });
      g.addEventListener("mouseenter", function() {
        if (!hoverBox) return;
        hoverBox.style.display = "block";
        hoverBox.innerHTML =
          "<div class='mono' style='display:flex;align-items:center;gap:7px;font-size:12px;font-weight:600;color:#fafafa;'>" +
          "<span style='width:8px;height:8px;border-radius:999px;background:" + esc(g.getAttribute("data-hcol")) + ";display:inline-block;flex-shrink:0;'></span>" +
          "<span>" + esc(g.getAttribute("data-htitle")) + "</span></div>" +
          "<div class='mono' style='margin-top:4px;font-size:11px;color:#a1a1aa;word-break:break-all;'>" + esc(g.getAttribute("data-hsub")) + "</div>" +
          "<div style='margin-top:4px;font-size:11.5px;color:#d4d4d8;line-height:1.45;'>" + esc(g.getAttribute("data-hdet")) + "</div>";
      });
      g.addEventListener("mouseleave", function() { if (hoverBox) hoverBox.style.display = "none"; });
    });

    if (forceFit || !topoHasFitted) {
      topoHasFitted = true;
      topoFitView();
    } else {
      applyTopoTransform();
    }

    var fpObj = placedProcs.find(function(pp) { return focusedProc && pp.proc.pid === focusedProc.pid; }) || placedProcs[0];
    if (foot && fpObj) {
      var patCol = fpObj.memPatCode === "accumulation" ? "#fb7185" : (fpObj.memPatCode === "duplicate_definition" ? "#fbbf24" : "#34d399");
      foot.innerHTML =
        "<div style='display:flex;flex-wrap:wrap;gap:10px;align-items:center;'>" +
        "<span style='color:#71717a;'>" + esc(t("topoFocusedNode")) + "</span>" +
        "<strong class='mono' style='color:#f4f4f5;'>[" + esc(fpObj.proc.role) + "] PID " + esc(fpObj.proc.pid) + (focusedTh ? " → " + esc(focusedTh.th.name) : "") + "</strong>" +
        "<span style='color:#3f3f46;'>·</span>" +
        "<span style='color:#d4d4d8;'>" + esc(focusedTh ? focusedTh.doing : fpObj.summary) + "</span></div>" +
        "<div class='mono' style='display:flex;flex-wrap:wrap;gap:14px;align-items:center;color:#a1a1aa;'>" +
        "<span>CPU <strong style='color:#fafafa;'>" + fpObj.cpu.toFixed(1) + "%</strong></span>" +
        "<span>" + esc(t("topoRealPss")) + " <strong style='color:#34d399;'>" + fpObj.pss.toFixed(1) + " MB</strong></span>" +
        "<span>" + esc(t("topoApparentRss")) + " <strong style='color:#e4e4e7;'>" + fpObj.rss.toFixed(1) + " MB</strong></span>" +
        "<span>" + esc(t("topoMemPattern")) + " <strong style='color:" + patCol + ";'>" + esc(fpObj.memPatLabel) + "</strong></span>" +
        "<button class='jump-btn' id='btnTopoMem'>" + esc(t("topoViewMem")) + " ↗</button></div>";
      var btm = document.getElementById("btnTopoMem");
      if (btm) btm.addEventListener("click", function() { if (topoFullscreen) toggleTopoFullscreen(false); switchTab("memory"); });
    }
  }

  function toggleTopoFullscreen(nextVal) {
    topoFullscreen = nextVal != null ? !!nextVal : !topoFullscreen;
    var card = document.getElementById("topologyCard");
    if (card) card.classList.toggle("fullscreen", topoFullscreen);
    applyStaticI18n();
    requestAnimationFrame(function() { topoFitView(); });
  }

  function stopPlayback() {
    playing = false;
    if (timer) { clearInterval(timer); timer = null; }
    document.getElementById("btnPlay").textContent = t("btnPlay");
  }
  function startPlayback() {
    if (!SNAPSHOTS.length) return;
    stopPlayback();
    playing = true;
    document.getElementById("btnPlay").textContent = t("btnPause");
    var baseMs = Math.max(120, META.sampleIntervalMs || 500);
    timer = setInterval(function() {
      if (currentIndex + 1 < SNAPSHOTS.length) currentIndex++;
      else if (loop) currentIndex = 0;
      else { stopPlayback(); return; }
      drawSwimlane(); renderTopology(); renderTree();
    }, Math.max(60, Math.round(baseMs / speed)));
  }
  function setIndex(idx) {
    if (!SNAPSHOTS.length) return;
    currentIndex = Math.max(0, Math.min(SNAPSHOTS.length - 1, idx));
    drawSwimlane(); renderTopology(); renderTree();
  }

  var scrubber = document.getElementById("scrubber");
  scrubber.max = String(Math.max(0, SNAPSHOTS.length - 1));
  scrubber.addEventListener("input", function() { setIndex(parseInt(scrubber.value, 10) || 0); });
  document.getElementById("btnPlay").addEventListener("click", function() { if (playing) stopPlayback(); else startPlayback(); });
  document.getElementById("btnPrev").addEventListener("click", function() { stopPlayback(); setIndex(currentIndex - 1); });
  document.getElementById("btnNext").addEventListener("click", function() { stopPlayback(); setIndex(currentIndex + 1); });
  document.getElementById("btnLoop").addEventListener("click", function(e) {
    loop = !loop;
    e.currentTarget.textContent = loop ? t("loopOn") : t("loopOff");
    e.currentTarget.classList.toggle("active", loop);
    e.currentTarget.setAttribute("aria-pressed", String(loop));
  });
  document.querySelectorAll(".speed-btn").forEach(function(btn) {
    btn.addEventListener("click", function() {
      speed = parseFloat(btn.getAttribute("data-speed")) || 1;
      document.querySelectorAll(".speed-btn").forEach(function(b) { b.classList.remove("active"); });
      btn.classList.add("active");
      if (playing) startPlayback();
    });
  });
  document.getElementById("searchInput").addEventListener("input", function(e) { searchQuery = e.target.value || ""; renderTree(); });
  document.getElementById("chkActiveOnly").addEventListener("change", function(e) { activeOnly = !!e.target.checked; renderTree(); });
  document.getElementById("chkBusinessOnly").addEventListener("change", function(e) { businessOnly = !!e.target.checked; renderTree(); });

  function memPatternColor(code) {
    if (code === "accumulation") return "#f43f5e";
    if (code === "duplicate_definition") return "#f59e0b";
    if (code === "transient_spike") return "#60a5fa";
    if (code === "native_extension") return "#a78bfa";
    if (code === "baseline_heap" || code === "healthy" || code === "baseline_master") return "#10b981";
    return "#71717a";
  }

  function renderMemoryView() {
    var root = document.getElementById("viewMemory");
    if (!MEMORY || !MEMORY.summary) {
      root.innerHTML = "<div class='card empty-box'>" + esc(t("memUnavailable")) + "</div>";
      return;
    }
    var s = MEMORY.summary;
    var tl = MEMORY.timeline || [];
    var cats = MEMORY.categories || [];
    var procs = MEMORY.processes || [];
    var allCons = MEMORY.consumers || [];
    var filteredCons = allCons.filter(function(c) {
      if (memoryFilter === "all") return true;
      if (memoryFilter === "other") {
        return c.patternCode !== "accumulation" && c.patternCode !== "duplicate_definition" && c.patternCode !== "transient_spike";
      }
      return c.patternCode === memoryFilter;
    });

    var vCol = (s.dominantPattern === "accumulation" || s.dominantPattern === "accumulation_and_duplicate")
      ? "#fb7185" : (s.dominantPattern === "duplicate_definition" ? "#fbbf24" : "#34d399");

    var chartHtml = "<div class='empty-box'>" + esc(t("memTrendInsufficient")) + "</div>";
    if (tl.length > 1) {
      var W = 680, H = 220, pL = 50, pR = 16, pT = 16, pB = 28;
      var pw = W - pL - pR, ph = H - pT - pB;
      var maxV = 20, minV = 999999;
      tl.forEach(function(pt) {
        maxV = Math.max(maxV, pt.rssMb, pt.pssMb, pt.ussMb);
        minV = Math.min(minV, pt.rssMb, pt.pssMb, pt.ussMb);
      });
      maxV = Math.ceil((maxV * 1.12) / 10) * 10;
      minV = Math.max(0, Math.floor((minV * 0.85) / 10) * 10);
      var span = Math.max(10, maxV - minV);
      var xf = function(i) { return pL + (i / (tl.length - 1)) * pw; };
      var yf = function(v) { return pT + ph - ((v - minV) / span) * ph; };
      var pathOf = function(fn) {
        return tl.map(function(pt, i) { return (i === 0 ? "M" : "L") + xf(i).toFixed(1) + "," + yf(fn(pt)).toFixed(1); }).join(" ");
      };
      var pssD = pathOf(function(p) { return p.pssMb; });
      var ussD = pathOf(function(p) { return p.ussMb; });
      var rssD = pathOf(function(p) { return p.rssMb; });
      var areaD = pssD + " L" + xf(tl.length - 1).toFixed(1) + "," + (pT + ph).toFixed(1) + " L" + pL + "," + (pT + ph).toFixed(1) + " Z";
      var gridSvg = [0, 0.25, 0.5, 0.75, 1].map(function(fr) {
        var v = minV + span * fr, y = yf(v);
        return "<line x1='" + pL + "' y1='" + y.toFixed(1) + "' x2='" + (W - pR) + "' y2='" + y.toFixed(1) + "' stroke='rgba(255,255,255,0.05)' />" +
          "<text x='" + (pL - 7) + "' y='" + (y + 3.5).toFixed(1) + "' text-anchor='end' fill='#71717a' font-size='10.5' font-family='monospace'>" + Math.round(v) + "M</text>";
      }).join("");
      var xTicks = [0, 0.25, 0.5, 0.75, 1].map(function(fr) {
        var idx = Math.min(tl.length - 1, Math.round(fr * (tl.length - 1)));
        var anc = fr === 0 ? "start" : (fr === 1 ? "end" : "middle");
        return "<text x='" + xf(idx).toFixed(1) + "' y='" + (H - 7) + "' text-anchor='" + anc + "' fill='#71717a' font-size='10.5' font-family='monospace'>" + (tl[idx].t / 1000).toFixed(0) + "s</text>";
      }).join("");
      chartHtml =
        "<svg viewBox='0 0 " + W + " " + H + "' style='width:100%;height:auto;display:block;'>" +
        "<defs><linearGradient id='mPssGrad' x1='0' y1='0' x2='0' y2='1'><stop offset='0%' stop-color='#10b981' stop-opacity='0.22'/><stop offset='100%' stop-color='#10b981' stop-opacity='0.01'/></linearGradient></defs>" +
        gridSvg + xTicks +
        "<path d='" + areaD + "' fill='url(#mPssGrad)' />" +
        "<path d='" + rssD + "' fill='none' stroke='#71717a' stroke-width='1.3' stroke-dasharray='4 4' />" +
        "<path d='" + pssD + "' fill='none' stroke='#10b981' stroke-width='2' />" +
        "<path d='" + ussD + "' fill='none' stroke='#f43f5e' stroke-width='1.6' stroke-opacity='0.9' />" +
        "</svg>";
    }

    var stackBarHtml = "<div class='stack-bar'>" + cats.map(function(c) {
      var cName = pickText(c, "name");
      return "<div style='width:" + Math.max(2, c.pct) + "%;background:" + esc(c.color) + ";height:100%;' title='" + esc(cName + ": " + c.sizeMb + " MB") + "'></div>";
    }).join("") + "</div>";

    var catRowsHtml = cats.map(function(c) {
      var cName = pickText(c, "name");
      var cDesc = pickText(c, "description");
      return "<div class='mem-cat-row'>" +
        "<div class='mem-cat-top'><span><span class='swatch' style='background:" + esc(c.color) + ";margin-right:8px;vertical-align:middle;'></span><strong style='color:#e4e4e7;font-weight:500;'>" + esc(cName) + "</strong></span>" +
        "<span class='mono' style='white-space:nowrap;'><strong style='color:#fafafa;'>" + c.sizeMb.toFixed(1) + " MB</strong> <span style='color:#71717a;margin-left:6px;'>" + c.pct.toFixed(1) + "%</span></span></div>" +
        "<div class='mem-cat-desc'>" + esc(cDesc) + "</div></div>";
    }).join("");

    var consHtml = filteredCons.map(function(c) {
      var col = memPatternColor(c.patternCode);
      var bw = Math.max(4, Math.min(100, c.pct || 0));
      var cName = pickText(c, "name");
      var cLoc = pickText(c, "location");
      var cOwn = pickText(c, "owner");
      var cPat = pickText(c, "patternLabel") || tMemPattern(c.patternCode, c.patternLabel);
      var cEv = pickText(c, "evidence");
      var cSug = pickText(c, "suggestion");
      return "<div class='consumer-row'>" +
        "<div class='consumer-main'>" +
        "<div style='display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-bottom:5px;'>" +
        "<span style='color:" + col + ";font-size:12px;font-weight:600;'>" + esc(cPat) + "</span><span style='color:#3f3f46;'>·</span>" +
        "<strong style='color:#f4f4f5;font-size:13.5px;'>" + esc(cName) + "</strong></div>" +
        "<div class='mono' style='font-size:11.5px;color:#a1a1aa;margin-bottom:6px;'>" + esc(cLoc) + " <span style='color:#3f3f46;'>·</span> <span style='color:#71717a;'>" + esc(t("memOwnerPrefix") + cOwn) + "</span></div>" +
        "<div style='font-size:12px;color:#a1a1aa;line-height:1.55;margin-bottom:5px;'>" + esc(cEv) + "</div>" +
        "<div style='font-size:12px;color:#d4d4d8;'><span style='color:#71717a;'>" + esc(t("memAdvicePrefix")) + "</span>" + esc(cSug) + "</div>" +
        "</div>" +
        "<div class='consumer-side'>" +
        "<div class='mono' style='font-size:16px;font-weight:600;color:#fafafa;'>" + c.sizeMb.toFixed(1) + " MB</div>" +
        "<div class='mono' style='font-size:11px;color:#71717a;margin:2px 0 8px;'>" + esc(t("memShareLabel", { pct: c.pct.toFixed(1) })) + (c.deltaMb > 0 ? " <span style='color:#fb7185;font-weight:600;'>(+" + c.deltaMb.toFixed(1) + " MB)</span>" : "") + "</div>" +
        "<div class='meter'><div class='meter-fill' style='width:" + bw + "%;background:" + col + ";'></div></div>" +
        "</div></div>";
    }).join("") || "<div class='empty-box'>" + esc(t("memNoMatchCons")) + "</div>";

    var procRowsHtml = procs.map(function(p) {
      var col = memPatternColor(p.patternCode);
      var pPat = pickText(p, "patternLabel") || tMemPattern(p.patternCode, p.patternLabel);
      return "<tr>" +
        "<td class='mono'><strong style='color:#f4f4f5;'>[" + esc(p.role) + "] PID " + esc(p.pid) + "</strong><div style='color:#71717a;font-size:11px;max-width:300px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;'>" + esc(p.cmdline) + "</div></td>" +
        "<td class='num mono' style='color:#a1a1aa;'>" + p.rssMb.toFixed(1) + " MB</td>" +
        "<td class='num mono'><strong style='color:#fafafa;'>" + p.pssMb.toFixed(1) + " MB</strong></td>" +
        "<td class='num mono' style='color:#d4d4d8;'>" + p.ussMb.toFixed(1) + " MB</td>" +
        "<td class='num mono' style='color:#a1a1aa;'>" + p.sharedMb.toFixed(1) + " MB</td>" +
        "<td class='num mono' style='color:" + (p.role === "Worker" && p.cowRatioPct < 28 ? "#fbbf24" : "#d4d4d8") + ";'>" + p.cowRatioPct.toFixed(1) + "%</td>" +
        "<td class='num mono' style='color:" + (p.deltaMb >= 4 ? "#fb7185" : "#a1a1aa") + ";font-weight:600;'>" + (p.deltaMb >= 0 ? "+" : "") + p.deltaMb.toFixed(1) + " MB</td>" +
        "<td class='num' style='color:" + col + ";font-weight:500;'>" + esc(pPat) + "</td>" +
        "</tr>";
    }).join("");

    var filterDefs = [
      ["all", t("memFilterAll")],
      ["accumulation", t("memFilterAccum")],
      ["duplicate_definition", t("memFilterDup")],
      ["transient_spike", t("memFilterSpike")],
      ["other", t("memFilterOther")]
    ];
    var filterHtml = "<div class='filter-pills'>" + filterDefs.map(function(fd) {
      return "<button class='filter-pill" + (memoryFilter === fd[0] ? " active" : "") + "' data-mfilter='" + fd[0] + "'>" + esc(fd[1]) + "</button>";
    }).join("") + "</div>";

    var dur = Math.round(META.durationSec || 60);

    root.innerHTML =
      "<div class='card' style='padding:22px 24px;'>" +
      "<div class='hero-top'>" +
      "<div style='max-width:640px;'>" +
      "<div class='hero-meta'><span style='color:" + vCol + ";font-weight:600;'>" + esc(t("memVerdictBadge")) + "</span><span class='sep'>·</span><span>" + esc(pickText(s, "dataSource")) + "</span></div>" +
      "<h2 style='margin:0 0 6px;font-size:19px;font-weight:600;color:#fafafa;'>" + esc(pickText(s, "verdictHeadline")) + "</h2>" +
      "<p class='hero-summary'>" + esc(pickText(s, "verdictDetail")) + "</p></div>" +
      "<div class='kpi-strip' style='grid-template-columns:repeat(5, minmax(86px, auto));'>" +
      "<div class='kpi-cell'><div class='kpi-label'>" + esc(t("memKpiPss")) + "</div><div class='kpi-val mono'>" + s.realPssMb.toFixed(1) + " MB</div><div class='kpi-sub level-healthy'>" + esc(t("memKpiPssSub")) + "</div></div>" +
      "<div class='kpi-cell'><div class='kpi-label'>" + esc(t("memKpiRss")) + "</div><div class='kpi-val mono' style='color:#d4d4d8;'>" + s.totalRssMb.toFixed(1) + " MB</div><div class='kpi-sub mono'>" + esc(t("memKpiRssSub", { pct: s.rssInflationPct.toFixed(1) })) + "</div></div>" +
      "<div class='kpi-cell'><div class='kpi-label'>" + esc(t("memKpiUss")) + "</div><div class='kpi-val mono'>" + s.totalUssMb.toFixed(1) + " MB</div><div class='kpi-sub mono'>" + esc(t("memKpiUssSub", { mb: s.sharedCowSavedMb.toFixed(1) })) + "</div></div>" +
      "<div class='kpi-cell'><div class='kpi-label'>" + esc(t("memKpiDelta", { sec: dur })) + "</div><div class='kpi-val mono " + (s.windowDeltaMb >= 4 ? "level-critical" : "level-healthy") + "'>" + (s.windowDeltaMb >= 0 ? "+" : "") + s.windowDeltaMb.toFixed(1) + " MB</div><div class='kpi-sub mono'>" + (s.growthRateMbPerMin >= 0 ? "+" : "") + s.growthRateMbPerMin.toFixed(1) + " MB/min</div></div>" +
      "<div class='kpi-cell'><div class='kpi-label'>" + esc(t("memKpiDup")) + "</div><div class='kpi-val mono " + (s.duplicateWasteMb >= 20 ? "level-warning" : "") + "'>" + s.duplicateWasteMb.toFixed(1) + " MB</div><div class='kpi-sub mono'>" + esc(t("memKpiCowRate", { pct: s.cowEfficiencyPct.toFixed(1) })) + "</div></div>" +
      "</div></div></div>" +

      "<div class='mem-grid'>" +
      "<div class='card'><div class='panel-header'><div><span class='panel-title'>" + esc(t("memTrendTitle", { sec: dur })) + "</span></div>" +
      "<div class='legend'><span class='legend-item'><span class='swatch' style='background:#10b981'></span>" + esc(t("memTrendPss")) + "</span><span class='legend-item'><span class='swatch' style='background:#f43f5e'></span>" + esc(t("memTrendUss")) + "</span><span class='legend-item'><span class='swatch' style='background:#71717a'></span>" + esc(t("memTrendRss")) + "</span></div></div>" +
      "<div style='padding:16px;background:#0a0a0d;'>" + chartHtml + "</div></div>" +
      "<div class='card'><div class='panel-header'><div><span class='panel-title'>" + esc(t("memCompTitle")) + "</span></div></div>" +
      "<div style='padding:18px 20px;'>" + stackBarHtml + catRowsHtml + "</div></div>" +
      "</div>" +

      "<div class='card'><div class='panel-header'><div><span class='panel-title'>" + esc(t("memConsTitle")) + "</span></div>" + filterHtml + "</div>" +
      "<div>" + consHtml + "</div></div>" +

      "<div class='card'><div class='panel-header'><div><span class='panel-title'>" + esc(t("memMatrixTitle")) + "</span><span class='panel-sub'>" + esc(t("memMatrixSub")) + "</span></div></div>" +
      "<div style='overflow-x:auto;'><table><thead><tr><th>" + esc(t("colProcRole")) + "</th><th class='num'>" + esc(t("colApparentRss")) + "</th><th class='num'>" + esc(t("colTruePss")) + "</th><th class='num'>" + esc(t("colPrivateUss")) + "</th><th class='num'>" + esc(t("colSharedPages")) + "</th><th class='num'>" + esc(t("colCowRatio")) + "</th><th class='num'>" + esc(t("colWindowDelta")) + "</th><th class='num'>" + esc(t("colMemPattern")) + "</th></tr></thead><tbody>" +
      procRowsHtml + "</tbody></table></div></div>";

    root.querySelectorAll("[data-mfilter]").forEach(function(btn) {
      btn.addEventListener("click", function() {
        memoryFilter = btn.getAttribute("data-mfilter") || "all";
        renderMemoryView();
      });
    });
  }

  function switchTab(name) {
    activeTab = name;
    var map = { replay: ["tabReplay", "viewReplay"], memory: ["tabMemory", "viewMemory"], flame: ["tabFlame", "viewFlame"] };
    Object.keys(map).forEach(function(k) {
      var active = k === name;
      var tabEl = document.getElementById(map[k][0]);
      var viewEl = document.getElementById(map[k][1]);
      if (tabEl) { tabEl.classList.toggle("active", active); tabEl.setAttribute("aria-selected", String(active)); }
      if (viewEl) viewEl.classList.toggle("hidden", !active);
    });
    if (name === "replay") drawSwimlane();
    else if (name === "memory") renderMemoryView();
    else if (name === "flame") renderFlamegraph();
  }

  function toggleLanguage() {
    lang = lang === "en" ? "zh" : "en";
    try { localStorage.setItem("pyxray_lang", lang); } catch (e) {}
    applyStaticI18n();
    renderHeroAndDiag();
    drawSwimlane();
    renderTopology();
    renderTree();
    if (activeTab === "memory") renderMemoryView();
    if (activeTab === "flame") renderFlamegraph();
  }

  document.getElementById("btnLang").addEventListener("click", toggleLanguage);
  document.getElementById("tabReplay").addEventListener("click", function() { switchTab("replay"); });
  document.getElementById("tabMemory").addEventListener("click", function() { switchTab("memory"); });
  document.getElementById("tabFlame").addEventListener("click", function() { switchTab("flame"); });
  document.getElementById("btnResetFlame").addEventListener("click", function() { flameRootFilter = ""; renderFlamegraph(); });

  var tooltip = document.getElementById("tooltip");
  var dragging = false;
  function xToIndex(clientX) {
    var rect = canvas.getBoundingClientRect();
    var plotW = rect.width - LEFT_LABEL_W - 22;
    if (plotW <= 0 || !SNAPSHOTS.length) return 0;
    return Math.floor(Math.max(0, Math.min(0.9999, (clientX - rect.left - LEFT_LABEL_W) / plotW)) * SNAPSHOTS.length);
  }
  canvas.addEventListener("mousedown", function(e) {
    var rect = canvas.getBoundingClientRect();
    var row = Math.floor((e.clientY - rect.top - TOP_AXIS_H) / ROW_H);
    if (row >= 0 && row < THREADS.length) selectedThreadKey = THREADS[row].key;
    if (e.clientX - rect.left >= LEFT_LABEL_W - 8) {
      dragging = true; stopPlayback(); setIndex(xToIndex(e.clientX));
    } else {
      drawSwimlane(); renderTopology(); renderTree();
    }
  });
  var chkTopoIdle = document.getElementById("chkTopoIdle");
  if (chkTopoIdle) chkTopoIdle.addEventListener("change", function(e) { showTopoIdle = !!e.target.checked; renderTopology(true); });
  var chkTopoCompact = document.getElementById("chkTopoCompact");
  if (chkTopoCompact) chkTopoCompact.addEventListener("change", function(e) { topoCompact = !!e.target.checked; renderTopology(true); });
  var chkTopoLibs = document.getElementById("chkTopoLibs");
  if (chkTopoLibs) chkTopoLibs.addEventListener("change", function(e) { showTopoLibs = !!e.target.checked; renderTopology(true); });

  document.querySelectorAll("[data-tfilter]").forEach(function(btn) {
    btn.addEventListener("click", function() {
      topoFilterMode = btn.getAttribute("data-tfilter") || "all";
      document.querySelectorAll("[data-tfilter]").forEach(function(b) { b.classList.toggle("active", b === btn); });
      renderTopology(true);
    });
  });

  var topoProcSel = document.getElementById("topoProcSelect");
  if (topoProcSel) topoProcSel.addEventListener("change", function(e) {
    var pid = parseInt(e.target.value, 10);
    if (!pid) return;
    topoFilterMode = "all";
    document.querySelectorAll("[data-tfilter]").forEach(function(b) { b.classList.toggle("active", b.getAttribute("data-tfilter") === "all"); });
    renderTopology(false);
    topoFocusNode(pid, null);
    e.target.value = "";
  });

  var btnTopoFs = document.getElementById("btnTopoFullscreen");
  if (btnTopoFs) btnTopoFs.addEventListener("click", function() { toggleTopoFullscreen(); });
  var btnZoomIn = document.getElementById("btnTopoZoomIn");
  if (btnZoomIn) btnZoomIn.addEventListener("click", function() { var s = getTopoStageSize(); topoZoomAt(topoTf.scale * 1.22, s.w / 2, s.h / 2); });
  var btnZoomOut = document.getElementById("btnTopoZoomOut");
  if (btnZoomOut) btnZoomOut.addEventListener("click", function() { var s = getTopoStageSize(); topoZoomAt(topoTf.scale / 1.22, s.w / 2, s.h / 2); });
  var btnZoomReset = document.getElementById("btnTopoZoomReset");
  if (btnZoomReset) btnZoomReset.addEventListener("click", function() { var s = getTopoStageSize(); topoZoomAt(1, s.w / 2, s.h / 2); });
  var btnTopoFit = document.getElementById("btnTopoFit");
  if (btnTopoFit) btnTopoFit.addEventListener("click", function() { topoFitView(); });
  var btnTopoFocus = document.getElementById("btnTopoFocus");
  if (btnTopoFocus) btnTopoFocus.addEventListener("click", function() { topoFocusNode(null, selectedThreadKey); });

  var topoStage = document.getElementById("topologyViewport");
  if (topoStage) {
    topoStage.addEventListener("wheel", function(e) {
      e.preventDefault();
      var r = topoStage.getBoundingClientRect();
      var f = e.deltaY < 0 ? 1.14 : 1 / 1.14;
      topoZoomAt(topoTf.scale * f, e.clientX - r.left, e.clientY - r.top);
    }, { passive: false });
    topoStage.addEventListener("pointerdown", function(e) {
      if (e.button !== 0 || (e.target.closest && e.target.closest("[data-topo-hud]"))) return;
      topoPanState = { active: true, startX: e.clientX, startY: e.clientY, ox: topoTf.x, oy: topoTf.y, moved: false };
      topoStage.classList.add("panning");
      topoStage.setPointerCapture(e.pointerId);
    });
    topoStage.addEventListener("pointermove", function(e) {
      if (!topoPanState.active) return;
      var dx = e.clientX - topoPanState.startX, dy = e.clientY - topoPanState.startY;
      if (Math.abs(dx) > 4 || Math.abs(dy) > 4) topoPanState.moved = true;
      topoTf.x = topoPanState.ox + dx;
      topoTf.y = topoPanState.oy + dy;
      applyTopoTransform();
    });
    var endPan = function(e) {
      if (!topoPanState.active) return;
      topoPanState.active = false;
      topoStage.classList.remove("panning");
      if (topoStage.hasPointerCapture(e.pointerId)) topoStage.releasePointerCapture(e.pointerId);
    };
    topoStage.addEventListener("pointerup", endPan);
    topoStage.addEventListener("pointercancel", endPan);
    topoStage.addEventListener("dblclick", function(e) {
      if (e.target.closest && (e.target.closest("[data-topo-hud]") || e.target.closest(".topo-click"))) return;
      var r = topoStage.getBoundingClientRect();
      topoZoomAt(topoTf.scale * 1.35, e.clientX - r.left, e.clientY - r.top);
    });
  }

  var chkFlameApp = document.getElementById("chkFlameAppOnly");
  var chkHsLibs = document.getElementById("chkHotspotsShowLibs");
  if (chkFlameApp) chkFlameApp.addEventListener("change", function(e) {
    flameAppOnly = !!e.target.checked;
    if (chkHsLibs) chkHsLibs.checked = !flameAppOnly;
    renderFlamegraph();
  });
  if (chkHsLibs) chkHsLibs.addEventListener("change", function(e) {
    flameAppOnly = !e.target.checked;
    if (chkFlameApp) chkFlameApp.checked = flameAppOnly;
    renderFlamegraph();
  });

  window.addEventListener("mouseup", function() { dragging = false; });
  canvas.addEventListener("mousemove", function(e) {
    if (dragging) setIndex(xToIndex(e.clientX));
    var rect = canvas.getBoundingClientRect();
    var row = Math.floor((e.clientY - rect.top - TOP_AXIS_H) / ROW_H);
    var idx = xToIndex(e.clientX);
    if (row >= 0 && row < THREADS.length && SNAPSHOTS[idx]) {
      var th = THREADS[row];
      var entry = SNAPSHOTS[idx].th[th.key];
      if (entry) {
        var dec = (entry[1] || []).map(decodeFrame);
        var topF = pickPrimaryUserFrame(dec);
        tooltip.style.display = "block";
        tooltip.style.left = Math.min(window.innerWidth - 370, e.clientX + 16) + "px";
        tooltip.style.top = Math.min(window.innerHeight - 110, e.clientY + 14) + "px";
        tooltip.innerHTML =
          "<div class='mono' style='display:flex;justify-content:space-between;gap:12px;font-weight:600;margin-bottom:4px;'><span>#" + esc(th.pid) + " · " + esc(th.name) + "</span><span style='color:#a1a1aa;'>T+" + fmtSec(SNAPSHOTS[idx].t) + "</span></div>" +
          "<div style='color:#d4d4d8;margin-bottom:3px;'>" + esc(tState(entry[0])) + "</div>" +
          (topF ? "<div class='mono' style='font-size:11px;color:#a1a1aa;'>" + esc(topF.func) + "()  " + esc(topF.file) + ":" + esc(topF.line) + "</div>" : "");
        return;
      }
    }
    tooltip.style.display = "none";
  });
  canvas.addEventListener("mouseleave", function() { tooltip.style.display = "none"; });
  window.addEventListener("keydown", function(e) {
    if (document.activeElement && document.activeElement.tagName === "INPUT") return;
    if (e.key === "Escape" && topoFullscreen) { toggleTopoFullscreen(false); return; }
    if (e.code === "Space") { e.preventDefault(); if (playing) stopPlayback(); else startPlayback(); }
    else if (e.code === "ArrowRight") { stopPlayback(); setIndex(currentIndex + 1); }
    else if (e.code === "ArrowLeft") { stopPlayback(); setIndex(currentIndex - 1); }
  });
  window.addEventListener("resize", function() { drawSwimlane(); updateTopoMinimapRect(); });

  applyStaticI18n();
  renderHeroAndDiag();
  drawSwimlane();
  renderTopology(true);
  renderTree();
})();
</script>
</body>
</html>
"""
