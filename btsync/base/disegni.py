"""I disegni dietro le finestre: SVG fatti coi colori del tema. Un tema ne sceglie uno per nome («disegno» nella sua forma, vedi stili.py).

Ogni funzione prende i colori del tema, con in più «uno» e «due» (le tinte del disegno), e ritorna (svg, dove, come si ripete).
Quelli larghi quanto uno schermo sono alti fissi e stanno ancorati a un bordo: gli sfondi dei fogli di stile di Qt non si allargano.
"""
import math
import random

LARGO = 3840


def _svg(w, h, dentro, dove="left top", ripeti="repeat-xy", sfumature=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><defs>{sfumature}</defs>{dentro}</svg>', dove, ripeti)


def _lineare(nome, *tappe, giu=True):
    verso = 'x1="0" y1="0" x2="0" y2="1"' if giu else 'x1="0" y1="0" x2="1" y2="0"'
    return f'<linearGradient id="{nome}" {verso}>' + "".join(f'<stop offset="{q}" stop-color="{c}" stop-opacity="{a}"/>' for q, c, a in tappe) + "</linearGradient>"


def _tondo(nome, *tappe):
    return f'<radialGradient id="{nome}" cx="0.5" cy="0.5" r="0.5">' + "".join(f'<stop offset="{q}" stop-color="{c}" stop-opacity="{a}"/>' for q, c, a in tappe) + "</radialGradient>"


def _linea(x1, y1, x2, y2, c, a, s=1.0):
    return f'<path d="M{x1:.1f} {y1:.1f}L{x2:.1f} {y2:.1f}" stroke="{c}" stroke-opacity="{a:.2f}" stroke-width="{s}" fill="none"/>'


def _nuvola(caso, x, y, largo):
    """Una nuvola: fiocchi sfumati sopra una base piatta."""
    fiocchi = [(x + largo * (caso.random() - 0.5) * 0.9, y - largo * caso.random() * 0.10, largo * (0.13 + caso.random() * 0.14)) for _n in range(16)]
    return "".join(f'<ellipse cx="{a:.0f}" cy="{b:.0f}" rx="{r:.0f}" ry="{r * 0.55:.0f}" fill="url(#n)"/>' for a, b, r in fiocchi)


NEVE = _tondo("n", (0, "#ffffff", 0.75), (0.55, "#ffffff", 0.45), (1, "#ffffff", 0))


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


def _nuvole(_c):
    """Cielo sereno: poche nuvole bianche, sparse."""
    caso = random.Random(7)
    posti = ((330, 210, 420), (980, 120, 300), (1420, 330, 520), (2050, 160, 380), (2700, 290, 460), (3350, 140, 360), (650, 560, 340), (1750, 640, 300), (3000, 620, 420))
    return _svg(LARGO, 800, "".join(_nuvola(caso, *p) for p in posti), "left top", "no-repeat", NEVE)


def _colline(c):
    """Il prato verde sotto il cielo che tutti ricordano."""
    caso = random.Random(3)
    d = "".join(_nuvola(caso, *p) for p in ((420, 330, 460), (1150, 240, 380), (1750, 400, 300), (2500, 280, 480), (3300, 360, 400)))
    d += ('<path d="M0 760C500 640 900 640 1500 730S2700 800 3840 650V900H0Z" fill="url(#b)"/>'
          '<path d="M0 840C700 660 1300 700 1900 790S3100 860 3840 760V900H0Z" fill="url(#a)"/>')
    return _svg(LARGO, 900, d, "center bottom", "no-repeat", NEVE + _lineare("a", (0, c["uno"], 1), (1, c["due"], 1)) + _lineare("b", (0, c["due"], 0.85), (1, c["uno"], 0.85)))


def _onde(c):
    """Acqua: onde trasparenti una sull'altra, con la luce sul filo."""
    d = ""
    for k, (alto, passo, tinta) in enumerate(((90, 960, "uno"), (150, 1280, "due"), (220, 768, "uno"), (280, 1920, "due"))):
        q = f"M{-passo * k / 3 - passo:.0f} {alto}"
        q += "".join(f"q{passo / 4:.0f} {-46 + 7 * k} {passo / 2:.0f} 0t{passo / 2:.0f} 0" for _n in range(int(LARGO / passo) + 3))
        d += f'<path d="{q}" fill="none" stroke="#ffffff" stroke-opacity="0.45" stroke-width="2"/><path d="{q}V460H{-2 * passo}Z" fill="url(#{tinta})"/>'
    return _svg(LARGO, 460, d, "left bottom", "no-repeat", _lineare("uno", (0, c["uno"], 0.32), (1, c["uno"], 0.10)) + _lineare("due", (0, c["due"], 0.30), (1, c["due"], 0.12)))


def _spazzolato(_c):
    """Alluminio spazzolato."""
    caso = random.Random(11)
    d = ""
    for _n in range(420):
        x, y, lunga = caso.randrange(0, 900), caso.randrange(0, 200) + 0.5, caso.randrange(120, 420)
        tinta, a = caso.choice(("#ffffff", "#000000")), 0.03 + caso.random() * 0.07
        d += _linea(x, y, x + lunga, y, tinta, a) + (_linea(x - 900, y, x + lunga - 900, y, tinta, a) if x + lunga > 900 else "")      # chi esce rientra: niente giunta
    return _svg(900, 200, d)


def _pavimento(c, alto, orizzonte):
    """Una griglia che corre verso l'orizzonte."""
    meta, d = LARGO / 2, ""
    for k in range(-60, 61):
        d += _linea(meta + k * 34, orizzonte, meta + k * 260, alto, c["uno"], 0.42)
    y, passo = float(orizzonte), 3.0
    while y < alto:
        d += _linea(0, y, LARGO, y, c["uno"], 0.42)
        y, passo = y + passo, passo * 1.32
    return d + f'<rect x="0" y="{orizzonte - 34}" width="{LARGO}" height="68" fill="url(#l)"/>' + _linea(0, orizzonte, LARGO, orizzonte, c["due"], 0.9, 1.6)


def _griglia(c):
    return _svg(LARGO, 300, _pavimento(c, 300, 60), "center bottom", "no-repeat", _lineare("l", (0, c["due"], 0), (0.5, c["due"], 0.35), (1, c["due"], 0)))


def _tramonto(c):
    """Il sole a strisce sopra la griglia, da copertina anni Ottanta."""
    m, s = LARGO / 2, ""
    for k in range(18):                          # fette sempre più sottili
        y, alta = 40 + k * 15, 15 if k < 7 else max(2.0, 15 - (k - 6) * 1.15)
        lati = [(math.sqrt(max(0, 180 ** 2 - (q - 220) ** 2)), q) for q in (y + alta * j / 5 for j in range(6))]
        s += f'<path d="M{"L".join(f"{m - w:.1f} {q:.1f}" for w, q in lati)}L{"L".join(f"{m + w:.1f} {q:.1f}" for w, q in reversed(lati))}Z" fill="url(#s)"/>'
    g = (f'<linearGradient id="s" gradientUnits="userSpaceOnUse" x1="0" y1="40" x2="0" y2="400"><stop offset="0" stop-color="{c["avviso"]}" stop-opacity="0.75"/>'
         f'<stop offset="1" stop-color="{c["due"]}" stop-opacity="0.75"/></linearGradient>')
    return _svg(LARGO, 520, f"{s}{_pavimento(c, 520, 300)}", "center bottom", "no-repeat", g + _lineare("l", (0, c["due"], 0), (0.5, c["due"], 0.4), (1, c["due"], 0)))


def _esagoni(c):
    r, w, h = 22, 22 * math.sqrt(3), 66
    d = ""
    for x, y in ((0, 0), (w, 0), (w / 2, 33), (0, 66), (w, 66)):
        p = " ".join(f"{x + (r - 2) * math.sin(math.radians(60 * k)):.1f},{y + (r - 2) * math.cos(math.radians(60 * k)):.1f}" for k in range(6))
        d += f'<polygon points="{p}" fill="{c["uno"]}" fill-opacity="0.05" stroke="{c["uno"]}" stroke-opacity="0.18"/>'
    return _svg(f"{w:.2f}", h, d)


def _scansione(c):
    """Le righe di un tubo catodico."""
    return _svg(8, 3, f'<rect y="0" width="8" height="1" fill="{c["uno"]}" fill-opacity="0.09"/><rect y="2" width="8" height="1" fill="#000000" fill-opacity="0.35"/>')


def _pioggia(c):
    """Segni che scendono in colonna, sempre più chiari verso la punta."""
    caso, d = random.Random(21), ""
    for x in range(10, 640, 20):
        testa, lunga = caso.randrange(0, 640), caso.randrange(9, 24)
        for k in range(lunga):
            y = (testa - k * 18) % 640
            a = 0.62 * (1 - k / lunga) ** 1.4 if k else 0.85
            punti = [(x + caso.randrange(0, 3) * 4.5, y + caso.randrange(0, 4) * 4) for _n in range(5)]
            tratto = "".join(f"{'L' if n else 'M'}{px:.1f} {py:.0f}" for n, (px, py) in enumerate(punti))
            d += f'<path d="{tratto}" fill="none" stroke="{c["due"] if not k else c["uno"]}" stroke-opacity="{a * 0.6:.2f}" stroke-width="1.5"/>'
    return _svg(640, 640, d)


def _stelle(c):
    caso, d = random.Random(5), ""
    for _n in range(420):
        x, y, r = caso.randrange(1200), caso.randrange(900), 0.7 + caso.random() ** 4 * 2.0
        d += f'<circle cx="{x}" cy="{y}" r="{r:.1f}" fill="{caso.choice(("#ffffff", "#ffffff", c["uno"], c["due"]))}" fill-opacity="{0.35 + caso.random() * 0.6:.2f}"/>'
    return _svg(1200, 900, d)


def _raggi(c):
    """Fasci di luce morbidi che scendono dall'alto."""
    d = '<ellipse cx="1920" cy="0" rx="1300" ry="420" fill="url(#g)"/>'
    for k, (x, largo) in enumerate(((-1250, 420), (-760, 260), (-420, 480), (120, 220), (430, 520), (1000, 300), (1380, 460))):
        d += f'<path d="M{1860 + x * 0.12:.0f} -40H{1960 + x * 0.12:.0f}L{1920 + x + largo} 1000H{1920 + x}Z" fill="url(#{"ab"[k % 2]})"/>'
    return _svg(LARGO, 1000, d, "center top", "no-repeat", _tondo("g", (0, "#ffffff", 0.45), (1, "#ffffff", 0)) + _lineare("a", (0, "#ffffff", 0.32), (1, c["uno"], 0))
                + _lineare("b", (0, c["uno"], 0.34), (1, c["due"], 0)))


def _veli(c):
    """Nastri di luce lunghi e sottili, che si sovrappongono."""
    d = ""
    for k in range(7):
        y, s = 260 + k * 62, 44 + k * 13
        d += (f'<path d="M0 {y + 260 - k * 18}C520 {y + 330 - k * 40} 980 {y - 210 + k * 34} 1900 {y - 190 + k * 8}V{y - 190 + k * 8 + s}'
              f'C1020 {y - 130 + k * 40} 560 {y + 380 - k * 30} 0 {y + 275 - k * 18}Z" fill="url(#{"ab"[k % 2]})"/>')
    return _svg(1900, 900, d, "right bottom", "no-repeat", _lineare("a", (0, c["uno"], 0), (0.55, c["uno"], 0.30), (1, "#ffffff", 0.24), giu=False)
                + _lineare("b", (0, c["due"], 0), (0.6, c["due"], 0.32), (1, c["due"], 0.10), giu=False))


def _spettro(c):
    """Le barre dell'analizzatore di un lettore musicale."""
    caso, d, onda = random.Random(9), "", 0.0
    for n in range(80):
        onda = 0.6 * onda + 0.4 * caso.random()
        alte = int(3 + 25 * onda * (0.6 + 0.4 * abs(math.sin(n / 6))))
        for k in range(alte):
            tinta = c["pericolo"] if k > 20 else c["due"] if k > 12 else c["uno"]
            d += f'<rect x="{n * 12 + 1}" y="{150 - k * 5}" width="10" height="3" fill="{tinta}" fill-opacity="0.5"/>'
        d += f'<rect x="{n * 12 + 1}" y="{max(1, 150 - alte * 5 - 8)}" width="10" height="2" fill="#ffffff" fill-opacity="0.5"/>'
    return _svg(960, 156, d, "left bottom", "repeat-x")


def _alette(_c):
    """Scanalature orizzontali nel metallo."""
    return _svg(8, 6, '<rect y="0" width="8" height="1" fill="#ffffff" fill-opacity="0.10"/><rect y="3" width="8" height="2" fill="#000000" fill-opacity="0.22"/>')


def _circuiti(c):
    caso, d = random.Random(14), ""
    for _n in range(26):
        x, y, verso = caso.randrange(0, 24) * 20, caso.randrange(0, 24) * 20, caso.choice((-1, 1))
        a, b, e = caso.randrange(2, 7) * 20, caso.randrange(1, 4) * 20, caso.randrange(1, 6) * 20
        d += (f'<path d="M{x} {y}h{a}l{b} {b * verso}h{e}" fill="none" stroke="{c["uno"]}" stroke-opacity="0.26" stroke-width="1.6"/>'
              f'<rect x="{x - 3}" y="{y - 3}" width="6" height="6" fill="{c["due"]}" fill-opacity="0.42"/>'
              f'<rect x="{x + a + b + e - 3}" y="{y + b * verso - 3}" width="6" height="6" fill="none" stroke="{c["uno"]}" stroke-opacity="0.45"/>')
    return _svg(560, 520, d)


def _mappa(c):
    """Le curve di livello di un terreno visto da un ologramma."""
    d = ""
    for cx, cy, quante, fase in ((860, 430, 15, 0.4), (300, 620, 8, 2.1)):
        for k in range(1, quante):
            p = []
            for g in range(0, 360, 6):
                t = math.radians(g)
                r = k * 34 * (1 + 0.20 * math.sin(3 * t + fase + k * 0.10) + 0.11 * math.sin(5 * t - k * 0.16))
                p.append(f"{cx + r * 1.25 * math.cos(t):.0f},{cy + r * 0.8 * math.sin(t):.0f}")
            d += f'<polygon points="{" ".join(p)}" fill="none" stroke="{c["due"] if k % 5 == 0 else c["uno"]}" stroke-opacity="{0.5 if k % 5 == 0 else 0.22}"/>'
    return _svg(1300, 800, d, "right bottom", "no-repeat")


def _mirino(c):
    """Quadrante da visore: archi, tacche e croce nell'angolo."""
    x = y = 620
    d = ""
    for r, da, a, s, tinta in ((560, 190, 262, 2, "uno"), (520, 200, 230, 10, "due"), (520, 236, 280, 3, "uno"), (430, 175, 285, 1, "uno"), (380, 210, 250, 16, "uno"), (300, 180, 270, 2, "due")):
        (x1, y1), (x2, y2) = ((x + r * math.cos(math.radians(g)), y + r * math.sin(math.radians(g))) for g in (da, a))
        d += f'<path d="M{x1:.1f} {y1:.1f}A{r} {r} 0 0 1 {x2:.1f} {y2:.1f}" fill="none" stroke="{c[tinta]}" stroke-opacity="0.32" stroke-width="{s}"/>'
    for g in range(180, 272, 3):
        t, lungo = math.radians(g), 22 if g % 15 == 0 else 10
        d += _linea(x + 470 * math.cos(t), y + 470 * math.sin(t), x + (470 - lungo) * math.cos(t), y + (470 - lungo) * math.sin(t), c["uno"], 0.5)
    return _svg(x, y, d + _linea(60, y - 90, x, y - 90, c["uno"], 0.25) + _linea(x - 90, 60, x - 90, y, c["uno"], 0.25), "right bottom", "no-repeat")


def _triangoli(c):
    """Una rete di triangoli, piena verso l'angolo."""
    caso, d, passo = random.Random(17), "", 100
    p = {(i, j): (i * passo + caso.randrange(-32, 32), j * passo + caso.randrange(-32, 32)) for i in range(15) for j in range(10)}
    for i in range(14):
        for j in range(9):
            for tre in (((i, j), (i + 1, j), (i, j + 1)), ((i + 1, j), (i + 1, j + 1), (i, j + 1))):
                forza = max(0.0, (i + j) / 21 - 0.25)
                d += (f'<polygon points="{" ".join(f"{p[q][0]},{p[q][1]}" for q in tre)}" fill="{caso.choice((c["uno"], c["due"]))}" '
                      f'fill-opacity="{forza * caso.random() * 0.34:.3f}" stroke="{c["uno"]}" stroke-opacity="{forza * 0.32:.3f}"/>')
    return _svg(1400, 900, d, "right bottom", "no-repeat")


def _carbonio(_c):
    return _svg(8, 8, '<rect width="4" height="4" fill="#ffffff" fill-opacity="0.045"/><rect x="4" y="4" width="4" height="4" fill="#ffffff" fill-opacity="0.045"/>'
                      '<rect x="4" width="4" height="4" fill="#000000" fill-opacity="0.22"/><rect y="4" width="4" height="4" fill="#000000" fill-opacity="0.22"/>')


def _cantiere(c):
    """Strisce oblique di pericolo lungo il fondo."""
    return _svg(40, 10, f'<path d="M0 10L10 0H30L20 10Z" fill="{c["uno"]}" fill-opacity="0.85"/>', "left bottom", "repeat-x")


def _progetto(c):
    """Carta millimetrata da disegno tecnico."""
    d = "".join(_linea(k, 0, k, 120, c["uno"], 0.10) + _linea(0, k, 120, k, c["uno"], 0.10) for k in range(24, 120, 24))
    return _svg(120, 120, d + _linea(0.5, 0, 0.5, 120, c["uno"], 0.26) + _linea(0, 0.5, 120, 0.5, c["uno"], 0.26))


def _fette(c):
    """Bande piatte e larghe, coi bordi netti: la grafica dei lettori multimediali."""
    d = ""
    for k, (y, alto, tinta) in enumerate(((330, 150, "uno"), (420, 110, "due"), (500, 170, "uno"), (600, 90, "due"))):
        q = f"C1100 {y + 110 - k * 20} 2300 {y - 210 + k * 30} {LARGO} {y - 60}"
        d += f'<path d="M0 {y}{q}V{y - 60 + alto}C2300 {y - 210 + k * 30 + alto} 1100 {y + 110 - k * 20 + alto} 0 {y + alto}Z" fill="url(#{tinta})"/><path d="M0 {y}{q}" fill="none" stroke="#ffffff" stroke-opacity="0.28"/>'
    return _svg(LARGO, 720, d, "center bottom", "no-repeat", _lineare("uno", (0, c["uno"], 0.42), (1, c["uno"], 0.06)) + _lineare("due", (0, c["due"], 0.38), (1, c["due"], 0.05)))


DISEGNI = {"cellule": _cellule, "bolle": _bolle, "aurora": _aurora, "righe": _righe, "olografico": _olografico, "nuvole": _nuvole, "colline": _colline, "onde": _onde,
           "spazzolato": _spazzolato, "griglia": _griglia, "tramonto": _tramonto, "esagoni": _esagoni, "scansione": _scansione, "pioggia": _pioggia, "stelle": _stelle,
           "raggi": _raggi, "veli": _veli, "spettro": _spettro, "alette": _alette, "circuiti": _circuiti, "mappa": _mappa, "mirino": _mirino, "triangoli": _triangoli,
           "carbonio": _carbonio, "cantiere": _cantiere, "progetto": _progetto, "fette": _fette}


def disegna(nome, colori, forza=100):
    """(svg, dove, come si ripete). forza: 0-100, quanto si vede."""
    svg, dove, ripeti = DISEGNI[nome](colori)
    if forza < 100:
        svg = svg.replace("</defs>", f'</defs><g opacity="{forza / 100:.2f}">', 1) if "</defs>" in svg else svg.replace(">", f'><g opacity="{forza / 100:.2f}">', 1)
        svg = svg[:-len("</svg>")] + "</g></svg>"
    return svg, dove, ripeti
