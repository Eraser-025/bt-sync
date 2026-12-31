"""Gli stili: la forma dei pezzi (angoli, materiale dei pulsanti, cielo, disegno, testata, caratteri), oltre ai colori.

Un tema la chiede in due modi, anche insieme: "stile" (una delle forme di partenza, qui sotto) e "forma" (i singoli valori, vedi FORMA: quelli che
dà l'editor). Senza, resta l'aspetto squadrato di sempre. Una forma sono solo dati controllati (pulisci), mai codice: può arrivare da GitHub.

  stili.forma()["raggio"]     angoli dei riquadri, per chi disegna da sé
  stili.forma()["vetro"]      quanto è pieno un pannello (0-255): sotto si vede lo sfondo della finestra
"""
import hashlib
import math
import re

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen

from . import CACHE, disegni, temi
from .lingua import _

SQUADRATO: dict = {"raggio": 0, "vetro": 255, "lucido": False, "bottone": "0px", "titolo": ("Orbitron",), "testo": ("Rajdhani",), "corpo": 15, "spazio": 2,
                   "materiale": "contorno", "disegno": "", "forza": 100, "nastro": "strisce", "maiuscole": True}
CON_STILE = {"nastro": "linea", "maiuscole": False}         # ciò che cambia appena un tema chiede una forma
CHIARI = ("Segoe UI", "Noto Sans", "DejaVu Sans")
# raggio: riquadri; bottone: angoli dei pulsanti; titolo, testo: i primi caratteri che ci sono; corpo: grandezza rispetto al solito
STILI: dict = {
    "libero": {"raggio": 6, "bottone": "4px", "titolo": CHIARI, "testo": CHIARI, "corpo": 13, "spazio": 0, "materiale": "piatto"},
    "futuro": {"raggio": 12, "vetro": 235, "bottone": "9px", "titolo": ("Rajdhani",), "spazio": 1, "materiale": "piatto"},
    "cromo": {"raggio": 16, "vetro": 175, "lucido": True, "bottone": "14px", "spazio": 1, "materiale": "cromo", "disegno": "bolle", "nastro": "metallo"},
    "alieno": {"raggio": 18, "vetro": 185, "bottone": "14px 4px 14px 4px", "spazio": 1, "materiale": "alieno", "disegno": "cellule", "nastro": "filamenti"},
    "vista": {"raggio": 7, "vetro": 165, "lucido": True, "bottone": "4px", "titolo": CHIARI, "testo": CHIARI, "corpo": 13, "spazio": 0, "materiale": "vetro",
              "disegno": "aurora", "nastro": "luce"},
    "acqua": {"raggio": 10, "vetro": 225, "lucido": True, "bottone": "15px", "titolo": ("Lucida Grande", *CHIARI), "testo": ("Lucida Grande", *CHIARI), "corpo": 13,
              "spazio": 0, "materiale": "gel", "disegno": "righe"},
    "olo": {"raggio": 18, "vetro": 170, "lucido": True, "bottone": "15px", "spazio": 1, "materiale": "olo", "disegno": "olografico", "nastro": "arcobaleno"},
}

# ---------------------------------------------------------------- ciò che un tema può chiedere nella sua "forma"

VERSI = {"giu": "x1:0, y1:0, x2:0, y2:1", "obliquo": "x1:0, y1:0, x2:0.35, y2:1", "fianco": "x1:0, y1:0, x2:1, y2:0", "tondo": ""}
CARATTERI = ("Rajdhani", "Orbitron", "Audiowide", "Antonio", "VT323", "Silkscreen", "Noto Sans", "Segoe UI", "Tahoma", "Trebuchet MS", "Lucida Grande", "Hack")
MATERIALI = ("piatto", "contorno", "pieno", "gel", "vetro", "plastica", "metallo", "rilievo", "neon", "cromo", "alieno", "olo")
NASTRI = ("linea", "luce", "metallo", "arcobaleno", "filamenti", "strisce", "led", "nessuno")
NUMERI = {"raggio": (0, 24), "vetro": (40, 255), "corpo": (11, 20), "spazio": (0, 4), "forza": (0, 100)}
SCELTE = {"materiale": MATERIALI, "disegno": ("", *disegni.DISEGNI), "nastro": NASTRI, "verso": tuple(VERSI), "titolo": CARATTERI, "testo": CARATTERI}
COLORE = re.compile(r"#[0-9a-fA-F]{6}")


