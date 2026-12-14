#!/usr/bin/env python3
"""Writes the "Slap Bass" patch: python tools/make_slap_patch.py patches/Slap_Bass.fermo

Soft playing is the thumb (round, dark), hard playing is the pop (bright, with the string snap): Velocity moves the Morph and the filter.
Mono, no glide, every note is a new pluck.
"""
import sys, os
ENT = []
def put(k, v): ENT.append((k, v))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import user_algo
def put_user(n, text):
    for line in user_algo.lines(n, text):
        k, v = line.rsplit(" = ", 1); put(k, int(v))

# operators: 1 the string (carrier), 2 the octave below (carrier), 3 the thump (carrier, falls in pitch), 4 body modulator (ratio 1),
# 5 snap modulator (ratio 4), 6 sharpens the snap (ratio 3 into 5), 7 the finger noise, 8 the upper bite (ratio 6)
put_user(1, "4>1 ; out 1 2 3")                  # thumb: round, a little of the body modulator
put_user(2, "4>1 5>1 6>5 8>2 ; out 1 2 3")      # pop: the snap and the bite open
put_user(3, "4>1 5>1 6>5 7>1 8>1 ; out 1 2 3")  # slap: everything, with the noise of the finger
put("Algorithm 1", 145); put("Algorithm 2", 146); put("Algorithm 3", 147)
put("Morph Slots", 3); put("Morph", 0); put("Morph Wrap", 0); put("Morph Zones", 0)
put("Index", 40); put("Quality", 1); put("Gain", 95); put("Note Glide Time", 0); put("Voice Mode", 1)
put("Vintage Digital", 0); put("Vintage Bits", 12)

ratio = [1, 0.5, 1, 1, 4, 3, 1, 6]
fine  = [0, 0, 0, 0, 0, 6, 0, 0]
wave  = [0, 0, 0, 0, 0, 0, 0, 0]
modes = [0, 0, 0, 0, 0, 0, 0, 0]
# (delay, attack, hold, decay, sustain, release) in ms and %
env = {1: (0, 1, 0, 900, 12, 90), 2: (0, 1, 0, 450, 20, 80), 3: (0, 0, 0, 90, 0, 40),
       4: (0, 0, 0, 220, 6, 60), 5: (0, 0, 0, 75, 0, 40), 6: (0, 0, 0, 45, 0, 30),
       7: (0, 0, 0, 18, 0, 15), 8: (0, 0, 0, 120, 0, 40)}
for i in range(8):
    n = i + 1
    put(f"Op{n} Mod Mode", modes[i]); put(f"Op{n} Coarse", ratio[i]); put(f"Op{n} Fine", fine[i]); put(f"Op{n} Wave", wave[i])
    put(f"Op{n} Level", 100); put(f"Op{n} Feedback", 0); put(f"Op{n} Phase", 0); put(f"Op{n} Random", 0); put(f"Op{n} Free Run", 0)
    put(f"Op{n} Source", 1 if n == 7 else 0); put(f"Op{n} Color", 0); put(f"Op{n} Fixed Freq", 0)
    put(f"Op{n} Pitch Env", 0); put(f"Op{n} Pitch Time", 50)
    for key, v in zip(("Delay", "Attack", "Hold", "Decay", "Sustain", "Release"), env[n]):
        put(f"Op{n} {key}", v)
put("Op3 Pitch Env", 12); put("Op3 Pitch Time", 28)       # the thump falls an octave in a few milliseconds
put("Op1 Feedback", 8)                                    # a trace of saw in the string

#            1    2   3   4    5    6    7    8
levels = {1: [100, 55, 45, 28,  0,   0,   0,   0],      # thumb
          2: [100, 50, 30, 38, 55,  45,   0,  22],      # pop
          3: [100, 45, 20, 48, 70,  60,  16,  38]}      # slap
for s in range(1, 9):
    lv = levels.get(s, levels[3])
    for o in range(8): put(f"Slot{s} Op{o+1} Level", lv[o])

# a low-pass that the velocity and the key open: soft notes stay dark
put("Filter Type", 0); put("Filter Shape", 0); put("Filter Slope", 0); put("Filter Cutoff", 2200); put("Filter Resonance", 12)

# Source: 5 Mod Wheel, 6 Velocity, 9 Key. Dest: 1 Morph, 2 Cutoff
mods = [(6, 1, 90), (6, 2, 45), (9, 2, 20), (5, 2, 35), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0)]
for i, (src, dst, depth) in enumerate(mods):
    put(f"Mod{i+1} Source", src); put(f"Mod{i+1} Dest", dst); put(f"Mod{i+1} Depth", depth)

out = ["Fermo patch 1", "name = Slap Bass"] + [f"{k} = {v}" for k, v in dict(ENT).items()]
open(sys.argv[1], "w", newline="\n").write("\n".join(out) + "\n")
print(len(dict(ENT)), "parameters")
