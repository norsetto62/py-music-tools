#!/usr/bin/env python3
"""The arrangement of the Suno piece, as MIDI for Fermo: python make_arrangement_midi.py [--seed N]  ->  Fermo_arrangement.mid (all the tracks)
and Fermo_arr_<part>.mid, one file for each instrument.  A minor, 100 BPM, chords Am F C G (one for each bar), 37 bars.

  bars  0-3    intro: the crystal arpeggio in sixteenths, up and down, its tone (CC1) and its volume (velocity) swinging; a trill into the first part
  bars  4-11   part 1: drums, pad, a bass of long notes
  bars 12-15   bridge: the crystal arpeggio comes back, with the pad; it stops a beat before the end
  bar  16      suspension: a bell and the pad on the dominant, swelling
  bars 17-24   part 2: the arpeggio in quarters with a syncopated ending, the bass in eighths (slap), drums, pad, the brass solo
  bars 25-28   interlude: only crystal sounds (arpeggio in eighths, tubular bells, glass pad)
  bars 29-30   a sustained sonic boom
  bars 31-34   sparse crystal sounds over its tail
  bar  35      the final boom: a powerful FM bass drum with the boom under it

Patches:  0 Crystal Arp   1 Stereo Saw Pad   2 Talking Neuro Bass   3 Slap Bass   4 Polytouch Brass   5 FM Drum Glitch Kit   6 Sonic Boom
          7 Boom Kick   8 Tubular Bells   10 Glass Trails        (drum keys: 36 kick, 52 snare, 66 glitch, 80 hi-hat; the booms are played on C2, key 36)
"""
import random, struct, sys, math

PPQ = 480
BPM = 100
BAR = 4 * PPQ
S16 = PPQ // 4
args = sys.argv[1:]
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


# ---- the song ----
chords = [(57, (0, 3, 7)), (53, (0, 4, 7)), (60, (0, 4, 7)), (55, (0, 4, 7))]   # Am F C G: root (A3, F3, C4, G3), intervals
INTRO, P1, BRIDGE, SUSP, P2, INTERLUDE, BOOM1, SCATTER, FINAL = 0, 4, 12, 16, 17, 25, 29, 31, 35
NBARS = 37
def chord(bar, start): return chords[(bar - start) % 4]
def tick(bar, step=0): return bar * BAR + step * S16

crystal = Track("Crystal Arp", 0); pad = Track("Stereo Saw Pad", 1); bass1 = Track("Talking Neuro Bass", 2); bass2 = Track("Slap Bass", 3)
brass = Track("Polytouch Brass", 4); drums = Track("FM Drum Glitch Kit", 5); boom = Track("Sonic Boom", 6); kick = Track("Boom Kick", 7)
bells = Track("Tubular Bells", 8); glass = Track("Glass Trails", 10)
KICK, SNARE, GLITCH, HAT = 36, 52, 66, 80

# ---- the crystal arpeggio: up and down over the chord, two octaves; the volume follows a slow sine (2 bars), the tone (CC1) another one (3 bars) ----
def arp_pool(bar, start, base=12, octaves=2):
    root, iv = chord(bar, start)
    return [root + base + o * 12 + i for o in range(octaves) for i in iv] + [root + base + octaves * 12]
def pingpong(pool, n, rnd_skip=0.0):
    seq = pool + pool[-2:0:-1]
    return [seq[i % len(seq)] for i in range(n)]

def wobble(t_ticks, lo, hi, bars_period, phase=0.):
    return lo + (hi - lo) * 0.5 * (1 + math.sin(2 * math.pi * (t_ticks / (bars_period * BAR)) + phase))

