import random


def generate_euclidean_pattern(pulses: int, steps: int) -> list[int]:
    """Genera un pattern ritmico euclideo di lunghezza `steps` con `pulses` impulsi."""
    if steps <= 0:
        return []
    pulses = max(0, min(pulses, steps))
    if pulses == 0:
        return [0] * steps
    if pulses == steps:
        return [1] * steps

    pattern = []
    counts = []
    remainders = []
    divisor = steps - pulses
    remainders.append(pulses)
    level = 0

    while True:
        counts.append(divisor // remainders[level])
        remainders.append(divisor % remainders[level])
        divisor = remainders[level]
        level += 1
        if remainders[level] <= 1:
            break
    counts.append(divisor)

    def build(lvl: int):
        if lvl == -1:
            pattern.append(0)
        elif lvl == -2:
            pattern.append(1)
        else:
            for _ in range(counts[lvl]):
                build(lvl - 1)
            if remainders[lvl] != 0:
                build(lvl - 2)

    build(level)
    first_one = pattern.index(1)
    return pattern[first_one:] + pattern[:first_one]


class Arpeggiator:
    def __init__(self):
        self.held_notes = []
        self.latched_notes = []
        self.active_keys = set()

        self.octaves = 2
        self.mode = "UP_DOWN"
        self.step_index = 0
        self.note_index = 0
        self._markov_idx = 0

        # Latch / Hold
        self.latch = False

        # Swing (0.0 = dritto, fino a 0.75 = shuffle marcato sui passi dispari)
        self.swing = 0.0

        # Euclidean gating
        self.euclidean_enabled = False
        self.euclidean_steps = 8
        self.euclidean_pulses = 5
        self.euclidean_rotation = 0
        self._euclidean_pattern = generate_euclidean_pattern(5, 8)

    def _reset_indices(self):
        self.step_index = 0
        self.note_index = 0
        self._markov_idx = 0

    def set_mode(self, new_mode: str):
        self.mode = new_mode
        self._reset_indices()

    def set_latch(self, enabled: bool):
        self.latch = enabled
        if not enabled:
            self.latched_notes = [n for n in self.latched_notes if n in self.active_keys]
            if not self.latched_notes:
                self._reset_indices()

    def note_on(self, note: int):
        if self.latch:
            if len(self.active_keys) == 0:
                self.latched_notes.clear()
                self._reset_indices()
            self.active_keys.add(note)
            if note not in self.latched_notes:
                self.latched_notes.append(note)
        else:
            self.active_keys.add(note)
            if note not in self.held_notes:
                self.held_notes.append(note)

    def note_off(self, note: int):
        self.active_keys.discard(note)
        if note in self.held_notes:
            self.held_notes.remove(note)

        if not self.latch and not self.held_notes:
            self._reset_indices()

    def clear(self):
        self.held_notes.clear()
        self.latched_notes.clear()
        self.active_keys.clear()
        self._reset_indices()

    def set_euclidean(self, pulses: int, steps: int, rotation: int = 0, enabled: bool = True):
        self.euclidean_steps = max(1, steps)
        self.euclidean_pulses = max(0, min(pulses, self.euclidean_steps))
        self.euclidean_rotation = rotation
        self.euclidean_enabled = enabled
        base_pat = generate_euclidean_pattern(self.euclidean_pulses, self.euclidean_steps)
        if base_pat:
            rot = rotation % len(base_pat)
            self._euclidean_pattern = base_pat[rot:] + base_pat[:rot]
        else:
            self._euclidean_pattern = []

    def is_gate_open(self, step: int) -> bool:
        if not self.euclidean_enabled or not self._euclidean_pattern:
            return True
        return self._euclidean_pattern[step % len(self._euclidean_pattern)] == 1

    def get_step_offset_seconds(self, step_duration: float) -> float:
        clamped_swing = max(0.0, min(0.75, self.swing))
        if self.step_index % 2 == 1 and clamped_swing > 0.0:
            return step_duration * clamped_swing
        return 0.0

    def get_expanded_pool(self) -> list[int]:
        source = self.latched_notes if self.latch else self.held_notes
        if not source:
            return []

        base = sorted(source) if self.mode != "ORDER" else list(source)
        pool = []
        for oct_idx in range(self.octaves):
            pool.extend([n + (12 * oct_idx) for n in base])
        return pool

    def _next_markov_index(self, pool_len: int) -> int:
        if pool_len <= 1:
            self._markov_idx = 0
            return 0

        curr = self._markov_idx % pool_len
        candidates = []
        weights = []

        # 1. Ripetizione stessa nota
        candidates.append(curr)
        weights.append(0.15)

        # 2. Passi vicini (-1 / +1)
        candidates.append((curr - 1) % pool_len)
        weights.append(0.30)
        candidates.append((curr + 1) % pool_len)
        weights.append(0.30)

        # 3. Salto più ampio: 1 ottava se il pool ha almeno 12 note, altrimenti +/- 2 indici
        if pool_len > 12:
            candidates.append((curr + 12) % pool_len)
            weights.append(0.125)
            candidates.append((curr - 12) % pool_len)
            weights.append(0.125)
        else:
            candidates.append((curr + 2) % pool_len)
            weights.append(0.125)
            candidates.append((curr - 2) % pool_len)
            weights.append(0.125)

        self._markov_idx = random.choices(candidates, weights=weights, k=1)[0]
        return self._markov_idx

    def next_step(self, step_duration: float = 0.125) -> tuple[int | None, float]:
        pool = self.get_expanded_pool()
        if not pool:
            self._reset_indices()
            return None, 0.0

        swing_delay = self.get_step_offset_seconds(step_duration)
        gate_open = self.is_gate_open(self.step_index)
        self.step_index += 1

        if not gate_open:
            return None, swing_delay

        if self.mode in ("UP", "ORDER"):
            note = pool[self.note_index % len(pool)]

        elif self.mode == "DOWN":
            rev = pool[::-1]
            note = rev[self.note_index % len(rev)]

        elif self.mode == "UP_DOWN":
            bounce_pool = pool + pool[-2:0:-1] if len(pool) > 1 else pool
            note = bounce_pool[self.note_index % len(bounce_pool)]

        elif self.mode == "PEDAL_LOW":
            if self.note_index % 2 == 0 or len(pool) == 1:
                note = pool[0]
            else:
                upper = pool[1:]
                note = upper[((self.note_index - 1) // 2) % len(upper)]

        elif self.mode == "RANDOM":
            note = random.choice(pool)

        elif self.mode == "MARKOV":
            idx = self._next_markov_index(len(pool))
            note = pool[idx]

        else:
            note = pool[self.note_index % len(pool)]

        self.note_index += 1
        return note, swing_delay