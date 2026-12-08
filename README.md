# Nareun Shake + Nareun Text

Final Cut Pro 자막과 타이틀에 사용하는 왜곡·진동·등장·글리치 효과 모음입니다.

> 현재 로컬 패키지: `v2.0.1` · Motion Effect 15종 + 편집 가능한 Motion Title 1종 · macOS PKG/ZIP 설치 패키지

v2.0.1은 구조·패키지 검사와 Motion의 Character Pop 샘플 프레임 비교를 통과했습니다. `install.command`로 설치한 효과 15종·타이틀 1종은 원본과 SHA-256이 일치합니다. macOS Installer를 통한 PKG 실행과 Final Cut Pro의 실시간 FPS 비교는 아직 실행하지 않았습니다.

`Nareun Shake` 효과는 기존 타이틀의 텍스트, 폰트, 크기, 색상과 위치를 바꾸지 않고 렌더링된 타이틀 전체에 적용됩니다. 실제 글자별 애니메이션이 필요한 `Character Pop`은 `Nareun Text`의 별도 타이틀 프리셋으로 제공합니다.

설치 패키지에는 실행에 필요한 템플릿이 모두 포함되어 있습니다. Final Cut Pro만 있으면 되며 Motion, Python, Homebrew 또는 서드파티 플러그인은 필요하지 않습니다.

## 라인업과 공개 컨트롤

### 왜곡·진동

| 효과 | 용도 | 공개 컨트롤과 내부 범위 |
| --- | --- | --- |
| `Wave` | 연속 파형 왜곡 | `Strength` 0–30px, `Wavelength` 80–480px, `Speed` 0–120, `Vertical Direction` |
| `Underwater Wobble` | 유기적인 수중 굴절 | `Strength` 0–80, `Ripple Size` 0.75–6, `Speed` 0–1.5 |
| `Circular Ripple` | 중심에서 퍼지는 원형 물결 | `Strength` 0–32, `Speed` 분당 12–240회, `Center` |
| `Wave Stop Motion` | 웨이브 모양을 프레임 단위로 유지 | `Strength`, `Wavelength`, `Speed`, `Stop Motion Speed` 1–12fps, `Vertical Direction` |
| `Circular Ripple Stop Motion` | 원형 물결 모양을 프레임 단위로 유지 | `Strength`, `Speed`, `Stop Motion Speed` 1–12fps, `Center` |
| `Natural Shake` | 불규칙한 위치 흔들림 | `Strength` 0–24px, `Speed` 초당 0.5–8회, `Irregularity` |
| `Rotation Shake` | 좌우 회전 진동 | `Strength` 0–6°, `Speed` 분당 30–360회 |
| `Earthquake` | 강한 이동·회전·잔상 | `Strength`, `Speed` 0–30, `Afterimage` 1–5, `Epicenter` |

### 새 텍스트 효과

| 효과 | 용도 | 공개 컨트롤과 내부 범위 |
| --- | --- | --- |
| `Text Boil Stop Motion` | 손으로 매 프레임 다시 그린 듯 유기적으로 변하는 글자 | `Strength` 0–48, `Distortion Size` 0.4–3.5, `Speed` 0–1.8, `Stop Motion Speed` 1–12fps |
| `Impact Punch` | 순간 확대와 반동으로 단어 강조 | `Strength` 최대 +35%, `Speed` 정착 시간 0.60–0.08초, `Bounce` 0–2, `Blur` 0–36 |
| `Elastic Wobble` | 가로·세로가 반대로 늘어나는 고무 반동 | `Strength` 가로 +35%·세로 −28%, `Speed` 정착 시간 0.80–0.14초, `Bounce` 0–2 |
| `Glitch Slice` | 가로 동기 어긋남과 RGB 분리 | `Strength` 0–80, `Slice Size` 두께 1–10·간격 3–14, `Speed` 0–240, `RGB Split` 0–100 |
| `Echo Trail` | 움직이는 자막 뒤로 이어지는 잔상 | `Movement` 0–40px, `Speed` 분당 12–240회, `Trail Length` 1–12, `Spacing` 0.1–0.6, `Decay` 0.1–0.95 |
| `Blur Reveal` | 방향성 흐림이 걷히며 등장 | `Blur` 0–80, `Speed` 정착 시간 0.90–0.08초, `Direction` −90–90° |
| `Print Jitter` | 인쇄물처럼 미세하게 흔들리는 색판과 입자 | `Jitter` 0–4px, `Speed` 초당 1–12회, `Color Offset` 0–16, `Grain` 0–0.18 |

### 편집 가능한 타이틀

| 타이틀 | 용도 | 공개 컨트롤 |
| --- | --- | --- |
| `Character Pop` | 실제 글자가 한 글자씩 튀어오르며 등장 | 텍스트 직접 편집, `Font`, `Size`, `Color`, `Speed`, `Spread`, `Graphics HDR Level` |

