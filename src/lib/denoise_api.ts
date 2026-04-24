import { invoke } from "@tauri-apps/api/core";
import type { AudioInfo, EnhanceOptions, EnhanceReport } from "./types";

export async function analyzeAudio(path: string): Promise<AudioInfo> {
  return invoke<AudioInfo>("analyze_audio", { path });
}

export async function enhanceAudio(
  inputPath: string,
  outputPath: string,
  options: EnhanceOptions,
): Promise<EnhanceReport> {
  return invoke<EnhanceReport>("enhance_audio", {
    inputPath,
    outputPath,
    options: serializeEnhanceOptions(options),
  });
}

export async function previewEnhanceAudio(
  inputPath: string,
  options: EnhanceOptions,
): Promise<EnhanceReport> {
  return invoke<EnhanceReport>("preview_enhance_audio", {
    inputPath,
    options: serializeEnhanceOptions(options),
  });
}

function serializeEnhanceOptions(options: EnhanceOptions) {
  return {
    deepFilter: options.deepFilter,
    highPassHz: options.highPassHz ?? null,
    outputGainDb: options.outputGainDb ?? null,
  };
}
