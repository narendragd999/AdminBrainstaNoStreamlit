"""
Brainsta Game Admin Panel — Flask Edition
Run: python admin_app.py
Open: http://localhost:5000
"""

import os, math, base64, zipfile, shutil, threading
from flask import (
    Flask, request, redirect, url_for, session,
    jsonify, render_template_string, flash
)
from werkzeug.utils import secure_filename

from utils import slugify
from github_utils import upload_file, list_files, delete_file
from firestore_utils import db
from settings import ADMIN_PASSWORD, BASE_URL

# ─────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = "brainsta_flask_secret_2025"
app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024  # 500 MB

UPLOAD_PROGRESS = {}   # task_id → {"done": n, "total": n, "log": [...], "finished": bool}

# ─────────────────────────────────────────────
# HTML TEMPLATE
# ─────────────────────────────────────────────
BASE_HTML = r"""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>Brainsta Admin</title>
<link rel="preconnect" href="https://fonts.googleapis.com"/>
<link href="https://fonts.googleapis.com/css2?family=Syne:wght@400;600;700;800&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet"/>
<style>
  :root {
    --bg:        #0a0a0f;
    --surface:   #111118;
    --surface2:  #18181f;
    --border:    #25252f;
    --accent:    #7c6af7;
    --accent2:   #f76ab4;
    --accent3:   #38f9d7;
    --text:      #e8e8f0;
    --muted:     #6b6b80;
    --green:     #22d47e;
    --red:       #f75a5a;
    --yellow:    #f7c948;
    --radius:    10px;
    --font:      'Syne', sans-serif;
    --mono:      'IBM Plex Mono', monospace;
  }
  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

  body {
    background: var(--bg);
    color: var(--text);
    font-family: var(--font);
    min-height: 100vh;
  }

  /* ── TOPBAR ── */
  .topbar {
    display: flex; align-items: center; justify-content: space-between;
    padding: 1rem 2rem;
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    position: sticky; top: 0; z-index: 100;
  }
  .topbar-brand { font-size: 1.25rem; font-weight: 800; letter-spacing: -.02em; }
  .topbar-brand span { color: var(--accent); }
  .topbar-right { display: flex; gap: 1rem; align-items: center; }
  .btn-logout {
    background: transparent; border: 1px solid var(--border);
    color: var(--muted); padding: .4rem .9rem; border-radius: var(--radius);
    font-family: var(--font); font-size: .8rem; cursor: pointer;
    transition: all .2s;
  }
  .btn-logout:hover { border-color: var(--red); color: var(--red); }

  /* ── LAYOUT ── */
  .main { max-width: 1280px; margin: 0 auto; padding: 2rem; }

  /* ── STATS GRID ── */
  .stats-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 1rem; margin-bottom: 2rem; }
  .stat-card {
    background: var(--surface); border: 1px solid var(--border);
    border-radius: var(--radius); padding: 1.25rem 1.5rem;
    position: relative; overflow: hidden;
  }
  .stat-card::before {
    content: ''; position: absolute; inset: 0;
    background: var(--glow, var(--accent));
    opacity: .06; pointer-events: none;
  }
  .stat-num { font-size: 2.5rem; font-weight: 800; line-height: 1; }
  .stat-lbl { font-size: .8rem; color: var(--muted); margin-top: .4rem; text-transform: uppercase; letter-spacing: .06em; }
  .stat-card.purple { --glow: var(--accent); border-color: #2d2a50; }
  .stat-card.pink   { --glow: var(--accent2); border-color: #3a1f30; }
  .stat-card.cyan   { --glow: var(--accent3); border-color: #0f2f2d; }
  .stat-card.yellow { --glow: var(--yellow);  border-color: #2f2a10; }
  .stat-card.purple .stat-num { color: var(--accent); }
  .stat-card.pink   .stat-num { color: var(--accent2); }
  .stat-card.cyan   .stat-num { color: var(--accent3); }
  .stat-card.yellow .stat-num { color: var(--yellow); }

  /* ── SECTION ── */
  .section { margin-bottom: 2rem; }
  .section-title {
    font-size: 1rem; font-weight: 700; text-transform: uppercase;
    letter-spacing: .1em; color: var(--muted); margin-bottom: 1rem;
    display: flex; align-items: center; gap: .5rem;
  }
  .section-title::after {
    content: ''; flex: 1; height: 1px; background: var(--border);
  }

  /* ── CARD ── */
  .card {
    background: var(--surface); border: 1px solid var(--border);
    border-radius: var(--radius); padding: 1.5rem;
  }

  /* ── FORM ELEMENTS ── */
  label { font-size: .8rem; color: var(--muted); display: block; margin-bottom: .4rem; text-transform: uppercase; letter-spacing: .05em; }
  input[type=text], input[type=password], select, textarea {
    width: 100%; background: var(--surface2);
    border: 1px solid var(--border); border-radius: var(--radius);
    color: var(--text); padding: .6rem .9rem;
    font-family: var(--font); font-size: .9rem;
    outline: none; transition: border .2s;
  }
  input:focus, select:focus { border-color: var(--accent); }
  input[type=file] {
    background: var(--surface2); border: 1px dashed var(--border);
    border-radius: var(--radius); color: var(--muted);
    padding: .8rem; width: 100%; cursor: pointer;
    font-family: var(--mono); font-size: .8rem;
    transition: border .2s;
  }
  input[type=file]:hover { border-color: var(--accent); }
  select option { background: var(--surface2); }

  /* ── BUTTONS ── */
  .btn {
    display: inline-flex; align-items: center; gap: .4rem;
    padding: .55rem 1.1rem; border-radius: var(--radius);
    font-family: var(--font); font-weight: 600; font-size: .85rem;
    cursor: pointer; border: none; transition: all .2s;
  }
  .btn-primary   { background: var(--accent);  color: #fff; }
  .btn-primary:hover   { background: #6456e0; transform: translateY(-1px); }
  .btn-danger    { background: transparent; border: 1px solid var(--red); color: var(--red); }
  .btn-danger:hover    { background: var(--red); color: #fff; }
  .btn-success   { background: transparent; border: 1px solid var(--green); color: var(--green); }
  .btn-success:hover   { background: var(--green); color: #000; }
  .btn-ghost     { background: transparent; border: 1px solid var(--border); color: var(--muted); }
  .btn-ghost:hover     { border-color: var(--accent); color: var(--accent); }
  .btn-sm { padding: .35rem .75rem; font-size: .78rem; }
  .btn:disabled { opacity: .4; cursor: not-allowed; transform: none !important; }

  /* ── GRID ROW ── */
  .row { display: flex; gap: 1rem; }
  .row .col { flex: 1; }
  .row .col-2 { flex: 2; }
  .row .col-3 { flex: 3; }

  /* ── FLASH MESSAGES ── */
  .flash { padding: .75rem 1rem; border-radius: var(--radius); margin-bottom: 1rem; font-size: .9rem; }
  .flash.success { background: #0f2a1e; border: 1px solid var(--green); color: var(--green); }
  .flash.error   { background: #2a0f0f; border: 1px solid var(--red);   color: var(--red); }
  .flash.info    { background: #0f1a2a; border: 1px solid var(--accent); color: var(--accent); }

  /* ── GAME LIST ── */
  .game-list { display: flex; flex-direction: column; gap: .75rem; }
  .game-row {
    background: var(--surface2); border: 1px solid var(--border);
    border-radius: var(--radius); padding: 1rem 1.25rem;
    display: flex; align-items: center; gap: 1rem;
    transition: border .2s;
  }
  .game-row:hover { border-color: var(--accent); }
  .game-row input[type=checkbox] { accent-color: var(--accent); width: 16px; height: 16px; flex-shrink: 0; }
  .game-info { flex: 1; min-width: 0; }
  .game-title { font-size: 1rem; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .game-meta  { display: flex; align-items: center; gap: .5rem; margin-top: .25rem; flex-wrap: wrap; }
  .badge {
    display: inline-block; padding: .15rem .6rem; border-radius: 20px;
    font-size: .72rem; font-weight: 600;
  }
  .badge-pub   { background: #0f2a1e; color: var(--green); border: 1px solid #1a4030; }
  .badge-draft { background: #2a1a1a; color: var(--yellow); border: 1px solid #3a2a1a; }
  .badge-cat   { background: #1a1a2a; color: var(--accent); border: 1px solid #2a2a40; }
  .game-slug   { font-family: var(--mono); font-size: .72rem; color: var(--muted); }
  .game-actions { display: flex; gap: .5rem; flex-shrink: 0; align-items: center; }

  /* toggle switch */
  .toggle-wrap { display: flex; align-items: center; gap: .5rem; }
  .toggle { position: relative; display: inline-block; width: 38px; height: 21px; }
  .toggle input { opacity: 0; width: 0; height: 0; }
  .slider {
    position: absolute; inset: 0; background: var(--border);
    border-radius: 21px; cursor: pointer; transition: .3s;
  }
  .slider::before {
    content: ''; position: absolute;
    width: 15px; height: 15px; border-radius: 50%;
    background: var(--muted); bottom: 3px; left: 3px;
    transition: .3s;
  }
  .toggle input:checked + .slider { background: var(--green); }
  .toggle input:checked + .slider::before { transform: translateX(17px); background: #fff; }
  .toggle-lbl { font-size: .75rem; color: var(--muted); }

  /* ── SEARCH BAR ── */
  .search-bar { display: flex; gap: 1rem; margin-bottom: 1rem; align-items: flex-end; }
  .search-bar .search-input { flex: 1; }
  .search-bar select { width: auto; min-width: 130px; }

  /* ── PAGINATION ── */
  .pagination { display: flex; justify-content: center; align-items: center; gap: .5rem; margin: 1.25rem 0; }
  .page-btn {
    width: 36px; height: 36px; display: flex; align-items: center; justify-content: center;
    background: var(--surface2); border: 1px solid var(--border);
    border-radius: 8px; color: var(--muted); font-size: .85rem; cursor: pointer;
    text-decoration: none; transition: all .2s;
  }
  .page-btn:hover { border-color: var(--accent); color: var(--accent); }
  .page-btn.active { background: var(--accent); border-color: var(--accent); color: #fff; }
  .page-btn.disabled { opacity: .3; cursor: not-allowed; pointer-events: none; }
  .page-info { font-size: .8rem; color: var(--muted); margin: 0 .5rem; }

  /* ── CATEGORY LIST ── */
  .cat-list { display: flex; flex-wrap: wrap; gap: .5rem; margin-top: 1rem; }
  .cat-tag {
    background: var(--surface2); border: 1px solid var(--border);
    border-radius: 20px; padding: .3rem .85rem; font-size: .8rem;
    display: flex; align-items: center; gap: .5rem;
  }
  .cat-delete { color: var(--red); cursor: pointer; font-size: .9rem; text-decoration: none; }
  .cat-delete:hover { color: #fff; }

  /* ── PROGRESS BAR ── */
  .progress-wrap { background: var(--surface2); border-radius: 10px; height: 8px; overflow: hidden; }
  .progress-bar  { height: 100%; background: linear-gradient(90deg, var(--accent), var(--accent2)); border-radius: 10px; transition: width .4s; }
  .progress-log  { font-family: var(--mono); font-size: .75rem; color: var(--muted); max-height: 200px; overflow-y: auto; margin-top: .75rem; }
  .progress-log .log-ok  { color: var(--green); }
  .progress-log .log-err { color: var(--red); }
  .progress-log .log-inf { color: var(--accent); }

  /* ── PREVIEW MODAL ── */
  .modal-overlay {
    display: none; position: fixed; inset: 0;
    background: rgba(0,0,0,.85); z-index: 999;
    align-items: center; justify-content: center;
  }
  .modal-overlay.open { display: flex; }
  .modal-box {
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 12px; width: 90vw; max-width: 1100px;
    height: 85vh; display: flex; flex-direction: column; overflow: hidden;
  }
  .modal-header {
    display: flex; align-items: center; justify-content: space-between;
    padding: 1rem 1.5rem; border-bottom: 1px solid var(--border);
  }
  .modal-title { font-weight: 700; }
  .modal-close { background: none; border: none; color: var(--muted); font-size: 1.5rem; cursor: pointer; }
  .modal-close:hover { color: var(--red); }
  .modal-body { flex: 1; }
  .modal-body iframe { width: 100%; height: 100%; border: none; background: #fff; }

  /* ── BULK DELETE BAR ── */
  .bulk-bar {
    position: fixed; bottom: 1.5rem; left: 50%; transform: translateX(-50%);
    background: var(--surface); border: 1px solid var(--red);
    border-radius: 12px; padding: .75rem 1.5rem;
    display: flex; align-items: center; gap: 1rem;
    box-shadow: 0 8px 32px rgba(0,0,0,.5);
    z-index: 200; font-size: .9rem;
    display: none;
  }
  .bulk-bar.visible { display: flex; }

  /* ── LOGIN PAGE ── */
  .login-wrap {
    min-height: 100vh; display: flex;
    align-items: center; justify-content: center;
    background: radial-gradient(ellipse at 50% 40%, #1a1040 0%, var(--bg) 70%);
  }
  .login-card {
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 16px; padding: 2.5rem; width: 380px;
    box-shadow: 0 20px 60px rgba(0,0,0,.5);
  }
  .login-icon { font-size: 2.5rem; text-align: center; margin-bottom: .5rem; }
  .login-title { font-size: 1.5rem; font-weight: 800; text-align: center; margin-bottom: .25rem; }
  .login-sub { font-size: .85rem; color: var(--muted); text-align: center; margin-bottom: 1.75rem; }
  .login-card label { margin-bottom: .4rem; }
  .login-card input { margin-bottom: 1rem; }

  /* ── ACCORDION (Categories) ── */
  .accordion-toggle {
    background: var(--surface2); border: 1px solid var(--border);
    border-radius: var(--radius); padding: .75rem 1.25rem;
    cursor: pointer; width: 100%; text-align: left;
    color: var(--text); font-family: var(--font); font-size: .9rem;
    display: flex; justify-content: space-between; align-items: center;
    transition: border .2s; margin-bottom: .5rem;
  }
  .accordion-toggle:hover { border-color: var(--accent); }
  .accordion-body { display: none; padding-bottom: 1rem; }
  .accordion-body.open { display: block; }

  /* ── UPLOAD TABS ── */
  .tab-bar { display: flex; gap: .25rem; margin-bottom: 1rem; }
  .tab-btn {
    background: transparent; border: 1px solid var(--border);
    border-radius: var(--radius); padding: .45rem 1rem;
    font-family: var(--font); font-size: .85rem; color: var(--muted);
    cursor: pointer; transition: all .2s;
  }
  .tab-btn.active { background: var(--accent); border-color: var(--accent); color: #fff; }
  .tab-panel { display: none; }
  .tab-panel.active { display: block; }

  @media (max-width: 768px) {
    .stats-grid { grid-template-columns: repeat(2, 1fr); }
    .row { flex-direction: column; }
    .game-actions { flex-wrap: wrap; }
    .topbar { padding: .75rem 1rem; }
    .main { padding: 1rem; }
  }
</style>
</head>
<body>
{% block body %}{% endblock %}

<!-- PREVIEW MODAL -->
<div class="modal-overlay" id="previewModal">
  <div class="modal-box">
    <div class="modal-header">
      <span class="modal-title" id="previewTitle">Game Preview</span>
      <button class="modal-close" onclick="closeModal()">✕</button>
    </div>
    <div class="modal-body">
      <iframe id="previewFrame" src="about:blank" allowfullscreen></iframe>
    </div>
  </div>
</div>

<!-- BULK DELETE BAR -->
<div class="bulk-bar" id="bulkBar">
  <span id="bulkCount">0 selected</span>
  <button class="btn btn-danger btn-sm" onclick="bulkDelete()">🗑 Delete Selected</button>
  <button class="btn btn-ghost btn-sm" onclick="clearSelection()">✕ Clear</button>
</div>

<script>
// ── PREVIEW MODAL ──
function openPreview(url, title) {
  document.getElementById('previewFrame').src = url;
  document.getElementById('previewTitle').textContent = '🎮 ' + title;
  document.getElementById('previewModal').classList.add('open');
}
function closeModal() {
  document.getElementById('previewModal').classList.remove('open');
  document.getElementById('previewFrame').src = 'about:blank';
}
document.getElementById('previewModal').addEventListener('click', function(e) {
  if (e.target === this) closeModal();
});

// ── PUBLISH TOGGLE ──
function togglePublish(gameId, cb) {
  const published = cb.checked;
  fetch('/api/toggle_publish', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({game_id: gameId, published: published})
  })
  .then(r => r.json())
  .then(d => {
    const badge = document.getElementById('badge_' + gameId);
    if (d.ok) {
      if (published) {
        badge.className = 'badge badge-pub';
        badge.textContent = '● Published';
      } else {
        badge.className = 'badge badge-draft';
        badge.textContent = '● Draft';
      }
    } else {
      cb.checked = !published; // revert
      alert('Failed: ' + d.error);
    }
  })
  .catch(() => { cb.checked = !published; });
}

// ── BULK DELETE ──
let selectedIds = new Set();
function onCheckboxChange(id, cb) {
  if (cb.checked) selectedIds.add(id);
  else selectedIds.delete(id);
  updateBulkBar();
}
function updateBulkBar() {
  const bar = document.getElementById('bulkBar');
  const cnt = document.getElementById('bulkCount');
  if (selectedIds.size > 0) {
    bar.classList.add('visible');
    cnt.textContent = selectedIds.size + ' selected';
  } else {
    bar.classList.remove('visible');
  }
}
function clearSelection() {
  selectedIds.clear();
  document.querySelectorAll('.game-check').forEach(cb => cb.checked = false);
  updateBulkBar();
}
function bulkDelete() {
  if (!selectedIds.size) return;
  if (!confirm('Delete ' + selectedIds.size + ' game(s)? This cannot be undone.')) return;
  fetch('/api/bulk_delete', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ids: [...selectedIds]})
  })
  .then(r => r.json())
  .then(d => {
    if (d.ok) location.reload();
    else alert('Error: ' + d.error);
  });
}

// ── ACCORDION ──
function toggleAccordion(id) {
  const body = document.getElementById(id);
  body.classList.toggle('open');
}

// ── TABS ──
function switchTab(tabId) {
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
  document.querySelector('[data-tab="' + tabId + '"]').classList.add('active');
  document.getElementById(tabId).classList.add('active');
}

// ── UPLOAD PROGRESS POLLING ──
function pollProgress(taskId) {
  const bar   = document.getElementById('uploadProgress');
  const fill  = document.getElementById('uploadFill');
  const log   = document.getElementById('uploadLog');
  const wrap  = document.getElementById('progressWrap');
  wrap.style.display = 'block';

  const iv = setInterval(() => {
    fetch('/api/upload_progress/' + taskId)
    .then(r => r.json())
    .then(d => {
      const pct = d.total ? Math.round(d.done / d.total * 100) : 0;
      fill.style.width = pct + '%';
      log.innerHTML = d.log.map(l => {
        const cls = l.startsWith('✅') ? 'log-ok' : l.startsWith('❌') ? 'log-err' : 'log-inf';
        return `<div class="${cls}">${l}</div>`;
      }).join('');
      log.scrollTop = log.scrollHeight;
      if (d.finished) {
        clearInterval(iv);
        fill.style.width = '100%';
        setTimeout(() => location.reload(), 1200);
      }
    });
  }, 800);
}
</script>
</body>
</html>
"""

