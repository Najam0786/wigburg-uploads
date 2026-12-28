"""Posts the video in post/job.json to the WIGBURGGENAI Facebook page. Standard library only.
job.json needs: "facebook": {"text": "...", "title": "..."}   Tall videos of 3-90 s go up as a Reel, others as a normal video.
Never edits or deletes anything on Facebook, never prints the key."""
import json, os, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
PAGE = "wigburggenai"
V = "/v25.0/"
TEST = os.environ.get("FB_TEST")
API, UP, VID = (TEST,) * 3 if TEST else ("https://graph.facebook.com", "https://rupload.facebook.com", "https://graph-video.facebook.com")
KEY = os.environ.get("FB_KEY", "").strip()
hide = [KEY]

def say(m):
    m = str(m)
    for h in hide:
        if h: m = m.replace(h, "***")
    print(m, flush=True)
def stop(m): say(f"FACEBOOK STOPPED: {m}"); sys.exit(1)

def web(method, url, data=None, headers=None):
    q = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(q, timeout=900) as a: c, b = a.status, a.read()
    except urllib.error.HTTPError as e: c, b = e.code, e.read()
    except (urllib.error.URLError, OSError) as e: return 0, {"error": {"message": f"connection problem ({type(e).__name__})"}}
    try: return c, json.loads(b)
    except Exception: return c, {}
def why(c, j):
    e = j.get("error") or j.get("debug_info") or {}
    return f"{c}: {e.get('message', 'no reason given')}" if isinstance(e, dict) else str(c)
def get(path, token, **q): return web("GET", API + V + path + ("?" + urllib.parse.urlencode(q) if q else ""), headers={"Authorization": "Bearer " + token})
def post(host, path, token, **q): return web("POST", host + V + path, urllib.parse.urlencode(q).encode(), {"Authorization": "Bearer " + token})

def page_token():
    """The saved key is either the owner's key (lists pages) or already the page's own key."""
    c, j = get("me/accounts", KEY, fields="id,name,access_token", limit=100)
    same = lambda n: "".join(n.lower().split()) == PAGE
    hit = [p for p in j.get("data", []) if same(p.get("name", "")) and p.get("access_token")]
    if len(hit) == 1: hide.append(hit[0]["access_token"]); return hit[0]["id"], hit[0]["access_token"]
    if len(hit) > 1: stop("two pages have the same name.")
    c2, me = get("me", KEY, fields="id,name,category")
    if c2 == 200 and me.get("category") and same(me.get("name", "")): return me["id"], KEY
    stop(f"the key does not open the {PAGE} page ({why(c, j) if c != 200 else 'page not in the list'}). It may have run out.")

def size_of(f):
    o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration", "-of", "json", f], capture_output=True, text=True)
    try: j = json.loads(o.stdout); s = j["streams"][0]; return s["width"], s["height"], float(j["format"]["duration"])
    except Exception: stop("the video file cannot be read.")

def main():
    if not KEY: stop("the FB_KEY secret is missing.")
    j = json.load(open("post/job.json", encoding="utf-8")); fb = j["facebook"]; text, title = fb.get("text", ""), fb.get("title", "")
    if not text: stop("the text is empty.")
    root = os.path.realpath("post") + os.sep; video = "/tmp/fb_video.mp4"
    with open(video, "wb") as o:
        for p in [j["video"]] if isinstance(j["video"], str) else j["video"]:
            f = os.path.realpath(os.path.join("post", p))
            if not f.startswith(root) or not os.path.isfile(f): stop(f"file not found: {p}")
            o.write(open(f, "rb").read())
    n = os.path.getsize(video)
    if n != j.get("bytes"): stop("the video file is not complete.")
    w, h, d = size_of(video); reel = h > w and 3 <= d <= 90
    pid, tok = page_token(); say(f"page found: {pid} | {w}x{h}, {d:.0f} s | {'reel' if reel else 'video'}")
    body = open(video, "rb").read()
    if reel:
        c, r = post(API, f"{pid}/video_reels", tok, upload_phase="start")
        if c != 200 or "video_id" not in r: stop(f"Facebook refused the start ({why(c, r)})")
        vid = r["video_id"]
        c, r = web("POST", f"{UP}/video-upload{V}{vid}", body, {"Authorization": "OAuth " + tok, "offset": "0", "file_size": str(n), "Content-Type": "application/octet-stream"})
        if c != 200 or not r.get("success"): stop(f"the file did not go up ({why(c, r)}). Nothing was published.")
        c, r = post(API, f"{pid}/video_reels", tok, video_id=vid, upload_phase="finish", video_state="PUBLISHED", description=text, title=title)
        if c != 200 or not r.get("success"): stop(f"publishing was not confirmed ({why(c, r)}). Look at the page before trying again.")
    else:
        c, r = get("debug_token", KEY, input_token=KEY); app = r.get("data", {}).get("app_id")
        if not app: stop(f"cannot read the app number ({why(c, r)})")
        c, r = post(API, f"{app}/uploads", KEY, file_name="video.mp4", file_length=n, file_type="video/mp4")
        if c != 200 or "id" not in r: stop(f"Facebook refused the start ({why(c, r)})")
        c, r = web("POST", f"{API}{V}{r['id']}", body, {"Authorization": "OAuth " + KEY, "file_offset": "0", "Content-Type": "application/octet-stream"})
        if c != 200 or "h" not in r: stop(f"the file did not go up ({why(c, r)}). Nothing was published.")
        c, r = post(VID, f"{pid}/videos", tok, title=title, description=text, fbuploader_video_file_chunk=r["h"])
        if c != 200 or "id" not in r: stop(f"publishing was not confirmed ({why(c, r)}). Look at the page before trying again.")
        vid = r["id"]
    say(f"SENT TO FACEBOOK: video {vid}")
    # Facebook has accepted it. Nothing below may fail the run.
    for _ in range(3 if TEST else 40):
        c, r = get(vid, tok, fields="status,permalink_url"); s = r.get("status", {}).get("video_status")
        if s in ("ready", "error"): break
        time.sleep(0 if TEST else 15)
    say(f"STATUS: {s or 'unknown'} {r.get('permalink_url', '')}")
main()
