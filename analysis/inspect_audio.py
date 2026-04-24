"""
Inspect a WAV file: dump format metadata, level statistics, and noise/voice
band-energy distribution to understand what kind of denoising the source needs.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal


VOICE_FUNDAMENTAL_BAND_HZ = (80.0, 400.0)
VOICE_FORMANT_BAND_HZ = (300.0, 3400.0)
SIBILANCE_BAND_HZ = (3400.0, 8000.0)
ULTRASONIC_BAND_HZ = (8000.0, 20000.0)

NOISE_PROBE_HEAD_SECONDS = 0.3
NOISE_PROBE_TAIL_SECONDS = 0.3
SPECTROGRAM_WINDOW_SECONDS = 0.032
SPECTROGRAM_HOP_SECONDS = 0.008


@dataclass(frozen=True)
class BandEnergy:
    name: str
    low_hz: float
    high_hz: float
    rms_dbfs: float
    share_percent: float


def load_audio(path: Path) -> tuple[np.ndarray, int]:
    samples, sample_rate = sf.read(str(path), always_2d=True)
    return samples, sample_rate


def to_mono(samples: np.ndarray) -> np.ndarray:
    if samples.shape[1] == 1:
        return samples[:, 0]
    return samples.mean(axis=1)


def rms_dbfs(samples: np.ndarray) -> float:
    rms = np.sqrt(np.mean(samples.astype(np.float64) ** 2) + 1e-20)
    return 20.0 * np.log10(rms + 1e-20)


def band_energy(
    spectrum_power: np.ndarray, freqs: np.ndarray, low_hz: float, high_hz: float
) -> float:
    mask = (freqs >= low_hz) & (freqs < high_hz)
    return float(spectrum_power[mask].sum())


def estimate_noise_floor(
    mono: np.ndarray, sample_rate: int
) -> tuple[np.ndarray, float, float]:
    head_samples = int(NOISE_PROBE_HEAD_SECONDS * sample_rate)
    tail_samples = int(NOISE_PROBE_TAIL_SECONDS * sample_rate)
    probe = np.concatenate([mono[:head_samples], mono[-tail_samples:]])
    return probe, rms_dbfs(probe), rms_dbfs(mono)


def average_spectrum(
    mono: np.ndarray, sample_rate: int
) -> tuple[np.ndarray, np.ndarray]:
    nperseg = int(SPECTROGRAM_WINDOW_SECONDS * sample_rate)
    noverlap = nperseg - int(SPECTROGRAM_HOP_SECONDS * sample_rate)
    freqs, _, stft = signal.stft(
        mono,
        fs=sample_rate,
        nperseg=nperseg,
        noverlap=noverlap,
        window="hann",
        boundary=None,
        padded=False,
    )
    power = np.abs(stft) ** 2
    return freqs, power.mean(axis=1)


def describe_bands(freqs: np.ndarray, mean_power: np.ndarray) -> list[BandEnergy]:
    total = mean_power.sum() + 1e-20
    bands = (
        ("voice_fundamental", VOICE_FUNDAMENTAL_BAND_HZ),
        ("voice_formant", VOICE_FORMANT_BAND_HZ),
        ("sibilance", SIBILANCE_BAND_HZ),
        ("ultrasonic", ULTRASONIC_BAND_HZ),
    )
    out: list[BandEnergy] = []
    for name, (lo, hi) in bands:
        energy = band_energy(mean_power, freqs, lo, hi)
        rms_db = 10.0 * np.log10(energy + 1e-20)
        out.append(
            BandEnergy(
                name=name,
                low_hz=lo,
                high_hz=hi,
                rms_dbfs=rms_db,
                share_percent=100.0 * energy / total,
            )
        )
    return out


def detect_tonal_peaks(
    freqs: np.ndarray, mean_power: np.ndarray, top_k: int = 8
) -> list[tuple[float, float]]:
    log_power = 10.0 * np.log10(mean_power + 1e-20)
    median = np.median(log_power)
    peaks, _ = signal.find_peaks(log_power, height=median + 6.0, distance=4)
    ranked = sorted(peaks, key=lambda idx: log_power[idx], reverse=True)[:top_k]
    return [(float(freqs[idx]), float(log_power[idx])) for idx in ranked]


def main(path: Path) -> None:
    samples, sample_rate = load_audio(path)
    mono = to_mono(samples)
    duration_seconds = mono.shape[0] / sample_rate

    print(f"file: {path}")
    print(f"sample_rate_hz: {sample_rate}")
    print(f"channels: {samples.shape[1]}")
    print(f"duration_seconds: {duration_seconds:.3f}")
    print(f"sample_count: {mono.shape[0]}")
    print(f"peak_dbfs: {20.0 * np.log10(np.max(np.abs(mono)) + 1e-20):.2f}")
    print(f"overall_rms_dbfs: {rms_dbfs(mono):.2f}")

    _, noise_floor_dbfs, full_rms_dbfs = estimate_noise_floor(mono, sample_rate)
    print(f"noise_floor_dbfs_estimate: {noise_floor_dbfs:.2f}")
    print(f"snr_db_estimate: {full_rms_dbfs - noise_floor_dbfs:.2f}")

    freqs, mean_power = average_spectrum(mono, sample_rate)

    print("band_energy:")
    for band in describe_bands(freqs, mean_power):
        print(
            f"  {band.name:20s} {band.low_hz:7.1f}-{band.high_hz:7.1f} Hz "
            f"rms={band.rms_dbfs:7.2f} dB  share={band.share_percent:5.2f}%"
        )

    print("tonal_peaks_top:")
    for freq_hz, magnitude_db in detect_tonal_peaks(freqs, mean_power):
        print(f"  {freq_hz:8.1f} Hz  magnitude={magnitude_db:7.2f} dB")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
