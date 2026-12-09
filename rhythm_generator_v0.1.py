import re
import random
import argparse
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import pretty_midi


# ============================================================
# Configuration
# ============================================================

VERSION = "0.1"

BPM = 120

DEFAULT_OUTPUT = "generated.mid"

HUMANIZE = 0.6
RANDOM_SEED = 42

FLUIDSYNTH = r"C:\Program Files\fluidsynth\bin\fluidsynth.exe"
SOUNDFONT = r"C:\Program Files\fluidsynth\sf\GeneralUser-GS.sf2"
FLUIDSYNTH_GAIN = 2.0


# ============================================================
# Data structures
# ============================================================

@dataclass
class ChordPart:
    chord: str
    beats: float
    start_beat: float


@dataclass
class Bar:
    number: int
    meter: tuple[int, int]
    groove: str | None
    chord_text: str
    chords: list[ChordPart] = field(default_factory=list)

    @property
    def length_beats(self):
        numerator, denominator = self.meter
        return numerator * (4.0 / denominator)


@dataclass
class Section:
    name: str
    attributes: list[str] = field(default_factory=list)
    bars: list[Bar] = field(default_factory=list)
    events: list[str] = field(default_factory=list)

    @property
    def meter(self):
        for attr in self.attributes:
            match = re.search(
                r"\b(\d+)\s*/\s*(\d+)\b",
                attr
            )

            if match:
                return (
                    int(match.group(1)),
                    int(match.group(2)),
                )

        return (4, 4)

    @property
    def groove(self):
        for attr in self.attributes:
            lower = attr.lower()

            # Explicit additive grouping.
            match = re.search(
                r"\b(\d+(?:\s*\+\s*\d+)+)\b",
                lower
            )

            if match:
                return re.sub(
                    r"\s+",
                    "",
                    match.group(1)
                )

            if "waltz" in lower:
                return "waltz"

            if "shuffle" in lower:
                return "shuffle"

            if "swing" in lower:
                return "swing"

        return None

    @property
    def no_drums(self):
        for attr in self.attributes:
            normalized = attr.lower().strip().replace("_", " ")

            if normalized in (
                "no drums",
                "drums off",
                "without drums",
            ):
                return True

        return False


# ============================================================
# Meter helpers
# ============================================================

def bar_length_beats(meter):
    numerator, denominator = meter

    return numerator * (
        4.0 / denominator
    )


def parse_grouping(groove):
    if not groove:
        return None

    parts = groove.split("+")

    try:
        return [float(x) for x in parts]
    except ValueError:
        return None


def get_groove_parts(meter, groove):
    numerator, denominator = meter

    grouping = parse_grouping(groove)

    if grouping:
        total_eighths = sum(grouping)

        # Additive groups normally refer to the numerator
        # when the denominator is 8, or directly to quarter
        # beats when the denominator is 4.
        if denominator == 8:
            expected = float(numerator)

            if abs(total_eighths - expected) < 0.001:
                return [
                    group * 0.5
                    for group in grouping
                ]

        elif denominator == 4:
            expected = float(numerator)

            if abs(total_eighths - expected) < 0.001:
                return grouping

    if (
        numerator == 6
        and denominator == 8
    ):
        return [1.5, 1.5]

    if (
        numerator == 3
        and denominator == 4
    ):
        return [3.0]

    return [
        bar_length_beats(meter)
    ]


# ============================================================
# Chord parsing
# ============================================================

def parse_chord_token(
    token,
    meter,
    groove
):
    bar_length = bar_length_beats(meter)

    parts = [
        part.strip()
        for part in token.split("|")
        if part.strip()
    ]

    if len(parts) == 1:
        return [
            ChordPart(
                chord=parts[0],
                beats=bar_length,
                start_beat=0.0,
            )
        ]

    groove_parts = get_groove_parts(
        meter,
        groove
    )

    if len(parts) == len(groove_parts):
        result = []
        start = 0.0

        for chord, duration in zip(
            parts,
            groove_parts
        ):
            result.append(
                ChordPart(
                    chord=chord,
                    beats=duration,
                    start_beat=start,
                )
            )

            start += duration

        return result

    duration = (
        bar_length /
        len(parts)
    )

    return [
        ChordPart(
            chord=chord,
            beats=duration,
            start_beat=i * duration,
        )
        for i, chord in enumerate(parts)
    ]


# ============================================================
# Song parser
# ============================================================

