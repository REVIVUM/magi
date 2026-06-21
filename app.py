#!/usr/bin/env python3
"""
MAGI — Motor de Avaliação e Geração Integrada
Orquestrador: Melchior → Balthasar → Casper
"""

import json
import logging
import os
import time

import requests
from flask import Flask, Response, jsonify, request

# ── Config ────────────────────────────────────────────────────
MELCHIOR_URL = os.getenv("MELCHIOR_URL", "http://melchior:8080/api/evaluate")
BALTHASAR_URL = os.getenv("BALTHASAR_URL", "http://balthasar:80/api/evaluate")
CASPER_URL = os.getenv("CASPER_URL", "http://casper:80/")
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
RETRY_DELAY = int(os.getenv("RETRY_DELAY", "2"))
PORT = int(os.getenv("MAGI_PORT", "9090"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ MAGI │ %(levelname)s │ %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("magi")

app = Flask(__name__)


# ── Helpers ───────────────────────────────────────────────────
def call_service(label: str, url: str, payload: dict) -> requests.Response:
    """Chama um serviço com retry automático."""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            log.info("→ %s  tentativa %d/%d  [%s]", label, attempt, MAX_RETRIES, url)
            resp = requests.post(url, json=payload, timeout=60)
            resp.raise_for_status()
            log.info("← %s  %d OK", label, resp.status_code)
            return resp
        except requests.RequestException as exc:
            log.warning("✗ %s  erro: %s", label, exc)
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY)
            else:
                raise RuntimeError(
                    f"{label} falhou após {MAX_RETRIES} tentativas: {exc}"
                ) from exc

# ── Respost ──────────────────────────────────────────────────
def extract_html(response) -> str | None:
    """Extrai HTML de qualquer resposta — raw ou JSON-wrapped."""
    content = response.text
    ct = response.headers.get("Content-Type", "")

    # HTML direto
    if "text/html" in ct:
        return content

    # JSON com campo de HTML dentro
    try:
        data = json.loads(content)
        if isinstance(data, dict):
            for key in ("html", "page", "output", "content", "body", "rendered", "result"):
                val = data.get(key)
                if isinstance(val, str) and "<" in val:
                    return val
            # Às vezes o JSON inteiro é uma string HTML
            if isinstance(data, str) and "<" in data:
                return data
    except (json.JSONDecodeError, TypeError):
        pass

    # Conteúdo raw que parece HTML
    stripped = content.strip()
    if stripped.startswith(("<!DOCTYPE", "<!doctype", "<html", "<HTML", "<head")):
        return content

    return None

    
# ── Rewrite de Paths ───────────────────────────────────────────────

def rewrite_asset_paths(html: str, prefix: str) -> str:
    """Redireciona caminhos absolutos de assets para o proxy do MAGI."""
    import re
    # src="/assets/..." e href="/assets/..."
    html = re.sub(
        r'((?:src|href)=["\'])/',
        r'\g<1>' + prefix.rstrip('/') + '/',
        html,
    )
    # url(/assets/...) em CSS inline
    html = re.sub(
        r'(url\(\s*["\']?)/',
        r'\g<1>' + prefix.rstrip('/') + '/',
        html,
    )
    return html

# ── Pipeline ──────────────────────────────────────────────────
@app.route("/api/pipeline", methods=["POST"])
@app.route("/api/evaluate", methods=["POST"])
def execute_pipeline():
    """Pipeline completo: Melchior → Balthasar → Casper"""
    body = request.get_json(force=True)
    trace = []
    t0 = time.time()

    # ── Etapa 1: Melchior ──
    try:
        log.info("═══ ETAPA 1/3  MELCHIOR — Avaliação Clínica ═══")
        t1 = time.time()
        r1 = call_service("Melchior", MELCHIOR_URL, body)
        out1 = r1.json()
        trace.append({
            "step": 1, "service": "Melchior",
            "status": "ok", "ms": round((time.time() - t1) * 1000),
        })
        log.info("[Melchior] resposta recebida (%d bytes)", len(r1.content))
    except Exception as e:
        trace.append({"step": 1, "service": "Melchior", "status": "error", "error": str(e)})
        log.error("MELCHIOR FALHOU: %s", e)
        return jsonify({"error": "Melchior falhou", "trace": trace}), 502

    # ── Etapa 2: Balthasar ──
    try:
        log.info("═══ ETAPA 2/3  BALTHASAR — Análise de Resposta ═══")
        t2 = time.time()
        r2 = call_service("Balthasar", BALTHASAR_URL, out1)
        out2 = r2.json()
        trace.append({
            "step": 2, "service": "Balthasar",
            "status": "ok", "ms": round((time.time() - t2) * 1000),
        })
        log.info("[Balthasar] resposta recebida (%d bytes)", len(r2.content))
    except Exception as e:
        trace.append({"step": 2, "service": "Balthasar", "status": "error", "error": str(e)})
        log.error("BALTHASAR FALHOU: %s", e)
        return jsonify({"error": "Balthasar falhou", "trace": trace}), 502

    # ── Etapa 3: Casper ──
    try:
        log.info("═══ ETAPA 3/3  CASPER — Geração de Interface ═══")
        t3 = time.time()
        r3 = call_service("Casper", CASPER_URL, out2)
        trace.append({
            "step": 3, "service": "Casper",
            "status": "ok", "ms": round((time.time() - t3) * 1000),
        })
        log.info("[Casper] interface recebida (%d bytes)", len(r3.content))
    except Exception as e:
        trace.append({"step": 3, "service": "Casper", "status": "error", "error": str(e)})
        log.error("CASPER FALHOU: %s", e)
        return jsonify({"error": "Casper falhou", "trace": trace}), 502

    # ── Renderiza resultado ───────────────────────────────────
    total_ms = round((time.time() - t0) * 1000)
    log.info("═══ PIPELINE COMPLETA em %dms ═══", total_ms)

    html = extract_html(r3)

    if html:
        html = html.replace('<head>', '<head>\n<base href="/casper/">', 1)

        log.info("[MAGI] HTML detectado — renderizando interface (%d bytes)", len(html))
        #html = rewrite_asset_paths(html, "/casper")   # opcional, mas mantido para caminhos absolutos
        return Response(
            html,
            status=200,
            content_type="text/html; charset=utf-8",
            headers={
                "X-MAGI-Trace": json.dumps(trace),
                "X-MAGI-Time-Ms": str(total_ms),
            },
        )

    # Fallback: resposta crua (JSON/texto)
    return Response(
        r3.content,
        status=200,
        content_type=r3.headers.get("Content-Type", "application/json"),
        headers={
            "X-MAGI-Trace": json.dumps(trace),
            "X-MAGI-Time-Ms": str(total_ms),
        },
    )


# ── Health ────────────────────────────────────────────────────
@app.route("/api/health")
def health():
    """Verifica saúde de todos os serviços do pipeline."""
    checks = {}
    endpoints = {
        "melchior": MELCHIOR_URL.replace("/evaluate", "/health"),
        "balthasar": BALTHASAR_URL.replace("/api/evaluate", "/health"),
        "casper": CASPER_URL.rstrip("/") + "/health.php",
    }
    for name, url in endpoints.items():
        try:
            r = requests.get(url, timeout=5)
            checks[name] = {"status": "up" if r.ok else "degraded", "code": r.status_code}
        except Exception:
            checks[name] = {"status": "down"}

    pipeline_ready = all(c["status"] == "up" for c in checks.values())
    code = 200 if pipeline_ready else 503
    return jsonify({"magi": "ok", "pipeline_ready": pipeline_ready, "services": checks}), code

# ── Proxy ───────────────────────────────────────────────────
@app.route("/casper/")
@app.route("/casper/<path:path>")
def proxy_casper(path=""):
    """Proxy de assets do Casper para o browser."""
    url = f"http://casper:80/{path}"
    try:
        r = requests.get(url, timeout=10)
        return Response(
            r.content,
            status=r.status_code,
            content_type=r.headers.get("Content-Type", "application/octet-stream"),
        )
    except Exception as e:
        log.error("[Proxy Casper] %s → %s", url, e)
        return Response("Asset not found", status=404)


# ── Dashboard ─────────────────────────────────────────────────
@app.route("/")
def dashboard():
    return DASHBOARD_HTML


DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>MAGI — Pipeline Orchestrator</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Syne:wght@400;700;800&family=JetBrains+Mono:wght@300;400;500;700&display=swap" rel="stylesheet">
<style>
*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
:root{
  --bg:#06060e;--surface:#0c0c18;--card:#111125;--border:#1a1a36;
  --accent:#ff2d55;--accent-dim:#ff2d5520;
  --purple:#8b5cf6;--purple-dim:#8b5cf620;
  --cyan:#06d6a0;--cyan-dim:#06d6a020;
  --text:#e4e4f0;--muted:#5c5c7e;
}
body{background:var(--bg);color:var(--text);font-family:'JetBrains Mono',monospace;min-height:100vh;line-height:1.6}
body::before{content:'';position:fixed;inset:0;background-image:url("data:image/svg+xml,%3Csvg viewBox='0 0 256 256' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='4' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='0.5'/%3E%3C/svg%3E");opacity:.03;pointer-events:none;z-index:9999}
.container{max-width:960px;margin:0 auto;padding:2rem 1.5rem}

/* Header */
.header{text-align:center;margin-bottom:3rem;animation:fadeIn .8s ease}
.header h1{font-family:'Syne',sans-serif;font-weight:800;font-size:3.5rem;letter-spacing:.15em;background:linear-gradient(135deg,var(--accent),var(--purple),var(--cyan));-webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text}
.header .sub{font-size:.7rem;color:var(--muted);letter-spacing:.35em;text-transform:uppercase;margin-top:.4rem}

/* Pipeline */
.pipeline{display:flex;align-items:center;justify-content:center;gap:0;margin-bottom:2.5rem;animation:fadeIn .8s ease .15s both}
.p-node{background:var(--card);border:1px solid var(--border);border-radius:8px;padding:1rem 1.5rem;text-align:center;min-width:170px;transition:border-color .3s,box-shadow .3s}
.p-node.active{border-color:var(--accent);box-shadow:0 0 24px var(--accent-dim)}
.p-node .sl{font-size:.55rem;color:var(--muted);letter-spacing:.2em;text-transform:uppercase}
.p-node .nm{font-family:'Syne',sans-serif;font-weight:700;font-size:1.05rem;margin:.2rem 0}
.p-node .ds{font-size:.6rem;color:var(--muted)}
.p-arrow{font-size:1.6rem;color:var(--border);padding:0 .7rem;transition:color .3s}
.p-arrow.active{color:var(--accent)}

/* Health */
.health-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:1rem;margin-bottom:2.5rem;animation:fadeIn .8s ease .3s both}
.h-card{background:var(--card);border:1px solid var(--border);border-radius:8px;padding:.9rem;display:flex;align-items:center;gap:.7rem}
.h-dot{width:10px;height:10px;border-radius:50%;background:var(--muted);flex-shrink:0;transition:background .3s,box-shadow .3s}
.h-dot.up{background:var(--cyan);box-shadow:0 0 8px var(--cyan-dim)}
.h-dot.down{background:var(--accent);box-shadow:0 0 8px var(--accent-dim)}
.h-card .lb{font-weight:500;font-size:.75rem}
.h-card .st{font-size:.6rem;color:var(--muted);margin-left:auto;text-transform:uppercase;letter-spacing:.1em}

