import curses
import pathlib
import sys
import time
from dataclasses import dataclass, field
import mido

mido.set_backend("mido.backends.pygame")

# --- 1. Lookup Tables & Constants ---

YAMAHA_4OP_RATIOS = [
    0.50, 0.71, 0.78, 0.87, 1.00, 1.41, 1.57, 1.73,
    2.00, 2.82, 3.00, 3.14, 3.46, 4.00, 4.24, 4.71,
    5.00, 5.19, 5.65, 6.00, 6.28, 6.92, 7.00, 7.07,
    7.85, 8.00, 8.48, 8.65, 9.00, 9.42, 9.89, 10.00,
    10.38, 10.99, 11.00, 11.30, 12.00, 12.11, 12.56, 12.72,
    13.00, 13.84, 14.00, 14.10, 14.13, 15.00, 15.55, 15.57,
    15.70, 16.96, 17.27, 17.30, 18.37, 18.84, 19.03, 19.78,
    20.41, 20.76, 21.20, 21.98, 22.49, 23.55, 24.22, 25.95,
]

WAVEFORM_NAMES = [
    "W1:Sine", "W2:AltSin", "W3:DblSin", "W4:SawSin",
    "W5:AltDbl", "W6:HlfAlt", "W7:TriHrm", "W8:RctSaw",
]

YS200_EFFECTS = [
    "00: Off", "01: Reverb 1", "02: Reverb 2", "03: Delay",
    "04: Stereo Echo", "05: Doubling 1", "06: Doubling 2", "07: Pan",
    "08: Dist+Rev", "09: Dist+Echo", "10: Dist+Pan",
]

ALGO_DIAGRAMS = [
    "1: [4]->[3]->[2]->(1)",
    "2: ([4]+[3])->[2]->(1)",
    "3: [4]->([3]+[2])->(1)",
    "4: ([4]->[3])+[2]->(1)",
    "5: ([4]->(3)) + ([2]->(1))",
    "6: [4]->((3)+(2)+(1))",
    "7: ([4]->(3)) + (2) + (1)",
    "8: (4) + (3) + (2) + (1) [Organ]",
]

OP_ORDER = ("OP4", "OP2", "OP3", "OP1")
OP_OFFSETS = {"OP4": 0, "OP2": 13, "OP3": 26, "OP1": 39}


def yamaha_checksum(payload: bytes | bytearray) -> int:
    return (~sum(payload) + 1) & 0x7F


def split_sysex_stream(raw: bytes) -> list[bytes]:
    packets, start = [], None
    for idx, b in enumerate(raw):
        if b == 0xF0:
            start = idx
        elif b == 0xF7 and start is not None:
            packets.append(raw[start : idx + 1])
            start = None
    return packets


def raw_sysex_to_mido(pkt: bytes) -> mido.Message:
    if len(pkt) < 2 or pkt[0] != 0xF0 or pkt[-1] != 0xF7:
        raise ValueError("Pacchetto SysEx non valido: mancano 0xF0 o 0xF7")
    return mido.Message("sysex", data=list(pkt[1:-1]))


# --- 2. Unified YS200 Voice Data Model ---

@dataclass
class OperatorExt:
    fixed_freq: bool = False
    fixed_range: int = 0
    fine_ratio: int = 0
    waveform: int = 0
    eg_shift: int = 0