def parse_song(text):
    sections = []

    tokens = re.findall(
        r"\[([^\]]+)\]",
        text
    )

    current_section = None
    bar_number = 1

    for token in tokens:
        token = token.strip()

        if not token:
            continue

        if token.lower() == "end":
            break

        # ----------------------------------------------------
        # Section header
        # ----------------------------------------------------

        if "|" in token:
            parts = [
                p.strip()
                for p in token.split("|")
                if p.strip()
            ]

            is_section = any(
                (
                    "/" in p
                    or
                    "meter" in p.lower()
                    or
                    "time" in p.lower()
                    or
                    "groove" in p.lower()
                    or
                    "piano" in p.lower()
                    or
                    "bass" in p.lower()
                    or
                    "strings" in p.lower()
                    or
                    "band" in p.lower()
                    or
                    "choir" in p.lower()
                    or
                    "percussion" in p.lower()
                    or
                    "vocal" in p.lower()
                    or
                    "pad" in p.lower()
                )
                for p in parts[1:]
            )

            if is_section:
                current_section = Section(
                    name=parts[0],
                    attributes=parts[1:],
                )

                sections.append(
                    current_section
                )

                continue

        # ----------------------------------------------------
        # Special events
        # ----------------------------------------------------

        if token.lower() == "long pause":
            if current_section:
                current_section.events.append(
                    "long_pause"
                )

            continue

        if token.lower() == "fade out":
            if current_section:
                current_section.events.append(
                    "fade_out"
                )

            continue

        # ----------------------------------------------------
        # Chord / bar
        # ----------------------------------------------------

        if current_section is None:
            continue

        meter = current_section.meter
        groove = current_section.groove

        chords = parse_chord_token(
            token,
            meter,
            groove,
        )

        current_section.bars.append(
            Bar(
                number=bar_number,
                meter=meter,
                groove=groove,
                chord_text=token,
                chords=chords,
            )
        )

        bar_number += 1

    return sections


# ============================================================
# Debug: parsed song
# ============================================================

def print_song(sections):
    print()
    print("=" * 70)
    print("PARSED SONG")
    print("=" * 70)

    for section in sections:
        print()
        print(section.name)

        print(
            f"  Meter : "
            f"{section.meter[0]}/"
            f"{section.meter[1]}"
        )

        print(
            f"  Groove: "
            f"{section.groove or '-'}"
        )

        for bar in section.bars:
            print(
                f"  Bar {bar.number:02d}: "
                f"{bar.chord_text}"
            )

            for chord in bar.chords:
                print(
                    f"      "
                    f"{chord.start_beat:4.2f} → "
                    f"{chord.start_beat + chord.beats:4.2f} "
                    f"beats   "
                    f"{chord.chord}"
                )


# ============================================================
# Timeline data structures
# ============================================================

@dataclass
class TimelineChord:
    section: str
    bar_number: int
    chord: str

    start_beats: float
    end_beats: float

    start_seconds: float
    end_seconds: float


@dataclass
class TimelineBar:
    section: str
    bar_number: int

    meter: tuple[int, int]
    groove: str | None

    start_beats: float
    end_beats: float

    start_seconds: float
    end_seconds: float

    chords: list[TimelineChord] = field(
        default_factory=list
    )


@dataclass
class Timeline:
    bpm: float

    bars: list[TimelineBar] = field(
        default_factory=list
    )

    @property
    def duration_beats(self):
        if not self.bars:
            return 0.0

        return self.bars[-1].end_beats

    @property
    def duration_seconds(self):
        if not self.bars:
            return 0.0

        return self.bars[-1].end_seconds


# ============================================================
# Build timeline
# ============================================================

def build_timeline(
    sections,
    bpm
):
    seconds_per_beat = (
        60.0 / bpm
    )

    timeline = Timeline(
        bpm=bpm
    )

    current_beats = 0.0

    for section in sections:
        for bar in section.bars:
            bar_length = bar.length_beats

            bar_start = current_beats
            bar_end = (
                current_beats +
                bar_length
            )

            timeline_bar = TimelineBar(
                section=section.name,
                bar_number=bar.number,
                meter=bar.meter,
                groove=bar.groove,
                start_beats=bar_start,
                end_beats=bar_end,
                start_seconds=(
                    bar_start *
                    seconds_per_beat
                ),
                end_seconds=(
                    bar_end *
                    seconds_per_beat
                ),
            )

            for chord in bar.chords:
                chord_start = (
                    bar_start +
                    chord.start_beat
                )

                chord_end = (
                    chord_start +
                    chord.beats
                )

                timeline_bar.chords.append(
                    TimelineChord(
                        section=section.name,
                        bar_number=bar.number,
                        chord=chord.chord,
                        start_beats=chord_start,
                        end_beats=chord_end,
                        start_seconds=(
                            chord_start *
                            seconds_per_beat
                        ),
                        end_seconds=(
                            chord_end *
                            seconds_per_beat
                        ),
                    )
                )

            timeline.bars.append(
                timeline_bar
            )

            current_beats = bar_end

    return timeline


# ============================================================
# Timeline debug
# ============================================================

def print_timeline(timeline):
    print()
    print("=" * 80)
    print("TIMELINE")
    print("=" * 80)

    print(
        f"BPM: {timeline.bpm}"
    )

    print(
        f"Duration: "
        f"{timeline.duration_seconds:.3f} seconds"
    )

    print(
        f"Total beats: "
        f"{timeline.duration_beats:.3f}"
    )

    current_section = None

    for bar in timeline.bars:
        if bar.section != current_section:
            current_section = bar.section

            print()
            print(
                f"--- {current_section} ---"
            )

        numerator, denominator = bar.meter

        print(
            f"Bar {bar.bar_number:02d} "
            f"{numerator}/{denominator} "
            f"{bar.groove or '-':10s} "
            f"{bar.start_seconds:8.3f} → "
            f"{bar.end_seconds:8.3f} s"
        )

        for chord in bar.chords:
            print(
                f"    "
                f"{chord.start_seconds:8.3f} → "
                f"{chord.end_seconds:8.3f} s   "
                f"{chord.chord}"
            )