def nomi_scelte():
    """{chiave: {valore: nome da mostrare}}, per l'editor"""
    return {
        "materiale": {"piatto": _("Flat"), "contorno": _("Outline"), "pieno": _("Solid color"), "gel": _("Gel drops"), "vetro": _("Glass"), "plastica": _("Shiny plastic"),
                      "metallo": _("Brushed metal"), "rilievo": _("Raised"), "neon": _("Neon tube"), "cromo": _("Chrome"), "alieno": _("Alien skin"), "olo": _("Holographic film")},
        "disegno": {"": _("None"), "nuvole": _("Clouds"), "colline": _("Green hills"), "onde": _("Water waves"), "raggi": _("Rays of light"), "veli": _("Veils of light"),
                    "aurora": _("Northern lights"), "fette": _("Wide curves"), "righe": _("Thin lines"), "alette": _("Grooves"), "spazzolato": _("Brushed metal"),
                    "carbonio": _("Carbon fiber"), "spettro": _("Music bars"), "griglia": _("Grid to the horizon"), "tramonto": _("Striped sun"), "esagoni": _("Hexagons"),
                    "triangoli": _("Triangles"), "circuiti": _("Circuits"), "mappa": _("Contour lines"), "mirino": _("Visor"), "progetto": _("Graph paper"),
                    "scansione": _("Old screen"), "pioggia": _("Rain of signs"), "stelle": _("Stars"), "cantiere": _("Hazard stripes"), "cellule": _("Living cells"),
                    "olografico": _("Holographic wave"), "bolle": _("Liquid metal")},
        "nastro": {"linea": _("Line"), "luce": _("Light"), "metallo": _("Chrome"), "arcobaleno": _("Rainbow"), "filamenti": _("Twisted threads"), "strisce": _("Stripes"),
                   "led": _("Small lights"), "nessuno": _("None")},
        "verso": {"giu": _("Downwards"), "obliquo": _("Diagonal"), "fianco": _("Sideways"), "tondo": _("From a corner")}}


def pulisci(d):
    """Solo ciò che si conosce, coi valori giusti: il resto si butta."""
    r: dict = {}
    if not isinstance(d, dict):
        return r
    for k, (minimo, massimo) in NUMERI.items():
        if type(d.get(k)) is int:
            r[k] = max(minimo, min(massimo, d[k]))
    for k, scelte in SCELTE.items():
        if isinstance(d.get(k), str) and d[k] in scelte:
            r[k] = d[k]
    for k in ("lucido", "maiuscole"):
        if isinstance(d.get(k), bool):
            r[k] = d[k]
    if isinstance(d.get("bottone"), str) and re.fullmatch(r"\d{1,2}px( \d{1,2}px){3}|\d{1,2}px", d["bottone"]):
        r["bottone"] = d["bottone"]
    for k in ("cielo", "tinte"):                 # cielo: lo sfondo, dall'inizio alla fine; tinte: le due del disegno
        if isinstance(d.get(k), list) and 1 <= len(d[k]) <= 5 and all(isinstance(x, str) and COLORE.fullmatch(x) for x in d[k]):
            r[k] = list(d[k])
    t = d.get("testata")
    if isinstance(t, dict) and isinstance(t.get("tinte"), list) and 1 <= len(t["tinte"]) <= 5 and \
            all(isinstance(x, str) and COLORE.fullmatch(x) for x in (*t["tinte"], t.get("testo"))):
        r["testata"] = {"tinte": list(t["tinte"]), "testo": t["testo"], "rigata": t.get("rigata") is True}
    return r


def conosce(d):
    """Questa versione dell'app sa disegnare il tema com'è? Se no si aspetta quella che sa farlo."""
    return d.get("stile", "") in ("", *STILI) and ("forma" not in d or pulisci(d["forma"]).keys() == d["forma"].keys())


def quale():
    return temi.TEMA.get("stile", "")


def _chiaro():
    return temi.luminosita(temi.TEMA["fondo"]) > 0.4


def forma():
    f = {**SQUADRATO, **({**CON_STILE, **STILI[quale()]} if quale() in STILI else {}), **temi.TEMA.get("forma", {})}
    for k in ("titolo", "testo"):
        if isinstance(f[k], str):                # dal tema ne arriva uno: se su questo computer manca, uno semplice
            f[k] = (f[k], *CHIARI)
    return f


def _file_svg(nome, testo):
    """Un disegno per lo sfondo: i fogli di stile di Qt lo vogliono in un file. Col contenuto nel nome non resta mai quello vecchio."""
    f = CACHE / f"sfondo-{nome}-{hashlib.sha256(testo.encode()).hexdigest()[:12]}.svg"
    if not f.exists():
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(testo, encoding="utf-8")
        except OSError:
            return "none"
    return f'url("{f.as_posix()}")'


