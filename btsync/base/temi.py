"""I temi. Uno è un file JSON con tredici colori e, se vuole, "stile" e "forma" (le forme: stili.py): quelli comuni stanno in base/temi, i nuovi li scarica
temi_rete.py, quelli dell'utente stanno in ~/.config/eraser-temi/temi e valgono per tutte le app (stesso nome = vince quello dell'utente; quelli fatti
prima stanno in ~/.config/<app>/temi). «sistema» non è un file: usa stile, colori e caratteri del desktop.
Quali temi un'app mostra e con quale parte lo dicono le regole (temi_regole.py), decise dal pannello di Eraser Launcher.

  gestore = temi.avvia(app)          una volta, all'inizio: applica la scelta e segue orario e sistema
  temi.TEMA["primario"]              i colori di adesso, da leggere ogni volta che si disegna
  gestore.cambiato.connect(…)        il tema è cambiato a finestra aperta
"""
import contextlib
import gc
import json
import re
import time
from pathlib import Path

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QPalette

from . import CACHE, CONF, cornice_qt, impostazioni, stili, temi_regole
from .lingua import _, testi

QUI = Path(__file__).resolve().parent
SISTEMA, PREDEFINITO = "sistema", "neon"
NOMI_COLORI = {"fondo": _("Background"), "pannello": _("Panels"), "pannello2": _("Fields"), "bordo": _("Borders"), "primario": _("Primary"),
               "accento": _("Accent"), "secondario": _("Buttons"), "ok": _("Good"), "avviso": _("Warning"), "pericolo": _("Danger"),
               "testo": _("Text"), "tenue": _("Faint text"), "su_primario": _("Text on the primary color")}
COLORI = tuple(NOMI_COLORI)
ORDINE = ("neon", "neon-chiaro", "allerta", "ambra", "magma", "fosforo", "boreale", "orizzonte", "cromo", "cromo-notte", "alieno", "vista", "cielo", "ossidiana", "acqua")
TITOLO, UI, MONO = "Orbitron", "Rajdhani", "Hack"
SCALA = 16 / 15
TEMA: dict = {}
_aggiunte: list = []
_presenti: set = set()         # i caratteri che ci sono


def cartella_utente():
    """Una per tutte le app: un tema fatto in una si trova anche nelle altre."""
    return temi_regole.CARTELLA / "temi"


def cartella_app():
    """Dove li metteva ogni app per conto suo."""
    return CONF / "temi"


def cartella_scaricati():
    return testi().app.data.parent / "themes"


def numero(f):
    """La revisione di un tema: 0 se il file non c'è, 1 se non la dice."""
    try:
        n = json.loads(f.read_text(encoding="utf-8")).get("revisione", 1)
    except (OSError, ValueError, AttributeError):
        return 0
    return n if type(n) is int else 0


def aggiunte(foglio_app):
    """foglio_app(di_sistema) → il foglio di stile dei pezzi dell'app, che si aggiunge a quello comune a ogni cambio di tema."""
    if foglio_app not in _aggiunte:
        _aggiunte.append(foglio_app)


def leggi(f):
    """Il tema di un file; None se non è un tema."""
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict) or not all(re.fullmatch(r"#[0-9a-fA-F]{6}", str(d.get(k))) for k in COLORI):
        return None
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(d.get("primario_testo", d["primario"]))):
        del d["primario_testo"]
    if d.get("stile") not in stili.STILI:           # un nome sbagliato, o di una versione più nuova: restano i colori
        d.pop("stile", None)
    d["forma"] = stili.pulisci(d.get("forma"))
    if not d["forma"]:
        del d["forma"]
    elif "stile" not in d:
        d["stile"] = "libero"
    # il giallo pieno su bianco non si legge: chi vuole dà il colore delle scritte a parte
    return {"primario_testo": d["primario"], **d, "nome": str(d.get("nome") or f.stem)[:40]}


def nome(tema):
    """Quello da mostrare: un tema scaricato porta con sé le sue traduzioni."""
    suoi = tema.get("nomi")
    suo = suoi.get(testi().code) if isinstance(suoi, dict) else None
    return suo[:40] if isinstance(suo, str) and suo else _(tema["nome"])


