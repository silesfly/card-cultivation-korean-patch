"""원본 UI 프리팹의 설정·하드코딩 텍스트·언어 키 누락 보정 (build.py 와 installer.py 가 함께 쓴다)."""
from fnmatch import fnmatchcase

# 스프라이트 에셋이 비어 있어 <sprite=N> 이 글자 그대로 나오는 TMP 텍스트 → TextIcon 연결
# {번들: [(창 이름, 오브젝트 이름)]}
SPRITE_ASSET_FIXES = {
    "UI/UIForms.dat": [
        ("RoleShowGameEasyForm", "showDesc"),  # 캐릭터 정보 → 난이도 설명 (#2)
    ],
}
SPRITE_ASSET = "TextIcon"

# 기존 UICNSControl/EntityCNSControl 의 빈 키 또는 오타 키 보정 (lang_tbcns 에 정방향 키가 있는 항목)
# {번들: {전체 GameObject 경로: (원본 keyName, 보정 keyName)}}
UI_CNS_KEY_FIXES = {
    "UI/UIForms.dat": {
        "BtnJoin/text_join": ("jiaruyuanwangdan_CNS", "jiaruyuanwangdan"),
        "PlayPic/playText": ("", "youxijieshao"),
        "SpawnMonsterForm/BtnSkip/text_skip": ("", "tiaoguo"),
        "GameEndingForm/Center Screen/BtnExit/Text (TMP)": ("", "jixu"),
        **{
            f"GameEndingForm0{i}/Center Screen/BtnExit/Text (TMP)": ("", "jixu")
            for i in range(1, 8)
        },
    },
}

# 지도(MapShowForm / MapShowFlyForm) minimap/Text 중 UICNSControl 이 빠진 48개 지명 표기
_MAP_MINIMAP_TEXTS = {
    "修士战场": "수사 전장",
    "妖王脚印": "요왕의 발자국",
    "药园": "약원",
    "火云树": "화운수",
    "金芒矿": "금망광",
    "妖兽巢穴": "요수 소굴",
    "月照之地": "월조의 땅",
    "山顶": "산 정상",
    "无名村庄": "무명 마을",
    "天机棋盘": "천기 바둑판",
    "灵气源": "영기원",
    "通天水龙卷": "통천 용오름",
    "愈魂池": "유혼지",
    "空间裂缝": "공간 균열",
    "凝土墟": "응토허",
    "青木灵": "청령목",
    "墓碑": "묘비",
    "雷电漩涡": "뇌정 소용돌이",
    "聚水漩涡": "취수 소용돌이",
    "水龙卷": "물기둥",
}

_QUALITY_TEXTS = {
    "人品": "인품",
    "地品": "지품",
    "天品": "천품",
    "仙品": "선품",
    "神品": "신품",
    "失败": "실패",
}

