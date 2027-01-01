"""Backups: what one holds, how it opens, and what happens to one that somebody changed. Needs bash, openssl and tar only. python3 ref/backup_test.py [BACKUP.SH]"""
import pathlib, re, shutil, sqlite3, subprocess, sys, tempfile
root = pathlib.Path(__file__).resolve().parent.parent; script = sys.argv[1] if len(sys.argv) > 1 else str(root / "page/backup.sh")
d = pathlib.Path(tempfile.mkdtemp()); house = d / "house"; out = d / "out"; bad = 0
def check(name, ok, got=""):
    global bad
    bad += not ok; print("ok  " if ok else "FAIL", name, "" if ok else str(got)[:300], flush=True)
def run(*a, word="a made-up password"): return subprocess.run(["bash", script, *map(str, a)], input=word.encode(), capture_output=True)
def whole(p): return (p / "state.json").read_text() == '{"made":"up"}' and sqlite3.connect(p / "home-assistant_v2.db").execute("select x from t").fetchall() == [(7,)]
try:
    house.mkdir(); out.mkdir(); (house / "state.json").write_text('{"made":"up"}'); b = sqlite3.connect(house / "home-assistant_v2.db"); b.execute("create table t(x)"); b.execute("insert into t values(7)"); b.commit(); b.close()
    left = house / "backups/.now-killed"; left.mkdir(parents=True); (left / "home-assistant_v2.db").write_text("in clear"); (out / "Lava_2026-01-01_04.50.tar.gz.enc.part").write_text("half")
    r = run(house, out / "Lava_2026-12-31_04.50.tar.gz.enc"); made = list(out.glob("*")); check("one file, and nothing in clear beside it", r.returncode == 0 and len(made) == 1 and not list((house / "backups").iterdir()), (r, made, list((house / "backups").iterdir()))); f = made[0]
    check("it is for its user alone", f.stat().st_mode & 0o777 == 0o600, oct(f.stat().st_mode)); check("it says its size and its path", r.stdout.decode().split() == [str(f.stat().st_size), str(f)], r.stdout)
    (d / "by-hand").mkdir(); subprocess.run(f"openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -pass stdin -in '{f}' | tar -xz -C '{d}/by-hand'", shell=True, input=b"a made-up password", check=True); check("openssl and tar open it", whole(d / "by-hand"))
    r = run("open", f, d / "opened"); check("the script opens it", r.returncode == 0 and whole(d / "opened"), r); r = run("open", f, d / "opened"); check("but not over something", r.returncode == 1, r)
    r = run("open", f, d / "wrong", word="another password"); check("a wrong password opens nothing", r.returncode and not list((d / "wrong").glob("*")), r)
    x = bytearray(f.read_bytes()); x[len(x) // 2] ^= 1; c = d / f.name; c.write_bytes(x); r = run("open", c, d / "changed"); check("one that was changed is not opened", r.returncode == 1 and b"not as Lava wrote it" in r.stderr and not list((d / "changed").glob("*")), r)
    c = d / f.name.replace("12-31", "12-30"); shutil.copy(f, c); r = run("open", c, d / "dated"); check("nor one that is given another date", r.returncode == 1 and not list((d / "dated").glob("*")), r)
    c = d / f.name.replace(".tar.gz.enc", " (1).tar.gz.enc"); shutil.copy(f, c); r = run("open", c, d / "copied"); check("a second download of it opens", r.returncode == 0 and whole(d / "copied"), r)
    c = d / re.sub(r"\.[0-9a-f]{32}\.", ".", f.name); shutil.copy(f, c); r = run("open", c, d / "old"); check("one without a mark asks to be sure", r.returncode == 1 and b"unmarked" in r.stderr, r); r = run("open", c, d / "old", "unmarked"); check("then opens, as those of before", r.returncode == 0 and whole(d / "old"), r)
finally: shutil.rmtree(d, ignore_errors=True)
print("all good" if not bad else f"{bad} wrong"); sys.exit(bad > 0)
