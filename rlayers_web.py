#!/usr/bin/env python3
"""R-Layers local web UI.

Run from the project folder:  python3 rlayers_web.py
It opens http://127.0.0.1:8765 in the default browser.

On start-up it reads the system kernel and language, then decides whether the
interface needs translating. English is the source language, so no translation
is needed there. To add a language, drop locales/<code>.json next to this
script (same keys as STRINGS["en"]; missing keys fall back to English).
"""
import contextlib
import io
import json
import os
import platform
import locale
import re
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from background_jobs import BackgroundJobs
from layer import PackageAbstractionLayer
from storage import RegistryError
import app_runtime
from version import __version__

HOST, PORT = "127.0.0.1", 8765
TOKEN = secrets.token_urlsafe(16)
LOCK = threading.Lock()
RTL = {"ar", "he", "fa", "ur"}
layer = None
INIT_LOCK = threading.Lock()
jobs = None
JOBS_INIT_LOCK = threading.Lock()


def get_layer():
    global layer
    with INIT_LOCK:
        if layer is None:
            layer = PackageAbstractionLayer()
    return layer


def get_jobs():
    global jobs
    with JOBS_INIT_LOCK:
        manager = get_layer()
        if jobs is None or jobs.manager is not manager:
            jobs = BackgroundJobs(manager)
    return jobs


def shutdown_jobs():
    global jobs
    with JOBS_INIT_LOCK:
        current, jobs = jobs, None
    if current is not None:
        current.close(wait=True)

STRINGS = {
    "en": {
        "title": "R-Layers", "subtitle": "Package and app manager",
        "language": "Language", "auto": "System default",
        "kernel": "Kernel", "arch": "Architecture", "syslang": "System language",
        "translation": "Translation",
        "mode_none": "Source language (English), no translation needed",
        "mode_translated": "Available translation",
        "mode_fallback": "No translation for this language yet, showing English",
        "apps": "App catalog", "no_apps": "No apps registered.",
        "download": "Download source", "verify": "Verify source", "remove": "Remove source",
        "installed": "Installed", "not_installed": "Not detected", "verified": "Source verified",
        "source_downloaded": "Source downloaded", "no_source": "No source download",
        "launch": "Open app", "install": "Install", "scan": "Detect installed apps",
        "install_command": "Installation command", "manual_install": "Install manually on this platform, then link the executable.",
        "manager_missing": "Required package manager is unavailable:",
        "link": "Link existing app", "link_prompt": "Full path to the installed app executable:",
        "getting_started": "Start here", "getting_started_text": "Detect apps already installed on this computer. If one is missing, link its executable or view its installation command. Source downloads are optional.",
        "summary": "{installed} installed apps · {sources} source downloads", "version": "Version",
        "install_hint": "Install from a terminal: python rlayers.py install",
        "system_p": "Protected", "removable_p": "Removable",
        "locked_hint": "Protected source. Remove from a terminal with --force.",
        "confirm_remove": "Remove the managed source files for {n}?", "working": "Working:", "log_title": "Last result",
        "jobs_title": "Background source jobs", "job_queued": "Queued", "job_running": "Running",
        "job_succeeded": "Complete", "job_failed": "Failed", "job_cancelled": "Cancelled",
        "job_interrupted": "Interrupted", "cancel": "Cancel download", "cancel_requested": "Cancelling…",
        "job_error": "Details:",
    },
    "ar": {
        "title": "R-Layers", "subtitle": "مدير الحزم والتطبيقات",
        "language": "اللغة", "auto": "حسب النظام",
        "kernel": "النواة", "arch": "المعمارية", "syslang": "لغة النظام",
        "translation": "الترجمة",
        "mode_translated": "ترجمة متوفرة",
        "apps": "دليل التطبيقات", "no_apps": "لا توجد تطبيقات مسجّلة.",
        "download": "تنزيل المصدر", "verify": "فحص المصدر", "remove": "حذف المصدر",
        "installed": "مثبّت", "not_installed": "لم يُكتشف", "verified": "تم فحص المصدر",
        "source_downloaded": "المصدر منزّل", "no_source": "المصدر غير منزّل",
        "launch": "فتح التطبيق", "install": "تثبيت", "scan": "اكتشاف التطبيقات المثبّتة",
        "install_command": "عرض أمر التثبيت", "manual_install": "ثبّت التطبيق يدويًا لهذا النظام، ثم اربط ملف تشغيله.",
        "manager_missing": "مدير الحزم المطلوب غير متوفر:",
        "link": "ربط تطبيق موجود", "link_prompt": "المسار الكامل لملف تشغيل التطبيق المثبّت:",
        "getting_started": "ابدأ من هنا", "getting_started_text": "اكتشف التطبيقات المثبّتة على جهازك. إذا لم يظهر تطبيق، اربط ملف تشغيله أو اعرض أمر تثبيته. تنزيل الكود المصدري اختياري.",
        "summary": "التطبيقات المثبّتة: {installed} · المصادر المنزّلة: {sources}", "version": "الإصدار",
        "install_hint": "للتثبيت من الطرفية: python rlayers.py install",
        "system_p": "محمي", "removable_p": "قابل للحذف",
        "locked_hint": "المصدر محمي. حذفه من الطرفية يتطلب --force.",
        "confirm_remove": "حذف ملفات المصدر المُدارة لتطبيق {n}؟", "working": "جارٍ التنفيذ:", "log_title": "آخر نتيجة",
        "jobs_title": "مهام تنزيل وفحص المصادر", "job_queued": "في قائمة الانتظار", "job_running": "قيد التنفيذ",
        "job_succeeded": "اكتملت", "job_failed": "فشلت", "job_cancelled": "أُلغيت",
        "job_interrupted": "توقفت عند إغلاق الخادم", "cancel": "إلغاء التنزيل", "cancel_requested": "جارٍ الإلغاء…",
        "job_error": "التفاصيل:",
    },
}


