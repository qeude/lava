#!/usr/bin/env python3
"""Makes modules for Lava: finds what is on the network, prepares the port of a Home Assistant integration, and builds. Answers are JSON.

  tools/module.py find [--seconds N]          the devices that answer on this network, and the integration of each
  tools/module.py search WORD...              the integrations of Home Assistant whose name or domain has these words
  tools/module.py port DOMAIN [DIR]           a module to fill in, with the integration and its libraries to read, and PORT.md
  tools/module.py new NAME [DIR]              a module to fill in, with nothing to read
  tools/module.py build DIR [--arch ARCH]     one program without any library, for x86_64 or aarch64 (default: this machine's)

DIR is build/modules/NAME when it is left out. docs/port.md is the way from one end to the other.
Nothing that is downloaded is run. What does not change is kept in ~/.cache/lava/ha."""
import argparse, ast, fnmatch, hashlib, io, ipaddress, json, os, pathlib, platform, re, shutil, socket, struct, subprocess, sys, tarfile, time, urllib.error, urllib.parse, urllib.request, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = pathlib.Path(os.environ.get("XDG_CACHE_HOME") or pathlib.Path.home() / ".cache") / "lava/ha"
HA = "2026.12.4"
HA_WHEEL = "6ae7df2b2a90"   # how its SHA-256 begins; the whole of it comes from PyPI
# What links a program for another machine: the C library (musl) and the end of the compiler, as Debian 13 has them. SHA-256 and, for snapshot.debian.org, SHA-1.
DEBS = {
    "aarch64": [("m/musl/musl-dev_1.2.5-3.1~deb13u1_arm64.deb", "384ea029e3694baac696d3993d93246f9a4b3741c493697e1ceb7256d8820748", "e0c0f9fdda5053d869b1fd8ba27f7f926a79499e"), ("g/gcc-14-cross/libgcc-14-dev-arm64-cross_14.2.0-19cross1_all.deb", "44d31567993f2f138638e3088cc75240d13c7d8a2ebe69032aafd37bc35c7a6f", "77e1ea409f370a215557cdea9b8ce1fcc2b08a36")],
    "x86_64": [("m/musl/musl-dev_1.2.5-3.1~deb13u1_amd64.deb", "a3f7d47e452129bb65aae201d6c115abf4d5d3efb136b38b7c6b4fa03ec065e9", "f18c391f35feb8fc584b6ab741b13dbea6d73f1b"), ("g/gcc-14-cross/libgcc-14-dev-amd64-cross_14.2.0-19cross1_all.deb", "c6642e5d83ad232573c2a45efb5b407b06eb61af2220eb1c922d0380dd446286", "a83593dddfa28571ca8b56019d2a4cad03d05b01")],
}
# The kinds of entity a module may bring: KINDS of src/modules.blood.
KINDS = set(re.search(r'const KINDS: str = "([^"]*)"', (ROOT / "src/modules.blood").read_text()).group(1).split())


def fail(why):
    print(json.dumps({"ok": False, "problems": [why]}, indent=2, ensure_ascii=False)); sys.exit(1)


def fetch(url, most=200_000_000):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "lava-module"}), timeout=60) as r:
        data = r.read(most + 1)
    if len(data) > most: fail(f"{url} is larger than {most} bytes")
    return data


def kept(name, url, sha256=None):
    """A file of the cache, fetched the first time."""
    f = CACHE / name
    if not f.exists():
        data = fetch(url)
        if sha256 and hashlib.sha256(data).hexdigest() != sha256: fail(f"{url} is not the file that was expected")
        f.parent.mkdir(parents=True, exist_ok=True)
        part = f.with_name(f"{f.name}.{os.getpid()}.part"); part.write_bytes(data); part.replace(f)
    return f


# ---- the catalogue ----