def _sfumato(*tappe, verso="x1:0, y1:0, x2:0, y2:1"):
    return f"qlineargradient({verso}, " + ", ".join(f"stop:{q} {c}" for q, c in tappe) + ")"


def _in_fila(colori):
    return [(round(i / max(1, len(colori) - 1), 3), c) for i, c in enumerate(colori)]


def tappe():
    """I colori che lo sfondo della finestra attraversa: le scritte devono leggersi su tutti."""
    c, m = temi.TEMA, temi._mescola
    if cielo := forma().get("cielo"):
        return tuple(cielo)
    return {"futuro": (m(c["fondo"], "#ffffff", 0.7), c["fondo"]), "cromo": (m(c["fondo"], "#ffffff", 0.75), c["fondo"], m(c["fondo"], "#ffffff", 0.5)),
            "alieno": (m(c["fondo"], c["accento"], 0.13), c["fondo"]), "acqua": (m(c["fondo"], "#ffffff", 0.45), c["fondo"]),
            "olo": (m(c["fondo"], c["accento"], 0.13), c["fondo"], m(c["fondo"], c["primario"], 0.13)),
            "vista": (m(c["fondo"], "#ffffff", 0.75), c["fondo"], m(c["fondo"], "#ffffff", 0.55)) if _chiaro() else
                     (c["fondo"], m(c["fondo"], c["primario"], 0.16), c["fondo"])}.get(quale(), (c["fondo"],))


def colori_disegno(f=None):
    """I colori del tema, più «uno» e «due»: le tinte del disegno."""
    t = (f or forma()).get("tinte") or [temi.TEMA["primario"], temi.TEMA["accento"]]
    return {**temi.TEMA, "uno": t[0], "due": t[-1]}


def _finestra(f):
    t = tappe()
    verso = f.get("verso", "tondo" if quale() == "alieno" else "obliquo")
    if len(t) == 1:
        r = t[0]
    elif verso == "tondo":
        r = "qradialgradient(cx:0.75, cy:0.1, radius:0.9, fx:0.75, fy:0.1, " + ", ".join(f"stop:{q} {c}" for q, c in _in_fila(t)) + ")"
    else:
        r = _sfumato(*_in_fila(t), verso=VERSI[verso])
    if f["disegno"] and f["forza"]:
        testo, posto, ripeti = disegni.disegna(f["disegno"], colori_disegno(f), f["forza"])
        r = f"{r}; background-image: {_file_svg(f['disegno'], testo)}; background-position: {posto}; background-repeat: {ripeti}"
    return r


def _angoli(quanto):
    """«a b c d» → i quattro angoli, da in alto a sinistra in senso orario (Qt non accetta la forma breve)."""
    q = quanto.split() * (4 if " " not in quanto else 1)
    return "".join(f"border-{dove}-radius: {x}; " for dove, x in zip(("top-left", "top-right", "bottom-right", "bottom-left"), q))


def _opachi(fila, su):
    """I colori di una sfumatura, quelli trasparenti calcolati sopra «su»."""
    return [temi._mescola(su, c[:7], int(c[7:] or "ff", 16) / 255) for _q, c in fila]


def _velo(colore, alfa):
    """#rrggbb con la trasparenza in fondo, come la capisce _opachi; nel foglio diventa #aarrggbb."""
    return f"{colore}{alfa:02x}"


def _qss(fila, verso=VERSI["giu"]):
    return _sfumato(*((q, c if len(c) == 7 else f"#{c[7:]}{c[1:7]}") for q, c in fila), verso=verso)


