import time
import mido
import pygame.midi
from pynput import keyboard

from Arpeggiator import Arpeggiator

mido.set_backend("mido.backends.pygame")
pygame.midi.init()

# 1. Mappa tasti per cambiare algoritmo (evitando tasti note A-K e W-U)
MODE_HOTKEYS = {
    keyboard.Key.f1: "UP",
    keyboard.Key.f2: "DOWN",
    keyboard.Key.f3: "UP_DOWN",
    keyboard.Key.f4: "ORDER",
    keyboard.Key.f5: "PEDAL_LOW",
    keyboard.Key.f6: "RANDOM",
}

MODES = ["UP", "DOWN", "UP_DOWN", "ORDER", "PEDAL_LOW", "RANDOM"]
mode_idx = 0

OCTAVE_KEYS = {
    "1": 1,
    "2": 2,
    "3": 3,
    "4": 4,
}

BASE_NOTE = 36  # C2: registro più adatto ai bassi rispetto a C3/C4

KEY_TO_MIDI = {
    "a": BASE_NOTE + 0,   # C
    "w": BASE_NOTE + 1,   # C#
    "s": BASE_NOTE + 2,   # D
    "e": BASE_NOTE + 3,   # D#
    "d": BASE_NOTE + 4,   # E
    "f": BASE_NOTE + 5,   # F
    "t": BASE_NOTE + 6,   # F#
    "g": BASE_NOTE + 7,   # G
    "y": BASE_NOTE + 8,   # G#
    "h": BASE_NOTE + 9,   # A
    "u": BASE_NOTE + 10,  # A#
    "j": BASE_NOTE + 11,  # B
    "k": BASE_NOTE + 12,  # C (+1 ottava)
}

arp = Arpeggiator()
arp.mode = MODES[mode_idx]
arp.octaves = 2

bpm = 125
step_sec = 60.0 / bpm / 4.0
gate_ratio = 0.6
transpose_semitones = -12  # -12 = -1 ottava, -24 = -2 ottave, 0 = nessuna trasposizione extra

# Flag condivisi per applicare le modifiche in modo sincronizzato nel loop principale
pending_mode_change = None
pending_octaves_change = None
pending_bpm_delta = 0
pending_transpose_delta = 0


def set_mode(new_mode):
    global pending_mode_change
    if new_mode in MODES and new_mode != arp.mode:
        pending_mode_change = new_mode


def set_octaves(new_octaves):
    global pending_octaves_change
    clamped = max(1, min(4, new_octaves))
    if clamped != arp.octaves:
        pending_octaves_change = clamped


def adjust_bpm(delta):
    global pending_bpm_delta
    pending_bpm_delta += delta


def adjust_transpose(delta):
    global pending_transpose_delta
    pending_transpose_delta += delta


def on_press(key):
    if key in MODE_HOTKEYS:
        set_mode(MODE_HOTKEYS[key])
        return
    try:
        k = key.char.lower()
        if k == "m":  # Tasto 'm' per ciclare in avanti tra tutti i modi
            next_i = (MODES.index(arp.mode) + 1) % len(MODES)
            set_mode(MODES[next_i])
        elif k in OCTAVE_KEYS:
            set_octaves(OCTAVE_KEYS[k])
        elif k == "[":
            set_octaves(arp.octaves - 1)
        elif k == "]":
            set_octaves(arp.octaves + 1)
        elif k in ("-", "_"):
            adjust_bpm(-5)
        elif k in ("=", "+"):
            adjust_bpm(5)
        elif k == ",":
            adjust_transpose(-12)
        elif k == ".":
            adjust_transpose(12)
        elif k in KEY_TO_MIDI:
            arp.note_on(KEY_TO_MIDI[k])
    except AttributeError:
        pass


def on_release(key):
    if key == keyboard.Key.esc:
        return False
    try:
        k = key.char.lower()
        if k in KEY_TO_MIDI:
            arp.note_off(KEY_TO_MIDI[k])
    except AttributeError:
        pass


out_name = [n for n in mido.get_output_names() if "PythonArp" in n or "IAC" in n][0]
outport = mido.open_output(out_name)
print("Using:", out_name)

listener = keyboard.Listener(on_press=on_press, on_release=on_release)
listener.start()

print("Note: A-S-D-F-G-H-J-K (diesis W-E-T-Y-U)")
print("Algo: F1-F6 o M | Ottave: 1-4 o [/] | BPM: -/+ | Registro (-12/+12 semitoni): ,/. | Esci: ESC")

active_note = None
gate_off = 0.0
next_step = time.perf_counter()

try:
    while listener.running:
        now = time.perf_counter()

        # Applica eventuale cambio algoritmo in modo sincronizzato con il loop MIDI
        if pending_mode_change is not None:
            if active_note is not None:
                outport.send(mido.Message("note_off", note=active_note, velocity=0))
                active_note = None
            arp.mode = pending_mode_change
            arp.step_index = 0
            pending_mode_change = None
            print(f"Algoritmo attivo: {arp.mode}")

        # Applica eventuale cambio estensione ottave
        if pending_octaves_change is not None:
            if active_note is not None:
                outport.send(mido.Message("note_off", note=active_note, velocity=0))
                active_note = None
            arp.octaves = pending_octaves_change
            arp.step_index = 0
            pending_octaves_change = None
            print(f"Ottave attive: {arp.octaves}")

        # Applica eventuale variazione di BPM
        if pending_bpm_delta != 0:
            new_bpm = max(40, min(240, bpm + pending_bpm_delta))
            pending_bpm_delta = 0
            if new_bpm != bpm:
                bpm = new_bpm
                step_sec = 60.0 / bpm / 4.0
                print(f"BPM attivo: {bpm}")

        # Applica eventuale trasposizione in ottave (-36..+36 semitoni)
        if pending_transpose_delta != 0:
            new_transpose = max(-36, min(36, transpose_semitones + pending_transpose_delta))
            pending_transpose_delta = 0
            if new_transpose != transpose_semitones:
                if active_note is not None:
                    outport.send(mido.Message("note_off", note=active_note, velocity=0))
                    active_note = None
                transpose_semitones = new_transpose
                print(f"Trasposizione attiva: {transpose_semitones:+d} semitoni")

        if active_note is not None and now >= gate_off:
            outport.send(mido.Message("note_off", note=active_note, velocity=0))
            active_note = None

        if now >= next_step:
            if active_note is not None:
                outport.send(mido.Message("note_off", note=active_note, velocity=0))
                active_note = None

            note = arp.next_note()
            if note is not None:
                midi_note = max(0, min(127, note + transpose_semitones))
                outport.send(mido.Message("note_on", note=midi_note, velocity=100))
                active_note = midi_note
                gate_off = now + (step_sec * gate_ratio)

            next_step += step_sec

        time.sleep(0.001)
finally:
    if active_note is not None:
        outport.send(mido.Message("note_off", note=active_note, velocity=0))
    try:
        outport.close()
    except Exception:
        pass
    pygame.midi.quit()