# ============================================================
# Section analysis
# ============================================================

def classify_section(section_name):
    name = section_name.lower()

    if "intro" in name:
        return "intro"

    if "verse" in name:
        return "verse"

    if "chorus" in name:
        return "chorus"

    if "outro" in name:
        return "outro"

    if "stop" in name:
        return "stop"

    return "other"


def calculate_section_energy(section):
    section_type = classify_section(
        section.name
    )

    energy = {
        "intro": 0.05,
        "verse": 0.40,
        "chorus": 0.80,
        "outro": 0.05,
        "stop": 0.0,
        "other": 0.50,
    }.get(
        section_type,
        0.50
    )

    attributes = " ".join(
        section.attributes
    ).lower()

    if "minimal" in attributes:
        energy -= 0.20

    if "sparse" in attributes:
        energy -= 0.20

    if "full band" in attributes:
        energy += 0.15

    if "big vocal" in attributes:
        energy += 0.05

    if "swelling" in attributes:
        energy += 0.05

    if "driving" in attributes:
        energy += 0.10

    if "percussion" in attributes:
        energy += 0.05

    if "piano only" in attributes:
        energy = min(
            energy,
            0.05
        )

    if "final chorus" in section.name.lower():
        energy = 1.0

    return max(
        0.0,
        min(1.0, energy)
    )


def section_family(section_name):
    name = section_name.lower().strip()

    name = re.sub(
        r"\d+$",
        "",
        name
    )

    return name.strip()


def calculate_phrase_level(
    section,
    occurrence
):
    base = calculate_section_energy(
        section
    )

    increase = min(
        0.20,
        occurrence * 0.08
    )

    return min(
        1.0,
        base + increase
    )


def analyze_sections(sections):
    occurrences = {}
    result = []

    for section in sections:
        family = section_family(
            section.name
        )

        occurrence = occurrences.get(
            family,
            0
        )

        occurrences[family] = (
            occurrence + 1
        )

        energy = calculate_phrase_level(
            section,
            occurrence
        )

        result.append({
            "section": section,
            "type": classify_section(
                section.name
            ),
            "family": family,
            "occurrence": occurrence + 1,
            "energy": energy,
        })

    return result


def print_section_analysis(analysis):
    print()
    print("=" * 80)
    print("SECTION ANALYSIS")
    print("=" * 80)

    for item in analysis:
        print(
            f"{item['section'].name:20s} "
            f"type={item['type']:8s} "
            f"occurrence="
            f"{item['occurrence']} "
            f"energy="
            f"{item['energy']:.2f}"
        )


# ============================================================
# Drum MIDI
# ============================================================

KICK = 36
SNARE = 38
CLOSED_HAT = 42
OPEN_HAT = 46
RIDE = 51


def humanize_timing(
    amount,
    instrument
):
    limits_ms = {
        "kick": 6.0,
        "snare": 9.0,
        "hat": 12.0,
        "ride": 10.0,
    }

    limit = limits_ms.get(
        instrument,
        10.0
    )

    amount = max(
        0.0,
        min(1.0, amount)
    )

    offset_ms = random.uniform(
        -limit,
        limit
    ) * amount

    return offset_ms / 1000.0


def humanize_velocity(
    velocity,
    amount,
    instrument
):
    limits = {
        "kick": 7,
        "snare": 10,
        "hat": 12,
        "ride": 8,
    }

    limit = limits.get(
        instrument,
        8
    )

    variation = random.randint(
        -limit,
        limit
    )

    variation = int(
        variation * amount
    )

    return max(
        1,
        min(
            127,
            velocity + variation
        )
    )


def add_drum_note(
    drums,
    pitch,
    start_seconds,
    duration,
    velocity,
    instrument,
    humanize=0.0,
):
    timing_offset = (
        humanize_timing(
            humanize,
            instrument
        )
    )

    velocity = (
        humanize_velocity(
            velocity,
            humanize,
            instrument
        )
    )

    start = max(
        0.0,
        start_seconds +
        timing_offset
    )

    drums.notes.append(
        pretty_midi.Note(
            velocity=velocity,
            pitch=pitch,
            start=start,
            end=start + duration,
        )
    )


# ============================================================
# Generic additive groove helpers
# ============================================================

def eighth_positions_for_bar(bar):
    numerator, denominator = bar.meter

    if denominator != 8:
        return []

    return [
        i * 0.5
        for i in range(numerator)
    ]


def group_boundaries_beat_positions(bar):
    grouping = parse_grouping(
        bar.groove
    )

    if not grouping:
        return []

    positions = []
    current = 0.0

    for group in grouping:
        positions.append(current)

        if bar.meter[1] == 8:
            current += group * 0.5
        else:
            current += group

    return positions


# ============================================================
# 4/4 groove
# ============================================================

