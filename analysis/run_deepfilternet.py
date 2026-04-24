"""
Enhance a WAV file with DeepFilterNet 3 and emit the denoised WAV plus a
side-by-side spectrogram comparison so we can judge whether ML-based
enhancement actually removes the "지지직" noise in this sample.
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import soundfile as sf
import torch
import torchaudio
from df.enhance import enhance, init_df
from scipy import signal


SPECTROGRAM_WINDOW_SECONDS = 0.032
SPECTROGRAM_HOP_SECONDS = 0.004
SPECTROGRAM_DYNAMIC_RANGE_DB = 90.0


def load_stereo(path: Path) -> tuple[torch.Tensor, int]:
    waveform, sample_rate = torchaudio.load(str(path))
    return waveform, sample_rate


def enhance_waveform(
    waveform: torch.Tensor, source_sample_rate: int
) -> tuple[torch.Tensor, int]:
    model, df_state, _ = init_df()
    model_sample_rate = df_state.sr()
    if source_sample_rate != model_sample_rate:
        resampler = torchaudio.transforms.Resample(
            orig_freq=source_sample_rate, new_freq=model_sample_rate
        )
        waveform = resampler(waveform)
    enhanced = enhance(model, df_state, waveform)
    return enhanced, model_sample_rate


def write_wav(path: Path, waveform: torch.Tensor, sample_rate: int) -> None:
    torchaudio.save(str(path), waveform, sample_rate)


def to_mono_numpy(waveform: torch.Tensor) -> np.ndarray:
    array = waveform.detach().cpu().numpy()
    if array.ndim == 1:
        return array
    if array.shape[0] == 1:
        return array[0]
    return array.mean(axis=0)


def compute_spectrogram(
    mono: np.ndarray, sample_rate: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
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
    return freqs, times, magnitude_db


def render_comparison(
    original_mono: np.ndarray,
    original_sample_rate: int,
    enhanced_mono: np.ndarray,
    enhanced_sample_rate: int,
    output_path: Path,
) -> None:
    freqs_a, times_a, db_a = compute_spectrogram(original_mono, original_sample_rate)
    freqs_b, times_b, db_b = compute_spectrogram(enhanced_mono, enhanced_sample_rate)
    shared_upper_db = float(max(np.max(db_a), np.max(db_b)))
    shared_lower_db = shared_upper_db - SPECTROGRAM_DYNAMIC_RANGE_DB

    fig, axes = plt.subplots(2, 1, figsize=(12.0, 7.5), sharex=True)
    for axis, (freqs, times, magnitude_db, title) in zip(
        axes,
        (
            (freqs_a, times_a, db_a, "before"),
            (freqs_b, times_b, db_b, "after DeepFilterNet 3"),
        ),
    ):
        mesh = axis.pcolormesh(
            times,
            freqs,
            magnitude_db,
            shading="auto",
            cmap="magma",
            vmin=shared_lower_db,
            vmax=shared_upper_db,
        )
        axis.set_ylabel("frequency (Hz)")
        axis.set_yscale("symlog", linthresh=100.0)
        nyquist = freqs[-1]
        axis.set_ylim(20.0, nyquist)
        axis.axhline(80.0, color="cyan", linewidth=0.4, linestyle="--", alpha=0.6)
        axis.axhline(3400.0, color="cyan", linewidth=0.4, linestyle="--", alpha=0.6)
        axis.set_title(title)
        fig.colorbar(mesh, ax=axis, orientation="vertical", pad=0.01).set_label("dB")
    axes[-1].set_xlabel("time (s)")
    fig.tight_layout()
    fig.savefig(str(output_path), dpi=150)
    plt.close(fig)


def rms_dbfs(samples: np.ndarray) -> float:
    rms = float(np.sqrt(np.mean(samples.astype(np.float64) ** 2) + 1e-20))
    return 20.0 * np.log10(rms + 1e-20)


def main(source_path: Path, enhanced_path: Path, comparison_path: Path) -> None:
    waveform, sample_rate = load_stereo(source_path)
    print(f"input shape: {tuple(waveform.shape)}  sample_rate: {sample_rate}")

    enhanced, enhanced_sample_rate = enhance_waveform(waveform, sample_rate)
    print(f"output shape: {tuple(enhanced.shape)}  sample_rate: {enhanced_sample_rate}")

    write_wav(enhanced_path, enhanced, enhanced_sample_rate)
    print(f"wrote: {enhanced_path}")

    original_mono = to_mono_numpy(waveform)
    enhanced_mono = to_mono_numpy(enhanced)
    print(f"rms_dbfs_before: {rms_dbfs(original_mono):.2f}")
    print(f"rms_dbfs_after:  {rms_dbfs(enhanced_mono):.2f}")

    render_comparison(
        original_mono,
        sample_rate,
        enhanced_mono,
        enhanced_sample_rate,
        comparison_path,
    )
    print(f"wrote: {comparison_path}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
