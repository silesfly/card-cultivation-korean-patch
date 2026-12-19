# 카패수선전(卡牌修仙传, Card Cultivation) 한국어 패치 — 업데이트 이어받기판

Steam 게임 **카패수선전(卡牌修仙传, Card Cultivation, App 2963600)**의 비공식 한국어 패치를 게임 업데이트에 맞춰 계속 배포하는 저장소입니다.

현재 배포 버전은 **v2.4.1.0_beta-20261220**입니다. 게임 버전 **2.4.1.0_beta**의 **2026-12-18 업데이트**(Steam 빌드 `27473411`)에 대응하는 **2026-12-20 재배포판**입니다.

> **기배포 `v2.4.1.0_beta-20261218` 대비 변경 사항**
>
> - **P0 설치·복구 안정화** — 재설치 중에는 기존 패치와 교체 예정 패치의 해시를 따로 기록합니다. 중단되면 1번(설치)으로 다시 실행하세요. 남은 파일을 이어서 처리하고, 스팀 업데이트로 바뀐 파일은 새 원본으로 다시 백업합니다(빌드 ID가 없는 레거시 기록은 이전 기록 시각을 기준으로 판정하며, 설치가 끝날 때까지 그 시각을 갱신하지 않습니다).
>   중단 상태에서 바로 2번(복구)을 실행하면 아직 처리하지 못한 새 원본 파일이 현재 파일 SHA-256 불일치로 감지되어 백업을 지우지 않고 보존합니다. 이 경우 1번으로 다시 설치하거나 스팀 무결성 검사 뒤 다시 설치하세요.
>   상태·레거시 백업 읽기, 백업 폴더 탐색 또는 복구 검증에 실패하거나 미등록 파일이 있으면 백업을 지우지 않습니다.
>   복구 후 백업 폴더 정리 중 오류가 발생해 일부만 남았을 수 있음(수동 확인 필요) 경고가 나오면 KoreanPatch_backup을 직접 확인하세요.
> - **타 모드 BepInEx 보존** — 레거시 설치 기록(`cheat.json`)이 확인되면 2번 복구 시 전용 `CardCultivationCheat.dll`만 제거하고, 파일별 소유 기록이 없는 BepInEx, dotnet, winhttp.dll, doorstop_config.ini, .doorstop_version은 보존합니다.
> - **P1 이미지 3종** — `tools/image_specs.py`, `tools/image_assets/logos_icon_ko.png`: `UI/UISprites/Common.dat/play06`, `UI/UISprites/Common.dat/QQgroup`, `UI/UISprites/Logos.dat/icon` 한글화를 반영했습니다. `Logos.dat/icon`은 로드할 때 1024×1024·RGBA·완전 불투명(`min(alpha)=255`) 규격을 검증합니다. 이미지 사양은 `HEAD` 기준 1,679개에 신규 3종(`play06`, `QQgroup`, `Logos.dat/icon`)을 더해 총 1,682개입니다.

