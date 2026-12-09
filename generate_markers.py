import json
import librosa
import numpy as np
import scipy.signal
import matplotlib.pyplot as plt
from matplotlib.markers import MarkerStyle

# --- CONFIGURATION ---
AUDIO_FILE = r"C:\Users\cesar\Music\Singletrack Sicario.mp3"
OUTPUT_JSON = r"markers.json"
FPS = 25.0
SENSITIVITY = 0.15   # 0.0 to 1.0 (Higher = only the biggest bass hits)
MIN_GAP_SEC = 0.30   # Minimum seconds between markers
LOW_CUTOFF_HZ = 150  # Focus strictly on sub-bass & kick drums (20Hz - 150Hz)
# ---------------------

print(f"Analyzing low-end impacts in {AUDIO_FILE}...")
y, sr = librosa.load(AUDIO_FILE)
hop_length = 512

# 1. Isolate low frequencies using a Butterworth low-pass filter
sos = scipy.signal.butter(4, LOW_CUTOFF_HZ, btype="lowpass", fs=sr, output="sos")
y_low = np.asarray(scipy.signal.sosfilt(sos, y))

# 2. Compute onset strength specifically on the sub-bass/kick range
onset_env = librosa.onset.onset_strength(
    y=y_low,
    sr=sr,
    hop_length=hop_length,
    fmax=LOW_CUTOFF_HZ,
    n_mels=8
)

# 3. Compute low-end RMS energy and flatten to 1D with .squeeze()
rms = librosa.feature.rms(y=y_low, hop_length=hop_length).squeeze()

# Normalize both 1D curves to 0.0 - 1.0 and combine them
onset_norm = librosa.util.normalize(onset_env)
rms_norm = librosa.util.normalize(rms)
combined_env = librosa.util.normalize(onset_norm * rms_norm)

times = librosa.times_like(combined_env, sr=sr, hop_length=hop_length)

# 4. Detect peaks on the combined bass-impact envelope
onset_frames = librosa.onset.onset_detect(
    onset_envelope=combined_env,
    sr=sr,
    hop_length=hop_length,
    delta=SENSITIVITY,
    wait=int(sr / hop_length * MIN_GAP_SEC),
    backtrack=True
)

onset_times = librosa.frames_to_time(onset_frames, sr=sr, hop_length=hop_length)

# 5. Format into Kdenlive's native JSON guide structure
kdenlive_guides = [
    {
        "comment": f"Bass Hit {idx}",
        "pos": int(round(t * FPS)),
        "type": 2
    }
    for idx, t in enumerate(onset_times, start=1)
]

with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
    json.dump(kdenlive_guides, f, indent=4)

# 6. Save verification plot
fig, ax = plt.subplots(figsize=(12, 4))
ax.plot(times, combined_env, label="Sub-Bass Impact (Onset × RMS)", color="C0", alpha=0.85)
ax.scatter(
    times[onset_frames],
    combined_env[onset_frames],
    color="red",
    marker=MarkerStyle("^"),
    s=60,
    zorder=3,
    label="Detected Bass Hits",
)
ax.legend()
plt.xlabel("Time (s)")
plt.ylabel("Normalized Bass Impact")
plt.title(f"Low-Frequency Peak Detection (< {LOW_CUTOFF_HZ} Hz)")
plt.tight_layout()
plt.savefig("peak_detection.png")

print(f"Done! Generated {len(kdenlive_guides)} low-end markers in {OUTPUT_JSON}.")