@dataclass
class YS200Voice:
    vced: bytearray = field(default_factory=lambda: bytearray(93))
    aced_ops: dict[str, OperatorExt] = field(
        default_factory=lambda: {op: OperatorExt() for op in OP_ORDER}
    )
    aced_global: bytearray = field(default_factory=lambda: bytearray(3))
    aced2_data: bytearray = field(default_factory=lambda: bytearray(10))
    fx_params: bytearray = field(default_factory=lambda: bytearray(3))

    # Deliberately do not invent a default voice: the editor must start from
    # data received from the YS200 (or explicitly loaded from a SysEx file).

    @property
    def name(self) -> str:
        return self.vced[77:87].decode("ascii", errors="replace")

    @name.setter
    def name(self, val: str):
        self.vced[77:87] = val.ljust(10)[:10].encode("ascii", errors="replace")

    def build_vced_param_sysex(self, param_num: int, val: int) -> bytes:
        return bytes([0xF0, 0x43, 0x10, 0x12, param_num & 0x7F, val & 0x7F, 0xF7])

    def build_aced_param_sysex(self, param_num: int, val: int) -> bytes:
        return bytes([0xF0, 0x43, 0x10, 0x13, param_num & 0x7F, val & 0x7F, 0xF7])

    def build_bundle_packets(self) -> list[bytes]:
        # Yamaha YS200 additional voice data (ACED, ACED2, effects) + VCED.
        aced_pay = bytearray(23)
        for idx, op_name in enumerate(OP_ORDER):
            off, op = idx * 5, self.aced_ops[op_name]
            aced_pay[off : off + 5] = bytes([
                int(op.fixed_freq), op.fixed_range, op.fine_ratio, op.waveform, op.eg_shift
            ])
        aced_pay[20:23] = self.aced_global[:3]

        def universal_packet(header: bytes, payload: bytes) -> bytes:
            body = header + payload
            count = len(header) + len(payload)  # Yamaha count includes the 10-byte data name
            return (b"\xF0\x43\x00\x7E" + bytes([(count >> 7) & 0x7F, count & 0x7F])
                    + body + bytes([yamaha_checksum(body), 0xF7]))

        pkt_aced = universal_packet(b"LM  8976AE", bytes(aced_pay))
        pkt_aced2 = universal_packet(b"LM  8023AE", bytes(self.aced2_data[:10]))
        pkt_fx = universal_packet(b"LM  8036EF", bytes(self.fx_params[:3]))

        vced_data = bytes(self.vced[:93])
        pkt_vced = b"\xF0\x43\x00\x03\x00\x5D" + vced_data + bytes([yamaha_checksum(vced_data), 0xF7])
        return [pkt_aced, pkt_aced2, pkt_fx, pkt_vced]

    def save_syx(self, filepath: str):
        pkts = self.build_bundle_packets()
        pathlib.Path(filepath).write_bytes(b"".join(pkts))

    @classmethod
    def from_syx_file(cls, filepath: str) -> "YS200Voice":
        raw = pathlib.Path(filepath).read_bytes()
        voice = cls()
        for pkt in split_sysex_stream(raw):
            if len(pkt) == 101 and pkt[1] == 0x43 and pkt[3] == 0x03:
                voice.vced = bytearray(pkt[6:99])
            elif len(pkt) >= 18 and pkt[1] == 0x43 and pkt[3] == 0x7E:
                header = pkt[6:16]
                if header == b"LM  8976AE" and len(pkt) == 41:
                    pay = pkt[16:39]
                    for idx, op_name in enumerate(OP_ORDER):
                        off = idx * 5
                        voice.aced_ops[op_name] = OperatorExt(
                            bool(pay[off] & 1), pay[off + 1] & 7, pay[off + 2] & 15,
                            pay[off + 3] & 7, pay[off + 4] & 3
                        )
                    voice.aced_global = bytearray(pay[20:23])
                elif header == b"LM  8023AE" and len(pkt) == 28:
                    voice.aced2_data = bytearray(pkt[16:26])
                elif header == b"LM  8036EF" and len(pkt) == 21:
                    voice.fx_params = bytearray(pkt[16:19])
        return voice


# --- 3. Interactive Curses TUI ---

