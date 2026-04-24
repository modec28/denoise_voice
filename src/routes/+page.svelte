<script lang="ts">
  import { convertFileSrc } from "@tauri-apps/api/core";
  import { open, save } from "@tauri-apps/plugin-dialog";
  import { analyzeAudio, enhanceAudio, previewEnhanceAudio } from "$lib/denoise_api";
  import type {
    AudioInfo,
    DeepFilterOptions,
    EnhanceOptions,
    EnhanceReport,
  } from "$lib/types";

  const ATTENUATION_LIMIT_DEFAULT_DB = 100;
  const POST_FILTER_BETA_DEFAULT = 0.02;
  const HIGH_PASS_DISABLED = 0;
  const OUTPUT_GAIN_MIN_DB = -12;
  const OUTPUT_GAIN_MAX_DB = 12;

  let expertMode = $state(false);
  let inputPath = $state<string | null>(null);
  let inputInfo = $state<AudioInfo | null>(null);

  let previewReport = $state<EnhanceReport | null>(null);
  let savedReport = $state<EnhanceReport | null>(null);

  let isPreviewing = $state(false);
  let isSaving = $state(false);
  let errorMessage = $state<string | null>(null);
  let statusMessage = $state<string | null>(null);

  let attenuationLimitDb = $state(ATTENUATION_LIMIT_DEFAULT_DB);
  let postFilterEnabled = $state(false);
  let postFilterBeta = $state(POST_FILTER_BETA_DEFAULT);
  let compensateDelay = $state(true);
  let highPassHz = $state(HIGH_PASS_DISABLED);
  let outputGainDb = $state(0);

  let originalAudioUrl = $derived(inputPath ? toAssetUrl(inputPath) : null);
  let previewAudioUrl = $derived(
    previewReport ? `${toAssetUrl(previewReport.outputPath)}?t=${previewReport.processingSeconds}` : null,
  );
  let isBusy = $derived(isPreviewing || isSaving);

  function toAssetUrl(path: string): string {
    return convertFileSrc(path);
  }

  async function pickInputFile() {
    errorMessage = null;
    statusMessage = null;
    const selected = await open({
      multiple: false,
      directory: false,
      filters: [{ name: "WAV audio", extensions: ["wav"] }],
    });
    if (typeof selected !== "string") {
      return;
    }
    inputPath = selected;
    inputInfo = null;
    previewReport = null;
    savedReport = null;
    try {
      inputInfo = await analyzeAudio(selected);
    } catch (error) {
      errorMessage = formatError(error);
    }
  }

  async function runPreview() {
    if (!inputPath || isBusy) {
      return;
    }
    errorMessage = null;
    statusMessage = null;
    isPreviewing = true;
    try {
      previewReport = await previewEnhanceAudio(inputPath, collectOptions());
      statusMessage = `미리듣기 준비됨 · 처리 ${previewReport.processingSeconds.toFixed(2)}s`;
    } catch (error) {
      errorMessage = formatError(error);
    } finally {
      isPreviewing = false;
    }
  }

  async function runSave() {
    if (!inputPath || isBusy) {
      return;
    }
    const defaultOutputName = suggestedOutputName(inputPath);
    const savedPath = await save({
      defaultPath: defaultOutputName,
      filters: [{ name: "WAV audio", extensions: ["wav"] }],
    });
    if (typeof savedPath !== "string") {
      return;
    }
    errorMessage = null;
    statusMessage = null;
    isSaving = true;
    try {
      savedReport = await enhanceAudio(inputPath, savedPath, collectOptions());
      statusMessage = `저장 완료: ${savedReport.outputPath}`;
    } catch (error) {
      errorMessage = formatError(error);
    } finally {
      isSaving = false;
    }
  }

  function collectOptions(): EnhanceOptions {
    return {
      deepFilter: collectDeepFilterOptions(),
      highPassHz: expertMode && highPassHz > 0 ? highPassHz : null,
      outputGainDb: expertMode && outputGainDb !== 0 ? outputGainDb : null,
    };
  }

  function collectDeepFilterOptions(): DeepFilterOptions {
    return {
      attenuation_limit_db: expertMode ? attenuationLimitDb : ATTENUATION_LIMIT_DEFAULT_DB,
      post_filter: expertMode ? postFilterEnabled : false,
      post_filter_beta: expertMode && postFilterEnabled ? postFilterBeta : POST_FILTER_BETA_DEFAULT,
      compensate_delay: expertMode ? compensateDelay : true,
    };
  }

  function suggestedOutputName(sourcePath: string): string {
    const lastSeparator = Math.max(sourcePath.lastIndexOf("/"), sourcePath.lastIndexOf("\\"));
    const baseName = lastSeparator >= 0 ? sourcePath.slice(lastSeparator + 1) : sourcePath;
    const dotIndex = baseName.lastIndexOf(".");
    const stem = dotIndex > 0 ? baseName.slice(0, dotIndex) : baseName;
    return `${stem}_denoised.wav`;
  }

  function formatError(error: unknown): string {
    if (error instanceof Error) {
      return error.message;
    }
    if (typeof error === "string") {
      return error;
    }
    return JSON.stringify(error);
  }

  function formatDb(value: number): string {
    if (!Number.isFinite(value)) {
      return "—";
    }
    return `${value.toFixed(1)} dBFS`;
  }

  function formatSeconds(value: number): string {
    return `${value.toFixed(2)} s`;
  }
