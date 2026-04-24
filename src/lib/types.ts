export type AudioInfo = {
  sample_rate_hz: number;
  channels: number;
  bits_per_sample: number;
  duration_seconds: number;
  peak_dbfs: number;
  rms_dbfs: number;
};

export type DeepFilterOptions = {
  attenuation_limit_db?: number;
  post_filter?: boolean;
  post_filter_beta?: number;
  compensate_delay?: boolean;
};

export type EnhanceOptions = {
  deepFilter: DeepFilterOptions;
  highPassHz?: number | null;
  outputGainDb?: number | null;
};

export type EnhanceReport = {
  input: AudioInfo;
  output: AudioInfo;
  processingSeconds: number;
  outputPath: string;
};

export type ProcessingPhase =
  | { kind: "idle" }
  | { kind: "analyzing" }
  | { kind: "ready"; info: AudioInfo }
  | { kind: "processing"; startedAt: number }
  | { kind: "done"; report: EnhanceReport }
  | { kind: "error"; message: string };
