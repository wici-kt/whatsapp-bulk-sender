#!/usr/bin/env python3
"""FastAPI browser UI for the local WhatsApp bulk sender."""

import asyncio
import csv
import secrets
import threading
import webbrowser
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import Union

import uvicorn
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field, StrictBool

from whatsapp_bulk_sender import (
    ARTIFACTS_DIR,
    ATTACHMENTS_DIR,
    REPORT_FIELDS,
    SendJob,
    WhatsAppBulkSender,
    ensure_private_file,
    ensure_private_directory,
    parse_contacts,
    parse_delay,
)

HOST = "127.0.0.1"
PORT = 8765
MAX_CONTACT_TEXT = 100_000
MAX_CONTACTS = 500
MAX_MESSAGE_LENGTH = 10_000
MAX_ATTACHMENTS = 10
MAX_ATTACHMENT_BYTES = 100 * 1024 * 1024
CONTROL_TOKEN = secrets.token_urlsafe(32)


class ParseContactsRequest(BaseModel):
    text: str = Field(default="", max_length=MAX_CONTACT_TEXT)


class StartRequest(BaseModel):
    contacts: Union[list[str], str]
    message: str = Field(default="", max_length=MAX_MESSAGE_LENGTH)
    delay: int = Field(default=3, ge=1, le=10)
    dry_run: StrictBool = True
    consent_confirmed: StrictBool = False
    attachments: list[str] = Field(default_factory=list)


@dataclass
class JobState:
    running: bool = False
    paused: bool = False
    stopping: bool = False
    current: int = 0
    total: int = 0
    current_phone: str = ""
    logs: list[str] = field(default_factory=list)
    report_path: str = ""
    error: str = ""
    lock: Lock = field(default_factory=Lock, repr=False)

    def reset(self):
        with self.lock:
            self.running = True
            self.paused = False
            self.stopping = False
            self.current = 0
            self.total = 0
            self.current_phone = ""
            self.logs = []
            self.report_path = ""
            self.error = ""

    def log(self, message: str):
        with self.lock:
            self.logs.append(str(message))
            self.logs = self.logs[-1000:]

    def set_total(self, total: int):
        with self.lock:
            self.total = total

    def update_progress(self, current: int, total: int, phone: str = ""):
        with self.lock:
            self.current = current
            self.total = total
            self.current_phone = phone

    def set_paused(self, paused: bool):
        with self.lock:
            self.paused = paused

    def set_stopping(self):
        with self.lock:
            self.stopping = True

    def finish(self, report_path: str = "", error: str = ""):
        with self.lock:
            self.running = False
            self.paused = False
            self.stopping = False
            self.report_path = report_path or self.report_path
            self.error = error

    def snapshot(self):
        with self.lock:
            percent = round((self.current / self.total * 100), 1) if self.total else 0
            return {
                "running": self.running,
                "paused": self.paused,
                "stopping": self.stopping,
                "progress": {
                    "current": self.current,
                    "total": self.total,
                    "percent": percent,
                },
                "logs": list(self.logs),
                "report_available": bool(self.report_path),
                "report_url": "/api/report" if self.report_path else None,
                "error": self.error,
            }

    def report_file(self):
        with self.lock:
            return self.report_path


