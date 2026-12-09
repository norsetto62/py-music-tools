import mido
from Arpeggiator import Arpeggiator

# Libreria armonica per un'atmosfera sospesa e notturna in Re minore (stile Équinoxe Pt. 1)
CHORD_LIBRARY = {
    "Dm_add9": {
        "pad":  [50, 57, 62, 65, 67],       # D3, A3, D4, F4, E4->G4 (colore add9)
        "arp":  [62, 65, 69, 72, 74, 77],   # D4, F4, A4, C5, D5, F5
        "bass": (38, 45, 50),               # D2, A2, D3 (pedale grave di Re)
        "lead": [(0.0, 3.0, 74, 84), (3.0, 1.0, 72, 78)],  # D5 -> C5
    },
    "Bbmaj7_D": {
        "pad":  [50, 58, 62, 65, 69],       # D3 (pedale), Bb3, D4, F4, A4
        "arp":  [58, 62, 65, 69, 74],       # Bb3, D4, F4, A4, D5
        "bass": (38, 46, 50),               # D2 pedale / Bb2 armonico
        "lead": [(0.0, 2.5, 74, 86), (2.5, 1.5, 76, 82)],  # D5 -> E5
    },
    "Gm6_D": {
        "pad":  [50, 55, 58, 62, 64],       # D3 (pedale), G3, Bb3, D4, E4
        "arp":  [55, 58, 62, 64, 67, 74],   # G3, Bb3, D4, E4, G4, D5
        "bass": (38, 43, 46),               # D2 pedale, G2, Bb2
        "lead": [(0.0, 2.0, 77, 88), (2.0, 2.0, 74, 84)],  # F5 -> D5
    },
    "A7sus4": {
        "pad":  [45, 52, 57, 60, 62],       # A2, E3, A3, C4, D4 (tensione sospesa)
        "arp":  [57, 60, 62, 64, 69, 72],   # A3, C4, D4, E4, A4, C5
        "bass": (33, 40, 45),               # A1, E2, A2
        "lead": [(0.0, 2.5, 72, 85), (2.5, 1.5, 69, 80)],  # C5 -> A4
    },
    "Dm9_open": {
        "pad":  [50, 60, 64, 65, 69],       # D3, C4, E4, F4, A4 (Dm9 aperto)
        "arp":  [62, 64, 65, 69, 72, 76],   # D4, E4, F4, A4, C5, E5
        "bass": (38, 45, 50),               # D2, A2, D3
        "lead": [(0.0, 3.5, 74, 90)],                      # D5 lungo
    },
    "Fmaj9": {
        "pad":  [53, 60, 64, 65, 69],       # F3, C4, E4, F4, A4
        "arp":  [65, 69, 72, 76, 79],       # F4, A4, C5, E5, G5
        "bass": (41, 48, 53),               # F2, C3, F3
        "lead": [(0.0, 2.5, 79, 92), (2.5, 1.5, 76, 88)],  # G5 -> E5
    },
    "Cmaj9": {
        "pad":  [48, 55, 62, 64, 67],       # C3, G3, D4, E4, G4
        "arp":  [60, 64, 67, 71, 74],       # C4, E4, G4, B4, D5
        "bass": (36, 43, 48),               # C2, G2, C3
        "lead": [(0.0, 3.0, 76, 90), (3.0, 1.0, 74, 84)],  # E5 -> D5
    },
}

PROGRESSIONS = {
    "Intro":     ["Dm_add9", "Bbmaj7_D", "Gm6_D", "A7sus4"],
    "Awakening": ["Dm_add9", "Bbmaj7_D", "Gm6_D", "Dm9_open"],
    "Ascent":    ["Fmaj9", "Cmaj9", "Gm6_D", "A7sus4"],
    "Climax":    ["Fmaj9", "Cmaj9", "Bbmaj7_D", "A7sus4"],
    "Breakdown": ["Dm9_open", "Gm6_D", "Bbmaj7_D", "A7sus4"],
    "Outro":     ["Dm_add9", "Bbmaj7_D", "Gm6_D", "Dm9_open"],
}

# Struttura del brano (più distesa rispetto a un pezzo ritmato, in linea con Équinoxe Pt. 1)
SECTIONS = [
    ("Intro",     4, {"pad": True, "arp_pulses": 4, "arp_oct": 1, "arp_rot": False, "bass": "pedal", "lead": False, "vel_scale": 0.68}),
    ("Awakening", 8, {"pad": True, "arp_pulses": 5, "arp_oct": 2, "arp_rot": False, "bass": "pedal", "lead": False, "vel_scale": 0.78}),
    ("Ascent",    8, {"pad": True, "arp_pulses": 6, "arp_oct": 2, "arp_rot": True,  "bass": "move",  "lead": True,  "vel_scale": 0.88}),
    ("Climax",    8, {"pad": True, "arp_pulses": 7, "arp_oct": 2, "arp_rot": True,  "bass": "move",  "lead": True,  "vel_scale": 0.96}),
    ("Breakdown", 4, {"pad": True, "arp_pulses": 4, "arp_oct": 1, "arp_rot": False, "bass": "pedal", "lead": False, "vel_scale": 0.70}),
    ("Outro",     4, {"pad": True, "arp_pulses": 3, "arp_oct": 1, "arp_rot": False, "bass": "outro", "lead": False, "vel_scale": 0.62}),
]