# lang_tbtextmapper 를 거치지 않고 프리팹 m_text 에 중국어 원문이 직접 들어 있는 정적 UI 문구 보정
# 규칙 형식: (경로 패턴(fnmatch), 기대 원문 zh, 한국어 번역, 선택적 TMP 속성 dict, 허용 기존 CNS 키 tuple)
# - 기대 원문(zh)과 정확히 일치할 때만 적용(후속 게임 업데이트로 바뀐 문구 오덮어쓰기 방지)
# - 같은 GameObject 에 허용 목록 외 유효한 UICNSControl keyName 이 있으면 건너뛴다
UI_TEXT_FIXES = {
    "UI/UIForms.dat": [
        # 도감 경지 필터 빈 목록 및 미개방 안내
        ("CollectBookFormItems/Center Screen/EmptyMsg", "没有此境界的卡牌", "이 경지의 카드가 없습니다", None, ("",)),
        ("CollectBookFormNone/Center Screen/EmptyMsg", "暂未开放", "아직 개방되지 않음", None, ("",)),
        # 게임 안내(HowToPlayForm*) 중 빈 keyName 항목 (lang_tbcns 의 tansuo/tupo 는 <rotate=90> 포함이므로 직접 치환)
        ("HowToPlayForm*/Center Screen/PlayGroup/PlayPic (8)/playText", "探索", "탐색", None, ("",)),
        ("HowToPlayFormPlay09/Center Screen/GameIntroduction/PlayPicIcon/playText", "探索", "탐색", None, ("",)),
        ("HowToPlayForm*/Center Screen/PlayGroup/PlayPic (14)/playText", "突破", "돌파", None, ("",)),
        # 게임 오버 / 체험판 안내 제목 (lang_tbcns 에 키가 있으나 프리팹에 UICNSControl 누락)
        (
            "GameOverForm/Center Screen/descText",
            "是否了却世事\n天地变换，立即开启新的轮回",
            "세상일을 모두 매듭지으시겠습니까?\n천지가 바뀌고, 곧바로 새로운 윤회가 시작됩니다.",
            None,
            ("",),
        ),
        (
            "NoticeForm/Center Screen/notice_letter/Title",
            "感谢游玩",
            "플레이해 주셔서 감사합니다",
            {"m_enableAutoSizing": 1, "m_fontSizeMin": 24.0, "m_fontSizeMax": 64.0},
            ("",),
        ),
        # 저장 화면 빈 슬롯 (RecordLoadForm 은 meiyoucundang 사용, RecordSaveForm/RecordSave 는 누락)
        ("RecordSave/noneData/text", "没有存档信息", "저장 데이터 없음", None, ("",)),
        (
            "RecordSaveForm/Center Screen/RecordHead/Viewport/Content/RecordSaveGroup/RecordSave*/noneData/text",
            "没有存档信息",
            "저장 데이터 없음",
            None,
            ("",),
        ),
        # 일부 카드 툴팁의 '需要材料' (다른 21종 툴팁은 xuyaocailiao 사용, 5종만 누락)
        ("*TipsForm/BaseTipsForm/bgImage/needHead/needText", "需要材料", "필요 재료", None, ("",)),
        # 재료 부족 배지 '缺' (20x22.58 박스이므로 자동 크기 조절·줄바꿈 해제로 1줄 수용)
        (
            "BaseTipsForm/bgImage/needHead/tips_paper_inner /Items/item*/lack/lackText",
            "缺",
            "부족",
            {"m_enableAutoSizing": 1, "m_fontSizeMin": 8.0, "m_fontSizeMax": 16.0, "m_enableWordWrapping": 0},
            ("",),
        ),
        (
            "*TipsForm/BaseTipsForm/bgImage/needHead/tips_paper_inner /Items/item*/lack/lackText",
            "缺",
            "부족",
            {"m_enableAutoSizing": 1, "m_fontSizeMin": 8.0, "m_fontSizeMax": 16.0, "m_enableWordWrapping": 0},
            ("",),
        ),
        # 오행 상성 패널 제목
        ("GameForm/BottomLeft/WuXingGenerationRestraint/Tex", "五行生克", "오행 상성", None, ("",)),
        # 지도 minimap/Text 중 UICNSControl 누락 지명
        *[
            ("MapShow*/minimap/Text/*", zh, ko, None, ("",))
            for zh, ko in _MAP_MINIMAP_TEXTS.items()
        ],
        # 튜토리얼 도해 내 정적 말풍선·안내 문구
        (
            "9006/Center Screen/Text01",
            "完成主线剧情...",
            "메인 스토리 완료...",
            {"m_enableAutoSizing": 1, "m_fontSizeMin": 28.0, "m_fontSizeMax": 72.0},
            ("",),
        ),
        (
            "GuideTipsForm9006/Center Screen/backGround/guide9006/9006/Center Screen/Text01",
            "完成主线剧情...",
            "메인 스토리 완료...",
            {"m_enableAutoSizing": 1, "m_fontSizeMin": 28.0, "m_fontSizeMax": 72.0},
            ("",),
        ),
        (
            "9006/Center Screen/Text02",
            "御剑离开此处！",
            "어검으로 이곳을 떠나자!",
            {"m_enableAutoSizing": 1, "m_fontSizeMin": 28.0, "m_fontSizeMax": 72.0},
            ("",),
        ),
        (
            "GuideTipsForm9006/Center Screen/backGround/guide9006/9006/Center Screen/Text02",
            "御剑离开此处！",
            "어검으로 이곳을 떠나자!",
            {"m_enableAutoSizing": 1, "m_fontSizeMin": 28.0, "m_fontSizeMax": 72.0},
            ("",),
        ),
        ("9007/Center Screen/tips_chat/text", "少侠何事？", "무슨 일이오?", None, ("",)),
        ("GuideTipsForm9007/Center Screen/backGround/guide9007/9007/Center Screen/tips_chat/text", "少侠何事？", "무슨 일이오?", None, ("",)),
        ("HowToPlayFormPlay04/Center Screen/Guide/Guide/guide9007/9007/Center Screen/tips_chat/text", "少侠何事？", "무슨 일이오?", None, ("",)),
        ("9007/Center Screen/tips_chat_new/text", "哦？", "오?", None, ("",)),
        ("GuideTipsForm9007/Center Screen/backGround/guide9007/9007/Center Screen/tips_chat_new/text", "哦？", "오?", None, ("",)),
        ("HowToPlayFormPlay04/Center Screen/Guide/Guide/guide9007/9007/Center Screen/tips_chat_new/text", "哦？", "오?", None, ("",)),
        ("new06/Center Screen/tips_chat/text", "怎么了？", "무슨 일이지?", None, ("",)),
        ("NewbieGuideFormPlay06/Center Screen/Guide/new06/new06/Center Screen/tips_chat/text", "怎么了？", "무슨 일이지?", None, ("",)),
        ("new06/Center Screen/tips_chat_new/text", "快去修炼！", "어서 수련해!", None, ("",)),
        ("NewbieGuideFormPlay06/Center Screen/Guide/new06/new06/Center Screen/tips_chat_new/text", "快去修炼！", "어서 수련해!", None, ("",)),
    ],
    "Entities/Timer.dat": [
        # RoleForm 의 존재하지 않는 keyName('tianfu') 및 스킬 무효 배지
        ("RoleForm/CanvasUI/equipWeapon/text_talent", "装备本命法宝/元婴", "본명 법보/원영 장착", None, ("", "tianfu")),
        ("RoleForm/CardGridSkill/skillHead*/label_focus/Text (TMP)", "失效", "무효", None, ("",)),
        # 뇌겁(결영 도겁) 창 호법 슬롯 및 도겁 시구/저장 권장 안내
        ("ThunderForm/CardBackpackForm/DharmaProtector*/text", "护法", "호법", None, ("",)),
        (
            "ThunderForm/CardBackpackForm/descText",
            "我欲冲霄破道程\n天降五雷淬体魂\n同袍护法承霹雳\n道心凝定元婴生\n<size=10><color=#FF0000>（建议存档后再进行渡劫）</color></size>",
            "하늘을 뚫고 도의 길로 나아가려 하니\n오뢰가 내려 육신과 영혼을 단련하네\n동료 호법이 벼락을 함께 막아 주니\n도심이 굳건해져 원영이 탄생하리라\n<size=10><color=#FF0000>(도겁 전에 저장하기를 권장합니다)</color></size>",
            None,
            ("",),
        ),
        # 보상 선택/가져가기 및 자동 생산 라벨
        ("CardPackForm/CanvasUI/text_select", "点击上方按钮选择奖励", "위 버튼을 클릭해 보상을 선택하세요", None, ("",)),
        ("CardPackForm/CanvasUI/text_take", "选择其中一个拿走", "하나를 선택해 가져가세요", None, ("",)),
        ("CardBackpackForm/CardBackpackForm/titleText (1)", "选一张拿走", "한 장을 선택해 가져가세요", None, ("",)),
        ("ProduceForm/ProduceForm/Auto/autoText", "自动", "자동", None, ("",)),
        # 연제 품질 확률·진행도 라벨
        *[
            ("*MakeForm/MakeForm/CanvasUI/Quality/qualityPercentage/*/text", zh, ko, None, ("",))
            for zh, ko in _QUALITY_TEXTS.items()
        ],
        ("*MakeForm/MakeForm/CanvasUI/Weapon/weaponUp/progress", "进度", "진행도", None, ("",)),
    ],
    "Entities/Tips.dat": [
        ("TipsEvent*/WidgetComCD/text", "锁定中", "잠금 중", None, ("",)),
        ("TipsEvent*/head/WidgetComCD/text", "锁定中", "잠금 중", None, ("",)),
        ("TipsGuideDungeon/Guide/desc", "点击桥进行交互", "다리를 클릭해 상호작용", None, ("",)),
        ("card_luck/luck/Text_luck", "机缘", "기연", None, ("",)),
    ],
}