def materiale(f):
    """Di cosa sono fatti i pulsanti. → {"normale", "sopra", "primario": righe di sfumatura, "bordo", "scritta", "verso", "altro"}"""
    c, m, tipo, chiaro = temi.TEMA, temi._mescola, f["materiale"], _chiaro()
    pieno, pri, fondo = c["secondario"], c["primario"], c["pannello"]
    bianco, nero = "#ffffff", "#000000"
    r = {"bordo": c["bordo"], "scritta": pieno, "altro": "", "verso": VERSI["giu"]}

    def quattro(tinta, alto, prima, dopo, basso):
        """Lucido: due metà con lo stacco netto in mezzo. Numeri: quanto bianco (o nero, se negativi)."""
        return [(q, m(tinta, bianco if k >= 0 else nero, abs(k))) for q, k in zip((0, 0.48, 0.5, 1), (alto, prima, dopo, basso))]
    if tipo == "contorno":
        r.update(normale=[(0, _velo(pieno, 13)), (1, _velo(pieno, 13))], sopra=[(0, _velo(pieno, 60)), (1, _velo(pieno, 60))], primario=[(0, pri), (1, pri)], bordo=pieno)
    elif tipo == "pieno":
        r.update(normale=[(0, pieno), (1, pieno)], sopra=[(0, m(pieno, bianco, 0.3)), (1, m(pieno, bianco, 0.3))], primario=[(0, pri), (1, pri)], bordo=pieno, scritta=temi.su(pieno))
    elif tipo == "gel":                             # gocce: chiare in alto, un riflesso netto, più chiare in fondo
        r.update(normale=[(0, bianco), (0.48, m(c["pannello2"], c["bordo"], 0.12)), (0.5, m(c["pannello2"], c["bordo"], 0.38)), (1, bianco)] if chiaro else
                 [(0, m(fondo, pieno, 0.55)), (0.48, m(fondo, pieno, 0.22)), (0.5, m(fondo, nero, 0.25)), (1, m(fondo, pieno, 0.45))],
                 sopra=[(0, bianco), (0.48, m(bianco, pri, 0.18)), (0.5, m(bianco, pri, 0.32)), (1, bianco)] if chiaro else
                 [(0, m(fondo, pieno, 0.75)), (0.48, m(fondo, pieno, 0.42)), (0.5, m(fondo, pieno, 0.12)), (1, m(fondo, pieno, 0.65))],
                 primario=quattro(pri, 0.3, 0, -0.15, 0.25), bordo=m(c["bordo"], nero, 0.12))
    elif tipo == "vetro" and chiaro:
        r.update(normale=[(0, bianco), (0.48, m(bianco, pri, 0.05)), (0.5, m(bianco, pri, 0.14)), (1, m(bianco, pri, 0.06))],
                 sopra=[(0, bianco), (0.48, m(bianco, pri, 0.16)), (0.5, m(bianco, pri, 0.28)), (1, m(bianco, pri, 0.14))], primario=quattro(pri, 0.3, 0.06, -0.1, 0.15))
    elif tipo == "vetro":
        def lastra(tinta, forte):
            return [(0, _velo(tinta, forte + 40)), (0.48, _velo(tinta, forte)), (0.5, _velo(c["fondo"], 150)), (1, _velo(tinta, forte + 15))]
        r.update(normale=lastra(c["testo"], 45), sopra=lastra(pri, 120), bordo=temi.trasparente("testo", 110), primario=quattro(pri, 0.45, 0.12, 0, 0.3))
    elif tipo == "plastica":                        # il pulsante color crema col filo blu, e l'arancio quando ci passi sopra
        base = c["pannello2"]
        r.update(normale=[(0, m(base, bianco, 0.95 if chiaro else 0.22)), (0.85, m(base, bianco, 0.45 if chiaro else 0.06)), (1, m(base, nero, 0.10))],
                 sopra=[(0, m(base, bianco, 0.98 if chiaro else 0.3)), (0.85, m(base, bianco, 0.6 if chiaro else 0.12)), (1, m(c["avviso"], bianco, 0.35 if chiaro else 0))],
                 primario=quattro(pri, 0.35, 0.05, 0, -0.12), bordo=m(c["primario"], nero, 0.35) if chiaro else c["bordo"], scritta=c["testo"])
    elif tipo == "metallo":
        base = c["bordo"]
        r.update(normale=[(0, m(base, bianco, 0.62 if chiaro else 0.22)), (0.5, m(base, bianco, 0.3 if chiaro else 0.06)), (1, m(base, nero, 0.02 if chiaro else 0.3))],
                 sopra=[(0, m(base, bianco, 0.85 if chiaro else 0.34)), (0.5, m(base, bianco, 0.5 if chiaro else 0.16)), (1, m(base, bianco, 0.15 if chiaro else 0))],
                 primario=quattro(pri, 0.3, 0.08, -0.05, -0.2), bordo=m(base, nero, 0.38), scritta=c["testo"])
    elif tipo == "rilievo":                         # luce in alto a sinistra, ombra in basso a destra; premuto si rovescia
        base = c["pannello2"]
        luce, ombra = m(base, bianco, 0.75 if chiaro else 0.34), m(base, nero, 0.45 if chiaro else 0.65)
        r.update(normale=[(0, m(base, bianco, 0.12)), (1, m(base, nero, 0.10))], sopra=[(0, m(base, bianco, 0.25)), (1, base)], primario=[(0, m(pri, bianco, 0.18)), (1, m(pri, nero, 0.12))],
                 altro=f"""
QPushButton, QToolButton, QPushButton#primario {{ border-width: 2px; border-style: solid; border-color: {luce} {ombra} {ombra} {luce}; }}
QPushButton:pressed, QToolButton:pressed, QPushButton:checked, QToolButton:checked {{ border-color: {ombra} {luce} {luce} {ombra}; }}
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QTimeEdit, QComboBox, QTableView, QTreeView, QListView, QProgressBar {{
    border: 2px solid; border-color: {ombra} {luce} {luce} {ombra}; }}
QFrame#pannello {{ border: 2px solid; border-color: {luce} {ombra} {ombra} {luce}; }}""")
    elif tipo == "neon":                            # un tubo acceso: bordo vivo, alone verso l'interno
        r.update(normale=[(0, _velo(pieno, 70)), (0.2, _velo(pieno, 16)), (0.8, _velo(pieno, 16)), (1, _velo(pieno, 70))],
                 sopra=[(0, _velo(pieno, 150)), (0.25, _velo(pieno, 60)), (0.75, _velo(pieno, 60)), (1, _velo(pieno, 150))],
                 primario=[(0, m(pri, bianco, 0.35)), (0.3, pri), (0.7, pri), (1, m(pri, bianco, 0.35))], bordo=pieno,
                 altro="QPushButton, QToolButton { border-width: 2px; }")
    elif tipo == "cromo":
        r.update(normale=[(0, bianco), (0.45, m(c["bordo"], bianco, 0.6)), (0.5, m(c["bordo"], bianco, 0.35)), (1, bianco)],
                 sopra=[(0, bianco), (0.45, m(pieno, bianco, 0.75)), (0.5, m(pieno, bianco, 0.62)), (1, bianco)], primario=quattro(pri, 0.35, 0, -0.12, 0), bordo=m(c["bordo"], nero, 0.18))
    elif tipo == "alieno":
        r.update(normale=[(0, _velo(pieno, 12)), (1, _velo(pieno, 55))], sopra=[(0, _velo(c["accento"], 50)), (1, _velo(pieno, 130))],
                 primario=[(0, pri), (1, m(pri, pieno, 0.5))], bordo=temi.trasparente("secondario", 130), verso=VERSI["giu"])
    elif tipo == "olo":                             # cromo nero; il pulsante principale è una pellicola olografica
        r.update(normale=[(0, m(c["fondo"], c["bordo"], 0.75)), (0.48, m(c["fondo"], c["bordo"], 0.25)), (0.5, c["fondo"]), (1, m(c["fondo"], c["bordo"], 0.5))],
                 sopra=[(0, m(c["fondo"], pri, 0.42)), (0.48, m(c["fondo"], pri, 0.18)), (0.5, c["fondo"]), (1, m(c["fondo"], c["accento"], 0.45))],
                 primario=[(0, pri), (0.5, pieno), (1, m(c["accento"], bianco, 0.25))], bordo=m(c["bordo"], pieno, 0.25))
    else:                                           # piatto
        r.update(normale=[(0, fondo), (1, fondo)], sopra=[(0, m(fondo, pieno, 0.12)), (1, m(fondo, pieno, 0.12))],
                 primario=[(0, pri), (1, m(pri, c["accento"], 0.45) if quale() == "futuro" else pri)])
    for riga, chiave in (("normale", "scritta"), ("sopra", "scritta_sopra"), ("primario", "scritta_primario")):
        # la scritta che si vuole, se si legge su tutta la sfumatura; se no la prima che ci riesce
        voluta = {"scritta": r["scritta"], "scritta_sopra": c["testo"], "scritta_primario": c["su_primario"]}[chiave]
        punti = _opachi(r[riga], c["fondo"])

        def peggio(x, punti=punti):
            return min(temi.contrasto(x, p) for p in punti)
        # sul pulsante principale, lucido, conta il colore pieno: gli estremi chiari della sfumatura sono solo un filo
        r[chiave] = voluta if peggio(voluta) >= (3.2 if chiave == "scritta_primario" else 4.5) else max((voluta, c["testo"], c["fondo"], bianco, "#0b0d14"), key=peggio)
    return r


