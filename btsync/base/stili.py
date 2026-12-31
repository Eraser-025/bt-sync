"""Gli stili: la forma dei pezzi (angoli, vetro, riflessi, sfondo), oltre ai colori. Un tema lo chiede con "stile" nel suo JSON;
senza, resta l'aspetto squadrato di sempre. I colori vengono sempre dal tema, quindi una copia fatta dall'utente si può ricolorare.

  stili.forma()["raggio"]     angoli dei riquadri, per chi disegna da sé
  stili.forma()["vetro"]      quanto è pieno un pannello (0-255): sotto si vede lo sfondo della finestra
"""
import hashlib
import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainterPath, QPen

from . import CACHE, temi

SQUADRATO = {"raggio": 0, "vetro": 255, "lucido": False}
# raggio: riquadri; bottone: angoli dei pulsanti; caratteri: (titoli, testi), i primi che ci sono; corpo: grandezza rispetto al solito
STILI: dict = {
    "futuro": {"raggio": 12, "vetro": 235, "lucido": False, "bottone": "9px", "titolo": ("Rajdhani",), "testo": ("Rajdhani",), "corpo": 15, "spazio": 1},
    "cromo": {"raggio": 16, "vetro": 175, "lucido": True, "bottone": "14px", "titolo": ("Orbitron",), "testo": ("Rajdhani",), "corpo": 15, "spazio": 1},
    "alieno": {"raggio": 18, "vetro": 185, "lucido": False, "bottone": "14px 4px 14px 4px", "titolo": ("Orbitron",), "testo": ("Rajdhani",), "corpo": 15,
               "spazio": 1},
    "vista": {"raggio": 7, "vetro": 165, "lucido": True, "bottone": "4px", "titolo": ("Segoe UI", "Noto Sans", "DejaVu Sans"),
              "testo": ("Segoe UI", "Noto Sans", "DejaVu Sans"), "corpo": 13, "spazio": 0},
    "acqua": {"raggio": 10, "vetro": 225, "lucido": True, "bottone": "15px", "titolo": ("Lucida Grande", "Noto Sans", "DejaVu Sans"),
              "testo": ("Lucida Grande", "Noto Sans", "DejaVu Sans"), "corpo": 13, "spazio": 0},
    "olo": {"raggio": 18, "vetro": 170, "lucido": True, "bottone": "15px", "titolo": ("Orbitron",), "testo": ("Rajdhani",), "corpo": 15, "spazio": 1},
}


def quale():
    return temi.TEMA.get("stile", "")


def _chiaro():
    return temi.luminosita(temi.TEMA["fondo"]) > 0.4


def forma():
    return STILI.get(quale(), SQUADRATO)


def _svg(nome, testo):
    """Un disegno per lo sfondo: i fogli di stile di Qt lo vogliono in un file. Col contenuto nel nome non resta mai quello vecchio."""
    f = CACHE / f"sfondo-{nome}-{hashlib.sha256(testo.encode()).hexdigest()[:12]}.svg"
    if not f.exists():
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(testo, encoding="utf-8")
        except OSError:
            return "none"
    return f'url("{f.as_posix()}")'


def _cellule(c):
    """Pelle aliena: cellule a sei lati coi bordi molli, che si ripetono senza che si veda la giunta."""
    r, w, h = 30, 30 * math.sqrt(3), 90
    pezzi = []
    for cx, cy in ((0, 0), (w, 0), (w / 2, 45), (0, 90), (w, 90)):
        p = [(cx + r * 0.9 * math.sin(math.radians(60 * k)), cy + r * 0.9 * math.cos(math.radians(60 * k))) for k in range(6)]
        d = ""
        for prima, a, dopo in zip(p[-1:] + p[:-1], p, p[1:] + p[:1]):       # ogni angolo è una curva fra due punti vicini a lui
            (x1, y1), (x2, y2) = (((a[0] * 0.78 + b[0] * 0.22), (a[1] * 0.78 + b[1] * 0.22)) for b in (prima, dopo))
            d += f"{'L' if d else 'M'}{x1:.1f} {y1:.1f}Q{a[0]:.1f} {a[1]:.1f} {x2:.1f} {y2:.1f}"
        pezzi.append(f'<path d="{d}Z" fill="{c["accento"]}" fill-opacity="0.045" stroke="{c["primario"]}" stroke-opacity="0.12" stroke-width="1.4"/>'
                     f'<circle cx="{cx:.1f}" cy="{cy}" r="3" fill="{c["primario"]}" fill-opacity="0.10"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.2f}" height="{h}" viewBox="0 0 {w:.2f} {h}">{"".join(pezzi)}</svg>', "left top", "repeat-xy")


