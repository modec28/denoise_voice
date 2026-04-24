use std::path::{Path, PathBuf};
use std::process::Stdio;

use serde::{Deserialize, Serialize};
use tokio::process::Command;

use crate::error::{DenoiseError, DenoiseResult};

const DEEP_FILTER_EXECUTABLE_BASENAME: &str = "deep-filter";
const DEFAULT_ATTENUATION_LIMIT_DB: f32 = 100.0;
const DEFAULT_POST_FILTER_BETA: f32 = 0.02;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DeepFilterOptions {
    pub attenuation_limit_db: Option<f32>,
    pub post_filter: Option<bool>,
    pub post_filter_beta: Option<f32>,
    pub compensate_delay: Option<bool>,
}

impl Default for DeepFilterOptions {
    fn default() -> Self {
        Self {
            attenuation_limit_db: Some(DEFAULT_ATTENUATION_LIMIT_DB),
            post_filter: Some(false),
            post_filter_beta: Some(DEFAULT_POST_FILTER_BETA),
            compensate_delay: Some(true),
        }
    }
}

pub struct SidecarRunResult {
    pub output_wav_path: PathBuf,
    pub stdout: String,
    pub stderr: String,
}

pub async fn run_deep_filter(
    input_wav: &Path,
    output_dir: &Path,
    options: &DeepFilterOptions,
) -> DenoiseResult<SidecarRunResult> {
    let binary_path = locate_deep_filter_binary()?;
    let arguments = build_arguments(input_wav, output_dir, options)?;

    log::info!("spawning sidecar: {} {:?}", binary_path.display(), arguments);

    let output = Command::new(&binary_path)
        .args(&arguments)
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .output()
        .await
        .map_err(|err| {
            DenoiseError::Sidecar(format!(
                "failed to spawn {}: {err}",
                binary_path.display()
            ))
        })?;

    let stdout = String::from_utf8_lossy(&output.stdout).into_owned();
    let stderr = String::from_utf8_lossy(&output.stderr).into_owned();

    if !output.status.success() {
        return Err(DenoiseError::SidecarExit {
            status: output.status.code().unwrap_or(-1),
            stderr,
        });
    }

    let output_wav_path = expected_output_path(input_wav, output_dir);
    if !output_wav_path.exists() {
        return Err(DenoiseError::SidecarOutputMissing(
            output_wav_path.display().to_string(),
        ));
    }

    Ok(SidecarRunResult {
        output_wav_path,
        stdout,
        stderr,
    })
}

fn locate_deep_filter_binary() -> DenoiseResult<PathBuf> {
    let executable_file_name = platform_executable_file_name();
    let mut attempted_paths: Vec<PathBuf> = Vec::new();

    if let Ok(current_executable) = std::env::current_exe() {
        if let Some(executable_directory) = current_executable.parent() {
            let bundled_candidate = executable_directory.join(executable_file_name);
            if bundled_candidate.exists() {
                return Ok(bundled_candidate);
            }
            attempted_paths.push(bundled_candidate);
        }
    }

    if let Some(manifest_directory) = option_env!("CARGO_MANIFEST_DIR") {
        let dev_candidate = PathBuf::from(manifest_directory)
            .join("binaries")
            .join(format!(
                "deep-filter-{}{}",
                host_target_triple(),
                if cfg!(target_os = "windows") { ".exe" } else { "" }
            ));
        if dev_candidate.exists() {
            return Ok(dev_candidate);
        }
        attempted_paths.push(dev_candidate);
    }

    Err(DenoiseError::Sidecar(format!(
        "deep-filter binary not found; attempted: {}",
        attempted_paths
            .iter()
            .map(|path| path.display().to_string())
            .collect::<Vec<_>>()
            .join(", ")
    )))
}

fn platform_executable_file_name() -> &'static str {
    if cfg!(target_os = "windows") {
        "deep-filter.exe"
    } else {
        DEEP_FILTER_EXECUTABLE_BASENAME
    }
}

fn host_target_triple() -> &'static str {
    match (std::env::consts::ARCH, std::env::consts::OS) {
        ("aarch64", "macos") => "aarch64-apple-darwin",
        ("x86_64", "macos") => "x86_64-apple-darwin",
        ("x86_64", "windows") => "x86_64-pc-windows-msvc",
        ("x86_64", "linux") => "x86_64-unknown-linux-gnu",
        ("aarch64", "linux") => "aarch64-unknown-linux-gnu",
        (architecture, operating_system) => {
            log::warn!(
                "unknown host triple mapping for arch={architecture} os={operating_system}; falling back to x86_64-unknown-linux-gnu"
            );
            "x86_64-unknown-linux-gnu"
        }
    }
}

fn build_arguments(
    input_wav: &Path,
    output_dir: &Path,
    options: &DeepFilterOptions,
) -> DenoiseResult<Vec<String>> {
    let mut arguments: Vec<String> = Vec::with_capacity(10);
    arguments.push("-o".to_string());
    arguments.push(output_dir.to_string_lossy().into_owned());

    let attenuation_limit_db = options
        .attenuation_limit_db
        .unwrap_or(DEFAULT_ATTENUATION_LIMIT_DB);
    if !(0.0..=100.0).contains(&attenuation_limit_db) {
        return Err(DenoiseError::InvalidParameter(format!(
            "attenuation_limit_db must be in [0, 100], got {attenuation_limit_db}"
        )));
    }
    arguments.push("--atten-lim-db".to_string());
    arguments.push(format!("{attenuation_limit_db}"));

    if options.post_filter.unwrap_or(false) {
        arguments.push("--pf".to_string());
        let beta = options.post_filter_beta.unwrap_or(DEFAULT_POST_FILTER_BETA);
        arguments.push("--pf-beta".to_string());
        arguments.push(format!("{beta}"));
    }

    if options.compensate_delay.unwrap_or(true) {
        arguments.push("--compensate-delay".to_string());
    }

    arguments.push(input_wav.to_string_lossy().into_owned());
    Ok(arguments)
}

fn expected_output_path(input_wav: &Path, output_dir: &Path) -> PathBuf {
    let filename = input_wav
        .file_name()
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("output.wav"));
    output_dir.join(filename)
}
