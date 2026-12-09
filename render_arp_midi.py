import mido
from Arpeggiator import Arpeggiator


def build_arp_midi(
    filename="vangelis_bass_arp.mid",
    chord_progression=None,
    repeats=2,
    bpm=112,
    mode="UP",
    octaves=2,
    subdivision=4,        # 4 = sedicesimi (4 step per quarto), 2 = ottavi
    gate_ratio=0.65,
    transpose_semitones=-12,
    program=38,           # General MIDI: 38 = Synth Bass 1, 39 = Synth Bass 2, 81 = Lead Square
):
    if chord_progression is None:
        # Giro notturno stile Vangelis: Fmaj7 -> Em7 -> Dm7 -> Cmaj7 (4 quarti ciascuno)
        chord_progression = [
            ([53, 57, 60, 64], 4),  # Fmaj7 (F3, A3, C4, E4)
            ([52, 55, 59, 62], 4),  # Em7   (E3, G3, B3, D4)
            ([50, 53, 57, 60], 4),  # Dm7   (D3, F3, A3, C4)
            ([48, 52, 55, 59], 4),  # Cmaj7 (C3, E3, G3, B3)
        ]

    mid = mido.MidiFile(ticks_per_beat=480)
    track = mido.MidiTrack()
    mid.tracks.append(track)

    # Imposta tempo (BPM) e timbro General MIDI (Program Change)
    track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=0))
    if program is not None:
        track.append(mido.Message("program_change", program=program, time=0))

    arp = Arpeggiator()
    arp.mode = mode
    arp.octaves = octaves

    step_ticks = mid.ticks_per_beat // subdivision
    gate_ticks = max(1, int(step_ticks * gate_ratio))
    rest_ticks = step_ticks - gate_ticks

    for _ in range(repeats):
        for notes, beats in chord_progression:
            # Simula la pressione dell'accordo corrente
            arp.held_notes = list(notes)
            # (Opzionale) resetta l'indice a ogni cambio accordo per far partire l'arpeggio dalla tonica
            arp.step_index = 0

            total_steps = beats * subdivision
            for step in range(total_steps):
                raw_note, swing_delay = arp.next_step()
                if raw_note is not None:
                    midi_note = max(0, min(127, raw_note + transpose_semitones))
                    # Accentua leggermente il primo step di ogni quarto
                    vel = 110 if (step % subdivision == 0) else 88

                    track.append(mido.Message("note_on", note=midi_note, velocity=vel, time=0))
                    track.append(mido.Message("note_off", note=midi_note, velocity=0, time=gate_ticks))
                    if rest_ticks > 0:
                        # Avanzamento temporale tramite evento dummy o accumulo sul prossimo note_on
                        track.append(mido.Message("note_off", note=midi_note, velocity=0, time=rest_ticks))
                else:
                    track.append(mido.Message("note_off", note=0, velocity=0, time=step_ticks))

    track.append(mido.MetaMessage("end_of_track", time=0))
    mid.save(filename)
    print(f"File MIDI salvato: {filename} ({bpm} BPM, mode={mode}, octaves={octaves})")


if __name__ == "__main__":
    build_arp_midi(
        filename="markov.mid",
        repeats=4,
        bpm=110,
        mode="MARKOV",
        octaves=2,
        subdivision=4,
        gate_ratio=0.7,
        transpose_semitones=-12,
        program=38,  # Synth Bass 1
    )