def groove_4_4(
    bar,
    drums,
    humanize,
    bpm,
    energy=0.5,
):
    beat = 60.0 / bpm
    start = bar.start_seconds

    kick_beats = [
        0.0,
        2.0,
    ]

    if energy > 0.35:
        if random.random() < energy:
            kick_beats.append(1.5)

    if energy > 0.60:
        if random.random() < energy:
            kick_beats.append(3.5)

    if energy > 0.80:
        if random.random() < energy:
            kick_beats.append(2.5)

    for position in kick_beats:
        add_drum_note(
            drums,
            KICK,
            start + position * beat,
            0.08,
            108,
            "kick",
            humanize,
        )

    for position in [1.0, 3.0]:
        add_drum_note(
            drums,
            SNARE,
            start + position * beat,
            0.08,
            100,
            "snare",
            humanize,
        )

    for i in range(8):
        position = i * 0.5

        if i % 2 == 0:
            velocity = (
                65 +
                int(energy * 20)
            )
        else:
            velocity = (
                45 +
                int(energy * 15)
            )

        add_drum_note(
            drums,
            CLOSED_HAT,
            start + position * beat,
            0.05,
            velocity,
            "hat",
            humanize,
        )


# ============================================================
# 3/4 groove
# ============================================================

def groove_3_4(
    bar,
    drums,
    humanize,
    bpm,
    energy=0.5,
):
    beat = 60.0 / bpm
    start = bar.start_seconds

    add_drum_note(
        drums,
        KICK,
        start,
        0.08,
        108,
        "kick",
        humanize,
    )

    add_drum_note(
        drums,
        SNARE,
        start + 1.0 * beat,
        0.08,
        88 + int(energy * 15),
        "snare",
        humanize,
    )

    for i in range(6):
        position = i * 0.5

        velocity = (
            68 if i % 2 == 0
            else 48
        )

        add_drum_note(
            drums,
            CLOSED_HAT,
            start + position * beat,
            0.05,
            velocity,
            "hat",
            humanize,
        )


# ============================================================
# 5/4 3+2 groove
# ============================================================

def groove_5_4_3_2(
    bar,
    drums,
    humanize,
    bpm,
    energy=0.5,
):
    beat = 60.0 / bpm
    start = bar.start_seconds

    kick_beats = [
        0.0,
        3.0,
    ]

    if energy > 0.45:
        if random.random() < energy:
            kick_beats.append(2.0)

    if energy > 0.70:
        if random.random() < energy:
            kick_beats.append(4.0)

    for position in kick_beats:
        add_drum_note(
            drums,
            KICK,
            start + position * beat,
            0.08,
            110,
            "kick",
            humanize,
        )

    add_drum_note(
        drums,
        SNARE,
        start + 3.0 * beat,
        0.08,
        90 + int(energy * 20),
        "snare",
        humanize,
    )

    if random.random() < (
        0.20 + energy * 0.25
    ):
        add_drum_note(
            drums,
            SNARE,
            start + 1.0 * beat,
            0.06,
            72,
            "snare",
            humanize,
        )

    for i in range(10):
        position = i * 0.5

        if i in [0, 6]:
            velocity = 78
        elif i % 2 == 0:
            velocity = 68
        else:
            velocity = 52

        velocity += int(
            energy * 10
        )

        add_drum_note(
            drums,
            CLOSED_HAT,
            start + position * beat,
            0.05,
            velocity,
            "hat",
            humanize,
        )


# ============================================================
# 6/8 groove
# ============================================================

def groove_6_8(
    bar,
    drums,
    humanize,
    bpm,
    energy=0.5,
):
    beat = 60.0 / bpm
    start = bar.start_seconds

    kick_positions = [0.0]

    if energy > 0.30:
        kick_positions.append(1.5)

    for position in kick_positions:
        add_drum_note(
            drums,
            KICK,
            start + position * beat,
            0.08,
            100 + int(energy * 15),
            "kick",
            humanize,
        )

    add_drum_note(
        drums,
        SNARE,
        start + 1.5 * beat,
        0.08,
        98 + int(energy * 10),
        "snare",
        humanize,
    )

    for i in range(6):
        position = i * 0.5

        if i in [0, 3]:
            velocity = (
                70 +
                int(energy * 15)
            )
        else:
            velocity = (
                48 +
                int(energy * 10)
            )

        add_drum_note(
            drums,
            CLOSED_HAT,
            start + position * beat,
            0.05,
            velocity,
            "hat",
            humanize,
        )


# ============================================================
# Generic 7/8 groove
# ============================================================

def groove_7_8(
    bar,
    drums,
    humanize,
    bpm,
    energy=0.5,
):
    beat = 60.0 / bpm
    start = bar.start_seconds

    boundaries = group_boundaries_beat_positions(bar)

    if not boundaries:
        boundaries = [0.0, 1.0, 2.0]

    for i, position in enumerate(boundaries):
        add_drum_note(
            drums,
            KICK,
            start + position * beat,
            0.08,
            105 if i == 0 else 92,
            "kick",
            humanize,
        )

    # A backbeat-like accent near the end.
    add_drum_note(
        drums,
        SNARE,
        start + 2.5 * beat,
        0.08,
        90 + int(energy * 15),
        "snare",
        humanize,
    )

    for i in range(7):
        position = i * 0.5

        velocity = (
            72 if i in boundaries
            else 50
        )

        add_drum_note(
            drums,
            CLOSED_HAT,
            start + position * beat,
            0.05,
            velocity,
            "hat",
            humanize,
        )


