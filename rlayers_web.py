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
from interfaces import get_active_interface, list_interfaces, set_active_interface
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
        "install_hint": "python rlayers.py install",
        "system_p": "Protected", "removable_p": "Removable",
        "locked_hint": "Protected source. Remove from a terminal with --force.",
        "confirm_remove": "Remove the managed source files for {n}?", "working": "Working:", "log_title": "Last result",
        "jobs_title": "Background source jobs", "job_queued": "Queued", "job_running": "Running",
        "job_succeeded": "Complete", "job_failed": "Failed", "job_cancelled": "Cancelled",
        "job_interrupted": "Interrupted", "cancel": "Cancel download", "cancel_requested": "Cancelling…",
        "job_error": "Details:",
        "search": "Search apps…", "filter_all": "All", "filter_installed": "Installed",
        "filter_sources": "With source", "no_matches": "No matching apps.",
        "sys_info": "System details", "copy": "Copy", "copied": "Copied",
        "close": "Close", "save": "Link", "cancel_btn": "Cancel",
        "path_placeholder": "e.g. D:\\Apps\\Firefox\\firefox.exe",
        "native_cmd": "Native command", "theme": "Toggle theme",
        "filter_interfaces": "System interfaces", "iface_active": "Active",
        "iface_builtin": "Built-in", "iface_available": "Available",
        "iface_unavailable": "Not installed", "iface_linux_only": "Linux only",
        "iface_set_default": "Set default", "iface_launch_cmd": "Launch shell command",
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
        "install_command": "أمر التثبيت", "manual_install": "تثبيت يدوي على هذا النظام ثم ربط الملف.",
        "manager_missing": "مدير الحزم المطلوب غير متوفر:",
        "link": "ربط تطبيق موجود", "link_prompt": "المسار الكامل لملف تشغيل التطبيق المثبّت:",
        "getting_started": "ابدأ من هنا", "getting_started_text": "اكتشف التطبيقات المثبّتة على جهازك. إذا لم يظهر تطبيق، اربط ملف تشغيله أو اعرض أمر تثبيته. تنزيل الكود المصدري اختياري.",
        "summary": "المثبّتة: {installed} · المصادر: {sources}", "version": "الإصدار",
        "install_hint": "python rlayers.py install",
        "system_p": "محمي", "removable_p": "قابل للحذف",
        "locked_hint": "مصدر محمي (حذفه يتطلب \u2066--force\u2069 من الطرفية)",
        "confirm_remove": "حذف ملفات المصدر المُدارة لتطبيق {n}؟", "working": "جارٍ التنفيذ:", "log_title": "آخر نتيجة",
        "jobs_title": "مهام الخلفية", "job_queued": "في الانتظار", "job_running": "قيد التنفيذ",
        "job_succeeded": "اكتملت", "job_failed": "فشلت", "job_cancelled": "أُلغيت",
        "job_interrupted": "توقفت عند إغلاق الخادم", "cancel": "إلغاء التنزيل", "cancel_requested": "جارٍ الإلغاء…",
        "job_error": "التفاصيل:",
        "search": "ابحث عن تطبيق…", "filter_all": "الكل", "filter_installed": "المثبّتة",
        "filter_sources": "بمصدر منزّل", "no_matches": "لا توجد تطبيقات مطابقة.",
        "sys_info": "معلومات النظام", "copy": "نسخ", "copied": "تم النسخ",
        "close": "إغلاق", "save": "ربط", "cancel_btn": "إلغاء",
        "path_placeholder": "مثال: D:\\Apps\\Firefox\\firefox.exe",
        "native_cmd": "أمر مدير الحزم المباشر", "theme": "تبديل المظهر",
        "filter_interfaces": "واجهات النظام", "iface_active": "نشطة",
        "iface_builtin": "مدمجة", "iface_available": "متوفرة",
        "iface_unavailable": "غير مثبّتة", "iface_linux_only": "للينكس فقط",
        "iface_set_default": "تعيين كافتراضية", "iface_launch_cmd": "أمر تشغيل الواجهة",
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
    manager = get_layer()
    packages = manager.snapshot()
    apps = [{"name": n, "license": i.get("license", ""), "credit": i.get("credit_to", ""),
             "protection": i.get("protection", "removable"),
             "installed": bool(i.get("installed")), "verified": bool(i.get("verified")),
             "source_downloaded": bool(i.get("source_downloaded")),
             "executable": i.get("executable", ""),
             "installation": app_runtime.installation_status(n),
             "commit": (i.get("commit") or "")[:7]}
            for n, i in packages.items() if i.get("type") == "bundled_app"]
    return {"version": __version__, "system": system, "lang": code, "mode": mode, "rtl": code in RTL,
            "t": strings, "apps": apps, "jobs": get_jobs().snapshot(),
            "active_interface": get_active_interface(manager.cache_dir),
            "interfaces": list_interfaces(manager.cache_dir)}


