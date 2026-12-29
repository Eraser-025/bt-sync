"""La protezione: password, chiave di sicurezza (YubiKey, Token2…) o tutte e due per aprire l'app. Spenta finché non la si imposta.

Serve contro gli avvii per sbaglio e contro chi usa il PC al volo. Non è una cifratura: chi ha già accesso ai file
dell'utente può leggerli lo stesso, e togliere la protezione cancellando le impostazioni.

modo «uno»: basta una delle due. modo «tutti»: servono la password e una chiave registrata (se ci sono tutte e due).
Chi perde password e chiave entra col codice di recupero, mostrato una volta sola quando la protezione si accende.
"""

import base64
import contextlib
import hashlib
import hmac
import os
import re
import secrets
import select
import shlex
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from . import SLUG, Errore, impostazioni
from .lingua import _

RP = f"{SLUG}.locale"
ALTRE: dict = {}
MIN_PASSWORD = 6
LETTERE = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"         # senza I, L, O, 0, 1: si confondono


def stato():
    return impostazioni.leggi("blocco")


def attivo(b=None):
    b = b or stato()
    return bool(b["password"] or b["chiavi"])


def quando(nome, etichetta, acceso=True):
    """Un'altra occasione, dell'app, in cui chiedere l'autorizzazione: diventa una spunta in Protezione, da leggere con serve(nome)."""
    ALTRE[nome] = etichetta
    impostazioni.PREDEFINITE["blocco"][nome] = acceso


def serve(occasione="avvio"):
    """Va chiesta l'autorizzazione? («avvio»: per aprire l'app)"""
    b = stato()
    return attivo(b) and bool(b[occasione])


def mancano(fatti, b=None):
    """Quali prove mancano ancora per aprire, date quelle già superate ({"password", "chiave", "recupero"})."""
    b = b or stato()
    ci_sono = {x for x, c in (("password", b["password"]), ("chiave", b["chiavi"])) if c}
    if "recupero" in fatti or not ci_sono or (b["modo"] != "tutti" and fatti & ci_sono):
        return set()
    return ci_sono - fatti


def cambia(**valori):
    b = {**stato(), **valori}
    if not attivo(b):
        b["recupero"] = None                # spenta: il codice di prima non deve valere per la prossima
    impostazioni.imposta(blocco=b)
    return b


# ---------------------------------------------------------------- password e codice di recupero

def _scrypt(p, sale):
    return hashlib.scrypt(p.encode(), salt=sale, n=1 << 15, r=8, p=1, maxmem=64 << 20)


def _impronta(p):
    sale = os.urandom(16)
    return {"sale": sale.hex(), "hash": _scrypt(p, sale).hex()}


def _uguale(p, d):
    return bool(d) and hmac.compare_digest(_scrypt(p, bytes.fromhex(d["sale"])), bytes.fromhex(d["hash"]))


def metti_password(p):
    if len(p) < MIN_PASSWORD:
        raise Errore(_("the password must have at least {MIN_PASSWORD} characters").format(MIN_PASSWORD=MIN_PASSWORD))
    cambia(password=_impronta(p))


def password_giusta(p):
    return _uguale(p, stato()["password"])


def _pulito(codice):
    return re.sub(r"[^A-Z0-9]", "", codice.upper())


def nuovo_recupero():
    """Crea il codice di recupero (il vecchio non vale più) e lo ritorna: se ne salva solo l'impronta."""
    codice = "-".join("".join(secrets.choice(LETTERE) for _i in range(5)) for _j in range(4))
    cambia(recupero=_impronta(_pulito(codice)))
    return codice


def recupero_giusto(codice):
    return _uguale(_pulito(codice), stato()["recupero"])


# ---------------------------------------------------------------- chiavi FIDO2 (strumenti di libfido2)

def fido2_possibile():
    return bool(shutil.which("fido2-assert") and shutil.which("fido2-cred") and shutil.which("script"))