# ============================================================
# Generic 11/8 groove
# ============================================================

def groove_11_8(
    bar,
    drums,
    humanize,
    bpm,
    energy=0.5,
):
    beat = 60.0 / bpm
    start = bar.start_seconds

    boundaries = group_boundaries_beat_positions(bar)

    if not boundaries:
        boundaries = [
            0.0,
            1.5,
            3.0,
            4.5,
        ]

    for i, position in enumerate(boundaries):
        add_drum_note(
            drums,
            KICK,
            start + position * beat,
            0.08,
            108 if i == 0 else 88,
            "kick",
            humanize,
        )

    # A useful secondary accent.
    if len(boundaries) >= 2:
        add_drum_note(
            drums,
            SNARE,
            start + boundaries[-1] * beat,
            0.08,
            92 + int(energy * 10),
            "snare",
            humanize,
        )

    for i in range(11):
        position = i * 0.5

        velocity = (
            72 if i in [
                int(x * 2)
                for x in boundaries
            ]
            else 48
        )

        add_drum_note(
            drums,
            CLOSED_HAT,
            start + position * beat,
            0.05,
            velocity,
            "hat",
            humanize,
        )


# ============================================================
# Generic fallback groove
# ============================================================

def groove_generic(
    bar,
    drums,
    humanize,
    bpm,
    energy=0.5,
):
    beat = 60.0 / bpm
    start = bar.start_seconds

    numerator, denominator = bar.meter

    length = bar.length_beats

    # One kick at the beginning.
    add_drum_note(
        drums,
        KICK,
        start,
        0.08,
        105,
        "kick",
        humanize,
    )

    # Add a secondary accent approximately halfway through.
    if length >= 2.0:
        add_drum_note(
            drums,
            SNARE,
            start + length / 2.0 * beat,
            0.08,
            90 + int(energy * 15),
            "snare",
            humanize,
        )

    # Eighth-note pulse where practical.
    count = int(round(length * 2))

    for i in range(count):
        position = i * 0.5

        velocity = (
            68 if i % 2 == 0
            else 48
        )

        add_drum_note(
            drums,
            CLOSED_HAT,
            start + position * beat,
            0.05,
            velocity,
            "hat",
            humanize,
        )


# ============================================================
# Arrange drums
# ============================================================

def arrange_drums(
    timeline,
    sections,
    humanize=0.0,
):
    random.seed(RANDOM_SEED)

    drums = pretty_midi.Instrument(
        program=0,
        is_drum=True,
        name="Drums",
    )

    analysis = analyze_sections(
        sections
    )

    print_section_analysis(
        analysis
    )

    section_info = {
        item["section"].name: item
        for item in analysis
    }

    for bar in timeline.bars:
        info = section_info[
            bar.section
        ]

        energy = info["energy"]

        # A section can explicitly disable drums, e.g.
        # [Intro |4/4 meter | sparse | no drums]
        if info["section"].no_drums:
            continue

        numerator, denominator = bar.meter

        if (
            numerator == 4
            and denominator == 4
        ):
            groove_4_4(
                bar,
                drums,
                humanize,
                timeline.bpm,
                energy,
            )

        elif (
            numerator == 3
            and denominator == 4
        ):
            groove_3_4(
                bar,
                drums,
                humanize,
                timeline.bpm,
                energy,
            )

        elif (
            numerator == 5
            and denominator == 4
            and bar.groove in ("3+2", "2+3")
        ):
            # Current implementation uses the same
            # five-beat pulse; the grouping is retained
            # in the timeline and chord engine.
            groove_5_4_3_2(
                bar,
                drums,
                humanize,
                timeline.bpm,
                energy,
            )

        elif (
            numerator == 6
            and denominator == 8
        ):
            groove_6_8(
                bar,
                drums,
                humanize,
                timeline.bpm,
                energy,
            )

        elif (
            numerator == 7
            and denominator == 8
        ):
            groove_7_8(
                bar,
                drums,
                humanize,
                timeline.bpm,
                energy,
            )

        elif (
            numerator == 11
            and denominator == 8
        ):
            groove_11_8(
                bar,
                drums,
                humanize,
                timeline.bpm,
                energy,
            )

        else:
            groove_generic(
                bar,
                drums,
                humanize,
                timeline.bpm,
                energy,
            )

    return drums


# ============================================================
# Chord engine
# ============================================================

NOTE_NAMES = {
    "C": 0,
    "C#": 1,
    "Db": 1,
    "D": 2,
    "D#": 3,
    "Eb": 3,
    "E": 4,
    "F": 5,
    "F#": 6,
    "Gb": 6,
    "G": 7,
    "G#": 8,
    "Ab": 8,
    "A": 9,
    "A#": 10,
    "Bb": 10,
    "B": 11,
}


