use std::path::Path;

use hound::{SampleFormat, WavReader, WavSpec, WavWriter};
use serde::{Deserialize, Serialize};

use crate::error::{DenoiseError, DenoiseResult};

pub const REQUIRED_SAMPLE_RATE_HZ: u32 = 48_000;
pub const HIGH_PASS_DEFAULT_Q: f32 = std::f32::consts::FRAC_1_SQRT_2;
const SILENCE_DBFS_FLOOR: f32 = -120.0;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AudioInfo {
    pub sample_rate_hz: u32,
    pub channels: u16,
    pub bits_per_sample: u16,
    pub duration_seconds: f64,
    pub peak_dbfs: f32,
    pub rms_dbfs: f32,
}

#[derive(Debug, Clone)]
pub struct DecodedAudio {
    pub samples: Vec<f32>,
    pub channels: u16,
    pub sample_rate_hz: u32,
}

impl DecodedAudio {
    pub fn frame_count(&self) -> usize {
        self.samples.len() / self.channels as usize
    }

    pub fn duration_seconds(&self) -> f64 {
        self.frame_count() as f64 / self.sample_rate_hz as f64
    }
}

pub fn read_wav(path: &Path) -> DenoiseResult<DecodedAudio> {
    let mut reader = WavReader::open(path)?;
    let spec = reader.spec();
    let samples = decode_samples(&mut reader, spec)?;
    Ok(DecodedAudio {
        samples,
        channels: spec.channels,
        sample_rate_hz: spec.sample_rate,
    })
}

fn decode_samples<R: std::io::Read>(
    reader: &mut WavReader<R>,
    spec: WavSpec,
) -> DenoiseResult<Vec<f32>> {
    match (spec.sample_format, spec.bits_per_sample) {
        (SampleFormat::Float, 32) => Ok(reader
            .samples::<f32>()
            .collect::<Result<Vec<_>, _>>()?),
        (SampleFormat::Int, 16) => {
            let scale = i16::MAX as f32;
            Ok(reader
                .samples::<i16>()
                .map(|sample| sample.map(|value| value as f32 / scale))
                .collect::<Result<Vec<_>, _>>()?)
        }
        (SampleFormat::Int, 24) | (SampleFormat::Int, 32) => {
            let scale = match spec.bits_per_sample {
                24 => 8_388_608f32,
                32 => i32::MAX as f32,
                _ => unreachable!(),
            };
            Ok(reader
                .samples::<i32>()
                .map(|sample| sample.map(|value| value as f32 / scale))
                .collect::<Result<Vec<_>, _>>()?)
        }
        (_, bit_depth) => Err(DenoiseError::UnsupportedBitDepth { bit_depth }),
    }
}

pub fn write_wav_float32(path: &Path, audio: &DecodedAudio) -> DenoiseResult<()> {
    let spec = WavSpec {
        channels: audio.channels,
        sample_rate: audio.sample_rate_hz,
        bits_per_sample: 32,
        sample_format: SampleFormat::Float,
    };
    let mut writer = WavWriter::create(path, spec)?;
    for sample in &audio.samples {
        writer.write_sample(*sample)?;
    }
    writer.finalize()?;
    Ok(())
}

pub fn analyze(path: &Path) -> DenoiseResult<AudioInfo> {
    let audio = read_wav(path)?;
    let mono = mix_to_mono(&audio.samples, audio.channels);
    let peak_dbfs = peak_dbfs(&mono);
    let rms_dbfs = rms_dbfs(&mono);
    Ok(AudioInfo {
        sample_rate_hz: audio.sample_rate_hz,
        channels: audio.channels,
        bits_per_sample: 32,
        duration_seconds: audio.duration_seconds(),
        peak_dbfs,
        rms_dbfs,
    })
}

