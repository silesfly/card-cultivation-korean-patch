"""ui_fix.py 프리팹 하드코딩 텍스트/UICNSControl 누락 보정 및 신백 표기 통일 회귀 테스트."""
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import ui_fix  # noqa: E402


class FakeObj:
    def __init__(self, path_id: int, type_name: str, data: dict, name: str = ""):
        self.path_id = path_id
        self.type = SimpleNamespace(name=type_name)
        self._data = data
        self._name = name or data.get("m_Name", "")
        self.saved = 0

    def peek_name(self) -> str:
        return self._name

    def read_typetree(self) -> dict:
        return dict(self._data)

    def save_typetree(self, tree: dict):
        self._data = dict(tree)
        self.saved += 1


def make_hierarchy_env(nodes: list[dict], *, include_texticon: bool = True):
    """nodes: [{path: 'A/B/C', text?: str, text_extra?: dict, cns_key?: str}]"""
    objs = []
    if include_texticon:
        objs.append(FakeObj(1, "MonoBehaviour", {"m_Name": "TextIcon"}, name="TextIcon"))
    next_id = 100
    go_by_path = {}
    tf_by_path = {}

    def ensure_path(path: str):
        if path in go_by_path:
            return go_by_path[path], tf_by_path[path]
        nonlocal next_id
        parts = path.split("/")
        parent_tf = 0
        if len(parts) > 1:
            _, parent_tf = ensure_path("/".join(parts[:-1]))
        gid = next_id
        tfid = next_id + 1
        next_id += 2
        go = FakeObj(gid, "GameObject", {
            "m_Name": parts[-1],
            "m_Component": [{"component": {"m_FileID": 0, "m_PathID": tfid}}],
        }, name=parts[-1])
        tf = FakeObj(tfid, "RectTransform", {
            "m_GameObject": {"m_FileID": 0, "m_PathID": gid},
            "m_Father": {"m_FileID": 0, "m_PathID": parent_tf},
        })
        objs.extend([go, tf])
        go_by_path[path] = go
        tf_by_path[path] = tfid
        return go, tfid

    text_objs = {}
    cns_objs = {}
    for spec in nodes:
        go, _ = ensure_path(spec["path"])
        if "text" in spec:
            tid = next_id
            next_id += 1
            tree = {
                "m_GameObject": {"m_FileID": 0, "m_PathID": go.path_id},
                "m_text": spec["text"],
                "m_enableAutoSizing": 0,
                "m_fontSize": 36.0,
                "m_fontSizeMin": 18.0,
                "m_fontSizeMax": 72.0,
                "m_enableWordWrapping": 1,
                **spec.get("text_extra", {}),
            }
            tobj = FakeObj(tid, "MonoBehaviour", tree)
            objs.append(tobj)
            go._data["m_Component"].append({"component": {"m_FileID": 0, "m_PathID": tid}})
            text_objs[spec["path"]] = tobj
        if "cns_key" in spec:
            cid = next_id
            next_id += 1
            cobj = FakeObj(cid, "MonoBehaviour", {
                "m_GameObject": {"m_FileID": 0, "m_PathID": go.path_id},
                "keyName": spec["cns_key"],
            })
            objs.append(cobj)
            go._data["m_Component"].append({"component": {"m_FileID": 0, "m_PathID": cid}})
            cns_objs[spec["path"]] = cobj

    return SimpleNamespace(objects=objs), text_objs, cns_objs


