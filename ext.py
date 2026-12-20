"""BlazeNodes extensions: nodes, branding, per-user limits, ID/password terminal, admin tools."""
import base64, hashlib, hmac, io, json, os, re, secrets, threading, time, urllib.error, urllib.request, zipfile
from urllib.parse import urlparse, parse_qs

UA = "BlazeNodes-Panel/1.0"
ROOT = os.path.dirname(os.path.abspath(__file__))
DEFAULTS = {"company": "BlazeNodes VPS", "tagline": "Fast, free virtual servers on demand.", "logo": "",
            "vcpus": "2", "ram_mb": "2048", "disk_gb": "10", "panel_url": ""}
TICKETS = {}
ONLINE_SECS = 90

def setting(c, k):
    r = c.execute("SELECT value FROM settings WHERE key=?", (k,)).fetchone()
    return r[0] if r else DEFAULTS.get(k, "")

def put(c, k, v): c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, str(v)))

def specs(c): return {"vcpus": int(setting(c, "vcpus")), "ram_mb": int(setting(c, "ram_mb")), "disk_gb": int(setting(c, "disk_gb"))}

def apply_env(c):
    s = specs(c)
    os.environ["FN_VM_VCPUS"], os.environ["FN_VM_RAM_MB"], os.environ["FN_VM_DISK_GB"] = str(s["vcpus"]), str(s["ram_mb"]), str(s["disk_gb"])

def new_public_id(c):
    while True:
        p = "BN-" + secrets.token_hex(3).upper()
        if not c.execute("SELECT 1 FROM machines WHERE public_id=?", (p,)).fetchone(): return p

def backfill(c):
    for r in c.execute("SELECT id FROM machines WHERE public_id IS NULL OR public_id=''").fetchall():
        c.execute("UPDATE machines SET public_id=? WHERE id=?", (new_public_id(c), r["id"]))

def init_ext(S, c):
    c.executescript("""CREATE TABLE IF NOT EXISTS nodes(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'kvm',
      region TEXT NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '', token TEXT NOT NULL UNIQUE, max_vms INTEGER NOT NULL DEFAULT 0,
      enabled INTEGER NOT NULL DEFAULT 1, last_seen INTEGER NOT NULL DEFAULT 0, stats TEXT NOT NULL DEFAULT '{}', created_at INTEGER NOT NULL);""")
    have = {r["name"] for r in c.execute("PRAGMA table_info(users)")}
    if "vps_limit" not in have: c.execute("ALTER TABLE users ADD COLUMN vps_limit INTEGER")
    if "banned" not in have: c.execute("ALTER TABLE users ADD COLUMN banned INTEGER NOT NULL DEFAULT 0")
    for k, v in DEFAULTS.items(): c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))
    backfill(c); apply_env(c)