def _bolle(c):
    """Metallo liquido: gocce lucide che si toccano."""
    gocce = ((430, 250, 120), (290, 300, 74), (205, 262, 40), (330, 175, 46), (140, 318, 24), (505, 105, 40), (420, 95, 17))
    d = "".join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="url(#g)"/><ellipse cx="{x - r * 0.28:.0f}" cy="{y - r * 0.42:.0f}" rx="{r * 0.42:.0f}" '
                f'ry="{r * 0.24:.0f}" fill="#ffffff" fill-opacity="0.75"/>' for x, y, r in gocce)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="560" height="380" viewBox="0 0 560 380"><defs><radialGradient id="g" cx="0.4" cy="0.3" r="0.75">'
            f'<stop offset="0" stop-color="#ffffff" stop-opacity="0.9"/><stop offset="0.5" stop-color="{c["bordo"]}" stop-opacity="0.45"/>'
            f'<stop offset="0.8" stop-color="{c["secondario"]}" stop-opacity="0.28"/><stop offset="1" stop-color="#ffffff" stop-opacity="0.8"/>'
            f'</radialGradient></defs>{d}</svg>', "right bottom", "no-repeat")


def _aurora(c):
    """Le scie di luce che attraversano il vetro."""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="1400" height="700" viewBox="0 0 1400 700"><defs><linearGradient id="a" x1="0" y1="1" x2="1" y2="0">'
            f'<stop offset="0" stop-color="{c["primario"]}" stop-opacity="0"/><stop offset="0.6" stop-color="{c["primario"]}" stop-opacity="0.20"/>'
            f'<stop offset="1" stop-color="#ffffff" stop-opacity="0.16"/></linearGradient><linearGradient id="b" x1="0" y1="0" x2="1" y2="0">'
            f'<stop offset="0" stop-color="{c["ok"]}" stop-opacity="0"/><stop offset="1" stop-color="{c["ok"]}" stop-opacity="0.20"/></linearGradient></defs>'
            '<path d="M0 640C420 560 800 380 1400 0V190C900 460 480 610 0 640Z" fill="url(#a)"/>'
            '<path d="M120 700C600 560 1000 420 1400 120V260C1050 500 640 640 120 700Z" fill="url(#b)"/>'
            '<path d="M300 0C560 180 900 260 1400 230V250C880 290 520 210 260 0Z" fill="url(#a)"/></svg>', "right top", "no-repeat")


