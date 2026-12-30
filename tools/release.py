"""배포용 패치 설치 파일 만들기.

python release.py <버전>      예: python release.py 2.4.1.0_beta-20261218  (게임 버전-업데이트 날짜)

1. build.py 를 돌리면서 바꾼 이미지를 모두 모은다
2. dist/payload/ 에 번역(ko.json), 이미지(PNG, 중복 제거), 한글 글꼴, manifest.json 작성
3. PyInstaller 로 installer.py 를 exe 하나로 묶고 zip 으로 압축 (dist/CardCultivation_KoreanPatch_v<버전>.zip)
"""
import hashlib
import io
import json
import shutil
import subprocess
import sys
import zipfile

import build
from common import KR_FONT, ROOT, TRANS_DIR, original
from ui_fix import UI_FIX_BUNDLES

DIST = ROOT / "dist"
PAYLOAD = DIST / "payload"
EXE_NAME = "CardCultivation_KoreanPatch"

# 직전 공개판 v2.4.1.0_beta-20261220 manifest의 게임 원본 SHA-256 (옛 state 순정 판별용)
KNOWN_ORIGINALS = {
    "StreamingAssets/ArtData/Card.dat": "1cecc0cec75bf918c55ae7d660293b03387b992115c42561be825eb864ad5e36",
    "StreamingAssets/ArtData/Items.dat": "a4be37d21117c3a52daf2dc68a39a93a803f11788226e7c3b4103ebe3b1ab318",
    "StreamingAssets/ArtData/Skill.dat": "d20c817764bbf52c5a82581f7dbf4cffdeb6cf516c7b3b8e719dc02009503b68",
    "StreamingAssets/ArtData/Weapon.dat": "2f8f7d6560fae299e3eee9fd86a480600818f058734e19bd8e98b260ba653e3d",
    "StreamingAssets/Effect.dat": "ae708964b75d88c564a96c9e394bbb07022ad739947a8b804f2bf907c8e6e0bb",
    "StreamingAssets/Entities/Effect.dat": "59ccb8a04101aeeff8694787201acf9fe9833e33ba9996a8ca30a6055508260b",
    "StreamingAssets/Entities/Timer.dat": "a95c8f63e09f5fb67d97350f815b1c859021066c0b29db309d709f6b95904e6a",
    "StreamingAssets/Entities/Tips.dat": "84c91ee2821510c155d077c2053347a3459a473c25b77649681aca1b328281ac",
    "StreamingAssets/Localization/ChineseSimplified.dat": "28c991fb346443a1ee39fcba67473a1f9278e2a8a58832d0b860a6b49487a447",
    "StreamingAssets/Localization/ChineseTraditional.dat": "f685db1b9e1957348d7ebf9131d29edaeb633b96339039c6f9076981fb8d9dfe",
    "StreamingAssets/Localization/English.dat": "775804e5a55a1c444bc8881ba5ef279002e7a19a6ccbb10a44e4f27727a41ed1",
    "StreamingAssets/Localization/Russian.dat": "c1e0e204a1b7c516adbf76d0d9dcad17b35ae47163c7b3b2f63e08199eabc8fd",
    "StreamingAssets/LubanTables.dat": "dff28bc8664f22f4f839bf3d33fc3ddf1468febd706b8cd4ff30b87642ec6395",
    "StreamingAssets/UI/UIForms.dat": "affa0f74b7be87d8e757400517bcf678fa6f898fd3ce28601a7e2c4198d2b962",
    "StreamingAssets/UI/UISprites/Card.dat": "e524317b3642493fac7ccc805c76882258db154d318083870086064d8a930c82",
    "StreamingAssets/UI/UISprites/Common.dat": "2fbd5db288da751553369f1b477bade962d42f5528da4a9ecf9925f521d89cec",
    "StreamingAssets/UI/UISprites/Guide.dat": "e77ac4301d3eeec1e49611a65bfead084cb5d244c605b4787a0253c1569c2182",
    "StreamingAssets/UI/UISprites/Items.dat": "c400770e0de684f58c7f4893d5e03dc9626e7deeaf21c4ac4c55e949441586b8",
    "StreamingAssets/UI/UISprites/Logos.dat": "a8bbea664663b6be3c3feef704e77da1cd6395e0c34d1d8610ec69a35a5a243f",
    "StreamingAssets/UI/UISprites/Skill.dat": "4fe7cf135481ed5b4d1f1267549f6e9c6626466d9574efe77776a63b4b1862b1",
    "StreamingAssets/UI/UISprites/Timer.dat": "891e33e2180cad669bbcdb54dc86f47f3d93dd2342f43a01a00f4ce6ae8113a3",
    "StreamingAssets/UI/UISprites/Weapon.dat": "6d8b2f4b0f7ad3ab6b1ccb0bfb24becae897a824fd4b1bee13e0b89c69fafbac",
    "resources.assets": "fc8657e6e14097aa8a95bbdc58382532d767e9f398cb6b5df434138dcc3c13e1",
}


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def make_payload(version):
    if PAYLOAD.exists():
        shutil.rmtree(PAYLOAD)
    (PAYLOAD / "images").mkdir(parents=True)

    build.RECORD = {}
    sys.argv = ["build.py"]
    build.main()

    images = {}
    seen = set()
    for bundle, texs in build.RECORD.items():
        rel = bundle if bundle == "resources.assets" else "StreamingAssets/" + bundle
        images[rel] = {}
        for name, img in texs.items():
            buf = io.BytesIO()
            img.save(buf, "PNG", optimize=True)
            data = buf.getvalue()
            h = hashlib.sha1(data).hexdigest()[:16]
            if h not in seen:
                (PAYLOAD / "images" / f"{h}.png").write_bytes(data)
                seen.add(h)
            images[rel][name] = h

    files = sorted({"StreamingAssets/LubanTables.dat", "resources.assets",
                    *("StreamingAssets/" + b for b in build.FONT_BUNDLES),
                    *("StreamingAssets/" + b for b in UI_FIX_BUNDLES), *images})
    manifest = {
        "version": version,
        "files": {rel: {"sha256": sha256_file(original(rel))} for rel in files},
        "known_originals": KNOWN_ORIGINALS,
        "images": images,
        "fonts": ["resources.assets", *("StreamingAssets/" + b for b in build.FONT_BUNDLES)],
    }
    (PAYLOAD / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.copy2(TRANS_DIR / "ko.json", PAYLOAD / "ko.json")
    shutil.copy2(KR_FONT, PAYLOAD / "NotoSerifKR-VF.ttf")
    shutil.copy2(ROOT / "tools" / "fonts" / "OFL.txt", PAYLOAD / "OFL.txt")
    n = sum(len(v) for v in images.values())
    print(f"payload: 이미지 {n}개 (고유 {len(seen)}개), 파일 {len(files)}개")


README = """카패수선전(卡牌修仙传, Card Cultivation) 한글 패치 v{version}
=====================================

[설치]
1. 게임을 종료합니다.
2. {exe}.exe 를 실행하고 1번(설치)을 선택합니다.
   - 스팀 게임 폴더를 자동으로 찾습니다. 못 찾으면 경로를 물어봅니다.
   - exe 를 게임 폴더(CardCultivation.exe 가 있는 곳)에 넣고 실행해도 됩니다.
3. 게임 실행 → 설정(Options) → Language → '한국어' 선택.

[제거]
같은 exe 를 실행하고 2번(원본으로 복구)을 선택합니다.
원본 파일은 게임 폴더의 KoreanPatch_backup 폴더에 보관됩니다.
재설치 중에는 기존 패치와 교체 예정 패치의 해시를 따로 기록합니다. 중단되면 1번(설치)으로 다시 실행하세요.
남은 파일을 이어서 처리하고, 스팀 업데이트로 바뀐 파일은 새 원본으로 다시 백업합니다(빌드 ID가 없는 레거시 기록은 이전 기록 시각을 기준으로 판정하며, 설치가 끝날 때까지 그 시각을 갱신하지 않습니다).
중단 상태에서 바로 2번(복구)을 실행하면 아직 처리하지 못한 새 원본 파일이 현재 파일 SHA-256 불일치로 감지되어 백업을 지우지 않고 보존합니다. 이 경우 1번으로 다시 설치하거나 스팀 무결성 검사 뒤 다시 설치하세요.
상태·레거시 백업 읽기, 백업 폴더 탐색 또는 복구 검증에 실패하거나 미등록 파일이 있으면 백업을 지우지 않습니다.
복구 후 백업 폴더 정리 중 오류가 발생해 일부만 남았을 수 있음(수동 확인 필요) 경고가 나오면 KoreanPatch_backup을 직접 확인하세요.
게임 파일 옆에 .kpreserved(이미 있으면 .kpreserved.1, .kpreserved.2 ...) 파일이 생기면 원본·패치와 다른 파일을 덮어쓰기 전에 보관한 사본이므로, 게임과 패치가 정상이고 직접 고친 파일이 더 필요 없는 것을 확인한 경우에만 지워도 됩니다.

[게임 업데이트 후]
스팀 업데이트로 한글이 풀리면 exe 를 다시 실행해 1번을 선택하세요.
게임을 지우고 다시 받을 필요 없이, 업데이트된 파일을 새 원본으로 백업하고 다시 패치합니다.
설치가 중간에 중단돼도 1번(설치)으로 다시 실행하면 남은 파일을 이어서 처리하며 새 원본을 백업합니다. 다만 최초 상태 기록(state.json) 전에 중단되면 이어서 처리할 기록이 없으므로 KoreanPatch_backup 폴더를 확인해야 합니다.
중단 상태에서 2번(복구)을 바로 실행하면 아직 처리하지 못한 새 원본 파일이 해시 불일치로 감지되어 백업을 지우지 않고 보존합니다. 이때는 1번으로 다시 설치하거나 스팀 무결성 검사를 한 뒤 다시 설치하세요.

[자동 재적용 (추천)]
exe 를 실행해 3번을 선택하면 스팀 실행 옵션에 넣을 한 줄이 클립보드에 복사됩니다.
스팀 라이브러리 → Card Cultivation 우클릭 → 속성 → 일반 → 실행 옵션에 붙여넣으면,
게임을 켤 때마다 패치가 풀렸는지 확인해 자동으로 다시 적용합니다.
(업데이트 직후 첫 실행만 몇 분 걸립니다. 해제는 실행 옵션을 지우면 됩니다.)

[참고]
- 영어 언어 자리를 한국어로 바꾸는 방식이라 패치 후에는 영어 대신 한국어가 나옵니다.
- 비공식 팬 번역입니다. 문제/오역 제보: https://github.com/silesfly/card-cultivation-korean-patch/issues
- 원작: keyrose 저장소의 한글 패치(v1.0.5까지, https://github.com/keyrose/Card-Cultivation-Korean)를
  이어받아 게임 업데이트에 맞춘 비공식 후속판입니다. 원작자의 번역은 원작자에게 권리가 있으며,
  원작자가 요청하면 배포를 중단하거나 원작자에게 넘깁니다.
- 원작자 v1.0.4~v1.0.5 의 치트 메뉴는 이 판에 들어 있지 않습니다.
  레거시 설치 기록(cheat.json)이 확인되면 2번 복구 시 전용 CardCultivationCheat.dll만 제거합니다. 파일별 소유 기록이 없는 BepInEx, dotnet, winhttp.dll, doorstop_config.ini, .doorstop_version은 보존합니다.
- 포함 글꼴: Noto Serif KR, East Sea Dokdo, Song Myung (SIL Open Font License 1.1)
"""

def make_exe(version):
    tools = ROOT / "tools"
    work = DIST / "pyi"
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--console",
           "--name", EXE_NAME, "--distpath", str(DIST), "--workpath", str(work), "--specpath", str(work),
           "--paths", str(tools), "--add-data", f"{PAYLOAD};payload",
           "--collect-all", "UnityPy", "--collect-all", "fmod_toolkit", "--collect-all", "archspec",
           "--exclude-module", "cv2", "--exclude-module", "matplotlib",
           str(tools / "installer.py")]
    subprocess.run(cmd, check=True)
    exe = DIST / f"{EXE_NAME}.exe"
    zp = DIST / f"{EXE_NAME}_v{version}.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(exe, exe.name)
        z.writestr("읽어주세요.txt", README.format(version=version, exe=EXE_NAME).encode("utf-8-sig"))
    print("→", zp, f"{zp.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or args[0].startswith("--"):
        sys.exit("사용법: python release.py <버전> [--exe-only]   예: 2.4.1.0_beta-20261218")
    ver = args[0]
    if "--exe-only" not in args:
        make_payload(ver)
    make_exe(ver)
