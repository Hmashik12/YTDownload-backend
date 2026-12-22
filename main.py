import os, re, time, uuid, threading, shutil
from collections import defaultdict, deque
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
import yt_dlp

app = FastAPI(title="YTDownload API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
TMP = os.environ.get("YTDL_TMP", "/tmp/ytdownload"); os.makedirs(TMP, exist_ok=True)
JOBS = {}; hits = defaultdict(deque)

def rate(ip, limit=30, window=60):
    now = time.time(); q = hits[ip]
    while q and q[0] < now - window: q.popleft()
    if len(q) >= limit: raise HTTPException(429, "অনেক বেশি অনুরোধ — এক মিনিট পরে আবার চেষ্টা করুন।")
    q.append(now)

def clean_err(e):
    s = str(e).lower()
    if "private" in s: return "এই ভিডিওটি private — ডাউনলোড করা যাবে না।"
    if "members" in s or "join this channel" in s: return "এটি members-only ভিডিও — ডাউনলোড করা যাবে না।"
    if "age" in s or "sign in to confirm your age" in s: return "Age-restricted ভিডিও — login ছাড়া ডাউনলোড করা যাবে না।"
    if "live" in s and ("not available" in s or "offline" in s): return "Live stream এখন চলছে না / ডাউনলোড করা যাবে না।"
    if "not available in your country" in s or "blocked" in s: return "এই ভিডিওটি এই অঞ্চলে available নয়।"
    if "copyright" in s: return "Copyright কারণে ভিডিওটি সরানো হয়েছে।"
    if "sign in to confirm" in s or "bot" in s: return "YouTube server-কে bot ভাবছে — কিছুক্ষণ পরে আবার চেষ্টা করুন।"
    return "ভিডিওটি পাওয়া যায়নি বা লিংকটি ভুল। লিংক যাচাই করে আবার চেষ্টা করুন।"

def base_opts(extra=None):
    o = {"quiet": True, "no_warnings": True, "socket_timeout": 20, "retries": 2}
    if extra: o.update(extra)
    return o

@app.get("/")
def root(): return {"ok": True, "service": "YTDownload API", "endpoints": ["/api/search?q=", "/api/info?url=", "/api/download"]}

@app.get("/api/health")
def health(): return {"ok": True, "ffmpeg": bool(shutil.which("ffmpeg")), "deno": bool(shutil.which("deno")), "yt_dlp": yt_dlp.version.__version__}

@app.get("/api/search")
def search(q: str, request: Request, limit: int = 20):
    rate(request.client.host if request.client else "?")
    q = q.strip()
    if not q: raise HTTPException(400, "কিছু লিখে search করুন।")
    limit = max(1, min(limit, 30))
    try:
        with yt_dlp.YoutubeDL(base_opts({"extract_flat": "in_playlist"})) as y:
            info = y.extract_info(f"ytsearch{limit}:{q}", download=False)
    except Exception as e: raise HTTPException(502, clean_err(e))
    out = []
    for e in (info.get("entries") or []):
        if not e or not e.get("id"): continue
        thumbs = e.get("thumbnails") or []
        out.append({"id": e["id"], "title": e.get("title") or "", "channel": e.get("channel") or e.get("uploader") or "",
                    "duration": e.get("duration"), "views": e.get("view_count"),
                    "thumbnail": (thumbs[-1]["url"] if thumbs else f"https://i.ytimg.com/vi/{e['id']}/hqdefault.jpg"),
                    "url": f"https://www.youtube.com/watch?v={e['id']}"})
    return {"results": out}

@app.get("/api/info")
def info(url: str, request: Request):
    rate(request.client.host if request.client else "?")
    if not re.search(r"(youtube\.com|youtu\.be|music\.youtube\.com)", url):
        raise HTTPException(400, "শুধু YouTube / Shorts / YouTube Music লিংক দেওয়া যাবে।")
    try:
        with yt_dlp.YoutubeDL(base_opts({"noplaylist": True})) as y:
            d = y.extract_info(url, download=False)
    except Exception as e: raise HTTPException(502, clean_err(e))
    if d.get("is_live"): raise HTTPException(400, "চলমান Live stream ডাউনলোড করা যাবে না। শেষ হলে আবার চেষ্টা করুন।")
    heights = {}
    for f in d.get("formats") or []:
        h, ext = f.get("height"), f.get("ext")
        if h and f.get("vcodec") not in (None, "none"):
            size = f.get("filesize") or f.get("filesize_approx")
            if h not in heights or (size and (heights[h] or 0) < size): heights[h] = size
    qualities = [{"height": h, "label": f"{h}p", "approx_size": heights[h]} for h in sorted(heights, reverse=True)]
    return {"id": d.get("id"), "title": d.get("title"), "channel": d.get("channel") or d.get("uploader"),
            "duration": d.get("duration"), "views": d.get("view_count"), "thumbnail": d.get("thumbnail"),
            "url": d.get("webpage_url") or url, "qualities": qualities}

class DL(BaseModel):
    url: str; kind: str = "video"; height: int | None = None; audio_format: str = "mp3"

def run_job(jid, req: DL):
    job = JOBS[jid]; outdir = os.path.join(TMP, jid); os.makedirs(outdir, exist_ok=True)
    def hook(p):
        if p.get("status") == "downloading":
            total = p.get("total_bytes") or p.get("total_bytes_estimate")
            if total: job["progress"] = min(95, round(p.get("downloaded_bytes", 0) * 100 / total))
            job["speed"] = p.get("speed"); job["eta"] = p.get("eta")
        elif p.get("status") == "finished": job["progress"] = 96; job["stage"] = "converting"
    if req.kind == "audio":
        fmt = "bestaudio/best"
        pp = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3" if req.audio_format == "mp3" else "m4a", "preferredquality": "192"}]
    else:
        h = req.height or 720
        fmt = f"bestvideo[height<={h}][vcodec^=avc1]+bestaudio[ext=m4a]/bestvideo[height<={h}][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<={h}]+bestaudio/best[height<={h}]/best"
        pp = [{"key": "FFmpegVideoConvertor", "preferedformat": "mp4"}]
    opts = base_opts({"format": fmt, "outtmpl": os.path.join(outdir, "%(title).80s.%(ext)s"),
                      "noplaylist": True, "progress_hooks": [hook], "postprocessors": pp, "merge_output_format": "mp4"})
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            d = y.extract_info(req.url, download=True)
        files = [os.path.join(outdir, f) for f in os.listdir(outdir) if not f.endswith((".part", ".ytdl"))]
        if not files: raise RuntimeError("no file")
        f = max(files, key=os.path.getsize)
        job.update(status="done", progress=100, file=f, filename=os.path.basename(f), size=os.path.getsize(f), title=d.get("title"))
    except Exception as e:
        job.update(status="error", error=clean_err(e))

@app.post("/api/download")
def download(req: DL, request: Request):
    rate(request.client.host if request.client else "?", limit=10)
    if not re.search(r"(youtube\.com|youtu\.be)", req.url): raise HTTPException(400, "শুধু YouTube লিংক দেওয়া যাবে।")
    jid = uuid.uuid4().hex[:12]
    JOBS[jid] = {"status": "working", "progress": 0, "stage": "downloading", "created": time.time()}
    threading.Thread(target=run_job, args=(jid, req), daemon=True).start()
    return {"job_id": jid}

@app.get("/api/job/{jid}")
def job(jid: str):
    j = JOBS.get(jid)
    if not j: raise HTTPException(404, "Job পাওয়া যায়নি — আবার ডাউনলোড শুরু করুন।")
    return {k: v for k, v in j.items() if k != "file"}

@app.get("/api/file/{jid}")
def file(jid: str):
    j = JOBS.get(jid)
    if not j or j.get("status") != "done" or not os.path.exists(j.get("file", "")):
        raise HTTPException(404, "ফাইলটি আর নেই — আবার ডাউনলোড করুন।")
    return FileResponse(j["file"], filename=j["filename"], media_type="application/octet-stream")

def cleanup():
    while True:
        time.sleep(600); now = time.time()
        for jid in list(JOBS):
            if now - JOBS[jid].get("created", now) > 3600:
                shutil.rmtree(os.path.join(TMP, jid), ignore_errors=True); JOBS.pop(jid, None)
threading.Thread(target=cleanup, daemon=True).start()