def home_assistant():
    """Home Assistant's own wheel: every integration, and the lists of how each is found."""
    name = f"homeassistant-{HA}-py3-none-any.whl"
    if not (CACHE / name).exists():
        print("fetching Home Assistant's integrations, 73 MB, once", file=sys.stderr)
        u = next(x for x in json.loads(fetch(f"https://pypi.org/pypi/homeassistant/{HA}/json"))["urls"] if x["filename"] == name)
        if not u["digests"]["sha256"].startswith(HA_WHEEL): fail("PyPI does not give the Home Assistant that was expected")
        kept(name, u["url"], u["digests"]["sha256"])
    return zipfile.ZipFile(CACHE / name)


def manifests(z):
    f = CACHE / f"manifests-{HA}.json"
    if not f.exists():
        all = {}
        for n in z.namelist():
            if re.fullmatch(r"homeassistant/components/\w+/manifest\.json", n): m = json.loads(z.read(n)); all[m["domain"]] = m
        f.write_text(json.dumps(all))
    return json.loads(f.read_text())


def generated(z, name, variable):
    """A list that Home Assistant keeps as Python: read, and not run."""
    for node in ast.parse(z.read(f"homeassistant/generated/{name}.py")).body:
        target = node.targets[0] if isinstance(node, ast.Assign) else getattr(node, "target", None)
        if getattr(target, "id", "") == variable: return ast.literal_eval(node.value)
    return {}


def hurdles(m):
    """What a module can't do, or not easily."""
    deps = set(m.get("dependencies", [])) | set(m.get("after_dependencies", []))
    out = []
    # Some only offer to relay Bluetooth, and are spoken to over the network.
    if any("bluetooth" in d for d in m.get("dependencies", [])) and "network" not in m.get("connectivity", []): out.append("Bluetooth: a module has no access to the radio")
    if "application_credentials" in deps: out.append("OAuth: the owner must make an application at the maker's, and the module must renew its token")
    if "webhook" in m.get("dependencies", []): out.append("webhook: the maker's cloud calls the house, which Lava does not offer to modules; look for a way to poll")
    if {"usb", "homeassistant_hardware"} & deps: out.append("serial port: the module must open it itself")
    if {"zha", "zwave_js", "matter"} & deps: out.append("it stands on another integration's radio")
    if str(m.get("iot_class", "")).startswith("cloud"): out.append("cloud: it needs an account and the internet")
    return out


def search(words):
    z = home_assistant(); all = manifests(z); out = []
    words = [w.lower() for w in words]
    for d, m in sorted(all.items()):
        text = f"{d} {m.get('name', '')}".lower()
        if not all_in(words, text): continue
        also = m.get("supported_by")
        out.append({"domain": d, "name": m.get("name"), "iot_class": m.get("iot_class"), "libraries": m.get("requirements", []), "port": also or d, "hurdles": hurdles(all.get(also, m) if also else m)})
    return {"ok": bool(out), "integrations": out, **({} if out else {"problems": ["no integration has this in its name. Many go by what the device speaks, such as ipp for printers: see what `find` says of it"]})}


def all_in(words, text): return all(w in text for w in words)


# ---- the network ----

def addresses():
    """The networks of this machine that hold devices: not those of containers nor of tunnels."""
    out = []
    for i in json.loads(subprocess.run(["ip", "-j", "-4", "addr"], capture_output=True, text=True).stdout or "[]"):
        if re.match(r"(lo|veth|br-|docker|tailscale|tun|wg|virbr)", i["ifname"]): continue
        for a in i["addr_info"]:
            net = ipaddress.ip_interface(f"{a['local']}/{a['prefixlen']}")
            if net.ip.is_private: out.append(net)
    return out


