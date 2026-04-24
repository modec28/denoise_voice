use serde::Serialize;
use thiserror::Error;

#[derive(Debug, Error)]
pub enum DenoiseError {
    #[error("audio i/o error: {0}")]
    AudioIo(#[from] hound::Error),
    #[error("file system error: {0}")]
    FileSystem(#[from] std::io::Error),
    #[error("sidecar invocation failed: {0}")]
    Sidecar(String),
    #[error("sidecar exited with status {status}: {stderr}")]
    SidecarExit { status: i32, stderr: String },
    #[error("unsupported sample rate {sample_rate} Hz; only 48000 Hz is supported")]
    UnsupportedSampleRate { sample_rate: u32 },
    #[error("unsupported bit depth {bit_depth}; only 16/24/32 bit PCM and 32 bit float are supported")]
    UnsupportedBitDepth { bit_depth: u16 },
    #[error("invalid parameter: {0}")]
    InvalidParameter(String),
    #[error("output file not produced by sidecar at {0}")]
    SidecarOutputMissing(String),
}

impl Serialize for DenoiseError {
    fn serialize<S>(&self, serializer: S) -> Result<S::Ok, S::Error>
    where
        S: serde::Serializer,
    {
        serializer.serialize_str(&self.to_string())
    }
}

pub type DenoiseResult<T> = Result<T, DenoiseError>;