def temi():
    """{id: tema}: quelli comuni (nell'ordine di qui sopra), i nuovi, poi quelli dell'utente. I file sbagliati si saltano."""
    r = {}
    for cartella in (QUI / "temi", cartella_scaricati(), cartella_app(), cartella_utente()):
        for f in sorted(cartella.glob("*.json"), key=lambda f: (ORDINE.index(f.stem) if f.stem in ORDINE else 99, f.stem)):
            if cartella == cartella_scaricati() and numero(f) <= numero(QUI / "temi" / f.name):
                continue                        # l'app aggiornata ne ha già uno uguale o più nuovo
            if (d := leggi(f)) and f.stem != SISTEMA:
                r[f.stem] = d
    return r


def quando():
    return [("no", _("Always the same")), ("sistema", _("Light or dark like the system")), ("orario", _("Light or dark by the clock"))]


def barre():
    return [("auto", _("Like the theme")), ("app", _("Of the app")), ("sistema", _("Of the system"))]


def da_mostrare(chiave=""):
    """I temi che quest'app può proporre: le regole ne tolgono qualcuno, mai quelli dell'utente né quello in uso.
    chiave: solo per quella casella (tema, tema_chiaro, tema_scuro), dove quello in uso è il suo."""
    via, i = temi_regole.nascosti(), impostazioni.tutte()
    usati = {scelta(i, k) for k in ([chiave] if chiave else ["tema"] if i["tema_auto"] == "no" else ["tema_chiaro", "tema_scuro"])}
    return {k: d for k, d in temi().items() if k not in via or k in usati or dell_utente(k)}


def nomi(chiave=""):
    """[(id, nome da mostrare)], per le caselle di scelta"""
    return [*((k, nome(d)) for k, d in da_mostrare(chiave).items()), (SISTEMA, _("The one of the system"))]


def gruppi():
    """{chiave: nome}: le famiglie della galleria"""
    return {"cyber": _("Cyberpunk and neon"), "anni2000": _("The early 2000s"), "vetro": _("Glass"), "natura": _("Sky, water, nature"),
            "fantascienza": _("Science fiction"), "giochi": _("Video games"), "semplici": _("Simple"), "tuoi": _("Yours")}


def gruppo(ida, tema):
    return "tuoi" if dell_utente(ida) else tema.get("gruppo") if tema.get("gruppo") in gruppi() else "semplici"


def _suo_file(ida):
    """Il file di un tema dell'utente; quello comune a tutte le app se non c'è ancora."""
    suoi = [c / f"{ida}.json" for c in (cartella_utente(), cartella_app())]
    return next((f for f in suoi if f.exists()), suoi[0])


def dell_utente(ida):
    return _suo_file(ida).exists()


def salva(ida, d):
    """Un tema dell'utente, valido per tutte le app. ida vuoto: è nuovo, l'id viene dal nome. → il suo id"""
    d = {k: d[k] for k in ("nome", *COLORI, "primario_testo", "stile", "forma") if k in d}
    if ida:
        _salva(ida, d)
        return ida
    tutti = temi()
    base = re.sub(r"[^a-z0-9]+", "-", d["nome"].lower()).strip("-")[:50] or "tema"
    idn, n = base, 2
    while idn in tutti or idn == SISTEMA:
        idn, n = f"{base}-{n}", n + 1
    _salva(idn, d)
    return idn


def _salva(ida, d):
    f = _suo_file(ida)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")


def cancella(ida):
    """Solo un tema dell'utente: chi lo stava usando torna a quello di partenza."""
    for c in (cartella_utente(), cartella_app()):
        (c / f"{ida}.json").unlink(missing_ok=True)


# ---------------------------------------------------------------- colori e misure

def px(n):
    return max(8, round(n * SCALA))


def colore(nome, alfa=255):
    c = QColor(TEMA[nome])
    c.setAlpha(alfa)
    return c


def trasparente(nome, alfa):
    c = QColor(TEMA[nome])
    return f"rgba({c.red()},{c.green()},{c.blue()},{alfa})"


