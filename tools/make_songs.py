"""Rendert song.mp3 (instrumental), song2.mp3 (Bier-Polka) und auld.mp3 (Easter Egg).
Braucht: espeak-ng, ffmpeg, pip install numpy scipy pyworld"""
import subprocess, tempfile, os, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np, pyworld as pw
from scipy.io import wavfile
from scipy.signal import butter, sosfilt, resample_poly
SR = 22050
rng = np.random.default_rng(2027)
hz = lambda m: 440 * 2 ** ((m - 69) / 12)

def speak(text, voice="de", speed=130):
    f = tempfile.mktemp(".wav")
    subprocess.run(["espeak-ng", "-v", voice, "-s", str(speed), "-w", f, text], check=True)
    sr, x = wavfile.read(f); os.unlink(f)
    x = x.astype(float) / 32768
    if sr != SR: x = resample_poly(x, SR, sr)
    on = np.where(np.abs(x) > .01)[0]
    return x[on[0]:on[-1]]

def sing(word, notes, spb, voice="de"):
    """notes: [(midi, achtel)] - Wort wird auf Gesamtlaenge gedehnt, F0 stur auf Noten gesetzt"""
    x = speak(word, voice)
    f0, t = pw.harvest(x, SR); sp = pw.cheaptrick(x, f0, t, SR); ap = pw.d4c(x, f0, t, SR)
    total = sum(n[1] for n in notes) * spb / 2
    n = max(8, int(total * .96 / .005))
    idx = np.linspace(0, len(f0) - 1, n).round().astype(int)
    tgt = np.concatenate([np.full(int(np.ceil(d / sum(q[1] for q in notes) * n)) + 1, hz(m)) for m, d in notes])[:n]
    vib = 1 + .012 * np.sin(2 * np.pi * 6.5 * np.arange(n) * .005) * np.linspace(0, 1, n)
    f = np.where(f0[idx] > 0, tgt * vib, 0)
    y = pw.synthesize(f, sp[idx].copy(order="C"), ap[idx].copy(order="C"), SR)
    y /= np.abs(y).max() + 1e-9
    k = 150; y[:k] *= np.linspace(0, 1, k); y[-k:] *= np.linspace(1, 0, k)
    return y

class Mix:
    def __init__(s, sec): s.b = np.zeros(int(sec * SR))
    def add(s, x, at, g=1.):
        i = int(at * SR)
        if i >= len(s.b): return
        x = x[:len(s.b) - i]; s.b[i:i + len(x)] += x * g

