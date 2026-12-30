"""installer.py 복구(restore) 회귀 테스트.

정상 복구에서 타 모드의 BepInEx 파일을 보존하는지, 복구 검증 실패 시 백업을 지우지 않는지 확인한다.
"""
import hashlib
import io
import os
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import installer  # noqa: E402

REL = "StreamingAssets/Test.dat"
ORIG = b"original-file-contents"
PATCHED = b"patched-file-contents"


def _write(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


class RestoreTests(unittest.TestCase):
    def make_game(self, *, with_other_mod: bool = True):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        game = Path(td.name) / "game"
        cur = game / "CardCultivation_Data" / REL
        _write(cur, PATCHED)
        bdir = game / installer.BACKUP
        bak = bdir / REL
        _write(bak, ORIG)
        state = {
            "ver": installer.STATE_VER,
            "buildid": "test-build",
            "time": 1,
            "files": {
                REL: {
                    "patched": installer.sha256(cur),
                    "orig": installer.sha256(bak),
                    "size": cur.stat().st_size,
                    "mtime": cur.stat().st_mtime_ns,
                }
            },
        }
        _write(bdir / "state.json", json.dumps(state).encode("utf-8"))
        _write(bdir / "cheat.json", json.dumps({"bepinex": True}).encode("utf-8"))
        # 원작자 치트 메뉴 + 패치가 함께 깐 BepInEx 구성
        _write(game / "BepInEx" / "plugins" / installer.LEGACY_CHEAT_DLL, b"cheat")
        _write(game / "BepInEx" / "core" / "BepInEx.Unity.IL2CPP.dll", b"core")
        _write(game / "dotnet" / "hostfxr.dll", b"dotnet")
        _write(game / "winhttp.dll", b"winhttp")
        _write(game / "doorstop_config.ini", b"doorstop")
        _write(game / ".doorstop_version", b"version")
        if with_other_mod:
            _write(game / "BepInEx" / "plugins" / "OtherMod.dll", b"other-mod")
        return game, cur, bak, bdir

    def run_restore(self, game: Path):
        out = io.StringIO()
        with redirect_stdout(out):
            result = installer.restore(game)
        return result, out.getvalue()

    def test_restore_preserves_other_mod_and_removes_cheat(self):
        game, cur, bak, bdir = self.make_game(with_other_mod=True)
        result, out = self.run_restore(game)
        self.assertTrue(result, out)
        self.assertEqual(cur.read_bytes(), ORIG)
        self.assertEqual((game / "BepInEx" / "plugins" / "OtherMod.dll").read_bytes(), b"other-mod")
        self.assertTrue((game / "BepInEx" / "core" / "BepInEx.Unity.IL2CPP.dll").exists())
        self.assertTrue((game / "winhttp.dll").exists())
        self.assertTrue((game / "dotnet" / "hostfxr.dll").exists())
        self.assertFalse((game / "BepInEx" / "plugins" / installer.LEGACY_CHEAT_DLL).exists())
        self.assertFalse(bdir.exists())
        self.assertIn("BepInEx 는 보존", out)

    def test_restore_preserves_unverified_runtime_and_loaders(self):
        for extra in (None, "dotnet/shared/Other.dll"):
            with self.subTest(extra=extra):
                game, cur, bak, bdir = self.make_game(with_other_mod=False)
                if extra:
                    _write(game / extra, b"external")
                shared = ["BepInEx/core/BepInEx.Unity.IL2CPP.dll", "dotnet/hostfxr.dll",
                          "winhttp.dll", "doorstop_config.ini", ".doorstop_version"]
                if extra:
                    shared.append(extra)
                before = {game / rel: (game / rel).read_bytes() for rel in shared}
                result, out = self.run_restore(game)
                self.assertTrue(result, out)
                self.assertEqual(cur.read_bytes(), ORIG)
                for path, data in before.items():
                    self.assertEqual(path.read_bytes(), data)
                self.assertFalse((game / "BepInEx/plugins" / installer.LEGACY_CHEAT_DLL).exists())
                self.assertFalse(bdir.exists())

    def test_restore_walk_error_aborts_before_changes(self):
        game, cur, bak, bdir = self.make_game()

        def denied(root, *, onerror):
            yield str(root), ["StreamingAssets"], ["state.json", "cheat.json"]
            onerror(PermissionError("subfolder denied"))

        with mock.patch("installer.os.walk", denied), mock.patch("installer.shutil.rmtree") as delete:
            result, out = self.run_restore(game)
            delete.assert_not_called()
        self.assertFalse(result, out)
        self.assertIn("subfolder denied", out)
        self.assertEqual(cur.read_bytes(), PATCHED)
        self.assertEqual(bak.read_bytes(), ORIG)

    def test_reinstall_retry_across_replace_boundaries(self):
        game, cur, bak, bdir = self.make_game()
        patch = mock.Mock(manifest={"files": {REL: {"sha256": "different-build"}}})
        patch.apply.return_value = b"second"
        original_replace = os.replace
        old = installer.sha256(cur)
        second = hashlib.sha256(b"second").hexdigest()

        def fail_game_replace(src, dst):
            if dst == cur:
                raise PermissionError("locked")
            original_replace(src, dst)

        def fail_final_save(src, dst):
            if dst == bdir / "state.json" and cur.read_bytes() == b"second":
                raise OSError("interrupted")
            original_replace(src, dst)

        with redirect_stdout(io.StringIO()):
            with mock.patch("installer.os.replace", fail_game_replace):
                self.assertFalse(installer.install(game, patch))
            ent = installer.load_state(bdir)["files"][REL]
            self.assertEqual((ent["patched"], ent["pending_sha"]), (old, second))
            self.assertEqual(cur.read_bytes(), PATCHED)
            with mock.patch("installer.os.replace", fail_final_save):
                with self.assertRaisesRegex(OSError, "interrupted"):
                    installer.install(game, patch)
            self.assertEqual(bak.read_bytes(), ORIG)
            self.assertEqual(cur.read_bytes(), b"second")
            patch.apply.return_value = b"third"
            with mock.patch("installer.os.replace", fail_game_replace):
                self.assertFalse(installer.install(game, patch))
            self.assertEqual(installer.load_state(bdir)["files"][REL]["patched"], second)
            self.assertTrue(installer.install(game, patch))
        ent = installer.load_state(bdir)["files"][REL]
        self.assertNotIn("pending_sha", ent)
        self.assertEqual(ent["patched"], installer.sha256(cur))
        self.assertEqual(cur.read_bytes(), b"third")
        self.assertEqual(bak.read_bytes(), ORIG)

    def test_restore_accepts_pending_after_replace(self):
        game, cur, bak, bdir = self.make_game()
        state = installer.load_state(bdir)
        cur.write_bytes(b"second")
        state["files"][REL]["pending_sha"] = installer.sha256(cur)
        installer.save_state(bdir, state)
        result, out = self.run_restore(game)
        self.assertTrue(result, out)
        self.assertEqual(cur.read_bytes(), ORIG)

    def test_legacy_hash_read_failure_preserves_backup(self):
        game, cur, bak, bdir = self.make_game()
        rel = "StreamingAssets/LubanTables.dat"
        _write(bdir / rel, ORIG)
        _write(game / "CardCultivation_Data" / rel, PATCHED)
        _write(game / "GameAssembly.dll", b"assembly")
        os.utime(bdir / rel, (1, 1))
        (bdir / "state.json").write_text(json.dumps({rel: installer.sha256(cur)}))
        with mock.patch("installer.sha256", side_effect=OSError("legacy denied")):
            result, out = self.run_restore(game)
        self.assertFalse(result, out)
        self.assertIn("legacy denied", out)
        self.assertEqual((bdir / rel).read_bytes(), ORIG)

    def test_state_read_error_or_corrupt_json_stops_install_and_restore(self):
        game, cur, bak, bdir = self.make_game()
        for error in (OSError("state denied"), None):
            with self.subTest(error=error), mock.patch.object(
                    Path, "read_text", side_effect=error, return_value="{"):
                result, out = self.run_restore(game)
                self.assertFalse(result, out)
                self.assertIn("설치 상태", out)
                with redirect_stdout(io.StringIO()):
                    self.assertFalse(installer.install(game, mock.Mock()))
                self.assertEqual(bak.read_bytes(), ORIG)
                self.assertEqual(cur.read_bytes(), PATCHED)

    def test_partial_rmtree_warns_manual_check(self):
        game, cur, bak, bdir = self.make_game()

        def partial_delete(path):
            self.assertEqual(path, bdir)
            bak.unlink()
            raise OSError("cleanup denied")

        with mock.patch("installer.shutil.rmtree", partial_delete):
            result, out = self.run_restore(game)
        self.assertFalse(result, out)
        self.assertEqual(cur.read_bytes(), ORIG)
        self.assertFalse(bak.exists())
        self.assertTrue((bdir / "state.json").exists())
        self.assertIn("일부만 남았을 수 있음(수동 확인 필요)", out)
        self.assertNotIn("백업을 보존했습니다", out)

    def test_restore_missing_backup_file_keeps_backup(self):
        game, cur, bak, bdir = self.make_game()
        bak.unlink()
        result, out = self.run_restore(game)
        self.assertFalse(result, out)
        self.assertEqual(cur.read_bytes(), PATCHED)
        self.assertTrue((bdir / "state.json").exists())
        self.assertIn("백업 파일 누락", out)
        self.assertIn("백업을 지우지 않고 보존", out)

    def test_restore_missing_game_file_keeps_backup(self):
        game, cur, bak, bdir = self.make_game()
        cur.unlink()
        result, out = self.run_restore(game)
        self.assertFalse(result, out)
        self.assertTrue(bak.exists())
        self.assertTrue((bdir / "state.json").exists())
        self.assertIn("게임 파일 누락", out)
        self.assertIn("백업을 지우지 않고 보존", out)

    def test_restore_backup_hash_mismatch_keeps_backup(self):
        game, cur, bak, bdir = self.make_game()
        bak.write_bytes(b"corrupted-backup")
        result, out = self.run_restore(game)
        self.assertFalse(result, out)
        self.assertEqual(bak.read_bytes(), b"corrupted-backup")
        self.assertEqual(cur.read_bytes(), PATCHED)
        self.assertIn("백업 SHA-256 불일치", out)
        self.assertIn("백업을 지우지 않고 보존", out)

    def test_restore_current_hash_mismatch_keeps_backup(self):
        game, cur, bak, bdir = self.make_game()
        cur.write_bytes(b"steam-updated-file")
        result, out = self.run_restore(game)
        self.assertFalse(result, out)
        self.assertEqual(cur.read_bytes(), b"steam-updated-file")
        self.assertTrue(bak.exists())
        self.assertIn("현재 파일 SHA-256 불일치", out)
        self.assertIn("백업을 지우지 않고 보존", out)

    def test_restore_copy_verification_failure_keeps_backup(self):
        game, cur, bak, bdir = self.make_game()

        def bad_copy(src, dst, *args, **kwargs):
            Path(dst).write_bytes(b"bad-copy")

        with mock.patch("installer.shutil.copy2", side_effect=bad_copy):
            result, out = self.run_restore(game)
        self.assertFalse(result, out)
        self.assertEqual(cur.read_bytes(), PATCHED)
        self.assertTrue(bak.exists())
        self.assertTrue((bdir / "state.json").exists())
        self.assertFalse(list(cur.parent.glob("*.kprestore.tmp")))
        self.assertIn("복사 검증 실패", out)
        self.assertIn("백업을 지우지 않고 보존", out)

    def test_restore_unregistered_backup_file_keeps_backup(self):
        game, cur, bak, bdir = self.make_game()
        extra = bdir / "StreamingAssets" / "Unregistered.dat"
        _write(extra, b"unregistered-original")
        result, out = self.run_restore(game)
        self.assertFalse(result, out)
        self.assertEqual(extra.read_bytes(), b"unregistered-original")
        self.assertEqual(cur.read_bytes(), PATCHED)
        self.assertTrue((bdir / "state.json").exists())
        self.assertIn("등록되지 않은 백업 파일", out)
        self.assertIn("백업을 지우지 않고 보존", out)

    def test_restore_preserves_bepinex_when_core_has_foreign_file(self):
        game, cur, bak, bdir = self.make_game(with_other_mod=False)
        foreign = game / "BepInEx" / "core" / "OtherMod.dll"
        _write(foreign, b"foreign-core-dll")
        result, out = self.run_restore(game)
        self.assertTrue(result, out)
        self.assertEqual(cur.read_bytes(), ORIG)
        self.assertEqual(foreign.read_bytes(), b"foreign-core-dll")
        self.assertTrue((game / "BepInEx" / "core" / "BepInEx.Unity.IL2CPP.dll").exists())
        for name in ("BepInEx", "dotnet", "winhttp.dll", "doorstop_config.ini", ".doorstop_version"):
            self.assertTrue((game / name).exists(), name)
        self.assertFalse((game / "BepInEx" / "plugins" / installer.LEGACY_CHEAT_DLL).exists())
        self.assertFalse(bdir.exists())
        self.assertIn("BepInEx 는 보존", out)

    def test_restore_hash_read_oserror_keeps_backup(self):
        game, cur, bak, bdir = self.make_game()
        with mock.patch("installer.sha256", side_effect=OSError("hash read failed")):
            result, out = self.run_restore(game)
        self.assertFalse(result, out)
        self.assertEqual(cur.read_bytes(), PATCHED)
        self.assertTrue(bak.exists())
        self.assertTrue((bdir / "state.json").exists())
        self.assertIn("백업 읽기 실패", out)
        self.assertIn("백업을 지우지 않고 보존", out)

    def test_restore_copy_oserror_keeps_backup(self):
        game, cur, bak, bdir = self.make_game()
        with mock.patch("installer.shutil.copy2", side_effect=OSError("copy failed")):
            result, out = self.run_restore(game)
        self.assertFalse(result, out)
        self.assertEqual(cur.read_bytes(), PATCHED)
        self.assertTrue(bak.exists())
        self.assertTrue((bdir / "state.json").exists())
        self.assertIn("복구 실패", out)
        self.assertIn("백업을 지우지 않고 보존", out)

    def test_restore_replace_oserror_keeps_backup(self):
        game, cur, bak, bdir = self.make_game()
        with mock.patch("installer.os.replace", side_effect=OSError("replace failed")):
            result, out = self.run_restore(game)
        self.assertFalse(result, out)
        self.assertEqual(cur.read_bytes(), PATCHED)
        self.assertTrue(bak.exists())
        self.assertTrue((bdir / "state.json").exists())
        self.assertFalse(list(cur.parent.glob("*.kprestore.tmp")))
        self.assertIn("복구 실패", out)
        self.assertIn("백업을 지우지 않고 보존", out)

    def test_restore_tmp_cleanup_oserror_keeps_backup(self):
        game, cur, bak, bdir = self.make_game()
        original_unlink = Path.unlink

        def bad_copy(src, dst, *args, **kwargs):
            Path(dst).write_bytes(b"bad-copy")

        def flaky_unlink(self, *args, **kwargs):
            if self.name.endswith(".kprestore.tmp"):
                raise OSError("tmp unlink failed")
            return original_unlink(self, *args, **kwargs)

        with mock.patch("installer.shutil.copy2", side_effect=bad_copy):
            with mock.patch.object(Path, "unlink", flaky_unlink):
                result, out = self.run_restore(game)
        self.assertFalse(result, out)
        self.assertEqual(cur.read_bytes(), PATCHED)
        self.assertTrue(bak.exists())
        self.assertTrue((bdir / "state.json").exists())
        self.assertIn("임시 파일 정리 실패", out)
        self.assertIn("백업을 지우지 않고 보존", out)


    def test_steam_update_multifile_interrupt_preserves_next_new_original(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        game = root / "steamapps" / "common" / "Card Cultivation"
        data_dir = game / "CardCultivation_Data"
        bdir = game / installer.BACKUP
        rels = ["StreamingAssets/A.dat", "StreamingAssets/B.dat"]
        old = [b"old-original-a", b"old-original-b"]
        patched = [b"patched-a", b"patched-b"]
        state = {"ver": installer.STATE_VER, "buildid": "old-build", "time": 1, "files": {}}
        for rel, o, p in zip(rels, old, patched):
            _write(data_dir / rel, p)
            _write(bdir / rel, o)
            state["files"][rel] = {
                "patched": hashlib.sha256(p).hexdigest(),
                "orig": hashlib.sha256(o).hexdigest(),
                "size": len(p), "mtime": 1,
            }
        _write(bdir / "state.json", json.dumps(state).encode("utf-8"))
        # 스팀 업데이트: 새 빌드 + 두 파일 모두 새 원본으로 교체
        acf = game.parent.parent / f"appmanifest_{installer.APPID}.acf"
        _write(acf, b'"AppState"\n{\n\t"buildid"\t\t"new-build"\n}\n')
        new = [b"new-original-a", b"new-original-b"]
        for rel, data in zip(rels, new):
            _write(data_dir / rel, data)
        # 매니페스트는 구 빌드 기준 원본 해시를 기대한다 (오인 시 기존 백업을 재사용하게 됨)
        patch = mock.Mock(manifest={"files": {
            rel: {"sha256": hashlib.sha256(o).hexdigest()} for rel, o in zip(rels, old)
        }})
        out = {rels[0]: patched[0], rels[1]: patched[1]}
        patch.apply.side_effect = lambda rel, src: out[rel]

        # 1번째 파일 교체 완료 직후, 2번째 파일 처리 전에 중단
        real_sha = installer.sha256
        cur_b = data_dir / rels[1]

        def interrupt_before_second(path):
            if Path(path) == cur_b:
                raise RuntimeError("interrupted before second file")
            return real_sha(path)

        with redirect_stdout(io.StringIO()):
            with mock.patch("installer.sha256", interrupt_before_second):
                with self.assertRaisesRegex(RuntimeError, "interrupted before second file"):
                    installer.install(game, patch)
        mid = installer.load_state(bdir)
        self.assertEqual(mid["buildid"], "old-build")
        self.assertEqual((bdir / rels[0]).read_bytes(), new[0])
        self.assertEqual((data_dir / rels[0]).read_bytes(), patched[0])

        # 재시도: 2번째 파일의 새 원본을 반드시 새로 백업해야 한다
        with redirect_stdout(io.StringIO()) as buf:
            self.assertTrue(installer.install(game, patch), buf.getvalue())
        self.assertEqual((bdir / rels[0]).read_bytes(), new[0])
        self.assertEqual((bdir / rels[1]).read_bytes(), new[1])
        self.assertEqual((data_dir / rels[0]).read_bytes(), patched[0])
        self.assertEqual((data_dir / rels[1]).read_bytes(), patched[1])
        self.assertEqual(installer.load_state(bdir)["buildid"], "new-build")

    def test_legacy_no_buildid_multifile_interrupt_keeps_time_and_next_original(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        game = root / "steamapps" / "common" / "Card Cultivation"
        data_dir = game / "CardCultivation_Data"
        bdir = game / installer.BACKUP
        rels = ["StreamingAssets/A.dat", "StreamingAssets/B.dat"]
        old = [b"old-original-a", b"old-original-b"]
        patched = [b"patched-a", b"patched-b"]
        old_time = 1
        state = {"ver": installer.STATE_VER, "buildid": None, "time": old_time, "files": {}}
        for rel, o, p in zip(rels, old, patched):
            _write(data_dir / rel, p)
            _write(bdir / rel, o)
            state["files"][rel] = {
                "patched": hashlib.sha256(p).hexdigest(),
                "orig": hashlib.sha256(o).hexdigest(),
                "size": len(p), "mtime": 1,
            }
        _write(bdir / "state.json", json.dumps(state).encode("utf-8"))
        # 스팀 업데이트: 새 빌드 + 두 파일 모두 새 원본으로 교체
        acf = game.parent.parent / f"appmanifest_{installer.APPID}.acf"
        _write(acf, b'"AppState"\n{\n\t"buildid"\t\t"new-build"\n}\n')
        new = [b"new-original-a", b"new-original-b"]
        for rel, data in zip(rels, new):
            _write(data_dir / rel, data)
        # 매니페스트는 구 빌드 기준 원본 해시를 기대한다 (오인 시 기존 백업을 재사용하게 됨)
        patch = mock.Mock(manifest={"files": {
            rel: {"sha256": hashlib.sha256(o).hexdigest()} for rel, o in zip(rels, old)
        }})
        out = {rels[0]: patched[0], rels[1]: patched[1]}
        patch.apply.side_effect = lambda rel, src: out[rel]

        real_sha = installer.sha256
        cur_b = data_dir / rels[1]

        def interrupt_before_second(path):
            if Path(path) == cur_b:
                raise RuntimeError("interrupted before second file")
            return real_sha(path)

        with redirect_stdout(io.StringIO()):
            with mock.patch("installer.sha256", interrupt_before_second):
                with self.assertRaisesRegex(RuntimeError, "interrupted before second file"):
                    installer.install(game, patch)
        mid = installer.load_state(bdir)
        self.assertEqual(mid["time"], old_time)
        self.assertIsNone(mid["buildid"])
        self.assertEqual((bdir / rels[0]).read_bytes(), new[0])
        self.assertEqual((data_dir / rels[0]).read_bytes(), patched[0])
        self.assertEqual((bdir / rels[1]).read_bytes(), old[1])

        # 재시도: 2번째 파일의 새 원본을 반드시 새로 백업해야 한다
        with redirect_stdout(io.StringIO()) as buf:
            self.assertTrue(installer.install(game, patch), buf.getvalue())
        self.assertEqual((bdir / rels[0]).read_bytes(), new[0])
        self.assertEqual((bdir / rels[1]).read_bytes(), new[1])
        self.assertEqual((data_dir / rels[0]).read_bytes(), patched[0])
        self.assertEqual((data_dir / rels[1]).read_bytes(), patched[1])
        final = installer.load_state(bdir)
        self.assertEqual(final["buildid"], "new-build")
        self.assertGreater(final["time"], old_time)

    def test_first_install_interrupt_then_steam_update_preserves_next_new_original(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        game = root / "steamapps" / "common" / "Card Cultivation"
        data_dir = game / "CardCultivation_Data"
        bdir = game / installer.BACKUP
        rels = ["StreamingAssets/A.dat", "StreamingAssets/B.dat"]
        old = [b"old-original-a", b"old-original-b"]
        patched = [b"patched-a", b"patched-b"]
        for rel, o in zip(rels, old):
            _write(data_dir / rel, o)
        acf = game.parent.parent / f"appmanifest_{installer.APPID}.acf"
        _write(acf, b'"AppState"\n{\n\t"buildid"\t\t"old-build"\n}\n')
        patch = mock.Mock(manifest={"files": {
            rel: {"sha256": hashlib.sha256(o).hexdigest()} for rel, o in zip(rels, old)
        }})
        out = {rels[0]: patched[0], rels[1]: patched[1]}
        patch.apply.side_effect = lambda rel, src: out[rel]

        # 최초 설치: 1번째 파일 교체 후 2번째 파일 백업 생성 뒤 교체 실패로 중단
        cur_b = data_dir / rels[1]
        real_replace = os.replace

        def fail_b_replace(src, dst):
            if dst == cur_b:
                raise OSError("replace b interrupted")
            real_replace(src, dst)

        with redirect_stdout(io.StringIO()) as buf:
            with mock.patch("installer.os.replace", fail_b_replace):
                self.assertFalse(installer.install(game, patch), buf.getvalue())
        self.assertIn("패치 파일 교체 실패", buf.getvalue())
        self.assertIn("다시 실행하면 남은 파일을 이어서 처리합니다", buf.getvalue())
        mid = installer.load_state(bdir)
        self.assertIsNone(mid["buildid"])
        self.assertIsNone(mid["time"])
        self.assertEqual(mid["started_buildid"], "old-build")
        self.assertIsNotNone(mid["started_time"])
        self.assertEqual((bdir / rels[0]).read_bytes(), old[0])
        self.assertEqual((data_dir / rels[0]).read_bytes(), patched[0])
        self.assertEqual((bdir / rels[1]).read_bytes(), old[1])
        self.assertEqual((data_dir / rels[1]).read_bytes(), old[1])

        # 재시도 전 스팀 업데이트: 새 빌드 + 두 파일 모두 새 원본으로 교체
        _write(acf, b'"AppState"\n{\n\t"buildid"\t\t"new-build"\n}\n')
        new = [b"new-original-a", b"new-original-b"]
        for rel, data in zip(rels, new):
            _write(data_dir / rel, data)

        with redirect_stdout(io.StringIO()) as buf:
            self.assertTrue(installer.install(game, patch), buf.getvalue())
        self.assertEqual((bdir / rels[0]).read_bytes(), new[0])
        self.assertEqual((bdir / rels[1]).read_bytes(), new[1])
        self.assertEqual((data_dir / rels[0]).read_bytes(), patched[0])
        self.assertEqual((data_dir / rels[1]).read_bytes(), patched[1])
        final = installer.load_state(bdir)
        self.assertEqual(final["buildid"], "new-build")
        self.assertNotIn("started_buildid", final)
        self.assertNotIn("started_time", final)
        self.assertIsNotNone(final["time"])

        # 시작 기준값조차 없는 중단 기록은 추측하지 않고 안전 중단하며 새 원본을 보존한다
        td2 = tempfile.TemporaryDirectory()
        self.addCleanup(td2.cleanup)
        game2 = Path(td2.name) / "game"
        data2, bdir2 = game2 / "CardCultivation_Data", game2 / installer.BACKUP
        for rel, o, n in zip(rels, old, new):
            _write(data2 / rel, n)
            _write(bdir2 / rel, o)
        state2 = {"ver": installer.STATE_VER, "buildid": None, "time": None, "files": {
            rel: {"patched": None, "pending_sha": hashlib.sha256(p).hexdigest(),
                  "orig": hashlib.sha256(o).hexdigest()}
            for rel, o, p in zip(rels, old, patched)
        }}
        _write(bdir2 / "state.json", json.dumps(state2).encode("utf-8"))
        with redirect_stdout(io.StringIO()) as buf:
            self.assertFalse(installer.install(game2, patch))
        self.assertIn("판정할 기준값이 없어", buf.getvalue())
        for rel, o, n in zip(rels, old, new):
            self.assertEqual((data2 / rel).read_bytes(), n)
            self.assertEqual((bdir2 / rel).read_bytes(), o)

    def test_legacy_bak_sha_oserror_stops_install_and_preserves_backup(self):
        game, cur, bak, bdir = self.make_game(with_other_mod=False)
        # orig 가 없는 레거시 기록
        (bdir / "state.json").write_text(
            json.dumps({REL: hashlib.sha256(PATCHED).hexdigest()}), encoding="utf-8")
        patch = mock.Mock(manifest={"files": {REL: {"sha256": "expected-build-sha"}}})
        real_sha = installer.sha256

        def deny_bak(path):
            if Path(path) == bak:
                raise OSError("legacy backup read denied")
            return real_sha(path)

        out = io.StringIO()
        with redirect_stdout(out):
            with mock.patch("installer.sha256", deny_bak):
                result = installer.install(game, patch)
        self.assertFalse(result, out.getvalue())
        self.assertIn("legacy backup read denied", out.getvalue())
        self.assertIn("백업을 지우지 않고 보존", out.getvalue())
        self.assertEqual(bak.read_bytes(), ORIG)
        self.assertEqual(cur.read_bytes(), PATCHED)
        self.assertTrue((bdir / "state.json").exists())
        patch.apply.assert_not_called()

    def test_patch_apply_invokes_apply_ui_fixes_for_ui_fix_bundles(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        src = Path(td.name) / "UIForms.dat"
        src.write_bytes(b"UnityFS\0dummy")
        p = installer.Patch.__new__(installer.Patch)
        p.manifest = {"images": {}, "fonts": []}
        fake_env = mock.Mock(objects=[], file=mock.Mock(save=mock.Mock(return_value=b"UnityFS\0saved")))
        with mock.patch("installer.read_dat", return_value=(b"UnityFS\0dec", b"\x01\x02\x03\x04")), \
                mock.patch("installer.UnityPy.load", return_value=fake_env), \
                mock.patch("installer.apply_ui_fixes", return_value=1) as apply_fixes:
            out = p.apply("StreamingAssets/UI/UIForms.dat", src)
        apply_fixes.assert_called_once_with(fake_env, "UI/UIForms.dat", mismatches=[])
        self.assertEqual(len(out), len(b"UnityFS\0saved"))

    def test_install_preserves_user_modified_file_before_overwriting_same_build(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        game = root / "steamapps" / "common" / "Card Cultivation"
        data_dir = game / "CardCultivation_Data"
        bdir = game / installer.BACKUP
        orig = b"original-bundle"
        user = b"user-edited-bundle"
        new_patched = b"new-patched-bundle"
        _write(data_dir / REL, user)
        _write(bdir / REL, orig)
        state = {"ver": installer.STATE_VER, "buildid": "same-build", "time": 1, "files": {
            REL: {"patched": hashlib.sha256(b"old-patched").hexdigest(),
                  "orig": hashlib.sha256(orig).hexdigest(), "size": 1, "mtime": 1}
        }}
        _write(bdir / "state.json", json.dumps(state).encode("utf-8"))
        acf = game.parent.parent / f"appmanifest_{installer.APPID}.acf"
        _write(acf, b'"AppState"\n{\n\t"buildid"\t\t"same-build"\n}\n')
        patch = mock.Mock(manifest={"files": {
            REL: {"sha256": hashlib.sha256(orig).hexdigest()}
        }})
        patch.apply.return_value = new_patched
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertTrue(installer.install(game, patch), out.getvalue())
        self.assertEqual((data_dir / REL).read_bytes(), new_patched)
        self.assertEqual((bdir / REL).read_bytes(), orig)
        kept = data_dir / REL.rsplit("/", 1)[0] / (REL.rsplit("/", 1)[-1] + ".kpreserved")
        self.assertTrue(kept.exists(), out.getvalue())
        self.assertEqual(kept.read_bytes(), user)
        self.assertIn("덮어쓰기 전에 보관", out.getvalue())
        self.assertIn(str(kept), out.getvalue())

    def test_same_build_reinstall_preserves_previous_user_modified_backup(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        game = root / "steamapps" / "common" / "Card Cultivation"
        data_dir = game / "CardCultivation_Data"
        bdir = game / installer.BACKUP
        cur = data_dir / REL
        a = b"user-edited-a"
        b = b"user-edited-b"
        _write(cur, a)
        acf = game.parent.parent / f"appmanifest_{installer.APPID}.acf"
        _write(acf, b'"AppState"\n{\n\t"buildid"\t\t"same-build"\n}\n')
        patch = mock.Mock(manifest={"files": {
            REL: {"sha256": hashlib.sha256(b"release-original").hexdigest()}
        }})
        patch.apply.side_effect = lambda rel, src: b"patched:" + src.read_bytes()
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertTrue(installer.install(game, patch), out.getvalue())
        self.assertEqual((bdir / REL).read_bytes(), a)
        self.assertEqual(cur.read_bytes(), b"patched:" + a)
        # 같은 빌드에서 사용자 수정본 B로 다시 설치: 기존 백업 A를 보관하고 B로 갱신
        cur.write_bytes(b)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertTrue(installer.install(game, patch), out.getvalue())
        kept = cur.with_name(cur.name + ".kpreserved")
        self.assertTrue(kept.exists(), out.getvalue())
        self.assertEqual(kept.read_bytes(), a)
        self.assertEqual((bdir / REL).read_bytes(), b)
        self.assertIn(str(kept), out.getvalue())
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertTrue(installer.restore(game), out.getvalue())
        self.assertEqual(cur.read_bytes(), b)
        self.assertEqual(kept.read_bytes(), a)

    def test_steam_update_after_first_install_preserves_user_modified_backup(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        game = root / "steamapps" / "common" / "Card Cultivation"
        data_dir = game / "CardCultivation_Data"
        bdir = game / installer.BACKUP
        cur = data_dir / REL
        user = b"user-edited-a"
        new_orig = b"steam-updated-original-b"
        _write(cur, user)
        acf = game.parent.parent / f"appmanifest_{installer.APPID}.acf"
        _write(acf, b'"AppState"\n{\n\t"buildid"\t\t"old-build"\n}\n')
        patch = mock.Mock(manifest={"files": {
            REL: {"sha256": hashlib.sha256(new_orig).hexdigest()}
        }})
        patch.apply.side_effect = lambda rel, src: b"patched:" + src.read_bytes()
        with redirect_stdout(io.StringIO()):
            self.assertTrue(installer.install(game, patch))
        self.assertEqual((bdir / REL).read_bytes(), user)
        self.assertEqual(cur.read_bytes(), b"patched:" + user)
        # 스팀 업데이트: 빌드 ID가 바뀌고 게임 파일이 새 원본 B로 교체됨
        _write(acf, b'"AppState"\n{\n\t"buildid"\t\t"new-build"\n}\n')
        _write(cur, new_orig)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertTrue(installer.install(game, patch), out.getvalue())
        kept = cur.with_name(cur.name + ".kpreserved")
        self.assertTrue(kept.exists(), out.getvalue())
        self.assertEqual(kept.read_bytes(), user)
        self.assertEqual((bdir / REL).read_bytes(), new_orig)
        self.assertEqual(cur.read_bytes(), b"patched:" + new_orig)
        self.assertIn(str(kept), out.getvalue())
        with redirect_stdout(io.StringIO()):
            self.assertTrue(installer.restore(game))
        self.assertEqual(cur.read_bytes(), new_orig)
        self.assertEqual(kept.read_bytes(), user)

    def test_time_based_update_after_first_install_preserves_user_modified_backup(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        game = root / "steamapps" / "common" / "Card Cultivation"
        data_dir = game / "CardCultivation_Data"
        bdir = game / installer.BACKUP
        cur = data_dir / REL
        user = b"user-edited-a"
        new_orig = b"time-updated-original-b"
        _write(cur, user)
        patch = mock.Mock(manifest={"files": {
            REL: {"sha256": hashlib.sha256(new_orig).hexdigest()}
        }})
        patch.apply.side_effect = lambda rel, src: b"patched:" + src.read_bytes()
        with redirect_stdout(io.StringIO()):
            self.assertTrue(installer.install(game, patch))
        state = installer.load_state(bdir)
        state["time"] = 1
        installer.save_state(bdir, state, stamp=False)
        # 빌드 ID 없이 수정 시각으로만 갱신을 판정하는 레거시 기록
        _write(cur, new_orig)
        os.utime(cur, (100, 100))
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertTrue(installer.install(game, patch), out.getvalue())
        self.assertIsNone(installer.steam_buildid(game))
        kept = cur.with_name(cur.name + ".kpreserved")
        self.assertTrue(kept.exists(), out.getvalue())
        self.assertEqual(kept.read_bytes(), user)
        self.assertEqual((bdir / REL).read_bytes(), new_orig)
        self.assertEqual(cur.read_bytes(), b"patched:" + new_orig)

    def test_pristine_backup_not_preserved_and_flag_persists(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        game = root / "steamapps" / "common" / "Card Cultivation"
        data_dir = game / "CardCultivation_Data"
        bdir = game / installer.BACKUP
        cur = data_dir / REL
        orig = b"game-original"
        new_orig = b"new-game-original"
        _write(cur, orig)
        acf = game.parent.parent / f"appmanifest_{installer.APPID}.acf"
        _write(acf, b'"AppState"\n{\n\t"buildid"\t\t"old-build"\n}\n')
        patch = mock.Mock(manifest={"files": {
            REL: {"sha256": hashlib.sha256(orig).hexdigest()}
        }})
        patch.apply.side_effect = lambda rel, src: b"patched:" + src.read_bytes()
        with redirect_stdout(io.StringIO()):
            self.assertTrue(installer.install(game, patch))
        state = installer.load_state(bdir)
        self.assertIs(state["files"][REL].get("pristine"), True)
        # 같은 빌드에서 교체가 중단돼도 pending 기록에 순정 표시가 남는다
        real_replace = os.replace

        def fail_game_replace(src, dst):
            if dst == cur:
                raise PermissionError("locked")
            real_replace(src, dst)

        patch.apply.side_effect = lambda rel, src: b"patched2:" + src.read_bytes()
        with redirect_stdout(io.StringIO()):
            with mock.patch("installer.os.replace", fail_game_replace):
                self.assertFalse(installer.install(game, patch))
        state = installer.load_state(bdir)
        self.assertIs(state["files"][REL].get("pristine"), True)
        self.assertIn("pending_sha", state["files"][REL])
        with redirect_stdout(io.StringIO()):
            self.assertTrue(installer.install(game, patch))
        self.assertIs(installer.load_state(bdir)["files"][REL].get("pristine"), True)
        # 스팀 업데이트: 새 빌드 + 새 원본. 순정 표시가 있으므로 보관하지 않는다.
        _write(acf, b'"AppState"\n{\n\t"buildid"\t\t"new-build"\n}\n')
        _write(cur, new_orig)
        patch.apply.side_effect = lambda rel, src: b"patched:" + src.read_bytes()
        patch.manifest = {"files": {REL: {"sha256": hashlib.sha256(new_orig).hexdigest()}}}
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertTrue(installer.install(game, patch), out.getvalue())
        self.assertEqual(list(cur.parent.glob("*.kpreserved*")), [])
        self.assertEqual((bdir / REL).read_bytes(), new_orig)
        self.assertEqual(cur.read_bytes(), b"patched:" + new_orig)
        self.assertIs(installer.load_state(bdir)["files"][REL].get("pristine"), True)

    def test_old_state_without_pristine_uses_known_originals(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        game = root / "steamapps" / "common" / "Card Cultivation"
        data_dir = game / "CardCultivation_Data"
        bdir = game / installer.BACKUP
        cur = data_dir / REL
        old_orig = b"old-game-original"
        new_orig = b"new-game-original"
        patched = b"old-patched"
        _write(cur, patched)
        _write(bdir / REL, old_orig)
        state = {"ver": installer.STATE_VER, "buildid": "old-build", "time": 1, "files": {
            REL: {"patched": hashlib.sha256(patched).hexdigest(),
                  "orig": hashlib.sha256(old_orig).hexdigest(),
                  "size": len(patched), "mtime": 1}
        }}
        _write(bdir / "state.json", json.dumps(state).encode("utf-8"))
        self.assertNotIn("pristine", installer.load_state(bdir)["files"][REL])
        acf = game.parent.parent / f"appmanifest_{installer.APPID}.acf"
        _write(acf, b'"AppState"\n{\n\t"buildid"\t\t"new-build"\n}\n')
        _write(cur, new_orig)
        patch = mock.Mock(manifest={
            "files": {REL: {"sha256": hashlib.sha256(new_orig).hexdigest()}},
            "known_originals": {REL: hashlib.sha256(old_orig).hexdigest()},
        })
        patch.apply.side_effect = lambda rel, src: b"patched:" + src.read_bytes()
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertTrue(installer.install(game, patch), out.getvalue())
        self.assertEqual(list(cur.parent.glob("*.kpreserved*")), [])
        self.assertEqual((bdir / REL).read_bytes(), new_orig)
        self.assertEqual(cur.read_bytes(), b"patched:" + new_orig)
        self.assertIs(installer.load_state(bdir)["files"][REL].get("pristine"), True)

    def test_old_state_without_pristine_or_known_originals_preserves_backup(self):
        for label, known in (
                ("no-list", None),
                ("other-list", {"StreamingAssets/Test.dat": hashlib.sha256(b"unrelated").hexdigest()})):
            with self.subTest(label=label):
                td = tempfile.TemporaryDirectory()
                self.addCleanup(td.cleanup)
                root = Path(td.name)
                game = root / "steamapps" / "common" / "Card Cultivation"
                data_dir = game / "CardCultivation_Data"
                bdir = game / installer.BACKUP
                cur = data_dir / REL
                user = b"user-edited-backup"
                patched = b"old-patched"
                new_orig = b"new-game-original"
                _write(cur, patched)
                _write(bdir / REL, user)
                state = {"ver": installer.STATE_VER, "buildid": "old-build", "time": 1, "files": {
                    REL: {"patched": hashlib.sha256(patched).hexdigest(),
                          "orig": hashlib.sha256(user).hexdigest(),
                          "size": len(patched), "mtime": 1}
                }}
                _write(bdir / "state.json", json.dumps(state).encode("utf-8"))
                acf = game.parent.parent / f"appmanifest_{installer.APPID}.acf"
                _write(acf, b'"AppState"\n{\n\t"buildid"\t\t"new-build"\n}\n')
                _write(cur, new_orig)
                manifest = {"files": {REL: {"sha256": hashlib.sha256(new_orig).hexdigest()}}}
                if known is not None:
                    manifest["known_originals"] = known
                patch = mock.Mock(manifest=manifest)
                patch.apply.side_effect = lambda rel, src: b"patched:" + src.read_bytes()
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertTrue(installer.install(game, patch), out.getvalue())
                kept = cur.with_name(cur.name + ".kpreserved")
                self.assertTrue(kept.exists(), out.getvalue())
                self.assertEqual(kept.read_bytes(), user)
                self.assertIn("순정본임을 확인할 수 없어", out.getvalue())
                self.assertIn("덮어쓰기 전에 보관", out.getvalue())
                self.assertEqual((bdir / REL).read_bytes(), new_orig)
                self.assertEqual(cur.read_bytes(), b"patched:" + new_orig)

    def test_stale_state_after_backup_update_preserves_actual_backup(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        game = root / "steamapps" / "common" / "Card Cultivation"
        data_dir = game / "CardCultivation_Data"
        bdir = game / installer.BACKUP
        cur = data_dir / REL
        old_orig = b"release-original-o"
        user_a = b"user-modified-a"
        new_orig = b"new-release-original-b"
        _write(cur, old_orig)
        acf = game.parent.parent / f"appmanifest_{installer.APPID}.acf"
        _write(acf, b'"AppState"\n{\n\t"buildid"\t\t"old-build"\n}\n')
        patch = mock.Mock(manifest={"files": {
            REL: {"sha256": hashlib.sha256(old_orig).hexdigest()}
        }})
        patch.apply.side_effect = lambda rel, src: b"patched:" + src.read_bytes()
        with redirect_stdout(io.StringIO()):
            self.assertTrue(installer.install(game, patch))
        self.assertIs(installer.load_state(bdir)["files"][REL].get("pristine"), True)
        # 빌드가 바뀐 뒤 게임 파일이 수정본 A가 되어 재설치 중 백업만 A로 갱신되고
        # 상태 저장이 실패한 상황: 기록에는 옛 원본 O와 pristine=true가 남는다.
        _write(acf, b'"AppState"\n{\n\t"buildid"\t\t"new-build"\n}\n')
        _write(cur, user_a)
        real_save = installer.save_state
        failed = []

        def fail_after_backup_update(bdir_arg, state_arg, **kwargs):
            bak = bdir_arg / REL
            if not failed and bak.exists() and bak.read_bytes() == user_a:
                failed.append(1)
                raise OSError("state save interrupted")
            return real_save(bdir_arg, state_arg, **kwargs)

        with mock.patch("installer.save_state", fail_after_backup_update):
            with self.assertRaisesRegex(OSError, "state save interrupted"):
                installer.install(game, patch)
        self.assertEqual(failed, [1])
        self.assertEqual((bdir / REL).read_bytes(), user_a)
        stale = installer.load_state(bdir)["files"][REL]
        self.assertEqual(stale["orig"], hashlib.sha256(old_orig).hexdigest())
        self.assertIs(stale.get("pristine"), True)
        # 게임 파일이 새 원본 B로 교체된 뒤 재설치: 실제 백업 A를 보관해야 한다.
        _write(cur, new_orig)
        patch.manifest = {"files": {
            REL: {"sha256": hashlib.sha256(new_orig).hexdigest()}
        }}
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertTrue(installer.install(game, patch), out.getvalue())
        kept = cur.with_name(cur.name + ".kpreserved")
        self.assertTrue(kept.exists(), out.getvalue())
        self.assertEqual(kept.read_bytes(), user_a)
        self.assertEqual((bdir / REL).read_bytes(), new_orig)
        self.assertEqual(cur.read_bytes(), b"patched:" + new_orig)
        self.assertIn("순정본임을 확인할 수 없어", out.getvalue())

    def test_preserve_beside_game_uses_next_number_when_name_taken(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        cur = root / "UIForms.dat"
        srcs = [root / f"src{i}" for i in range(3)]
        _write(cur, b"current")
        for i, src in enumerate(srcs):
            _write(src, f"saved-{i}".encode())
        with mock.patch("installer.time.time", return_value=1700000000):
            with redirect_stdout(io.StringIO()):
                kept = [installer.preserve_beside_game(cur, src, f"보관 {i}") for i, src in enumerate(srcs)]
        self.assertEqual([p.name for p in kept], [
            "UIForms.dat.kpreserved", "UIForms.dat.kpreserved.1", "UIForms.dat.kpreserved.2"])
        self.assertEqual([p.read_bytes() for p in kept], [f"saved-{i}".encode() for i in range(3)])
        self.assertEqual(cur.read_bytes(), b"current")


if __name__ == "__main__":
    unittest.main()