def neighbours(nets):
    """Who is there, by hardware address. An empty word to each address makes the system ask for it."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        for n in nets:
            if n.network.num_addresses > 1024: continue
            for a in n.network.hosts():
                try: s.sendto(b"", (str(a), 9))
                except OSError: pass
            time.sleep(1)
    out = {}
    for n in json.loads(subprocess.run(["ip", "-j", "-4", "neigh"], capture_output=True, text=True).stdout or "[]"):
        if n.get("lladdr") and any(ipaddress.ip_address(n["dst"]) in x.network for x in nets): out[n["dst"]] = n["lladdr"].replace(":", "").upper()
    return out


def dns_name(b, i, depth=0):
    parts = []
    while True:
        n = b[i]
        if n == 0: return ".".join(parts), i + 1
        if n >= 192:
            if depth > 20: raise ValueError
            return ".".join(parts + [dns_name(b, (n & 63) << 8 | b[i + 1], depth + 1)[0]]), i + 2
        parts.append(b[i + 1:i + 1 + n].decode("utf-8", "replace")); i += 1 + n


def hear_names(b, sender, found):
    """Takes in one mDNS answer."""
    try:
        if not b[2] & 0x80: return
        counts, i = struct.unpack("!4H", b[4:12]), 12
        for _ in range(counts[0]): i = dns_name(b, i)[1] + 4
        for _ in range(sum(counts[1:])):
            name, i = dns_name(b, i)
            kind, _, _, size = struct.unpack("!HHIH", b[i:i + 10]); i += 10; end = i + size
            if kind == 12: found.setdefault(dns_name(b, i)[0], {"ip": sender, "text": {}})["type"] = name.lower()
            elif kind == 33: found.setdefault(name, {"ip": sender, "text": {}}).update(port=struct.unpack("!H", b[i + 4:i + 6])[0], host=dns_name(b, i + 6)[0])
            elif kind == 16:
                text = found.setdefault(name, {"ip": sender, "text": {}})["text"]
                while i < end:
                    k, _, v = b[i + 1:i + 1 + b[i]].decode("utf-8", "replace").partition("="); i += 1 + b[i]
                    if k: text[k.lower()] = v
            i = end
    except (IndexError, struct.error, ValueError): pass


def call_out(nets, to, packets, seconds, hear):
    socks = []
    # An answer to a port of ours is 512 bytes at most, and a printer shared by a computer says more: what is told to everyone is heard too.
    for n in nets if to[1] == 5353 else []:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        try: s.bind((to[0], to[1])); s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton(to[0]) + n.ip.packed); s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, n.ip.packed)
        except OSError: s.close(); continue
        s.setblocking(False); socks.append(s)
    for n in nets:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind((str(n.ip), 0)); s.setblocking(False); socks.append(s)
    began, told = time.time(), 0
    while time.time() < began + seconds:
        if told < 2 and time.time() >= began + told * seconds / 3:
            told += 1
            for s in socks:
                for p in packets:
                    try: s.sendto(p, to)
                    except OSError: pass
        for s in socks:
            try:
                while True: b, who = s.recvfrom(9000); hear(b, who[0])
            except BlockingIOError: pass
        time.sleep(.01)
    for s in socks: s.close()


def describe(url, ip):
    """What a UPnP device says of itself. Only the one that answered is asked."""
    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a): return None
    try:
        u = urllib.parse.urlsplit(url)
        if u.scheme != "http" or u.hostname != ip: return {}
        with urllib.request.build_opener(Stay).open(url, timeout=3) as r: text = r.read(200_000).decode("utf-8", "replace")
    except (OSError, ValueError): return {}
    return {k: m.group(1).strip() for k in ("deviceType", "friendlyName", "manufacturer", "manufacturerURL", "modelName", "modelDescription", "modelNumber", "serialNumber") if (m := re.search(rf"<{k}>([^<]*)</{k}>", text))}


def find(words, seconds):
    z = home_assistant(); known = manifests(z)
    zeroconf, homekit = generated(z, "zeroconf", "ZEROCONF"), generated(z, "zeroconf", "HOMEKIT")
    ssdp, dhcp = generated(z, "ssdp", "SSDP"), generated(z, "dhcp", "DHCP")
    nets = addresses()
    if not nets: fail("this machine is on no private network")
    types = sorted(t.rstrip(".") for t in zeroconf)
    asks = []
    for i in range(0, len(types), 20):
        some = types[i:i + 20]
        asks.append(struct.pack("!6H", 0, 0, len(some), 0, 0, 0) + b"".join(b"".join(bytes([len(p)]) + p.encode() for p in t.split(".")) + b"\0\0\x0c\0\x01" for t in some))
    names, upnp, devices = {}, {}, {}
    call_out(nets, ("224.0.0.251", 5353), asks, seconds, lambda b, who: hear_names(b, who, names))
    search_all = b"M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 2\r\nST: ssdp:all\r\n\r\n"
    def hear_upnp(b, who):
        h = {k.strip().lower(): v.strip() for k, _, v in (l.partition(":") for l in b.decode("utf-8", "replace").splitlines()[1:])}
        upnp.setdefault((who, h.get("location", "")), set()).add(h.get("st", ""))
    call_out(nets, ("239.255.255.250", 1900), [search_all], seconds, hear_upnp)
    def device(ip): return devices.setdefault(ip, {"ip": ip, "names": [], "says": [], "integrations": {}})
    def suits(ip, domain, why): device(ip)["integrations"].setdefault(domain, why)
    for full, f in names.items():
        t = f.get("type") or full.split(".", 1)[-1].lower()
        if not t.endswith(".local") or t not in types: continue
        name, d = full[:-len(t) - 1], device(f["ip"])
        if name not in d["names"]: d["names"].append(name)
        d["says"].append({"mdns": t, "port": f.get("port"), "host": f.get("host"), "text": f["text"]})
        for m in zeroconf.get(t + ".", []):
            if fnmatch.fnmatch(name.lower(), m.get("name", "*").split("._")[0].lower()) and all(fnmatch.fnmatch(f["text"].get(k, "").lower(), v.lower()) for k, v in m.get("properties", {}).items()): suits(f["ip"], m["domain"], f"mDNS {t}")
        if t.startswith("_hap.") and (model := f["text"].get("md")):
            for k, v in homekit.items():
                if model == k or model.startswith((k + " ", k + "-")): suits(f["ip"], v["domain"], f"HomeKit model {model}")
    for (ip, where), kinds in upnp.items():
        about = describe(where, ip) if where else {}
        if about.get("friendlyName") and about["friendlyName"] not in device(ip)["names"]: device(ip)["names"].append(about["friendlyName"])
        device(ip)["says"].append({"upnp": about, "location": where})
        for domain, ms in ssdp.items():
            for m in ms:
                if all((v in kinds) if k == "st" else about.get(k) == v for k, v in m.items()): suits(ip, domain, "UPnP " + ", ".join(m.values()))
    hosts = {f["ip"]: f["host"].split(".")[0].lower() for f in names.values() if f.get("host")}
    for ip, mac in neighbours(nets).items():
        device(ip)["maker"] = mac[:6]
        for m in dhcp:
            if "macaddress" not in m and "hostname" not in m: continue
            if "hostname" in m and not fnmatch.fnmatch(hosts.get(ip, ""), m["hostname"].lower()): continue
            if fnmatch.fnmatch(mac, m.get("macaddress", "*").upper()): suits(ip, m["domain"], "hardware address" if "macaddress" in m else "host name")
    out = []
    for d in sorted(devices.values(), key=lambda d: (not d["integrations"], ipaddress.ip_address(d["ip"]))):
        d["integrations"] = [{"domain": k, "name": known.get(k, {}).get("name"), "why": v, "hurdles": hurdles(known.get(k, {}))} for k, v in d["integrations"].items()]
        if not all_in([w.lower() for w in words], json.dumps(d, ensure_ascii=False).lower()): continue
        if not words: del d["says"]
        out.append(d)
    return {"ok": bool(out), "devices": out, "note": "`find WORD` shows all that the devices with this word say of themselves." if out and not words else "No integration does not mean no device: many are only known by their address. Ask the owner what it is, then use search."}


# ---- a module to fill in ----

def renew_kit(d):
    shutil.rmtree(d / "src/kit", ignore_errors=True); shutil.copytree(ROOT / "kit/src/kit", d / "src/kit")


def new(name, d, settings=None):
    if not re.fullmatch(r"[a-z0-9_]{1,64}", name): fail("the name of a module is made of a-z, 0-9 and _")
    if d.exists() and any(d.iterdir()): fail(f"{d} is already there")
    (d / "src").mkdir(parents=True, exist_ok=True)
    renew_kit(d)
    shutil.copy(ROOT / "kit/package.blood", d)
    shutil.copy(ROOT / "kit/src/main.blood", d / "src")
    (d / "module.json").write_text(json.dumps({"name": name, "command": [f"./{name}"], "settings": settings if settings is not None else {"host": ""}}, indent=2) + "\n")
    return {"ok": True, "folder": str(d), "write": str(d / "src/main.blood"), "guide": str(ROOT / "docs/port.md")}


def library(requirement, to):
    """The source of a library, unpacked and never run. Only what can be read is kept."""
    m = re.match(r"([A-Za-z0-9._-]+)(?:\[[^\]]*\])?==([^;\s]+)", requirement)
    if not m: return {"library": requirement, "problem": "its version is not said"}
    name, version = m.groups()
    try: about = json.loads(fetch(f"https://pypi.org/pypi/{name}/{version}/json"))
    except urllib.error.HTTPError as e: return {"library": requirement, "problem": f"PyPI answers {e.code}"}
    files = sorted(about["urls"], key=lambda u: (u["packagetype"] != "sdist", not u["filename"].endswith("any.whl")))
    if not files: return {"library": requirement, "problem": "PyPI has no file of it"}
    u = files[0]; f = kept(f"lib/{u['filename']}", u["url"], u["digests"]["sha256"]); n = lines = 0
    def members():
        if f.name.endswith((".whl", ".zip")):
            with zipfile.ZipFile(f) as z:
                for i in z.infolist():
                    if not i.is_dir() and i.file_size < 2_000_000: yield i.filename, lambda i=i: z.read(i)
        else:
            with tarfile.open(f) as t:
                for i in t:
                    if i.isfile() and i.size < 2_000_000: yield i.name.partition("/")[2], lambda i=i: t.extractfile(i).read()
    for path, read in members():
        p = pathlib.PurePosixPath(path)
        if p.is_absolute() or ".." in p.parts or p.suffix not in (".py", ".pyi", ".json", ".md", ".rst", ".proto", ".xml", ".yaml", ".yml", ".txt") and not p.name.upper().startswith("LICENSE"): continue
        data = read(); out = to / name / p
        out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(data); n += 1
        if p.suffix == ".py" and not {"tests", "test", "docs", "examples"} & set(p.parts): lines += data.count(b"\n")
    info = about["info"]
    return {"library": requirement, "files": n, "lines": lines, "licence": info.get("license_expression") or (info.get("license") or "").split("\n")[0][:60] or None, "needs": sorted({re.match(r"[A-Za-z0-9._-]+", r).group(0) for r in info.get("requires_dist") or [] if "extra ==" not in r})}


def fixtures(domain, to):
    """What real devices answered, from Home Assistant's own tests."""
    try:
        tree = json.loads(fetch(f"https://api.github.com/repos/home-assistant/core/git/trees/{HA}:tests/components/{domain}?recursive=1"))["tree"]
        some = [t["path"] for t in tree if t["type"] == "blob" and t.get("size", 0) < 400_000 and (t["path"].startswith(("fixtures/", "snapshots/")) or t["path"].endswith(".py"))][:80]
        for p in some:
            out = to / p
            if ".." in pathlib.PurePosixPath(p).parts: continue
            out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(fetch(f"https://raw.githubusercontent.com/home-assistant/core/{HA}/tests/components/{domain}/{urllib.parse.quote(p)}"))
        return len(some)
    except (urllib.error.URLError, KeyError, TimeoutError): return 0