def parse_chord_name(chord_name):
    """
    Convert a chord symbol into:

        root MIDI pitch class
        interval list
        optional bass MIDI pitch class

    Examples:

        Dm(add9)
        G5
        G/A
        Gm11
        Gadd11
        Gadd#11
        Gm(Maj7)
        G7#11
    """

    chord_name = chord_name.strip()

    # --------------------------------------------------------
    # Slash chord
    # --------------------------------------------------------

    bass_name = None

    slash_match = re.match(
        r"^(.+?)/([A-Ga-g][#b]?)$",
        chord_name
    )

    if slash_match:
        chord_name = slash_match.group(1)
        bass_name = (
            slash_match.group(2)[0].upper()
            +
            slash_match.group(2)[1:]
        )

    match = re.match(
        r"^([A-Ga-g])([#b]?)(.*)$",
        chord_name
    )

    if not match:
        raise ValueError(
            f"Cannot parse chord: "
            f"{chord_name}"
        )

    root_name = (
        match.group(1).upper()
        +
        match.group(2)
    )

    suffix = match.group(3).lower()

    if root_name not in NOTE_NAMES:
        raise ValueError(
            f"Unknown chord root: "
            f"{root_name}"
        )

    root = NOTE_NAMES[
        root_name
    ]

    # --------------------------------------------------------
    # Basic triad
    # --------------------------------------------------------

    if suffix.startswith("dim"):
        intervals = [
            0, 3, 6
        ]

    elif (
        suffix.startswith("aug")
        or
        "+" in suffix
    ):
        intervals = [
            0, 4, 8
        ]

    elif (
        suffix.startswith("m")
        and
        not suffix.startswith("maj")
    ):
        intervals = [
            0, 3, 7
        ]

    else:
        intervals = [
            0, 4, 7
        ]

    # --------------------------------------------------------
    # Power chord
    # --------------------------------------------------------

    if (
        suffix == "5"
        or
        suffix.startswith("5")
    ):
        intervals = [
            0, 7
        ]

    # --------------------------------------------------------
    # Suspended chords
    # --------------------------------------------------------

    if "sus2" in suffix:
        intervals = [
            0, 2, 7
        ]

    elif "sus4" in suffix:
        intervals = [
            0, 5, 7
        ]

    # --------------------------------------------------------
    # Minor-major 7
    # --------------------------------------------------------

    if (
        "m(maj7)" in suffix
        or
        "mmaj7" in suffix
        or
        "minmaj7" in suffix
        or
        "minormajor7" in suffix
    ):
        intervals = [
            0, 3, 7, 11
        ]

    # --------------------------------------------------------
    # 6
    # --------------------------------------------------------

    if re.search(
        r"(^|[^0-9])6($|[^0-9])",
        suffix
    ):
        intervals.append(9)

    # --------------------------------------------------------
    # 7
    # --------------------------------------------------------

    if "maj7" in suffix:
        intervals.append(11)

    elif "dim7" in suffix:
        intervals.append(9)

    elif "7" in suffix:
        intervals.append(10)

    # --------------------------------------------------------
    # 9
    # --------------------------------------------------------

    if "add9" in suffix:
        intervals.append(14)

    elif re.search(
        r"(^|[^0-9])9($|[^0-9])",
        suffix
    ):
        intervals.append(14)

        if 10 not in intervals:
            intervals.append(10)

    # --------------------------------------------------------
    # 11
    # --------------------------------------------------------

    if "add11" in suffix:
        intervals.append(17)

    elif re.search(
        r"(^|[^0-9])11($|[^0-9])",
        suffix
    ):
        intervals.append(17)

        # A plain dominant 11 normally includes b7.
        if 10 not in intervals:
            intervals.append(10)

    # --------------------------------------------------------
    # Sharp 11
    # --------------------------------------------------------

    if (
        "add#11" in suffix
        or
        "#11" in suffix
    ):
        intervals.append(18)

    # --------------------------------------------------------
    # 13
    # --------------------------------------------------------

    if re.search(
        r"(^|[^0-9])13($|[^0-9])",
        suffix
    ):
        intervals.append(21)

        if 10 not in intervals:
            intervals.append(10)

    # --------------------------------------------------------
    # Remove duplicates
    # --------------------------------------------------------

    intervals = sorted(
        set(intervals)
    )

    bass = (
        NOTE_NAMES[bass_name]
        if bass_name is not None
        else root
    )

    return root, intervals, bass


def chord_voicing(
    chord_name,
    octave=3
):
    """
    Create a practical chord voicing.

    Returns:

        chord notes
        bass pitch class
    """

    root, intervals, bass = (
        parse_chord_name(
            chord_name
        )
    )

    base = (
        12 * (octave + 1)
        + root
    )

    notes = [
        base + interval
        for interval in intervals
    ]

    # Avoid excessively wide voicings.
    while (
        len(notes) >= 2
        and
        notes[-1] - notes[0] > 19
    ):
        notes[-1] -= 12
        notes.sort()

    return notes, bass


def add_chord_notes(
    instrument,
    chord,
    start,
    end,
    velocity=75,
):
    notes, bass_pc = chord_voicing(
        chord,
        octave=3
    )

    # Add a low bass/root note.
    bass_pitch = (
        12 * 2 +
        bass_pc
    )

    instrument.notes.append(
        pretty_midi.Note(
            velocity=max(
                1,
                velocity - 10
            ),
            pitch=bass_pitch,
            start=start,
            end=end,
        )
    )

    for pitch in notes:
        instrument.notes.append(
            pretty_midi.Note(
                velocity=velocity,
                pitch=pitch,
                start=start,
                end=end,
            )
        )