PAGE = r"""<!doctype html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>R-Layers</title>
<style>
:root{
  --bg:#F6F8FA;--panel:#FFFFFF;--panel-2:#F0F3F6;--ink:#131B23;--mute:#5C6875;
  --line:#E2E7ED;--acc:#0E7C86;--acc-h:#0A636B;--acc-soft:rgba(14,124,134,.10);--acc-ink:#FFFFFF;
  --ok:#16794B;--ok-soft:rgba(22,121,75,.11);--bad:#C03221;--bad-soft:rgba(192,50,33,.10);
  --shadow:0 1px 2px rgba(16,24,40,.05),0 1px 3px rgba(16,24,40,.04);--r:12px
}
@media (prefers-color-scheme:dark){
  :root:not([data-theme="light"]){
    --bg:#0E1318;--panel:#151C24;--panel-2:#1C2530;--ink:#E8EDF2;--mute:#8D9AA8;
    --line:#25303D;--acc:#45B8C4;--acc-h:#64CAD4;--acc-soft:rgba(69,184,196,.13);--acc-ink:#071316;
    --ok:#52C98A;--ok-soft:rgba(82,201,138,.14);--bad:#F28B82;--bad-soft:rgba(242,139,130,.14);
    --shadow:0 1px 2px rgba(0,0,0,.35)
  }
}
:root[data-theme="dark"]{
  --bg:#0E1318;--panel:#151C24;--panel-2:#1C2530;--ink:#E8EDF2;--mute:#8D9AA8;
  --line:#25303D;--acc:#45B8C4;--acc-h:#64CAD4;--acc-soft:rgba(69,184,196,.13);--acc-ink:#071316;
  --ok:#52C98A;--ok-soft:rgba(82,201,138,.14);--bad:#F28B82;--bad-soft:rgba(242,139,130,.14);
  --shadow:0 1px 2px rgba(0,0,0,.35)
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14.5px/1.55 system-ui,-apple-system,"Segoe UI","Noto Sans","Noto Sans Arabic",sans-serif;-webkit-font-smoothing:antialiased}
main{max-width:960px;margin:0 auto;padding:24px 16px 56px}
.topbar{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:20px}
.brand{display:flex;align-items:center;gap:11px}
.logo{width:36px;height:36px;border-radius:10px;background:var(--acc-soft);color:var(--acc);display:grid;place-items:center;flex:0 0 auto}
.brand h1{margin:0;font-size:20px;line-height:1.2;letter-spacing:-.01em;display:flex;align-items:center;gap:8px}
.ver{font-size:11.5px;font-weight:600;padding:2px 8px;border-radius:99px;background:var(--panel-2);color:var(--mute);border:1px solid var(--line)}
.sub{color:var(--mute);font-size:13px;margin:2px 0 0}
.controls{display:flex;align-items:center;gap:8px}
select,button,input{font:inherit;color:inherit}
select,input{background:var(--panel);border:1px solid var(--line);border-radius:9px;padding:7px 11px;transition:border-color .15s}
select:hover,input:hover{border-color:var(--mute)}
.icon-btn{width:36px;height:36px;padding:0;display:grid;place-items:center;border-radius:9px;border:1px solid var(--line);background:var(--panel);color:var(--mute)}
.icon-btn:hover{color:var(--ink);border-color:var(--mute);background:var(--panel-2)}
.hero{display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap;background:var(--panel);border:1px solid var(--line);border-radius:var(--r);padding:16px 18px;box-shadow:var(--shadow);margin-bottom:16px}
.hero-copy{min-width:220px;flex:1}
.hero-stat{font-weight:600;font-size:15px;margin:0}
.hero-hint{color:var(--mute);font-size:13px;margin:3px 0 0}
.toolbar{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin:14px 0}
.pills{display:flex;gap:6px;flex-wrap:wrap}
.pill{border:1px solid var(--line);background:var(--panel);color:var(--mute);border-radius:99px;padding:5px 12px;font-size:13px;cursor:pointer;transition:.15s}
.pill:hover{color:var(--ink);border-color:var(--mute)}
.pill.active{background:var(--acc-soft);color:var(--acc);border-color:var(--acc);font-weight:600}
.search{min-width:210px;flex:0 1 260px;padding:6px 12px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(410px,1fr));gap:12px}
.app{display:flex;flex-direction:column;gap:12px;background:var(--panel);border:1px solid var(--line);border-radius:var(--r);padding:15px 16px;box-shadow:var(--shadow);transition:border-color .15s}
.app:hover{border-color:var(--acc)}
.app-head{display:flex;justify-content:space-between;align-items:flex-start;gap:10px}
.app-title{display:flex;align-items:center;gap:8px;font-weight:600;font-size:16px}
.dot{width:8px;height:8px;border-radius:50%;background:var(--line);flex:0 0 auto}
.dot.on{background:var(--ok);box-shadow:0 0 0 3px var(--ok-soft)}
.meta{color:var(--mute);font-size:12.5px}
.tags{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.tag{font-size:11.5px;padding:2px 8px;border-radius:99px;background:var(--panel-2);color:var(--mute);border:1px solid transparent}
.tag.ok{background:var(--ok-soft);color:var(--ok);font-weight:500}
.tag.acc{background:var(--acc-soft);color:var(--acc);font-weight:500}
.actions{display:flex;gap:7px;flex-wrap:wrap;align-items:center;padding-top:10px;border-top:1px solid var(--line);margin-top:auto}
.actions .spacer{flex:1}
button{border:1px solid var(--line);background:var(--panel);color:var(--ink);border-radius:8px;padding:6px 12px;font-size:13px;font-weight:500;cursor:pointer;transition:.15s}
button:hover:not(:disabled){background:var(--panel-2);border-color:var(--mute)}
button.primary{background:var(--acc);border-color:var(--acc);color:var(--acc-ink)}
button.primary:hover:not(:disabled){background:var(--acc-h);border-color:var(--acc-h)}
button.ghost{background:transparent;border-color:transparent;color:var(--mute);padding:6px 9px}
button.ghost:hover:not(:disabled){background:var(--panel-2);color:var(--ink);border-color:transparent}
button.danger{border-color:transparent;background:var(--bad-soft);color:var(--bad)}
button.danger:hover:not(:disabled){border-color:var(--bad)}
button:disabled{opacity:.48;cursor:not-allowed}
button:focus-visible,select:focus-visible,input:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
.lock{color:var(--mute);font-size:12px}
.section-h{font-size:13.5px;font-weight:600;color:var(--mute);margin:22px 0 8px;display:flex;align-items:center;gap:8px}
.jobs-wrap[hidden]{display:none}
.job{background:var(--panel);border:1px solid var(--line);border-radius:var(--r);padding:12px 14px;margin-bottom:8px;box-shadow:var(--shadow)}
.job-top{display:flex;justify-content:space-between;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:6px}
.job-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-top:6px}
.job progress{flex:1;min-width:160px;height:8px;accent-color:var(--acc);border-radius:99px}
.job-error{color:var(--bad);background:var(--bad-soft);border-radius:8px;padding:8px 10px;margin-top:8px;font-size:12.5px;white-space:pre-wrap;overflow-wrap:anywhere}
details.box{background:var(--panel);border:1px solid var(--line);border-radius:var(--r);margin-top:12px;overflow:hidden}
details.box summary{cursor:pointer;padding:11px 14px;font-size:13.5px;font-weight:600;color:var(--mute);list-style:none;display:flex;justify-content:space-between;align-items:center}
details.box summary::-webkit-details-marker{display:none}
details.box summary::after{content:"▾";font-size:12px;transition:transform .15s}
details.box[open] summary::after{transform:rotate(180deg)}
details.box .box-body{padding:0 14px 14px}
.sys{display:flex;flex-wrap:wrap;gap:8px 22px;font-size:13px;color:var(--mute)}
.sys b{color:var(--ink);font-weight:600}
pre{direction:ltr;text-align:left;white-space:pre-wrap;overflow-wrap:anywhere;background:var(--panel-2);border:1px solid var(--line);border-radius:8px;padding:10px 12px;margin:0;font:12.5px/1.5 ui-monospace,SFMono-Regular,Consolas,monospace;min-height:42px}
dialog{border:1px solid var(--line);border-radius:14px;background:var(--panel);color:var(--ink);padding:18px 20px;max-width:480px;width:calc(100% - 32px);box-shadow:0 20px 50px rgba(0,0,0,.25)}
dialog::backdrop{background:rgba(10,15,20,.45);backdrop-filter:blur(2px)}
dialog h3{margin:0 0 6px;font-size:16px}
dialog p{margin:0 0 12px;color:var(--mute);font-size:13px}
dialog input{width:100%;margin-bottom:14px;direction:ltr}
.dlg-acts{display:flex;justify-content:flex-end;gap:8px;margin-top:14px}
.cmd-block{margin-bottom:10px}
.cmd-label{font-size:12px;color:var(--mute);margin-bottom:4px;display:flex;justify-content:space-between;align-items:center}
.warn{color:var(--bad);background:var(--bad-soft);padding:8px 10px;border-radius:8px;font-size:12.5px;margin-bottom:10px}
.empty{grid-column:1/-1;text-align:center;padding:28px;color:var(--mute);background:var(--panel);border:1px dashed var(--line);border-radius:var(--r)}
@media (max-width:640px){.grid{grid-template-columns:1fr}.search{flex:1 1 100%}}
</style></head>
<body><main>
<header class="topbar">
  <div class="brand">
    <div class="logo" aria-hidden="true">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>
    </div>
    <div>
      <h1><span>R-Layers</span><span class="ver" id="ver"></span></h1>
      <p class="sub" id="sub"></p>
    </div>
  </div>
  <div class="controls">
    <select id="lang" aria-label="Language"></select>
    <button id="theme" class="icon-btn" type="button" aria-label="Toggle theme">◐</button>
  </div>
</header>

<section class="hero">
  <div class="hero-copy">
    <p class="hero-stat" id="summary" aria-live="polite"></p>
    <p class="hero-hint" id="guide-text"></p>
  </div>
  <button id="scan" class="primary" type="button"></button>
</section>

<div class="toolbar">
  <div class="pills" id="filters"></div>
  <input id="search" class="search" type="search" autocomplete="off">
</div>

<div class="grid" id="list"></div>

<section class="jobs-wrap" id="jobs-wrap" hidden>
  <h2 class="section-h" id="jobs-title"></h2>
  <div id="jobs" aria-live="polite"></div>
</section>

<details class="box" id="log-box">
  <summary id="log-title"></summary>
  <div class="box-body"><pre id="log"></pre></div>
</details>

<details class="box" id="sys-box">
  <summary id="sys-title"></summary>
  <div class="box-body"><div class="sys" id="sys"></div></div>
</details>

<dialog id="link-dlg">
  <form method="dialog" id="link-form">
    <h3 id="link-title"></h3>
    <p id="link-desc"></p>
    <input id="link-input" type="text" required>
    <div class="dlg-acts">
      <button type="button" id="link-cancel"></button>
      <button type="submit" class="primary" id="link-save"></button>
    </div>
  </form>
</dialog>

<dialog id="cmd-dlg">
  <h3 id="cmd-title"></h3>
  <div id="cmd-warn" class="warn" hidden></div>
  <div id="cmd-body"></div>
  <div class="dlg-acts"><button type="button" class="primary" id="cmd-close"></button></div>
</dialog>
</main>
<script>
const TOKEN="__TOKEN__";
let S, forced=new URLSearchParams(location.search).get("lang")||"", filter="all", query="", linkTarget="";
let busy=false, loading=false, reloadPending=false, lastMainKey="", lastJobsKey="", pollTimer=null;
const $=id=>document.getElementById(id);
function el(tag,props,...kids){const e=document.createElement(tag);Object.assign(e,props||{});e.append(...kids);return e}
function btn(label,fn,cls="",sourceApp=""){const b=el("button",{type:"button",textContent:label,className:cls,onclick:fn});if(sourceApp)b.dataset.sourceApp=sourceApp.toLowerCase();return b}

(function initTheme(){
  const saved=localStorage.getItem("rlayers-theme");
  if(saved==="dark"||saved==="light")document.documentElement.dataset.theme=saved;
  $("theme").onclick=()=>{
    const dark=document.documentElement.dataset.theme==="dark"||(!document.documentElement.dataset.theme&&matchMedia("(prefers-color-scheme:dark)").matches);
    const next=dark?"light":"dark";
    document.documentElement.dataset.theme=next;localStorage.setItem("rlayers-theme",next);
  };
})();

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
  }catch(e){showLog(String(e))}
  finally{loading=false;schedulePoll()}
}
function showLog(text){
  $("log").textContent=text||"";
  if(text)$("log-box").open=true;
}
function visibleApps(){
  const q=query.trim().toLowerCase();
  return S.apps.filter(a=>{
    if(filter==="installed"&&!a.installed)return false;
    if(filter==="sources"&&!a.source_downloaded)return false;
    if(q&&!a.name.toLowerCase().includes(q)&&!a.credit.toLowerCase().includes(q)&&!a.license.toLowerCase().includes(q))return false;
    return true;
  });
}
function render(){
  const t=S.t, sys=S.system;
  const mainKey=JSON.stringify({v:S.version,sys,lang:S.lang,mode:S.mode,rtl:S.rtl,apps:S.apps,interfaces:S.interfaces,forced,filter,query});
  const jobsKey=JSON.stringify({lang:S.lang,jobs:S.jobs});
  const mainChanged=mainKey!==lastMainKey;
  if(mainChanged){
    lastMainKey=mainKey;
    document.documentElement.lang=S.lang;
    document.documentElement.dir=S.rtl?"rtl":"ltr";
    document.title=t.title;
    $("ver").textContent="v"+S.version;
    $("sub").textContent=t.subtitle;
    $("theme").title=t.theme;
    $("lang").ariaLabel=t.language;
    $("lang").replaceChildren(...[["",t.auto],["en","English"],["ar","العربية"]]
      .map(([v,l])=>el("option",{value:v,textContent:l,selected:v===forced})));
    $("guide-text").textContent=t.getting_started_text;
    $("summary").textContent=t.summary.replace("{installed}",S.apps.filter(a=>a.installed).length).replace("{sources}",S.apps.filter(a=>a.source_downloaded).length);
    $("scan").textContent=t.scan;
    $("search").placeholder=t.search;
    $("filters").replaceChildren(...[["all",t.filter_all],["installed",t.filter_installed],["sources",t.filter_sources],["interfaces",t.filter_interfaces]].map(([k,lbl])=>{
      const p=el("button",{type:"button",className:"pill"+(filter===k?" active":""),textContent:lbl,onclick:()=>{filter=k;render()}});
      return p;
    }));
    const kv=(k,v)=>el("span",{},el("b",{textContent:k+": "}),v);
    $("sys").replaceChildren(kv(t.kernel,sys.kernel+" "+sys.release),kv(t.arch,sys.machine),
      kv(t.syslang,sys.lang),kv(t.translation,t["mode_"+S.mode]),kv(t.version,S.version));
    $("jobs-title").textContent=t.jobs_title;
    $("log-title").textContent=t.log_title;
    $("sys-title").textContent=t.sys_info;
    $("link-cancel").textContent=t.cancel_btn;
    $("link-save").textContent=t.save;
    $("cmd-close").textContent=t.close;
    if(filter==="interfaces"){
      const q=query.trim().toLowerCase();
      const ifaces=(S.interfaces||[]).filter(i=>!q||i.name.toLowerCase().includes(q)||i.id.toLowerCase().includes(q)||(i.description_en+" "+i.description_ar).toLowerCase().includes(q));
      $("list").replaceChildren(...(ifaces.length?ifaces.map(ifaceRow):[el("div",{className:"empty",textContent:t.no_matches})]));
    }else{
      const shown=visibleApps();
      $("list").replaceChildren(...(shown.length?shown.map(row):[el("div",{className:"empty",textContent:S.apps.length?t.no_matches:t.no_apps})]));
    }
  }
  if(mainChanged||jobsKey!==lastJobsKey){
    lastJobsKey=jobsKey;
    renderJobs();
  }
  updateButtons();
}
function ifaceRow(i){
  const t=S.t;
  const head=el("div",{className:"app-head"},
    el("div",{},
      el("div",{className:"app-title"},el("span",{className:"dot"+(i.available?" on":"")}),i.name),
      el("div",{className:"meta",textContent:S.lang==="ar"?i.description_ar:i.description_en})),
    el("span",{className:"tag",textContent:i.license}));
  const tags=[];
  if(i.active)tags.push(el("span",{className:"tag acc",textContent:"★ "+t.iface_active}));
  if(i.kind==="builtin")tags.push(el("span",{className:"tag ok",textContent:t.iface_builtin}));
  else tags.push(el("span",{className:"tag"+(i.available?" ok":""),textContent:i.available?t.iface_available:(i.supported_on_system?t.iface_unavailable:t.iface_linux_only)}));
  const acts=el("div",{className:"actions"});
  if(!i.active)acts.append(btn(t.iface_set_default,()=>act("set_interface",i.id),"primary"));
  if(i.kind==="builtin"){
    acts.append(btn(t.iface_launch_cmd,()=>openIfaceCmdDialog(i),"ghost"));
  }else if(i.installation&&i.installation.supported){
    acts.append(btn(t.install_command,()=>openIfaceCmdDialog(i),"ghost"));
  }
  return el("article",{className:"app"},head,el("div",{className:"tags"},...tags),acts);
}
function openIfaceCmdDialog(i){
  const t=S.t;
  $("cmd-title").textContent=i.name;
  $("cmd-warn").hidden=true;
  const makeCmd=(label,cmd)=>{
    const copyBtn=btn(t.copy,()=>{
      if(navigator.clipboard)navigator.clipboard.writeText(cmd).then(()=>{copyBtn.textContent=t.copied;setTimeout(()=>copyBtn.textContent=t.copy,1400)}).catch(()=>{});
    },"ghost");
    return el("div",{className:"cmd-block"},el("div",{className:"cmd-label"},el("span",{textContent:label}),copyBtn),el("pre",{textContent:cmd}));
  };
  const blocks=[];
  if(i.kind==="builtin"){
    blocks.push(makeCmd(t.iface_launch_cmd,"python rlayers.py --shell"+(S.lang==="ar"?" --lang ar":"")));
  }else if(i.installation&&i.installation.command&&i.installation.command.length){
    blocks.push(makeCmd(t.native_cmd,"sudo "+i.installation.command.join(" ")));
  }
  $("cmd-body").replaceChildren(...blocks);
  $("cmd-dlg").showModal();
}
function row(a){
  const t=S.t, locked=a.protection==="system";
  const head=el("div",{className:"app-head"},
    el("div",{},
      el("div",{className:"app-title"},el("span",{className:"dot"+(a.installed?" on":"")}),a.name),
      el("div",{className:"meta",textContent:a.credit+(a.commit?" · "+a.commit:"")})),
    el("span",{className:"tag",textContent:a.license}));
  const tags=[
    el("span",{className:"tag"+(a.installed?" ok":""),textContent:a.installed?t.installed:t.not_installed}),
    el("span",{className:"tag"+(a.source_downloaded?" acc":""),textContent:a.source_downloaded?t.source_downloaded:t.no_source})
  ];
  if(a.verified)tags.push(el("span",{className:"tag ok",textContent:"✓ "+t.verified}));
  if(locked)tags.push(el("span",{className:"tag",textContent:t.system_p}));
  const acts=el("div",{className:"actions"});
  const notes=[];
  if(a.installed){
    acts.append(btn(t.launch,()=>act("launch",a.name),"primary"));
  }else{
    acts.append(btn(t.link,()=>openLinkDialog(a.name)));
    if(a.installation.supported)acts.append(btn(t.install_command,()=>openCmdDialog(a),"ghost"));
    else notes.push(t.manual_install);
  }
  acts.append(el("span",{className:"spacer"}));
  acts.append(a.source_downloaded?btn(t.verify,()=>act("verify",a.name),"",a.name):btn(t.download,()=>act("download",a.name),"ghost",a.name));
  if(a.source_downloaded){
    if(locked)notes.push(t.locked_hint);
    else acts.append(btn(t.remove,()=>act("remove",a.name),"danger",a.name));
  }
  const kids=[head,el("div",{className:"tags"},...tags)];
  if(notes.length)kids.push(el("div",{className:"lock",textContent:notes.join(" · ")}));
  kids.push(acts);
  return el("article",{className:"app"},...kids);
}
function openLinkDialog(name){
  const t=S.t;linkTarget=name;
  $("link-title").textContent=t.link+" — "+name;
  $("link-desc").textContent=t.link_prompt;
  $("link-input").placeholder=t.path_placeholder;
  $("link-input").value="";
  $("link-dlg").showModal();
  $("link-input").focus();
}
function openCmdDialog(a){
  const t=S.t;
  $("cmd-title").textContent=t.install_command+" — "+a.name;
  const warn=$("cmd-warn");
  if(!a.installation.available){
    warn.hidden=false;warn.textContent=t.manager_missing+" "+a.installation.manager;
  }else warn.hidden=true;
  const makeCmd=(label,cmd)=>{
    const copyBtn=btn(t.copy,()=>{
      if(navigator.clipboard)navigator.clipboard.writeText(cmd).then(()=>{copyBtn.textContent=t.copied;setTimeout(()=>copyBtn.textContent=t.copy,1400)}).catch(()=>{});
    },"ghost");
    return el("div",{className:"cmd-block"},el("div",{className:"cmd-label"},el("span",{textContent:label}),copyBtn),el("pre",{textContent:cmd}));
  };
  const blocks=[makeCmd("R-Layers CLI",t.install_hint+" "+JSON.stringify(a.name))];
  if(a.installation.command&&a.installation.command.length){
    blocks.push(makeCmd(t.native_cmd+" ("+a.installation.manager+")",a.installation.command.join(" ")));
  }
  $("cmd-body").replaceChildren(...blocks);
  $("cmd-dlg").showModal();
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
  $("jobs-wrap").hidden=!S.jobs.length;
  const cards=S.jobs.map(j=>{
    const pct=j.progress==null?0:j.progress;
    const statusCls=j.status==="succeeded"?"tag ok":(j.status==="running"||j.status==="queued"?"tag acc":"tag");
    const title=el("div",{className:"job-top"},
      el("b",{textContent:j.name+" · "+(j.action==="download"?t.download:t.verify)}),
      el("span",{className:statusCls,textContent:(t["job_"+j.status]||j.status)+" · "+pct+"%"}));
    const rowEl=el("div",{className:"job-row"},el("progress",{max:100,value:pct}));
    if((j.status==="running"||j.status==="queued")&&j.action==="download"){
      const cancel=btn(j.cancel_requested?t.cancel_requested:t.cancel,()=>cancelJob(j.id),"danger");
      cancel.disabled=Boolean(j.cancel_requested);rowEl.append(cancel);
    }
    const card=el("div",{className:"job"},title,el("div",{className:"meta",textContent:jobMessage(j)}),rowEl);
    if(j.error)card.append(el("div",{className:"job-error",textContent:t.job_error+" "+j.error}));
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
  busy=true;document.querySelectorAll("#list button,#scan").forEach(b=>b.disabled=true);
  showLog(S.t.working+" "+action+(name?" "+name:""));
  try{
    const r=await fetch("/api/action",{method:"POST",headers:{"Content-Type":"application/json","X-Token":TOKEN},
      body:JSON.stringify({action,name,executable})});
    const d=await r.json();showLog(d.log||d.error||"");
  }catch(e){showLog(String(e))}
  busy=false;updateButtons();await load();
}
async function startJob(action,name){
  if(busy||!S)return;
  try{
    const r=await fetch("/api/jobs",{method:"POST",headers:{"Content-Type":"application/json","X-Token":TOKEN},
      body:JSON.stringify({action,name})});
    const d=await r.json();if(!r.ok)throw new Error(d.error||"Request failed");
    showLog(d.job.message||"");await load();
  }catch(e){showLog(String(e))}
}
async function cancelJob(id){
  try{
    const r=await fetch("/api/jobs/"+encodeURIComponent(id)+"/cancel",{method:"POST",headers:{"X-Token":TOKEN}});
    const d=await r.json();if(!r.ok)throw new Error(d.error||"Request failed");await load();
  }catch(e){showLog(String(e))}
}
$("lang").onchange=e=>{forced=e.target.value;load()};
$("scan").onclick=()=>act("scan","");
$("search").oninput=e=>{query=e.target.value;if(S)render()};
$("link-cancel").onclick=()=>$("link-dlg").close();
$("link-form").onsubmit=e=>{e.preventDefault();const p=$("link-input").value.trim();$("link-dlg").close();if(p&&linkTarget)act("link",linkTarget,p)};
$("cmd-close").onclick=()=>$("cmd-dlg").close();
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
                 "scan": manager.scan_apps, "link": manager.link_app, "set_interface": set_active_interface}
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
                    elif action == "set_interface":
                        chosen = funcs[action](name, manager.cache_dir)
                        print(f"Active system interface set to '{chosen}'")
                        ok = True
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

