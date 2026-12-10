# Keeps everything that identifies the channel encrypted in the repo (vault.enc), and encrypts queued videos.
#   python3 vault.py unlock | lock | enc SRC DST | dec SRC DST        (key: env STUDIO_KEY or ../.studio_key)
import io, os, subprocess, sys, tarfile

ROOT = os.path.dirname(os.path.abspath(__file__))
FILES = ["queue.json", "published.json", "studio/done.json", "studio/eps"]
VAULT = os.path.join(ROOT, "vault.enc")


def key():
    k = os.environ.get("STUDIO_KEY")
    if not k:
        k = open(os.path.join(ROOT, "..", ".studio_key")).read()
    return k.strip()


def _ssl(args, data):
    r = subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-pass", "env:VK", *args],
                       input=data, capture_output=True, env=dict(os.environ, VK=key()))
    if r.returncode:
        sys.exit("vault: openssl failed")
    return r.stdout


def enc(src, dst):
    open(dst, "wb").write(_ssl(["-salt"], open(src, "rb").read()))


def dec(src, dst):
    open(dst, "wb").write(_ssl(["-d"], open(src, "rb").read()))


def unlock():
    if not os.path.exists(VAULT):
        return
    data = _ssl(["-d"], open(VAULT, "rb").read())
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        t.extractall(ROOT, filter="data")


def lock():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for f in FILES:
            if os.path.exists(os.path.join(ROOT, f)):
                t.add(os.path.join(ROOT, f), arcname=f)
    open(VAULT, "wb").write(_ssl(["-salt"], buf.getvalue()))


if __name__ == "__main__":
    cmd = sys.argv[1]
    {"unlock": unlock, "lock": lock}.get(cmd, lambda: None)()
    if cmd == "enc":
        enc(sys.argv[2], sys.argv[3])
    elif cmd == "dec":
        dec(sys.argv[2], sys.argv[3])