# ============================================================
# Arrange chords
# ============================================================

def arrange_chords(timeline):
    piano = pretty_midi.Instrument(
        program=0,
        is_drum=False,
        name="Chords",
    )

    for bar in timeline.bars:
        for chord in bar.chords:
            try:
                add_chord_notes(
                    piano,
                    chord.chord,
                    chord.start_seconds,
                    chord.end_seconds,
                    velocity=72,
                )

            except ValueError as error:
                print(
                    f"WARNING: {error}"
                )

    return piano


# ============================================================
# Song
# ============================================================

SONG = """
[Verse 1 |5/4 meter | 3+2 groove]
[Bm|Bm/A] [Gmaj7|G6] [Em9|Em] [F#7|F#7/A]
[Bm|Bm/A] [Gmaj7|G6] [Em9|Em] [F#7|F#7/A]

[Pre-Chorus]
[G|A]

[Chorus]
[D|D/F#] [A|Asus4] [Bm|A] [G]

[Verse 3]
[Bm|Bm/A] [Gmaj7|G6] [Em9|Em] [F#7|F#7/A]
[Bm|Bm/A] [Gmaj7|G6] [Em9|Em] [F#7|F#7/A]

[Verse 4]
[Bm|Bm/A] [Gmaj7|G6] [Em9|Em] [F#7|F#7/A]
[Bm|Bm/A] [Gmaj7|G6] [Em9|Em] [F#7|F#7/A]

[Chorus]
[D|D/F#] [A|Asus4] [Bm|A] [G]

[Outro]
[Gmaj7|G6] [Em9|Em] [Bm] [Bm]
[End]
"""


# ============================================================
# FluidSynth
# ============================================================

def render_wav_with_fluidsynth(
    midi_path,
    wav_path,
    fluidsynth_path=FLUIDSYNTH,
    soundfont_path=SOUNDFONT,
    gain=FLUIDSYNTH_GAIN,
):
    fluidsynth = Path(
        fluidsynth_path
    )

    soundfont = Path(
        soundfont_path
    )

    if not fluidsynth.exists():
        raise FileNotFoundError(
            "FluidSynth executable not found:\n"
            f"{fluidsynth}"
        )

    if not soundfont.exists():
        raise FileNotFoundError(
            "SoundFont not found:\n"
            f"{soundfont}"
        )

    command = [
        str(fluidsynth),
        "-ni",
        "-g",
        str(gain),
        "-F",
        str(wav_path),
        "-T",
        "wav",
        str(soundfont),
        str(midi_path),
    ]

    print()
    print("Rendering WAV with FluidSynth...")
    print(
        f"  FluidSynth : {fluidsynth}"
    )
    print(
        f"  SoundFont  : {soundfont}"
    )
    print(
        f"  Gain       : {gain}"
    )

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr)

        raise RuntimeError(
            "FluidSynth rendering failed."
        )

    if not Path(wav_path).exists():
        raise RuntimeError(
            "FluidSynth reported success, "
            "but the WAV file was not created."
        )

    print(
        f"WAV         : {wav_path}"
    )


# ============================================================
# CLI
# ============================================================

def parse_args():
    parser = argparse.ArgumentParser(
        description=(
            f"Rhythm Generator v{VERSION}: generate drum/chord MIDI "
            "and optionally render it with FluidSynth."
        )
    )

    parser.add_argument(
        "input",
        nargs="?",
        help=(
            "Optional .song input file. If supplied, the same base name "
            "is used for the .mid and .wav outputs."
        ),
    )

    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {VERSION}",
    )

    parser.add_argument(
        "--chords",
        action="store_true",
        help="Generate piano chord track."
    )

    parser.add_argument(
        "--no-drums",
        action="store_true",
        help="Do not generate drums."
    )

    parser.add_argument(
        "--humanize",
        type=float,
        default=HUMANIZE,
        help=(
            "Drum humanization 0.0-1.0 "
            f"(default: {HUMANIZE})"
        )
    )

    parser.add_argument(
        "--bpm",
        type=float,
        default=BPM,
        help=(
            f"Tempo in BPM "
            f"(default: {BPM})"
        )
    )

    parser.add_argument(
        "--format",
        choices=[
            "midi",
            "wav",
            "both",
        ],
        default=None,
        help=(
            "Output format: midi, wav, or both. "
            "Default: midi without a .song input; both with a .song input."
        )
    )

    parser.add_argument(
        "--output",
        default=None,
        help=(
            "Base output filename/path. For a .song input, defaults to the "
            "input path with its extension removed."
        )
    )

    parser.add_argument(
        "--fluidsynth",
        default=FLUIDSYNTH,
        help=(
            "Path to FluidSynth executable."
        )
    )

    parser.add_argument(
        "--soundfont",
        default=SOUNDFONT,
        help=(
            "Path to General MIDI SoundFont."
        )
    )

    parser.add_argument(
        "--gain",
        type=float,
        default=FLUIDSYNTH_GAIN,
        help=(
            f"FluidSynth gain "
            f"(default: {FLUIDSYNTH_GAIN})."
        )
    )

    return parser.parse_args()


