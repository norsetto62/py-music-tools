import time
import mido

mido.set_backend("mido.backends.pygame")

outputs = mido.get_output_names()
inputs = mido.get_input_names()
print("Porte MIDI OUT:", outputs)
print("Porte MIDI IN :", inputs)

# Seleziona esplicitamente la porta USB MIDI del Bespeco BMUSB100
port_name = "USB MIDI Interface" if "USB MIDI Interface" in outputs else None

if port_name:
    with mido.open_output(port_name) as out:
        print(f"Invio nota D4 (62) su: {port_name}")
        out.send(mido.Message("note_on", channel=0, note=62, velocity=90))
        time.sleep(1.0)
        out.send(mido.Message("note_off", channel=0, note=62, velocity=0))
    print("Test completato.")
else:
    print("Porta 'USB MIDI Interface' non trovata tra le porte di output.")