def _righe(_c):
    """Righine orizzontali appena visibili."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="8" height="4" viewBox="0 0 8 4"><rect width="8" height="2" fill="#ffffff" fill-opacity="0.5"/></svg>',
            "left top", "repeat-xy")


def _olografico(c):
    """Un velo di seta iridescente: tanti fili fra due onde, che dove si incrociano sembrano piegarsi. E qualche scintilla a quattro punte."""
    a, b = (0, 395, 190, 420, 300, 150, 520, 250, 700, 340, 760, 120, 900, 60), (0, 420, 240, 330, 330, 400, 540, 330, 720, 270, 780, 300, 900, 215)

    def onda(q):
        return "M{:.1f} {:.1f}C{:.1f} {:.1f} {:.1f} {:.1f} {:.1f} {:.1f}S{:.1f} {:.1f} {:.1f} {:.1f}".format(
            *(x + (y - x) * q for x, y in zip(a[:8] + a[10:], b[:8] + b[10:])))
    quanti = 26
    d = "".join(f'<path d="{onda(k / quanti)}" fill="none" stroke="url(#o)" stroke-width="{2.2 if k in (0, quanti) else 1}" '
                f'stroke-opacity="{0.95 if k in (0, quanti) else 0.55}"/>' for k in range(quanti + 1))
    d += "".join(f'<path d="M{x} {y - k}Q{x} {y} {x + k} {y}Q{x} {y} {x} {y + k}Q{x} {y} {x - k} {y}Q{x} {y} {x} {y - k}Z" fill="#ffffff" fill-opacity="0.75"/>'
                 for x, y, k in ((640, 205, 24), (838, 92, 15), (392, 262, 11)))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="430" viewBox="0 0 900 430"><defs>'
            f'<linearGradient id="o" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="900" y2="0">'
            f'<stop offset="0" stop-color="{c["primario"]}" stop-opacity="0"/><stop offset="0.3" stop-color="{c["primario"]}" stop-opacity="0.55"/>'
            f'<stop offset="0.5" stop-color="{c["secondario"]}" stop-opacity="0.6"/><stop offset="0.68" stop-color="{c["accento"]}" stop-opacity="0.65"/>'
            f'<stop offset="0.85" stop-color="{c["ok"]}" stop-opacity="0.4"/><stop offset="1" stop-color="{c["primario"]}" stop-opacity="0.6"/>'
            f'</linearGradient></defs>{d}</svg>', "right bottom", "no-repeat")


SFONDI = {"cromo": _bolle, "alieno": _cellule, "vista": _aurora, "acqua": _righe, "olo": _olografico}


def _sfumato(*tappe, verso="x1:0, y1:0, x2:0, y2:1"):
    return f"qlineargradient({verso}, " + ", ".join(f"stop:{q} {c}" for q, c in tappe) + ")"


def tappe():
    """I colori che lo sfondo della finestra attraversa: le scritte devono leggersi su tutti."""
    c, m = temi.TEMA, temi._mescola
    return {"futuro": (m(c["fondo"], "#ffffff", 0.7), c["fondo"]), "cromo": (m(c["fondo"], "#ffffff", 0.75), c["fondo"], m(c["fondo"], "#ffffff", 0.5)),
            "alieno": (m(c["fondo"], c["accento"], 0.13), c["fondo"]), "acqua": (m(c["fondo"], "#ffffff", 0.45), c["fondo"]),
            "olo": (m(c["fondo"], c["accento"], 0.13), c["fondo"], m(c["fondo"], c["primario"], 0.13)),
            "vista": (m(c["fondo"], "#ffffff", 0.75), c["fondo"], m(c["fondo"], "#ffffff", 0.55)) if _chiaro() else
                     (c["fondo"], m(c["fondo"], c["primario"], 0.16), c["fondo"])}[quale()]


def _finestra(s):
    t = tappe()
    if s == "alieno":
        r = f"qradialgradient(cx:0.75, cy:0.1, radius:0.9, fx:0.75, fy:0.1, stop:0 {t[0]}, stop:1 {t[1]})"
    else:
        r = _sfumato(*((round(i / (len(t) - 1), 2), c) for i, c in enumerate(t)), verso="x1:0, y1:0, x2:0.35, y2:1")
    if s in SFONDI:
        testo, posto, ripeti = SFONDI[s](temi.TEMA)
        r = f"{r}; background-image: {_svg(s, testo)}; background-position: {posto}; background-repeat: {ripeti}"
    return r


def _angoli(quanto):
    """«a b c d» → i quattro angoli, da in alto a sinistra in senso orario (Qt non accetta la forma breve)."""
    q = quanto.split() * (4 if " " not in quanto else 1)
    return "".join(f"border-{dove}-radius: {x}; " for dove, x in zip(("top-left", "top-right", "bottom-right", "bottom-left"), q))


def foglio():
    """Ciò che cambia rispetto al foglio comune."""
    s = quale()
    if s not in STILI:
        return ""
    c, t, f, px, m = temi.TEMA, temi.trasparente, STILI[s], temi.px, temi._mescola
    r, tondo = f["raggio"], _angoli(f["bottone"])
    pieno = c["secondario"]
    if s == "futuro":
        normale, sopra = c["pannello"], m(c["pannello"], pieno, 0.12)
        primario, bordo = _sfumato((0, c["primario"]), (1, m(c["primario"], c["accento"], 0.45)), verso="x1:0, y1:0, x2:1, y2:0"), c["bordo"]
    elif s == "cromo":
        normale = _sfumato((0, "#ffffff"), (0.45, m(c["bordo"], "#ffffff", 0.6)), (0.5, m(c["bordo"], "#ffffff", 0.35)), (1, "#ffffff"))
        sopra = _sfumato((0, "#ffffff"), (0.45, m(pieno, "#ffffff", 0.75)), (0.5, m(pieno, "#ffffff", 0.62)), (1, "#ffffff"))
        primario = _sfumato((0, m(c["primario"], "#ffffff", 0.35)), (0.48, c["primario"]), (0.5, m(c["primario"], "#000000", 0.12)), (1, c["primario"]))
        bordo = m(c["bordo"], "#000000", 0.18)
    elif s == "alieno":
        normale = f"qradialgradient(cx:0.5, cy:1, radius:0.9, fx:0.5, fy:1, stop:0 {t('secondario', 55)}, stop:1 {t('secondario', 12)})"
        sopra = f"qradialgradient(cx:0.5, cy:1, radius:1, fx:0.5, fy:1, stop:0 {t('secondario', 130)}, stop:1 {t('accento', 50)})"
        primario = _sfumato((0, c["primario"]), (1, m(c["primario"], c["secondario"], 0.5)), verso="x1:0, y1:0, x2:1, y2:1")
        bordo = t("secondario", 130)
    elif s == "acqua":                              # gocce di gel: chiare in alto, un riflesso netto, più chiare in fondo
        normale = _sfumato((0, "#ffffff"), (0.48, m(c["pannello2"], c["bordo"], 0.12)), (0.5, m(c["pannello2"], c["bordo"], 0.38)), (1, "#ffffff"))
        sopra = _sfumato((0, "#ffffff"), (0.48, m("#ffffff", c["primario"], 0.18)), (0.5, m("#ffffff", c["primario"], 0.32)), (1, "#ffffff"))
        primario = _sfumato((0, m(c["primario"], "#ffffff", 0.3)), (0.48, c["primario"]), (0.5, m(c["primario"], "#000000", 0.15)),
                            (1, m(c["primario"], "#ffffff", 0.25)))
        bordo = m(c["bordo"], "#000000", 0.12)
    elif s == "olo":                                # cromo nero; il pulsante principale è una pellicola olografica
        normale = _sfumato((0, m(c["fondo"], c["bordo"], 0.75)), (0.48, m(c["fondo"], c["bordo"], 0.25)), (0.5, c["fondo"]), (1, m(c["fondo"], c["bordo"], 0.5)))
        sopra = _sfumato((0, m(c["fondo"], c["primario"], 0.42)), (0.48, m(c["fondo"], c["primario"], 0.18)), (0.5, c["fondo"]), (1, m(c["fondo"], c["accento"], 0.45)))
        primario = _sfumato((0, c["primario"]), (0.5, c["secondario"]), (1, m(c["accento"], "#ffffff", 0.25)), verso="x1:0, y1:0, x2:1, y2:0.4")
        bordo = m(c["bordo"], c["secondario"], 0.25)
    elif _chiaro():                                 # vista, col cielo di giorno
        normale = _sfumato((0, "#ffffff"), (0.48, m("#ffffff", c["primario"], 0.05)), (0.5, m("#ffffff", c["primario"], 0.14)), (1, m("#ffffff", c["primario"], 0.06)))
        sopra = _sfumato((0, "#ffffff"), (0.48, m("#ffffff", c["primario"], 0.16)), (0.5, m("#ffffff", c["primario"], 0.28)), (1, m("#ffffff", c["primario"], 0.14)))
        primario = _sfumato((0, m(c["primario"], "#ffffff", 0.3)), (0.48, m(c["primario"], "#ffffff", 0.06)), (0.5, m(c["primario"], "#000000", 0.1)),
                            (1, m(c["primario"], "#ffffff", 0.15)))
        bordo = c["bordo"]
    else:
        def vetro(tinta, forte):
            return _sfumato((0, t(tinta, forte + 40)), (0.48, t(tinta, forte)), (0.5, t("fondo", 150)), (1, t(tinta, forte + 15)))
        normale, sopra, bordo = vetro("testo", 45), vetro("primario", 120), t("testo", 110)
        primario = _sfumato((0, m(c["primario"], "#ffffff", 0.45)), (0.48, m(c["primario"], "#ffffff", 0.12)), (0.5, c["primario"]),
                            (1, m(c["primario"], "#ffffff", 0.3)))
    vetro_pannello = t("pannello", f["vetro"])
    return f"""