# ─────────────────────────────────────────────
# LOGIN PAGE
# ─────────────────────────────────────────────
LOGIN_HTML = BASE_HTML.replace("{% block body %}{% endblock %}", """
<div class="login-wrap">
  <div class="login-card">
    <div class="login-icon">🔐</div>
    <div class="login-title">Brainsta Admin</div>
    <div class="login-sub">Enter your credentials to continue</div>
    {% for cat, msg in messages %}
    <div class="flash {{ cat }}">{{ msg }}</div>
    {% endfor %}
    <form method="post" action="/login">
      <label>Password</label>
      <input type="password" name="password" placeholder="Admin password" autofocus/>
      <button type="submit" class="btn btn-primary" style="width:100%;justify-content:center;">
        🚀 Login
      </button>
    </form>
  </div>
</div>
""")

# ─────────────────────────────────────────────
# MAIN DASHBOARD TEMPLATE
# ─────────────────────────────────────────────
DASH_HTML = BASE_HTML.replace("{% block body %}{% endblock %}", """
<!-- TOPBAR -->
<nav class="topbar">
  <div class="topbar-brand">🎮 <span>Brainsta</span> Admin</div>
  <div class="topbar-right">
    <span style="font-size:.8rem;color:var(--muted);">Game Admin Portal</span>
    <form method="post" action="/logout" style="margin:0">
      <button class="btn-logout" type="submit">Logout</button>
    </form>
  </div>
</nav>

<div class="main">

  <!-- FLASH MESSAGES -->
  {% for cat, msg in messages %}
  <div class="flash {{ cat }}">{{ msg }}</div>
  {% endfor %}

  <!-- STATS -->
  <div class="stats-grid">
    <div class="stat-card purple">
      <div class="stat-num">{{ total_games }}</div>
      <div class="stat-lbl">Total Games</div>
    </div>
    <div class="stat-card pink">
      <div class="stat-num">{{ published_count }}</div>
      <div class="stat-lbl">Published</div>
    </div>
    <div class="stat-card cyan">
      <div class="stat-num">{{ draft_count }}</div>
      <div class="stat-lbl">Drafts</div>
    </div>
    <div class="stat-card yellow">
      <div class="stat-num">{{ category_count }}</div>
      <div class="stat-lbl">Categories</div>
    </div>
  </div>

  <!-- CATEGORIES -->
  <div class="section">
    <button class="accordion-toggle" onclick="toggleAccordion('catBody')">
      📂 Manage Categories
      <span style="font-size:.8rem;color:var(--muted);">▾</span>
    </button>
    <div class="accordion-body" id="catBody">
      <div class="card">
        <form method="post" action="/add_category" style="display:flex;gap:.75rem;align-items:flex-end;">
          <div style="flex:1">
            <label>New Category Name</label>
            <input type="text" name="name" placeholder="e.g. Puzzle, Action, Strategy" required/>
          </div>
          <button type="submit" class="btn btn-primary">➕ Add</button>
        </form>
        <div class="cat-list">
          {% for cid, cname in categories.items() %}
          <div class="cat-tag">
            <span>{{ cname }}</span>
            <a class="cat-delete" href="/delete_category/{{ cid }}" onclick="return confirm('Delete category {{ cname }}?')">✕</a>
          </div>
          {% endfor %}
        </div>
      </div>
    </div>
  </div>

  <!-- UPLOAD GAME -->
  <div class="section">
    <div class="section-title">⬆️ Upload New Game</div>
    <div class="card">
      <div class="tab-bar">
        <button class="tab-btn active" data-tab="tab-single" onclick="switchTab('tab-single')">Single Game</button>
        <button class="tab-btn" data-tab="tab-bulk"   onclick="switchTab('tab-bulk')">Bulk Upload</button>
      </div>

      <!-- SINGLE UPLOAD -->
      <div class="tab-panel active" id="tab-single">
        <form method="post" action="/upload_game" enctype="multipart/form-data" id="singleForm">
          <div class="row">
            <div class="col-2">
              <label>Game Title</label>
              <input type="text" name="title" placeholder="Enter game title" required style="margin-bottom:.75rem"/>
              <label>ZIP File</label>
              <input type="file" name="zip_file" accept=".zip" required/>
            </div>
            <div class="col">
              <label>Category</label>
              <select name="category_id" style="margin-bottom:.75rem">
                {% for cid, cname in categories.items() %}
                <option value="{{ cid }}">{{ cname }}</option>
                {% endfor %}
              </select>
              <br/><br/>
              <button type="submit" class="btn btn-primary" style="width:100%;justify-content:center;">
                🚀 Upload Game
              </button>
            </div>
          </div>
        </form>
      </div>

      <!-- BULK UPLOAD -->
      <div class="tab-panel" id="tab-bulk">
        <form id="bulkForm" onsubmit="startBulkUpload(event)">
          <div class="row">
            <div class="col-2">
              <label>ZIP Files (each filename = game title)</label>
              <input type="file" name="zip_files" accept=".zip" multiple required id="bulkFiles"/>
              <div id="bulkFileCount" style="font-size:.75rem;color:var(--muted);margin-top:.4rem;font-family:var(--mono)"></div>
            </div>
            <div class="col">
              <label>Category for all</label>
              <select name="category_id" id="bulkCatSelect" style="margin-bottom:.75rem">
                {% for cid, cname in categories.items() %}
                <option value="{{ cid }}">{{ cname }}</option>
                {% endfor %}
              </select>
              <br/><br/>
              <button type="submit" class="btn btn-primary" style="width:100%;justify-content:center;">
                🚀 Upload All
              </button>
            </div>
          </div>
        </form>

        <!-- PROGRESS -->
        <div id="progressWrap" style="display:none;margin-top:1rem;">
          <div style="display:flex;justify-content:space-between;margin-bottom:.4rem;font-size:.8rem;">
            <span style="color:var(--muted)">Uploading…</span>
            <span id="uploadProgress" style="color:var(--accent)">0%</span>
          </div>
          <div class="progress-wrap">
            <div class="progress-bar" id="uploadFill" style="width:0%"></div>
          </div>
          <div class="progress-log" id="uploadLog"></div>
        </div>
      </div>

    </div>
  </div>

  <!-- GAME LIST -->
  <div class="section">
    <div class="section-title">🎯 Manage Games</div>

    <!-- SEARCH + PAGE SIZE -->
    <form method="get" action="/" class="search-bar">
      <div class="search-input">
        <label>Search</label>
        <input type="text" name="q" value="{{ query }}" placeholder="Search by title or slug…"/>
      </div>
      <div>
        <label>Per page</label>
        <select name="per_page" onchange="this.form.submit()">
          {% for n in [5, 10, 20, 50] %}
          <option value="{{ n }}" {% if per_page == n %}selected{% endif %}>{{ n }}</option>
          {% endfor %}
        </select>
      </div>
      <div style="padding-top:1.4rem">
        <button type="submit" class="btn btn-ghost">🔍 Search</button>
      </div>
      <input type="hidden" name="page" value="1"/>
    </form>

    <!-- GAME ROWS -->
    {% if not page_docs %}
    <div class="card" style="text-align:center;padding:3rem;color:var(--muted);">
      📭 No games found. Upload your first game to get started!
    </div>
    {% else %}
    <div class="game-list">
      {% for g in page_docs %}
      <div class="game-row">
        <input type="checkbox" class="game-check"
               onchange="onCheckboxChange('{{ g.id }}', this)"
               {% if g.id in selected_ids %}checked{% endif %}/>
        <div class="game-info">
          <div class="game-title">🎮 {{ g.data.title }}</div>
          <div class="game-meta">
            <span class="badge {% if g.data.published %}badge-pub{% else %}badge-draft{% endif %}"
                  id="badge_{{ g.id }}">
              ● {% if g.data.published %}Published{% else %}Draft{% endif %}
            </span>
            <span class="badge badge-cat">📂 {{ g.cat }}</span>
            <code class="game-slug">{{ g.data.slug }}</code>
          </div>
        </div>
        <div class="game-actions">
          <!-- PUBLISH TOGGLE -->
          <div class="toggle-wrap">
            <label class="toggle">
              <input type="checkbox" {% if g.data.published %}checked{% endif %}
                     onchange="togglePublish('{{ g.id }}', this)"/>
              <span class="slider"></span>
            </label>
            <span class="toggle-lbl">Publish</span>
          </div>
          <!-- PREVIEW -->
          <button class="btn btn-ghost btn-sm"
                  onclick="openPreview('{{ g.data.url }}', '{{ g.data.title | e }}')">
            👁 Preview
          </button>
          <!-- DELETE -->
          <a href="/delete_game/{{ g.id }}"
             onclick="return confirm('Delete {{ g.data.title | e }}? This will also remove GitHub files.')"
             class="btn btn-danger btn-sm">🗑</a>
        </div>
      </div>
      {% endfor %}
    </div>

    <!-- PAGINATION -->
    {% if total_pages > 1 %}
    <div class="pagination">
      <a href="/?q={{ query }}&page={{ page - 1 }}&per_page={{ per_page }}"
         class="page-btn {% if page == 1 %}disabled{% endif %}">‹</a>
      {% for p in page_range %}
        {% if p == '…' %}
          <span class="page-info">…</span>
        {% else %}
          <a href="/?q={{ query }}&page={{ p }}&per_page={{ per_page }}"
             class="page-btn {% if p == page %}active{% endif %}">{{ p }}</a>
        {% endif %}
      {% endfor %}
      <a href="/?q={{ query }}&page={{ page + 1 }}&per_page={{ per_page }}"
         class="page-btn {% if page == total_pages %}disabled{% endif %}">›</a>
      <span class="page-info">{{ (page-1)*per_page + 1 }}–{{ [page*per_page, total]|min }} of {{ total }}</span>
    </div>
    {% endif %}
    {% endif %}

  </div><!-- /section -->
</div><!-- /main -->

<script>
// File count display
const bulkFiles = document.getElementById('bulkFiles');
if (bulkFiles) {
  bulkFiles.addEventListener('change', function() {
    document.getElementById('bulkFileCount').textContent =
      this.files.length + ' file(s) selected';
  });
}

// Bulk upload via FormData + XHR
function startBulkUpload(e) {
  e.preventDefault();
  const fd = new FormData(e.target);
  fd.append('category_id', document.getElementById('bulkCatSelect').value);
  fd.set('zip_files', ...document.getElementById('bulkFiles').files);

  // Collect all files
  const files = document.getElementById('bulkFiles').files;
  const form = new FormData();
  for (let i = 0; i < files.length; i++) form.append('zip_files', files[i]);
  form.append('category_id', document.getElementById('bulkCatSelect').value);

  fetch('/bulk_upload_start', { method: 'POST', body: form })
  .then(r => r.json())
  .then(d => {
    if (d.task_id) pollProgress(d.task_id);
    else alert('Error: ' + (d.error || 'Unknown'));
  });
}

// Fix progress display
const origPoll = pollProgress;
pollProgress = function(taskId) {
  const fill  = document.getElementById('uploadFill');
  const pctEl = document.getElementById('uploadProgress');
  const log   = document.getElementById('uploadLog');
  const wrap  = document.getElementById('progressWrap');
  wrap.style.display = 'block';

  const iv = setInterval(() => {
    fetch('/api/upload_progress/' + taskId)
    .then(r => r.json())
    .then(d => {
      const pct = d.total ? Math.round(d.done / d.total * 100) : 0;
      fill.style.width = pct + '%';
      pctEl.textContent = pct + '%';
      log.innerHTML = d.log.map(l => {
        const cls = l.startsWith('✅') ? 'log-ok' : l.startsWith('❌') ? 'log-err' : 'log-inf';
        return `<div class="${cls}">${l}</div>`;
      }).join('');
      log.scrollTop = log.scrollHeight;
      if (d.finished) {
        clearInterval(iv);
        fill.style.width = '100%';
        pctEl.textContent = '100%';
        setTimeout(() => location.reload(), 1500);
      }
    });
  }, 800);
}
</script>
""")


# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────
def login_required(fn):
    from functools import wraps
    @wraps(fn)
    def wrapper(*a, **kw):
        if not session.get("auth"):
            return redirect(url_for("login_page"))
        return fn(*a, **kw)
    return wrapper


def get_categories():
    docs = list(db.collection("categories").stream())
    return {c.id: c.to_dict().get("name", "Unnamed") for c in docs}


def page_range_list(page, total_pages, delta=2):
    """Smart page numbers with ellipsis."""
    pages = []
    for p in range(1, total_pages + 1):
        if p == 1 or p == total_pages or abs(p - page) <= delta:
            pages.append(p)
        elif pages and pages[-1] != '…':
            pages.append('…')
    return pages


def process_game_upload(title, zip_bytes, category_id, filename=None):
    """Returns (success: bool, message: str)"""
    slug = slugify(title)
    tmp_dir = f"tmp/{slug}"
    zip_path = f"tmp/{slug}.zip"

    try:
        os.makedirs("tmp", exist_ok=True)
        os.makedirs(tmp_dir, exist_ok=True)

        with open(zip_path, "wb") as f:
            f.write(zip_bytes)

        with zipfile.ZipFile(zip_path) as z:
            z.extractall(tmp_dir)

        # Flatten single root folder
        items = os.listdir(tmp_dir)
        if len(items) == 1 and os.path.isdir(os.path.join(tmp_dir, items[0])):
            inner = os.path.join(tmp_dir, items[0])
            temp  = f"{tmp_dir}_temp"
            shutil.move(inner, temp)
            shutil.rmtree(tmp_dir)
            shutil.move(temp, tmp_dir)

        # Upload to GitHub
        uploaded, failed = [], []
        for root, _, files in os.walk(tmp_dir):
            for file in files:
                full      = os.path.join(root, file)
                rel_path  = os.path.relpath(full, tmp_dir).replace("\\", "/")
                gh_path   = f"{slug}/{rel_path}"
                with open(full, "rb") as f:
                    content = base64.b64encode(f.read()).decode()
                result = upload_file(gh_path, content)
                if result.get("success"):
                    uploaded.append(gh_path)
                else:
                    failed.append(f"{gh_path}: {result.get('message')}")

        if failed:
            return False, f"GitHub upload failed: {'; '.join(failed[:3])}"
        if not uploaded:
            return False, "No files uploaded to GitHub"

        # Save to Firestore
        url = f"{BASE_URL}/{slug}/index.html"
        db.collection("games").add({
            "title":           title,
            "titleNormalized": title.lower(),
            "slug":            slug,
            "categoryId":      category_id,
            "url":             url,
            "published":       False,
        })
        return True, f"Uploaded {len(uploaded)} file(s)"

    except Exception as e:
        return False, str(e)
    finally:
        if os.path.exists(tmp_dir):  shutil.rmtree(tmp_dir)
        if os.path.exists(zip_path): os.remove(zip_path)