/* Section */
.section-label{font-size:.6rem;color:var(--muted);letter-spacing:.25em;text-transform:uppercase;margin-bottom:1rem;padding-bottom:.5rem;border-bottom:1px solid var(--border)}

/* Form */
.form-area{margin-bottom:2rem;animation:fadeIn .8s ease .45s both}
textarea{width:100%;min-height:200px;background:var(--surface);border:1px solid var(--border);border-radius:6px;color:var(--text);font-family:'JetBrains Mono',monospace;font-size:.7rem;padding:1rem;resize:vertical;outline:none;transition:border-color .3s;line-height:1.7}
textarea:focus{border-color:var(--accent)}
.actions{display:flex;gap:.75rem;margin-top:1rem;align-items:center;flex-wrap:wrap}
.btn{font-family:'JetBrains Mono',monospace;font-weight:500;font-size:.7rem;padding:.6rem 1.4rem;border:1px solid var(--border);border-radius:6px;cursor:pointer;transition:all .25s;letter-spacing:.08em;text-transform:uppercase}
.btn-p{background:var(--accent);border-color:var(--accent);color:#fff}
.btn-p:hover{background:#e0264d;letter-spacing:.14em}
.btn-p:disabled{opacity:.5;cursor:not-allowed;letter-spacing:.08em}
.btn-g{background:transparent;color:var(--muted)}
.btn-g:hover{border-color:var(--muted);color:var(--text)}
.spinner{display:none;width:16px;height:16px;border:2px solid var(--border);border-top-color:var(--accent);border-radius:50%;animation:spin .8s linear infinite}
.spinner.vis{display:block}
.timing{font-size:.65rem;color:var(--muted);margin-left:auto}

/* Results */
.results-area{animation:fadeIn .8s ease .6s both}
.r-block{background:var(--surface);border:1px solid var(--border);border-radius:6px;overflow:hidden;margin-bottom:1rem}
.r-head{display:flex;align-items:center;gap:.75rem;padding:.7rem 1rem;background:var(--card);border-bottom:1px solid var(--border)}
.badge{font-size:.55rem;padding:.15rem .5rem;border-radius:3px;font-weight:700;letter-spacing:.1em;text-transform:uppercase}
.badge.ok{background:var(--cyan-dim);color:var(--cyan)}
.badge.err{background:var(--accent-dim);color:var(--accent)}
.badge.html{background:var(--purple-dim);color:var(--purple)}
.r-head .tt{font-weight:500;font-size:.75rem}
.r-head .tm{margin-left:auto;font-size:.6rem;color:var(--muted)}
.r-body{padding:1rem;max-height:500px;overflow:auto}
.r-body pre{font-family:'JetBrains Mono',monospace;font-size:.65rem;line-height:1.7;white-space:pre-wrap;word-break:break-word;color:var(--text)}
.r-body iframe{width:100%;min-height:500px;border:none;background:#fff;border-radius:4px}

@keyframes fadeIn{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:translateY(0)}}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.4}}
.pulse{animation:pulse 1.5s ease infinite}

