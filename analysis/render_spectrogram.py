"""
Render waveform and spectrogram of a WAV file to PNG so we can visually inspect
the noise structure that statistics alone cannot reveal (broadband hiss vs.
narrowband hum vs. transient codec artifacts).
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import soundfile as sf
from scipy import signal


SPECTROGRAM_WINDOW_SECONDS = 0.032
SPECTROGRAM_HOP_SECONDS = 0.004
SPECTROGRAM_DYNAMIC_RANGE_DB = 90.0
WAVEFORM_HEIGHT_INCHES = 2.0
SPECTROGRAM_HEIGHT_INCHES = 5.0
FIGURE_WIDTH_INCHES = 12.0


def to_mono(samples: np.ndarray) -> np.ndarray:
    if samples.ndim == 1:
        return samples
    if samples.shape[1] == 1:
        return samples[:, 0]
    return samples.mean(axis=1)


def render(path: Path, out_path: Path) -> None:
    samples, sample_rate = sf.read(str(path), always_2d=True)
    mono = to_mono(samples)
    duration_seconds = mono.shape[0] / sample_rate
    time_axis = np.linspace(0.0, duration_seconds, mono.shape[0], endpoint=False)

    nperseg = int(SPECTROGRAM_WINDOW_SECONDS * sample_rate)
    noverlap = nperseg - int(SPECTROGRAM_HOP_SECONDS * sample_rate)
    freqs, times, stft = signal.stft(
        mono,
        fs=sample_rate,
        nperseg=nperseg,
        noverlap=noverlap,
        window="hann",
        boundary=None,
        padded=False,
    )
    magnitude_db = 20.0 * np.log10(np.abs(stft) + 1e-10)
    upper_db = float(np.max(magnitude_db))
    lower_db = upper_db - SPECTROGRAM_DYNAMIC_RANGE_DB

    fig, (waveform_ax, spectrogram_ax) = plt.subplots(
        nrows=2,
        figsize=(FIGURE_WIDTH_INCHES, WAVEFORM_HEIGHT_INCHES + SPECTROGRAM_HEIGHT_INCHES),
        gridspec_kw={"height_ratios": [WAVEFORM_HEIGHT_INCHES, SPECTROGRAM_HEIGHT_INCHES]},
        sharex=True,
    )

    waveform_ax.plot(time_axis, mono, linewidth=0.5, color="#1f77b4")
    waveform_ax.set_ylabel("amplitude")
    waveform_ax.set_ylim(-1.0, 1.0)
    waveform_ax.grid(True, alpha=0.3)
    waveform_ax.set_title(f"{path.name}  ({sample_rate} Hz, {samples.shape[1]}ch, {duration_seconds:.2f}s)")

    mesh = spectrogram_ax.pcolormesh(
        times,
        freqs,
        magnitude_db,
        shading="auto",
        cmap="magma",
        vmin=lower_db,
        vmax=upper_db,
    )
    spectrogram_ax.set_ylabel("frequency (Hz)")
    spectrogram_ax.set_xlabel("time (s)")
    spectrogram_ax.set_yscale("symlog", linthresh=100.0)
    spectrogram_ax.set_ylim(20.0, sample_rate / 2.0)
    spectrogram_ax.axhline(80.0, color="cyan", linewidth=0.4, linestyle="--", alpha=0.6)
    spectrogram_ax.axhline(3400.0, color="cyan", linewidth=0.4, linestyle="--", alpha=0.6)
    spectrogram_ax.axhline(8000.0, color="lime", linewidth=0.4, linestyle="--", alpha=0.6)

    colorbar = fig.colorbar(mesh, ax=spectrogram_ax, orientation="vertical", pad=0.01)
    colorbar.set_label("magnitude (dB)")

    fig.tight_layout()
    fig.savefig(str(out_path), dpi=150)
    plt.close(fig)
    print(f"wrote: {out_path}")


if __name__ == "__main__":
    source_path = Path(sys.argv[1])
    target_path = Path(sys.argv[2]) if len(sys.argv) > 2 else source_path.with_suffix(".png")
    render(source_path, target_path)