def luminosita(c):
    def lineare(x):
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    c = QColor(c)
    return 0.2126 * lineare(c.redF()) + 0.7152 * lineare(c.greenF()) + 0.0722 * lineare(c.blueF())


def contrasto(a, b):
    a, b = sorted((luminosita(a), luminosita(b)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def su(c):
    """Bianco o nero: quello che si legge meglio sopra il colore c."""
    return max("#ffffff", "#0b0d14", key=lambda x: contrasto(c, x))


def carica_caratteri():
    global MONO
    for f in sorted((QUI / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(f))
    tutte = set(QFontDatabase.families())
    _presenti.update(tutte)
    _scegli_caratteri()
    MONO = next((m for m in ("Hack", "JetBrains Mono", "Noto Sans Mono", "DejaVu Sans Mono", "Cascadia Mono", "Consolas") if m in tutte), "Monospace")


def _scegli_caratteri():
    """Titoli e testi: quelli dello stile, se ci sono."""
    global TITOLO, UI
    s = stili.forma()
    TITOLO = next((x for x in s["titolo"] if x in _presenti), "Noto Sans Mono")
    UI = next((x for x in s["testo"] if x in _presenti), "Noto Sans")
    if TITOLO == "Silkscreen":                      # solo per il nome della finestra (stili.foglio)
        TITOLO = UI


# ---------------------------------------------------------------- si legge?

LEGGIBILE = (("testo", "fondo", 7), ("testo", "pannello", 7), ("testo", "pannello2", 7), ("tenue", "fondo", 4.5), ("tenue", "pannello", 4.5),
             ("primario_testo", "fondo", 4.5), ("secondario", "fondo", 4.5), ("avviso", "fondo", 4.5), ("pericolo", "fondo", 4.5), ("su_primario", "primario", 4.5))
SULLO_SFONDO = (("testo", 7), ("tenue", 4.5), ("secondario", 4.5), ("primario_testo", 4.5))


def poco_leggibili(solo_nomi=False):
    """Ciò che nel tema in uso non si legge abbastanza: [(chi, dove, quanto, quanto serve)]."""
    r = [(chi, fondo, contrasto(TEMA[chi], TEMA[fondo]), minimo) for chi, fondo, minimo in LEGGIBILE]
    if stili.quale():                               # lo sfondo sfumato: si legge da un capo all'altro
        r += [(chi, punto, contrasto(TEMA[chi], punto), minimo) for punto in stili.tappe() for chi, minimo in SULLO_SFONDO]
        if t := stili.forma().get("testata"):
            r += [("testata", c, contrasto(t["testo"], c), 4.5) for c in t["tinte"]]
    r.append(("accento", "accento", contrasto(su(TEMA["accento"]), TEMA["accento"]), 4.5))
    r = [x for x in r if x[2] < x[3]]
    return sorted({x[0] for x in r}) if solo_nomi else r


def aggiustato():
    """Il tema in uso con le scritte schiarite o scurite quanto basta per leggersi; i colori dei fondi restano."""
    d, sfondi = dict(TEMA), [TEMA["fondo"], TEMA["pannello"], TEMA["pannello2"], *stili.tappe()]
    chiaro = sum(map(luminosita, sfondi)) / len(sfondi) > 0.18

    def verso(c, fondi, minimo):
        punta = "#000000" if chiaro else "#ffffff"
        return next((x for x in (_mescola(c, punta, q / 25) for q in range(26)) if min(contrasto(x, f) for f in fondi) >= minimo), punta)
    for k, minimo in (("testo", 7.1), ("tenue", 4.6), ("primario_testo", 4.6), ("secondario", 4.6), ("ok", 4.6), ("avviso", 4.6), ("pericolo", 4.6)):
        d[k] = verso(d[k], sfondi, minimo)
    if contrasto(d["su_primario"], d["primario"]) < 4.5:
        d["su_primario"] = su(d["primario"])
    if (t := d.get("forma", {}).get("testata")) and min(contrasto(t["testo"], c) for c in t["tinte"]) < 4.5:
        meglio = max(("#ffffff", "#0b0d14"), key=lambda x: min(contrasto(x, c) for c in t["tinte"]))
        d["forma"] = {**d["forma"], "testata": {**t, "testo": meglio}}
    return d


# ---------------------------------------------------------------- quale tema, adesso

def scuro_adesso(sistema_scuro, i=None, ora=None):
    """Con la scelta automatica: ci vuole quello scuro? ora: «21:30», per le prove."""
    i = i or impostazioni.tutte()
    if i["tema_auto"] == "sistema":
        return sistema_scuro
    ora, dalle, alle = ora or time.strftime("%H:%M"), i["scuro_dalle"], i["scuro_alle"]
    return dalle <= ora < alle if dalle <= alle else ora >= dalle or ora < alle          # di solito passa la mezzanotte


def scelta(i, chiave):
    """Il tema scelto dall'utente; se non ne ha mai scelto uno, quello standard delle regole."""
    return i[chiave] if chiave != "tema" or impostazioni.scelta_dall_utente("tema") else temi_regole.standard() or i["tema"]


def scelto(sistema_scuro, i=None):
    i = i or impostazioni.tutte()
    if i["tema_auto"] == "no":
        return scelta(i, "tema")
    return i["tema_scuro"] if scuro_adesso(sistema_scuro, i) else i["tema_chiaro"]


@contextlib.contextmanager
def _senza_pulizie():
    """setStyleSheet passa in fila tutte le finestre e intanto fa girare codice Python: se in quel momento Python butta quelle già
    chiuse (gc), Qt ne trova una che non c'è più e il programma si chiude di colpo."""
    acceso = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        if acceso:
            gc.enable()


class Gestore(QObject):
    """Applica il tema a tutta l'app e lo cambia da solo quando cambia l'ora o il desktop."""
    cambiato = pyqtSignal()

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.stile, self.carattere = app.style().objectName(), QFont(app.font())      # quelli del desktop, per tornarci
        self.adesso = None
        self.anteprima = None                       # un tema mostrato senza sceglierlo: lo usano l'editor e la galleria
        carica_caratteri()
        if hasattr(app.styleHints(), "colorSchemeChanged"):          # da Qt 6.5: con uno più vecchio ci pensa il timer
            app.styleHints().colorSchemeChanged.connect(lambda _s: self.applica(True))
        self.scuro_partenza = luminosita(app.palette().color(QPalette.ColorRole.Window)) < 0.2
        self.timer = QTimer(self, interval=20000, timeout=self.applica)
        self.timer.start()
        self.applica()

    def sistema_scuro(self):
        suggerimenti = self.app.styleHints()
        if hasattr(suggerimenti, "colorScheme"):
            return suggerimenti.colorScheme() == Qt.ColorScheme.Dark
        return self.scuro_partenza

    @property
    def di_sistema(self):
        return self.adesso is not None and self.adesso[0] == SISTEMA

    def applica(self, per_forza=False):
        """Legge le impostazioni e, se serve, cambia tema."""
        with _senza_pulizie():
            self._applica(per_forza)

    def _applica(self, per_forza):
        global SCALA
        i = impostazioni.tutte()
        ida, tutti = scelto(self.sistema_scuro(), i), temi()
        if self.anteprima is not None:
            ida, tutti = "", {"": self.anteprima}
        elif ida != SISTEMA and ida not in tutti:
            ida = PREDEFINITO
        nuovo = (ida, i["dimensione"], json.dumps(tutti.get(ida)))
        if nuovo == self.adesso and not per_forza:
            return
        prima, self.adesso = self.adesso, nuovo
        if prima is not None and prima[1:] == nuovo[1:] and SISTEMA not in (prima[0], ida) and not per_forza:
            return                                  # l'anteprima scelta: è già sullo schermo
        SCALA = max(12, min(26, i["dimensione"])) / 15
        TEMA.clear()
        if ida == SISTEMA:
            if prima is not None and prima[0] != SISTEMA:
                self.app.setStyleSheet("")
                self.app.setStyle(self.stile)
                self.app.setPalette(QPalette())
                self.app.setFont(self.carattere)
            TEMA.update(_dal_sistema(self.app.palette()))
            self.app.setStyleSheet(_foglio_sistema() + "".join(f(True) for f in _aggiunte))
        else:
            TEMA.update(tutti[ida])
            if prima is None or prima[0] == SISTEMA:
                self.app.setStyle("Fusion")
            self.app.setPalette(_tavolozza())
            _scegli_caratteri()
            self.app.setStyleSheet("")              # sostituire un foglio con un altro costa a Qt quattro volte di più che svuotarlo e rimetterlo
            self.app.setStyleSheet(foglio() + stili.foglio() + "".join(f(False) for f in _aggiunte))
        forma = stili.forma()
        sopra = (forma.get("testata") or {}).get("testo")       # i pulsanti della finestra stanno sulla fascia della testata
        cornice_qt.CIANO, cornice_qt.GIALLO = sopra or TEMA["secondario"], TEMA["primario"]
        cornice_qt.RAGGIO, cornice_qt.LUCIDO = min(9, forma["raggio"]), forma["lucido"]
        cornice_qt.ROSSO, cornice_qt.TESTO = TEMA["pericolo"], sopra or TEMA["testo"]
        for w in self.app.allWidgets():
            w.update()
        self.cambiato.emit()


def avvia(app):
    app._temi = Gestore(app)
    return app._temi


def _mescola(a, b, quanto):
    a, b = QColor(a), QColor(b)
    return QColor(*(round(x + (y - x) * quanto) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3]))).name()


def _dal_sistema(p):
    """I nostri nomi con i colori del desktop, per ciò che disegniamo noi."""
    R = QPalette.ColorRole
    fondo, testo, scelta = p.color(R.Window), p.color(R.WindowText), p.color(R.Highlight)
    scuro = luminosita(fondo) < 0.2
    # il colore della selezione può essere poco leggibile come scritta
    scritta = next((c for c in (scelta, p.color(R.Link), testo) if contrasto(c, fondo) >= 3), testo).name()
    return {"nome": SISTEMA, "fondo": fondo.name(), "pannello": p.color(R.Base).name(), "pannello2": p.color(R.AlternateBase).name(),
            "bordo": _mescola(fondo, testo, 0.25), "primario": scelta.name(), "accento": scelta.name(), "secondario": scritta,
            "ok": "#4fd07a" if scuro else "#14783a", "avviso": "#ffab4a" if scuro else "#9a5200", "pericolo": "#ff8492" if scuro else "#c41a36",
            "testo": testo.name(), "tenue": _mescola(testo, fondo, 0.3), "su_primario": p.color(R.HighlightedText).name(), "primario_testo": scritta}


def _tavolozza():
    """Anche ciò che il foglio di stile non copre (finestre dei file, menu) prende i colori del tema."""
    p, R = QPalette(), QPalette.ColorRole
    for ruolo, nome in ((R.Window, "fondo"), (R.WindowText, "testo"), (R.Base, "pannello"), (R.AlternateBase, "pannello2"), (R.Text, "testo"),
                        (R.Button, "pannello2"), (R.ButtonText, "testo"), (R.ToolTipBase, "pannello2"), (R.ToolTipText, "testo"),
                        (R.Highlight, "accento"), (R.Link, "secondario"), (R.PlaceholderText, "tenue")):
        p.setColor(ruolo, QColor(TEMA[nome]))
    p.setColor(R.HighlightedText, QColor(su(TEMA["accento"])))
    for ruolo in (R.WindowText, R.Text, R.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, ruolo, QColor(TEMA["tenue"]))
    return p


def _foglio_sistema():
    """Solo i nomi che usiamo noi: tutto il resto è del desktop."""
    c = TEMA
    return f"""
QLabel#sezione {{ font-weight: 700; padding: 6px 0 4px 0; border-bottom: 1px solid {c['bordo']}; }}
QLabel#nota {{ color: {c['tenue']}; }}
QLabel#avviso {{ color: {c['avviso']}; font-weight: 600; }}
QLabel#errore {{ color: {c['pericolo']}; font-weight: 600; }}
QLabel#grande {{ font-size: 15pt; font-weight: 600; }}
"""


SEGNI = {"giu": "M3 5l5 6 5-6", "su": "M3 11l5-6 5 6", "spunta": "M3 8.5l3.5 3.5L13 4.5"}


def _segno(nome, colore):
    """Frecce e spunte: i fogli di stile di Qt le vogliono in un file, quindi si scrivono nella cache col colore del tema."""
    f = CACHE / f"segno-{nome}-{colore[1:]}.svg"
    if not f.exists():
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="{SEGNI[nome]}" fill="none" stroke="{colore}" '
                         'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>', encoding="utf-8")
        except OSError:
            return "none"
    return f'url("{f.as_posix()}")'


