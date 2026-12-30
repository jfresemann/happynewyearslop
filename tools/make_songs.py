"""Rendert song.mp3 (Slop-Hymne) und auld.mp3 (Easter Egg).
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
    lay = ((0, 0, 1.), (4, .012, .22), (-12, .02, .35))
    vocals(mx, sh(verse, 2), spb, 0, g=.62)
    vocals(mx, sh(chorus, 10), spb, 0, layers=lay)
    vocals(mx, sh(chorus, 22), spb, 2, layers=lay)      # die obligatorische Rueckung
    mx.add(speak("Als Sprachmodell kann ich nicht feiern. Aber ich kann dir dabei helfen! Hier sind drei Vorschläge:", "de", 175), 18 * bar, 1.1)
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

if __name__ == "__main__":
    from multiprocessing import Process
    ps = [Process(target=f) for f in (slop, auld)]
    [p.start() for p in ps]; [p.join() for p in ps]
    sys.exit(any(p.exitcode for p in ps))
