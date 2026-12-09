import mido
from Arpeggiator import Arpeggiator

MIDI_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

def midi_to_name(midi_num: int) -> str:
    octave = (midi_num // 12) - 1
    return f"{MIDI_NAMES[midi_num % 12]}{octave}"


def run_quick_test(mid_filename="markov_test.mid", bpm=118, steps=32):
    arp = Arpeggiator()
    arp.set_mode("MARKOV")
    arp.octaves = 2
    arp.set_euclidean(pulses=6, steps=8, enabled=False)  # Metti True per provare anche il gating euclideo

    # Accordo Cm7 (C3, Eb3, G3, Bb3)
    for n in [48, 51, 55, 58]:
        arp.note_on(n)

    mid = mido.MidiFile(ticks_per_beat=480)
    track = mido.MidiTrack()
    mid.tracks.append(track)
    track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=0))
    track.append(mido.Message("program_change", program=38, time=0))  # Synth Bass 1

    step_ticks = mid.ticks_per_beat // 4  # Sedicesimi
    gate_ticks = int(step_ticks * 0.6)
    rest_ticks = step_ticks - gate_ticks

    print(f"Modalità: {arp.mode} | Ottave: {arp.octaves} | BPM: {bpm}")
    for i in range(steps):
        note, _ = arp.next_step(60.0 / bpm / 4.0)
        if note is None:
            print(f"Step {i+1:02d}: [REST]")
            track.append(mido.Message("note_off", note=0, velocity=0, time=step_ticks))
        else:
            print(f"Step {i+1:02d}: {midi_to_name(note)} ({note})")
            track.append(mido.Message("note_on", note=note, velocity=98, time=0))
            track.append(mido.Message("note_off", note=note, velocity=0, time=gate_ticks))
            if rest_ticks > 0:
                track.append(mido.Message("note_off", note=note, velocity=0, time=rest_ticks))

    track.append(mido.MetaMessage("end_of_track", time=0))
    mid.save(mid_filename)
    print(f"\nSalvato {mid_filename} — puoi renderizzarlo con FluidSynth per sentirlo.")


if __name__ == "__main__":
    run_quick_test()