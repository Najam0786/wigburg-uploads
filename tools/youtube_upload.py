"""Uploads the one video described in post/job.json to Wigburg Gen AI. Standard library only."""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request
CHANNEL = "UCFWQGxKQOwYGKdcWZZmsdyw"
TEST = os.environ.get("YT_TEST")
TOKEN = (TEST or "https://oauth2.googleapis.com") + "/token"
API = TEST or "https://www.googleapis.com"
STEP = 16 * 1024 * 1024

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None
OPEN = urllib.request.build_opener(NoRedirect)

def web(method, url, data=None, headers=None):
    q = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with OPEN.open(q, timeout=600) as a: return a.status, a.read(), a.headers
    except urllib.error.HTTPError as e: return e.code, e.read(), e.headers

def why(code, body):
    try:
        e = json.loads(body).get("error")
        return f"{code}: {e['message'] if isinstance(e, dict) else e}"
    except Exception: return f"code {code}"

def stop(m): print("STOPPED:", m); sys.exit(1)

def inside(p):
    f = os.path.realpath(os.path.join("post", p))
    if not f.startswith(os.path.realpath("post") + os.sep) or not os.path.isfile(f): stop(f"file not found: {p}")
    return f

def main():
    raw = os.environ.get("YT_KEY", "").strip()
    if not raw: stop("the YT_KEY secret has not been added yet.")
    try: k = json.loads(raw); form = {x: k[x] for x in ("client_id", "client_secret", "refresh_token")}
    except Exception: stop("the YT_KEY secret is not in the right form. Copy it again with the helper.")
    j = json.load(open("post/job.json", encoding="utf-8"))
    title, text = j.get("title", ""), j.get("description", "")
    if not title or len(title) > 100: stop("the title is empty or over 100 characters.")
    if len(text.encode()) > 5000 or any(c in title + text for c in "<>"): stop("the description is too long, or the text has < or >.")
    if j.get("privacy") not in ("public", "private", "unlisted"): stop("the privacy setting is missing.")
    parts = [inside(p) for p in ([j["video"]] if isinstance(j["video"], str) else j["video"])]
    thumb = inside(j["thumbnail"]) if j.get("thumbnail") else None
    video = "/tmp/video.mp4"
    with open(video, "wb") as o:
        for p in parts:
            with open(p, "rb") as f:
                while b := f.read(1 << 20): o.write(b)
    size = os.path.getsize(video)
    if size != j.get("bytes"): stop("the video file is not complete.")
    c, b, _ = web("POST", TOKEN, urllib.parse.urlencode({**form, "grant_type": "refresh_token"}).encode(), {"Content-Type": "application/x-www-form-urlencoded"})
    if c != 200: stop(f"Google did not accept the sign-in ({why(c, b)}). It may have run out.")
    auth = {"Authorization": "Bearer " + json.loads(b)["access_token"]}
    c, b, _ = web("GET", API + "/youtube/v3/channels?part=id&mine=true", headers=auth)
    if c != 200: stop(f"channel check failed ({why(c, b)})")
    if [i["id"] for i in json.loads(b).get("items", [])] != [CHANNEL]: stop("this sign-in is for a different channel.")
    status = {"privacyStatus": j["privacy"], "selfDeclaredMadeForKids": bool(j.get("madeForKids", False)), "embeddable": True}
    if "syntheticMedia" in j: status["containsSyntheticMedia"] = bool(j["syntheticMedia"])
    snip = {"title": title, "description": text, "categoryId": str(j.get("category", "24")), "defaultLanguage": "en", "defaultAudioLanguage": "en"}
    if j.get("tags"): snip["tags"] = j["tags"]
    c, b, h = web("POST", API + "/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status", json.dumps({"snippet": snip, "status": status}).encode(),
                  {**auth, "Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"})
    if c != 200 or not h.get("Location"): stop(f"YouTube refused the upload ({why(c, b)})")
    to, at, bad, vid = h["Location"], 0, 0, None
    with open(video, "rb") as f:
        ask = False
        while not vid:
            f.seek(at); d = b"" if ask else f.read(STEP)
            rng = f"bytes */{size}" if ask else f"bytes {at}-{at + len(d) - 1}/{size}"
            try: c, b, h = web("PUT", to, d, {**auth, "Content-Range": rng})
            except (urllib.error.URLError, OSError): c, b, h = 0, b"", {}
            if c in (200, 201): vid = json.loads(b)["id"]
            elif c == 308:
                new = int(h["Range"].rsplit("-", 1)[1]) + 1 if h.get("Range") else 0
                bad = 0 if new > at else bad + 1; at, ask = new, False
                if bad > 8: stop("the upload is not moving. Check YouTube Studio before trying again.")
                print(f"  {100 * at // size}%", flush=True)
            elif c == 0 or c >= 500:
                bad += 1; ask = True
                if bad > 8: stop("the connection kept failing. Check YouTube Studio before trying again.")
                time.sleep(0 if TEST else min(60, 2 ** bad))
            else: stop(f"YouTube stopped the upload ({why(c, b)})")
    print(f"UPLOADED: https://www.youtube.com/watch?v={vid}", flush=True)
    # The video is up. Nothing below may fail the run.
    try:
        if thumb:
            c, b, _ = web("POST", f"{API}/upload/youtube/v3/thumbnails/set?videoId={vid}&uploadType=media", open(thumb, "rb").read(),
                          {**auth, "Content-Type": "image/png" if thumb.endswith(".png") else "image/jpeg"})
            print("THUMBNAIL:", "ok" if c == 200 else why(c, b))
        c, b, _ = web("GET", f"{API}/youtube/v3/videos?part=status&id={vid}", headers=auth)
        print("PRIVACY:", json.loads(b)["items"][0]["status"]["privacyStatus"])
    except Exception as e: print("Note: the video is up, but a last check failed:", type(e).__name__)
main()