# ─────────────────────────────────────────────
# ROUTES
# ─────────────────────────────────────────────

@app.route("/login", methods=["GET", "POST"])
def login_page():
    messages = []
    if request.method == "POST":
        pwd = request.form.get("password", "")
        if pwd == ADMIN_PASSWORD:
            session["auth"] = True
            return redirect(url_for("dashboard"))
        messages = [("error", "❌ Invalid password")]
    return render_template_string(LOGIN_HTML, messages=messages)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login_page"))


@app.route("/", methods=["GET"])
@login_required
def dashboard():
    categories     = get_categories()
    all_games      = list(db.collection("games").stream())
    published_count = sum(1 for g in all_games if g.to_dict().get("published", False))

    # Search & sort
    query    = request.args.get("q", "").strip()
    per_page = int(request.args.get("per_page", 10))
    page     = int(request.args.get("page", 1))

    docs = all_games
    docs.sort(key=lambda d: d.id, reverse=True)

    if query:
        q = query.lower()
        docs = [
            d for d in docs
            if q in d.to_dict().get("title", "").lower()
            or q in d.to_dict().get("slug",  "").lower()
        ]

    total       = len(docs)
    total_pages = max(1, math.ceil(total / per_page))
    page        = max(1, min(page, total_pages))
    start       = (page - 1) * per_page
    page_docs_raw = docs[start: start + per_page]

    # Enrich
    page_docs = []
    for g in page_docs_raw:
        data = g.to_dict()
        page_docs.append(type("G", (), {
            "id":   g.id,
            "data": type("D", (), {
                "title":     data.get("title", ""),
                "slug":      data.get("slug", ""),
                "published": data.get("published", False),
                "url":       data.get("url", "#"),
            })(),
            "cat": categories.get(data.get("categoryId", ""), "Uncategorized"),
        })())

    # Flash messages
    messages = []
    for cat in ("success", "error", "info"):
        for msg in session.pop(f"_flash_{cat}", []):
            messages.append((cat, msg))

    return render_template_string(
        DASH_HTML,
        messages       = messages,
        total_games    = len(all_games),
        published_count= published_count,
        draft_count    = len(all_games) - published_count,
        category_count = len(categories),
        categories     = categories,
        page_docs      = page_docs,
        selected_ids   = set(),
        query          = query,
        per_page       = per_page,
        page           = page,
        total          = total,
        total_pages    = total_pages,
        page_range     = page_range_list(page, total_pages),
    )


