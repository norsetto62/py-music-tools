import mido
from Arpeggiator import Arpeggiator

# Accordi in MIDI (ottava 3-4)
CHORDS = {
    "Fmaj7": [53, 57, 60, 64],  # F3, A3, C4, E4
    "Em7":   [52, 55, 59, 62],  # E3, G3, B3, D4
    "Dm7":   [50, 53, 57, 60],  # D3, F3, A3, C4
    "Cmaj7": [48, 52, 55, 59],  # C3, E3, G3, B3
}

BASS_ROOTS = {
    "Fmaj7": 41,  # F2
    "Em7":   40,  # E2
    "Dm7":   38,  # D2
    "Cmaj7": 36,  # C2
}

PROGRESSION = ["Fmaj7", "Em7", "Dm7", "Cmaj7"]


def build_euclid_markov_midi(
    filename="f_em_dm_c_euclid.mid",
    bpm=116,
    bars=8,
    pulses=5,
    steps=8,
    rotation=0,
    octaves=2,
):
    arp = Arpeggiator()
    arp.set_mode("MARKOV")
    arp.octaves = octaves
    arp.set_euclidean(pulses=pulses, steps=steps, rotation=rotation, enabled=True)

    mid = mido.MidiFile(ticks_per_beat=480)

    # Traccia 0: Arpeggio Markov + Euclideo (Canale 0)
    arp_track = mido.MidiTrack()
    mid.tracks.append(arp_track)
    arp_track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=0))
    arp_track.append(mido.Message("program_change", channel=0, program=81, time=0))  # Lead 2 (sawtooth)

    # Traccia 1: Fondamentali di basso a battuta (Canale 1)
    bass_track = mido.MidiTrack()
    mid.tracks.append(bass_track)
    bass_track.append(mido.Message("program_change", channel=1, program=38, time=0))  # Synth Bass 1

    step_ticks = mid.ticks_per_beat // 4  # Sedicesimi (120 tick)
    gate_ticks = int(step_ticks * 0.65)
    rest_ticks = step_ticks - gate_ticks
    step_sec = 60.0 / bpm / 4.0

    steps_per_bar = 8  # Ottavi/sedicesimi a misura; usa 16 per sedicesimi pieni
    pending_arp_rest = 0
    pending_bass_rest = 0

    for bar in range(bars):
        chord_name = PROGRESSION[bar % len(PROGRESSION)]
        chord_notes = CHORDS[chord_name]
        bass_note = BASS_ROOTS[chord_name]

        # Aggiorna le note attive dell'arpeggiatore per l'accordo corrente
        arp.clear()
        for n in chord_notes:
            arp.note_on(n)

        # Nota di basso all'inizio della battuta (durata: steps_per_bar passi)
        bar_ticks = step_ticks * steps_per_bar
        bass_gate = bar_ticks - step_ticks
        bass_track.append(
            mido.Message("note_on", channel=1, note=bass_note, velocity=95, time=pending_bass_rest)
        )
        bass_track.append(
            mido.Message("note_off", channel=1, note=bass_note, velocity=0, time=bass_gate)
        )
        pending_bass_rest = step_ticks

        for s in range(steps_per_bar):
            note, _ = arp.next_step(step_sec)
            if note is None:
                # Gate euclideo chiuso: accumula la durata del passo come pausa
                pending_arp_rest += step_ticks
            else:
                arp_track.append(
                    mido.Message("note_on", channel=0, note=note, velocity=92, time=pending_arp_rest)
                )
                arp_track.append(
                    mido.Message("note_off", channel=0, note=note, velocity=0, time=gate_ticks)
                )
                pending_arp_rest = rest_ticks

    if pending_arp_rest > 0:
        arp_track.append(mido.Message("note_off", channel=0, note=0, velocity=0, time=pending_arp_rest))
    if pending_bass_rest > 0:
        bass_track.append(mido.Message("note_off", channel=1, note=0, velocity=0, time=pending_bass_rest))

    arp_track.append(mido.MetaMessage("end_of_track", time=0))
    bass_track.append(mido.MetaMessage("end_of_track", time=0))

    mid.save(filename)
    print(f"Salvato {filename} ({bars} battute, E({pulses},{steps}) rot={rotation}, modo=MARKOV)")


if __name__ == "__main__":
    build_euclid_markov_midi(pulses=5, steps=8, rotation=0, octaves=2)