def foglio():
    """Ciò che cambia rispetto al foglio comune."""
    s = quale()
    if s not in STILI:
        return ""
    c, t, f, px, m = temi.TEMA, temi.trasparente, forma(), temi.px, temi._mescola
    r, tondo, mat = f["raggio"], _angoli(f["bottone"]), materiale(f)
    pieno, bordo, normale, sopra = c["secondario"], mat["bordo"], _qss(mat["normale"]), _qss(mat["sopra"])
    primario = _qss(mat["primario"], VERSI["fianco"] if f["materiale"] == "olo" or s == "futuro" else VERSI["giu"])
    vetro_pannello = t("pannello", f["vetro"])
    terminale = temi.UI in ("VT323", "Silkscreen")
    altro = mat["altro"]
    if f["titolo"][0] == "Silkscreen" and "Silkscreen" in temi._presenti:        # fatto di quadretti: in piccolo non si legge, resta al nome della finestra
        altro += f'QLabel#grande {{ font-family: "Silkscreen"; font-size: {px(19)}px; }}'
    if f["materiale"] == "pieno":                   # i pulsanti con la sola icona, che è del colore dei pulsanti pieni
        altro += f"QToolButton {{ background: {t('secondario', 35)}; color: {pieno}; }} QToolButton:hover {{ background: {t('secondario', 90)}; color: {c['testo']}; }}"
    scelta = next((x for x in (m(c["pannello"], c["accento"], q / 20) for q in range(9, 2, -1)) if temi.contrasto(c["testo"], x) >= 5 and temi.contrasto(pieno, x) >= 3.5),
                  m(c["pannello"], c["accento"], 0.12))
    if s == "libero":                               # le tabelle coi caratteri del tema: quelli da terminale stonerebbero
        altro += f"""
QTableView, QTreeView, QListView, QProgressBar {{ font-family: "{temi.UI}"; font-size: {px(f['corpo'])}px; }}
QCheckBox, QRadioButton {{ font-weight: 500; }}
QTableView::item:selected, QTreeView::item:selected, QListView::item:selected {{ background: {scelta}; color: {c['testo']}; }}
QTabBar::tab {{ font-weight: 600; }}"""
    if h := f.get("testata"):                       # Soul Spark ha una testata sua (QFrame#testata); le altre la disegnano in finestra_qt.Centro
        altro += f"""
QMainWindow QFrame#testata {{ background: {_sfumato(*_in_fila(h['tinte']))}; border-bottom: 1px solid {m(h['tinte'][-1], '#000000', 0.3)}; }}
QMainWindow QFrame#testata QLabel, QWidget#testata QLabel#grande, QWidget#testata QLabel#nota {{ color: {h['testo']}; }}
QMainWindow QFrame#testata QPushButton#ingranaggio {{ color: {h['testo']}; border-color: {h['testo']}; }}
QWidget#testata QWidget[incasso="true"] {{ background: {c['pannello']}; border-radius: {min(r, 6)}px; }}"""
    return f"""
* {{ font-size: {px(f['corpo'])}px; }}
QMainWindow, QDialog {{ background: {_finestra(f)}; }}
QToolTip {{ border-color: {bordo}; }}
QLabel#sezione {{ font-size: {px(f['corpo'] - (3 if f['titolo'][0] in ('Orbitron', 'Audiowide') else 0))}px; letter-spacing: {f['spazio']}px; border-bottom: 1px solid {c['bordo']}; }}
QLabel#nota {{ font-size: {px(f['corpo'] - 1)}px; }}
QFrame#pannello {{ background: {vetro_pannello}; border: 1px solid {bordo}; border-radius: {r}px; }}

QPushButton, QToolButton {{ background: {normale}; color: {mat['scritta']}; border: 1px solid {bordo}; {tondo} letter-spacing: {f['spazio']}px;
    text-transform: {'uppercase' if f['maiuscole'] else 'none'}; font-size: {px(f['corpo'])}px; font-weight: {400 if terminale else 600}; padding: 7px 16px; }}
QToolButton {{ padding: 5px; }}
QPushButton:hover, QToolButton:hover {{ background: {sopra}; color: {mat['scritta_sopra']}; border-color: {pieno}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {pieno}; color: {temi.su(pieno)}; }}
QPushButton:checked, QToolButton:checked {{ background: {c['accento'] if f['materiale'] == 'pieno' else t('accento', 70)}; border-color: {c['accento']}; }}
QPushButton:disabled, QToolButton:disabled {{ background: transparent; color: {c['tenue']}; border-color: {t('tenue', 70)}; }}
QPushButton#primario {{ background: {primario}; color: {mat['scritta_primario']}; border: 1px solid {m(c['primario'], '#000000', 0.2)}; }}
QPushButton#primario:hover {{ background: {primario}; border: 1px solid {c['testo']}; }}
QPushButton#pericolo {{ background: {t('pericolo', 25)}; color: {c['pericolo']}; }}

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QTimeEdit, QComboBox, QKeySequenceEdit {{
    border-radius: {min(r, 9)}px; font-family: "{temi.UI}"; font-size: {px(f['corpo'])}px; font-weight: {400 if terminale or s == 'libero' else 600}; }}
QCheckBox::indicator, QTableView::indicator, QTreeView::indicator, QListView::indicator {{ border-radius: {min(r, 4)}px; }}
QTableView, QTreeView, QListView {{ border-radius: {min(r, 10)}px; }}
QHeaderView::section {{ text-transform: none; }}
QTabWidget::pane {{ background: {vetro_pannello}; border: 1px solid {bordo}; border-radius: {r}px; border-top-left-radius: 0; }}
QTabBar::tab {{ letter-spacing: {f['spazio']}px; border-top-left-radius: {min(r, 10)}px; border-top-right-radius: {min(r, 10)}px; }}
QTabBar::tab:selected {{ background: {vetro_pannello}; }}
QProgressBar, QProgressBar::chunk {{ border-radius: {min(r, 6)}px; }}
QProgressBar::chunk {{ background: {_sfumato((0, m(c['accento'], c['pannello2'], 0.5)), (1, m(c['primario'], c['pannello2'], 0.5)), verso=VERSI['fianco'])}; }}
QScrollBar:vertical, QScrollBar:horizontal {{ background: transparent; }}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{ background: {m(c['bordo'], c['tenue'], 0.4)}; border-radius: {min(r, 5)}px; }}
QSlider::groove:horizontal {{ border-radius: 2px; background: {m(c['bordo'], c['tenue'], 0.3)}; }}
QSlider::handle:horizontal {{ width: 14px; margin: -5px 0; border-radius: {min(r, 7)}px; }}
QMenu {{ border: 1px solid {bordo}; border-radius: {min(r, 8)}px; padding: 4px; }}
QMenu::item {{ border-radius: {min(r, 6)}px; }}
QMessageBox QLabel {{ font-size: {px(f['corpo'])}px; }}
{altro}
"""