</script>

<main class="app-shell">
  <header class="app-header">
    <div>
      <h1>Denoise</h1>
      <p class="subtitle">사람 목소리만 남기고 지지직 소리를 지웁니다</p>
    </div>
    <label class="mode-toggle">
      <input type="checkbox" bind:checked={expertMode} />
      <span>전문가 모드</span>
    </label>
  </header>

  <section class="dropzone">
    {#if inputPath}
      <div class="file-summary">
        <div class="file-path" title={inputPath}>{inputPath}</div>
        {#if inputInfo}
          <div class="file-meta">
            {inputInfo.sample_rate_hz / 1000} kHz ·
            {inputInfo.channels === 1 ? "mono" : `${inputInfo.channels}ch`} ·
            {formatSeconds(inputInfo.duration_seconds)} ·
            peak {formatDb(inputInfo.peak_dbfs)} ·
            rms {formatDb(inputInfo.rms_dbfs)}
          </div>
        {/if}
      </div>
    {:else}
      <div class="file-placeholder">
        <strong>1. WAV 파일을 선택하세요</strong>
        <span>48 kHz · 16/24/32-bit PCM 또는 32-bit float</span>
      </div>
    {/if}
    <button class="pick-button" onclick={pickInputFile} disabled={isBusy}>
      {inputPath ? "다른 파일 선택" : "파일 선택"}
    </button>
  </section>

  {#if originalAudioUrl}
    <section class="player-block">
      <div class="player-label">원본</div>
      <audio controls src={originalAudioUrl} preload="metadata"></audio>
    </section>
  {/if}

  {#if expertMode}
    <section class="controls">
      <div class="controls-header">2. 전문가 모드 조정</div>
      <div class="control">
        <div class="control-header">
          <label for="atten">노이즈 감쇠 강도</label>
          <span class="control-value">{attenuationLimitDb.toFixed(0)} dB</span>
        </div>
        <input
          id="atten"
          type="range"
          min={0}
          max={100}
          step={1}
          bind:value={attenuationLimitDb}
          disabled={isBusy}
        />
        <p class="control-hint">100 = 최대 제거, 0 = 원본 유지</p>
      </div>

      <div class="control">
        <div class="control-header">
          <label for="hpf">하이패스 (저주파 컷)</label>
          <span class="control-value">
            {highPassHz === HIGH_PASS_DISABLED ? "꺼짐" : `${highPassHz} Hz`}
          </span>
        </div>
        <input
          id="hpf"
          type="range"
          min={HIGH_PASS_DISABLED}
          max={200}
          step={5}
          bind:value={highPassHz}
          disabled={isBusy}
        />
        <p class="control-hint">바닥 울림·에어컨 험을 잘라내려면 80-120 Hz 권장</p>
      </div>

      <div class="control">
        <div class="control-header">
          <label for="gain">출력 게인</label>
          <span class="control-value">{outputGainDb > 0 ? "+" : ""}{outputGainDb.toFixed(1)} dB</span>
        </div>
        <input
          id="gain"
          type="range"
          min={OUTPUT_GAIN_MIN_DB}
          max={OUTPUT_GAIN_MAX_DB}
          step={0.5}
          bind:value={outputGainDb}
          disabled={isBusy}
        />
      </div>

      <div class="control toggles">
        <label>
          <input type="checkbox" bind:checked={postFilterEnabled} disabled={isBusy} />
          포스트 필터 (배경 잔향 한 번 더 제거)
        </label>
        {#if postFilterEnabled}
          <div class="nested-control">
            <label for="pf-beta">post-filter beta</label>
            <input
              id="pf-beta"
              type="number"
              min={0}
              max={0.5}
              step={0.01}
              bind:value={postFilterBeta}
              disabled={isBusy}
            />
          </div>
        {/if}
        <label>
          <input type="checkbox" bind:checked={compensateDelay} disabled={isBusy} />
          STFT 지연 보정
        </label>
      </div>
    </section>
  {/if}

  <section class="action-bar">
    <button
      class="secondary-button"
      onclick={runPreview}
      disabled={!inputPath || isBusy}
    >
      {isPreviewing ? "처리 중..." : expertMode ? "3. 미리듣기" : "2. 미리듣기"}
    </button>
  </section>

  {#if previewAudioUrl}
    <section class="player-block preview">
      <div class="player-label">변환 결과 미리듣기</div>
      <audio controls src={previewAudioUrl} preload="metadata"></audio>
      {#if previewReport}
        <div class="player-meta">
          peak {formatDb(previewReport.output.peak_dbfs)} ·
          rms {formatDb(previewReport.output.rms_dbfs)} ·
          처리 {formatSeconds(previewReport.processingSeconds)}
        </div>
      {/if}
    </section>
  {/if}

  <section class="action-bar">
    <button
      class="primary-button"
      onclick={runSave}
      disabled={!inputPath || isBusy}
    >
      {isSaving
        ? "저장 중..."
        : expertMode
        ? "4. 정리하고 저장"
        : "3. 정리하고 저장"}
    </button>
  </section>

  {#if statusMessage}
    <section class="status success">{statusMessage}</section>
  {/if}
  {#if errorMessage}
    <section class="status error">오류: {errorMessage}</section>
  {/if}

  {#if savedReport}
    <section class="report">
      <h2>처리 결과</h2>
      <table>
        <thead>
          <tr>
            <th></th>
            <th>Before</th>
            <th>After</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th>Peak</th>
            <td>{formatDb(savedReport.input.peak_dbfs)}</td>
            <td>{formatDb(savedReport.output.peak_dbfs)}</td>
          </tr>
          <tr>
            <th>RMS</th>
            <td>{formatDb(savedReport.input.rms_dbfs)}</td>
            <td>{formatDb(savedReport.output.rms_dbfs)}</td>
          </tr>
          <tr>
            <th>길이</th>
            <td>{formatSeconds(savedReport.input.duration_seconds)}</td>
            <td>{formatSeconds(savedReport.output.duration_seconds)}</td>
          </tr>
        </tbody>
      </table>
    </section>
  {/if}
</main>

<style>
  :root {
    color-scheme: light dark;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Malgun Gothic",
      "Apple SD Gothic Neo", sans-serif;
  }

  :global(body) {
    margin: 0;
    background: #f7f7f8;
    color: #111;
  }

  @media (prefers-color-scheme: dark) {
    :global(body) {
      background: #17171a;
      color: #eee;
    }
  }

  .app-shell {
    max-width: 720px;
    margin: 0 auto;
    padding: 28px 32px 48px;
    display: flex;
    flex-direction: column;
    gap: 18px;
  }

  .app-header {
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
  }

  .app-header h1 {
    margin: 0;
    font-size: 28px;
    letter-spacing: -0.02em;
  }

  .subtitle {
    margin: 4px 0 0;
    color: #666;
    font-size: 14px;
  }

  @media (prefers-color-scheme: dark) {
    .subtitle {
      color: #9a9a9a;
    }
  }

  .mode-toggle {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 13px;
    cursor: pointer;
  }

  .dropzone {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding: 18px 20px;
    border: 1px dashed #c6c6cc;
    border-radius: 12px;
    background: #fff;
  }

  @media (prefers-color-scheme: dark) {
    .dropzone {
      background: #1f1f24;
      border-color: #3a3a42;
    }
  }

  .file-placeholder {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }

  .file-placeholder strong {
    font-size: 15px;
  }

  .file-placeholder span {
    font-size: 12px;
    color: #888;
  }

  .file-summary {
    display: flex;
    flex-direction: column;
    gap: 6px;
    min-width: 0;
  }

  .file-path {
    font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, monospace;
    font-size: 12px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .file-meta {
    font-size: 12px;
    color: #666;
  }

  @media (prefers-color-scheme: dark) {
    .file-meta {
      color: #9a9a9a;
    }
  }

  .pick-button {
    align-self: flex-start;
    padding: 6px 14px;
    font-size: 13px;
    border-radius: 6px;
    border: 1px solid #c6c6cc;
    background: #fff;
    cursor: pointer;
  }

  .pick-button:hover:not(:disabled) {
    border-color: #555;
  }

  .pick-button:disabled {
    opacity: 0.5;
    cursor: not-allowed;
  }

  .player-block {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 14px 18px;
    border-radius: 10px;
    background: #fff;
    border: 1px solid #e5e5ea;
  }

  .player-block.preview {
    border-color: #2b7cff;
    background: #f0f6ff;
  }

  @media (prefers-color-scheme: dark) {
    .player-block {
      background: #1f1f24;
      border-color: #2a2a32;
    }

    .player-block.preview {
      background: #1d2a3f;
      border-color: #2b7cff;
    }
  }

  .player-label {
    font-size: 13px;
    font-weight: 600;
    color: #333;
  }

  @media (prefers-color-scheme: dark) {
    .player-label {
      color: #d6d6de;
    }
  }

  .player-meta {
    font-size: 11px;
    color: #888;
    font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, monospace;
  }

  audio {
    width: 100%;
    height: 36px;
  }

  .controls {
    display: flex;
    flex-direction: column;
    gap: 16px;
    padding: 18px 20px;
    border-radius: 12px;
    background: #fff;
    border: 1px solid #e5e5ea;
  }

  @media (prefers-color-scheme: dark) {
    .controls {
      background: #1f1f24;
      border-color: #2a2a32;
    }
  }

  .controls-header {
    font-size: 13px;
    font-weight: 600;
    color: #333;
    margin-bottom: -4px;
  }

  @media (prefers-color-scheme: dark) {
    .controls-header {
      color: #d6d6de;
    }
  }

  .control {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .control-header {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
  }

  .control-header label {
    font-size: 13px;
    font-weight: 600;
  }

  .control-value {
    font-size: 12px;
    font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, monospace;
    color: #555;
  }

  @media (prefers-color-scheme: dark) {
    .control-value {
      color: #b3b3bb;
    }
  }

  .control-hint {
    margin: 0;
    font-size: 11px;
    color: #888;
  }

  input[type="range"] {
    width: 100%;
  }

  .toggles {
    gap: 10px;
  }

  .toggles label {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 13px;
  }

  .nested-control {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-left: 22px;
    font-size: 12px;
  }

  .nested-control input[type="number"] {
    width: 80px;
  }

  .action-bar {
    display: flex;
    justify-content: flex-end;
  }

  .primary-button,
  .secondary-button {
    padding: 10px 22px;
    font-size: 14px;
    font-weight: 600;
    border-radius: 8px;
    border: none;
    cursor: pointer;
  }

  .primary-button {
    background: #2b7cff;
    color: white;
  }

  .primary-button:hover:not(:disabled) {
    background: #1e67e2;
  }

  .secondary-button {
    background: #e6ecf5;
    color: #1a3b7a;
  }

  .secondary-button:hover:not(:disabled) {
    background: #d2dcee;
  }

  @media (prefers-color-scheme: dark) {
    .secondary-button {
      background: #26324a;
      color: #b7caec;
    }

    .secondary-button:hover:not(:disabled) {
      background: #2f3e5c;
    }
  }

  .primary-button:disabled,
  .secondary-button:disabled {
    opacity: 0.5;
    cursor: not-allowed;
  }

  .status {
    padding: 10px 14px;
    border-radius: 8px;
    font-size: 13px;
  }

  .status.success {
    background: #e7f5e8;
    color: #1e6a2a;
  }

  .status.error {
    background: #fde7e7;
    color: #a4282a;
  }

  @media (prefers-color-scheme: dark) {
    .status.success {
      background: #1b3b22;
      color: #a5dfab;
    }

    .status.error {
      background: #3a1b1c;
      color: #f0a7a8;
    }
  }

  .report {
    padding: 16px 20px;
    border-radius: 12px;
    background: #fff;
    border: 1px solid #e5e5ea;
  }

  @media (prefers-color-scheme: dark) {
    .report {
      background: #1f1f24;
      border-color: #2a2a32;
    }
  }

  .report h2 {
    margin: 0 0 10px;
    font-size: 15px;
  }

  table {
    width: 100%;
    font-size: 13px;
    border-collapse: collapse;
  }

  table th,
  table td {
    padding: 6px 8px;
    text-align: left;
  }

  thead th {
    border-bottom: 1px solid #e5e5ea;
    font-weight: 600;
  }

  tbody th {
    color: #666;
    font-weight: 500;
    width: 80px;
  }
</style>
