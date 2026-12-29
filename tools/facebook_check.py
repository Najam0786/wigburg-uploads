"""Read-only check of the Facebook key. Posts nothing and never prints the key."""
import json, os, urllib.request, urllib.parse, urllib.error, datetime
KEY = os.environ.get("FB_KEY", "").strip()
API = "https://graph.facebook.com/v23.0/"
def get(path, token=KEY, **q):
    r = urllib.request.Request(API + path + "?" + urllib.parse.urlencode(q), headers={"Authorization": "Bearer " + token})
    try:
        return json.load(urllib.request.urlopen(r, timeout=30))
    except urllib.error.HTTPError as e:
        try: x = json.load(e).get("error", {})
        except Exception: x = {}
        return {"error": x.get("message", str(e)).replace(token, "***"), "code": x.get("code")}
print("key present:", bool(KEY), "length:", len(KEY))
PAGE = "wigburggenai"; same = lambda n: "".join((n or "").lower().split()) == PAGE
me = get("me", fields="id,name"); print("key belongs to:", "our page" if same(me.get("name")) else "a person" if me.get("id") else "nobody", me.get("error", ""))
c = get("me", fields="category,is_published"); print("page published:", c.get("is_published"), c.get("error", ""))
d = get("debug_token", input_token=KEY)
i = d.get("data", {}); day = lambda t: "never" if t == 0 else str(datetime.datetime.fromtimestamp(t, datetime.timezone.utc).date()) if t else "?"
print("type:", i.get("type"), "| app:", i.get("application"), i.get("app_id"), "| valid:", i.get("is_valid"), "| ends:", day(i.get("expires_at")), "| data access ends:", day(i.get("data_access_expires_at")), d.get("error", ""))
print("allowed:", ", ".join(i.get("scopes", [])))
a = get("me/accounts", fields="id,name,tasks")
for p in a.get("data", []): print("page:", "ours" if same(p["name"]) else "another one", "tasks:", ",".join(p.get("tasks", [])))
print("pages error:", a.get("error", "none"))