# ============================================================
# Main
# ============================================================

def main():
    args = parse_args()

    # Resolve input song and output behavior.
    input_path = None

    if args.input:
        input_path = Path(args.input)

        if input_path.suffix.lower() != ".song":
            raise ValueError(
                "Input file must have a .song extension."
            )

        if not input_path.is_file():
            raise FileNotFoundError(
                f"Song file not found: {input_path}"
            )

    if args.format is None:
        args.format = "both" if input_path else "midi"

    if args.output is None:
        if input_path:
            args.output = str(
                input_path.with_suffix("")
            )
        else:
            args.output = DEFAULT_OUTPUT

    if args.bpm <= 0:
        raise ValueError(
            "BPM must be greater than zero."
        )

    if not 0.0 <= args.humanize <= 1.0:
        raise ValueError(
            "Humanize must be between 0.0 and 1.0."
        )

    if args.gain <= 0:
        raise ValueError(
            "FluidSynth gain must be greater than zero."
        )

    print()
    print("=" * 80)
    print("RHYTHM GENERATOR")
    print("=" * 80)

    print(
        f"Version   : {VERSION}"
    )

    print(
        f"Input     : {input_path if input_path else '(built-in SONG)'}"
    )

    print(
        f"Output    : {args.output}"
    )

    print(
        f"BPM       : {args.bpm}"
    )

    print(
        f"Format    : {args.format}"
    )

    print(
        f"Humanize  : {args.humanize}"
    )

    print(
        f"Chords    : "
        f"{'yes' if args.chords else 'no'}"
    )

    print(
        f"Drums     : "
        f"{'no' if args.no_drums else 'yes'}"
    )

    # --------------------------------------------------------
    # Parse
    # --------------------------------------------------------

    print()
    print("Parsing song...")

    if input_path:
        print(
            f"Loading .song file: {input_path}"
        )

        song_text = input_path.read_text(
            encoding="utf-8"
        )
    else:
        song_text = SONG

    song = parse_song(
        song_text
    )

    print_song(
        song
    )

    # --------------------------------------------------------
    # Timeline
    # --------------------------------------------------------

    print()
    print("Building timeline...")

    timeline = build_timeline(
        song,
        args.bpm
    )

    print_timeline(
        timeline
    )

    # --------------------------------------------------------
    # Create MIDI
    # --------------------------------------------------------

    midi = pretty_midi.PrettyMIDI(
        initial_tempo=args.bpm
    )

    # --------------------------------------------------------
    # Drums
    # --------------------------------------------------------

    if not args.no_drums:
        print()
        print("Generating drums...")

        drums = arrange_drums(
            timeline,
            song,
            humanize=args.humanize,
        )

        midi.instruments.append(
            drums
        )

    # --------------------------------------------------------
    # Chords
    # --------------------------------------------------------

    if args.chords:
        print()
        print("Generating chord track...")

        chords = arrange_chords(
            timeline
        )

        midi.instruments.append(
            chords
        )

    # --------------------------------------------------------
    # Output paths
    # --------------------------------------------------------

    output_path = Path(
        args.output
    )

    midi_path = output_path.with_suffix(
        ".mid"
    )

    wav_path = output_path.with_suffix(
        ".wav"
    )

    # --------------------------------------------------------
    # Save MIDI
    # --------------------------------------------------------

    if args.format in (
        "midi",
        "both",
    ):
        midi.write(
            str(midi_path)
        )

        print()
        print(
            f"MIDI      : {midi_path}"
        )

    # --------------------------------------------------------
    # Render WAV
    # --------------------------------------------------------

    if args.format in (
        "wav",
        "both",
    ):
        # FluidSynth needs the MIDI file as input,
        # so even --format wav temporarily writes MIDI.
        if not midi_path.exists():
            midi.write(
                str(midi_path)
            )

        render_wav_with_fluidsynth(
            midi_path=midi_path,
            wav_path=wav_path,
            fluidsynth_path=args.fluidsynth,
            soundfont_path=args.soundfont,
            gain=args.gain,
        )

        # If the user requested WAV only, remove
        # the temporary MIDI afterwards.
        if args.format == "wav":
            try:
                midi_path.unlink()
            except OSError:
                pass

    # --------------------------------------------------------
    # Summary
    # --------------------------------------------------------

    print()
    print("=" * 80)
    print("DONE")
    print("=" * 80)

    print(
        f"BPM       : {args.bpm}"
    )

    print(
        f"Humanize  : {args.humanize}"
    )

    print(
        f"Chords    : "
        f"{'yes' if args.chords else 'no'}"
    )

    print(
        f"Drums     : "
        f"{'no' if args.no_drums else 'yes'}"
    )

    print(
        f"Duration  : "
        f"{timeline.duration_seconds:.2f} s"
    )

    print(
        f"Bars      : "
        f"{len(timeline.bars)}"
    )

    if args.format in (
        "midi",
        "both",
    ):
        print(
            f"MIDI      : {midi_path}"
        )

    if args.format in (
        "wav",
        "both",
    ):
        print(
            f"WAV       : {wav_path}"
        )


if __name__ == "__main__":
    main()