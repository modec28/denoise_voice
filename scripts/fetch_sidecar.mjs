#!/usr/bin/env node
/**
 * Download the prebuilt `deep-filter` binaries that Tauri bundles as sidecars.
 * Runs for either the current host triple or all known triples (`--all`).
 *
 * Kept as a standalone script (not a postinstall hook) so developers and CI
 * can fetch only the target they actually need, and to avoid repeatedly
 * hitting GitHub on every `npm install`.
 */
import { createWriteStream, existsSync, mkdirSync, chmodSync, statSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { pipeline } from "node:stream/promises";
import { arch, platform } from "node:os";

const DEEP_FILTER_RELEASE_TAG = "v0.5.6";
const DEEP_FILTER_RELEASE_VERSION = "0.5.6";
const GITHUB_RELEASE_BASE_URL =
  "https://github.com/Rikorose/DeepFilterNet/releases/download";
const EXECUTABLE_FILE_MODE = 0o755;
const EXPECTED_MINIMUM_BYTES = 20_000_000;

const TARGET_TRIPLES = {
  "x86_64-pc-windows-msvc": {
    remoteSuffix: "x86_64-pc-windows-msvc.exe",
    localSuffix: "x86_64-pc-windows-msvc.exe",
    executable: false,
  },
  "aarch64-apple-darwin": {
    remoteSuffix: "aarch64-apple-darwin",
    localSuffix: "aarch64-apple-darwin",
    executable: true,
  },
  "x86_64-apple-darwin": {
    remoteSuffix: "x86_64-apple-darwin",
    localSuffix: "x86_64-apple-darwin",
    executable: true,
  },
  "x86_64-unknown-linux-gnu": {
    remoteSuffix: "x86_64-unknown-linux-musl",
    localSuffix: "x86_64-unknown-linux-gnu",
    executable: true,
  },
};

const scriptDirectory = dirname(fileURLToPath(import.meta.url));
const projectRoot = resolve(scriptDirectory, "..");
const binariesDirectory = resolve(projectRoot, "src-tauri", "binaries");

function detectHostTriple() {
  const normalizedArchitecture = arch();
  const currentPlatform = platform();
  if (currentPlatform === "darwin") {
    return normalizedArchitecture === "arm64"
      ? "aarch64-apple-darwin"
      : "x86_64-apple-darwin";
  }
  if (currentPlatform === "win32") {
    return "x86_64-pc-windows-msvc";
  }
  if (currentPlatform === "linux") {
    return "x86_64-unknown-linux-gnu";
  }
  throw new Error(`unsupported host platform: ${currentPlatform}/${normalizedArchitecture}`);
}

function resolveTargetsFromArgs(args) {
  if (args.includes("--all")) {
    return Object.keys(TARGET_TRIPLES);
  }
  const explicitTargets = args.filter((value) => !value.startsWith("--"));
  if (explicitTargets.length > 0) {
    return explicitTargets;
  }
  return [detectHostTriple()];
}

async function downloadTarget(targetTriple) {
  const descriptor = TARGET_TRIPLES[targetTriple];
  if (!descriptor) {
    throw new Error(`unknown target triple: ${targetTriple}`);
  }
  const fileName = `deep-filter-${DEEP_FILTER_RELEASE_VERSION}-${descriptor.remoteSuffix}`;
  const sourceUrl = `${GITHUB_RELEASE_BASE_URL}/${DEEP_FILTER_RELEASE_TAG}/${fileName}`;
  const destinationPath = resolve(
    binariesDirectory,
    `deep-filter-${descriptor.localSuffix}`,
  );

  if (existsSync(destinationPath) && statSync(destinationPath).size > EXPECTED_MINIMUM_BYTES) {
    console.log(`skip ${targetTriple}: already present (${destinationPath})`);
    return;
  }

  console.log(`download ${targetTriple}: ${sourceUrl}`);
  const response = await fetch(sourceUrl, { redirect: "follow" });
  if (!response.ok) {
    throw new Error(`failed to download ${sourceUrl}: HTTP ${response.status}`);
  }
  if (!response.body) {
    throw new Error(`empty response body for ${sourceUrl}`);
  }

  await pipeline(response.body, createWriteStream(destinationPath));
  if (descriptor.executable) {
    chmodSync(destinationPath, EXECUTABLE_FILE_MODE);
  }

  const writtenSize = statSync(destinationPath).size;
  if (writtenSize < EXPECTED_MINIMUM_BYTES) {
    throw new Error(
      `downloaded file for ${targetTriple} is suspiciously small: ${writtenSize} bytes`,
    );
  }
  console.log(`  wrote ${destinationPath} (${writtenSize} bytes)`);
}

async function main() {
  mkdirSync(binariesDirectory, { recursive: true });
  const targets = resolveTargetsFromArgs(process.argv.slice(2));
  console.log(`fetching sidecar binaries for: ${targets.join(", ")}`);
  for (const target of targets) {
    await downloadTarget(target);
  }
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