def detect_system():
    raw = ""
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        if os.environ.get(var):
            raw = os.environ[var]
            break
    if not raw:
        raw = locale.getlocale()[0] or "en"
    code = re.split(r"[_\-.@]", raw.split(":")[0])[0].lower()
    if code in ("", "c", "posix"):
        code = "en"
    return {"kernel": platform.system(), "release": platform.release(),
            "machine": platform.machine(), "lang": code}


def load_strings(code):
    """Return (strings, mode): mode is none, translated or fallback."""
    if not re.fullmatch(r"[a-z]{2,3}", code):
        code = "en"
    strings = dict(STRINGS["en"])
    if code == "en":
        return strings, "none"
    table = dict(STRINGS.get(code, {}))
    extra = Path(__file__).resolve().parent / "locales" / f"{code}.json"
    if extra.exists():
        try:
            values = json.loads(extra.read_text(encoding="utf-8"))
            if isinstance(values, dict):
                table.update({key: value for key, value in values.items() if key in strings and isinstance(value, str)})
        except (OSError, ValueError):
            pass
    if not table:
        return strings, "fallback"
    strings.update(table)
    return strings, "translated"


def state(lang=""):
    system = detect_system()
    code = lang or system["lang"]
    if not re.fullmatch(r"[a-z]{2,3}", code):
        code = "en"
    strings, mode = load_strings(code)
    packages = get_layer().snapshot()
    apps = [{"name": n, "license": i.get("license", ""), "credit": i.get("credit_to", ""),
             "protection": i.get("protection", "removable"),
             "installed": bool(i.get("installed")), "verified": bool(i.get("verified")),
             "source_downloaded": bool(i.get("source_downloaded")),
             "executable": i.get("executable", ""),
             "installation": app_runtime.installation_status(n),
             "commit": (i.get("commit") or "")[:7]}
            for n, i in packages.items() if i.get("type") == "bundled_app"]
    return {"version": __version__, "system": system, "lang": code, "mode": mode, "rtl": code in RTL,
            "t": strings, "apps": apps, "jobs": get_jobs().snapshot()}