class JobController:
    def __init__(self, runner_factory=WhatsAppBulkSender):
        self.runner_factory = runner_factory
        self.state = JobState()
        self.runner = None
        self.task = None
        self._lock = asyncio.Lock()

    @staticmethod
    def _contacts_input(value):
        if isinstance(value, str):
            return value
        return "\n".join(str(item) for item in value)

    @staticmethod
    def _attachments_input(value):
        if isinstance(value, str):
            return [value]
        return [str(item) for item in (value or []) if str(item).strip()]

    async def start(self, request: StartRequest):
        async with self._lock:
            if self.task and self.task.done():
                try:
                    self.task.result()
                except Exception as exc:
                    self.state.finish(error=str(exc))
                    self.state.log(f"Job task failed: {exc}")
            if self.task and not self.task.done():
                raise RuntimeError("a sending job is already active")
            valid, invalid = parse_contacts(self._contacts_input(request.contacts))
            if len(valid) > MAX_CONTACTS:
                raise ValueError(f"a maximum of {MAX_CONTACTS} recipients is allowed")
            if not valid:
                raise ValueError("at least one valid international phone number is required")

            attachments = self._attachments_input(request.attachments)
            if len(attachments) > MAX_ATTACHMENTS:
                raise ValueError(f"a maximum of {MAX_ATTACHMENTS} attachments is allowed")
            attachment_root = ATTACHMENTS_DIR.resolve()
            attachment_paths = []
            for raw_path in attachments:
                path = Path(raw_path).resolve()
                if not path.is_relative_to(attachment_root) or not path.is_file():
                    raise ValueError(
                        "one or more attachment paths are invalid; upload files through the web UI"
                    )
                attachment_paths.append(str(path))

            if not request.dry_run and not request.message.strip() and not attachment_paths:
                raise ValueError("message is required for a live send when no attachment is provided")
            if not request.dry_run and not request.consent_confirmed:
                raise ValueError("recipient consent confirmation is required for a live send")
            delay = parse_delay(request.delay)
            job = SendJob.from_values(
                valid, request.message, delay, request.dry_run, attachment_paths
            )
            self.state.reset()
            self.state.set_total(len(valid))
            if invalid:
                self.state.log(f"Ignored {len(invalid)} invalid contact(s): {', '.join(invalid[:10])}")
            if attachment_paths:
                self.state.log(f"Ready to attach {len(attachment_paths)} file(s)")
            self.runner = self.runner_factory()
            self.runner.running = True
            self.runner.paused = False
            self.task = asyncio.create_task(self._run_guarded(job))
            return self.status()

    async def _run_guarded(self, job):
        try:
            await self.runner.run(job, self.state)
        except asyncio.CancelledError:
            self.state.finish(error="job cancelled during shutdown")
            raise
        except Exception as exc:
            self.state.finish(error=str(exc))
            self.state.log(f"Job task failed: {exc}")

    async def wait(self):
        if self.task:
            await self.task

    async def shutdown(self):
        if self.task and not self.task.done():
            if self.runner:
                self.runner.stop()
            try:
                await asyncio.wait_for(self.task, timeout=10)
            except asyncio.TimeoutError:
                self.task.cancel()
                try:
                    await self.task
                except asyncio.CancelledError:
                    pass

    def pause(self):
        if not self.state.snapshot()["running"] or not self.runner:
            raise RuntimeError("no active job")
        self.runner.pause()
        self.state.set_paused(True)
        return self.status()

    def resume(self):
        if not self.state.snapshot()["running"] or not self.runner:
            raise RuntimeError("no active job")
        self.runner.resume()
        self.state.set_paused(False)
        return self.status()

    def stop(self):
        if not self.state.snapshot()["running"] or not self.runner:
            raise RuntimeError("no active job")
        self.state.set_stopping()
        self.runner.stop()
        return self.status()

    def status(self):
        return self.state.snapshot()


controller = JobController()


@asynccontextmanager
async def lifespan(_app):
    yield
    await controller.shutdown()


app = FastAPI(title="WhatsApp Sender", docs_url=None, redoc_url=None, lifespan=lifespan)


@app.middleware("http")
async def local_security(request: Request, call_next):
    host = request.headers.get("host", "").split(":", 1)[0].strip("[]")
    if host not in {"127.0.0.1", "localhost", "::1", "testserver"}:
        return HTMLResponse("Invalid host", status_code=400)
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if origin and origin not in {f"http://{HOST}:{PORT}", f"http://localhost:{PORT}"}:
            return HTMLResponse("Invalid origin", status_code=403)
        if request.headers.get("x-control-token") != CONTROL_TOKEN:
            return HTMLResponse("Missing control token", status_code=403)
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
        "connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/", response_class=HTMLResponse)
def index():
    return HTMLResponse(INDEX_HTML.replace("__CONTROL_TOKEN__", CONTROL_TOKEN))


@app.post("/api/parse-contacts")
def parse_contacts_api(request: ParseContactsRequest):
    valid, invalid = parse_contacts(request.text)
    return {"valid": valid, "invalid": invalid, "valid_count": len(valid), "invalid_count": len(invalid)}