UI_FIX_BUNDLES = frozenset(SPRITE_ASSET_FIXES) | frozenset(UI_CNS_KEY_FIXES) | frozenset(UI_TEXT_FIXES)


def _build_hierarchy(env):
    """env 안의 GameObject 경로·컴포넌트 목록을 1회 순회로 색인한다."""
    objs = {o.path_id: o for o in env.objects}
    go_name, go_comps = {}, {}
    tf_parent, tf_go, go_tf = {}, {}, {}
    for o in env.objects:
        tname = o.type.name
        if tname == "GameObject":
            tt = o.read_typetree()
            go_name[o.path_id] = tt.get("m_Name", "")
            go_comps[o.path_id] = [c["component"]["m_PathID"] for c in tt.get("m_Component", [])]
        elif tname in ("Transform", "RectTransform"):
            tt = o.read_typetree()
            tf_parent[o.path_id] = tt["m_Father"]["m_PathID"]
            gid = tt["m_GameObject"]["m_PathID"]
            tf_go[o.path_id] = gid
            go_tf[gid] = o.path_id

    path_cache = {}

    def go_path(gid: int) -> str:
        if gid in path_cache:
            return path_cache[gid]
        parts, tf, seen = [], go_tf.get(gid), set()
        while tf and tf not in seen:
            seen.add(tf)
            g = tf_go.get(tf)
            parts.append(go_name.get(g, ""))
            tf = tf_parent.get(tf)
        path = "/".join(reversed(parts))
        path_cache[gid] = path
        return path

    return objs, go_comps, {gid: go_path(gid) for gid in go_name}