def crystal_arp(bar0, nbars, start, step=1, last_gap=0, lo=48, hi=118, notes_per=None):
    """step: 1 sixteenth, 2 eighths, 4 quarters. last_gap: sixteenths without a note at the end"""
    pos = 0
    for b in range(bar0, bar0 + nbars):
        pool = arp_pool(b, start)
        seq = pingpong(pool, 16 // step)
        for k, key in enumerate(seq):
            s = k * step
            if b == bar0 + nbars - 1 and s >= 16 - last_gap:
                continue
            t = tick(b, s)
            crystal.note(t, S16 * step + S16, key, wobble(t, lo, hi, 2.))
    crystal.ramp(tick(bar0), tick(bar0 + nbars), lambda t, v: crystal.cc(t, 1, v), 0, 0, PPQ // 4)   # placeholder, replaced below
    for t in range(tick(bar0), tick(bar0 + nbars), PPQ // 4):
        crystal.cc(t, 1, wobble(t, 15, 120, 3., 1.))

# ---- intro ----
crystal_arp(INTRO, 4, INTRO, step=1, last_gap=4)
for k in range(8):                                    # the trill: D6 and E6 in thirty-seconds, growing, into the A minor of the first part
    t = tick(INTRO + 3, 12) + k * (S16 // 2)
    crystal.note(t, S16 // 2 + 2, 86 if k % 2 == 0 else 88, 60 + k * 8)

# ---- part 1: drums, pad, a bass of long notes ----
def drum_bar(bar, full=True, hats=True):
    t0 = bar * BAR
    if hats:
        for i in range(16):
            t = t0 + i * S16
            if i % 2 == 0:
                drums.note(t, S16, HAT, (100 if i % 4 == 0 else 78) + rnd.randint(-8, 8))
            elif full and rnd.random() < 0.35:
                drums.note(t, S16, HAT, 45 + rnd.randint(0, 15))
    for i in (0, 10) + ((7,) if bar % 2 else ()):
        drums.note(t0 + i * S16, S16, KICK, 118 + rnd.randint(-8, 6))
    for i in (4, 12):
        drums.note(t0 + i * S16, S16, SNARE, 112 + rnd.randint(-8, 8))
    if full and rnd.random() < 0.5:
        drums.note(t0 + 15 * S16, S16, SNARE, 40)
def fill(bar):
    for i, key in zip((12, 13, 14, 15), (SNARE, SNARE, GLITCH, GLITCH)):
        drums.note(bar * BAR + i * S16, S16, key, 95 + i * 2)

def pad_bar(bar, start, length_bars=1, vel=66, extra=0):
    root, iv = chord(bar, start)
    for k, i in enumerate(iv):
        pad.note(tick(bar) - (S16 if bar != INTRO else 0), BAR * length_bars + S16, root - 12 + i + (12 if k == 2 else 0), vel + rnd.randint(-6, 8) + extra)
    pad.note(tick(bar), BAR * length_bars, root + 12, vel - 8 + extra)

for b in range(P1, P1 + 8):
    drum_bar(b)
    if (b - P1) % 4 == 3: fill(b)
    pad_bar(b, P1)
    root = chord(b, P1)[0] - 24
    if (b - P1) % 4 == 3:
        bass1.note(tick(b), PPQ * 2 - 20, root, 100); bass1.note(tick(b, 8), PPQ - 20, root + 10, 92); bass1.note(tick(b, 12), PPQ - 20, root + 7, 96)   # the turnaround
    else:
        bass1.note(tick(b), PPQ * 3 - 20, root, 104); bass1.note(tick(b, 12), PPQ - 20, root + 12, 88)
for sec in (P1, P1 + 4):
    pad.ramp(tick(sec), tick(sec + 4), lambda t, v: pad.cc(t, 1, v), 20, 100, PPQ // 2)
    bass1.ramp(tick(sec), tick(sec + 3), lambda t, v: bass1.cc(t, 1, v), 10, 115, PPQ // 4)
    bass1.ramp(tick(sec + 3), tick(sec + 4), lambda t, v: bass1.cc(t, 1, v), 115, 10, PPQ // 4)

# ---- bridge: the arpeggio comes back with the pad and a sub; it stops a beat before the end ----
crystal_arp(BRIDGE, 4, BRIDGE, step=1, last_gap=4, lo=55, hi=120)
for b in range(BRIDGE, BRIDGE + 4):
    pad_bar(b, BRIDGE, vel=62)
    bass1.note(tick(b), BAR - 40, chord(b, BRIDGE)[0] - 24, 84)
pad.ramp(tick(BRIDGE), tick(BRIDGE + 4), lambda t, v: pad.cc(t, 1, v), 30, 110, PPQ // 2)
bass1.ramp(tick(BRIDGE), tick(BRIDGE + 4), lambda t, v: bass1.cc(t, 1, v), 20, 100, PPQ // 2)

# ---- the suspension: the dominant (E), a bell, the pad that swells ----
for k, key in enumerate((40, 47, 52, 56, 59)):                         # E2 B2 E3 G#3 B3: an E major chord that waits
    pad.note(tick(SUSP) - S16, BAR + PPQ // 2, key, 50 + k * 4)
bells.note(tick(SUSP), BAR - 40, 76, 96)                               # E5, left to ring
bells.note(tick(SUSP, 8), BAR // 2 - 40, 83, 70)
pad.ramp(tick(SUSP), tick(SUSP + 1), lambda t, v: pad.cc(t, 1, v), 30, 127, PPQ // 8)

# ---- part 2: the arpeggio in quarters, a syncopated ending every 4 bars, the bass in eighths, drums, pad, brass ----
def syncopated_end(bar, start):
    pool = arp_pool(bar, start)
    for k, s in enumerate((0, 3, 6, 10, 13)):
        crystal.note(tick(bar, s), S16 * 2, pool[(k * 2) % len(pool)] + 0, 96 + 5 * (k % 2))
for b in range(P2, P2 + 8):
    local = b - P2
    pool = arp_pool(b, P2)
    if local % 4 == 3:
        syncopated_end(b, P2)
    else:
        for k in range(4):
            crystal.note(tick(b, 4 * k), PPQ + 40, pool[(k * 2 + local) % len(pool)], wobble(tick(b, 4 * k), 60, 112, 2.))
    drum_bar(b)
    if local % 4 == 3: fill(b)
    pad_bar(b, P2, vel=62)
    root = chord(b, P2)[0] - 24
    # the bass in eighths: roots, with the octave pops of the slap bass (velocity: the thumb is soft, the pop is hard)
    for k, (off, vel) in enumerate(((0, 104), (0, 70), (12, 122), (0, 96), (0, 72), (7, 100), (0, 98), (12, 120))):
        bass2.note(tick(b, 2 * k), PPQ // 2 - 25, root + off, vel + rnd.randint(-4, 4))
for t in range(tick(P2), tick(P2 + 8), PPQ // 2):
    crystal.cc(t, 1, wobble(t, 25, 115, 4., 0.5))
pad.ramp(tick(P2), tick(P2 + 8), lambda t, v: pad.cc(t, 1, v), 40, 120, PPQ // 2)

pent = [57, 60, 62, 64, 67, 69, 72, 74, 76]
def brass_note(t, dur, key, vel, peak):
    brass.note(t, dur, key, vel)
    n = max(2, dur // (PPQ // 8))
    for k in range(n + 1):
        x = k / n
        v = peak * (0.35 + 0.65 * min(1., x * 2.2)) * (1 - 0.35 * max(0., x - 0.7) / 0.3)
        brass.pressure(t + int(x * (dur - 4)), v)
idx = 4
for ph in range(0, 8, 2):
    bar0 = P2 + ph
    t = tick(bar0)
    rhythm = rnd.choice([[2, 1, 1, 2, 2], [3, 1, 2, 2], [1, 1, 2, 4], [4, 2, 2]])
    for r in rhythm:
        idx = max(0, min(len(pent) - 1, idx + rnd.choice([-2, -1, -1, 0, 1, 1, 2])))
        brass_note(t, r * PPQ // 2, pent[idx], 80 + rnd.randint(0, 35), 60 + rnd.randint(0, 60)); t += r * PPQ // 2
    t = tick(bar0 + 1) + PPQ
    for r in (2, 2, 4) if ph < 6 else (2, 6):
        idx = max(0, min(len(pent) - 1, idx + rnd.choice([-1, 0, 1])))
        brass_note(t, r * PPQ // 2, pent[idx], 85 + rnd.randint(0, 30), 80 + rnd.randint(0, 45)); t += r * PPQ // 2

# ---- interlude: only crystal sounds ----
crystal_arp(INTERLUDE, 4, INTERLUDE, step=2, lo=45, hi=105)
for b in range(INTERLUDE, INTERLUDE + 4):
    root, iv = chord(b, INTERLUDE)
    bells.note(tick(b), BAR - 40, root + 24, 100 - (b - INTERLUDE) * 6)
    bells.note(tick(b, 8), PPQ * 2 - 40, root + 24 + iv[2], 80)
    for k, i in enumerate(iv):
        glass.note(tick(b), BAR + PPQ, root + 12 + i, 62 + 4 * k)
for t in range(tick(INTERLUDE), tick(INTERLUDE + 4), PPQ // 2):
    glass.cc(t, 1, wobble(t, 20, 110, 4.))

# ---- the booms: the sustained one (held through the sparse sounds), and the final one ----
boom.note(tick(BOOM1), tick(FINAL) - tick(BOOM1) - S16, 36, 127)
for b in range(SCATTER, SCATTER + 4):                                    # sparse crystal sounds, a few for each bar, softer and softer
    for _ in range(rnd.choice([1, 2, 2, 3])):
        s = rnd.randrange(0, 16)
        key = rnd.choice([81, 84, 88, 91, 93, 96])
        vel = max(30, int(95 - (b - SCATTER) * 14 + rnd.randint(-10, 10)))
        (bells if rnd.random() < 0.5 else crystal).note(tick(b, s), PPQ * 2, key, vel)
for t in range(tick(SCATTER), tick(FINAL), PPQ // 2):
    crystal.cc(t, 1, wobble(t, 40, 120, 3.))
kick.note(tick(FINAL), PPQ * 2, 36, 127)
boom.note(tick(FINAL), PPQ * 4, 36, 100)

tracks = [crystal, pad, bass1, bass2, brass, drums, boom, kick, bells, glass]
write("Fermo_arrangement.mid", tracks)
for t in tracks:
    q = Track(t.name, t.ch); q.ev = t.ev
    write("Fermo_arr_%s.mid" % t.name.lower().replace(" ", "_"), [q])
secs = NBARS * 4 * 60 / BPM
print("Fermo_arrangement.mid: %d bars, %.0f s; notes: " % (NBARS, secs) + ", ".join("%s %d" % (t.name, sum(1 for e in t.ev if e[2][0] >> 4 == 9)) for t in tracks))