@app.route("/add_category", methods=["POST"])
@login_required
def add_category():
    name = request.form.get("name", "").strip()
    if name:
        db.collection("categories").add({"name": name})
        session.setdefault("_flash_success", []).append(f"✅ Category '{name}' added")
    else:
        session.setdefault("_flash_error", []).append("⚠️ Category name cannot be empty")
    return redirect(url_for("dashboard"))


@app.route("/delete_category/<cat_id>")
@login_required
def delete_category(cat_id):
    db.collection("categories").document(cat_id).delete()
    session.setdefault("_flash_success", []).append("✅ Category deleted")
    return redirect(url_for("dashboard"))


@app.route("/upload_game", methods=["POST"])
@login_required
def upload_game():
    title      = request.form.get("title", "").strip()
    category_id= request.form.get("category_id", "")
    zip_file   = request.files.get("zip_file")

    if not title or not zip_file:
        session.setdefault("_flash_error", []).append("❌ Title and ZIP file are required")
        return redirect(url_for("dashboard"))

    # Duplicate check
    existing = [d.to_dict().get("title","").lower() for d in db.collection("games").stream()]
    if title.lower() in existing:
        session.setdefault("_flash_error", []).append(f"❌ Game '{title}' already exists")
        return redirect(url_for("dashboard"))

    success, msg = process_game_upload(title, zip_file.read(), category_id)
    if success:
        session.setdefault("_flash_success", []).append(f"✅ '{title}' uploaded — {msg}")
    else:
        session.setdefault("_flash_error",   []).append(f"❌ '{title}' failed — {msg}")
    return redirect(url_for("dashboard"))


