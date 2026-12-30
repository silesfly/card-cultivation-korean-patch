"""Card Cultivation 한글 패치 설치 프로그램.

사용자 PC의 게임 파일을 직접 고친다 (게임 원본 파일은 배포하지 않음).
  - 텍스트: lang_tbtextmapper 의 영어 열 → 한국어, 언어 표시명 → 한국어
  - 폰트: 게임 폴백 폰트에 한글 글리프 병합 (Noto Serif KR, SIL OFL)
  - 이미지: 한글화한 텍스처로 교체
  - UI: 원본에서 빠진 스프라이트 에셋 연결 (아이콘 태그가 글자로 나오는 문제)
원본은 게임 폴더의 KoreanPatch_backup/ 에 보관하고, 메뉴에서 복구할 수 있다.

Steam 실행 옵션 `"...\\CardCultivation_KoreanPatch.exe" --auto %command%` 로 실행하면
게임 실행 전에 패치가 풀렸는지(스팀 업데이트) 확인해 다시 적용하고 게임을 실행한다.
"""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import time
import traceback
from pathlib import Path

import UnityPy
from PIL import Image

from build_font import merge
from luban import Reader, w_str, w_uint
from ui_fix import UI_FIX_BUNDLES, apply_ui_fixes

APP = "Card Cultivation 한글 패치"
APPID = "2963600"
GAME_EXE = "CardCultivation.exe"
EXE_NAME = "CardCultivation_KoreanPatch.exe"
STEAM_SUBDIR = Path("steamapps/common/Card Cultivation")
BACKUP = "KoreanPatch_backup"
FONT_NAME = "FangZhengLiBian_GBK_0"
LANG_COL = 3  # key, zh, zht, en, ru → en 자리에 한국어
MAGIC = b"UnityFS\0"
STATE_VER = 2

# 원작자 v1.0.4~v1.0.5 의 치트 메뉴(BepInEx 6 + 플러그인)는 이 포크에서 배포하지 않는다.
# 그 버전으로 치트를 설치한 PC에서 2번(복구)을 고르면 우리 치트 플러그인만 지운다.
LEGACY_CHEAT_DLL = "CardCultivationCheat.dll"
# state.json/crash 임시파일과, 리소스 스트림 보조 백업은 file 등록 대상이 아닌 관리 파일.
BACKUP_META_FILES = frozenset({"state.json", "state.tmp", "cheat.json"})
BACKUP_AUX_BACKUPS = frozenset({"resources.assets.resS"})


def payload_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent / "dist"))
    return base / "payload"


def exe_dir() -> Path:
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else Path.cwd()