@app.post("/api/upload")
async def upload_api(files: list[UploadFile] = File(...)):
    if not files:
        raise HTTPException(status_code=400, detail="no files were uploaded")
    if len(files) > MAX_ATTACHMENTS:
        raise HTTPException(status_code=400, detail=f"a maximum of {MAX_ATTACHMENTS} files is allowed")

    upload_dir = ensure_private_directory(ATTACHMENTS_DIR)
    saved = []
    for upload in files:
        data = await upload.read()
        if len(data) > MAX_ATTACHMENT_BYTES:
            raise HTTPException(status_code=413, detail=f"{upload.filename} is larger than 100 MB")
        original_name = Path(upload.filename or "attachment").name
        dest = upload_dir / f"{secrets.token_hex(6)}-{original_name}"
        dest.write_bytes(data)
        ensure_private_file(dest)
        saved.append({"name": original_name, "path": str(dest.resolve())})

    return {"files": saved}


@app.post("/api/start")
async def start_api(request: StartRequest):
    try:
        return await controller.start(request)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=409 if "already active" in str(exc) else 400, detail=str(exc)) from exc


@app.post("/api/pause")
def pause_api():
    try:
        return controller.pause()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/resume")
def resume_api():
    try:
        return controller.resume()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/stop")
def stop_api():
    try:
        return controller.stop()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/api/status")
def status_api():
    return controller.status()


def _resolved_report_path():
    report_path = controller.state.report_file()
    if not report_path:
        return None
    path = Path(report_path).resolve()
    artifacts = ARTIFACTS_DIR.resolve()
    if not path.is_relative_to(artifacts) or not path.is_file() or path.suffix.lower() != ".csv":
        return None
    return path


@app.get("/api/report")
def report_api():
    path = _resolved_report_path()
    if path is None:
        raise HTTPException(status_code=404, detail="no report is available")
    return FileResponse(path, media_type="text/csv", filename=path.name)


@app.get("/api/report/view")
def report_view_api():
    path = _resolved_report_path()
    if path is None:
        raise HTTPException(status_code=404, detail="no report is available")
    try:
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            rows = [row for row in reader]
        return {"columns": reader.fieldnames or REPORT_FIELDS, "rows": rows}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"could not read report: {exc}") from exc


def open_browser():
    webbrowser.open(f"http://{HOST}:{PORT}")


def main():
    threading.Timer(0.8, open_browser).start()
    uvicorn.run(app, host=HOST, port=PORT, log_level="info")