def collegate():
    """[(dispositivo, descrizione)]"""
    if not shutil.which("fido2-token"):
        return []
    try:
        r = subprocess.run(["fido2-token", "-L"], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return []
    fuori = []
    for riga in r.stdout.splitlines():
        if m := re.match(r"(/dev/\S+?):\s*(.*)", riga.strip()):
            d = re.search(r"\((.*)\)", m.group(2))
            fuori.append((m.group(1), d.group(1) if d else m.group(2)))
    return fuori


def _terminale(args, pin, timeout=60):
    """Lancia uno strumento di libfido2 in un terminale finto: il PIN lo chiede solo lì. (codice, testo)"""
    p = subprocess.Popen(["script", "-qfec", shlex.join(args), "/dev/null"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT)
    fd, testo, dato, fine = p.stdout.fileno(), "", False, time.monotonic() + timeout
    try:
        while True:
            if time.monotonic() > fine:
                raise Errore(_("time's up: the key was not touched"))
            if not select.select([fd], [], [], 0.3)[0]:
                if p.poll() is not None:
                    break
                continue
            dati = os.read(fd, 4096)
            if not dati:
                break
            testo += dati.decode("utf-8", "replace").replace("\r", "")
            if not dato and re.search(r"pin[^\n]*:\s*$", testo[-200:], re.I):
                if not pin:
                    raise Errore(_("this key wants its PIN: write it and try again"))
                p.stdin.write((pin + "\n").encode())
                p.stdin.flush()
                dato = True             # una volta sola: mai consumare più di un tentativo
    except BaseException:
        p.kill()
        p.wait()
        raise
    finally:
        with contextlib.suppress(OSError):
            p.stdin.close()
        p.stdout.close()
    return p.wait(), testo


def _errore(testo):
    if "PIN_INVALID" in testo or "PIN_AUTH_INVALID" in testo:
        return Errore(_("wrong PIN (after too many attempts the key locks itself)"))
    if "PIN_BLOCKED" in testo or "PIN_AUTH_BLOCKED" in testo:
        return Errore(_("PIN locked: unplug the key and plug it in again, or it has to be reset"))
    if "PIN_REQUIRED" in testo or "PUAT_REQUIRED" in testo:
        return Errore(_("this key wants its PIN: write it and try again"))
    if "NO_CREDENTIALS" in testo:
        return Errore(_("this key is not among the registered ones"))
    if "ACTION_TIMEOUT" in testo or "OPERATION_DENIED" in testo:
        return Errore(_("the key was not touched in time"))
    righe = [r for r in testo.splitlines() if r.strip()]
    return Errore(_("the key did not reply: {x}").format(x=righe[-1][:200] if righe else _("no message")))


def _b64(b):
    return base64.b64encode(b).decode()


def registra(dispositivo, nome, pin=""):
    """Crea sulla chiave una credenziale per questa app (non occupa posto sulla chiave) e ne salva la parte pubblica."""
    with tempfile.TemporaryDirectory(dir=os.environ.get("XDG_RUNTIME_DIR")) as d:
        entra, esce, chiave = Path(d) / "in", Path(d) / "out", Path(d) / "pub"
        sfida = _b64(os.urandom(32))
        entra.write_text(f"{sfida}\n{RP}\n{SLUG}\n{_b64(os.urandom(16))}\n")
        codice, testo = _terminale(["fido2-cred", "-M", "-i", str(entra), "-o", str(esce), dispositivo, "es256"], pin)
        if codice or not esce.exists() or not esce.stat().st_size:
            raise _errore(testo)
        r = subprocess.run(["fido2-cred", "-V", "-i", str(esce), "-o", str(chiave), "es256"], capture_output=True, text=True, timeout=15)
        if r.returncode or esce.read_text().split("\n")[0] != sfida:
            raise Errore(_("the reply of the key is not valid: {x}").format(x=r.stderr.strip()[-200:]))
        idc, _acapo, pem = chiave.read_text().partition("\n")
    b = stato()
    cambia(chiavi=[*b["chiavi"], {"nome": nome, "id": idc.strip(), "pubblica": pem}])


def _trova(dispositivo, chiavi):
    """Quale credenziale registrata appartiene alla chiave collegata: si chiede senza PIN e senza tocco."""
    for c in chiavi:
        r = subprocess.run(["fido2-assert", "-G", "-t", "up=false", dispositivo], input=f"{_b64(os.urandom(32))}\n{RP}\n{c['id']}\n",
                           capture_output=True, text=True, timeout=15)
        if "NO_CREDENTIALS" not in r.stderr:
            return c
    raise Errore(_("this key is not among the registered ones (no PIN was sent)"))


def sblocca(dispositivo, pin=""):
    """Chiede alla chiave di firmare una sfida nuova (tocco, e PIN se così deciso) e controlla la firma."""
    b = stato()
    if b["pin"] and not pin:
        raise Errore(_("the PIN of the key is needed too"))
    c = _trova(dispositivo, b["chiavi"])
    verifica = ["-v"] if b["pin"] else []
    with tempfile.TemporaryDirectory(dir=os.environ.get("XDG_RUNTIME_DIR")) as d:
        entra, esce, chiave = Path(d) / "in", Path(d) / "out", Path(d) / "pub"
        sfida = _b64(os.urandom(32))
        entra.write_text(f"{sfida}\n{RP}\n{c['id']}\n")
        chiave.write_text(c["pubblica"])
        codice, testo = _terminale(["fido2-assert", "-G", *verifica, "-t", "up=true", "-i", str(entra), "-o", str(esce), dispositivo], pin)
        if codice or not esce.exists() or not esce.stat().st_size:
            raise _errore(testo)
        r = subprocess.run(["fido2-assert", "-V", "-p", *verifica, "-i", str(esce), str(chiave), "es256"], capture_output=True, text=True, timeout=15)
        if r.returncode or esce.read_text().split("\n")[:2] != [sfida, RP]:
            raise Errore(_("the signature of the key is not valid"))
    return c["nome"]
