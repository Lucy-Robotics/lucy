"""The film's music and sound effects, synthesised with numpy: python3 music.py public/music.wav"""
import sys, wave
import numpy as np

SR, BEAT, LEN = 48000, 0.5, 51.0  # 120 bpm
out = np.zeros((int(SR * LEN), 2))
rng = np.random.default_rng(7)
hz = lambda n: 440 * 2 ** ((n - 69) / 12)

def put(t, x, vol=1.0, pan=0.0):
    i = int(t * SR); x = x[: len(out) - i]
    out[i:i + len(x), 0] += x * vol * np.cos((pan + 1) * np.pi / 4)
    out[i:i + len(x), 1] += x * vol * np.sin((pan + 1) * np.pi / 4)
def axis(d): return np.arange(int(SR * d)) / SR
def low(x, fc):  # one-pole low-pass, in the frequency domain
    f = np.fft.rfftfreq(len(x), 1 / SR); return np.fft.irfft(np.fft.rfft(x) / (1 + (f / fc) ** 2), len(x))
def pluck(n, d=0.9):  # marimba-like
    t = axis(d); f = hz(n); return (np.sin(2 * np.pi * f * t) * np.exp(-5 * t) + .35 * np.sin(2 * np.pi * f * 3.93 * t) * np.exp(-18 * t)) * np.minimum(1, t / .002)
def bass(n, d=0.45):
    t = axis(d); f = hz(n); return np.tanh(1.6 * (np.sin(2 * np.pi * f * t) + .3 * np.sin(4 * np.pi * f * t))) * np.exp(-3 * t) * np.minimum(1, t / .004) * np.minimum(1, (d - t) / .03)
def pad(ns, d, fc=900):
    t = axis(d); x = sum(2 * ((hz(n) * k * t + rng.random()) % 1) - 1 for n in ns for k in (.997, 1, 1.004)); return low(low(x, fc), fc) * np.minimum(1, t / .4) * np.minimum(1, (d - t) / .5) / len(ns) / 3
def kick(): t = axis(.3); return np.sin(2 * np.pi * (48 * t + 9 * (1 - np.exp(-28 * t)))) * np.exp(-11 * t)
def noise(d, fc, decay):
    t = axis(d); x = rng.standard_normal(len(t)); return (x - low(x, fc)) * np.exp(-decay * t)
def clap(): return low(noise(.2, 900, 22), 6000)
def tick(f=2100, d=.04): t = axis(d); return np.sin(2 * np.pi * f * t) * np.exp(-120 * t)
def whoosh(d=.5): t = axis(d); return low(rng.standard_normal(len(t)), 1400) * np.sin(np.pi * t / d) ** 2 * 3
def thud(): t = axis(.35); return (np.sin(2 * np.pi * 70 * t) * np.exp(-14 * t) + low(rng.standard_normal(len(t)), 700) * np.exp(-40 * t) * 2)

# scene starts, in seconds (LEN in src/film.tsx)
hook, setup, reveal, sync, feel, hand, leader, robots, native, end = np.cumsum([0, 180, 105, 150, 195, 135, 135, 150, 180, 150]) / 30
CHORDS = [(45, [57, 60, 64, 71]), (41, [57, 60, 65, 67]), (48, [55, 60, 64, 71]), (43, [55, 59, 62, 69])]  # Am9 F C G

for i, n in enumerate([69, 72, 76, 72]): put(.5 + i * .5, pluck(n), .22, (-1) ** i * .3)      # hook: alone
for i in range(11): put(62 / 30 + i * .155, tick(900 + 110 * i), .22); put(62 / 30 + i * .155, pluck(57 + [0, 3, 7, 10, 12, 15, 19, 22, 24, 27, 31][i], .5), .16)
for t in (134, 146): put(t / 30, tick(1500), .4); put((t + 6) / 30, tick(1100), .5)
put(setup - .35, whoosh(.4), .25); put(setup - .03, thud(), .8)
put(setup, pad([33, 40, 45], 3.6, 380), .55)                                                     # setup: a low drone
for i in range(5): put(setup + i * .3, tick(420, .08), .4, rng.uniform(-.6, .6)); put(setup + i * .3, thud(), .22)
put(reveal + .2, whoosh(.8), .5)
for t in (14, 15, 19, 23, 25): put(reveal + t / 30, thud(), .45, (t - 19) / 12)

bar0, t, k = reveal + 1.5, reveal + 1.5, 0
while t < end - .01:                                                                             # the groove
    root, notes = CHORDS[(k // 4) % 4]; s = k % 4; quiet = native <= t < native + 2
    if s == 0: put(t, pad(notes, min(2.3, end - t + .3)), .5)
    if not quiet:
        put(t, kick(), .62 if s % 2 == 0 else .34); put(t + .25, noise(.05, 6000, 70), .05, .3)
        if s % 2: put(t, clap(), .16)
        for off, n in ((0, root - 12), (.375, root)): put(t + off, bass(n), .3)
    for off, n in ((0, notes[s] + 12), (.25, notes[(s + 2) % 4] + 12)): put(t + off, pluck(n), .15, (-1) ** k * .35)
    t += BEAT; k += 1
for s in (sync, feel, hand, leader, robots): put(s - .35, whoosh(.55), .28)
for i in range(4): put(feel + (36 + i * 15) / 30, pluck([76, 79, 83, 88][i]), .2)
for i in range(4): put(robots + (4 + i * 9) / 30, thud(), .25, (i - 1.5) / 3)
put(native - .5, whoosh(.7), .4)
for i in range(4): put(native + (90 + i * 6) / 30, tick(1700 + 90 * i), .5); put(native + (90 + i * 6) / 30, thud(), .12)
put(native + 126 / 30, thud(), .5)
for i, n in enumerate([57, 60, 64, 69, 72, 76, 81]): put(end + i * .06, pluck(n, 2.2), .24, (i - 3) / 6)   # home
put(end, pad([45, 57, 60, 64, 71], 5), .7); put(end, kick(), .7); put(end, bass(33, 1.6), .35)
for i, n in enumerate([76, 81, 88]): put(end + 1.6 + i * .25, pluck(n, 1.6), .15)

wet = out.copy()                                                                                  # a small room
for d, g in ((.031, .28), (.047, .22), (.071, .17), (.113, .12), (.167, .08)): n = int(d * SR); wet[n:] += out[:-n, ::-1] * g
wet[-SR:] *= np.linspace(1, 0, SR)[:, None]
wet = np.tanh(wet / np.abs(wet).max() * 1.5) * .8
with wave.open(sys.argv[1], "wb") as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((wet * 32767).astype("<i2").tobytes())
