# Denoise

DeepFilterNet 3 기반 음성 노이즈 제거 데스크톱 앱. 사람 목소리만 남기고 배경의 "지지직" 같은 광대역 노이즈를 제거합니다.

## 구성

- **프론트엔드**: SvelteKit + TypeScript + Vite
- **백엔드**: Rust (Tauri 2)
- **디노이징 엔진**: [DeepFilterNet 3](https://github.com/Rikorose/DeepFilterNet) 공식 prebuilt 바이너리를 Tauri 사이드카로 번들
- **지원 입력**: 48 kHz WAV (16/24/32-bit PCM, 32-bit float)

## 개발 환경

### 사전 요구사항

- Rust stable (1.77+)
- Node.js 20+
- 플랫폼별 Tauri 의존성: https://tauri.app/start/prerequisites/

### 로컬 실행

```bash
npm install
npm run fetch:sidecar     # 호스트 플랫폼용 deep-filter 바이너리 다운로드
npm run tauri dev
```

### 로컬 배포용 번들 빌드

```bash
npm run fetch:sidecar
npm run tauri build
```

macOS는 `.app`/`.dmg`, Windows는 `.msi`, Linux는 `.deb`/`.AppImage`가 `src-tauri/target/release/bundle/`에 생성됩니다.

## Windows MSI 릴리즈

GitHub Actions에서 태그 푸시로 Windows MSI를 자동 빌드하고 Release에 업로드합니다.

```bash
git tag v0.1.0
git push origin v0.1.0
```

릴리즈는 초안(draft) 상태로 생성되므로, GitHub UI에서 내용을 확인한 뒤 publish 하세요.

## 라이선스 및 크레딧

- 이 앱: MIT
- DeepFilterNet: MIT/Apache-2.0 (https://github.com/Rikorose/DeepFilterNet)