모든 연속 움직임에는 `Speed`를 제공합니다. 편집 화면에서는 슬라이더를 0–100으로 통일했으며, 내부적으로는 위 표의 실사용 범위에 매핑됩니다. 의미가 모호하고 `Strength`와 겹치는 `Mix`는 공개하지 않습니다.

## 다운로드와 설치

현재 배포본은 Final Cut Pro 외에 다른 앱이나 서드파티 플러그인이 없어도 사용할 수 있도록 필요한 효과·타이틀 파일과 설치 스크립트를 모두 포함합니다.

| 패키지 | 용도 | 다운로드 |
| --- | --- | --- |
| PKG | macOS Installer로 설치하는 권장 방식 | **[Nareun Shake PKG 다운로드](./Nareun_Shake_Install.pkg?raw=1)** |
| ZIP | `install.command`로 설치하는 대체 방식 | **[Nareun Shake ZIP 다운로드](./Nareun_Shake_Install.zip?raw=1)** |

### PKG 설치

1. `Nareun_Shake_Install.pkg`를 다운로드해 더블클릭합니다.
2. macOS Installer의 안내에 따라 설치합니다.
3. Final Cut Pro가 실행 중이었다면 다시 실행합니다.

현재 PKG는 Apple Developer ID로 서명되지 않았습니다. macOS가 실행을 차단하면 Finder에서 PKG를 Control-클릭해 `열기`를 선택하거나 `시스템 설정 > 개인정보 보호 및 보안 > 확인 없이 열기`를 선택합니다.

설치 패키지에는 완성된 효과 15종과 타이틀 1종이 모두 포함되므로 Final Cut Pro 외의 앱, 서드파티 플러그인, Python, Homebrew는 필요하지 않습니다.

### ZIP 설치

ZIP을 풀고 `install.command`를 더블클릭합니다. 스크립트가 아래 두 위치에 파일을 복사하고 원본과 설치본을 대조합니다.

- 효과: `~/Movies/Motion Templates.localized/Effects.localized/Nareun Shake.localized`
- 타이틀: `~/Movies/Motion Templates.localized/Titles.localized/Nareun Text.localized`

이전 개발 과정에서 생긴 이 제품의 `… copy`, `… copy N` 테스트 복제본만 정리하며, 이름이 다른 사용자 템플릿은 보존합니다.

다운로드한 파일의 무결성을 확인하려면 다음 SHA-256 값을 사용할 수 있습니다.

```text
Nareun_Shake_Install.pkg  cbd78a380d0e58288b7dd1e24e446f6994c979d7946b825ce6406051729472df
Nareun_Shake_Install.zip  b15efe5cf315d63c022bd06707b07871cfaad2a438ef6028786857409bb93643
```

## 사용 방법

### 기존 자막에 효과 적용

1. Final Cut Pro 타임라인에서 효과를 적용할 클립이나 타이틀을 선택합니다.
2. 효과 브라우저(`Command-5`)를 열고 `Nareun Shake`를 찾습니다.
3. 원하는 효과를 클립에 드래그합니다.
4. 비디오 인스펙터에서 공개된 컨트롤을 조절합니다.

`Impact Punch`, `Elastic Wobble`, `Blur Reveal`은 클립 시작 지점에서 한 번 실행됩니다. `Wave`, `Shake`, `Glitch`, `Echo`, `Print Jitter` 계열은 클립 길이에 맞춰 계속 움직입니다.

스탑모션 효과에서 `Speed`는 왜곡 자체의 진행 속도이고 `Stop Motion Speed`는 초당 새 모양으로 갱신되는 횟수입니다. 배경 영상은 계속 재생하고 자막만 홀드하려면 효과를 배경 영상이 아닌 별도의 자막·타이틀 클립에 적용합니다.

### Character Pop 사용

1. 타이틀 브라우저에서 `Nareun Text > Character Pop`을 타임라인으로 드래그합니다.
2. 뷰어나 텍스트 인스펙터에서 문구와 글꼴을 바꿉니다.
3. `Speed`로 글자 반동의 정착 속도, `Spread`로 글자 사이 애니메이션 겹침을 조절합니다.

`Character Pop`은 일반 효과가 아니라 편집 가능한 타이틀입니다. 그래서 실제 글자 단위로 움직이며, 기존 자막 클립 위에 효과처럼 드래그하는 방식은 아닙니다.

## v2.0.1 변경 사항

