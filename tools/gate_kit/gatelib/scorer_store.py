"""scorer_store.py: SCORING SIDE ONLY. Holds the answer keys of the 40 gate cells (older public race tasks) as one obfuscated blob and builds the
ephemeral, private (0700) pack directories that only the harness parent / analyze.py read. The agent under test runs in a separate child process whose
environment, cwd and argv carry no path to the scorer directory (see harness_gate.py / agent_child.py).
The obfuscation (zlib + Fernet with a key stored in this file) only stops casual `cat`/`grep`; it is NOT a security boundary against someone who reads this file."""
import os, sys, json, zlib, base64, hashlib, gzip, shutil, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); KIT = os.path.dirname(HERE)
BLOB = os.path.join(KIT, "data", "_scorer", "scorer.bin"); PACKS = os.path.join(KIT, "data", "packs")
SURFS = ("r42", "r45", "r46", "syn")
def _fernet():
    from cryptography.fernet import Fernet
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"oro-gate-kit/scorer/v1").digest()))
def pack_blob(answers):   # {surf: {task_id: raw json text}}
    open(BLOB, "wb").write(_fernet().encrypt(zlib.compress(json.dumps(answers, sort_keys=True).encode(), 9)))
def load_blob():
    return json.loads(zlib.decompress(_fernet().decrypt(open(BLOB, "rb").read())))
def new_scorer_dir():
    d = tempfile.mkdtemp(prefix="gate_scorer_"); os.chmod(d, 0o700); return d
def materialize(sd):
    """sd/rmix40/cells.json + sd/rmix40/rmix40-<surf>/ (full signed pack dirs incl. answers) ; catalog decompressed once into sd/shared."""
    sh = os.path.join(sd, "shared"); os.makedirs(os.path.join(sh, "index"), exist_ok=True)
    with gzip.open(os.path.join(PACKS, "shared", "catalog.jsonl.gz"), "rb") as f, open(os.path.join(sh, "catalog.jsonl"), "wb") as o: shutil.copyfileobj(f, o)
    for n in os.listdir(os.path.join(PACKS, "shared", "index")): shutil.copy(os.path.join(PACKS, "shared", "index", n), os.path.join(sh, "index", n))
    root = os.path.join(sd, "rmix40"); os.makedirs(root, exist_ok=True); shutil.copy(os.path.join(PACKS, "cells.json"), os.path.join(root, "cells.json"))
    ans = load_blob()
    for s in SURFS:
        dst = os.path.join(root, "rmix40-" + s); src = os.path.join(PACKS, "rmix40-" + s)
        shutil.copytree(src, dst); w = os.path.join(dst, "world"); os.makedirs(os.path.join(w, "index"), exist_ok=True)
        os.symlink(os.path.join(sh, "catalog.jsonl"), os.path.join(w, "catalog.jsonl"))
        for n in os.listdir(os.path.join(sh, "index")): os.symlink(os.path.join(sh, "index", n), os.path.join(w, "index", n))
        os.makedirs(os.path.join(dst, "answers"))
        for t, txt in ans[s].items(): open(os.path.join(dst, "answers", t + ".json"), "w").write(txt)
    return root
def scorer_root():
    sd = os.environ.get("GATE_SCORER_DIR")
    if not sd or not os.path.isdir(os.path.join(sd, "rmix40")): sys.exit("scorer_store: GATE_SCORER_DIR not set (run through run_gate.sh)")
    return os.path.join(sd, "rmix40")
if __name__ == "__main__":
    if sys.argv[1:2] == ["pack"]:
        a = {s: {os.path.basename(f)[:-5]: open(os.path.join(sys.argv[2], "rmix40-" + s, "answers", f)).read() for f in sorted(os.listdir(os.path.join(sys.argv[2], "rmix40-" + s, "answers")))} for s in SURFS}
        pack_blob(a); print("packed", {s: len(v) for s, v in a.items()}, os.path.getsize(BLOB), "bytes")
    elif sys.argv[1:2] == ["setup"]:
        sd = new_scorer_dir(); materialize(sd); print(sd)
