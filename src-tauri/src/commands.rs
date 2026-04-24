use std::path::{Path, PathBuf};
use std::time::Instant;

use serde::{Deserialize, Serialize};

use crate::audio::{
    self, AudioInfo, DecodedAudio, HIGH_PASS_DEFAULT_Q, REQUIRED_SAMPLE_RATE_HZ,
};
use crate::error::{DenoiseError, DenoiseResult};
use crate::sidecar::{self, DeepFilterOptions};

const PREVIEW_DIRECTORY_NAME: &str = "denoise-preview";
const PREVIEW_DEFAULT_STEM: &str = "preview";

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct EnhanceOptions {
    pub deep_filter: DeepFilterOptions,
    pub high_pass_hz: Option<f32>,
    pub output_gain_db: Option<f32>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct EnhanceReport {
    pub input: AudioInfo,
    pub output: AudioInfo,
    pub processing_seconds: f64,
    pub output_path: String,
}

#[tauri::command]
pub async fn analyze_audio(path: String) -> DenoiseResult<AudioInfo> {
    audio::analyze(&PathBuf::from(path))
}

#[tauri::command]
pub async fn enhance_audio(
    input_path: String,
    output_path: String,
    options: EnhanceOptions,
) -> DenoiseResult<EnhanceReport> {
    run_enhance_pipeline(&PathBuf::from(input_path), &PathBuf::from(output_path), &options).await
}

#[tauri::command]
pub async fn preview_enhance_audio(
    input_path: String,
    options: EnhanceOptions,
) -> DenoiseResult<EnhanceReport> {
    let input_wav_path = PathBuf::from(input_path);
    let preview_path = resolve_preview_output_path(&input_wav_path)?;
    run_enhance_pipeline(&input_wav_path, &preview_path, &options).await
}

async fn run_enhance_pipeline(
    input_wav_path: &Path,
    output_wav_path: &Path,
    options: &EnhanceOptions,
) -> DenoiseResult<EnhanceReport> {
    let started_at = Instant::now();

    let input_info = audio::analyze(input_wav_path)?;
    if input_info.sample_rate_hz != REQUIRED_SAMPLE_RATE_HZ {
        return Err(DenoiseError::UnsupportedSampleRate {
            sample_rate: input_info.sample_rate_hz,
        });
    }

    let temp_directory = tempfile::tempdir()?;
    let sidecar_result = sidecar::run_deep_filter(
        input_wav_path,
        temp_directory.path(),
        &options.deep_filter,
    )
    .await?;
    log::info!("deep-filter stdout: {}", sidecar_result.stdout.trim());
    if !sidecar_result.stderr.trim().is_empty() {
        log::info!("deep-filter stderr: {}", sidecar_result.stderr.trim());
    }

    let mut enhanced_audio = audio::read_wav(&sidecar_result.output_wav_path)?;
    apply_post_processing(&mut enhanced_audio, options)?;

    if let Some(parent_directory) = output_wav_path.parent() {
        if !parent_directory.as_os_str().is_empty() {
            std::fs::create_dir_all(parent_directory)?;
        }
    }
    audio::write_wav_float32(output_wav_path, &enhanced_audio)?;

    let output_info = audio::analyze(output_wav_path)?;

    Ok(EnhanceReport {
        input: input_info,
        output: output_info,
        processing_seconds: started_at.elapsed().as_secs_f64(),
        output_path: output_wav_path.to_string_lossy().into_owned(),
    })
}

fn resolve_preview_output_path(input_wav_path: &Path) -> DenoiseResult<PathBuf> {
    let stem = input_wav_path
        .file_stem()
        .map(|name| name.to_string_lossy().into_owned())
        .unwrap_or_else(|| PREVIEW_DEFAULT_STEM.to_string());
    let preview_root = std::env::temp_dir().join(PREVIEW_DIRECTORY_NAME);
    std::fs::create_dir_all(&preview_root)?;
    Ok(preview_root.join(format!("{stem}.wav")))
}

fn apply_post_processing(
    enhanced_audio: &mut DecodedAudio,
    options: &EnhanceOptions,
) -> DenoiseResult<()> {
    if let Some(cutoff_hz) = options.high_pass_hz {
        if cutoff_hz <= 0.0 || cutoff_hz >= enhanced_audio.sample_rate_hz as f32 / 2.0 {
            return Err(DenoiseError::InvalidParameter(format!(
                "high_pass_hz must be in (0, nyquist), got {cutoff_hz}"
            )));
        }
        audio::apply_high_pass(enhanced_audio, cutoff_hz, HIGH_PASS_DEFAULT_Q);
    }
    if let Some(gain_db) = options.output_gain_db {
        if !(-24.0..=24.0).contains(&gain_db) {
            return Err(DenoiseError::InvalidParameter(format!(
                "output_gain_db must be in [-24, 24], got {gain_db}"
            )));
        }
        audio::apply_gain_db(enhanced_audio, gain_db);
    }
    Ok(())
}