INDEX_HTML = r'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>WhatsApp Sender</title>
<style>
:root{color-scheme:light dark;--bg:#f4f6f3;--panel:#fff;--panel2:#eef1ed;--text:#17201b;--muted:#5e6962;--line:#d9dfda;--accent:#18794e;--accent2:#d9f3e5;--danger:#b42318;--warn:#a15c00;--radius:14px;--shadow:0 18px 50px rgba(31,48,38,.09)}
@media(prefers-color-scheme:dark){:root{--bg:#111512;--panel:#181d19;--panel2:#202720;--text:#eef5ef;--muted:#a9b5ac;--line:#303a32;--accent:#55c68a;--accent2:#173e2a;--danger:#ff8a80;--warn:#ffc56e;--shadow:0 18px 50px rgba(0,0,0,.28)}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 ui-sans-serif,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}.shell{max-width:1180px;margin:auto;padding:28px 22px 44px}.top{display:flex;align-items:center;justify-content:space-between;margin-bottom:22px}.brand{display:flex;gap:12px;align-items:center}.mark{width:38px;height:38px;border-radius:11px;background:var(--accent);color:#fff;display:grid;place-items:center;font-weight:800;font-size:18px}.brand h1{font-size:19px;margin:0;letter-spacing:-.02em}.brand p{margin:1px 0 0;color:var(--muted);font-size:13px}.status{display:flex;align-items:center;gap:8px;color:var(--muted);font-size:13px}.dot{width:9px;height:9px;border-radius:50%;background:#8d9890}.dot.live{background:var(--accent)}.grid{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(360px,.95fr);gap:18px}.panel{background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);box-shadow:var(--shadow)}.form{padding:22px}.panel-title{font-size:15px;font-weight:750;margin:0 0 18px}.field{margin-bottom:17px}.field label{display:block;font-size:13px;font-weight:700;margin-bottom:7px}.hint{font-size:12px;color:var(--muted);margin-top:6px}.row{display:grid;grid-template-columns:1fr 1fr;gap:14px}textarea,input[type=number]{width:100%;border:1px solid var(--line);background:var(--panel2);color:var(--text);border-radius:10px;padding:12px;font:inherit;outline:none}textarea:focus,input:focus{border-color:var(--accent);box-shadow:0 0 0 3px color-mix(in srgb,var(--accent) 20%,transparent)}#contacts{min-height:142px;resize:vertical}#message{min-height:115px;resize:vertical}.file-row{display:flex;gap:9px;align-items:center;margin-top:9px}.file-label,.secondary{border:1px solid var(--line);background:var(--panel);color:var(--text);padding:8px 11px;border-radius:9px;cursor:pointer;font-weight:650;font-size:13px}.file-label:active,.secondary:active,button:active{transform:translateY(1px)}input[type=file]{display:none}.toggle{display:flex;align-items:flex-start;justify-content:space-between;gap:20px;padding:13px;border-radius:10px;background:var(--panel2);border:1px solid var(--line)}.toggle strong{display:block;font-size:13px}.toggle span{font-size:12px;color:var(--muted)}.switch{position:relative;width:44px;height:25px;flex:0 0 auto}.switch input{opacity:0}.slider{position:absolute;inset:0;border-radius:99px;background:#8b958e;cursor:pointer}.slider:before{content:"";position:absolute;width:19px;height:19px;left:3px;top:3px;border-radius:50%;background:white;transition:transform .18s}.switch input:checked+.slider{background:var(--accent)}.switch input:checked+.slider:before{transform:translateX(19px)}.consent{display:none;margin-top:12px;padding:12px;border:1px solid color-mix(in srgb,var(--warn) 45%,var(--line));border-radius:10px;color:var(--warn);font-size:13px}.consent.show{display:block}.actions{display:flex;gap:9px;margin-top:18px;flex-wrap:wrap}button{border:0;border-radius:9px;padding:10px 15px;font:700 13px inherit;cursor:pointer;white-space:nowrap}.primary{background:var(--accent);color:#fff}.secondary{padding:10px 15px}.danger{background:transparent;border:1px solid color-mix(in srgb,var(--danger) 45%,var(--line));color:var(--danger)}button:disabled{opacity:.42;cursor:not-allowed}.right{display:grid;grid-template-rows:auto 1fr;gap:18px}.progress-panel{padding:20px}.progress-head{display:flex;justify-content:space-between;align-items:end}.progress-head b{font-size:28px;letter-spacing:-.04em}.progress-head span{color:var(--muted);font-size:12px}.bar{height:8px;background:var(--panel2);border-radius:99px;margin:13px 0 7px;overflow:hidden}.bar>div{height:100%;width:0;background:var(--accent);transition:width .25s}.phone{min-height:20px;color:var(--muted);font:12px ui-monospace,SFMono-Regular,Menlo,monospace}.logs-panel{min-height:490px;display:flex;flex-direction:column;overflow:hidden}.logs-head{padding:15px 17px;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;align-items:center}.logs-head b{font-size:13px}.logs{flex:1;min-height:360px;max-height:480px;overflow:auto;margin:0;padding:16px;background:color-mix(in srgb,var(--panel) 88%,#000);font:12px/1.65 ui-monospace,SFMono-Regular,Menlo,monospace;white-space:pre-wrap;color:var(--muted)}.report{display:none;padding:13px 16px;border-top:1px solid var(--line);font-size:12px}.report.show{display:block}.report a{color:var(--accent);font-weight:750}.parse{margin-top:7px;font-size:12px}.good{color:var(--accent)}.bad{color:var(--danger)}.toast{position:fixed;right:20px;bottom:20px;max-width:380px;padding:12px 15px;border-radius:10px;background:var(--text);color:var(--bg);box-shadow:var(--shadow);display:none}.toast.show{display:block}@media(max-width:850px){.grid{grid-template-columns:1fr}.right{grid-template-rows:auto auto}.logs-panel{min-height:380px}}@media(max-width:520px){.shell{padding:18px 12px 30px}.row{grid-template-columns:1fr}.top{align-items:flex-start}.brand p{display:none}}@media(prefers-reduced-motion:reduce){*{transition:none!important}}
</style>
</head>
<body>
<main class="shell">
<header class="top"><div class="brand"><div class="mark">W</div><div><h1>WhatsApp Sender</h1><p>Local control panel. WhatsApp opens separately in Chromium.</p></div></div><div class="status"><i id="dot" class="dot"></i><span id="stateText">Ready</span></div></header>
<div class="grid">
<section class="panel form">
<h2 class="panel-title">Compose run</h2>
<div class="field"><label for="contacts">Recipients</label><textarea id="contacts" placeholder="+852 9123 4567&#10;+44 7700 900123" spellcheck="false"></textarea><div class="file-row"><label class="file-label" for="file">Import .txt</label><input id="file" type="file" accept=".txt,text/plain"><button class="secondary" id="validate" type="button">Validate</button></div><div id="parseResult" class="parse hint">One international number per line.</div></div>
<div class="field"><label for="message">Message or caption</label><textarea id="message" placeholder="Optional when sending an attachment. Dry runs never type or send it."></textarea></div>
<div class="field"><label for="attachments">Attachments</label><div class="file-row"><label class="file-label" for="attachments">Choose files</label><input id="attachments" type="file" multiple><span id="attachmentInfo" class="hint">Optional images, videos, or other files. Uploaded before sending.</span></div></div>
<div class="field" id="previewBox" style="display:none"><label>Preview</label><div id="attachmentPreviews" class="file-row" style="flex-wrap:wrap"></div><div id="messagePreview" class="hint"></div></div>
<div class="row"><div class="field"><label for="delay">Delay in seconds</label><input id="delay" type="number" min="1" max="10" value="3"><div class="hint">Bounded from 1 to 10 seconds.</div></div><div class="field"><label>Safety mode</label><div class="toggle"><div><strong>Dry run</strong><span>Open chats without typing or sending.</span></div><label class="switch"><input id="dryRun" type="checkbox" checked><i class="slider"></i></label></div></div></div>
<label id="consentBox" class="consent"><input id="consent" type="checkbox"> I confirm every recipient explicitly consented to receive this message.</label>
<div class="actions"><button id="start" class="primary">Start dry run</button><button id="pause" class="secondary" disabled>Pause</button><button id="resume" class="secondary" disabled>Resume</button><button id="stop" class="danger" disabled>Stop</button></div>
</section>
<div class="right">
<section class="panel progress-panel"><div class="progress-head"><div><span>PROGRESS</span><br><b id="pct">0%</b></div><span id="count">0 / 0</span></div><div class="bar"><div id="bar"></div></div><div id="phone" class="phone">No active recipient</div></section>
<section class="panel logs-panel"><div class="logs-head"><b>Live activity</b><button id="clear" class="secondary">Clear view</button></div><pre id="logs" class="logs">Waiting for a job.</pre><div id="report" class="report"><b>CSV report</b><br><span id="reportPath"></span><br><a href="/api/report">Download report</a><div id="reportTableWrap" class="report-table"></div></div></section>
</div></div>
</main><div id="toast" class="toast"></div>
<script>
const CONTROL_TOKEN='__CONTROL_TOKEN__';
const $=id=>document.getElementById(id);let cleared=0;let attachmentPaths=[];let reportLoaded=false;
async function api(path,options={}){const headers={'X-Control-Token':CONTROL_TOKEN};if(!(options.body instanceof FormData))headers['Content-Type']='application/json';const r=await fetch(path,{headers,...options});const data=await r.json().catch(()=>({}));if(!r.ok)throw new Error(data.detail||`Request failed (${r.status})`);return data}
function toast(msg){$('toast').textContent=msg;$('toast').classList.add('show');setTimeout(()=>$('toast').classList.remove('show'),3500)}
async function validate(){try{const d=await api('/api/parse-contacts',{method:'POST',body:JSON.stringify({text:$('contacts').value})});const box=$('parseResult');box.textContent='';const good=document.createElement('span');good.className='good';good.textContent=`${d.valid_count} valid`;box.append(good);if(d.invalid_count){const bad=document.createElement('span');bad.className='bad';bad.textContent=` ${d.invalid_count} ignored: ${d.invalid.join(', ')}`;box.append(bad)}return d}catch(e){toast(e.message)}}
$('validate').onclick=validate;$('file').onchange=async e=>{const f=e.target.files[0];if(f){$('contacts').value=await f.text();validate()}};
function showAttachmentPreviews(files){const wrap=$('attachmentPreviews');wrap.innerHTML='';for(const f of files){if(f.type.startsWith('image/')){const img=document.createElement('img');img.src=URL.createObjectURL(f);img.alt=f.name;img.style.cssText='max-width:120px;max-height:120px;margin:4px;border-radius:8px;border:1px solid var(--line)';wrap.appendChild(img)}else if(f.type.startsWith('video/')){const v=document.createElement('video');v.src=URL.createObjectURL(f);v.controls=true;v.style.cssText='max-width:180px;max-height:120px;margin:4px;border-radius:8px';wrap.appendChild(v)}else{const span=document.createElement('span');span.className='hint';span.textContent=f.name;span.style.margin='4px';wrap.appendChild(span)}}}
function updatePreview(){const msg=$('message').value;$('messagePreview').textContent=msg?'Caption: '+msg:'No caption';const has=!!attachmentPaths.length||!!msg;$('previewBox').style.display=has?'block':'none'}
$('attachments').onchange=async e=>{const files=[...e.target.files];attachmentPaths=[];$('attachmentInfo').textContent=files.length?'Uploading...':'Optional images, videos, or other files. Uploaded before sending.';showAttachmentPreviews(files);if(!files.length){updatePreview();return}const form=new FormData();files.forEach(f=>form.append('files',f));try{const d=await api('/api/upload',{method:'POST',body:form});attachmentPaths=d.files.map(f=>f.path);$('attachmentInfo').textContent=`${d.files.length} attachment(s) ready`}catch(err){$('attachments').value='';attachmentPaths=[];showAttachmentPreviews([]);$('attachmentInfo').textContent='Upload failed';toast(err.message)}updatePreview()};
$('message').addEventListener('input',updatePreview);
$('dryRun').onchange=()=>{const live=!$('dryRun').checked;$('consentBox').classList.toggle('show',live);$('start').textContent=live?'Start live send':'Start dry run';if(!live)$('consent').checked=false};
$('start').onclick=async()=>{const live=!$('dryRun').checked;if(live&&!$('consent').checked){toast('Confirm recipient consent before a live send.');return}reportLoaded=false;$('reportTableWrap').innerHTML='';$('report').classList.remove('show');try{await api('/api/start',{method:'POST',body:JSON.stringify({contacts:$('contacts').value,message:$('message').value,delay:Number($('delay').value),dry_run:!live,consent_confirmed:$('consent').checked,attachments:attachmentPaths})});cleared=0;await poll()}catch(e){toast(e.message)}};
for(const action of ['pause','resume','stop'])$(action).onclick=async()=>{try{await api(`/api/${action}`,{method:'POST'});await poll()}catch(e){toast(e.message)}};
$('clear').onclick=()=>{cleared=null;$('logs').textContent='View cleared. New activity will appear here.'};
function renderReport(data){const wrap=$('reportTableWrap');wrap.innerHTML='';const table=document.createElement('table');const thead=document.createElement('thead');const headRow=document.createElement('tr');for(const col of data.columns){const th=document.createElement('th');th.textContent=col;headRow.appendChild(th)}thead.appendChild(headRow);table.appendChild(thead);const tbody=document.createElement('tbody');for(const row of data.rows){const tr=document.createElement('tr');for(const col of data.columns){const td=document.createElement('td');td.textContent=row[col]||'';tr.appendChild(td)}tbody.appendChild(tr)}table.appendChild(tbody);wrap.appendChild(table)}
async function loadReport(){try{const d=await api('/api/report/view');renderReport(d);reportLoaded=true}catch(e){$('reportTableWrap').textContent='Could not load report'}}
async function poll(){try{const s=await api('/api/status');const active=s.running,paused=s.paused;$('dot').classList.toggle('live',active);$('stateText').textContent=active?(paused?'Paused':s.stopping?'Stopping':'Running'):(s.error?'Completed with error':'Ready');$('pct').textContent=`${s.progress.percent}%`;$('count').textContent=`${s.progress.current} / ${s.progress.total}`;$('bar').style.width=`${s.progress.percent}%`;$('phone').textContent=active?'Processing recipients':'No active recipient';$('start').disabled=active;$('pause').disabled=!active||paused;$('resume').disabled=!active||!paused;$('stop').disabled=!active;if(cleared===null)cleared=s.logs.length;if(s.logs.length>cleared){$('logs').textContent=s.logs.slice(cleared).join('\n')||'Waiting for a job.';$('logs').scrollTop=$('logs').scrollHeight}const has=!!s.report_available;$('report').classList.toggle('show',has);$('reportPath').textContent=has?'Report ready for download':'';if(has&&!reportLoaded)await loadReport()}catch(e){$('stateText').textContent='Disconnected'}}
updatePreview();setInterval(poll,750);poll();
</script></body></html>'''


if __name__ == "__main__":
    main()