* {{ font-size: {px(f['corpo'])}px; }}
QMainWindow, QDialog {{ background: {_finestra(s)}; }}
QToolTip {{ border-color: {bordo}; }}
QLabel#sezione {{ font-size: {px(f['corpo'] - (3 if f['titolo'][0] == 'Orbitron' else 0))}px; letter-spacing: {f['spazio']}px; border-bottom: 1px solid {c['bordo']}; }}
QLabel#nota {{ font-size: {px(f['corpo'] - 1)}px; }}
QFrame#pannello {{ background: {vetro_pannello}; border: 1px solid {bordo}; border-radius: {r}px; }}

QPushButton, QToolButton {{ background: {normale}; border: 1px solid {bordo}; {tondo} letter-spacing: {f['spazio']}px; text-transform: none;
    font-size: {px(f['corpo'])}px; font-weight: 600; padding: 7px 16px; }}
QToolButton {{ padding: 5px; }}
QPushButton:hover, QToolButton:hover {{ background: {sopra}; border-color: {pieno}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {pieno}; color: {temi.su(pieno)}; }}
QPushButton:checked, QToolButton:checked {{ background: {t('accento', 70)}; border-color: {c['accento']}; }}
QPushButton:disabled, QToolButton:disabled {{ background: transparent; border-color: {t('tenue', 70)}; }}
QPushButton#primario {{ background: {primario}; border: 1px solid {m(c['primario'], '#000000', 0.2)}; }}
QPushButton#primario:hover {{ background: {primario}; border: 1px solid {c['testo']}; }}
QPushButton#pericolo {{ background: {t('pericolo', 25)}; }}

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QTimeEdit, QComboBox, QKeySequenceEdit {{
    border-radius: {min(r, 9)}px; font-family: "{temi.UI}"; font-size: {px(f['corpo'])}px; font-weight: 600; }}