class YS200TUI:
    def __init__(self, stdscr, voice: YS200Voice, filepath: str,
                 port_name: str = "USB MIDI Interface", channel: int = 0):
        self.stdscr = stdscr
        self.voice = voice
        self.filepath = filepath
        self.port_name = port_name
        self.channel = max(0, min(15, channel))
        self.midi_out = None
        self.midi_in = None
        self.received_blocks = set()
        self.ready = False
        self.row = 0
        self.col = 0  # 0=Global/FX, 1..4=OP1..OP4
        self.last_sysex = "Waiting for live YS200 voice dump..."
        self.status_msg = f"Loaded: {filepath}"

        self._init_midi()
        if self.midi_in is not None and self.midi_out is not None:
            self._receive_current_voice()

        self.global_params = [
            ("Algorithm", 0, 7, lambda: self.voice.vced[52], self._set_vced(52), lambda v: ALGO_DIAGRAMS[v]),
            ("Feedback", 0, 7, lambda: self.voice.vced[53], self._set_vced(53), str),
            ("LFO Speed", 0, 99, lambda: self.voice.vced[54], self._set_vced(54), str),
            ("LFO Wave", 0, 3, lambda: self.voice.vced[59], self._set_vced(59), lambda v: ["Saw", "Sqr", "Tri", "S&H"][v]),
            ("Pitch Mod", 0, 99, lambda: self.voice.vced[56], self._set_vced(56), str),
            ("Amp Mod", 0, 99, lambda: self.voice.vced[57], self._set_vced(57), str),
            ("DSP Effect", 0, 10, lambda: self.voice.fx_params[0], self._set_fx(0), lambda v: YS200_EFFECTS[v]),
            ("FX Param 1", 0, 99, lambda: self.voice.fx_params[1], self._set_fx(1), str),
            ("FX Param 2", 0, 99, lambda: self.voice.fx_params[2], self._set_fx(2), str),
            ("ACED2 B0", 0, 0, lambda: self.voice.aced2_data[0], lambda _v: None, str),
        ]

        self.op_names = ["OP1", "OP2", "OP3", "OP4"]
        self.op_rows = [
            ("Output Lvl", 0, 99, "vced", 10, str),
            ("Coarse Rto", 0, 63, "vced", 11, lambda v: f"{YAMAHA_4OP_RATIOS[v]:.2f}"),
            ("Fine Ratio", 0, 15, "aced_fine", 0, lambda v: f"+{v:02d}"),
            ("Waveform", 0, 7, "aced_wave", 0, lambda v: WAVEFORM_NAMES[v]),
            ("Detune", 0, 6, "vced", 12, lambda v: f"{v - 3:+d}"),
            ("Attack AR", 0, 31, "vced", 0, str),
            ("Decay 1R", 0, 31, "vced", 1, str),
            ("Decay 1L", 0, 15, "vced", 4, str),
            ("Decay 2R", 0, 31, "vced", 2, str),
            ("Release RR", 0, 15, "vced", 3, str),
        ]

    def _init_midi(self):
        try:
            outputs = mido.get_output_names()
            inputs = mido.get_input_names()
            out_name = self.port_name if self.port_name in outputs else next(
                (n for n in outputs if "USB MIDI" in n), None
            )
            in_name = self.port_name if self.port_name in inputs else next(
                (n for n in inputs if "USB MIDI" in n), None
            )
            if out_name:
                self.midi_out = mido.open_output(out_name)
                self.port_name = out_name
            if in_name:
                self.midi_in = mido.open_input(in_name)
            if self.midi_out and self.midi_in:
                self.status_msg = f"MIDI IN/OUT: {in_name} / {out_name} | attendo il dump YS200"
            else:
                self.status_msg = (f"MIDI incompleto. IN disponibili: {inputs}; OUT disponibili: {outputs}")
        except Exception as exc:
            self.midi_out = None
            self.midi_in = None
            self.status_msg = f"MIDI error: {exc}"

    def _request_block(self, request_data: list[int], matcher, label: str, timeout: float = 1.5):
        if self.midi_in is None or self.midi_out is None:
            return None
        # Discard stale input before each request.
        for _ in self.midi_in.iter_pending():
            pass
        self.midi_out.send(mido.Message("sysex", data=request_data))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            msg = self.midi_in.poll()
            if msg is not None and msg.type == "sysex":
                data = bytes(msg.data)
                if matcher(data):
                    self.last_sysex = f"RX {label}: {len(data)} data bytes"
                    return data
            time.sleep(0.01)
        self.status_msg = f"Timeout: nessuna risposta per {label}"
        return None

    def _receive_current_voice(self):
        dev = 0x20 | self.channel
        vced = self._request_block(
            [0x43, dev, 0x03],
            lambda d: len(d) == 99 and d[0] == 0x43 and d[2] == 0x03 and d[4] == 0x5D,
            "VCED"
        )
        if vced is not None:
            self.voice.vced = bytearray(vced[5:98])
            self.received_blocks.add("VCED")

        def request_universal(header: bytes, label: str, payload_len: int):
            return self._request_block(
                [0x43, dev, 0x7E, *header],
                lambda d: (len(d) == 15 + payload_len + 1 and d[0] == 0x43
                           and d[2] == 0x7E and d[3] == 0 and d[4] == (10 + payload_len)
                           and d[5:15] == header),
                label
            )

        aced = request_universal(b"LM  8976AE", "ACED", 23)
        if aced is not None:
            pay = aced[15:38]
            for idx, op_name in enumerate(OP_ORDER):
                off = idx * 5
                self.voice.aced_ops[op_name] = OperatorExt(
                    bool(pay[off] & 1), pay[off + 1] & 7, pay[off + 2] & 15,
                    pay[off + 3] & 7, pay[off + 4] & 3
                )
            self.voice.aced_global = bytearray(pay[20:23])
            self.received_blocks.add("ACED")

        aced2 = request_universal(b"LM  8023AE", "ACED2", 10)
        if aced2 is not None:
            self.voice.aced2_data = bytearray(aced2[15:25])
            self.received_blocks.add("ACED2")

        fx = request_universal(b"LM  8036EF", "FX", 3)
        if fx is not None:
            self.voice.fx_params = bytearray(fx[15:18])
            self.received_blocks.add("FX")

        required = {"VCED", "ACED", "ACED2", "FX"}
        self.ready = required.issubset(self.received_blocks)
        if self.ready:
            self.status_msg = "Voce completa ricevuta dal YS200: modifica abilitata."
        else:
            missing = required - self.received_blocks
            self.status_msg = ("Dump incompleto; mancano: " + ", ".join(sorted(missing))
                               + ". Modifica disabilitata: verifica canale MIDI e SysEx.")

    def _send_sysex(self, pkt: bytes, prefix: str):
        hex_str = " ".join(f"{b:02X}" for b in pkt)
        self.last_sysex = f"{prefix}: {hex_str}"
        if self.midi_out is not None:
            try:
                self.midi_out.send(raw_sysex_to_mido(pkt))
            except Exception as exc:
                self.status_msg = f"TX error: {exc}"

    def _send_bundle(self):
        if self.midi_out is None or not {"VCED", "ACED", "ACED2", "FX"}.issubset(self.received_blocks):
            self.status_msg = "Bundle non inviato: prima occorre ricevere tutti i blocchi dal YS200."
            return
        try:
            for pkt in self.voice.build_bundle_packets():
                self.midi_out.send(raw_sysex_to_mido(pkt))
                time.sleep(0.03)
            self.status_msg = f"TX Bundle (ACED+ACED2+FX+VCED) inviato su {self.port_name}"
        except Exception as exc:
            self.status_msg = f"Bundle TX error: {exc}"

    def _play_test_note(self):
        if self.midi_out is None:
            self.status_msg = "Porta MIDI non aperta: impossibile inviare D4."
            return
        try:
            self.midi_out.send(mido.Message("note_on", channel=0, note=62, velocity=90))
            time.sleep(0.35)
            self.midi_out.send(mido.Message("note_off", channel=0, note=62, velocity=0))
            self.status_msg = f"Test note D4 (62) inviata su {self.port_name}"
        except Exception as exc:
            self.status_msg = f"Note TX error: {exc}"

    def _close_midi(self):
        for port_name in ("midi_in", "midi_out"):
            port = getattr(self, port_name, None)
            if port is not None:
                try:
                    port.close()
                except Exception:
                    pass
                setattr(self, port_name, None)

    def _safe_addstr(self, y: int, x: int, text: str, attr: int = 0):
        h, w = self.stdscr.getmaxyx()
        if 0 <= y < h and 0 <= x < w - 1:
            try:
                self.stdscr.addstr(y, x, text[: max(0, w - 1 - x)], attr)
            except curses.error:
                pass

    def _set_vced(self, idx: int):
        def setter(val: int):
            self.voice.vced[idx] = val
            pkt = self.voice.build_vced_param_sysex(idx, val)
            self._send_sysex(pkt, "TX VCED")
        return setter

    def _set_fx(self, idx: int):
        def setter(val: int):
            self.voice.fx_params[idx] = val
            self.last_sysex = f"FX[{idx}] = {val} modificato in memoria; premi 'b' per inviare il bundle"
        return setter

    def adjust_current(self, delta: int):
        if not self.ready:
            self.status_msg = "Modifica bloccata: prima ricevi correttamente la voce dal YS200."
            return
        if self.col == 0:
            _, lo, hi, getter, setter, _ = self.global_params[self.row]
            new_val = max(lo, min(hi, getter() + delta))
            setter(new_val)
        else:
            op_idx = self.col - 1
            op_name = self.op_names[op_idx]
            base = OP_OFFSETS[op_name]
            _, lo, hi, kind, rel, _ = self.op_rows[self.row]

            if kind == "vced":
                idx = base + rel
                new_val = max(lo, min(hi, self.voice.vced[idx] + delta))
                self.voice.vced[idx] = new_val
                pkt = self.voice.build_vced_param_sysex(idx, new_val)
                self._send_sysex(pkt, "TX VCED")
            elif kind == "aced_fine":
                op = self.voice.aced_ops[op_name]
                op.fine_ratio = max(lo, min(hi, op.fine_ratio + delta))
                aced_idx = OP_ORDER.index(op_name) * 5 + 2
                pkt = self.voice.build_aced_param_sysex(aced_idx, op.fine_ratio)
                self._send_sysex(pkt, "TX ACED")
            elif kind == "aced_wave":
                op = self.voice.aced_ops[op_name]
                op.waveform = max(lo, min(hi, op.waveform + delta))
                aced_idx = OP_ORDER.index(op_name) * 5 + 3
                pkt = self.voice.build_aced_param_sysex(aced_idx, op.waveform)
                self._send_sysex(pkt, "TX ACED")

    def rename_prompt(self):
        curses.echo()
        curses.curs_set(1)
        self._safe_addstr(1, 2, "Enter 10-char name: ")
        raw = self.stdscr.getstr(1, 22, 10).decode("ascii", errors="ignore")
        curses.noecho()
        curses.curs_set(0)
        if raw:
            self.voice.name = raw
            self.status_msg = f"Renamed patch to '{self.voice.name}'"

    def draw(self):
        self.stdscr.clear()
        h, w = self.stdscr.getmaxyx()

        # Header Bar
        title = f" YAMAHA YS200 FM EDITOR | Voice: [{self.voice.name}] | MIDI: {self.port_name} "
        self._safe_addstr(0, 0, title.ljust(max(0, w - 1)), curses.A_REVERSE)

        # Algorithm Diagram Banner
        algo_idx = min(len(ALGO_DIAGRAMS) - 1, max(0, self.voice.vced[52]))
        self._safe_addstr(2, 2, f"Routing: {ALGO_DIAGRAMS[algo_idx]}", curses.A_BOLD)

        # Column Headers
        self._safe_addstr(4, 2, "GLOBAL & DSP EFFECTS", curses.A_UNDERLINE)
        for i, op in enumerate(self.op_names):
            x = 38 + i * 16
            self._safe_addstr(4, x, op, curses.A_UNDERLINE)

        # Render 10 Parameter Rows (drawn once per row)
        for r in range(10):
            y = 6 + r

            # Column 0: Global / Effects (più largo per ALGO_DIAGRAMS e nomi effetto)
            g_name, _, _, g_get, _, g_fmt = self.global_params[r]
            val_str = g_fmt(g_get())
            text = f"{g_name:<9}: {val_str:<24}"
            attr0 = curses.A_REVERSE if (self.col == 0 and self.row == r) else curses.A_NORMAL
            self._safe_addstr(y, 2, text[:35], attr0)

            # Columns 1..4: Operators 1..4
            p_name, _, _, kind, rel, p_fmt = self.op_rows[r]
            for c_idx, op_name in enumerate(self.op_names):
                x = 38 + c_idx * 16
                base = OP_OFFSETS[op_name]
                if kind == "vced":
                    raw_v = self.voice.vced[base + rel]
                elif kind == "aced_fine":
                    raw_v = self.voice.aced_ops[op_name].fine_ratio
                else:
                    raw_v = self.voice.aced_ops[op_name].waveform
                cell = f"{p_name[:6]:<6}:{p_fmt(raw_v):<8}"
                attr_op = curses.A_REVERSE if (self.col == c_idx + 1 and self.row == r) else curses.A_NORMAL
                self._safe_addstr(y, x, cell[:15], attr_op)

        # Footer: Live SysEx Monitor & Keybindings
        if 17 < h:
            try:
                self.stdscr.hline(17, 0, "-", max(0, w - 1))
            except curses.error:
                pass
        self._safe_addstr(18, 2, self.last_sysex, curses.A_BOLD)
        self._safe_addstr(19, 2, f"Status: {self.status_msg}")
        controls = "[Arrows] Move  [+/-] Edit  [Shift+/-] +/-10  [t] Note D4  [b] Send Bundle  [n] Name  [s] Save  [q] Quit"
        self._safe_addstr(21, 2, controls, curses.A_DIM)
        self.stdscr.refresh()

    def run(self):
        curses.curs_set(0)
        try:
            while True:
                self.draw()
                key = self.stdscr.getch()
                if key in (ord("q"), ord("Q")):
                    break
                elif key == curses.KEY_UP:
                    self.row = (self.row - 1) % 10
                elif key == curses.KEY_DOWN:
                    self.row = (self.row + 1) % 10
                elif key == curses.KEY_LEFT:
                    self.col = (self.col - 1) % 5
                elif key == curses.KEY_RIGHT:
                    self.col = (self.col + 1) % 5
                elif key in (ord("="), ord("]")):
                    self.adjust_current(1)
                elif key in (ord("-"), ord("[")):
                    self.adjust_current(-1)
                elif key in (ord("+"), ord("}")):
                    self.adjust_current(10)
                elif key in (ord("_"), ord("{")):
                    self.adjust_current(-10)
                elif key in (ord("t"), ord("T")):
                    self._play_test_note()
                elif key in (ord("b"), ord("B")):
                    self._send_bundle()
                elif key in (ord("n"), ord("N")):
                    self.rename_prompt()
                elif key in (ord("s"), ord("S")):
                    if {"VCED", "ACED", "ACED2", "FX"}.issubset(self.received_blocks):
                        self.voice.save_syx(self.filepath)
                        self.status_msg = f"Bundle YS200 esportato ({sum(map(len, self.voice.build_bundle_packets()))} byte) -> {self.filepath}"
                    else:
                        self.status_msg = "Export bloccato: non sono stati ricevuti tutti i blocchi della voce."
        finally:
            self._close_midi()


def main():
    target_file = sys.argv[1] if len(sys.argv) > 1 else "ys200_tui_patch.syx"
    channel = int(sys.argv[2]) if len(sys.argv) > 2 else 0  # MIDI channel 1 by default
    if not 0 <= channel <= 15:
        raise SystemExit("Il canale MIDI deve essere compreso tra 0 e 15 (0 = canale 1).")
    # Start with an empty model. The live YS200 dump is the source of truth.
    voice = YS200Voice()
    curses.wrapper(lambda stdscr: YS200TUI(stdscr, voice, target_file,
                                           "USB MIDI Interface", channel).run())


if __name__ == "__main__":
    main()