@media(max-width:700px){
  .header h1{font-size:2.2rem}
  .pipeline{flex-direction:column}
  .p-arrow{transform:rotate(90deg);padding:.5rem 0}
  .health-grid{grid-template-columns:1fr}
  .p-node{min-width:100%}
}
</style>
</head>
<body>
<div class="container">
  <header class="header">
    <h1>M A G I</h1>
    <p class="sub">Motor de Avaliação &amp; Geração Integrada</p>
  </header>

  <section class="pipeline" id="pipeline">
    <div class="p-node" id="n-mel"><div class="sl">Etapa 01</div><div class="nm">Melchior</div><div class="ds">Avaliação Clínica</div></div>
    <div class="p-arrow" id="a1">→</div>
    <div class="p-node" id="n-bal"><div class="sl">Etapa 02</div><div class="nm">Balthasar</div><div class="ds">Análise de Resposta</div></div>
    <div class="p-arrow" id="a2">→</div>
    <div class="p-node" id="n-cas"><div class="sl">Etapa 03</div><div class="nm">Casper</div><div class="ds">Geração de Interface</div></div>
  </section>

  <section class="health-grid" id="hg">
    <div class="h-card"><div class="h-dot" id="d-mel"></div><span class="lb">Melchior</span><span class="st" id="s-mel">—</span></div>
    <div class="h-card"><div class="h-dot" id="d-bal"></div><span class="lb">Balthasar</span><span class="st" id="s-bal">—</span></div>
    <div class="h-card"><div class="h-dot" id="d-cas"></div><span class="lb">Casper</span><span class="st" id="s-cas">—</span></div>
  </section>

  <section class="form-area">
    <div class="section-label">Payload de Entrada</div>
    <textarea id="payload" spellcheck="false">{
  "patient": {
    "id": "pac-001",
    "name": "Maria Silva",
    "age": 65,
    "comorbidities": ["diabetes", "hipertensao", "obesidade"]
  },
  "observations": [
    {"type": "blood_pressure", "systolic_pa": 185, "diastolic_pa": 115},
    {"type": "glucose", "value": 280, "unit": "mg/dL"}
  ],
  "risks_noted": ["tosse_prolongada", "febre"]
}</textarea>
    <div class="actions">
      <button class="btn btn-p" id="btn-run" onclick="runPipeline()">Executar Pipeline</button>
      <button class="btn btn-g" onclick="checkHealth()">Verificar Serviços</button>
      <div class="spinner" id="spin"></div>
      <span class="timing" id="tm"></span>
    </div>
  </section>

  <section class="results-area">
    <div class="section-label">Resultado</div>
    <div id="res">
      <div style="color:var(--muted);font-size:.7rem;text-align:center;padding:2rem 0">
        Envie um payload para iniciar o pipeline.
      </div>
    </div>
  </section>