QCheckBox::indicator, QTableView::indicator, QTreeView::indicator, QListView::indicator {{ border-radius: {min(r, 4)}px; }}
QTableView, QTreeView, QListView {{ border-radius: {min(r, 10)}px; }}
QHeaderView::section {{ text-transform: none; }}
QTabWidget::pane {{ background: {vetro_pannello}; border: 1px solid {bordo}; border-radius: {r}px; border-top-left-radius: 0; }}
QTabBar::tab {{ letter-spacing: {f['spazio']}px; border-top-left-radius: {min(r, 10)}px; border-top-right-radius: {min(r, 10)}px; }}
QTabBar::tab:selected {{ background: {vetro_pannello}; }}
QProgressBar, QProgressBar::chunk {{ border-radius: 6px; }}
QScrollBar:vertical, QScrollBar:horizontal {{ background: transparent; }}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{ background: {m(c['bordo'], c['tenue'], 0.4)}; border-radius: 5px; }}
QSlider::groove:horizontal {{ border-radius: 2px; background: {m(c['bordo'], c['tenue'], 0.3)}; }}
QSlider::handle:horizontal {{ width: 14px; margin: -5px 0; border-radius: 7px; }}
QMenu {{ border: 1px solid {bordo}; border-radius: {min(r, 8)}px; padding: 4px; }}
QMenu::item {{ border-radius: {min(r, 6)}px; }}
QMessageBox QLabel {{ font-size: {px(f['corpo'])}px; }}
"""


def nastro(p, w, h):
    """Il nastro sotto la testata, nella forma dello stile."""
    s, colore = quale(), temi.colore
    if s == "alieno":                               # due filamenti che si intrecciano
        for verso, tinta in ((1, "primario"), (-1, "accento")):
            q = QPainterPath(QPointF(0, h / 2))
            for x in range(0, w + 8, 8):
                q.lineTo(x, h / 2 + verso * (h / 2 - 1.5) * math.sin(x / 26))
            for spesso, alfa in ((4, 50), (1.4, 255)):
                p.setPen(QPen(colore(tinta, alfa), spesso))
                p.drawPath(q)
        return
    g = QLinearGradient(0, 0, w, 0)
    for dove, tinta, alfa in {"futuro": ((0, "primario", 255), (0.35, "accento", 255), (1, "accento", 0)),
                              "cromo": ((0, "bordo", 255), (0.25, "secondario", 200), (0.5, "accento", 150), (0.75, "primario", 200), (1, "bordo", 255)),
                              "acqua": ((0, "primario", 0), (0.5, "primario", 200), (1, "primario", 0)),
                              "olo": ((0, "primario", 255), (0.3, "secondario", 255), (0.55, "accento", 255), (0.8, "ok", 220), (1, "primario", 255)),
                              "vista": ((0, "primario", 0), (0.3, "primario", 230), (0.6, "ok", 230), (1, "primario", 0))}[s]:
        g.setColorAt(dove, colore(tinta, alfa))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    alto = {"futuro": 2, "cromo": 7, "vista": 3, "acqua": 2, "olo": 6}[s]
    r = QRectF(0, (h - alto) / 2, w, alto)
    p.drawRoundedRect(r, alto / 2, alto / 2)
    if s in ("cromo", "olo"):
        riflesso(p, r, alto / 2)


def riflesso(p, r, raggio):
    """La luce sulla metà alta: ciò che fa sembrare vetro o metallo una superficie."""
    g = QLinearGradient(r.topLeft(), r.bottomLeft())
    for dove, alfa in ((0, 190), (0.48, 70), (0.5, 0), (1, 60)):
        g.setColorAt(dove, QColor(255, 255, 255, alfa))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(r, raggio, raggio)