WAYS = [("a WebSocket", r"websocket|ws_connect"), ("HTTP", r"aiohttp|requests|httpx|urllib"), ("MQTT", r"paho|aiomqtt"), ("TCP or UDP of its own", r"open_connection|create_datagram_endpoint|create_connection|socket\.socket"),
        ("encryption", r"cryptography|Crypto\.|pycryptodome|nacl"), ("protobuf or gRPC", r"google\.protobuf|grpc"), ("XML", r"xmltodict|ElementTree|lxml"), ("a compiled library", r"ctypes|cffi")]


def port(domain, d):
    z = home_assistant(); all = manifests(z)
    if domain not in all: fail(f"Home Assistant {HA} has no integration {domain}: use search")
    m = all[domain]
    if m.get("supported_by"): fail(f"{m['name']} goes by another integration: port {m['supported_by']}")
    base = f"homeassistant/components/{domain}/"
    files = [n for n in z.namelist() if n.startswith(base) and "/translations/" not in n and n.endswith((".py", ".json", ".yaml"))]
    strings = json.loads(z.read(base + "strings.json")) if base + "strings.json" in files else {}
    fields = {}
    for step in strings.get("config", {}).get("step", {}).values():
        for k, v in step.get("data", {}).items(): fields.setdefault(k, next((x for x in (step.get("data_description", {}).get(k), v) if x and not x.startswith("[%key")), ""))
    said = new(domain, d, {k: "" for k in fields} or {"host": ""})
    spec = d / "spec"
    for n in files: out = spec / "integration" / n[len(base):]; out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(z.read(n))
    libs = [library(r, spec / "library") for r in m.get("requirements", [])]
    tests = fixtures(domain, spec / "tests")
    code = "\n".join(p.read_text("utf-8", "replace") for p in spec.glob("library/**/*.py") if not {"tests", "test", "docs", "examples"} & set(p.parts)) + "\n".join(p.read_text("utf-8", "replace") for p in spec.glob("integration/**/*.py"))
    ways = [w for w, r in WAYS if re.search(r, code)]
    known = set(json.loads(z.read("homeassistant/generated/integrations.json").decode()).get("entity", {})) | KINDS | {"camera", "weather", "notify", "scene", "image", "tts", "stt", "calendar", "todo", "conversation", "geo_location", "air_quality", "assist_satellite", "wake_word", "ai_task", "infrared"}
    kinds = sorted({pathlib.PurePosixPath(n).stem for n in files if n.endswith(".py")} & known)
    size = lambda p: p.read_text("utf-8", "replace").count("\n")
    brief = [f"# {m['name']} for Lava", "", "Made by `tools/module.py port`. The way to go is in docs/port.md of Lava.", "",
             f"- Home Assistant {HA}, `{domain}`, {m.get('iot_class') or 'no iot_class'}: {m.get('documentation')}", f"- It talks by: {', '.join(ways) or 'see the library'}",
             f"- Kinds a module may bring: {', '.join(k for k in kinds if k in KINDS) or 'none'}", *([f"- Left out, no module may bring them: {', '.join(k for k in kinds if k not in KINDS)}"] if set(kinds) - KINDS else []),
             *[f"- Hurdle: {h}" for h in hurdles(m)], *([f"- It is found by: {json.dumps({k: m[k] for k in ('zeroconf', 'ssdp', 'homekit', 'dhcp') if k in m}, ensure_ascii=False)}"] if {"zeroconf", "ssdp", "homekit", "dhcp"} & set(m) else []), "",
             "## Settings that the integration asks for", "", *([f"- `{k}`" + (f": {v}" if v else "") for k, v in fields.items()] or ["None."]), "", "Their defaults are in `spec/integration/config_flow.py`. Put them in `module.json`, with numbers as numbers.", "",
             "## To read", "", *[f"- `{p.relative_to(d)}`, {size(p)} lines" for p in sorted(spec.glob("integration/*.py"))], "",
             *[f"- `spec/library/{l['library'].split('=')[0].split('[')[0]}`: {l['library']}, " + (l["problem"] if "problem" in l else f"{l['lines']} lines, licence {l['licence'] or 'not said'}, stands on {', '.join(l['needs']) or 'nothing'}") for l in libs],
             *([f"- `spec/tests`: {tests} files of Home Assistant's tests. `fixtures/` is what real devices answered, at times already read by the library, `snapshots/` the entities that come of it."] if tests else ["- No tests could be fetched."]), ""]
    (d / "PORT.md").write_text("\n".join(brief))
    return {**said, "read_first": str(d / "PORT.md"), "talks_by": ways, "hurdles": hurdles(m), "kinds": kinds, "libraries": libs, "test_files": tests}