pub fn mix_to_mono(interleaved: &[f32], channels: u16) -> Vec<f32> {
    if channels <= 1 {
        return interleaved.to_vec();
    }
    let channel_count = channels as usize;
    let frames = interleaved.len() / channel_count;
    let mut mono = Vec::with_capacity(frames);
    for frame_index in 0..frames {
        let frame_start = frame_index * channel_count;
        let frame = &interleaved[frame_start..frame_start + channel_count];
        let sum: f32 = frame.iter().sum();
        mono.push(sum / channel_count as f32);
    }
    mono
}

pub fn peak_dbfs(mono: &[f32]) -> f32 {
    let peak_amplitude = mono.iter().fold(0.0f32, |max, value| max.max(value.abs()));
    if peak_amplitude <= 0.0 {
        return SILENCE_DBFS_FLOOR;
    }
    20.0 * peak_amplitude.log10()
}

pub fn rms_dbfs(mono: &[f32]) -> f32 {
    if mono.is_empty() {
        return SILENCE_DBFS_FLOOR;
    }
    let mean_square = mono
        .iter()
        .map(|value| (*value as f64) * (*value as f64))
        .sum::<f64>()
        / mono.len() as f64;
    let rms = mean_square.sqrt() as f32;
    if rms <= 0.0 {
        return SILENCE_DBFS_FLOOR;
    }
    20.0 * rms.log10()
}

pub fn apply_gain_db(audio: &mut DecodedAudio, gain_db: f32) {
    if gain_db.abs() < f32::EPSILON {
        return;
    }
    let linear_gain = 10f32.powf(gain_db / 20.0);
    for sample in audio.samples.iter_mut() {
        *sample *= linear_gain;
    }
}

pub fn apply_high_pass(audio: &mut DecodedAudio, cutoff_hz: f32, q_factor: f32) {
    if cutoff_hz <= 0.0 {
        return;
    }
    let coefficients = HighPassCoefficients::butterworth(cutoff_hz, audio.sample_rate_hz as f32, q_factor);
    let channels = audio.channels as usize;
    let frames = audio.samples.len() / channels;
    for channel_index in 0..channels {
        let mut state = BiquadState::default();
        for frame_index in 0..frames {
            let sample_index = frame_index * channels + channel_index;
            let input = audio.samples[sample_index];
            let output = coefficients.process(input, &mut state);
            audio.samples[sample_index] = output;
        }
    }
}

#[derive(Debug, Default, Clone, Copy)]
struct BiquadState {
    x_history_one: f32,
    x_history_two: f32,
    y_history_one: f32,
    y_history_two: f32,
}

#[derive(Debug, Clone, Copy)]
struct HighPassCoefficients {
    b0: f32,
    b1: f32,
    b2: f32,
    a1: f32,
    a2: f32,
}

impl HighPassCoefficients {
    fn butterworth(cutoff_hz: f32, sample_rate_hz: f32, q_factor: f32) -> Self {
        let omega = 2.0 * std::f32::consts::PI * cutoff_hz / sample_rate_hz;
        let cos_omega = omega.cos();
        let sin_omega = omega.sin();
        let alpha = sin_omega / (2.0 * q_factor);
        let normalization = 1.0 + alpha;
        Self {
            b0: ((1.0 + cos_omega) / 2.0) / normalization,
            b1: (-(1.0 + cos_omega)) / normalization,
            b2: ((1.0 + cos_omega) / 2.0) / normalization,
            a1: (-2.0 * cos_omega) / normalization,
            a2: (1.0 - alpha) / normalization,
        }
    }

    fn process(self, input: f32, state: &mut BiquadState) -> f32 {
        let output = self.b0 * input
            + self.b1 * state.x_history_one
            + self.b2 * state.x_history_two
            - self.a1 * state.y_history_one
            - self.a2 * state.y_history_two;
        state.x_history_two = state.x_history_one;
        state.x_history_one = input;
        state.y_history_two = state.y_history_one;
        state.y_history_one = output;
        output
    }
}
