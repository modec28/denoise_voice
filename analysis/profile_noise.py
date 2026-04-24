"""
Extract a noise-only segment from a WAV file by selecting the quietest frames,
then characterize that segment (spectrum, narrowband peaks, broadband vs tonal
ratio) to decide whether bandpass/notch or spectral denoising is appropriate.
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


FRAME_SECONDS = 0.050
QUIETEST_FRACTION = 0.10
MINIMUM_NOISE_FRAMES = 8
WELCH_WINDOW_SECONDS = 0.064


def to_mono(samples: np.ndarray) -> np.ndarray:
    if samples.ndim == 1:
        return samples
    if samples.shape[1] == 1:
        return samples[:, 0]
    return samples.mean(axis=1)


def select_quiet_frames(mono: np.ndarray, sample_rate: int) -> np.ndarray:
    frame_size = int(FRAME_SECONDS * sample_rate)
    trimmed_length = (mono.shape[0] // frame_size) * frame_size
    frames = mono[:trimmed_length].reshape(-1, frame_size)
    frame_rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1) + 1e-20)
    quietest_count = max(MINIMUM_NOISE_FRAMES, int(frames.shape[0] * QUIETEST_FRACTION))
    quietest_indices = np.argsort(frame_rms)[:quietest_count]
    return frames[np.sort(quietest_indices)].reshape(-1)


def welch_spectrum(samples: np.ndarray, sample_rate: int) -> tuple[np.ndarray, np.ndarray]:
    nperseg = min(len(samples), int(WELCH_WINDOW_SECONDS * sample_rate))
    freqs, psd = signal.welch(samples, fs=sample_rate, nperseg=nperseg)
    return freqs, psd


def tonal_vs_broadband(freqs: np.ndarray, psd: np.ndarray) -> tuple[float, list[tuple[float, float]]]:
    psd_db = 10.0 * np.log10(psd + 1e-20)
    median_db = float(np.median(psd_db))
    peaks, _ = signal.find_peaks(psd_db, height=median_db + 6.0, distance=3)
    ranked = sorted(peaks, key=lambda idx: psd_db[idx], reverse=True)[:12]
    peak_mass = float(np.sum(10.0 ** (psd_db[peaks] / 10.0))) if len(peaks) else 0.0
    total_mass = float(np.sum(psd))
    tonal_share = peak_mass / (total_mass + 1e-20)
    return tonal_share, [(float(freqs[idx]), float(psd_db[idx])) for idx in ranked]


def render_noise_spectrum(
    freqs: np.ndarray, psd: np.ndarray, out_path: Path, source_name: str
) -> None:
    fig, ax = plt.subplots(figsize=(10.0, 4.0))
    ax.semilogx(freqs, 10.0 * np.log10(psd + 1e-20), color="#d62728", linewidth=1.0)
    ax.set_xlim(20.0, freqs[-1])
    ax.set_xlabel("frequency (Hz)")
    ax.set_ylabel("PSD (dB/Hz)")
    ax.grid(True, which="both", alpha=0.3)
    ax.set_title(f"noise profile (quietest frames) - {source_name}")
    ax.axvline(80.0, color="cyan", linestyle="--", linewidth=0.6)
    ax.axvline(3400.0, color="cyan", linestyle="--", linewidth=0.6)
    ax.axvline(8000.0, color="lime", linestyle="--", linewidth=0.6)
    fig.tight_layout()
    fig.savefig(str(out_path), dpi=150)
    plt.close(fig)


def main(path: Path, plot_path: Path) -> None:
    samples, sample_rate = sf.read(str(path), always_2d=True)
    mono = to_mono(samples)
    noise_samples = select_quiet_frames(mono, sample_rate)

    noise_rms_db = 20.0 * np.log10(np.sqrt(np.mean(noise_samples ** 2)) + 1e-20)
    signal_rms_db = 20.0 * np.log10(np.sqrt(np.mean(mono ** 2)) + 1e-20)

    print(f"noise_frames_seconds: {len(noise_samples) / sample_rate:.3f}")
    print(f"noise_rms_dbfs: {noise_rms_db:.2f}")
    print(f"signal_rms_dbfs: {signal_rms_db:.2f}")
    print(f"refined_snr_db: {signal_rms_db - noise_rms_db:.2f}")

    freqs, psd = welch_spectrum(noise_samples, sample_rate)
    tonal_share, peaks = tonal_vs_broadband(freqs, psd)
    print(f"tonal_energy_share_of_noise: {tonal_share * 100.0:.2f}%")
    print("noise_tonal_peaks_top:")
    for freq_hz, magnitude_db in peaks:
        print(f"  {freq_hz:8.1f} Hz  psd={magnitude_db:7.2f} dB/Hz")

    render_noise_spectrum(freqs, psd, plot_path, path.name)
    print(f"wrote: {plot_path}")


if __name__ == "__main__":
    source_path = Path(sys.argv[1])
    target_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("noise_profile.png")
    main(source_path, target_path)