def fix_sprite_assets(env, targets) -> int:
    """targets 의 TMP 텍스트 중 스프라이트 에셋이 비어 있는 것에 TextIcon 을 연결한다"""
    objs = {o.path_id: o for o in env.objects}
    icon = next((o.path_id for o in env.objects
                 if o.type.name == "MonoBehaviour" and o.peek_name() == SPRITE_ASSET), None)
    assert icon, f"{SPRITE_ASSET} 스프라이트 에셋을 찾지 못함"

    def root_name(go):
        t = objs[next(c["component"]["m_PathID"] for c in go["m_Component"]
                      if objs[c["component"]["m_PathID"]].type.name in ("Transform", "RectTransform"))]
        tt = t.read_typetree()
        while tt["m_Father"]["m_PathID"]:
            tt = objs[tt["m_Father"]["m_PathID"]].read_typetree()
        return objs[tt["m_GameObject"]["m_PathID"]].peek_name()

    names = {name for _, name in targets}
    n = 0
    for o in env.objects:
        if o.type.name != "GameObject" or o.peek_name() not in names:
            continue
        go = o.read_typetree()
        if (root_name(go), o.peek_name()) not in targets:
            continue
        for c in go["m_Component"]:
            co = objs[c["component"]["m_PathID"]]
            if co.type.name != "MonoBehaviour":
                continue
            t = co.read_typetree()
            if "m_spriteAsset" in t and not t["m_spriteAsset"]["m_PathID"]:
                t["m_spriteAsset"] = {"m_FileID": 0, "m_PathID": icon}
                co.save_typetree(t)
                n += 1
    return n