@app.route("/bulk_upload_start", methods=["POST"])
@login_required
def bulk_upload_start():
    zip_files   = request.files.getlist("zip_files")
    category_id = request.form.get("category_id", "")

    if not zip_files:
        return jsonify({"error": "No files received"}), 400

    # Read all bytes immediately (before thread starts)
    files_data = []
    for zf in zip_files:
        title = os.path.splitext(zf.filename)[0]
        files_data.append((title, zf.read()))

    import uuid
    task_id = str(uuid.uuid4())
    UPLOAD_PROGRESS[task_id] = {
        "done": 0, "total": len(files_data),
        "log": [], "finished": False
    }

    def run():
        existing = {d.to_dict().get("titleNormalized","") for d in db.collection("games").stream()}
        prog = UPLOAD_PROGRESS[task_id]
        for title, raw in files_data:
            prog["log"].append(f"⏳ Processing: {title}")
            if title.lower() in existing:
                prog["log"].append(f"🔄 Replacing existing: {title}")
            success, msg = process_game_upload(title, raw, category_id)
            if success:
                prog["log"].append(f"✅ {title}: {msg}")
            else:
                prog["log"].append(f"❌ {title}: {msg}")
            prog["done"] += 1
        prog["finished"] = True

    threading.Thread(target=run, daemon=True).start()
    return jsonify({"task_id": task_id})


