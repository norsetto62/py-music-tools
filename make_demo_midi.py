#!/usr/bin/env python3
"""Fermo demo song as MIDI: drum kit, pad, bass and brass solo. No dependencies.

  python make_demo_midi.py                 -> Fermo_demo.mid (4 tracks, channels 1-4) + Fermo_demo_<part>.mid (one file per instrument)
  python make_demo_midi.py --poly          -> the brass gets polyphonic aftertouch instead of channel pressure
  python make_demo_midi.py --seed 7        -> another variation of the solo
  python make_demo_midi.py --slap          -> the bass part is a slap line for the "Slap Bass" patch (thumb, ghost notes, pops by velocity)

Load each part on its own Fermo with its patch: FM Drum Glitch Kit, Evolving Ambient Pad, Talking Neuro Bass, Polytouch Brass.
Drum keys (the kit is split by the morph): 36 kick, 52 snare, 66 glitch, 80 hi-hat.  Key: A minor, 100 BPM, 24 bars.
"""
import random, struct, sys

PPQ = 480
BPM = 100
BAR = 4 * PPQ
S16 = PPQ // 4
args = sys.argv[1:]
POLY = "--poly" in args
SLAP = "--slap" in args
SEED = int(args[args.index("--seed") + 1]) if "--seed" in args else 3
rnd = random.Random(SEED)

# ---- a tiny MIDI writer ----
def vlq(n):
    b = [n & 0x7F]
    n >>= 7
    while n:
        b.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(b))

class Track:
    def __init__(self, name, channel):
        self.name, self.ch, self.ev = name, channel, []     # (tick, order, bytes)
    def note(self, t, dur, key, vel):
        vel = max(1, min(127, int(vel)))
        self.ev.append((t, 1, bytes([0x90 | self.ch, key, vel])))
        self.ev.append((t + max(1, dur - 2), 0, bytes([0x80 | self.ch, key, 0])))
    def cc(self, t, num, val):
        self.ev.append((t, 2, bytes([0xB0 | self.ch, num, max(0, min(127, int(val)))])))
    def pressure(self, t, val):
        self.ev.append((t, 2, bytes([0xD0 | self.ch, max(0, min(127, int(val)))])))
    def poly(self, t, key, val):
        self.ev.append((t, 2, bytes([0xA0 | self.ch, key, max(0, min(127, int(val)))])))
    def ramp(self, t0, t1, fn, v0, v1, step=PPQ // 8):
        for t in range(t0, t1 + 1, step):
            fn(t, v0 + (v1 - v0) * (t - t0) / max(1, t1 - t0))
    def chunk(self, tempo=False):
        d = b""
        name = self.name.encode()
        d += vlq(0) + b"\xFF\x03" + vlq(len(name)) + name
        if tempo:
            d += vlq(0) + b"\xFF\x51\x03" + (60000000 // BPM).to_bytes(3, "big")
            d += vlq(0) + b"\xFF\x58\x04\x04\x02\x18\x08"
        last = 0
        for t, _, b in sorted(self.ev, key=lambda e: (e[0], e[1])):
            d += vlq(t - last) + b
            last = t
        d += vlq(0) + b"\xFF\x2F\x00"
        return b"MTrk" + struct.pack(">I", len(d)) + d

def write(path, tracks):
    out = b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), PPQ)
    for i, t in enumerate(tracks):
        out += t.chunk(tempo=(i == 0))
    open(path, "wb").write(out)

# ---- the song: Am F C G, one chord per bar ----
A, F_, C_, G_ = 57, 53, 60, 55           # roots (A3, F3, C4, G3)
chords = [(57, (0, 3, 7)), (53, (0, 4, 7)), (60, (0, 4, 7)), (55, (0, 4, 7))]   # root, intervals
INTRO, MAIN, SOLO, OUTRO = range(0, 4), range(4, 12), range(12, 20), range(20, 24)
NBARS = 24
chord_of = lambda bar: chords[bar % 4]