</div>

<script>
const MAP={melchior:'mel',balthasar:'bal',casper:'cas'};

async function checkHealth(){
  try{
    const r=await fetch('/api/health');
    const d=await r.json();
    for(const[name,abbr]of Object.entries(MAP)){
      const svc=d.services[name];
      const dot=document.getElementById('d-'+abbr);
      const st=document.getElementById('s-'+abbr);
      if(svc&&svc.status==='up'){dot.className='h-dot up';st.textContent='ONLINE';st.style.color='var(--cyan)'}
      else{dot.className='h-dot down';st.textContent=svc?svc.status.toUpperCase():'DOWN';st.style.color='var(--accent)'}
    }
  }catch(e){
    for(const abbr of Object.values(MAP)){
      document.getElementById('d-'+abbr).className='h-dot down';
      const st=document.getElementById('s-'+abbr);st.textContent='UNREACHABLE';st.style.color='var(--accent)';
    }
  }
}

function esc(s){return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')}

function traceHTML(trace){
  if(!trace||!trace.length)return '';
  const rows=trace.map(t=>{
    const c=t.status==='ok'?'var(--cyan)':'var(--accent)';
    const icon=t.status==='ok'?'●':'✗';
    const extra=t.ms?' — '+t.ms+'ms':'';
    const err=t.error?' — '+esc(t.error):'';
    return `<span style="color:${c}">${icon}</span> ${t.service}${extra}${err}`;
  }).join('\n');
  return `<div class="r-block"><div class="r-head"><span class="badge ok">TRACE</span><span class="tt">Pipeline Trace</span></div><div class="r-body"><pre>${rows}</pre></div></div>`;
}

async function runPipeline(){
  const btn=document.getElementById('btn-run');
  const spin=document.getElementById('spin');
  const tm=document.getElementById('tm');
  const res=document.getElementById('res');

  let payload;
  try{payload=JSON.parse(document.getElementById('payload').value)}
  catch(e){res.innerHTML=`<div class="r-block"><div class="r-body"><pre style="color:var(--accent)">JSON inválido: ${esc(e.message)}</pre></div></div>`;return}

  btn.disabled=true;spin.className='spinner vis';tm.textContent='';
  res.innerHTML='<div class="pulse" style="color:var(--muted);font-size:.7rem;text-align:center;padding:2rem 0">Executando pipeline…</div>';

  document.querySelectorAll('.p-node').forEach(n=>n.classList.remove('active'));
  document.querySelectorAll('.p-arrow').forEach(a=>a.classList.remove('active'));
  document.getElementById('n-mel').classList.add('active');

  const t0=Date.now();
  try{
    const r=await fetch('/api/pipeline',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    const ms=((Date.now()-t0)/1000).toFixed(2);
    tm.textContent=ms+'s';

    let trace=[];
    const th=r.headers.get('X-MAGI-Trace');
    if(th)try{trace=JSON.parse(th)}catch{}

    document.querySelectorAll('.p-node').forEach(n=>n.classList.add('active'));
    document.querySelectorAll('.p-arrow').forEach(a=>a.classList.add('active'));

    if(!r.ok){
      const txt=await r.text();let d;try{d=JSON.parse(txt)}catch{d={raw:txt}}
      res.innerHTML=traceHTML(trace)+`<div class="r-block"><div class="r-head"><span class="badge err">${r.status}</span><span class="tt">Erro no Pipeline</span></div><div class="r-body"><pre>${esc(typeof d==='string'?d:JSON.stringify(d,null,2))}</pre></div></div>`;
      return;
    }

    const ct = r.headers.get('Content-Type') || '';

    if (ct.includes('text/html')) {
        const html = await r.text();
        res.innerHTML = traceHTML(trace)
            + `<div class="r-block">`
            + `<div class="r-head">`
            + `<span class="badge html">HTML</span>`
            + `<span class="tt">Interface Gerada — Casper</span>`
            + `<span class="tm">${ms}s</span>`
            + `</div>`
            + `<div class="r-body"><iframe id="frame" srcdoc=""></iframe></div>`
            + `</div>`;
        const f = document.getElementById('frame');
        if (f) { f.srcdoc = html; }
    } else {
        const txt = await r.text();
        let fmt;
        try { fmt = JSON.stringify(JSON.parse(txt), null, 2); } catch { fmt = txt; }
        res.innerHTML = traceHTML(trace)
            + `<div class="r-block">`
            + `<div class="r-head">`
            + `<span class="badge ok">JSON</span>`
            + `<span class="tt">Resposta</span>`
            + `<span class="tm">${ms}s</span>`
            + `</div>`
            + `<div class="r-body"><pre>${esc(fmt)}</pre></div>`
            + `</div>`;
    }
  }catch(e){
    tm.textContent=((Date.now()-t0)/1000).toFixed(2)+'s';
    res.innerHTML=`<div class="r-block"><div class="r-head"><span class="badge err">ERRO</span><span class="tt">Falha na Execução</span></div><div class="r-body"><pre>${esc(e.message)}</pre></div></div>`;
  }finally{btn.disabled=false;spin.className='spinner'}
}

checkHealth();
setInterval(checkHealth,30000);
</script>
</body>
</html>"""


# ── Main ──────────────────────────────────────────────────────
if __name__ == "__main__":
    log.info("MAGI iniciando na porta %d", PORT)
    log.info("  Melchior  → %s", MELCHIOR_URL)
    log.info("  Balthasar → %s", BALTHASAR_URL)
    log.info("  Casper    → %s", CASPER_URL)
    app.run(
        host="0.0.0.0",
        port=PORT,
        debug=os.getenv("APP_DEBUG", "false").lower() == "true",
    )