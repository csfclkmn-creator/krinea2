"""Local offline HTTP server running Krinea's Python engine inside Android."""
from __future__ import annotations

import os
from pathlib import Path
from flask import Flask, Response, jsonify, request

import biblio
import dedup
import review_db
from krinea_core import prisma

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50 MB upload limit

HTML_UI = r"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1" />
  <title>Krinea Local</title>
  <style>
    :root { --bg:#0f172a; --card:#1e293b; --muted:#94a3b8; --text:#f8fafc; --accent:#38bdf8; --ok:#22c55e; --bad:#ef4444; --warn:#f59e0b; --border:#334155; }
    * { box-sizing: border-box; font-family: system-ui, -apple-system, sans-serif; }
    body { margin:0; background:var(--bg); color:var(--text); padding-bottom:40px; }
    header { background:#020617; padding:14px 16px; border-bottom:1px solid var(--border); display:flex; justify-content:space-between; align-items:center; position:sticky; top:0; z-index:10; }
    header h1 { margin:0; font-size:18px; color:var(--accent); }
    .badge { font-size:11px; background:#0ea5e933; color:var(--accent); padding:4px 8px; border-radius:999px; }
    .wrap { max-width:900px; margin:0 auto; padding:14px; }
    .card { background:var(--card); border:1px solid var(--border); border-radius:12px; padding:14px; margin-bottom:14px; }
    .row { display:flex; gap:8px; flex-wrap:wrap; align-items:center; }
    input, select, button, textarea { font-size:14px; border-radius:8px; border:1px solid var(--border); padding:9px 12px; background:#0f172a; color:var(--text); }
    input[type="text"], select { flex:1; min-width:140px; }
    button { background:var(--accent); color:#020617; font-weight:700; border:none; cursor:pointer; }
    button.sec { background:#334155; color:var(--text); }
    button.ok { background:var(--ok); color:#052e16; }
    button.bad { background:var(--bad); color:#fff; }
    button.warn { background:var(--warn); color:#1c1917; }
    .tabs { display:flex; gap:6px; margin-bottom:14px; overflow-x:auto; }
    .tab { background:#1e293b; color:var(--muted); border:1px solid var(--border); padding:8px 14px; border-radius:8px; white-space:nowrap; }
    .tab.active { background:var(--accent); color:#020617; border-color:var(--accent); }
    .stats { display:grid; grid-template-columns:repeat(auto-fit, minmax(110px, 1fr)); gap:8px; margin-bottom:14px; }
    .stat { background:#0f172a; border:1px solid var(--border); border-radius:10px; padding:10px; text-align:center; }
    .stat b { display:block; font-size:20px; color:var(--accent); }
    .stat span { font-size:12px; color:var(--muted); }
    .rec-title { font-size:16px; font-weight:700; margin:0 0 6px; line-height:1.4; }
    .rec-meta { font-size:12px; color:var(--muted); margin-bottom:10px; }
    .rec-abs { font-size:14px; line-height:1.6; color:#e2e8f0; background:#0f172a; padding:12px; border-radius:8px; max-height:240px; overflow-y:auto; margin-bottom:12px; }
    .hidden { display:none; }
    #prismaBox svg { width:100%; height:auto; background:#fff; border-radius:8px; padding:6px; }
    .msg { font-size:13px; color:#38bdf8; margin-top:8px; }
  </style>
</head>
<body>
<header>
  <h1>Krinea Local</h1>
  <span class="badge">Python Engine Offline</span>
</header>
<div class="wrap">
  <div class="card">
    <div class="row">
      <select id="projectSelect" onchange="selectProject()"></select>
      <input id="newProjName" type="text" placeholder="اسم مراجعة جديدة..." />
      <button onclick="createProject()">+ مشروع</button>
    </div>
    <div id="statusMsg" class="msg"></div>
  </div>

  <div id="workspace" class="hidden">
    <div class="stats" id="statsGrid"></div>

    <div class="tabs">
      <button class="tab active" onclick="showTab('screen', this)">الفرز (Screening)</button>
      <button class="tab" onclick="showTab('import', this)">استيراد وتكرار</button>
      <button class="tab" onclick="showTab('prisma', this)">PRISMA 2020</button>
      <button class="tab" onclick="showTab('export', this)">تصدير</button>
    </div>

    <div id="tab-screen" class="card">
      <div class="row" style="margin-bottom:10px;">
        <select id="stageSelect" onchange="loadQueue()">
          <option value="ta">Title &amp; Abstract</option>
          <option value="ft">Full Text</option>
        </select>
        <input id="reviewerName" type="text" value="reviewer" placeholder="اسم المراجع" />
        <button class="sec" onclick="loadQueue()">تحديث</button>
      </div>
      <div id="screenBox">جاري التحميل...</div>
    </div>

    <div id="tab-import" class="card hidden">
      <h3 style="margin-top:0;">استيراد مراجع (RIS / BibTeX / PubMed / CSV / Excel)</h3>
      <div class="row" style="margin-bottom:12px;">
        <input id="refFile" type="file" />
        <input id="sourceDb" type="text" placeholder="المصدر (مثلاً PubMed / Scopus)" />
        <button onclick="uploadFile()">رفع واستيراد</button>
      </div>
      <hr style="border:0; border-top:1px solid var(--border); margin:14px 0;" />
      <h3 style="margin-top:0;">إزالة التكرارات تلقائياً (Deduplication)</h3>
      <button class="warn" onclick="runDedup()">فحص وحذف التكرارات المؤكدة</button>
    </div>

    <div id="tab-prisma" class="card hidden">
      <button class="sec" onclick="loadPrisma()" style="margin-bottom:10px;">تحديث مخطط PRISMA 2020</button>
      <div id="prismaBox"></div>
    </div>

    <div id="tab-export" class="card hidden">
      <h3 style="margin-top:0;">تصدير البيانات من الهاتف</h3>
      <div class="row">
        <button onclick="downloadExport('csv', 'included')">تصدير المقبولة (CSV)</button>
        <button class="sec" onclick="downloadExport('ris', 'included')">تصدير المقبولة (RIS)</button>
        <button class="sec" onclick="downloadExport('csv', 'all')">تصدير الكل (CSV)</button>
      </div>
    </div>
  </div>
</div>

<script>
let currentPid = null;
let queue = [];
let qIdx = 0;

function setMsg(t) { document.getElementById('statusMsg').textContent = t; }

async function loadProjects(selectId=null) {
  const res = await fetch('/api/projects');
  const data = await res.json();
  const sel = document.getElementById('projectSelect');
  sel.innerHTML = '';
  if (!data.projects.length) {
    sel.innerHTML = '<option value="">-- أنشئ مشروعاً أولاً --</option>';
    document.getElementById('workspace').classList.add('hidden');
    return;
  }
  for (const p of data.projects) {
    const opt = document.createElement('option');
    opt.value = p.id;
    opt.textContent = p.name;
    sel.appendChild(opt);
  }
  if (selectId) sel.value = String(selectId);
  currentPid = Number(sel.value);
  document.getElementById('workspace').classList.remove('hidden');
  await refreshAll();
}

async function createProject() {
  const name = document.getElementById('newProjName').value.trim();
  if (!name) return;
  const res = await fetch('/api/projects', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({name})
  });
  const data = await res.json();
  if (!res.ok) { setMsg(data.error || 'خطأ'); return; }
  document.getElementById('newProjName').value = '';
  setMsg('تم إنشاء المشروع بنجاح');
  await loadProjects(data.id);
}

async function selectProject() {
  const v = document.getElementById('projectSelect').value;
  if (!v) return;
  currentPid = Number(v);
  await refreshAll();
}

async function refreshAll() {
  if (!currentPid) return;
  const res = await fetch(`/api/projects/${currentPid}/summary`);
  const s = await res.json();
  document.getElementById('statsGrid').innerHTML = `
    <div class="stat"><b>${s.identified || 0}</b><span>المستوردة</span></div>
    <div class="stat"><b>${s.duplicates || 0}</b><span>المكررة</span></div>
    <div class="stat"><b>${s.screened || 0}</b><span>الفريدة</span></div>
    <div class="stat"><b>${s.sought || 0}</b><span>مقبول (TA)</span></div>
    <div class="stat"><b>${s.included || 0}</b><span>مقبول نهائي</span></div>
  `;
  await loadQueue();
}

async function uploadFile() {
  const inp = document.getElementById('refFile');
  if (!inp.files.length || !currentPid) return;
  const fd = new FormData();
  fd.append('file', inp.files[0]);
  fd.append('source_db', document.getElementById('sourceDb').value.trim());
  setMsg('جاري استيراد الملف...');
  const res = await fetch(`/api/projects/${currentPid}/import`, { method: 'POST', body: fd });
  const data = await res.json();
  setMsg(res.ok ? `تم استيراد ${data.added} مرجع بنجاح` : (data.error || 'فشل الاستيراد'));
  await refreshAll();
}

async function runDedup() {
  if (!currentPid) return;
  setMsg('جاري فحص التكرارات...');
  const res = await fetch(`/api/projects/${currentPid}/dedup`, { method: 'POST' });
  const data = await res.json();
  setMsg(`تم تحديد ${data.marked} تكرار مؤكد، و ${data.candidates} مرشح للمراجعة`);
  await refreshAll();
}

async function loadQueue() {
  if (!currentPid) return;
  const stage = document.getElementById('stageSelect').value;
  const res = await fetch(`/api/projects/${currentPid}/queue?stage=${stage}`);
  const data = await res.json();
  queue = data.records || [];
  qIdx = 0;
  renderCurrentRecord();
}

function renderCurrentRecord() {
  const box = document.getElementById('screenBox');
  if (!queue.length || qIdx >= queue.length) {
    box.innerHTML = '<p style="color:#94a3b8;">لا توجد مراجع متبقية للفرز في هذه المرحلة.</p>';
    return;
  }
  const r = queue[qIdx];
  box.innerHTML = `
    <div class="rec-meta">مرجع ${qIdx + 1} من ${queue.length} | ${r.year || ''} | ${r.journal || ''}</div>
    <div class="rec-title">${escapeHtml(r.title || '(بدون عنوان)')}</div>
    <div class="rec-meta">${escapeHtml(r.authors || '')}</div>
    <div class="rec-abs">${escapeHtml(r.abstract || 'لا يوجد ملخص')}</div>
    <div class="row" style="margin-bottom:8px;">
      <input id="exclReason" type="text" placeholder="سبب الاستبعاد (اختياري)" />
    </div>
    <div class="row">
      <button class="ok" onclick="decide(${r.id}, 'include')">قبول (Include)</button>
      <button class="bad" onclick="decide(${r.id}, 'exclude')">استبعاد (Exclude)</button>
      <button class="warn" onclick="decide(${r.id}, 'maybe')">ربما (Maybe)</button>
    </div>
  `;
}

async function decide(rid, decision) {
  const stage = document.getElementById('stageSelect').value;
  const reviewer = document.getElementById('reviewerName').value.trim() || 'reviewer';
  const reason = (document.getElementById('exclReason')?.value || '').trim();
  await fetch(`/api/records/${rid}/decision`, {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({stage, reviewer, decision, reason})
  });
  qIdx += 1;
  renderCurrentRecord();
  const res = await fetch(`/api/projects/${currentPid}/summary`);
  const s = await res.json();
  document.getElementById('statsGrid').innerHTML = `
    <div class="stat"><b>${s.identified || 0}</b><span>المستوردة</span></div>
    <div class="stat"><b>${s.duplicates || 0}</b><span>المكررة</span></div>
    <div class="stat"><b>${s.screened || 0}</b><span>الفريدة</span></div>
    <div class="stat"><b>${s.sought || 0}</b><span>مقبول (TA)</span></div>
    <div class="stat"><b>${s.included || 0}</b><span>مقبول نهائي</span></div>
  `;
}

async function loadPrisma() {
  if (!currentPid) return;
  const res = await fetch(`/api/projects/${currentPid}/prisma.svg`);
  document.getElementById('prismaBox').innerHTML = await res.text();
}

function downloadExport(fmt, scope) {
  if (!currentPid) return;
  window.location.href = `/api/projects/${currentPid}/export?format=${fmt}&scope=${scope}`;
}

function showTab(name, btn) {
  for (const el of document.querySelectorAll('[id^="tab-"]')) el.classList.add('hidden');
  document.getElementById('tab-' + name).classList.remove('hidden');
  for (const b of document.querySelectorAll('.tab')) b.classList.remove('active');
  btn.classList.add('active');
  if (name === 'prisma') loadPrisma();
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

loadProjects();
</script>
</body>
</html>
"""


@app.get("/health")
def health():
    return jsonify({"status": "ok"})


@app.get("/")
def index():
    return Response(HTML_UI, mimetype="text/html; charset=utf-8")


@app.get("/api/projects")
def api_list_projects():
    return jsonify({"projects": review_db.list_projects()})


@app.post("/api/projects")
def api_create_project():
    body = request.get_json(silent=True) or {}
    name = (body.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Project name is required"}), 400
    try:
        pid = review_db.create_project(name, body.get("description", ""))
        return jsonify({"id": pid, "name": name}), 201
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400


@app.get("/api/projects/<int:pid>/summary")
def api_summary(pid: int):
    counts = review_db.summary_counts(pid)
    return jsonify({k: int(v) if isinstance(v, (int, float)) else v for k, v in counts.items()})


@app.post("/api/projects/<int:pid>/import")
def api_import(pid: int):
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    f = request.files["file"]
    data = f.read()
    filename = f.filename or "upload.ris"
    source_db = request.form.get("source_db", "")
    records = biblio.parse_file(filename, data)
    added, skipped = review_db.add_records(pid, records, source_file=filename, source_db=source_db)
    return jsonify({"added": added, "skipped": skipped, "parsed": len(records)})


@app.post("/api/projects/<int:pid>/dedup")
def api_dedup(pid: int):
    df = review_db.records_df(pid, include_duplicates=False)
    if df.empty:
        return jsonify({"marked": 0, "candidates": 0})
    recs = df.to_dict(orient="records")
    pairs = dedup.find_duplicates(recs)
    certain = [p for p in pairs if p.certain]
    possible = [p for p in pairs if not p.certain]
    marked = 0
    for group in dedup.cluster(certain, len(recs)):
        keeper_idx = dedup.choose_keeper(recs, group)
        keeper_id = int(recs[keeper_idx]["id"])
        dup_ids = [int(recs[i]["id"]) for i in group if i != keeper_idx]
        if dup_ids:
            review_db.mark_duplicates(keeper_id, dup_ids, 95.0, "auto_dedup")
            marked += len(dup_ids)
    if possible:
        cand_rows = [
            (int(recs[p.i]["id"]), int(recs[p.j]["id"]), float(p.score), p.reason)
            for p in possible
        ]
        review_db.upsert_candidates(pid, cand_rows)
    return jsonify({"marked": marked, "candidates": len(possible)})


@app.get("/api/projects/<int:pid>/queue")
def api_queue(pid: int):
    stage = request.args.get("stage", "ta")
    pool = review_db.stage_pool(pid, stage)
    if pool.empty:
        return jsonify({"records": []})
    dec = review_db.decisions_df(pid, stage)
    decided_ids = set(dec["record_id"].tolist()) if not dec.empty else set()
    pending = pool[~pool["id"].isin(decided_ids)]
    cols = [c for c in ["id", "title", "abstract", "authors", "year", "journal", "doi"] if c in pending.columns]
    return jsonify({"records": pending[cols].fillna("").to_dict(orient="records")})


@app.post("/api/records/<int:rid>/decision")
def api_decision(rid: int):
    body = request.get_json(silent=True) or {}
    stage = body.get("stage", "ta")
    reviewer = body.get("reviewer", "reviewer")
    decision = body.get("decision", "maybe")
    reason = body.get("reason", "")
    review_db.set_decision(rid, stage, reviewer, decision, reason=reason)
    return jsonify({"ok": True})


@app.get("/api/projects/<int:pid>/prisma.svg")
def api_prisma(pid: int):
    counts = review_db.prisma_counts(pid)
    svg = prisma.render_svg(counts, variant="new_v1", lang="en")
    return Response(svg, mimetype="image/svg+xml")


@app.get("/api/projects/<int:pid>/export")
def api_export(pid: int):
    fmt = request.args.get("format", "csv").lower()
    scope = request.args.get("scope", "included").lower()
    all_unique = review_db.records_df(pid, include_duplicates=False)
    if scope == "included":
        st = review_db.stage_status(pid, "ta")
        keep_ids = set(st.loc[st["status"] == "include", "record_id"].tolist()) if not st.empty else set()
        df = all_unique[all_unique["id"].isin(keep_ids)]
    else:
        df = all_unique
    recs = df.fillna("").to_dict(orient="records") if not df.empty else []
    if fmt == "ris":
        content = biblio.to_ris(recs)
        return Response(
            content,
            mimetype="application/x-research-info-systems",
            headers={"Content-Disposition": f'attachment; filename="krinea_p{pid}.ris"'},
        )
    content = biblio.to_csv(recs)
    return Response(
        content,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="krinea_p{pid}.csv"'},
    )


def start_server(data_dir: str, port: int = 8765) -> None:
    db_file = Path(data_dir) / "review.db"
    review_db.configure(str(db_file))
    app.run(host="127.0.0.1", port=int(port), debug=False, use_reloader=False, threaded=True)


if __name__ == "__main__":
    start_server(os.environ.get("KRINEA_DATA_DIR", "./local_data"), 8765)
