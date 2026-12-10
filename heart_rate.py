"""
ESE 2150 Lab 9, Part C: capture ECG over Bluetooth and calculate heart rate.

Usage (Terminal, in this folder):
  python3 heart_rate.py /dev/cu.usbmodemXXXX        # capture live from the central Feather
  python3 heart_rate.py --csv ecg_data.csv           # re-analyse a saved capture (no hardware)

Understands both peripheral formats:
  - original code.py : "ESE 2150" / voltage / time   (3 lines per sample)
  - new code.py      : "voltage,time_ms"              (1 line per sample, faster)
Needs: python3 -m pip install -U pyserial matplotlib numpy
"""
import sys
import time as clock
import numpy as np
import matplotlib.pyplot as plt

# ---------------- SETTINGS ----------------
CAPTURE_SECONDS = 25       # 25 s at 60-80 BPM gives 20+ full beats
THRESHOLD = 0.35           # R-peak threshold, fraction of the way from baseline to tallest peaks
MIN_BEAT_GAP_S = 0.3       # ignore peaks closer than this (0.3 s = 200 BPM max)
HEADER = "ESE 2150"
# -------------------------------------------


def capture(port, seconds):
    import serial
    ecg, t = [], []
    with serial.Serial(port, baudrate=115200, timeout=1) as feather:
        feather.reset_input_buffer()
        start = clock.time()
        state, value = 0, None   # for the original 3-line format
        while clock.time() - start < seconds:
            line = feather.readline().decode("utf-8", errors="ignore").strip()
            if not line:
                continue
            if "," in line:                       # new format: "voltage,time_ms"
                try:
                    v, tms = line.split(",")[:2]
                    ecg.append(float(v)); t.append(float(tms) / 1000.0)
                except ValueError:
                    pass
                continue
            if line == HEADER:                    # original format
                state = 1
                continue
            try:
                num = float(line)
            except ValueError:
                state = 0
                continue
            if state == 1:
                value, state = num, 2
            elif state == 2:
                ecg.append(value); t.append(num); state = 0
    t = np.array(t)
    return t - t[0], np.array(ecg)


def median_filter(x, k):
    """Replace each sample with the median of its k neighbours (removes spikes/noise)."""
    pad = k // 2
    xp = np.pad(x, pad, mode="edge")
    return np.array([np.median(xp[i:i + k]) for i in range(len(x))])


def find_r_peaks(t, x, threshold=THRESHOLD, min_gap=MIN_BEAT_GAP_S):
    """Local maxima above a threshold, at least min_gap seconds apart."""
    med = np.median(x)
    if abs(np.percentile(x, 1) - med) > abs(np.percentile(x, 99) - med):
        x = -x                                    # ECG upside down (leads swapped)
    lo, hi = np.percentile(x, 1), np.percentile(x, 99.5)
    level = lo + threshold * (hi - lo)
    peaks = []
    for i in range(1, len(x) - 1):
        if x[i] >= level and x[i] >= x[i - 1] and x[i] > x[i + 1]:
            if peaks and t[i] - t[peaks[-1]] < min_gap:
                if x[i] > x[peaks[-1]]:
                    peaks[-1] = i
            else:
                peaks.append(i)
    peaks = np.array(peaks, dtype=int)
    # Reject "peaks" much smaller than a typical beat (noise bursts, T waves):
    # keep only peaks at least 40% as tall (above baseline) as the median peak.
    if len(peaks) >= 3:
        base = np.median(x)
        h = x[peaks] - base
        peaks = peaks[h >= 0.4 * np.median(h)]
    return peaks, level


def heart_rate(t, peaks):
    """
    BPM from R-R intervals, corrected for missed beats.
    If an R-peak is missed (lost in a Bluetooth gap, or too small to cross the
    threshold), that R-R interval is ~2x (or 3x) the normal one.
    Each interval is divided by round(interval / median interval) to undo this.
    """
    rr = np.diff(t[peaks])
    rr_med = np.median(rr)
    n = np.maximum(1, np.round(rr / rr_med))
    rr_corr = rr / n
    missed = int(np.sum(n - 1))
    bpm_raw = 60.0 / rr.mean()
    bpm = 60.0 / rr_corr.mean()
    return bpm, bpm_raw, rr_corr, missed


def plot(t, raw, filt, peaks, bpm, bpm_raw, rr, missed, k):
    fig, ax = plt.subplots(figsize=(13, 5))
    ax.plot(t, raw, color="0.75", lw=0.8, label="raw")
    ax.plot(t, filt, color="tab:blue", lw=1.1, label=f"median filtered (k={k})")
    ax.plot(t[peaks], raw[peaks], "rv", ms=8, label=f"R-peaks detected ({len(peaks)})")
    ax.set_title(f"ECG  |  Average heart rate = {bpm:.1f} BPM   "
                 f"(R-R = {rr.mean()*1000:.0f} ± {rr.std()*1000:.0f} ms, "
                 f"{missed} missed beats corrected; uncorrected {bpm_raw:.1f} BPM)",
                 fontsize=11, fontweight="bold")
    ax.set_xlabel("Time (s)"); ax.set_ylabel("Voltage (V)")
    ax.legend(loc="upper right"); ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig("ecg_heart_rate.png", dpi=150)
    plt.show()


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--csv":
        d = np.loadtxt(sys.argv[2], delimiter=",", skiprows=1)
        t, raw = d[:, 0], d[:, 1]
        print(f"Loaded {len(raw)} samples from {sys.argv[2]}")
    else:
        port = sys.argv[1] if len(sys.argv) > 1 else "/dev/cu.usbmodem101"
        print(f"Capturing {CAPTURE_SECONDS} s from {port} ...")
        t, raw = capture(port, CAPTURE_SECONDS)
        np.savetxt("ecg_data.csv", np.column_stack([t, raw]), delimiter=",",
                   header="time_s,ecg_V", comments="")

    fs = len(raw) / t[-1]
    gaps = np.diff(t)
    print(f"Got {len(raw)} samples over {t[-1]:.1f} s (~{fs:.0f} samples/s); "
          f"{np.sum(gaps > 0.05)} gaps longer than 50 ms (longest {gaps.max()*1000:.0f} ms)")

    k = max(3, int(round(0.02 * fs)) | 1)        # odd, ~20 ms wide
    filt = median_filter(raw, k)                 # smoothed trace for display / P-T waves
    # R-peaks are detected on the RAW signal: a human R-spike is only ~1-3 samples
    # wide at ~190 samples/s, and a median filter that wide would flatten it.
    peaks, _ = find_r_peaks(t, raw)
    if len(peaks) < 3:
        print("Found fewer than 3 R-peaks. Try lowering THRESHOLD, or check the signal.")
        plt.plot(t, raw); plt.show()
        sys.exit()

    bpm, bpm_raw, rr, missed = heart_rate(t, peaks)
    print(f"R-peaks detected: {len(peaks)}, missed beats (corrected): {missed}")
    print(f"Average heart rate = {bpm:.1f} BPM  (uncorrected: {bpm_raw:.1f} BPM)")
    plot(t, raw, filt, peaks, bpm, bpm_raw, rr, missed, k)
    print("Saved ecg_heart_rate.png and ecg_data.csv")