def env(n, a=.005, r=.05):
    e = np.ones(n); A = min(n // 2, int(a * SR) + 1); R = min(n // 2, int(r * SR) + 1)
    e[:A] = np.linspace(0, 1, A); e[-R:] *= np.linspace(1, 0, R); return e
def saw(m, d, det=(0,)):
    t = np.arange(int(d * SR)) / SR
    return sum(2 * ((t * hz(m + q) + rng.random()) % 1) - 1 for q in det) / len(det) * env(len(t))
def lp(x, f): return sosfilt(butter(2, f, "low", fs=SR, output="sos"), x)
def hp(x, f): return sosfilt(butter(2, f, "high", fs=SR, output="sos"), x)
def kick():
    t = np.arange(int(.28 * SR)) / SR
    return np.sin(2 * np.pi * (48 * t + 9 * (1 - np.exp(-t * 28)))) * np.exp(-t * 11)
def clap():
    t = np.arange(int(.2 * SR)) / SR
    return hp(rng.normal(size=len(t)), 900) * np.exp(-t * 24) * .5
def hat(): 
    t = np.arange(int(.05 * SR)) / SR
    return hp(rng.normal(size=len(t)), 7000) * np.exp(-t * 80) * .5
def airhorn(d=.5):
    return np.tanh(3 * sum(saw(m, d) for m in (70, 70.2, 74, 77))) * .5

def vocals(mix, lines, spb, tr=0, voice="de", layers=((0, 0, 1.),), g=.5):
    jobs = []
    for start, words in lines:
        at = start
        for w, notes in words:
            if w:
                for det, late, lg in layers:
                    jobs.append((w, [(m + tr + det, d) for m, d in notes], at * spb / 2 + late, lg))
            at += sum(q[1] for q in notes)
    with ThreadPoolExecutor(os.cpu_count()) as ex:
        for (w, n, at, lg), y in zip(jobs, ex.map(lambda j: sing(j[0], j[1], spb, voice), jobs)):
            mix.add(y, at, g * lg)

def flute(m, d):
    """billige Blockfloete, leicht verstimmt, rutscht in den Ton"""
    n = int(d * SR); t = np.arange(n) / SR
    m = m + rng.normal(0, .16)
    f = hz(m) * (1 - .05 * np.exp(-t * 35)) * (1 + .007 * np.sin(2 * np.pi * 5.5 * t) * np.minimum(1, t * 4))
    ph = 2 * np.pi * np.cumsum(f) / SR
    y = np.sin(ph) + .28 * np.sin(2 * ph) + .16 * np.sin(3 * ph) + hp(rng.normal(size=n), 3000) * .03
    return y * env(n, .015, .04)

def lead(mix, lines, spb, tr=0, g=.4):
    for start, words in lines:
        at = start
        for w, notes in words:
            for m, d in notes:
                if w: mix.add(flute(m + tr, d * spb / 2 * .92), at * spb / 2, g)
                at += d

def write(mix, name, tail=.0):
    x = mix.b; d = int(.21 * SR); wet = x.copy()
    for k in range(1, 4): wet[d * k:] += x[:-d * k] * .16 / k
    x = np.tanh(wet / np.percentile(np.abs(wet), 99.7) * 1.1) * .85
    f = tempfile.mktemp(".wav"); wavfile.write(f, SR, (x * 32000).astype(np.int16))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", f, "-b:a", "64k", "-ac", "1", name], check=True); os.unlink(f)
    print(name, round(len(x) / SR, 1), "s", os.path.getsize(name) // 1024, "KB")

def slop():
    spb = 60 / 126; bar = 4 * spb; N = 34
    mx = Mix(N * bar)
    R = lambda n: ("", [(0, n)])
    verse = [
      (0,  [("Die", [(65,1)]), ("Uhr", [(69,2)]), ("schlägt", [(69,1)]), ("zwölf,", [(67,3)]), R(1), ("mein", [(65,1)]), ("Herz", [(67,2)]), ("schlägt", [(69,1)]), ("dreizehn", [(72,2),(70,2)])]),
      (16, [("Konfetti", [(70,1),(70,2),(69,1)]), ("fällt,", [(67,3)]), R(1), ("wir", [(65,1)]), ("werden", [(67,1),(67,1)]), ("sehen", [(69,2),(65,3)])]),
      (32, [("Sieben", [(65,1),(69,1)]), ("Finger", [(69,1),(69,1)]), ("halten", [(70,1),(69,1)]), ("Sekt", [(67,2)]), R(1), ("alles", [(65,1),(67,1)]), ("ist", [(69,1)]), ("so", [(70,1)]), ("perfekt", [(72,1),(72,2)])]),
      (48, [("Es", [(70,1)]), ("ist", [(70,1)]), ("nicht", [(70,1)]), ("nur", [(69,1)]), ("ein", [(67,1)]), ("Jahr", [(65,3)]), ("es", [(67,1)]), ("ist", [(69,1)]), ("ein", [(70,1)]), ("Jahr", [(72,5)])]),
    ]
    chorus = [
      (0,  [("Neues", [(72,1),(72,1)]), ("Jahr!", [(77,3)]), R(1), ("Neues", [(76,1),(74,1)]), ("Ich!", [(72,3)]), R(1), ("hey!", [(77,2)])]),
      (16, [("Feuerwerk", [(70,1),(72,1),(74,2)]), ("im", [(72,1)]), ("Neonlicht", [(70,1),(69,1),(67,4)])]),
      (32, [("Wir", [(72,1)]), ("sind", [(72,1)]), ("mehr", [(77,2)]), ("als", [(76,1)]), ("nur", [(74,1)]), ("ein", [(72,1)]), ("Traum", [(74,4)]), R(1)]),
      (48, [("tanzen", [(70,1),(70,1)]), ("durch", [(72,1)]), ("den", [(72,1)]), ("Zeit", [(74,2)]), ("und", [(72,1)]), ("Raum", [(77,6)])]),
    ]
    sh = lambda L, b: [(s + b * 8, w) for s, w in L]
    lead(mx, sh(verse, 2), spb, 12)
    lead(mx, sh(chorus, 10), spb, 0)
    lead(mx, sh(chorus, 22), spb, 2)      # die obligatorische Rueckung
    lead(mx, sh([(0, [("x", [(77,3),(76,1),(74,2),(72,2),(70,3),(69,1),(67,4)])]), (16, [("x", [(69,2),(70,2),(72,4),(74,2),(76,2),(77,2)])])], 18), spb, 0)
    prog = [53, 48, 50, 46]                              # I V vi IV, was sonst
    qual = {53: (0,4,7), 48: (0,4,7), 50: (0,3,7), 46: (0,4,7)}
    K, C, H = kick(), clap(), hat()
    for b in range(N):
        tr = 2 if 22 <= b else 0
        r = prog[b % 4] + tr; q = qual[r - tr]; big = 10 <= b < 18 or 22 <= b < 30
        calm = 18 <= b < 21
        pad = sum(lp(saw(r + 12 + i, bar, (-.12, 0, .13)), 2600 if big else 1100) for i in q)
        duck = np.tile(np.linspace(.25, 1, int(spb * SR)) ** .7, 5)[:len(pad)]
        mx.add(pad * (1 if calm else duck), b * bar, .16 if big else .1)
        for k in range(4):
            at = (b * 4 + k) * spb
            if not calm:
                if b != 21: mx.add(K, at, .8)
                mx.add(H, at + spb / 2, .5)
                if k % 2 and b != 21: mx.add(C, at, .45)
                mx.add(lp(saw(r - 12, spb * .45), 500), at + spb / 2, .5)
            if big or b < 2 or b >= 30:
                for e in range(2):
                    m = r + 24 + [q[0], q[2], q[1], 12, q[2], q[1], 12, q[0]][k * 2 + e]
                    mx.add(lp(saw(m, spb * .4, (-.08, .09)), 4200), at + e * spb / 2, .14)
        if b == 21:
            for k in range(16): mx.add(C, b * bar + k * bar / 16, .15 + k * .03)
    for b in (10, 22):
        for o in (0, .16, .32): mx.add(airhorn(.13 if o < .3 else .6), b * bar + o, .2)
    write(mx, "song.mp3")

def polka():
    """zweiter Song: kurze Bier-Polka, Tuba + Quetschkommode + Floete"""
    spb = 60 / 152; mx = Mix(24 * 2 * spb)
    A = [(67,1),(67,1),(72,2),(76,1),(74,1),(72,2), (74,1),(74,1),(71,2),(67,4), (67,1),(69,1),(71,2),(74,1),(77,1),(74,2), (76,1),(74,1),(72,2),(72,4)]
    B = [(79,2),(76,1),(76,1),(79,2),(76,2), (77,2),(74,1),(74,1),(77,4), (74,1),(76,1),(77,1),(74,1),(71,2),(67,2), (72,2),(76,1),(79,1),(84,4)]
    lead(mx, [(0, [("x", A)]), (32, [("x", B)]), (64, [("x", [(m + 2, d) for m, d in B])])], spb, 0, .42)
    ch = [48,48,43,43,43,43,48,48, 48,48,41,41,43,43,48,48]
    ch += [c + 2 for c in ch[8:]]
    K, C = kick(), clap()
    for b, r in enumerate(ch):
        at = b * 2 * spb
        for k in range(2):
            mx.add(lp(saw(r - 12 + (7 if k else 0) + 12 * (r < 43 and k == 0), spb * .5), 420), at + k * spb, .8)
            for i in (12, 16, 19): mx.add(lp(saw(r + i, spb * .3, (-.15, .16)), 2600), at + (k + .5) * spb, .2)
            mx.add(K, at + k * spb, .5); mx.add(C, at + (k + .5) * spb, .3)
    mx.add(airhorn(.5), 47 * spb, .2)
    write(mx, "song2.mp3")

def auld():
    spb = 60 / 104; pick = 2
    L = [
      (0,  [("Should", [(60,2)]), ("auld", [(65,3)]), ("acquaintance", [(65,1),(65,2),(69,2)]), ("be", [(67,3)]), ("forgot", [(65,1),(67,2)]) ]),
      (16, [("and", [(69,2)]), ("never", [(65,3),(65,1)]), ("brought", [(69,2)]), ("to", [(72,2)]), ("mind", [(74,6)])]),
      (32, [("should", [(74,2)]), ("auld", [(72,3)]), ("acquaintance", [(69,1),(69,2),(65,2)]), ("be", [(67,3)]), ("forgot", [(65,1),(67,2)])]),
      (48, [("and", [(69,2)]), ("auld", [(65,3),(62,1)]), ("lang", [(62,2),(60,2)]), ("syne", [(65,6)])]),
      (64, [("For", [(74,2)]), ("auld", [(72,3),(69,1)]), ("lang", [(69,2),(65,2)]), ("syne", [(67,3)]), ("my", [(65,1)]), ("dear", [(67,2)])]),
      (80, [("for", [(74,2)]), ("auld", [(72,3),(69,1)]), ("lang", [(69,2),(72,2)]), ("syne", [(74,6)])]),
      (96, [("we'll", [(74,2)]), ("take", [(72,3)]), ("a", [(69,1)]), ("cup", [(69,2)]), ("of", [(65,2)]), ("kindness", [(67,3),(65,1)]), ("yet", [(67,2)])]),
      (112,[("for", [(69,2)]), ("auld", [(65,3),(62,1)]), ("lang", [(62,2),(60,2)]), ("syne", [(65,8)])]),
    ]
    mx = Mix(pick * spb / 2 + 17 * 4 * spb)
    vocals(mx, L, spb, 0, "de", ((0, 0, 1.), (-12.15, .05, .7), (.22, .09, .5), (-4.9, .03, .22)), .45)
    ch = [53,48,53,46, 53,48,46,53, 53,48,53,46, 53,48,46,53]
    for i, r in enumerate(ch + [53]):
        at = (pick / 2 + i * 4) * spb
        for m in (r, r + 7, r + 12, r + 16): mx.add(lp(saw(m, 3.9 * spb, (-.07, .08)), 900), at, .16)
        for k in range(4):
            mx.add(kick(), at + k * spb, .45)
            if k % 2: mx.add(clap(), at + k * spb, .3)
            t = np.arange(int(.9 * SR)) / SR
            mx.add(np.sin(2*np.pi*hz(r + 24 + (0,4,7,12)[k])*t) * np.exp(-t*5), at + k * spb, .16)
    write(mx, "auld.mp3")

MAJ, MIN, MAJ7, MIN7, DOM = (0,4,7), (0,3,7), (0,4,7,11), (0,3,7,10), (0,4,7,10)

def notes_len(*parts): return [sum(d for _, d in p) for p in parts]

def tune(mix, bar0, parts, spb, tr=0, g=.4):
    """parts: Notenlisten zu je 4 Takten (32 Achtel), hintereinander ab Takt bar0"""
    assert set(notes_len(*parts)) == {32}, notes_len(*parts)
    lead(mix, [((bar0 + 4 * i) * 8, [("x", p)]) for i, p in enumerate(parts)], spb, tr, g)

def schlager():
    spb = 60 / 130; mx = Mix(20 * 4 * spb); K, C, H = kick(), clap(), hat()
    A = [(69,3),(71,1),(72,2),(76,2), (77,3),(76,1),(72,4), (76,3),(74,1),(72,2),(67,2), (74,6),(71,2)]
    B = [(69,3),(71,1),(72,2),(76,2), (81,4),(77,4), (79,3),(77,1),(76,2),(72,2), (74,2),(71,2),(67,4)]
    tune(mx, 2, [A, B], spb); tune(mx, 10, [A, B], spb, 2)
    for b in range(20):
        tr = 2 if b >= 10 else 0
        r, q = [(45,MIN),(41,MAJ),(48,MAJ),(43,MAJ)][(b - 2) % 4]; r += tr
        if b == 19: r, q = 47, MIN
        for i in q: mx.add(lp(saw(r + 12 + i, 3.9 * spb, (-.12, .13)), 1500), b * 4 * spb, .13)
        for k in range(4):
            at = (b * 4 + k) * spb
            mx.add(K, at, .75); mx.add(H, at + spb / 2, .5)
            if k % 2: mx.add(C, at, .45)
            for e in range(2): mx.add(lp(saw(r - 12 + 12 * e, spb * .4), 600), at + e * spb / 2, .45)
            mx.add(lp(saw(r + 24 + (0, 7, 12, 7)[k], spb * .2), 5000), at + spb / 2, .13)
    write(mx, "song3.mp3")

def techno():
    """Beethoven, Ode an die Freude (gemeinfrei), im Keller"""
    spb = 60 / 150; mx = Mix(20 * 4 * spb); K, C, H = kick(), clap(), hat()
    head = [(76,2),(76,2),(77,2),(79,2), (79,2),(77,2),(76,2),(74,2), (72,2),(72,2),(74,2),(76,2)]
    A, A2 = head + [(76,3),(74,1),(74,4)], head + [(74,3),(72,1),(72,4)]
    B = [(74,2),(74,2),(76,2),(72,2), (74,2),(76,1),(77,1),(76,2),(72,2), (74,2),(76,1),(77,1),(76,2),(74,2), (72,2),(74,2),(67,4)]
    tune(mx, 4, [A, A2, B, A2], spb, 0, .45)
    ch = [36]*4 + [36,43,36,43, 36,43,36,36, 43,43,43,43, 36,43,36,36]
    for b, r in enumerate(ch):
        for k in range(4):
            at = (b * 4 + k) * spb
            mx.add(np.tanh(kick() * 3), at, .75); mx.add(H, at + spb / 2, .7)
            if k % 2 and b > 1: mx.add(C, at, .35)
            for e in range(1, 4):
                mx.add(np.tanh(2 * lp(saw(r + (12 if e == 2 else 0), spb * .22), 500 + 220 * (b % 8))), at + e * spb / 4, .28)
        if b == 3:
            for k in range(16): mx.add(C, (b * 4 + k / 4) * spb, .1 + k * .03)
    for o in (0, .16, .32): mx.add(airhorn(.13 if o < .3 else .6), 16 * spb + o, .2)
    write(mx, "song4.mp3")

def jingle():
    """Jingle Bells (Pierpont, 1857, gemeinfrei) als Reggae"""
    spb = 60 / 118; mx = Mix(17 * 4 * spb); K, C, H = kick(), clap(), hat()
    a = [(76,2),(76,2),(76,4), (76,2),(76,2),(76,4), (76,2),(79,2),(72,3),(74,1), (76,8)]
    f = [(77,2),(77,2),(77,3),(77,1), (77,2),(76,2),(76,2),(76,1),(76,1)]
    tune(mx, 0, [a, f + [(76,2),(74,2),(74,2),(76,2), (74,4),(79,4)], a, f + [(79,2),(79,2),(77,2),(74,2), (72,8)]], spb)
    ch = [48,48,48,48,41,48,50,43, 48,48,48,48,41,48,43,48, 48]
    for b, r in enumerate(ch):
        for k in range(4):
            at = (b * 4 + k) * spb
            for i in MAJ: mx.add(lp(saw(r + 12 + i, spb * .22, (-.1, .1)), 2800), at + spb / 2, .22)
            mx.add(lp(saw(r - 12 + (0, 7, 12, 7)[k], spb * .8), 380), at, .6)
            if k == 2: mx.add(K, at, .8); mx.add(C, at, .35)
            for e in range(2): mx.add(H, at + e * spb / 2, .7)
            t = np.arange(int(.3 * SR)) / SR
            mx.add(sum(np.sin(2 * np.pi * q * t) for q in (3100, 4270, 5330)) * np.exp(-t * 18), at, .05)
    write(mx, "song5.mp3")

def fahrstuhl():
    spb = 60 / 112; mx = Mix(13 * 4 * spb); H = hat()
    A = [(76,3),(74,1),(71,4), (72,3),(71,1),(67,4), (69,2),(72,1),(77,3),(76,2), (74,3),(71,5)]
    B = [(79,3),(76,1),(71,4), (76,3),(72,1),(69,4), (77,1),(76,1),(74,1),(72,3),(69,2), (71,3),(74,5)]
    tune(mx, 0, [A, B, A], spb, 0, .34)
    for b in range(13):
        r, q = [(48,MAJ7),(45,MIN7),(50,MIN7),(43,DOM)][b % 4]
        t = np.arange(int(spb * 1.2 * SR)) / SR
        ep = sum(np.sin(2*np.pi*hz(r+12+i)*t + .8*np.sin(4*np.pi*hz(r+12+i)*t)*np.exp(-t*6)) for i in q) * np.exp(-t * 3.5)
        for e in (0, 3, 6): mx.add(ep, (b * 4 + e / 2) * spb, .1)
        for k, i in ((0, 0), (1.5, 7), (2, 7), (3.5, 0)):
            mx.add(np.sin(2*np.pi*hz(r-12+i)*t) * np.exp(-t * 4), (b * 4 + k) * spb, .5)
        for e in range(8): mx.add(H, (b * 4 + e / 2) * spb, .3 if e % 2 else .5)
        for k in (0, 1.5, 3): mx.add(clap()[:900], (b * 4 + k) * spb, .3)
    write(mx, "song6.mp3")

def elise():
    """Fuer Elise (Beethoven, gemeinfrei) am Autoscooter: 3 Sechzehntel pro Schlag"""
    beat = 60 / 142; u = beat / 3; mx = Mix(74 * beat); K, C, H = kick(), clap(), hat()
    h = [(76,1),(75,1),(76,1),(71,1),(74,1),(72,1), (69,3),(60,1),(64,1),(69,1)]
    A = h + [(71,3),(64,1),(68,1),(71,1), (72,3),(64,1),(76,1),(75,1)] + h + [(71,3),(64,1),(72,1),(71,1), (69,4),(76,1),(75,1)]
    assert notes_len(A) == [48]
    for i, tr in enumerate((0, 0, 3, 3)):
        at = 8 * 3 + i * 48
        lead(mx, [(at, [("x", A)])], u * 2, tr, .42)
        if i % 2: lead(mx, [(at, [("x", A)])], u * 2, tr + 12, .13)
    lead(mx, [(22, [("x", [(76,1),(75,1)])])], u * 2, 0, .42)
    ch = [(45,MIN)]*4 + [c for t in (0,0,3,3) for c in [(45+t,MIN),(45+t,MIN),(40+t,MAJ),(45+t,MIN),(45+t,MIN),(45+t,MIN),(40+t,MAJ),(45+t,MIN)]] + [(48,MIN)]
    for b, (r, q) in enumerate(ch):
        for k in range(2):
            at = (b * 2 + k) * beat
            mx.add(np.tanh(K * 2), at, .75)
            if k: mx.add(C, at, .45)
            mx.add(H, at + 2 * u, .6)
            for e in (1, 2): mx.add(np.tanh(2 * lp(saw(r - 12 + 12 * (e == 2), u * .9), 900)), at + e * u, .3)
            for i in q: mx.add(lp(saw(r + 24 + i, u * .8, (-.1, .1)), 4000), at + 2 * u, .09)
    for o in (0, .16, .32): mx.add(airhorn(.13 if o < .3 else .6), 40 * beat + o, .18)
    write(mx, "song7.mp3")

def donau():
    """An der schoenen blauen Donau (J. Strauss, 1866, gemeinfrei) nach dem achten Likoer"""
    q = 60 / 172; mx = Mix(100 * q); K, C, H = kick(), clap(), hat()
    P = lambda a, b, c, d, hi, lo, nx: [(a,1),(b,1),(c,1), (d,2),(hi,1), (hi,2),(lo,1), (lo,2),(nx,1)]
    M = [(60,1)] + P(60,64,67,67,79,76,60) + P(60,64,67,67,79,77,59) + P(59,62,69,69,81,77,59) + P(59,62,69,69,81,76,60) \
        + P(60,64,67,72,84,79,60) + P(60,64,67,72,84,81,62) \
        + [(62,1),(65,1),(69,1), (69,4),(66,1),(67,1), (76,4),(72,1),(64,1), (64,2),(62,1), (69,2),(67,1), (60,3)]
    lead(mx, [(2, [("x", M)])], q * 2, 0, .45)
    ch = [48]*4 + [48,48,43,43] + [43]*4 + [43,43,48,48] + [48]*4 + [48,48,41,41] + [41,41,41,48] + [48,43,43,48]
    for b, r in enumerate(ch):
        at = (3 + b * 3) * q
        mx.add(lp(saw(r - 12 + 7 * (b % 2), q * .9), 420), at, .9); mx.add(K, at, .5)
        for k in (1, 2):
            for i in MAJ: mx.add(lp(saw(r + 12 + i, q * .4, (-.15, .16)), 2300), at + k * q, .17)
            mx.add(C, at + k * q, .12)
    n = len(mx.b); t = np.arange(n) / SR                    # schwankendes Tempo samt Tonhoehe
    mx.b = np.interp(t + .055 * np.sin(2 * np.pi * .43 * t) + .03 * np.sin(2 * np.pi * 1.1 * t), t, mx.b)
    burp = np.concatenate([saw(38 - i % 3, .05) for i in range(9)]); mx.add(lp(burp, 700), 98 * q, 1.2)
    write(mx, "song8.mp3")

if __name__ == "__main__":
    from multiprocessing import Process
    todo = [slop, polka, schlager, techno, jingle, fahrstuhl, elise, donau, auld]
    if sys.argv[1:]: todo = [f for f in todo if f.__name__ in sys.argv[1:]]   # z.B. python3 make_songs.py techno
    ps = [Process(target=f) for f in todo]
    [p.start() for p in ps]; [p.join() for p in ps]
    sys.exit(any(p.exitcode for p in ps))