class UIFixTests(unittest.TestCase):
    def test_collect_book_empty_msg_is_translated(self):
        env, texts, _ = make_hierarchy_env([
            {"path": "CollectBookFormItems/Center Screen/EmptyMsg", "text": "没有此境界的卡牌"},
            {"path": "CollectBookFormNone/Center Screen/EmptyMsg", "text": "暂未开放"},
        ])
        changed = ui_fix.apply_ui_fixes(env, "UI/UIForms.dat")
        self.assertGreaterEqual(changed, 2)
        self.assertEqual(
            texts["CollectBookFormItems/Center Screen/EmptyMsg"]._data["m_text"],
            "이 경지의 카드가 없습니다",
        )
        self.assertEqual(
            texts["CollectBookFormNone/Center Screen/EmptyMsg"]._data["m_text"],
            "아직 개방되지 않음",
        )

    def test_ui_cns_key_fixes_repair_empty_and_typo_keys(self):
        env, texts, cns = make_hierarchy_env([
            {"path": "GameEndingForm/Center Screen/BtnExit/Text (TMP)", "text": "继续", "cns_key": ""},
            {"path": "GameEndingForm03/Center Screen/BtnExit/Text (TMP)", "text": "继续", "cns_key": ""},
            {"path": "SpawnMonsterForm/BtnSkip/text_skip", "text": "跳过<size=24>(Skip)", "cns_key": ""},
            {"path": "BtnJoin/text_join", "text": "加入愿望单", "cns_key": "jiaruyuanwangdan_CNS"},
            {"path": "PlayPic/playText", "text": "游戏介绍", "cns_key": ""},
        ])
        changed = ui_fix.apply_ui_fixes(env, "UI/UIForms.dat")
        self.assertGreaterEqual(changed, 5)
        self.assertEqual(cns["GameEndingForm/Center Screen/BtnExit/Text (TMP)"]._data["keyName"], "jixu")
        self.assertEqual(cns["GameEndingForm03/Center Screen/BtnExit/Text (TMP)"]._data["keyName"], "jixu")
        self.assertEqual(cns["SpawnMonsterForm/BtnSkip/text_skip"]._data["keyName"], "tiaoguo")
        self.assertEqual(cns["BtnJoin/text_join"]._data["keyName"], "jiaruyuanwangdan")
        self.assertEqual(cns["PlayPic/playText"]._data["keyName"], "youxijieshao")

    def test_ui_cns_unexpected_key_is_reported(self):
        env, _, cns = make_hierarchy_env([
            {"path": "PlayPic/playText", "text": "游戏介绍", "cns_key": "unexpected_key"},
            {"path": "BtnJoin/text_join", "text": "加入愿望单", "cns_key": "jiaruyuanwangdan"},
        ])
        mismatches = []
        changed = ui_fix.apply_ui_fixes(env, "UI/UIForms.dat", mismatches=mismatches)
        self.assertEqual(changed, 0)
        self.assertEqual(cns["PlayPic/playText"]._data["keyName"], "unexpected_key")
        self.assertEqual(cns["BtnJoin/text_join"]._data["keyName"], "jiaruyuanwangdan")
        self.assertEqual(mismatches, [("PlayPic/playText", "unexpected_key", "")])

    def test_howtoplay_and_sibling_missing_ui_texts(self):
        env, texts, cns = make_hierarchy_env([
            {"path": "HowToPlayForm/Center Screen/PlayGroup/PlayPic (8)/playText", "text": "探索", "cns_key": ""},
            {"path": "HowToPlayForm/Center Screen/PlayGroup/PlayPic (14)/playText", "text": "突破", "cns_key": ""},
            {"path": "HowToPlayFormPlay09/Center Screen/GameIntroduction/PlayPicIcon/playText", "text": "探索", "cns_key": ""},
            {"path": "GameOverForm/Center Screen/descText", "text": "是否了却世事\n天地变换，立即开启新的轮回"},
            {"path": "NoticeForm/Center Screen/notice_letter/Title", "text": "感谢游玩"},
            {"path": "RecordSaveForm/Center Screen/RecordHead/Viewport/Content/RecordSaveGroup/RecordSave (1)/noneData/text", "text": "没有存档信息"},
            {"path": "EnemyTipsForm/BaseTipsForm/bgImage/needHead/needText", "text": "需要材料"},
            {"path": "GameForm/BottomLeft/WuXingGenerationRestraint/Tex", "text": "五行生克"},
            {"path": "MapShowForm/minimap/Text/Text_SpiritMound", "text": "凝土墟"},
            {"path": "MapShowForm/minimap/Text/Text_MedicineGarden", "text": "药园", "cns_key": "yaoyuan"},
            {"path": "BaseTipsForm/bgImage/needHead/tips_paper_inner /Items/item/lack/lackText", "text": "缺"},
        ])
        ui_fix.apply_ui_fixes(env, "UI/UIForms.dat")
        self.assertEqual(texts["HowToPlayForm/Center Screen/PlayGroup/PlayPic (8)/playText"]._data["m_text"], "탐색")
        self.assertEqual(cns["HowToPlayForm/Center Screen/PlayGroup/PlayPic (8)/playText"]._data["keyName"], "")
        self.assertEqual(texts["HowToPlayForm/Center Screen/PlayGroup/PlayPic (14)/playText"]._data["m_text"], "돌파")
        self.assertEqual(texts["HowToPlayFormPlay09/Center Screen/GameIntroduction/PlayPicIcon/playText"]._data["m_text"], "탐색")
        self.assertEqual(
            texts["GameOverForm/Center Screen/descText"]._data["m_text"],
            "세상일을 모두 매듭지으시겠습니까?\n천지가 바뀌고, 곧바로 새로운 윤회가 시작됩니다.",
        )
        self.assertEqual(texts["NoticeForm/Center Screen/notice_letter/Title"]._data["m_text"], "플레이해 주셔서 감사합니다")
        self.assertEqual(texts["NoticeForm/Center Screen/notice_letter/Title"]._data["m_enableAutoSizing"], 1)
        self.assertEqual(
            texts["RecordSaveForm/Center Screen/RecordHead/Viewport/Content/RecordSaveGroup/RecordSave (1)/noneData/text"]._data["m_text"],
            "저장 데이터 없음",
        )
        self.assertEqual(texts["EnemyTipsForm/BaseTipsForm/bgImage/needHead/needText"]._data["m_text"], "필요 재료")
        self.assertEqual(texts["GameForm/BottomLeft/WuXingGenerationRestraint/Tex"]._data["m_text"], "오행 상성")
        self.assertEqual(texts["MapShowForm/minimap/Text/Text_SpiritMound"]._data["m_text"], "응토허")
        self.assertEqual(texts["MapShowForm/minimap/Text/Text_MedicineGarden"]._data["m_text"], "药园")
        lack = texts["BaseTipsForm/bgImage/needHead/tips_paper_inner /Items/item/lack/lackText"]._data
        self.assertEqual(lack["m_text"], "부족")
        self.assertEqual(lack["m_enableAutoSizing"], 1)
        self.assertEqual(lack["m_enableWordWrapping"], 0)

    def test_timer_and_tips_bundle_ui_text_fixes(self):
        env_timer, t_texts, _ = make_hierarchy_env([
            {"path": "RoleForm/CanvasUI/equipWeapon/text_talent", "text": "装备本命法宝/元婴", "cns_key": "tianfu"},
            {"path": "RoleForm/CardGridSkill/skillHead (2)/label_focus/Text (TMP)", "text": "失效"},
            {"path": "ThunderForm/CardBackpackForm/DharmaProtector (1)/text", "text": "护法"},
            {
                "path": "ThunderForm/CardBackpackForm/descText",
                "text": "我欲冲霄破道程\n天降五雷淬体魂\n同袍护法承霹雳\n道心凝定元婴生\n<size=10><color=#FF0000>（建议存档后再进行渡劫）</color></size>",
            },
            {"path": "CardPackForm/CanvasUI/text_select", "text": "点击上方按钮选择奖励"},
            {"path": "CardPackForm/CanvasUI/text_take", "text": "选择其中一个拿走"},
            {"path": "CardBackpackForm/CardBackpackForm/titleText (1)", "text": "选一张拿走"},
            {"path": "ProduceForm/ProduceForm/Auto/autoText", "text": "自动"},
            {"path": "MakeForm/MakeForm/CanvasUI/Quality/qualityPercentage/White/text", "text": "人品"},
            {"path": "MakeForm/MakeForm/CanvasUI/Weapon/weaponUp/progress", "text": "进度"},
        ])
        ui_fix.apply_ui_fixes(env_timer, "Entities/Timer.dat")
        self.assertEqual(t_texts["RoleForm/CanvasUI/equipWeapon/text_talent"]._data["m_text"], "본명 법보/원영 장착")
        self.assertEqual(t_texts["RoleForm/CardGridSkill/skillHead (2)/label_focus/Text (TMP)"]._data["m_text"], "무효")
        self.assertEqual(t_texts["ThunderForm/CardBackpackForm/DharmaProtector (1)/text"]._data["m_text"], "호법")
        self.assertIn("도겁 전에 저장하기를 권장합니다", t_texts["ThunderForm/CardBackpackForm/descText"]._data["m_text"])
        self.assertEqual(t_texts["CardPackForm/CanvasUI/text_select"]._data["m_text"], "위 버튼을 클릭해 보상을 선택하세요")
        self.assertEqual(t_texts["CardPackForm/CanvasUI/text_take"]._data["m_text"], "하나를 선택해 가져가세요")
        self.assertEqual(t_texts["CardBackpackForm/CardBackpackForm/titleText (1)"]._data["m_text"], "한 장을 선택해 가져가세요")
        self.assertEqual(t_texts["ProduceForm/ProduceForm/Auto/autoText"]._data["m_text"], "자동")
        self.assertEqual(t_texts["MakeForm/MakeForm/CanvasUI/Quality/qualityPercentage/White/text"]._data["m_text"], "인품")
        self.assertEqual(t_texts["MakeForm/MakeForm/CanvasUI/Weapon/weaponUp/progress"]._data["m_text"], "진행도")

        env_tips, p_texts, _ = make_hierarchy_env([
            {"path": "TipsEvent/head/WidgetComCD/text", "text": "锁定中"},
            {"path": "TipsEventDanger/WidgetComCD/text", "text": "锁定中"},
            {"path": "TipsGuideDungeon/Guide/desc", "text": "点击桥进行交互"},
            {"path": "card_luck/luck/Text_luck", "text": "机缘"},
        ])
        ui_fix.apply_ui_fixes(env_tips, "Entities/Tips.dat")
        self.assertEqual(p_texts["TipsEvent/head/WidgetComCD/text"]._data["m_text"], "잠금 중")
        self.assertEqual(p_texts["TipsEventDanger/WidgetComCD/text"]._data["m_text"], "잠금 중")
        self.assertEqual(p_texts["TipsGuideDungeon/Guide/desc"]._data["m_text"], "다리를 클릭해 상호작용")
        self.assertEqual(p_texts["card_luck/luck/Text_luck"]._data["m_text"], "기연")

    def test_unexpected_text_is_not_overwritten(self):
        env, texts, _ = make_hierarchy_env([
            {"path": "CollectBookFormItems/Center Screen/EmptyMsg", "text": "이미 다른 문구"},
        ])
        mismatches = []
        changed = ui_fix.apply_ui_fixes(env, "UI/UIForms.dat", mismatches=mismatches)
        self.assertEqual(changed, 0)
        self.assertEqual(texts["CollectBookFormItems/Center Screen/EmptyMsg"]._data["m_text"], "이미 다른 문구")
        self.assertEqual(texts["CollectBookFormItems/Center Screen/EmptyMsg"].saved, 0)
        self.assertEqual(
            mismatches,
            [("CollectBookFormItems/Center Screen/EmptyMsg", "이미 다른 문구", "没有此境界的卡牌")],
        )

    def test_unexpected_text_mismatch_is_reported_without_list(self):
        env, _, _ = make_hierarchy_env([
            {"path": "CollectBookFormItems/Center Screen/EmptyMsg", "text": "다른 문구"},
        ])
        out = io.StringIO()
        with redirect_stdout(out):
            changed = ui_fix.apply_ui_fixes(env, "UI/UIForms.dat")
        self.assertEqual(changed, 0)
        self.assertIn("UI 원문 불일치로 건너뜀", out.getvalue())
        self.assertIn("CollectBookFormItems/Center Screen/EmptyMsg", out.getvalue())

    def test_ui_fix_bundles_cover_all_target_bundles(self):
        self.assertTrue({"UI/UIForms.dat", "Entities/Timer.dat", "Entities/Tips.dat"}.issubset(ui_fix.UI_FIX_BUNDLES))


class TerminologyConsistencyTests(unittest.TestCase):
    def test_shenpo_unified_to_shinbaek(self):
        rows = json.loads((ROOT / "source" / "textmapper.json").read_text(encoding="utf-8"))
        ko = json.loads((ROOT / "translation" / "ko.json").read_text(encoding="utf-8"))
        bad = []
        for r in rows:
            zh = r["zh"]
            if "神魄" in zh and "神魂" not in zh:
                v = ko.get(r["key"], "")
                if "신백" not in v or "신혼" in v:
                    bad.append((r["key"], v))
        self.assertEqual(bad, [], f"神魄 항목에 신백 통일 누락: {bad[:5]}")


if __name__ == "__main__":
    unittest.main()