def foglio():
    c, t = TEMA, trasparente
    giu, alza, spunta = _segno("giu", c["secondario"]), _segno("su", c["secondario"]), _segno("spunta", su(c["secondario"]))
    su_acc, chiaro = su(c['accento']), QColor(c['primario']).lighter(118).name()
    return f"""
* {{ font-family: "{UI}"; font-size: {px(15)}px; color: {c['testo']}; }}
QMainWindow, QDialog {{ background: {c['fondo']}; }}
QToolTip {{ background: {c['pannello2']}; color: {c['testo']}; border: 1px solid {c['secondario']}; padding: 6px; }}

QLabel#sezione {{ font-family: "{TITOLO}"; font-size: {px(12)}px; font-weight: 700; letter-spacing: 3px;
                  color: {c['primario_testo']}; padding: 6px 0 4px 0; border-bottom: 1px solid {t('accento', 140)}; }}
QLabel#nota {{ color: {c['tenue']}; font-size: {px(14)}px; }}
QLabel#avviso {{ color: {c['avviso']}; font-weight: 600; }}
QLabel#errore {{ color: {c['pericolo']}; font-weight: 600; }}
QLabel#grande {{ font-family: "{TITOLO}"; font-size: {px(20)}px; color: {c['secondario']}; }}
QFrame#pannello {{ background: {c['pannello']}; border: 1px solid {c['bordo']}; }}

QPushButton, QToolButton {{ font-family: "{UI}"; font-weight: 700; font-size: {px(14)}px; letter-spacing: 2px;
               text-transform: uppercase; color: {c['secondario']}; background: {t('secondario', 13)};
               border: 1px solid {c['secondario']}; padding: 7px 16px; }}
QToolButton {{ padding: 5px; }}
QPushButton:hover, QToolButton:hover {{ background: {t('secondario', 45)}; color: {c['testo']}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {c['secondario']}; color: {su(c['secondario'])}; }}
QPushButton:checked, QToolButton:checked {{ background: {t('accento', 60)}; border-color: {c['accento']}; }}
QPushButton:focus, QToolButton:focus {{ border: 2px solid {c['accento']}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {c['tenue']}; border-color: {c['bordo']}; background: transparent; }}
QPushButton#primario {{ color: {c['su_primario']}; background: {c['primario']}; border: 1px solid {c['primario']}; }}
QPushButton#primario:hover {{ background: {chiaro}; }}
QPushButton#primario:focus {{ border: 2px solid {c['accento']}; }}
QPushButton#primario:disabled {{ background: {c['pannello2']}; color: {c['tenue']}; border-color: {c['bordo']}; }}
QPushButton#pericolo {{ color: {c['pericolo']}; border-color: {c['pericolo']}; background: {t('pericolo', 20)}; }}
QPushButton#pericolo:hover {{ background: {c['pericolo']}; color: {su(c['pericolo'])}; }}

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QTimeEdit, QComboBox, QKeySequenceEdit {{
    background: {c['pannello2']}; border: 1px solid {c['bordo']}; padding: 5px 7px; selection-background-color: {c['accento']};
    selection-color: {su_acc}; font-family: "{MONO}"; font-size: {px(13)}px; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTimeEdit:focus, QComboBox:focus {{
    border: 1px solid {c['secondario']}; }}
QComboBox QAbstractItemView {{ background: {c['pannello2']}; border: 1px solid {c['secondario']};
    selection-background-color: {c['accento']}; selection-color: {su_acc}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: {giu}; width: 12px; height: 12px; margin-right: 8px; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 20px; border: none; background: transparent; }}
QAbstractSpinBox::up-arrow {{ image: {alza}; width: 9px; height: 9px; }}
QAbstractSpinBox::down-arrow {{ image: {giu}; width: 9px; height: 9px; }}

QCheckBox, QRadioButton {{ spacing: 8px; font-weight: 600; padding-left: 3px; }}
QCheckBox:disabled, QRadioButton:disabled {{ color: {c['tenue']}; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 14px; height: 14px; border: 1px solid {c['secondario']}; background: {c['fondo']}; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QTableView::indicator, QTreeView::indicator, QListView::indicator {{ width: 14px; height: 14px; border: 1px solid {c['secondario']}; background: {c['fondo']}; }}
QTableView::indicator:checked, QTreeView::indicator:checked, QListView::indicator:checked {{ background: {c['secondario']}; image: {spunta}; }}
QCheckBox::indicator:checked {{ background: {c['secondario']}; image: {spunta}; }}
QRadioButton::indicator:checked {{ background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
    stop:0 {c['secondario']}, stop:0.55 {c['secondario']}, stop:0.65 {c['fondo']}); }}
QCheckBox::indicator:checked:disabled {{ background: {c['tenue']}; }}
QCheckBox::indicator:disabled {{ border-color: {c['tenue']}; }}

QTableView, QTreeView, QListView {{
    background: {c['pannello']}; alternate-background-color: {c['pannello2']}; border: 1px solid {c['bordo']};
    gridline-color: {c['bordo']}; selection-background-color: {t('accento', 90)}; selection-color: {c['testo']};
    font-family: "{MONO}"; font-size: {px(13)}px; outline: 0; }}
QTableView::item, QTreeView::item {{ padding: 3px 4px; }}
QHeaderView::section {{ background: {c['pannello2']}; color: {c['primario_testo']}; border: none; border-right: 1px solid {c['bordo']};
    border-bottom: 1px solid {c['primario_testo']}; padding: 5px 6px; font-family: "{UI}"; font-weight: 700;
    font-size: {px(13)}px; letter-spacing: 1px; text-transform: uppercase; }}
QTableCornerButton::section {{ background: {c['pannello2']}; border: none; }}

QTabWidget::pane {{ border: 1px solid {c['bordo']}; top: -1px; background: {c['pannello']}; }}
QTabBar::tab {{ background: transparent; color: {c['tenue']}; padding: 8px 18px; font-weight: 700;
    letter-spacing: 2px; border: 1px solid transparent; border-bottom: none; }}
QTabBar::tab:selected {{ color: {c['primario_testo']}; border-color: {c['bordo']}; border-top: 2px solid {c['primario']}; background: {c['pannello']}; }}
QTabBar::tab:hover {{ color: {c['testo']}; }}

QProgressBar {{ background: {c['pannello2']}; border: 1px solid {c['bordo']}; height: 14px; text-align: center;
    font-family: "{MONO}"; font-size: {px(11)}px; color: {c['testo']}; }}
QProgressBar::chunk {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {c['accento']}, stop:1 {c['primario']}); }}

QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: {c['fondo']}; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {c['bordo']}; min-height: 30px; }}
QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {{ background: {c['secondario']}; }}
QScrollBar:horizontal {{ background: {c['fondo']}; height: 10px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {c['bordo']}; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

QSplitter::handle {{ background: {c['bordo']}; }}
QSplitter::handle:hover {{ background: {c['secondario']}; }}
QSlider::groove:horizontal {{ background: {c['bordo']}; height: 4px; }}
QSlider::handle:horizontal {{ background: {c['secondario']}; width: 12px; margin: -6px 0; }}
QMenu {{ background: {c['pannello2']}; border: 1px solid {c['secondario']}; }}
QMenu::item {{ padding: 5px 22px; }}
QMenu::item:selected {{ background: {c['accento']}; color: {su_acc}; }}
QMenu::item:disabled {{ color: {c['tenue']}; }}
QMessageBox QLabel {{ font-size: {px(15)}px; }}
"""