- Character Pop에 남아 있던 다른 글자 애니메이션 23개를 제거했습니다. Bounce In과 Speed·Spread 매핑만 남겨 문서 크기를 210,604바이트에서 26,211바이트로 줄였습니다. 텍스트·스타일·공개 컨트롤·타이밍 마커는 보존했습니다.
- 효과 15종의 렌더 설정·기본값은 그대로 유지했습니다. 중복 필터와 끊긴 공개 채널·rig·미디어·스타일 참조를 검사합니다.
- 일반 Final Cut Pro/Motion 앱 이름과 Creator Studio 앱 이름을 모두 지원하도록 개발용 경로 탐색을 수정했습니다.
- PKG의 설치 스크립트가 이중 압축되던 오류를 고쳤습니다. 최종 패키지를 다시 풀어 설치 스크립트의 실행 권한과 모든 템플릿의 바이트를 대조합니다.
- 설치기는 정확히 `… copy` 또는 `… copy 숫자`인 테스트 폴더만 정리하며, PKG도 필수 원본 파일을 확인한 뒤 설치를 시작합니다.

파일 경량화와 XML 파싱 시간 감소는 확인했지만, 이를 실시간 렌더 속도 향상률로 환산하지 않습니다. 잔상 수·블러·노이즈·해상도를 낮추는 품질 변경은 적용하지 않았습니다.

## v2.0.0 변경 사항

- `Text Boil Stop Motion`, `Impact Punch`, `Elastic Wobble`, `Glitch Slice`, `Echo Trail`, `Blur Reveal`, `Print Jitter` 효과 7종을 추가했습니다.
- 실제 글자별 애니메이션을 사용하는 `Nareun Text > Character Pop` 타이틀을 추가했습니다.
- 연속·반동 애니메이션의 속도를 모두 조절할 수 있게 하고, 각 슬라이더를 자막 편집용 범위로 제한했습니다.
- PKG와 ZIP이 효과 15종과 타이틀 1종을 함께 설치하고 파일 단위로 검증하도록 설치기를 갱신했습니다.
- 외부 앱이나 서드파티 플러그인 없이 Final Cut Pro만으로 사용할 수 있는 자기 완결형 패키지 구조를 유지했습니다.

## v1.4.0 변경 사항

- 01:00–01:02 레퍼런스의 8프레임 홀드 주기를 반영해 기본 스탑모션 갱신율을 3fps로 설정했습니다.
- 왜곡 파라미터만 계단화하던 `Discrete`(Quantize)를 제거하고, Wave/Ripple 왜곡 뒤에 최종 타이틀 프레임을 유지하는 `Strobe` 필터를 배치했습니다.
- `Stop Motion Speed`를 추가해 초당 1–12개의 왜곡 모양 범위에서 홀드 주기를 조절할 수 있습니다. 기존 `Speed`는 파형/리플의 진행 속도를 독립적으로 조절합니다.
- 배경은 연속 재생하고 자막만 홀드하려면 스탑모션 프리셋을 별도 타이틀/자막 클립에 적용해야 합니다.
- 설치 시 기존 개발 테스트 복제본만 자동 정리해 Final Cut Pro의 `Nareun Shake` 목록을 정식 8종 중심으로 유지합니다.

## v1.3.2 변경 사항

- `Wave Stop Motion`·`Circular Ripple Stop Motion`을 공간 왜곡 + `Discrete`(Quantize) 조합으로 복원했습니다.
- Motion의 아래→위 파라미터 동작 계산 순서에 맞춰 Rate/Oscillate를 먼저 계산하고 Quantize가 마지막에 적용되도록 순서를 수정했습니다. 이제 왜곡 모양이 일정 프레임 동안 유지된 뒤 다음 단계로 튑니다.
- 파형/리플의 이동값 자체를 계단화하므로 단순 Wave나 원본 전체 스터터가 아닙니다.
- v1.3.0에서 설치된 독립 `Stop Motion` 프리셋은 업데이트 시 자동으로 정리합니다.
- 모든 효과 파일과 설치 결과를 파일 단위로 검증하고, macOS AppleDouble 사이드카 파일을 설치 후 정리합니다.
- 패키지에 필요한 효과 파일만 포함하고, 설치 사용자에게 Motion·Python·Homebrew 의존성이 없도록 유지했습니다.

## 재생성

Final Cut Pro와 Motion이 설치된 개발 Mac에서 `python3 build_effects.py`를 실행하면 효과 15종과 타이틀 1종을 다시 생성하고 구조를 검사한 뒤 자기 완결적인 ZIP과 PKG 설치 패키지를 만듭니다. 일반 앱 이름과 Creator Studio 앱 이름을 모두 지원합니다. Motion과 Python은 재생성에만 필요하며 설치 패키지 사용자에게는 필요하지 않습니다.

개발용 회귀 검사는 `python3 -m unittest discover -s tests -v`로 실행합니다. Apple 원본 템플릿과 macOS 패키지 도구가 필요하며 실제 사용자 폴더에는 설치하지 않습니다.
