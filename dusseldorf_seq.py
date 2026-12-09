import mido


def build_dusseldorf_midi(
    filename="dusseldorf_motorik.mid",
    bpm=124,
    repeats=4,
    bass_program=38,      # GM 38 = Synth Bass 1 (più rotondo e analogico)
    pad_program=51,       # GM 51 = Synth Strings 2 (freddo, stile Solina / Kraftwerk)
):
    mid = mido.MidiFile(ticks_per_beat=480)
    subdivision = 4  # Griglia in sedicesimi (4 step per quarto)
    step_ticks = mid.ticks_per_beat // subdivision

    # Progressione fredda e monumentale (semitoni rispetto a Do):
    # Cm (4 battute) -> Ab (2 battute) -> Bb (2 battute)
    section_transpositions = [
        (0, 4),   # Do minore
        (-4, 2),  # La bemolle
        (-2, 2),  # Si bemolle
    ]

    # BASSO MOTORIK (16 step = 1 battuta):
    # Ottavi/sedicesimi ipnotici su tonica, quinta e ottava — zero saltelli "buffi", puro avanzamento meccanico
    BASS_ROOT = 36  # C2
    bass_pattern_16 = [
        (0,  0.55, 112),  # 1: Tonica
        (0,  0.40, 78),   # 2: Impulso ribattuto
        (12, 0.50, 102),  # 3: Ottava
        (0,  0.45, 85),   # 4: Tonica
        (7,  0.55, 105),  # 5: Quinta
        None,             # 6: Respiro
        (7,  0.45, 88),   # 7: Quinta
        (10, 0.45, 92),   # 8: Settima minore
        (0,  0.55, 110),  # 9: Tonica
        (0,  0.40, 78),   # 10: Impulso ribattuto
        (12, 0.50, 100),  # 11: Ottava
        (0,  0.45, 84),   # 12: Tonica
        (7,  0.55, 104),  # 13: Quinta
        None,             # 14: Respiro
        (5,  0.45, 88),   # 15: Quarta
        (7,  0.45, 92),   # 16: Quinta (rilancia il giro)
    ]

    # LINEA SOLISTA LENTA E SOLENNE (stile Trans-Europe Express / Radioactivity):
    # Registro medio-grave (C4 = 60), note lunghe e distese invece di blip veloci
    THEME_ROOT = 60  # C4
    # Ogni elemento: (offset_semitoni, durata_in_battute, velocity)
    solemn_theme = [
        (7,  2.0, 82),   # Sol4 tenuto per 2 battute
        (8,  1.0, 86),   # Lab4 (tensione drammatica)
        (7,  1.0, 80),   # Sol4
        (3,  2.0, 84),   # Mib4 tenuto per 2 battute (sull'accordo di Lab)
        (2,  2.0, 80),   # Re4 tenuto per 2 battute (sull'accordo di Sib)
    ]

    # 1. Traccia Basso (Canale 0)
    bass_track = mido.MidiTrack()
    mid.tracks.append(bass_track)
    bass_track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=0))
    bass_track.append(mido.Message("program_change", channel=0, program=bass_program, time=0))

    pending_rest = 0
    for _ in range(repeats):
        for root_shift, bars in section_transpositions:
            for step in range(bars * 16):
                event = bass_pattern_16[step % len(bass_pattern_16)]
                if event is None:
                    pending_rest += step_ticks
                else:
                    offset, gate, vel = event
                    note = max(0, min(127, BASS_ROOT + root_shift + offset))
                    on_t = max(1, int(step_ticks * gate))
                    off_t = step_ticks - on_t
                    bass_track.append(mido.Message("note_on", channel=0, note=note, velocity=vel, time=pending_rest))
                    bass_track.append(mido.Message("note_off", channel=0, note=note, velocity=0, time=on_t))
                    pending_rest = off_t
    bass_track.append(mido.MetaMessage("end_of_track", time=pending_rest))

    # 2. Traccia Tema/Strings Lento (Canale 1)
    theme_track = mido.MidiTrack()
    mid.tracks.append(theme_track)
    theme_track.append(mido.Message("program_change", channel=1, program=pad_program, time=0))

    bar_ticks = mid.ticks_per_beat * 4
    for _ in range(repeats):
        for offset, bars_dur, vel in solemn_theme:
            dur_ticks = int(bar_ticks * bars_dur)
            note = max(0, min(127, THEME_ROOT + offset))
            theme_track.append(mido.Message("note_on", channel=1, note=note, velocity=vel, time=0))
            theme_track.append(mido.Message("note_off", channel=1, note=note, velocity=0, time=dur_ticks))
    theme_track.append(mido.MetaMessage("end_of_track", time=0))

    mid.save(filename)
    print(f"Salvato {filename} ({bpm} BPM)")


if __name__ == "__main__":
    build_dusseldorf_midi()