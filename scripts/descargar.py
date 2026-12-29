#!/usr/bin/env python3
"""Download public GitHub source snapshots and package separately, preserving licenses."""
import json, os, pathlib, shutil, time, urllib.error, urllib.request, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "build"
OUT.mkdir(exist_ok=True)
DEST = OUT / "github"
DEST.mkdir(exist_ok=True)
USER_AGENT = "RIFTBORN-RESOURCES-ARCHIVER/1.0 (GitHub Actions)"
HEADERS = {"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT}
REPORT = []

def get(url, target=None, max_size=150*1024*1024):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=45) as response:
        if target is None:
            return json.loads(response.read(4*1024*1024).decode("utf-8"))
        length = response.headers.get("Content-Length")
        if length and int(length) > max_size:
            raise ValueError("Archivo demasiado grande")
        received = 0
        with open(target, "wb") as file:
            while True:
                block = response.read(1024 * 1024)
                if not block:
                    break
                received += len(block)
                if received > max_size:
                    raise ValueError("Archivo mayor al limite")
                file.write(block)

for entry in (ROOT / "repositorios.txt").read_text(encoding="utf-8").splitlines():
    name = entry.strip()
    if not name or name.startswith("#"):
        continue
    status = {"repository": name, "url": "https://github.com/" + name, "status": "pending"}
    try:
        owner, project = name.split("/")
        info = get("https://api.github.com/repos/" + owner + "/" + project)
        if info.get("private"):
            raise ValueError("Repositorio privado")
        if info.get("size", 0) > 150000:
            raise ValueError("Repositorio sobre 150 MB (omitido por limite)")
        branch = info.get("default_branch") or "main"
        archive_url = "https://api.github.com/repos/" + owner + "/" + project + "/zipball/" + branch
        filename = (owner + "__" + project + ".zip")
        target = DEST / filename
        get(archive_url, target)
        with zipfile.ZipFile(target) as z:
            if z.testzip() is not None:
                raise ValueError("ZIP dañado")
            files = z.namelist()
            licenses = [f for f in files if pathlib.PurePosixPath(f).name.lower().startswith(("license","licence","copying"))]
        status.update(status="downloaded", file=filename, bytes=target.stat().st_size, license_files=licenses[:10])
        print("[OK]", name, filename, flush=True)
    except Exception as ex:
        status.update(status="failed", error=str(ex))
        print("[PENDIENTE]", name, str(ex), flush=True)
        target = DEST / (name.replace("/", "__") + ".zip")
        if target.exists():
            target.unlink()
    REPORT.append(status)
    time.sleep(0.3)

(OUT/"RESULTADOS.json").write_text(json.dumps(REPORT, indent=2, ensure_ascii=False), encoding="utf-8")
shutil.copy2(ROOT/"repositorios.txt", OUT/"repositorios.txt")
shutil.copy2(ROOT/"devforum.md", OUT/"devforum.md")
ok = sum(x["status"] == "downloaded" for x in REPORT)
print(f"Completado: {ok}/{len(REPORT)} repositorios descargados.", flush=True)
if not ok:
    raise SystemExit("No se pudo descargar ninguno")