def testata(p, w, h):
    """La fascia dietro la testata della finestra, se il tema la vuole."""
    d = forma().get("testata") if temi.TEMA["nome"] != temi.SISTEMA else None
    if not d:
        return
    g = QLinearGradient(0, 0, 0, h)
    for q, c in _in_fila(d["tinte"]):
        g.setColorAt(q, QColor(c))
    p.fillRect(QRectF(0, 0, w, h), g)
    if d["rigata"]:                                 # le doppie righe in rilievo delle barre del titolo dei lettori musicali
        for y in range(5, h - 4, 4):
            p.fillRect(QRectF(0, y, w, 1), QColor(255, 255, 255, 34))
            p.fillRect(QRectF(0, y + 1, w, 1), QColor(0, 0, 0, 70))
    p.fillRect(QRectF(0, 0, w, 1), QColor(255, 255, 255, 90))
    p.fillRect(QRectF(0, h - 1, w, 1), QColor(0, 0, 0, 90))


def nastro(p, w, h):
    """Il nastro sotto la testata, nella forma dello stile."""
    s, colore = forma()["nastro"], temi.colore
    if s == "nessuno":
        return
    if s == "filamenti":                            # due fili che si intrecciano
        for verso, tinta in ((1, "primario"), (-1, "accento")):
            q = QPainterPath(QPointF(0, h / 2))
            for x in range(0, w + 8, 8):
                q.lineTo(x, h / 2 + verso * (h / 2 - 1.5) * math.sin(x / 26))
            for spesso, alfa in ((4, 50), (1.4, 255)):
                p.setPen(QPen(colore(tinta, alfa), spesso))
                p.drawPath(q)
        return
    p.setPen(Qt.PenStyle.NoPen)
    if s == "strisce":
        for x in range(-h, w + h, 24):
            q = QPainterPath(QPointF(x, h))
            for a, b in ((x + h, 0), (x + h + 12, 0), (x + 12, h)):
                q.lineTo(a, b)
            p.fillPath(q, colore("primario"))
        return
    if s == "led":                                  # verde, giallo, rosso: il livello del volume
        for x in range(0, w, 8):
            q = x / max(1, w)
            p.fillRect(QRectF(x, h / 2 - 1.5, 6, 3), colore("ok" if q < 0.6 else "avviso" if q < 0.85 else "pericolo", 90 if (x // 8) % 7 == 6 else 230))
        return
    g = QLinearGradient(0, 0, w, 0)
    futuro, gel = quale() == "futuro", quale() == "acqua"
    linea = ((0, "primario", 0), (0.5, "primario", 200), (1, "primario", 0)) if gel else ((0, "primario", 255), (0.35 if futuro else 0.5, "accento", 255), (1, "accento", 0))
    for dove, tinta, alfa in {"linea": linea,
                              "metallo": ((0, "bordo", 255), (0.25, "secondario", 200), (0.5, "accento", 150), (0.75, "primario", 200), (1, "bordo", 255)),
                              "arcobaleno": ((0, "primario", 255), (0.3, "secondario", 255), (0.55, "accento", 255), (0.8, "ok", 220), (1, "primario", 255)),
                              "luce": ((0, "primario", 0), (0.3, "primario", 230), (0.6, "ok" if quale() == "vista" else "accento", 230), (1, "primario", 0))}[s]:
        g.setColorAt(dove, colore(tinta, alfa))
    p.setBrush(g)
    alto = {"linea": 2, "metallo": 7, "luce": 3, "arcobaleno": 6}[s]
    r = QRectF(0, (h - alto) / 2, w, alto)
    p.drawRoundedRect(r, alto / 2, alto / 2)
    if alto > 5:
        riflesso(p, r, alto / 2)


def riflesso(p, r, raggio):
    """La luce sulla metà alta: ciò che fa sembrare vetro o metallo una superficie."""
    g = QLinearGradient(r.topLeft(), r.bottomLeft())
    for dove, alfa in ((0, 190), (0.48, 70), (0.5, 0), (1, 60)):
        g.setColorAt(dove, QColor(255, 255, 255, alfa))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(r, raggio, raggio)


def miniatura(tema, w=150, h=94):
    """Un quadretto col tema dentro: cielo, disegno, testata, un pannello e due pulsanti. Per sceglierlo a colpo d'occhio."""
    i = QImage(w * 3, h * 3, QImage.Format.Format_RGB32)         # si disegna in grande: i disegni sono fatti per una finestra
    prima = dict(temi.TEMA)
    temi.TEMA.clear()
    temi.TEMA.update(tema)
    p = QPainter(i)
    try:
        f, tutto = forma(), QRectF(i.rect())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        g = QLinearGradient(tutto.topLeft(), QPointF(tutto.width() * 0.2, tutto.height()))
        for q, c in _in_fila(tappe()):
            g.setColorAt(q, QColor(c))
        p.fillRect(tutto, g)
        if f["disegno"] and f["forza"]:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            svg, dove, ripeti = disegni.disegna(f["disegno"], colori_disegno(f), f["forza"])
            d = QImage(_file_svg(f["disegno"], svg)[5:-2])       # lo legge Qt, come per le finestre
            sx, sy = max(1.0, float(d.width())), max(1.0, float(d.height()))
            if ripeti == "no-repeat":                            # rimpicciolito, tenendo il bordo a cui sta ancorato
                k = min(1.0, max(tutto.width() / min(sx, 1500), tutto.height() / 900))
                sx, sy = sx * k, sy * k
            x0 = tutto.width() - sx if "right" in dove else (tutto.width() - sx) / 2 if "center" in dove else 0
            y0 = tutto.height() - sy if "bottom" in dove else 0
            for y in range(int(tutto.height() / sy) + 1 if ripeti == "repeat-xy" else 1):
                for x in range(int(tutto.width() / sx) + 1 if ripeti != "no-repeat" else 1):
                    p.drawImage(QRectF(x0 + x * sx, y0 + y * sy, sx, sy), d)
        testata(p, i.width(), 44)
        p.setPen(QColor((f.get("testata") or {}).get("testo", tema["secondario"])))
        p.setBrush(p.pen().color())
        p.drawRect(QRectF(16, 17, 110, 10))
        r = min(18, f["raggio"])
        p.setPen(QPen(QColor(tema["bordo"]), 2))
        p.setBrush(temi.colore("pannello", f["vetro"]))
        p.drawRoundedRect(QRectF(20, 66, i.width() - 40, i.height() - 150), r, r)
        for n, largo in enumerate((0.62, 0.45, 0.54)):
            p.fillRect(QRectF(40, 86 + n * 24, (i.width() - 80) * largo, 7), temi.colore("testo" if not n else "tenue"))
        mat, b = materiale(f), min(22, int(f["bottone"].split("px")[0]) * 2)
        for x, riga, filo in ((20, "primario", tema["primario"]), (200, "normale", tema["bordo"])):
            q = QRectF(x, i.height() - 66, 160, 46)
            g = QLinearGradient(q.topLeft(), q.bottomLeft())
            for dove_, c in zip((z[0] for z in mat[riga]), _opachi(mat[riga], tappe()[-1])):
                g.setColorAt(dove_, QColor(c))
            p.setPen(QPen(QColor(filo), 2))
            p.setBrush(g)
            p.drawRoundedRect(q, b, b)
    finally:
        p.end()
        temi.TEMA.clear()
        temi.TEMA.update(prima)
    return i.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