PAGE = r"""<!doctype html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>R-Layers</title>
<style>
:root{--ink:#17202A;--mute:#5B6673;--bg:#F2F4F7;--panel:#fff;--line:#D5DAE1;--acc:#0E7C86;--acc-ink:#fff;--bad:#B42318;--ok:#1B7F4B}
@media (prefers-color-scheme:dark){:root{--ink:#E4E8EC;--mute:#9AA5B1;--bg:#12171D;--panel:#1A2128;--line:#2C353F;--acc:#4FB3BF;--acc-ink:#0b1216;--bad:#F08A80;--ok:#5CC98C}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,"Segoe UI","Noto Sans","Noto Sans Arabic",sans-serif}
main{max-width:900px;margin:0 auto;padding:28px 16px 48px}
header{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap;margin-bottom:20px}
h1{margin:0;font-size:28px;letter-spacing:-.01em}
h2{font-size:15px;margin:24px 0 8px}
.sub{color:var(--mute);margin:2px 0 0}
select,button{font:inherit;color:inherit}
select{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:6px 10px}
.sys{display:flex;flex-wrap:wrap;gap:6px 28px;padding:12px 14px;background:var(--panel);border:1px solid var(--line);border-radius:6px}
.app{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.2fr);gap:8px 16px;align-items:center;background:var(--panel);border:1px solid var(--line);border-inline-start:5px solid var(--acc);padding:12px 14px;margin-bottom:8px;border-radius:6px}
.app.removable{border-inline-start:5px dashed var(--mute)}
.name{font-weight:600;font-size:16px}
.meta{color:var(--mute);font-size:13px}
.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.tag{font-size:12px;padding:1px 8px;border-radius:99px;border:1px solid var(--line)}
.tag.ok{color:var(--ok);border-color:var(--ok)}
button{border:1px solid var(--acc);background:transparent;color:var(--acc);border-radius:6px;padding:6px 14px;cursor:pointer}
button.primary{background:var(--acc);color:var(--acc-ink)}
button.danger{border-color:var(--bad);color:var(--bad)}
button:disabled{opacity:.5;cursor:wait}
button:focus-visible,select:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
.lock{color:var(--mute);font-size:13px;max-width:230px}
pre{direction:ltr;text-align:left;white-space:pre-wrap;background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:12px 14px;min-height:64px;margin:0}
.job{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:10px 12px;margin:0 0 8px}.job-top{display:flex;justify-content:space-between;gap:10px;align-items:center;flex-wrap:wrap}.job progress{width:min(100%,360px);height:12px;accent-color:var(--acc)}.job-error{color:var(--bad);white-space:pre-wrap;overflow-wrap:anywhere}
.guide{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:14px;margin-top:16px}
.guide h2{margin:0 0 6px}.guide p{margin:0 0 10px}#summary{margin:10px 0;color:var(--mute)}
@media (max-width:700px){.app{grid-template-columns:1fr}}
</style></head>
<body><main>
<header>
  <div><h1>R-Layers</h1><p class="sub" id="sub"></p></div>
  <label class="sub"><span id="lang-label"></span> <select id="lang"></select></label>
</header>
<div class="sys" id="sys"></div>
<section class="guide"><h2 id="guide-title"></h2><p id="guide-text"></p><button id="scan" class="primary"></button></section>
<h2 id="apps-title"></h2><p id="summary" aria-live="polite"></p><div id="list"></div>
<h2 id="jobs-title"></h2><div id="jobs" aria-live="polite"></div>
<h2 id="log-title"></h2><pre id="log"></pre>
</main>
<script>
const TOKEN="__TOKEN__";
let S, forced=new URLSearchParams(location.search).get("lang")||"", busy=false, loading=false, reloadPending=false, lastMainKey="", lastJobsKey="", pollTimer=null;
const $=id=>document.getElementById(id);
function el(tag,props,...kids){const e=document.createElement(tag);Object.assign(e,props||{});e.append(...kids);return e}
function btn(label,fn,cls,sourceApp=""){const b=el("button",{textContent:label,className:cls,onclick:fn});if(sourceApp)b.dataset.sourceApp=sourceApp.toLowerCase();return b}

function schedulePoll(){
  clearTimeout(pollTimer);
  const active=Boolean(S&&S.jobs&&S.jobs.some(j=>j.status==="queued"||j.status==="running"));
  pollTimer=setTimeout(()=>{if(!busy&&!document.hidden)load();else schedulePoll()},active?1000:5000);
}
async function load(){
  if(loading){reloadPending=true;return}
  loading=true;
  try{
    do{
      reloadPending=false;
      const r=await fetch("/api/state"+(forced?"?lang="+encodeURIComponent(forced):""));
      const d=await r.json();if(!r.ok)throw new Error(d.error||"Request failed");
      S=d;render();
    }while(reloadPending);
  }catch(e){$("log").textContent=String(e)}
  finally{loading=false;schedulePoll()}
}
function render(){
  const t=S.t, sys=S.system;
  const mainKey=JSON.stringify({v:S.version,sys,lang:S.lang,mode:S.mode,rtl:S.rtl,apps:S.apps,forced});
  const jobsKey=JSON.stringify({lang:S.lang,jobs:S.jobs});
  const mainChanged=mainKey!==lastMainKey;
  if(mainChanged){
    lastMainKey=mainKey;
    document.documentElement.lang=S.lang;
    document.documentElement.dir=S.rtl?"rtl":"ltr";
    document.title=t.title;
    $("sub").textContent=t.subtitle;
    $("lang-label").textContent=t.language;
    $("lang").replaceChildren(...[["",t.auto],["en","English"],["ar","العربية"]]
      .map(([v,l])=>el("option",{value:v,textContent:l,selected:v===forced})));
    const kv=(k,v)=>el("span",{},el("b",{textContent:k+": "}),v);
    $("sys").replaceChildren(kv(t.kernel,sys.kernel+" "+sys.release),kv(t.arch,sys.machine),
      kv(t.syslang,sys.lang),kv(t.translation,t["mode_"+S.mode]),kv(t.version,S.version));
    $("guide-title").textContent=t.getting_started;$("guide-text").textContent=t.getting_started_text;
    $("summary").textContent=t.summary.replace("{installed}",S.apps.filter(a=>a.installed).length).replace("{sources}",S.apps.filter(a=>a.source_downloaded).length);
    $("apps-title").textContent=t.apps;
    $("jobs-title").textContent=t.jobs_title;
    $("log-title").textContent=t.log_title;
    $("scan").textContent=t.scan;
    $("list").replaceChildren(...(S.apps.length?S.apps.map(row):[el("p",{className:"sub",textContent:t.no_apps})]));
  }
  if(mainChanged||jobsKey!==lastJobsKey){
    lastJobsKey=jobsKey;
    renderJobs();
  }
  updateButtons();
}
function row(a){
  const t=S.t, locked=a.protection==="system";
  const tags=[el("span",{className:"tag",textContent:a.license}),
              el("span",{className:"tag",textContent:a.installed?t.installed:t.not_installed}),
              el("span",{className:"tag",textContent:a.source_downloaded?t.source_downloaded:t.no_source})];
  if(a.verified)tags.push(el("span",{className:"tag ok",textContent:t.verified}));
  tags.push(el("span",{className:"meta",textContent:locked?t.system_p:t.removable_p}));
  if(a.commit)tags.push(el("span",{className:"meta",textContent:a.commit}));
  const acts=el("div",{className:"row"});
  if(a.installed)acts.append(btn(t.launch,()=>act("launch",a.name),"primary"));
  else{
    acts.append(btn(t.link,()=>{const path=prompt(t.link_prompt);if(path&&path.trim())act("link",a.name,path.trim())},""));
    if(a.installation.supported)acts.append(btn(t.install_command,()=>{
      $("log").textContent=(a.installation.available?"":t.manager_missing+" "+a.installation.manager+"\n")+t.install_hint+" "+JSON.stringify(a.name)
    },""));
    else acts.append(el("span",{className:"lock",textContent:t.manual_install}));
  }
  acts.append(a.source_downloaded?btn(t.verify,()=>act("verify",a.name),"",a.name):btn(t.download,()=>act("download",a.name),"",a.name));
  if(a.source_downloaded)acts.append(locked?el("span",{className:"lock",textContent:t.locked_hint}):btn(t.remove,()=>act("remove",a.name),"danger",a.name));
  return el("div",{className:"app "+(locked?"system":"removable")},
    el("div",{},el("div",{className:"name",textContent:a.name}),el("div",{className:"meta",textContent:a.credit}),el("div",{className:"row"},...tags)),acts);
}
function updateButtons(){
  const activeApps=new Set((S&&S.jobs||[]).filter(j=>j.status==="queued"||j.status==="running").map(j=>j.name.toLowerCase()));
  $("scan").disabled=busy;
  document.querySelectorAll("#list button").forEach(b=>{
    const app=b.dataset.sourceApp||"";
    b.disabled=busy||(Boolean(app)&&activeApps.has(app));
  });
}
function renderJobs(){
  const t=S.t;
  const cards=S.jobs.map(j=>{
    const title=el("div",{className:"job-top"},
      el("b",{textContent:j.name+" · "+(j.action==="download"?t.download:t.verify)}),
      el("span",{className:"tag",textContent:t["job_"+j.status]||j.status}));
    const card=el("div",{className:"job"},title,el("div",{className:"meta",textContent:jobMessage(j)}),
      el("progress",{max:100,value:j.progress==null?0:j.progress}));
    if(j.error)card.append(el("div",{className:"job-error",textContent:t.job_error+" "+j.error}));
    if((j.status==="running"||j.status==="queued")&&j.action==="download"){
      const cancel=btn(j.cancel_requested?t.cancel_requested:t.cancel,()=>cancelJob(j.id),"danger");
      cancel.disabled=Boolean(j.cancel_requested);card.append(cancel);
    }
    return card;
  });
  $("jobs").replaceChildren(...cards);
}
function jobMessage(job){
  const raw=job.message||"";
  if(S.lang!=="ar")return raw;
  const fixed={
    "Waiting for the current job to finish.":"بانتظار انتهاء المهمة الحالية.","Starting.":"جارٍ بدء المهمة.",
    "Connecting to GitHub":"جارٍ الاتصال بـ GitHub","Receiving repository data from GitHub":"جارٍ استلام بيانات المستودع من GitHub",
    "Recording the downloaded commit":"جارٍ تسجيل نسخة التنزيل","Download complete.":"اكتمل تنزيل المصدر.",
    "Verify complete.":"اكتمل فحص المصدر.","Download failed.":"فشل تنزيل المصدر.","Verify failed.":"فشل فحص المصدر.",
    "Checking the managed repository":"جارٍ التحقق من مستودع المصدر","Checking the recorded commit":"جارٍ فحص النسخة المسجلة",
    "Checking tracked files and index flags":"جارٍ فحص الملفات وإعدادات Git","Checking Git object integrity":"جارٍ فحص سلامة بيانات Git",
    "Source verification complete":"اكتمل فحص المصدر","Cancelled before starting.":"أُلغيت قبل البدء.",
    "Cancelled. Temporary download files were cleaned up.":"أُلغيت المهمة وحُذف المجلد المؤقت.",
    "The web server stopped before this job finished.":"توقف الخادم قبل اكتمال المهمة.",
    "Cancelling download…":"جارٍ إلغاء التنزيل…"
  };
  if(fixed[raw])return fixed[raw];
  if(raw.startsWith("Preparing download for "))return "جارٍ تجهيز تنزيل "+raw.slice("Preparing download for ".length);
  const match=raw.match(/^Git (enumerating|counting|compressing|receiving|resolving) objects: (\d+)%$/i);
  if(match){
    const stage={enumerating:"حصر",counting:"عدّ",compressing:"ضغط",receiving:"استلام",resolving:"معالجة"}[match[1].toLowerCase()];
    return "Git — "+stage+" العناصر: "+match[2]+"٪";
  }
  return raw;
}
async function act(action,name,executable=""){
  if(busy||!S)return;
  if(action==="download"||action==="verify")return startJob(action,name);
  if(action==="remove"&&!confirm(S.t.confirm_remove.replace("{n}",name)))return;
  busy=true;document.querySelectorAll("button").forEach(b=>b.disabled=true);
  $("log").textContent=S.t.working+" "+action+" "+name;
  try{
    const r=await fetch("/api/action",{method:"POST",headers:{"Content-Type":"application/json","X-Token":TOKEN},
      body:JSON.stringify({action,name,executable})});
    const d=await r.json();$("log").textContent=d.log||d.error||"";
  }catch(e){$("log").textContent=String(e)}
  busy=false;updateButtons();await load();
}
async function startJob(action,name){
  if(busy||!S)return;
  try{
    const r=await fetch("/api/jobs",{method:"POST",headers:{"Content-Type":"application/json","X-Token":TOKEN},
      body:JSON.stringify({action,name})});
    const d=await r.json();if(!r.ok)throw new Error(d.error||"Request failed");
    $("log").textContent=d.job.message||"";await load();
  }catch(e){$("log").textContent=String(e)}
}
async function cancelJob(id){
  try{
    const r=await fetch("/api/jobs/"+encodeURIComponent(id)+"/cancel",{method:"POST",headers:{"X-Token":TOKEN}});
    const d=await r.json();if(!r.ok)throw new Error(d.error||"Request failed");await load();
  }catch(e){$("log").textContent=String(e)}
}
$("lang").onchange=e=>{forced=e.target.value;load()};
$("scan").onclick=()=>act("scan","");
document.addEventListener("visibilitychange",()=>{if(!document.hidden&&!busy)load()});
load();
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _local(self):
        return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")

    def do_GET(self):
        if not self._local():
            return self._send(403, "forbidden", "text/plain")
        url = urlparse(self.path)
        if url.path == "/":
            return self._send(200, PAGE.replace("__TOKEN__", TOKEN), "text/html; charset=utf-8")
        if url.path == "/api/state":
            lang = parse_qs(url.query).get("lang", [""])[0][:8]
            try:
                return self._send(200, json.dumps(state(lang), ensure_ascii=False))
            except (RegistryError, OSError, ValueError) as exc:
                return self._send(503, json.dumps({"error": str(exc)}))
        self._send(404, "not found", "text/plain")

    def do_POST(self):
        if not self._local() or self.headers.get("X-Token") != TOKEN:
            return self._send(403, json.dumps({"error": "forbidden"}))
        origin = self.headers.get("Origin")
        if origin and origin not in (f"http://127.0.0.1:{self.server.server_port}", f"http://localhost:{self.server.server_port}"):
            return self._send(403, json.dumps({"error": "forbidden origin"}))
        path = urlparse(self.path).path
        cancel_match = re.fullmatch(r"/api/jobs/([0-9a-f]{32})/cancel", path)
        if path not in ("/api/action", "/api/jobs") and not cancel_match:
            return self._send(404, json.dumps({"error": "not found"}))
        if cancel_match:
            if not LOCK.acquire(blocking=False):
                return self._send(409, json.dumps({"error": "another browser action is busy"}))
            try:
                try:
                    job = get_jobs().cancel(cancel_match.group(1))
                    return self._send(200, json.dumps({"ok": True, "job": job}, ensure_ascii=False))
                except KeyError as exc:
                    return self._send(404, json.dumps({"error": str(exc)}))
                except ValueError as exc:
                    return self._send(400, json.dumps({"error": str(exc)}, ensure_ascii=False))
            finally:
                LOCK.release()
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 4096:
                return self._send(413, json.dumps({"error": "request body must be 1 to 4096 bytes"}))
            req = json.loads(self.rfile.read(size))
            action, name = req["action"], req["name"]
            if not isinstance(action, str) or not isinstance(name, str):
                raise ValueError("action and name must be strings")
            executable = req.get("executable", "")
            if not isinstance(executable, str):
                raise ValueError("executable must be a string")
        except (ValueError, KeyError, TypeError):
            return self._send(400, json.dumps({"error": "bad request"}))
        try:
            manager = get_layer()
        except (RegistryError, OSError, ValueError) as exc:
            return self._send(503, json.dumps({"error": str(exc)}))
        if path == "/api/jobs":
            if not LOCK.acquire(blocking=False):
                return self._send(409, json.dumps({"error": "another browser action is busy"}))
            try:
                try:
                    job = get_jobs().submit(action, name)
                    return self._send(202, json.dumps({"ok": True, "job": job}, ensure_ascii=False))
                except (ValueError, OSError) as exc:
                    return self._send(400, json.dumps({"error": str(exc)}, ensure_ascii=False))
            finally:
                LOCK.release()
        funcs = {"remove": manager.remove_app, "launch": manager.launch_app,
                 "scan": manager.scan_apps, "link": manager.link_app}
        buf = io.StringIO()
        if action not in funcs:
            reason = "Use /api/jobs for source downloads and checks." if action in ("download", "verify") else "unknown action"
            return self._send(400, json.dumps({"error": reason}))
        if not LOCK.acquire(blocking=False):
            return self._send(409, json.dumps({"error": "another browser action is busy"}))
        try:
            if action == "remove" and get_jobs().has_active_for(name):
                return self._send(409, json.dumps({"error": "a background source job is active for this app"}))
            with contextlib.redirect_stdout(buf):
                try:
                    if action == "scan":
                        ok = funcs[action]()
                    elif action == "link":
                        ok = funcs[action](name, executable)
                    else:
                        ok = funcs[action](name)
                except Exception as exc:  # report instead of crashing the server
                    ok = False
                    print(f"Error: {exc}")
        finally:
            LOCK.release()
        self._send(200 if ok else 400, json.dumps({"ok": bool(ok), "log": buf.getvalue().strip()}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        get_layer()
        with ThreadingHTTPServer((HOST, PORT), Handler) as server:
            url = f"http://{HOST}:{PORT}"
            print(f"R-Layers UI running at {url} (Ctrl+C to stop)")
            timer = threading.Timer(0.5, lambda: webbrowser.open(url))
            timer.daemon = True
            timer.start()
            server.serve_forever()
    except KeyboardInterrupt:
        print()
    except (OSError, RegistryError, ValueError) as exc:
        print(f"Error: {exc}")
        raise SystemExit(1)
    finally:
        shutdown_jobs()

