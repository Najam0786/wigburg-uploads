"""Keeps videos private inside a public repo. Needs only python3 and openssl.
lock:   python3 tools/locked.py lock <folder with job.json and the video>   -> writes post/locked/
unlock: python3 tools/locked.py unlock   (on GitHub, with the VIDEO_KEY secret) -> writes post/job.json and the files
Anybody may read lock.pub: it can only lock. Only VIDEO_KEY can open."""
import base64, hashlib, hmac, os, re, secrets, shutil, subprocess, sys, tarfile, tempfile
PUB, BOX, PART = "lock.pub", "post/locked", 90 * 1024 * 1024
OAEP = ["-pkeyopt", "rsa_padding_mode:oaep", "-pkeyopt", "rsa_oaep_md:sha256"]

def stop(m): print("STOPPED:", m); sys.exit(1)
def ssl(*a, **k):
    r = subprocess.run(["openssl", *a], capture_output=True, **k)
    if r.returncode: stop(f"openssl {a[0]} failed.")
    return r.stdout
def crypt(way, key, iv, src, dst):
    ssl("enc", way, "-aes-256-ctr", "-K", key.hex(), "-iv", iv.hex(), "-in", src, "-out", dst)
def seal(key, path):
    h = hmac.new(key, digestmod=hashlib.sha256)
    with open(path, "rb") as f:
        while b := f.read(1 << 20): h.update(b)
    return h.digest()

def lock(folder):
    if not os.path.isfile(os.path.join(folder, "job.json")): stop("job.json is missing.")
    shutil.rmtree(BOX, ignore_errors=True); os.makedirs(BOX)
    with tempfile.TemporaryDirectory() as t:
        with tarfile.open(t + "/a", "w") as z:
            for n in sorted(os.listdir(folder)): z.add(os.path.join(folder, n), n, recursive=False)
        k = secrets.token_bytes(80)                       # 32 to lock, 32 to seal, 16 to start
        crypt("-e", k[:32], k[64:], t + "/a", t + "/b")
        open(t + "/k", "wb").write(k + seal(k[32:64], t + "/b"))
        ssl("pkeyutl", "-encrypt", "-pubin", "-inkey", PUB, *OAEP, "-in", t + "/k", "-out", BOX + "/key")
        with open(t + "/b", "rb") as f:
            n = 0
            while b := f.read(PART): open(f"{BOX}/part{n:03d}", "wb").write(b); n += 1
    print("locked in", n, "part(s)")

def unlock():
    raw = os.environ.get("VIDEO_KEY", "").strip()
    if not raw: stop("the VIDEO_KEY secret has not been added yet.")
    try: pem = raw.encode() if raw.startswith("-----") else base64.b64decode("".join(raw.split()), validate=True)
    except Exception: stop("the VIDEO_KEY secret is not in the right form. Copy it again.")
    with tempfile.TemporaryDirectory() as t:
        fd = os.open(t + "/p", os.O_WRONLY | os.O_CREAT, 0o600); os.write(fd, pem); os.close(fd)
        k = ssl("pkeyutl", "-decrypt", "-inkey", t + "/p", *OAEP, "-in", BOX + "/key")
        if len(k) != 112: stop("the lock does not fit.")
        with open(t + "/b", "wb") as o:
            for n in sorted(x for x in os.listdir(BOX) if x.startswith("part")):
                with open(f"{BOX}/{n}", "rb") as f: shutil.copyfileobj(f, o)
        if not hmac.compare_digest(seal(k[32:64], t + "/b"), k[80:]): stop("the video is damaged or incomplete.")
        crypt("-d", k[:32], k[64:80], t + "/b", t + "/a")
        with tarfile.open(t + "/a") as z:
            for m in z:
                if not m.isfile() or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", m.name): stop("unexpected file name.")
                with open("post/" + m.name, "wb") as o: shutil.copyfileobj(z.extractfile(m), o)
    print("unlocked")

if __name__ == "__main__":
    if sys.argv[1:] == ["unlock"]: unlock()
    elif len(sys.argv) == 3 and sys.argv[1] == "lock": lock(sys.argv[2])
    else: stop("use lock <folder> or unlock")