@app.route("/api/upload_progress/<task_id>")
@login_required
def upload_progress(task_id):
    p = UPLOAD_PROGRESS.get(task_id, {"done":0,"total":0,"log":[],"finished":True})
    return jsonify(p)


@app.route("/api/toggle_publish", methods=["POST"])
@login_required
def toggle_publish():
    data      = request.get_json()
    game_id   = data.get("game_id")
    published = bool(data.get("published"))
    try:
        db.collection("games").document(game_id).update({"published": published})
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})


@app.route("/delete_game/<game_id>")
@login_required
def delete_game(game_id):
    doc  = db.collection("games").document(game_id).get()
    data = doc.to_dict() or {}
    slug = data.get("slug", slugify(data.get("title", game_id)))

    files = list_files(slug)
    for f in files:
        delete_file(f["path"], f["sha"])
    db.collection("games").document(game_id).delete()

    session.setdefault("_flash_success", []).append(f"✅ '{data.get('title','')}' deleted")
    return redirect(url_for("dashboard"))


@app.route("/api/bulk_delete", methods=["POST"])
@login_required
def bulk_delete():
    ids = request.get_json().get("ids", [])
    try:
        for game_id in ids:
            doc  = db.collection("games").document(game_id).get()
            data = doc.to_dict() or {}
            slug = data.get("slug", slugify(data.get("title", game_id)))
            files = list_files(slug)
            for f in files:
                delete_file(f["path"], f["sha"])
            db.collection("games").document(game_id).delete()
        return jsonify({"ok": True, "deleted": len(ids)})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})


# ─────────────────────────────────────────────
if __name__ == "__main__":
    print("🎮 Brainsta Admin — http://localhost:10000")
    app.run(debug=True, host="0.0.0.0", port=10000)