def events_to_track(events: list[tuple[int, mido.Message]], track_name: str, bpm: int | None = None) -> mido.MidiTrack:
    track = mido.MidiTrack()
    track.append(mido.MetaMessage("track_name", name=track_name, time=0))
    if bpm is not None:
        track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=0))

    events.sort(key=lambda item: (item[0], 0 if item[1].type == "note_off" else 1))

    last_tick = 0
    for abs_tick, msg in events:
        delta = max(0, abs_tick - last_tick)
        msg.time = delta
        track.append(msg)
        last_tick = abs_tick

    track.append(mido.MetaMessage("end_of_track", time=0))
    return track


def add_note(events: list, channel: int, note: int, velocity: int, start_tick: int, duration_ticks: int):
    vel = max(1, min(127, velocity))
    events.append((start_tick, mido.Message("note_on", channel=channel, note=note, velocity=vel)))
    events.append((start_tick + max(1, duration_ticks), mido.Message("note_off", channel=channel, note=note, velocity=0)))


def build_equinoxe_part1(filename: str = "equinoxe_pt1_inspired.mid", bpm: int = 68):
    tpb = 480
    beat_ticks = tpb
    bar_ticks = beat_ticks * 4
    sixteenth_ticks = beat_ticks // 4
    step_sec = 60.0 / bpm / 4.0

    pad_events = []
    arp_events = []
    bass_events = []
    lead_events = []

    arp = Arpeggiator()
    arp.set_mode("MARKOV")

    current_bar = 0

    for sec_name, num_bars, cfg in SECTIONS:
        arp.octaves = cfg["arp_oct"]
        arp.set_euclidean(pulses=cfg["arp_pulses"], steps=8, rotation=0, enabled=True)
        vel_scale = cfg["vel_scale"]
        prog = PROGRESSIONS[sec_name]

        for local_bar in range(num_bars):
            bar_start = current_bar * bar_ticks
            chord_name = prog[local_bar % len(prog)]
            chord = CHORD_LIBRARY[chord_name]
            root, fifth, upper_b = chord["bass"]

            # 1. PAD / ARCHI SINTETICI (lunghe tenute legate)
            if cfg["pad"]:
                pad_vel = int(74 * vel_scale)
                pad_dur = int(bar_ticks * 0.99)
                for n in chord["pad"]:
                    add_note(pad_events, channel=0, note=n, velocity=pad_vel, start_tick=bar_start, duration_ticks=pad_dur)

            # 2. ARPEGGIO LIQUIDO / RISONANTE (16 sedicesimi per battuta)
            arp.clear()
            for n in chord["arp"]:
                arp.note_on(n)
            if cfg["arp_rot"] and local_bar > 0:
                arp.set_euclidean(pulses=cfg["arp_pulses"], steps=8, rotation=local_bar % 8, enabled=True)

            arp_vel = int(84 * vel_scale)
            arp_gate = int(sixteenth_ticks * 0.45)  # Gate corto per far lavorare filtro e delay
            for step in range(16):
                note, _ = arp.next_step(step_sec)
                if note is not None:
                    add_note(
                        arp_events,
                        channel=1,
                        note=min(127, note),
                        velocity=arp_vel,
                        start_tick=bar_start + step * sixteenth_ticks,
                        duration_ticks=arp_gate,
                    )

            # 3. BASSO / PEDALE GRAVE
            bass_mode = cfg["bass"]
            bass_vel = int(90 * vel_scale)
            if bass_mode == "pedal":
                # Nota lunga su tutta la battuta con leggero respiro a metà
                add_note(bass_events, 2, root, bass_vel, bar_start, int(bar_ticks * 0.96))
            elif bass_mode == "move":
                # Movimento a minime/semiminime per accompagnare Ascent e Climax
                half = beat_ticks * 2
                add_note(bass_events, 2, root, bass_vel, bar_start, int(half * 0.92))
                add_note(bass_events, 2, fifth, int(bass_vel * 0.80), bar_start + half, int(half * 0.90))
            elif bass_mode == "outro":
                if local_bar in (0, num_bars - 1):
                    add_note(bass_events, 2, root, int(bass_vel * 0.78), bar_start, int(bar_ticks * 0.98))

            # 4. LEAD MELODICO
            if cfg["lead"] and (sec_name == "Climax" or local_bar >= 4):
                for beat_off, dur_beats, note, l_vel in chord["lead"]:
                    add_note(
                        lead_events,
                        channel=3,
                        note=note,
                        velocity=int(l_vel * vel_scale),
                        start_tick=bar_start + int(beat_off * beat_ticks),
                        duration_ticks=int(dur_beats * beat_ticks * 0.96),
                    )

            current_bar += 1

    mid = mido.MidiFile(ticks_per_beat=tpb)
    mid.tracks.append(events_to_track(pad_events,  "1 - Strings Pad (Diva / CS-80)", bpm=bpm))
    mid.tracks.append(events_to_track(arp_events,  "2 - Rain Arp (Resonant / Delay)"))
    mid.tracks.append(events_to_track(bass_events, "3 - Pedal Bass (Diva Dark Bass)"))
    mid.tracks.append(events_to_track(lead_events, "4 - Melodic Lead (CS-80 Solo)"))

    mid.save(filename)
    print(f"Salvato {filename} ({current_bar} battute totali @ {bpm} BPM)")


if __name__ == "__main__":
    build_equinoxe_part1()