def fix_ui_cns_keys(env, fixes: dict[str, tuple[str, str]], hierarchy=None, mismatches=None) -> int:
    """빈 keyName 또는 오타 keyName 이 들어 있는 UICNSControl/EntityCNSControl 을 보정한다."""
    objs, go_comps, go_paths = hierarchy or _build_hierarchy(env)
    n = 0
    for gid, path in go_paths.items():
        spec = fixes.get(path)
        if spec is None:
            continue
        old_key, new_key = spec
        for cpid in go_comps.get(gid, ()):
            co = objs.get(cpid)
            if co is None or co.type.name != "MonoBehaviour":
                continue
            try:
                t = co.read_typetree()
            except Exception:
                continue
            if "keyName" in t and isinstance(t["keyName"], str):
                if t["keyName"] == old_key:
                    t["keyName"] = new_key
                    co.save_typetree(t)
                    n += 1
                elif t["keyName"] != new_key:
                    _note_mismatch(mismatches, path, t["keyName"], old_key)
    return n


def _note_mismatch(mismatches, path: str, cur: str, expected: str) -> None:
    entry = (path, cur, expected)
    if mismatches is not None:
        mismatches.append(entry)
    else:
        print(f"    ※ UI 원문 불일치로 건너뜀: {path} (현재 {cur!r}, 기대 {expected!r})")


def fix_ui_texts(env, rules: list[tuple], hierarchy=None, mismatches=None) -> int:
    """프리팹에 직접 들어 있는 정적 중국어 TMP m_text 를 한국어로 치환한다.

    경로는 맞는데 현재 문구가 기대한 중국어 원문과 다르면 덮어쓰지 않고
    mismatches(또는 표준 출력)에 목록으로 알린다.
    """
    objs, go_comps, go_paths = hierarchy or _build_hierarchy(env)
    exact_rules: dict[str, list[tuple]] = {}
    glob_rules: list[tuple] = []
    for rule in rules:
        pattern = rule[0]
        if any(ch in pattern for ch in "*?["):
            glob_rules.append(rule)
        else:
            exact_rules.setdefault(pattern, []).append(rule)

    n = 0
    for gid, path in go_paths.items():
        matched = list(exact_rules.get(path, ()))
        for rule in glob_rules:
            if fnmatchcase(path, rule[0]):
                matched.append(rule)
        if not matched:
            continue
        mbs = []
        cns_keys = []
        for cpid in go_comps.get(gid, ()):
            co = objs.get(cpid)
            if co is None or co.type.name != "MonoBehaviour":
                continue
            try:
                t = co.read_typetree()
            except Exception:
                continue
            if "keyName" in t and isinstance(t["keyName"], str):
                cns_keys.append(t["keyName"])
            if "m_text" in t and isinstance(t["m_text"], str):
                mbs.append((co, t))
        if not mbs:
            continue
        for co, t in mbs:
            cur = t["m_text"]
            usable = [r for r in matched if not any(k not in r[4] for k in cns_keys)]
            hit = next((r for r in usable if cur == r[1]), None)
            if hit is None:
                if usable:
                    expected = " | ".join(dict.fromkeys(r[1] for r in usable))
                    _note_mismatch(mismatches, path, cur, expected)
                continue
            _, expected_zh, ko_text, overrides, allowed_cns = hit
            t["m_text"] = ko_text
            if overrides:
                for k, v in overrides.items():
                    if k in t:
                        t[k] = v
            co.save_typetree(t)
            n += 1
    return n


def apply_ui_fixes(env, bundle: str, mismatches=None) -> int:
    """번들에 등록된 스프라이트·언어 키·정적 텍스트 보정을 모두 적용한다."""
    n = 0
    if bundle in SPRITE_ASSET_FIXES:
        n += fix_sprite_assets(env, SPRITE_ASSET_FIXES[bundle])
    need_cns = bundle in UI_CNS_KEY_FIXES
    need_txt = bundle in UI_TEXT_FIXES
    if need_cns or need_txt:
        hierarchy = _build_hierarchy(env)
        if need_cns:
            n += fix_ui_cns_keys(env, UI_CNS_KEY_FIXES[bundle], hierarchy=hierarchy,
                                 mismatches=mismatches)
        if need_txt:
            n += fix_ui_texts(env, UI_TEXT_FIXES[bundle], hierarchy=hierarchy,
                              mismatches=mismatches)
    return n