drums = Track("Fermo Drums (FM Drum Glitch Kit)", 0)
pad   = Track("Fermo Pad (Evolving Ambient Pad)", 1)
bass  = Track("Fermo Bass (Talking Neuro Bass)", 2)
brass = Track("Fermo Brass (Polytouch Brass)", 3)
KICK, SNARE, GLITCH, HAT = 36, 52, 66, 80

# pad: the whole chord for the bar, a bit of velocity variation, a slow swell on the mod wheel every 4 bars
for bar in range(NBARS):
    root, iv = chord_of(bar)
    t0 = bar * BAR
    for k, i in enumerate(iv):
        pad.note(t0 - (S16 if bar else 0), BAR + S16 if bar < NBARS - 1 else BAR * 2, root - 12 + i + (12 if k == 2 else 0), 66 + rnd.randint(-6, 10))
    pad.note(t0, BAR, root + 12, 58 + rnd.randint(0, 8))      # the top voice, an octave up
for sec in range(0, NBARS, 4):
    pad.ramp(sec * BAR, (sec + 4) * BAR, lambda t, v: pad.cc(t, 1, v), 20, 100, PPQ // 2)

# bass: eighth notes on the root with octave jumps, silent in the intro, a half time feel in the outro
for bar in range(4, 20):
    root = chord_of(bar)[0] - 24
    t0 = bar * BAR
    pat = [0, None, 12, 0, None, 0, 7, None]       # in eighths: a root, an octave, a fifth
    if bar % 4 == 3:
        pat = [0, 0, None, 12, 0, 10, 7, 5]       # a turnaround at the end of every 4 bars
    for i, off in enumerate(pat):
        if off is None:
            continue
        accent = 105 if i in (0, 3, 6) else 85
        bass.note(t0 + i * PPQ // 2, PPQ // 2 - 20, root + off, accent + rnd.randint(-6, 6))
for bar in range(20, 24, 2):
    bass.note(bar * BAR, BAR * 2 - S16, chord_of(bar)[0] - 24, 90)
# the mod wheel opens the talking filter: up over 4 bars, down in a bar
for sec in range(4, 20, 4):
    bass.ramp(sec * BAR, (sec + 3) * BAR, lambda t, v: bass.cc(t, 1, v), 10, 115, PPQ // 4)
    bass.ramp((sec + 3) * BAR, (sec + 4) * BAR, lambda t, v: bass.cc(t, 1, v), 115, 10, PPQ // 4)

# drums: a straight 16th grid
def drum_bar(bar, full=True):
    t0 = bar * BAR
    for i in range(16):
        t = t0 + i * S16
        if i % 2 == 0:
            drums.note(t, S16, HAT, (100 if i % 4 == 0 else 78) + rnd.randint(-8, 8))    # 8th hi-hats, the beats louder
        elif full and rnd.random() < 0.35:
            drums.note(t, S16, HAT, 45 + rnd.randint(0, 15))                               # soft 16ths
    for i in (0, 10) + ((7,) if bar % 2 else ()):
        drums.note(t0 + i * S16, S16, KICK, 118 + rnd.randint(-8, 6))
    for i in (4, 12):
        drums.note(t0 + i * S16, S16, SNARE, 112 + rnd.randint(-8, 8))
    if full and rnd.random() < 0.5:
        drums.note(t0 + 15 * S16, S16, SNARE, 40)                                          # a ghost note before the next bar

for bar in INTRO:
    for i in range(0, 16, 4):
        drums.note(bar * BAR + i * S16, S16, HAT, 50 + (bar - INTRO[0]) * 8 + rnd.randint(-4, 4))   # just hats that grow
for bar in list(MAIN) + list(SOLO):
    drum_bar(bar)
    if bar % 4 == 3:                                         # a fill and a glitch every 4 bars
        for i, key in zip((12, 13, 14, 15), (SNARE, SNARE, GLITCH, GLITCH)):
            drums.note(bar * BAR + i * S16, S16, key, 95 + i * 2)
for bar in OUTRO[:2]:
    t0 = bar * BAR
    for i in (0, 8):
        drums.note(t0 + i * S16, S16, KICK, 100 - (bar - 20) * 20)
    for i in range(0, 16, 4):
        drums.note(t0 + i * S16, S16, HAT, 60 - (bar - 20) * 15)

# brass solo: A minor pentatonic phrases (one per 2 bars), swelling with the pressure of each note
pent = [57, 60, 62, 64, 67, 69, 72, 74, 76]            # A3 C4 D4 E4 G4 A4 C5 D5 E5
def brass_note(t, dur, key, vel, peak):
    brass.note(t, dur, key, vel)
    n = max(2, dur // (PPQ // 8))
    for k in range(n + 1):
        x = k / n
        v = peak * (0.35 + 0.65 * min(1., x * 2.2)) * (1 - 0.35 * max(0., x - 0.7) / 0.3)    # swell in, fall off at the end
        t_k = t + int(x * (dur - 4))
        (brass.poly(t_k, key, v) if POLY else brass.pressure(t_k, v))

idx = 4
for ph in range(0, 8, 2):                                # 4 phrases of 2 bars
    bar0 = SOLO[0] + ph
    t = bar0 * BAR
    rhythm = rnd.choice([[2, 1, 1, 2, 2], [3, 1, 2, 2], [1, 1, 2, 4], [4, 2, 2]])        # in beats of an eighth
    for i, r in enumerate(rhythm):
        idx = max(0, min(len(pent) - 1, idx + rnd.choice([-2, -1, -1, 0, 1, 1, 2])))
        dur = r * PPQ // 2
        brass_note(t, dur, pent[idx], 80 + rnd.randint(0, 35), 60 + rnd.randint(0, 60))
        t += dur
    t = (bar0 + 1) * BAR + PPQ                           # the second bar answers
    for r in (2, 2, 4) if ph < 6 else (2, 6):
        idx = max(0, min(len(pent) - 1, idx + rnd.choice([-1, 0, 1])))
        dur = r * PPQ // 2
        brass_note(t, dur, pent[idx], 85 + rnd.randint(0, 30), 80 + rnd.randint(0, 45))
        t += dur
brass_note((SOLO[-1] + 1) * BAR - 0, BAR * 2, 69, 100, 110)           # the last note sits on the A through the outro start

if SLAP:
    bass.ev = []
    bass.name = "Fermo Bass (Slap Bass)"
    # 16 steps a bar: (step, interval, length in steps, velocity). Soft = thumb, 120+ = pop, ~30 = ghost note
    groove = [(0, 0, 3, 108), (3, 12, 1, 124), (5, 0, 1, 30), (6, 0, 2, 96), (8, 7, 2, 100), (10, 12, 1, 122), (11, 0, 1, 28), (12, 0, 2, 104), (14, 12, 1, 118)]
    turn   = [(0, 0, 3, 108), (3, 12, 1, 124), (5, 0, 1, 30), (6, 0, 1, 94), (7, 10, 1, 100), (8, 12, 1, 120), (10, 7, 2, 104), (12, 5, 1, 98), (13, 3, 1, 30), (14, 0, 2, 112)]
    for bar in range(4, 20):
        root = chord_of(bar)[0] - 24
        for st, off, ln, vel in (turn if bar % 4 == 3 else groove):
            bass.note(bar * BAR + st * S16, ln * S16 - 25, root + off, max(1, min(127, vel + rnd.randint(-4, 4))))
    for bar in range(20, 24, 2):
        bass.note(bar * BAR, S16 * 6, chord_of(bar)[0] - 24, 100)
        bass.note(bar * BAR + S16 * 6, S16, chord_of(bar)[0] - 12, 124)
parts = [drums, pad, bass, brass]
sfx = "_slap" if SLAP else ""
write(f"Fermo_demo{sfx}.mid", parts)
for p, n in zip(parts, ("drums", "pad", "bass", "brass")):
    q = Track(p.name, p.ch); q.ev = p.ev
    write(f"Fermo_demo_{n}{sfx}.mid", [q])
secs = NBARS * 4 * 60 / BPM
print(f"Fermo_demo.mid: {NBARS} bars, {secs:.0f} s, notes: " + ", ".join(f"{p.name.split()[1]} {sum(1 for e in p.ev if e[2][0] >> 4 == 9)}" for p in parts))
