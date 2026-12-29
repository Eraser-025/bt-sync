"""Una sola finestra aperta per app: chi la apre di nuovo passa la richiesta a quella che c'è già (anche nascosta nella tray)."""
import hashlib
import json
import os
import re

from PyQt6.QtNetwork import QLocalServer, QLocalSocket

from . import CONF, SLUG, sistema

_nome = f"{SLUG}-{hashlib.sha256(str(CONF).encode()).hexdigest()[:10]}"
PRESA = os.path.join(os.environ["XDG_RUNTIME_DIR"], _nome) if os.path.isdir(os.environ.get("XDG_RUNTIME_DIR") or "") else _nome


def chiama(fai, file=()):
    """Manda la richiesta all'app già aperta. False se non ce n'è una. fai: mostra | impostazioni | niente"""
    s = QLocalSocket()
    s.connectToServer(PRESA)
    if not s.waitForConnected(500):
        return False
    sistema.cedi_primo_piano()
    dati = {"fai": fai, "file": [f if re.match(r"file:|[a-z][a-z0-9+.-]*://", f) else os.path.abspath(f) for f in file],
            "token": os.environ.get("XDG_ACTIVATION_TOKEN", "")}
    s.write(json.dumps(dati).encode() + b"\n")
    s.waitForBytesWritten(1000)
    s.waitForReadyRead(2000)                    # letta: si può uscire
    return True


def ascolta(ricevi):
    """ricevi(fai, file) a ogni richiesta. Tenere il risultato; close() quando l'app finisce."""
    QLocalServer.removeServer(PRESA)
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)     # solo l'utente

    def nuova():
        s = server.nextPendingConnection()
        s.disconnected.connect(s.deleteLater)

        def leggi():
            if not s.canReadLine():
                return
            riga = bytes(s.readLine())
            s.write(b"ok\n")
            s.flush()
            s.disconnectFromServer()
            try:
                d = json.loads(riga)
                fai, file = str(d["fai"]), [str(f) for f in d["file"]]
            except (ValueError, KeyError, TypeError):
                return
            if d.get("token"):
                os.environ["XDG_ACTIVATION_TOKEN"] = str(d["token"])        # Wayland: il permesso di venire in primo piano
            ricevi(fai, file)
        s.readyRead.connect(leggi)
        if s.bytesAvailable():
            leggi()
    server.newConnection.connect(nuova)
    server.listen(PRESA)
    return server
