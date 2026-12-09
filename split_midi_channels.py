from collections import defaultdict
import mido


GM_INSTRUMENTS = [
    # 0-7: Piano
    "Acoustic Grand Piano",
    "Bright Acoustic Piano",
    "Electric Grand Piano",
    "Honky-tonk Piano",
    "Electric Piano 1",
    "Electric Piano 2",
    "Harpsichord",
    "Clav",

    # 8-15: Chromatic Percussion
    "Celesta",
    "Glockenspiel",
    "Music Box",
    "Vibraphone",
    "Marimba",
    "Xylophone",
    "Tubular Bells",
    "Dulcimer",

    # 16-23: Organ
    "Drawbar Organ",
    "Percussive Organ",
    "Rock Organ",
    "Church Organ",
    "Reed Organ",
    "Accordion",
    "Harmonica",
    "Tango Accordion",

    # 24-31: Guitar
    "Acoustic Guitar (nylon)",
    "Acoustic Guitar (steel)",
    "Electric Guitar (jazz)",
    "Electric Guitar (clean)",
    "Electric Guitar (muted)",
    "Overdriven Guitar",
    "Distortion Guitar",
    "Guitar Harmonics",

    # 32-39: Bass
    "Acoustic Bass",
    "Electric Bass (finger)",
    "Electric Bass (pick)",
    "Fretless Bass",
    "Slap Bass 1",
    "Slap Bass 2",
    "Synth Bass 1",
    "Synth Bass 2",

    # 40-47: Strings
    "Violin",
    "Viola",
    "Cello",
    "Contrabass",
    "Tremolo Strings",
    "Pizzicato Strings",
    "Orchestral Harp",
    "Timpani",

    # 48-55: Ensemble
    "String Ensemble 1",
    "String Ensemble 2",
    "SynthStrings 1",
    "SynthStrings 2",
    "Choir Aahs",
    "Voice Oohs",
    "Synth Voice",
    "Orchestra Hit",

    # 56-63: Brass
    "Trumpet",
    "Trombone",
    "Tuba",
    "Muted Trumpet",
    "French Horn",
    "Brass Section",
    "SynthBrass 1",
    "SynthBrass 2",

    # 64-71: Reed
    "Soprano Sax",
    "Alto Sax",
    "Tenor Sax",
    "Baritone Sax",
    "Oboe",
    "English Horn",
    "Bassoon",
    "Clarinet",

    # 72-79: Pipe
    "Piccolo",
    "Flute",
    "Recorder",
    "Pan Flute",
    "Blown Bottle",
    "Shakuhachi",
    "Whistle",
    "Ocarina",

    # 80-87: Synth Lead
    "Lead 1 (square)",
    "Lead 2 (sawtooth)",
    "Lead 3 (calliope)",
    "Lead 4 (chiff)",
    "Lead 5 (charang)",
    "Lead 6 (voice)",
    "Lead 7 (fifths)",
    "Lead 8 (bass + lead)",

    # 88-95: Synth Pad
    "Pad 1 (new age)",
    "Pad 2 (warm)",
    "Pad 3 (polysynth)",
    "Pad 4 (choir)",
    "Pad 5 (bowed)",
    "Pad 6 (metallic)",
    "Pad 7 (halo)",
    "Pad 8 (sweep)",

    # 96-103: Synth Effects
    "FX 1 (rain)",
    "FX 2 (soundtrack)",
    "FX 3 (crystal)",
    "FX 4 (atmosphere)",
    "FX 5 (brightness)",
    "FX 6 (goblins)",
    "FX 7 (echoes)",
    "FX 8 (sci-fi)",

    # 104-111: Ethnic
    "Sitar",
    "Banjo",
    "Shamisen",
    "Koto",
    "Kalimba",
    "Bagpipe",
    "Fiddle",
    "Shanai",

    # 112-119: Percussive
    "Tinkle Bell",
    "Agogo",
    "Steel Drums",
    "Woodblock",
    "Taiko Drum",
    "Melodic Tom",
    "Synth Drum",
    "Reverse Cymbal",

    # 120-127: Sound Effects
    "Guitar Fret Noise",
    "Breath Noise",
    "Seashore",
    "Bird Tweet",
    "Telephone Ring",
    "Helicopter",
    "Applause",
    "Gunshot",
]


def split_midi_by_channel(input_path, output_path):
    mid = mido.MidiFile(input_path)
    out_mid = mido.MidiFile(type=1, ticks_per_beat=mid.ticks_per_beat)
    
    meta_track = mido.MidiTrack()
    out_mid.tracks.append(meta_track)
    
    channel_events = defaultdict(list)
    channel_programs = {}
    meta_events = []

    # Parse messages across tracks using absolute tick timing
    for track in mid.tracks:
        abs_time = 0
        for msg in track:
            abs_time += msg.time
            if msg.is_meta and msg.type in ('set_tempo', 'time_signature', 'key_signature'):
                meta_events.append((abs_time, msg.copy(time=0)))
            elif hasattr(msg, 'channel'):
                channel_events[msg.channel].append((abs_time, msg.copy(time=0)))
                if msg.type == 'program_change' and msg.channel not in channel_programs:
                    channel_programs[msg.channel] = msg.program

    # Write global meta events to Track 0
    meta_events.sort(key=lambda x: x[0])
    last_time = 0
    for abs_time, msg in meta_events:
        msg.time = abs_time - last_time
        meta_track.append(msg)
        last_time = abs_time
    meta_track.append(mido.MetaMessage('end_of_track', time=0))

    # Separate tracks for each active channel with note events
    for ch in sorted(channel_events.keys()):
        if not any(m.type == 'note_on' for _, m in channel_events[ch]):
            continue

        new_track = mido.MidiTrack()
        inst_name = "GM Drums" if ch == 9 else GM_INSTRUMENTS[channel_programs.get(ch, 0)] if ch in channel_programs else "Instrument"
        track_label = f"Ch {ch + 1:02d} - {inst_name}"
        new_track.append(mido.MetaMessage('track_name', name=track_label, time=0))
        
        events = sorted(channel_events[ch], key=lambda x: x[0])
        last_time = 0
        for abs_time, msg in events:
            msg.time = abs_time - last_time
            new_track.append(msg)
            last_time = abs_time
            
        new_track.append(mido.MetaMessage('end_of_track', time=0))
        out_mid.tracks.append(new_track)
        print(f"Created track: {track_label} ({len(events)} events)")

    out_mid.save(output_path)
    print(f"\nSaved split MIDI to: {output_path}")

if __name__ == "__main__":
    split_midi_by_channel("C:\\Users\\cesar\\Music\\Oxygene-(Part-4)-1.mid", "Oxygene-(Part-4)-1.mid")