# ---------- nodes ----------
def node_call(n, method, path, payload=None, timeout=30):
    if not n["url"]: raise S_ERR(502, "Node has no URL yet. Start the node agent so it registers itself.")
    req = urllib.request.Request(n["url"].rstrip("/") + path, method=method, data=json.dumps(payload).encode() if payload is not None else None,
                                 headers={"Authorization": "Bearer " + n["token"], "Content-Type": "application/json", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try: msg = json.loads(e.read()).get("error", "")
        except Exception: msg = ""
        raise RuntimeError(msg or f"Node returned HTTP {e.code}")
    except Exception as e: raise RuntimeError(f"Node unreachable: {e}")

S_ERR = Exception

def sign_ticket(token, vm, ttl=90):
    p = base64.urlsafe_b64encode(json.dumps({"vm": vm, "exp": int(time.time()) + ttl}).encode()).decode().rstrip("=")
    return p + "." + hmac.new(token.encode(), p.encode(), hashlib.sha256).hexdigest()

def online(n): return bool(n["enabled"]) and bool(n["url"]) and time.time() - n["last_seen"] < ONLINE_SECS

def node_dto(c, n):
    cnt = c.execute("SELECT COUNT(*) FROM machines WHERE node_id=?", (n["id"],)).fetchone()[0]
    try: st = json.loads(n["stats"] or "{}")
    except Exception: st = {}
    return {"id": n["id"], "name": n["name"], "kind": n["kind"], "region": n["region"], "url": n["url"], "maxVms": n["max_vms"], "enabled": bool(n["enabled"]),
            "online": online(n), "lastSeen": n["last_seen"], "stats": st, "machines": cnt, "token": n["token"]}

def pick_node(c, kind, node_id=None):
    best = None
    for n in c.execute("SELECT * FROM nodes WHERE kind=?" + (" AND id=?" if node_id else ""), (kind, node_id) if node_id else (kind,)).fetchall():
        if not online(n): continue
        cnt = c.execute("SELECT COUNT(*) FROM machines WHERE node_id=?", (n["id"],)).fetchone()[0]
        if n["max_vms"] and cnt >= n["max_vms"]: continue
        load = cnt / n["max_vms"] if n["max_vms"] else cnt / 1000
        if best is None or load < best[0]: best = (load, n)
    return best[1] if best else None

def remote_job(S, rid, node_id, name, pw, sp):
    c = S.db()
    try:
        n = c.execute("SELECT * FROM nodes WHERE id=?", (node_id,)).fetchone()
        node_call(n, "POST", "/v1/create", {"name": name, "password": pw, **sp}, timeout=1500)
        c.execute("UPDATE machines SET status='ready', error='', ip=? WHERE id=?", ("node:" + n["name"], rid))
    except Exception as e:
        print("NODE PROVISION FAILED", name, repr(e))
        c.execute("UPDATE machines SET status='error', error=? WHERE id=?", (str(e)[:300], rid))
    finally: c.close()

def remote_row(S, c, owner_id, n, region="", sp=None):
    sp = sp or specs(c)
    name = "fn-" + secrets.token_hex(4); pw = secrets.token_urlsafe(24).replace("-", "").replace("_", "")[:20]; now = int(time.time())
    rid = c.execute("""INSERT INTO machines(name,region,ip,ssh_user,ssh_password,owner_id,claimed_at,created_at,kind,vm_name,status,ssh_port,node_id,virt,public_id,plan_vcpus,plan_ram,plan_disk)
        VALUES(?,?,?,?,?,?,?,?,'node',?,'provisioning',0,?,?,?,?,?,?)""",
        (name, region or n["region"], "pending", "root", pw, owner_id, now if owner_id else None, now, name, n["id"], n["kind"], new_public_id(c), sp["vcpus"], sp["ram_mb"], sp["disk_gb"])).lastrowid
    return rid, (rid, n["id"], name, pw, sp)

def local_row(S, c, owner_id, region=""):
    rid, name, pw, port = S.new_vm_row(c, owner_id, region); s = specs(c)
    c.execute("UPDATE machines SET virt='kvm', public_id=?, plan_vcpus=?, plan_ram=?, plan_disk=? WHERE id=?", (new_public_id(c), s["vcpus"], s["ram_mb"], s["disk_gb"], rid))
    return rid, (name, pw, port)

def start_remote(S, job): threading.Thread(target=remote_job, args=(S,) + tuple(job), daemon=True).start()

def node_destroy(S, c, r):
    n = c.execute("SELECT * FROM nodes WHERE id=?", (r["node_id"],)).fetchone()
    if n and n["url"]:
        try: node_call(n, "POST", "/v1/destroy", {"name": r["vm_name"]}, timeout=120)
        except Exception as e: print("node destroy failed (row removed anyway):", e)

def kinds_available(S, c):
    k = set()
    for n in c.execute("SELECT * FROM nodes").fetchall():
        if online(n): k.add(n["kind"])
    if S.P.host_ready(): k.add("kvm")
    return sorted(k)

def dto(S, c, r, secret=False, nodes=None):
    sp = specs(c)
    d = S.machine_dto(r, secret)
    nn = (nodes or {}).get(r["node_id"]) if r["node_id"] else None
    d.update({"publicId": r["public_id"], "virt": r["virt"] or ("kvm" if r["kind"] == "kvm" else "manual"), "node": nn,
              "vcpus": r["plan_vcpus"] or sp["vcpus"], "ramMb": r["plan_ram"] or sp["ram_mb"], "diskGb": r["plan_disk"] or sp["disk_gb"],
              "ssh": r["kind"] != "node"})
    return d

def node_names(c): return {n["id"]: n["name"] for n in c.execute("SELECT id,name FROM nodes")}

def build_zip(S, n, panel):
    kind = n["kind"]; top = f"blazenode-{kind}-{re.sub(r'[^A-Za-z0-9_-]', '-', n['name'])}"
    cfg = {"name": n["name"], "kind": kind, "token": n["token"], "panel": panel, "port": 9100, "data_dir": "data", "tunnel": True}
    files = {"node_agent.py": os.path.join(ROOT, "nodes", "node_agent.py"), "start.sh": os.path.join(ROOT, "nodes", kind, "start.sh"),
             "setup.sh": os.path.join(ROOT, "nodes", kind, "setup.sh"), "README.txt": os.path.join(ROOT, "nodes", kind, "README.txt")}
    if kind == "kvm": files.update({"provisioner.py": os.path.join(ROOT, "provisioner.py"), "forwarder.py": os.path.join(ROOT, "forwarder.py")})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for arc, path in files.items():
            zi = zipfile.ZipInfo(f"{top}/{arc}"); zi.external_attr = (0o755 if arc.endswith((".sh", ".py")) else 0o644) << 16; zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, open(path, "rb").read())
        zi = zipfile.ZipInfo(f"{top}/config.json"); zi.external_attr = 0o600 << 16
        z.writestr(zi, json.dumps(cfg, indent=2))
    return top + ".zip", buf.getvalue()

def num(d, k, lo, hi, default=None):
    v = d.get(k, default)
    try: v = int(v)
    except (TypeError, ValueError): raise ValueError(f"{k} must be a number.")
    if v < lo or v > hi: raise ValueError(f"{k} must be between {lo} and {hi}.")
    return v

# ---------- routes ----------
def handle(h, method, path, c, S):
    global S_ERR
    S_ERR = S.ApiError
    E = S.ApiError
    ip = h.client_address[0]

    if path == "/api/branding" and method == "GET":
        s = specs(c)
        return h.send_json(200, {"company": setting(c, "company"), "tagline": setting(c, "tagline"), "logo": setting(c, "logo"), "specs": {"vcpus": s["vcpus"], "ramGb": round(s["ram_mb"] / 1024, 2), "diskGb": s["disk_gb"]}}) or True

    if path == "/api/me" and method == "GET":
        u = h.session_user(c); s = specs(c); backfill(c)
        avail = c.execute("SELECT COUNT(*) FROM machines WHERE owner_id IS NULL AND status='ready'").fetchone()[0]
        auto = setting(c, "auto_provision") == "1" if False else S.get_setting(c, "auto_provision") == "1"
        kinds = kinds_available(S, c) if auto else []
        lim = (u["vps_limit"] if u and u["vps_limit"] else S.get_limit(c))
        return h.send_json(200, {"user": {"email": u["email"], "isAdmin": bool(u["is_admin"])} if u else None, "limit": lim, "available": avail,
            "autoProvision": auto and bool(kinds), "kinds": kinds, "specs": {"vcpus": s["vcpus"], "ramGb": round(s["ram_mb"] / 1024, 2), "diskGb": s["disk_gb"]},
            "demo": S.P.cfg.dry, "needsSetup": not S.admin_exists(c), "company": setting(c, "company")}) or True

    if path == "/api/machines/mine" and method == "GET":
        u = h.require_user(c); backfill(c); nn = node_names(c)
        rows = c.execute("SELECT * FROM machines WHERE owner_id=? ORDER BY claimed_at DESC", (u["id"],)).fetchall()
        return h.send_json(200, {"machines": [dto(S, c, r, True, nn) for r in rows]}) or True

    if path == "/api/claim" and method == "POST":
        u = h.require_user(c); d = h.body(); kind = d.get("kind") if d.get("kind") in ("kvm", "lxc") else "kvm"
        job = rjob = None
        c.execute("BEGIN IMMEDIATE")
        try:
            have = c.execute("SELECT COUNT(*) FROM machines WHERE owner_id=?", (u["id"],)).fetchone()[0]
            lim = u["vps_limit"] or S.get_limit(c)
            if have >= lim: raise E(403, f"Limit reached: {lim} server{'s' if lim > 1 else ''} per account.")
            m = c.execute("SELECT * FROM machines WHERE owner_id IS NULL AND status='ready' ORDER BY id LIMIT 1").fetchone()
            if m:
                c.execute("UPDATE machines SET owner_id=?, claimed_at=? WHERE id=?", (u["id"], int(time.time()), m["id"])); mid = m["id"]
            elif S.get_setting(c, "auto_provision") == "1":
                n = pick_node(c, kind)
                if n: mid, rjob = remote_row(S, c, u["id"], n)
                elif kind == "kvm" and S.P.host_ready() and S.kvm_count(c) < S.P.cfg.max_vms: mid, job = local_row(S, c, u["id"])
                else: raise E(409, f"No {kind.upper()} capacity available right now. Try the other type or check back soon.")
            else: raise E(409, "No machines available right now. Check back soon.")
            backfill(c)
            m = c.execute("SELECT * FROM machines WHERE id=?", (mid,)).fetchone()
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK"); raise
        if job: S.start_job(mid, *job)
        if rjob: start_remote(S, rjob)
        return h.send_json(200, {"machine": dto(S, c, m, True, node_names(c))}) or True

    mm = re.fullmatch(r"/api/machines/(\d+)", path)
    if mm and method == "DELETE":
        u = h.require_user(c)
        r = c.execute("SELECT * FROM machines WHERE id=? AND owner_id=?", (int(mm.group(1)), u["id"])).fetchone()
        if not r: raise E(404, "Machine not found.")
        if r["kind"] not in ("kvm", "node"): raise E(403, "Only servers created by the platform can be destroyed here.")
        if r["status"] == "provisioning": raise E(409, "Still provisioning. Try again in a moment.")
        S.destroy_row(c, r); return h.send_json(200, {"ok": True}) or True

    mm = re.fullmatch(r"/api/machines/(\d+)/power", path)
    if mm and method == "POST":
        u = h.require_user(c); act = h.body().get("action")
        r = c.execute("SELECT * FROM machines WHERE id=?", (int(mm.group(1)),)).fetchone()
        if not r or (r["owner_id"] != u["id"] and not u["is_admin"]): raise E(404, "Machine not found.")
        if r["kind"] != "node" or r["virt"] != "lxc" or act not in ("start", "stop", "restart"): raise E(400, "Power control is available for LXC containers only.")
        n = c.execute("SELECT * FROM nodes WHERE id=?", (r["node_id"],)).fetchone()
        try: node_call(n, "POST", "/v1/power", {"name": r["vm_name"], "action": act}, timeout=90)
        except RuntimeError as e: raise E(502, str(e))
        return h.send_json(200, {"ok": True}) or True

    if path == "/api/terminal/auth" and method == "POST":
        S.throttle("term:" + ip, 12, 300); d = h.body()
        pid = str(d.get("id", "")).strip().upper(); pw = str(d.get("password", ""))
        r = c.execute("SELECT * FROM machines WHERE public_id=?", (pid,)).fetchone()
        ok = bool(r) and hmac.compare_digest(pw.encode(), (r["ssh_password"] or "").encode())
        if not ok: raise E(401, "Invalid server ID or password.")
        if r["status"] != "ready": raise E(409, "This server is not ready yet.")
        info = {"name": r["name"], "publicId": r["public_id"], "virt": r["virt"] or "kvm"}
        if r["kind"] == "node":
            n = c.execute("SELECT * FROM nodes WHERE id=?", (r["node_id"],)).fetchone()
            if not n or not online(n): raise E(503, "The node hosting this server is offline.")
            ws = re.sub(r"^http", "ws", n["url"].rstrip("/")) + "/term?ticket=" + sign_ticket(n["token"], r["vm_name"])
            return h.send_json(200, {**info, "ws": ws, "direct": True}) or True
        t = secrets.token_urlsafe(24); TICKETS[t] = (r["id"], time.time() + 60)
        for k in [k for k, v in TICKETS.items() if v[1] < time.time()]: TICKETS.pop(k, None)
        return h.send_json(200, {**info, "ws": "/api/terminal?ticket=" + t, "direct": False}) or True

    if path == "/api/node/heartbeat" and method == "POST":
        S.throttle("hb:" + ip, 300, 300); d = h.body()
        n = c.execute("SELECT * FROM nodes WHERE token=?", (str(d.get("token", "")),)).fetchone()
        if not n: raise E(401, "Unknown node token.")
        url = str(d.get("url", "")).strip().rstrip("/")
        if url and not re.fullmatch(r"https?://[^\s]+", url): raise E(400, "Bad URL.")
        c.execute("UPDATE nodes SET url=?, last_seen=?, stats=? WHERE id=?", (url or n["url"], int(time.time()), json.dumps(d.get("stats") or {})[:2000], n["id"]))
        return h.send_json(200, {"ok": True, "name": n["name"]}) or True

    if not path.startswith("/api/admin"): return False
    me = h.require_admin(c)
    nn = None

    if path == "/api/admin/overview" and method == "GET":
        backfill(c); nn = node_names(c)
        rows = c.execute("SELECT m.*, u.email AS owner_email FROM machines m LEFT JOIN users u ON u.id=m.owner_id ORDER BY m.id DESC").fetchall()
        ms = [dict(dto(S, c, r, True, nn), owner=r["owner_email"]) for r in rows]
        nodes = [node_dto(c, n) for n in c.execute("SELECT * FROM nodes ORDER BY id")]
        s = specs(c)
        return h.send_json(200, {"machines": ms, "nodes": nodes, "users": c.execute("SELECT COUNT(*) FROM users").fetchone()[0], "limit": S.get_limit(c),
            "autoProvision": S.get_setting(c, "auto_provision") == "1", "maxVms": S.P.cfg.max_vms, "kvmCount": S.kvm_count(c), "hostReady": S.P.host_ready(),
            "settings": {"company": setting(c, "company"), "tagline": setting(c, "tagline"), "logo": setting(c, "logo"), "panelUrl": setting(c, "panel_url"), **s}}) or True

    if path == "/api/admin/settings" and method == "PUT":
        d = h.body()
        try:
            lim = num(d, "limit", 1, 1000, S.get_limit(c)); v = num(d, "vcpus", 1, 64, 2); ram = num(d, "ramMb", 256, 524288, 2048); dk = num(d, "diskGb", 1, 4000, 10)
        except ValueError as e: raise E(400, str(e))
        company = str(d.get("company", "")).strip()[:40] or "BlazeNodes VPS"; logo = d.get("logo", None)
        if logo is not None and logo != "" and not (isinstance(logo, str) and re.match(r"data:image/(png|jpeg|webp|svg\+xml|gif);base64,", logo) and len(logo) < 600000): raise E(400, "Logo must be a PNG, JPG, WEBP, GIF or SVG under 400 KB.")
        panel = str(d.get("panelUrl", "")).strip().rstrip("/")
        if panel and not re.fullmatch(r"https?://[^\s]+", panel): raise E(400, "Panel URL must start with http:// or https://")
        c.execute("UPDATE settings SET value=? WHERE key='vps_limit'", (str(lim),))
        c.execute("UPDATE settings SET value=? WHERE key='auto_provision'", ("1" if d.get("autoProvision", True) else "0",))
        for k, val in (("company", company), ("tagline", str(d.get("tagline", ""))[:120]), ("vcpus", v), ("ram_mb", ram), ("disk_gb", dk), ("panel_url", panel)): put(c, k, val)
        if logo is not None: put(c, "logo", logo)
        apply_env(c); return h.send_json(200, {"ok": True}) or True

    # nodes
    if path == "/api/admin/nodes" and method == "POST":
        d = h.body(); name = str(d.get("name", "")).strip()[:40]; kind = d.get("kind")
        if not name or kind not in ("kvm", "lxc"): raise E(400, "Name and a node type (kvm or lxc) are required.")
        url = str(d.get("url", "")).strip().rstrip("/")
        if url and not re.fullmatch(r"https?://[^\s]+", url): raise E(400, "URL must start with http(s)://")
        try: mx = num(d, "maxVms", 0, 10000, 0)
        except ValueError as e: raise E(400, str(e))
        nid = c.execute("INSERT INTO nodes(name,kind,region,url,token,max_vms,created_at) VALUES(?,?,?,?,?,?,?)",
                        (name, kind, str(d.get("region", ""))[:60], url, secrets.token_urlsafe(32), mx, int(time.time()))).lastrowid
        return h.send_json(200, {"node": node_dto(c, c.execute("SELECT * FROM nodes WHERE id=?", (nid,)).fetchone())}) or True
    mm = re.fullmatch(r"/api/admin/nodes/(\d+)(/zip|/ping)?", path)
    if mm:
        n = c.execute("SELECT * FROM nodes WHERE id=?", (int(mm.group(1)),)).fetchone()
        if not n: raise E(404, "Node not found.")
        if mm.group(2) == "/zip" and method == "GET":
            q = parse_qs(urlparse(h.path).query); panel = (q.get("panel", [""])[0] or setting(c, "panel_url")).strip().rstrip("/")
            if not panel:
                proto = h.headers.get("X-Forwarded-Proto") or ("https" if S.SECURE_COOKIE else "http"); panel = f"{proto}://{h.headers.get('Host')}"
            fn, data = build_zip(S, n, panel)
            h.send_response(200); h.send_header("Content-Type", "application/zip"); h.send_header("Content-Disposition", f'attachment; filename="{fn}"')
            h.send_header("Content-Length", str(len(data))); h.send_header("Cache-Control", "no-store"); h.end_headers(); h.wfile.write(data); return True
        if mm.group(2) == "/ping" and method == "POST":
            try:
                st = node_call(n, "GET", "/v1/stats", timeout=15)
                c.execute("UPDATE nodes SET last_seen=?, stats=? WHERE id=?", (int(time.time()), json.dumps(st)[:2000], n["id"]))
            except RuntimeError as e: raise E(502, str(e))
            return h.send_json(200, {"ok": True}) or True
        if method == "PUT":
            d = h.body(); url = str(d.get("url", n["url"])).strip().rstrip("/")
            if url and not re.fullmatch(r"https?://[^\s]+", url): raise E(400, "URL must start with http(s)://")
            try: mx = num(d, "maxVms", 0, 10000, n["max_vms"])
            except ValueError as e: raise E(400, str(e))
            c.execute("UPDATE nodes SET name=?, region=?, url=?, max_vms=?, enabled=? WHERE id=?", (str(d.get("name", n["name"])).strip()[:40] or n["name"], str(d.get("region", n["region"]))[:60], url, mx, 1 if d.get("enabled", True) else 0, n["id"]))
            return h.send_json(200, {"ok": True}) or True
        if method == "DELETE":
            for r in c.execute("SELECT * FROM machines WHERE node_id=?", (n["id"],)).fetchall(): S.destroy_row(c, r)
            c.execute("DELETE FROM nodes WHERE id=?", (n["id"],)); return h.send_json(200, {"ok": True}) or True

    # servers
    if path == "/api/admin/machines/create" and method == "POST":
        d = h.body(); owner = None
        email = str(d.get("email", "")).strip().lower()
        if email:
            o = c.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
            if not o: raise E(404, "No user with that email.")
            owner = o["id"]
        kind = d.get("kind") if d.get("kind") in ("kvm", "lxc") else "kvm"
        try:
            cnt = num(d, "count", 1, 20, 1); base = specs(c)
            sp = {"vcpus": num(d, "vcpus", 1, 64, base["vcpus"]), "ram_mb": num(d, "ramMb", 256, 524288, base["ram_mb"]), "disk_gb": num(d, "diskGb", 1, 4000, base["disk_gb"])}
        except ValueError as e: raise E(400, str(e))
        nid = int(d["nodeId"]) if str(d.get("nodeId", "")).isdigit() else None
        jobs, ljobs = [], []
        c.execute("BEGIN IMMEDIATE")
        try:
            for _ in range(cnt):
                n = pick_node(c, kind, nid) if (nid or True) else None
                if nid and not n: raise E(409, "That node is offline, full or the wrong type.")
                if n: jobs.append(remote_row(S, c, owner, n, sp=sp)[1])
                elif kind == "kvm" and not nid and S.P.host_ready() and S.kvm_count(c) < S.P.cfg.max_vms: ljobs.append(local_row(S, c, owner))
                else: raise E(409, f"No {kind.upper()} capacity available. Add or enable a node.")
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK"); raise
        for j in jobs: start_remote(S, j)
        for rid, j in ljobs: S.start_job(rid, *j)
        return h.send_json(200, {"started": len(jobs) + len(ljobs)}) or True

    mm = re.fullmatch(r"/api/admin/machines/(\d+)(/release|/assign)?", path)
    if mm:
        r = c.execute("SELECT * FROM machines WHERE id=?", (int(mm.group(1)),)).fetchone()
        if not r: raise E(404, "Machine not found.")
        if mm.group(2) == "/assign" and method == "POST":
            email = str(h.body().get("email", "")).strip().lower()
            o = c.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
            if not o: raise E(404, "No user with that email.")
            c.execute("UPDATE machines SET owner_id=?, claimed_at=? WHERE id=?", (o["id"], int(time.time()), r["id"])); return h.send_json(200, {"ok": True}) or True
        if mm.group(2) == "/release" and method == "POST":
            if r["kind"] in ("kvm", "node"): S.destroy_row(c, r)
            else: c.execute("UPDATE machines SET owner_id=NULL, claimed_at=NULL WHERE id=?", (r["id"],))
            return h.send_json(200, {"ok": True}) or True
        if not mm.group(2) and method == "DELETE":
            if r["status"] == "provisioning": raise E(409, "Still provisioning.")
            S.destroy_row(c, r); return h.send_json(200, {"ok": True}) or True

    # users
    if path == "/api/admin/users" and method == "GET":
        rows = c.execute("SELECT u.id,u.email,u.is_admin,u.banned,u.vps_limit,u.created_at,(SELECT COUNT(*) FROM machines m WHERE m.owner_id=u.id) cnt FROM users u ORDER BY u.id DESC").fetchall()
        return h.send_json(200, {"users": [{"id": r["id"], "email": r["email"], "isAdmin": bool(r["is_admin"]), "banned": bool(r["banned"]), "limit": r["vps_limit"], "servers": r["cnt"], "createdAt": r["created_at"]} for r in rows], "defaultLimit": S.get_limit(c)}) or True
    mm = re.fullmatch(r"/api/admin/users/(\d+)", path)
    if mm:
        uid = int(mm.group(1)); t = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not t: raise E(404, "User not found.")
        if method == "PUT":
            d = h.body()
            if uid == me["id"] and (d.get("banned") or d.get("isAdmin") is False): raise E(400, "You cannot ban or demote yourself.")
            if "limit" in d:
                lv = d["limit"]; lv = None if lv in (None, "", 0, "0") else lv
                if lv is not None:
                    try: lv = num({"x": lv}, "x", 1, 1000)
                    except ValueError: raise E(400, "Limit must be 1-1000, or empty to use the default.")
                c.execute("UPDATE users SET vps_limit=? WHERE id=?", (lv, uid))
            if "banned" in d:
                c.execute("UPDATE users SET banned=? WHERE id=?", (1 if d["banned"] else 0, uid))
                if d["banned"]: c.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
            if "isAdmin" in d: c.execute("UPDATE users SET is_admin=? WHERE id=?", (1 if d["isAdmin"] else 0, uid))
            if d.get("password"):
                if len(str(d["password"])) < 8: raise E(400, "Password must be at least 8 characters.")
                c.execute("UPDATE users SET pw_hash=? WHERE id=?", (S.hash_pw(str(d["password"])), uid)); c.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
            return h.send_json(200, {"ok": True}) or True
        if method == "DELETE":
            if uid == me["id"]: raise E(400, "You cannot delete yourself.")
            for r in c.execute("SELECT * FROM machines WHERE owner_id=?", (uid,)).fetchall():
                if r["kind"] in ("kvm", "node"): S.destroy_row(c, r)
            c.execute("DELETE FROM users WHERE id=?", (uid,)); return h.send_json(200, {"ok": True}) or True
    return False