[다운로드](https://github.com/silesfly/card-cultivation-korean-patch/releases/latest) · [업데이트 내역](https://github.com/silesfly/card-cultivation-korean-patch/releases/tag/v2.4.1.0_beta-20261220)

## 원작자와 이어받은 경위

- 이 패치의 번역, 한국어 이미지, 빌드 도구와 설치 프로그램은 **keyrose** 저장소의 작업자분들(KimTaeHyeon, ddkkn)이 만들었습니다. 원본 저장소: <https://github.com/keyrose/Card-Cultivation-Korean>
- 원본의 마지막 배포는 게임 2.3.0.15_beta(2026-11-03 업데이트, Steam 빌드 `26398727`)에 대응한 `v1.0.5`입니다.
- 그 뒤 게임이 네 차례(11-11, 11-30 신규 콘텐츠, 12-07 두 차례) 업데이트되면서 새 텍스트가 번역되지 않은 상태로 남았습니다.
- 그래서 이용자들이 계속 패치를 쓸 수 있도록 원본 커밋 이력을 그대로 이어받아 새 게임 버전에 맞춘 업데이트를 배포합니다.
- **원작자가 요청하면 바로 내리거나 원작자 저장소로 넘기겠습니다.** 원작자는 이 저장소의 Issues에 남겨 주세요.

## 권리

- 번역문, 한국어 이미지 사양, 빌드 도구와 설치 프로그램의 권리는 원작자에게 있습니다. 원본에는 라이선스가 표시되어 있지 않으므로, 이 저장소도 원작자 작업물에 새 라이선스를 붙이지 않습니다.
- 이 저장소에서 새로 만든 `tools/update_chunks.py`만 MIT 라이선스를 따릅니다(파일 머리말 참고).
- 포함 글꼴(Noto Serif KR, Noto Sans KR, East Sea Dokdo, Song Myung)은 SIL Open Font License 1.1을 따릅니다(`tools/fonts/OFL.txt`).
- 게임 원본 파일은 저장소와 배포 ZIP에 들어 있지 않습니다. 설치 프로그램이 사용자 PC의 게임 파일에 번역·글꼴·이미지를 직접 적용합니다.

## 이어받기판에서 달라진 점

- 버전 규칙: `v<게임 버전>-<대응한 게임 업데이트 날짜>` 형식을 씁니다. 원본의 `v1.0.x` 번호는 이어 쓰지 않습니다.
- 원본 v1.0.4~v1.0.5에 있던 **치트 메뉴(BepInEx, F1)는 넣지 않습니다.** 레거시 설치 기록(cheat.json)이 확인되면 2번 복구 시 전용 CardCultivationCheat.dll만 제거합니다. 파일별 소유 기록이 없는 BepInEx, dotnet, winhttp.dll, doorstop_config.ini, .doorstop_version은 보존합니다.
- 게임 업데이트 대응 도구 `tools/update_chunks.py`를 추가했습니다.

## 설치 방법

1. 게임을 종료합니다.
2. 릴리스의 `CardCultivation_KoreanPatch_v2.4.1.0_beta-20261220.zip`을 받아 압축을 풀고 `CardCultivation_KoreanPatch.exe`를 실행한 뒤 **1번(설치)**을 고릅니다.
   - 원본 v1.0.x를 설치했거나 스팀 업데이트로 한글이 풀린 상태여도 그대로 설치하면 됩니다. 업데이트된 파일은 새 원본으로 백업한 뒤 패치합니다. 설치가 중간에 중단돼도 1번(설치)으로 다시 실행하면 남은 파일을 이어서 처리하고 스팀 업데이트로 바뀐 파일도 새 원본으로 다시 백업합니다.
   - 중단 상태에서 2번(복구)을 바로 실행하면 아직 처리하지 못한 새 원본 파일이 해시 불일치로 감지되어 백업을 지우지 않고 보존합니다. 이때는 1번으로 다시 설치하거나 스팀 무결성 검사를 한 뒤 다시 설치하세요.
   - 기존에 자동 재적용을 설정했다면 새 `CardCultivation_KoreanPatch.exe`에서 **1번(설치) 후 3번(자동 재적용 설정)도 다시 선택하세요.** 1번만으로는 게임 폴더에 복사된 구버전 실행 파일이 교체되지 않습니다.
3. 게임 실행 → **설정(Options) → Language → `한국어`**
4. 제거는 같은 exe의 **2번(원본으로 복구)**입니다.
5. **3번(자동 재적용 설정)**으로 나오는 한 줄을 스팀 실행 옵션(라이브러리 → 게임 우클릭 → 속성 → 일반 → 실행 옵션)에 넣으면, 업데이트로 패치가 풀려도 게임을 켤 때 자동으로 다시 적용합니다.

영어 언어 자리를 한국어로 바꾸는 방식이라 패치 후에는 영어 대신 한국어가 나옵니다.

![타이틀](docs/screenshot_title.jpg)
![게임 화면](docs/screenshot_intro.jpg)

## 진행 현황

- 텍스트 15,559개 항목 중 빈 항목 32개를 제외한 15,527개 번역(중국어 원문 기준, 영어 참고)
- 이미지 속 글자 약 1,600개 한글화(`tools/image_specs*.py`): 타이틀 로고, 메뉴·버튼, 본문 아이콘(품질·오행), 카드 배지(경지·품질), 이펙트 글자, 튜토리얼 카드·설명 이미지, 무공서 표지, 아이템·스킬·무기 아이콘, `play06`, `QQgroup`, `Logos.dat/icon`(이미지 사양 총 1,682개)
  - 언어별 이미지는 간체 중국어 원본으로 만든 한국어 이미지를 네 언어 번들 모두에 넣습니다.
  - 미처리: 읽을 수 없는 장식 문양(부적 문양, 종 표면 무늬 등)

## 구조

```
tools/
  common.py        경로 설정, .dat 복호화(4바이트 XOR, UnityFS 헤더로 키 유도)
  luban.py         Luban 바이너리 테이블 reader/writer
  extract.py       LubanTables.dat → source/textmapper.json (원문 추출)
  chunks.py        번역 작업 청크 생성 (1단계: 용어, 2단계: 본문)
  update_chunks.py 게임 업데이트 뒤 새로 생기거나 원문이 바뀐 항목만 청크로 생성 (이어받기판 추가)
  merge.py         translation/raw/*.json 검증(태그/자리표시자) → translation/ko.json
  build_font.py    게임 폴백 폰트(FZLiBian)에 Noto Serif KR 한글 글리프 병합
  build.py         번역·폰트를 적용한 게임 파일을 build/ 에 생성
  imgedit.py       이미지 속 글자 지우기(마스크+인페인트) 및 한국어 다시 그리기
  image_specs*.py  이미지별 한글화 사양 (preview_images.py 로 전/후 비교)
  fonts/           Noto Serif/Sans KR, East Sea Dokdo, Song Myung (SIL OFL)
  installer.py     배포용 설치 프로그램 (exe 로 묶임)
  release.py       릴리스 zip 생성
  install.py       build/ 를 게임 폴더에 설치 (원본은 backup/), `restore` 로 복구
source/textmapper.json   원문 (key, zh, zht, en, ru)
translation/STYLE.md     번역 지침·핵심 용어집
translation/raw/         번역 결과 (대표 키 → 한국어). 이름순으로 적용되며 나중 파일이 앞 파일을 덮어씀
translation/ko.json      최종 번역 (키 → 한국어, merge.py 가 생성)
```

## 작동 원리

- 모든 게임 텍스트는 `StreamingAssets/LubanTables.dat` 안의 `lang_tbtextmapper` 테이블에 (키, 간체, 번체, 영어, 러시아어) 형태로 들어 있습니다. 영어 열을 한국어로 바꾸고, `lang_tblanguages`의 표시명을 `한국어`로 바꿉니다.
- 기본 TMP 폰트 아틀라스에는 한글이 없지만, 누락 글자는 동적 폴백 폰트 `FangZhengLiBian_GBK_0_SDF_Fallback`이 원본 TTF에서 런타임 생성합니다. 그래서 그 TTF(`resources.assets`, `Entities/Timer.dat` 안의 Font)에 한글 글리프를 병합합니다.

## 빌드 & 설치 (개발용)

필요: Python 3, `pip install UnityPy fonttools opencv-contrib-python-headless`. 게임 폴더가 기본 경로가 아니면 `CC_GAME_DIR` 환경 변수로 지정합니다. 게임은 종료한 상태에서:

```bash
cd tools
python merge.py      # 번역 검증·병합
python build.py      # build/ 에 패치 파일 생성
python install.py    # 게임 폴더에 설치 (최초 1회 원본 백업)
python install.py restore   # 원본 복구
```

릴리스 만들기: `cd tools && python release.py 2.4.1.0_beta-20261220` → `dist/CardCultivation_KoreanPatch_v2.4.1.0_beta-20261220.zip` (PyInstaller 필요: `pip install pyinstaller`, Windows에서 실행)

## 다음 게임 업데이트 대응 방법 (유지보수용)

1. `backup/`을 지우고 `git show HEAD:source/textmapper.json > /tmp/old.json`으로 이전 원문을 보관한 뒤 `python extract.py`로 새 원문을 뽑습니다.
2. `python update_chunks.py /tmp/old.json <단계>`로 새로 생기거나 원문이 바뀐 항목만 `work/<단계>/`에 청크로 만듭니다. **`<단계>`는 `translation/raw/`에 아직 없는 접두어여야 합니다**(현재 `p1`~`p4` 사용 중 → 다음은 `p5`). 이미 있는 접두어를 주면 도구가 멈춥니다.
3. 번역 결과를 `translation/raw/<단계>_NN.json`({키: 한국어})으로 저장하고 `python merge.py`로 검증합니다(`translation/problems.txt`).
4. 새 이미지 속 글자는 `image_specs*.py`에 사양을 추가합니다.
5. `python build.py` → `python install.py`로 확인한 뒤 `python release.py <버전>`으로 배포합니다.

## 오류 제보

이 저장소의 [Issues](https://github.com/silesfly/card-cultivation-korean-patch/issues)에 문제가 생긴 장소·상황, 문구나 스크린샷, 사용한 패치 버전을 적어 주세요.