# ---------------------------------------------------------------- 게임 폴더 찾기
def steam_libraries():
    roots = []
    try:
        import winreg
        for hive, key in [(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                          (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam")]:
            try:
                with winreg.OpenKey(hive, key) as k:
                    for v in ("SteamPath", "InstallPath"):
                        try:
                            roots.append(Path(winreg.QueryValueEx(k, v)[0]))
                        except OSError:
                            pass
            except OSError:
                pass
    except ImportError:
        pass
    roots.append(Path(r"C:\Program Files (x86)\Steam"))
    libs = []
    for r in roots:
        libs.append(r)
        vdf = r / "steamapps" / "libraryfolders.vdf"
        if vdf.exists():
            for line in vdf.read_text(encoding="utf-8", errors="ignore").splitlines():
                parts = line.strip().split('"')
                if len(parts) >= 4 and parts[1] == "path":
                    libs.append(Path(parts[3].replace("\\\\", "\\")))
    seen, out = set(), []
    for l in libs:
        k = str(l).lower()
        if k not in seen:
            seen.add(k)
            out.append(l)
    return out


def find_game():
    cands = []
    if len(sys.argv) > 1 and not sys.argv[1].startswith("--"):
        cands.append(Path(sys.argv[1]))
    cands += [exe_dir(), Path.cwd()]
    cands += [lib / STEAM_SUBDIR for lib in steam_libraries()]
    for c in cands:
        if (c / GAME_EXE).exists():
            return c
    return None


def steam_buildid(game: Path):
    """steamapps/appmanifest_<appid>.acf 의 buildid (스팀 업데이트마다 바뀜). 없으면 None"""
    acf = game.parent.parent / f"appmanifest_{APPID}.acf"
    try:
        for line in acf.read_text(encoding="utf-8", errors="ignore").splitlines():
            parts = line.strip().split('"')
            if len(parts) >= 4 and parts[1] == "buildid":
                return parts[3]
    except OSError:
        pass
    return None


# ---------------------------------------------------------------- 유틸
def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def xor(data: bytes, key: bytes) -> bytes:
    n = len(data)
    rep = (key * (n // 4 + 1))[:n]
    return (int.from_bytes(data, "little") ^ int.from_bytes(rep, "little")).to_bytes(n, "little")


def read_dat(path: Path):
    d = path.read_bytes()
    key = bytes(a ^ b for a, b in zip(d[:4], MAGIC[:4]))
    return xor(d, key), key


def script_bytes(ta) -> bytes:
    s = ta.m_Script
    return s.encode("utf-8", "surrogateescape") if isinstance(s, str) else bytes(s)


def set_script(obj, data: bytes):
    ta = obj.read()
    ta.m_Script = data.decode("utf-8", "surrogateescape")
    ta.save()


def set_texture(tex, img):
    mips = max(1, tex.m_MipCount or 1)
    try:
        tex.set_image(img, target_format=tex.m_TextureFormat, mipmap_count=mips)
    except Exception:
        tex.set_image(img, target_format=4, mipmap_count=mips)
    tex.save()


# ---------------------------------------------------------------- 패치 내용
class Patch:
    def __init__(self):
        p = payload_dir()
        self.dir = p
        self.manifest = json.loads((p / "manifest.json").read_text(encoding="utf-8"))
        self.ko = json.loads((p / "ko.json").read_text(encoding="utf-8"))
        self.font = str(p / "NotoSerifKR-VF.ttf")
        self._merged = None

    def image(self, h):
        return Image.open(self.dir / "images" / f"{h}.png").convert("RGBA")

    def textmapper(self, raw: bytes) -> bytes:
        r = Reader(raw)
        n = r.uint()
        out = [w_uint(n)]
        for _ in range(n):
            row = [r.str() for _ in range(5)]
            if row[0] in self.ko:
                row[LANG_COL] = self.ko[row[0]]
            out += [w_str(c) for c in row]
        return b"".join(out)

    def languages(self, raw: bytes) -> bytes:
        r = Reader(raw)
        n = r.uint()
        out = [w_uint(n)]
        for _ in range(n):
            name, label = r.str(), r.str()
            if name == "English":
                label = "한국어"
            out += [w_str(name), w_str(label)]
        return b"".join(out)

    def fonts(self, env):
        for o in env.objects:
            if o.type.name == "Font" and o.peek_name() == FONT_NAME:
                t = o.read_typetree()
                if self._merged is None:
                    print("    한글 글꼴 병합 중...")
                    self._merged = merge(bytes(t["m_FontData"]), self.font)
                t["m_FontData"] = list(self._merged)
                o.save_typetree(t)

    def apply(self, rel: str, src: Path) -> bytes:
        """원본 파일(src)에 패치를 적용한 바이트를 돌려준다"""
        is_bundle = rel.startswith("StreamingAssets/")
        if is_bundle:
            data, key = read_dat(src)
            env = UnityPy.load(data)
        else:
            env = UnityPy.load(str(src))
        imgs = self.manifest["images"].get(rel, {})
        for o in env.objects:
            t = o.type.name
            if t == "TextAsset" and rel.endswith("LubanTables.dat"):
                n = o.peek_name()
                if n == "lang_tbtextmapper":
                    set_script(o, self.textmapper(script_bytes(o.read())))
                elif n == "lang_tblanguages":
                    set_script(o, self.languages(script_bytes(o.read())))
            elif t == "Texture2D" and imgs:
                n = o.peek_name()
                if n in imgs:
                    set_texture(o.read(), self.image(imgs[n]))
        if rel in self.manifest["fonts"]:
            self.fonts(env)
        bundle = rel.removeprefix("StreamingAssets/")
        if bundle in UI_FIX_BUNDLES:
            ui_mismatches = []
            apply_ui_fixes(env, bundle, mismatches=ui_mismatches)
            for path, cur, expected in ui_mismatches:
                print(f"    ※ UI 원문 불일치로 건너뜀: {path} (현재 {cur!r}, 기대 {expected!r})")
        if is_bundle:
            return xor(env.file.save(packer="lz4"), key)
        return env.file.save()


# ---------------------------------------------------------------- 설치 상태 (KoreanPatch_backup/state.json)
# {"ver": 2, "buildid": 설치 때 스팀 빌드, "time": 마지막 기록 시각,
#  "started_buildid": 최초 설치 시작 때 스팀 빌드, "started_time": 최초 설치 시작 시각
#  (중단 재시도 판정용, 설치 완료 시 정리),
#  "files": {rel: {"patched": 확정 패치 sha, "pending_sha": 교체 예정 sha, "orig": 백업 sha,
#  "size", "mtime", "pristine": 백업이 manifest 원본 해시와 같은지(순정 표시, 옛 기록에는 없음)}}}
# v1.0.x 는 {rel: 패치된 파일 sha} 만 있었다 (legacy).
def load_state(bdir: Path, *, required=False) -> dict:
    p = bdir / "state.json"
    try:
        p.stat()
    except FileNotFoundError:
        if required or (bdir.exists() and any(bdir.iterdir())):
            raise ValueError("state.json 이 없습니다. 백업 폴더를 확인하세요.")
        return {"ver": STATE_VER, "buildid": None, "time": None, "files": {}}
    s = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(s, dict):
        raise ValueError("잘못된 state.json 형식")
    if "ver" not in s and all(isinstance(v, str) for v in s.values()):
        s = {"ver": STATE_VER, "buildid": None, "time": p.stat().st_mtime, "legacy": True,
             "files": {rel: {"patched": sha} for rel, sha in s.items()}}
    if (s.get("ver") != STATE_VER or not isinstance(s.get("files"), dict)
            or not all(isinstance(ent, dict) and "patched" in ent for ent in s["files"].values())):
        raise ValueError("지원하지 않는 state.json 형식")
    return s


def save_state(bdir: Path, state: dict, *, stamp: bool = True):
    if stamp:
        state["time"] = time.time()
    s = {k: v for k, v in state.items() if k != "legacy"}
    p = bdir / "state.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def stale_backup(game: Path, state: dict) -> bool:
    """v1.0.1 이 스팀 업데이트 뒤 옛 백업으로 LubanTables.dat 를 되돌려 놓은 상태인지.

    백업(=원본) 이 게임 코드(GameAssembly.dll) 보다 한참 오래됐는데 현재 파일이 우리가 쓴 것이면,
    새 버전 원본은 이미 사라졌으므로 스팀 무결성 검사로 다시 받아야 한다.
    """
    if not state.get("legacy"):
        return False
    rel = "StreamingAssets/LubanTables.dat"
    cur, bak, ga = game / "CardCultivation_Data" / rel, game / BACKUP / rel, game / "GameAssembly.dll"
    try:
        age = ga.stat().st_mtime - bak.stat().st_mtime
        cur.stat()
    except FileNotFoundError:
        return False
    return (age > 3600
            and sha256(cur) == state["files"].get(rel, {}).get("patched"))


def explain_stale():
    print("※ 이전 버전(v1.0.1) 설치 프로그램이 게임 업데이트 뒤 옛 데이터를 덮어쓴 상태입니다.")
    print("  스팀에서 '게임 파일 무결성 확인' 을 한 뒤 이 프로그램을 다시 실행하세요.")
    print("  (스팀 라이브러리 → Card Cultivation 우클릭 → 속성 → 설치된 파일 → 게임 파일 무결성 확인)")
    try:
        if input("\n지금 스팀 무결성 확인을 열까요? (y/n): ").strip().lower() == "y":
            os.startfile(f"steam://validate/{APPID}")
    except (OSError, EOFError):
        pass


# ---------------------------------------------------------------- 설치 / 복구
def checked_state(game: Path, *, required=False) -> dict | None:
    try:
        state = load_state(game / BACKUP, required=required)
        if not stale_backup(game, state):
            return state
    except (OSError, ValueError) as e:
        print("오류: 설치 상태 또는 레거시 백업 검사 실패:", e)
        print("백업을 지우지 않고 보존했습니다:", game / BACKUP)
        return None
    explain_stale()
    return None


def preserve_beside_game(cur: Path, src: Path, note: str) -> Path:
    """게임 파일을 덮어쓰기 전에 지금 내용을 게임 파일 옆 .kpreserved 로 보관한다."""
    keep = cur.with_name(cur.name + ".kpreserved")
    n = 1
    while keep.exists():
        keep = cur.with_name(f"{cur.name}.kpreserved.{n}")
        n += 1
    shutil.copy2(src, keep)
    print(f"    {note}:", keep)
    return keep


def install(game: Path, patch: Patch) -> bool:
    data_dir = game / "CardCultivation_Data"
    bdir = game / BACKUP
    state = checked_state(game)
    if state is None:
        return False
    buildid = steam_buildid(game)
    prev_build, prev_time = state.get("buildid"), state.get("time")
    # 최초 설치가 중간에 중단될 때 buildid/time 은 아직 확정되지 않는다. 재시도 전에
    # 스팀 업데이트가 일어나도 판정할 수 있도록 시작 시점 기준값을 따로 기록한다.
    if (prev_build is None and prev_time is None and not state["files"]
            and "started_buildid" not in state and "started_time" not in state):
        state["started_buildid"] = buildid
        state["started_time"] = time.time()

    def updated(cur: Path) -> bool | None:
        """현재 파일이 마지막 설치 뒤 스팀 업데이트로 새로 받은 것인지 (판정 불가면 None)"""
        if prev_build and buildid:
            return prev_build != buildid
        if prev_time is not None:
            return cur.stat().st_mtime > prev_time + 1
        started_buildid = state.get("started_buildid")
        if started_buildid and buildid:
            return started_buildid != buildid
        started_time = state.get("started_time")
        if started_time is not None:
            return cur.stat().st_mtime > started_time + 1
        return None

    # 전역 buildid 와 time 은 모든 파일 교체가 끝난 뒤에만 확정한다. 중간 저장에서
    # 새 빌드나 시각으로 덮어쓰면 buildid 가 없는 레거시 기록의 중단 후 재시도 때
    # 후속 파일이 "업데이트 안 됨"으로 오인되어 기존 백업으로 새 원본을
    # 덮어쓸 수 있다.
    files = patch.manifest["files"]
    known_originals = patch.manifest.get("known_originals") or {}
    mismatch, renewed = [], []
    for i, (rel, info) in enumerate(files.items(), 1):
        cur = data_dir / rel
        bak = bdir / rel
        ent = state["files"].get(rel, {})
        print(f"[{i}/{len(files)}] {rel}")
        if not cur.exists():
            print("    (게임에 없는 파일 - 건너뜀)")
            continue
        cur_sha = sha256(cur)
        try:
            bak.stat()
        except FileNotFoundError:
            bak_sha = None
        else:
            orig = ent.get("orig")
            if orig:
                bak_sha = orig
            else:  # orig 가 없는 레거시 기록: 백업 해시를 직접 읽는다
                try:
                    bak_sha = sha256(bak)
                except OSError as e:
                    print("오류: 레거시 백업 읽기 실패:", rel, e)
                    print("백업을 지우지 않고 보존했습니다:", bdir)
                    return False
        bak_known_original = bak_sha is not None and (
            bak_sha == info["sha256"] or bak_sha == known_originals.get(rel))
        pristine = ent.get("pristine") is True or bak_known_original
        is_patch = cur_sha in (ent.get("patched"), ent.get("pending_sha"))
        if is_patch and not bak_sha:
            print("오류: 패치본에 대응하는 원본 백업이 없습니다:", rel)
            return False
        if bak_sha and (is_patch or cur_sha == bak_sha):
            need_backup = False  # 패치된 그대로이거나 원본 그대로 → 백업에서 다시 적용
        elif bak_sha == info["sha256"]:
            was_updated = updated(cur)
            if was_updated is None:
                print("오류: 스팀 업데이트 여부를 판정할 기준값이 없어 교체를 중단합니다:", rel)
                print("백업을 지우지 않고 보존했습니다:", bdir)
                return False
            need_backup = was_updated  # True 면 새 원본, False 면 다른 방법으로 이미 패치됨
        else:
            need_backup = True
        known_shas = (bak_sha, ent.get("patched"), ent.get("pending_sha"), info["sha256"])
        if not need_backup and cur_sha not in known_shas:
            # 원본·이 패치·교체 예정 해시 어디에도 없는 파일(사용자가 고친 번들 등)은
            # 덮어쓰기 전에 따로 보관하고 어디에 두었는지 알린다.
            preserve_beside_game(cur, cur, "원본·패치 해시와 다른 파일을 덮어쓰기 전에 보관")
        if need_backup:
            # 첫 설치 또는 스팀 업데이트 후: 현재 파일이 (새) 원본
            if bak_sha:
                if not pristine:
                    # 순정본임을 확인할 수 없는 기존 백업은 스팀 업데이트 여부와 상관없이
                    # 덮어쓰기 전에 게임 파일 옆에 보관한다.
                    note = ("기존 백업이 순정본임을 확인할 수 없어 덮어쓰기 전에 보관"
                            if known_originals else
                            "기존 백업이 순정본임을 확인할 수 없어(옛 판 원본 해시 목록 없음) 덮어쓰기 전에 보관")
                    preserve_beside_game(cur, bak, note)
                renewed.append(rel)
            bak.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cur, bak)
            bak_sha = cur_sha
            pristine = cur_sha == info["sha256"] or cur_sha == known_originals.get(rel)
            if rel == "resources.assets":  # 리소스 스트림 파일도 원본 옆에 있어야 읽힘
                ress = data_dir / "resources.assets.resS"
                if ress.exists():
                    shutil.copy2(ress, bdir / "resources.assets.resS")
            # 백업 생성 직후 state.json 을 원자적으로 갱신해 등록 전 크래시 윈도우를 줄인다.
            state["files"][rel] = {"patched": None, "orig": bak_sha,
                                   "pristine": pristine}
            save_state(bdir, state, stamp=False)
        if rel == "resources.assets":
            ress = data_dir / "resources.assets.resS"
            if ress.exists() and not (bdir / "resources.assets.resS").exists():
                shutil.copy2(ress, bdir / "resources.assets.resS")
        if bak_sha != info["sha256"]:
            mismatch.append(rel)
        out = patch.apply(rel, bak)
        patched_sha = hashlib.sha256(out).hexdigest()
        # 직전 교체 직후 중단됐다면 디스크에서 확인한 pending 값을 이번 확정값으로 승격한다.
        state["files"][rel] = {"patched": cur_sha if is_patch else None,
                               "pending_sha": patched_sha, "orig": bak_sha,
                               "pristine": pristine}
        save_state(bdir, state, stamp=False)
        tmp = cur.with_suffix(cur.suffix + ".kptmp")
        try:
            tmp.write_bytes(out)
            os.replace(tmp, cur)
        except OSError as e:
            print("오류: 패치 파일 교체 실패:", rel, e)
            if cleanup_error := _remove_tmp(tmp):
                print("오류: 임시 파일 정리 실패:", cleanup_error)
            print("설치가 중간에 멈췄습니다. 1번(설치)으로 다시 실행하면 남은 파일을 이어서 처리합니다.")
            return False
        st = cur.stat()
        state["files"][rel] = {"patched": patched_sha, "orig": bak_sha,
                               "size": st.st_size, "mtime": st.st_mtime_ns,
                               "pristine": pristine}
        save_state(bdir, state, stamp=False)
    state["buildid"] = buildid
    state.pop("started_buildid", None)
    state.pop("started_time", None)
    save_state(bdir, state)
    print()
    if renewed:
        print("게임 업데이트로 바뀐 파일을 새 원본으로 백업했습니다:")
        for m in renewed:
            print("   -", m)
        print()
    if mismatch:
        print("※ 다음 파일은 패치 제작 때와 게임 버전이 다릅니다. 대부분 정상 동작하지만,")
        print("  새로 추가된 문장은 영어로 나오거나 일부 이미지가 적용되지 않았을 수 있습니다:")
        for m in mismatch:
            print("   -", m)
        print()
    print("설치 완료! 게임 설정 → Language 에서 '한국어' 를 선택하세요.")
    return True


# ---------------------------------------------------------------- 원작자 치트 메뉴 정리 (레거시)
def checked_mode(p: Path):
    st = p.lstat()
    if (stat.S_ISLNK(st.st_mode)
            or getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise OSError(f"링크 경로는 정리할 수 없습니다: {p}")
    return st.st_mode


def restore_cheat(game: Path):
    """레거시 기록에는 공유 로더나 런타임의 파일별 소유 증거가 없다."""
    try:
        cheat = json.loads((game / BACKUP / "cheat.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return
    if not isinstance(cheat, dict) or not isinstance(cheat.get("bepinex"), bool):
        raise ValueError("잘못된 cheat.json 형식")
    print("※ 파일별 소유 기록이 없어 dotnet, 루트 로더 및 BepInEx 는 보존합니다.")
    root = game / "BepInEx"
    dll = root / "plugins" / LEGACY_CHEAT_DLL
    try:
        checked_mode(root)
        checked_mode(dll.parent)
        if not stat.S_ISREG(checked_mode(dll)):
            raise OSError(f"일반 파일이 아닙니다: {dll}")
        dll.unlink()
    except FileNotFoundError:
        return
    print("제거:", dll.relative_to(game))


def unregistered_backup_files(bdir: Path, state: dict) -> list[str]:
    """백업 폴더의 모든 실제 파일을 state.json 등록 목록과 대조해 미등록 파일을 찾는다."""
    files = state.get("files", {})
    known = set(files) | set(BACKUP_META_FILES)
    if "resources.assets" in files:
        known |= set(BACKUP_AUX_BACKUPS)

    def fail(error):
        raise error

    checked_mode(bdir)
    unknown = []
    for parent, dirs, names in os.walk(bdir, onerror=fail):
        base = Path(parent)
        for name in dirs:
            if not stat.S_ISDIR(checked_mode(base / name)):
                raise OSError(f"백업 폴더 변경 감지: {base / name}")
        for name in names:
            p = base / name
            rel = p.relative_to(bdir).as_posix()
            if not stat.S_ISREG(checked_mode(p)) or rel not in known:
                unknown.append(rel)
    return sorted(unknown)


def _remove_tmp(path: Path):
    """임시 파일을 지우고, 정리 중 OSError 는 반환한다 (예외 전파 금지)."""
    try:
        path.unlink(missing_ok=True)
    except OSError as e:
        return e
    return None


def restore(game: Path) -> bool:
    """패치를 원본으로 되돌린다. 파일 누락·SHA-256/복사 검증 실패가 하나라도 있으면
    백업을 지우지 않고 False 를 돌려준다."""
    bdir = game / BACKUP
    state = checked_state(game, required=True)
    if state is None:
        return False
    try:
        unregistered = unregistered_backup_files(bdir, state)
    except OSError as e:
        print("오류: 백업 폴더 검사 실패:", e)
        print(f"\n복구 실패 (1건). 백업을 지우지 않고 보존했습니다: {bdir}")
        print("   -", e)
        return False
    if unregistered:
        print("오류: state.json 에 등록되지 않은 백업 파일이 있어 복구를 중단합니다:")
        for rel in unregistered[:20]:
            print("   -", rel)
        if len(unregistered) > 20:
            print(f"   ... 외 {len(unregistered) - 20}개")
        print(f"\n복구 실패 ({len(unregistered)}건). 백업을 지우지 않고 보존했습니다: {bdir}")
        return False
    errors = []
    try:
        restore_cheat(game)
    except Exception as e:
        errors.append(f"레거시 치트 정리 실패: {e}")
        print("오류: 레거시 치트 정리 실패:", e)
    data_dir = game / "CardCultivation_Data"
    for rel, ent in state["files"].items():
        cur, bak = data_dir / rel, bdir / rel
        if not bak.exists():
            errors.append(f"{rel}: 백업 파일 누락")
            print("오류: 백업 파일 누락:", rel)
            continue
        if not cur.exists():
            errors.append(f"{rel}: 게임 파일 누락")
            print("오류: 게임 파일 누락:", rel)
            continue
        try:
            bak_sha = sha256(bak)
        except OSError as e:
            errors.append(f"{rel}: 백업 읽기 실패 ({e})")
            print("오류: 백업 읽기 실패:", rel, e)
            continue
        expected_orig = ent.get("orig") or bak_sha
        if bak_sha != expected_orig:
            errors.append(f"{rel}: 백업 SHA-256 불일치")
            print("오류: 백업 SHA-256 불일치:", rel)
            continue
        try:
            cur_sha = sha256(cur)
        except OSError as e:
            errors.append(f"{rel}: 게임 파일 읽기 실패 ({e})")
            print("오류: 게임 파일 읽기 실패:", rel, e)
            continue
        if cur_sha not in (ent.get("patched"), ent.get("pending_sha")):
            if cur_sha == expected_orig:
                print("건너뜀 (이미 원본):", rel)
            else:
                errors.append(f"{rel}: 현재 파일 SHA-256 불일치 (패치본/백업본과 다름)")
                print("오류: 현재 파일 SHA-256 불일치:", rel)
            continue
        tmp = cur.with_name(cur.name + ".kprestore.tmp")
        try:
            shutil.copy2(bak, tmp)
            if sha256(tmp) != expected_orig:
                e = _remove_tmp(tmp)
                if e is not None:
                    errors.append(f"{rel}: 임시 파일 정리 실패 ({e})")
                    print("오류: 임시 파일 정리 실패:", rel, e)
                errors.append(f"{rel}: 복사 검증 실패")
                print("오류: 복사 검증 실패:", rel)
                continue
            os.replace(tmp, cur)
            if sha256(cur) != expected_orig:
                errors.append(f"{rel}: 복구 후 SHA-256 검증 실패")
                print("오류: 복구 후 SHA-256 검증 실패:", rel)
                continue
        except OSError as e:
            errors.append(f"{rel}: 복구 실패 ({e})")
            print("오류: 복구 실패:", rel, e)
            ce = _remove_tmp(tmp)
            if ce is not None:
                errors.append(f"{rel}: 임시 파일 정리 실패 ({ce})")
                print("오류: 임시 파일 정리 실패:", rel, ce)
            continue
        print("복구:", rel)
    if errors:
        print(f"\n복구 실패 ({len(errors)}건). 백업을 지우지 않고 보존했습니다: {bdir}")
        for e in errors:
            print("   -", e)
        return False
    try:
        shutil.rmtree(bdir)
    except OSError as e:
        print("오류: 백업 정리 실패:", e)
        print("백업 폴더 정리 중 오류가 발생해 일부만 남았을 수 있음(수동 확인 필요):", bdir)
        return False
    print("\n원본으로 복구했습니다.")
    print("자동 패치(스팀 실행 옵션)를 설정했다면 실행 옵션도 지워 주세요.")
    return True


# ---------------------------------------------------------------- 자동 패치 (스팀 실행 옵션)
def patch_intact(game: Path, patch: Patch) -> bool:
    """설치한 패치가 그대로인지 (크기·수정 시각이 같으면 해시 생략)"""
    data_dir = game / "CardCultivation_Data"
    bdir = game / BACKUP
    state = checked_state(game, required=True)
    if state is None:
        return False
    dirty = False
    for rel in patch.manifest["files"]:
        cur = data_dir / rel
        if not cur.exists():
            continue
        ent = state["files"].get(rel)
        if not ent or ent.get("pending_sha"):
            return False
        st = cur.stat()
        if (st.st_size, st.st_mtime_ns) == (ent.get("size"), ent.get("mtime")):
            continue
        if sha256(cur) != ent.get("patched"):
            return False
        ent["size"], ent["mtime"] = st.st_size, st.st_mtime_ns  # v1.0.x 기록 보충
        dirty = True
    if dirty:
        save_state(bdir, state)
    return True


def hide_console():
    try:
        import ctypes
        h = ctypes.windll.kernel32.GetConsoleWindow()
        if h:
            ctypes.windll.user32.ShowWindow(h, 0)
    except Exception:
        pass


def auto(cmd: list):
    """--auto %command%: 패치가 풀렸으면 다시 적용하고 게임(cmd)을 실행한다"""
    game = Path(cmd[0]).parent if cmd else find_game()
    if not cmd and game:
        cmd = [str(game / GAME_EXE)]
    try:
        # 패치를 설치한 적이 있을 때만 (복구 후에는 다시 깔지 않음)
        if game and (game / BACKUP / "state.json").exists():
            patch = Patch()
            if not patch_intact(game, patch):
                print("=" * 56)
                print(f"  {APP}  v{patch.manifest['version']} - 자동 패치")
                print("=" * 56)
                print("게임 업데이트로 한글 패치가 풀려 다시 적용합니다. 몇 분 걸릴 수 있습니다.\n")
                if not install(game, patch):
                    input("\n엔터를 누르면 게임을 그대로 실행합니다...")
    except Exception:
        traceback.print_exc()
        input("\n자동 패치 중 오류가 발생했습니다. 엔터를 누르면 게임을 그대로 실행합니다...")
    if not cmd:
        return
    hide_console()
    subprocess.call(cmd, cwd=str(Path(cmd[0]).parent))  # 끝날 때까지 기다려야 스팀이 실행 중으로 인식


def setup_auto(game: Path):
    """설치 프로그램을 게임 폴더에 복사하고 스팀 실행 옵션 문자열을 알려준다"""
    if not (game / BACKUP / "state.json").exists():
        print("먼저 1번으로 패치를 설치합니다.\n")
        if not install(game, Patch()):
            return
        print()
    exe = Path(sys.executable)
    if getattr(sys, "frozen", False):
        dst = game / EXE_NAME
        if exe.resolve() != dst.resolve():
            shutil.copy2(exe, dst)  # 다운로드 폴더의 exe 를 지워도 동작하도록
        launch = f'"{dst}" --auto %command%'
    else:
        launch = f'"{exe}" "{Path(__file__).resolve()}" --auto %command%'
    try:
        subprocess.run("clip", input=launch.encode("utf-16"), check=True)
        copied = " (클립보드에 복사됨)"
    except Exception:
        copied = ""
    print("스팀 실행 옵션에 아래 한 줄을 넣으면, 게임을 켤 때마다 패치가 풀렸는지 확인해")
    print(f"자동으로 다시 적용합니다{copied}:\n")
    print("   ", launch, "\n")
    print("설정 방법: 스팀 라이브러리 → Card Cultivation 우클릭 → 속성 → 일반 → 실행 옵션")
    print("해제하려면 실행 옵션을 지우면 됩니다.")


def main():
    patch = Patch()
    print("=" * 56)
    print(f"  {APP}  v{patch.manifest['version']}")
    print("=" * 56)
    game = find_game()
    while game is None:
        print("게임 폴더를 찾지 못했습니다.")
        p = input(f"{GAME_EXE} 가 있는 폴더 경로를 입력하세요: ").strip().strip('"')
        if p and (Path(p) / GAME_EXE).exists():
            game = Path(p)
    print("게임 폴더:", game)
    print()
    menu = ["1) 한글 패치 설치 / 업데이트",
            "2) 원본으로 복구 (패치 제거)",
            "3) 스팀 업데이트 후 자동 재적용 설정"]
    menu.append(f"{len(menu) + 1}) 종료")
    for m in menu:
        print("  " + m)
    choice = input(f"\n선택 (1~{len(menu)}): ").strip()
    print()
    if choice == "1":
        print("※ 게임을 종료한 상태에서 진행하세요. 몇 분 걸릴 수 있습니다.\n")
        install(game, patch)
    elif choice == "2":
        restore(game)
    elif choice == "3":
        setup_auto(game)


if __name__ == "__main__":
    if "--auto" in sys.argv:
        auto(sys.argv[sys.argv.index("--auto") + 1:])
        sys.exit(0)
    try:
        main()
    except Exception:
        traceback.print_exc()
        print("\n오류가 발생했습니다. 위 내용을 캡처해서 알려주세요.")
    input("\n엔터를 누르면 종료합니다...")