# ---- building ----

def sysroot(arch):
    """A folder with what links a static program for `arch`."""
    to = CACHE / f"sysroot-{arch}-1"
    if to.exists(): return to
    part = to.with_name(f"{to.name}.{os.getpid()}.part"); lib = part / f"usr/lib/{arch}-linux-musl"; lib.mkdir(parents=True)
    for path, sha256, sha1 in DEBS[arch]:
        name = path.rsplit("/", 1)[1]
        try: deb = kept(f"deb/{name}", f"https://deb.debian.org/debian/pool/main/{path}", sha256)
        except urllib.error.HTTPError: deb = kept(f"deb/{name}", f"https://snapshot.debian.org/file/{sha1}", sha256)
        b, i = deb.read_bytes(), 8
        while i < len(b):   # a .deb is an `ar` of two archives
            member, size = b[i:i + 16].decode().strip().rstrip("/"), int(b[i + 48:i + 58]); i += 60
            if member.startswith("data.tar"):
                with tarfile.open(fileobj=io.BytesIO(b[i:i + size])) as t:
                    for x in t:
                        if x.isfile() and x.name.endswith((".a", ".o")) and ("-linux-musl/" in x.name or os.path.basename(x.name) in ("libgcc.a", "libgcc_eh.a", "crtbeginT.o", "crtend.o")): (lib / os.path.basename(x.name)).write_bytes(t.extractfile(x).read())
            i += size + size % 2
    try: part.rename(to)
    except OSError: shutil.rmtree(part)   # another build made it meanwhile
    return to


def build(d, arch):
    if not (d / "module.json").exists() or not (d / "src/main.blood").exists(): fail(f"{d} is not the folder of a module in Blood")
    name = json.loads((d / "module.json").read_text())["name"]
    blood = shutil.which("blood") or str(pathlib.Path.home() / ".blood/bin/blood")
    if not os.path.exists(blood): fail("Blood is not installed: see https://blood-lang.org, or build in the image of the Dockerfile's stage `source`")
    renew_kit(d)
    run = lambda *a, **k: subprocess.run([blood, *a], cwd=d, capture_output=True, text=True, **k)
    for step in (["check"], ["test"]):
        r = run(*step)
        if r.returncode: print(json.dumps({"ok": False, "step": step[0], "problems": (r.stdout + r.stderr)[-8000:].splitlines()}, indent=2, ensure_ascii=False)); sys.exit(1)
    env = {**os.environ, "BLOOD_MUSL_SYSROOT": str(sysroot(arch)), "BLOOD_CPU": "generic"}
    r = run("build", "--opt", "z", "--target", f"{arch}-linux-musl", "-o", name, env=env)
    if r.returncode: print(json.dumps({"ok": False, "step": "build", "problems": (r.stdout + r.stderr)[-8000:].splitlines()}, indent=2, ensure_ascii=False)); sys.exit(1)
    return {"ok": True, "program": str(d / name), "arch": arch, "bytes": (d / name).stat().st_size, "next": f"lava module HOUSE check {d}"}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); s = p.add_subparsers(dest="verb", required=True)
    q = s.add_parser("find"); q.add_argument("words", nargs="*"); q.add_argument("--seconds", type=float, default=4)
    s.add_parser("search").add_argument("words", nargs="+")
    for v in ("port", "new"): q = s.add_parser(v); q.add_argument("name"); q.add_argument("dir", nargs="?")
    q = s.add_parser("build"); q.add_argument("dir"); q.add_argument("--arch", choices=sorted(DEBS), default={"arm64": "aarch64", "amd64": "x86_64"}.get(platform.machine(), platform.machine()))
    a = p.parse_args()
    try:
        if a.verb == "find": out = find(a.words, a.seconds)
        elif a.verb == "search": out = search(a.words)
        elif a.verb == "build": out = build(pathlib.Path(a.dir).resolve(), a.arch)
        else: out = (port if a.verb == "port" else new)(a.name, pathlib.Path(a.dir).resolve() if a.dir else ROOT / "build/modules" / a.name)
    except (urllib.error.URLError, TimeoutError) as e: fail(f"the download failed: {e}")
    print(json.dumps(out, indent=2, ensure_ascii=False)); sys.exit(0 if out["ok"] else 1)


if __name__ == "__main__": main()
