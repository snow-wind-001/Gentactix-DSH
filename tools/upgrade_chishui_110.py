"""Bind sourced Four Crossings of Chishui windows to executable phase operations."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi

BATTLE = "红军长征-四渡赤水-1935.01.19至1935.03.22"
PROFILE = "LM03-chishui"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def evidence(source_id, locator):
    return [{"source_id": source_id, "locator": locator}]


def operation(identity, kind, date, unit_ids, places, description, source_id, locator):
    refs = evidence(source_id, locator)
    return {
        "id": identity,
        "kind": kind,
        "date": {"label": date, "precision": "period" if "晚" in date else "day"},
        "unit_ids": unit_ids,
        "unit_scopes": {
            unit_id: {
                "extent": "elements",
                "scope": "来源只确认该参战部在本阶段承担所述接战或渡运任务；未核同日现员、装备、精确阵位或整建制到场。",
                "evidence": copy.deepcopy(refs),
            }
            for unit_id in unit_ids
        },
        "places": [
            {"name": place, "position": None, "evidence": copy.deepcopy(refs)}
            for place in places
        ],
        "description": description,
        "evidence": copy.deepcopy(refs),
        "limitations": "仅绑定公开过程叙述到固定阶段；未把现代聚落中心当作渡口或阵地，未知人数、装备、战损和战术坐标保持未知。",
    }


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phases = {phase["id"]: phase for phase in value["phases"]}
    phases["tucheng_jan28"]["operations"] = [operation(
        "LM03-CS-tucheng-contact-Jan28", "combat", "1935-01-28",
        ["cs.red.r3", "cs.red.r5", "cs.red.r2div", "cs.blue.guo"],
        ["土城", "青杠坡"],
        "土城青杠坡接战。红3、红5军团土城参战部及红1军团第2师参战部与郭勋祺旅接触，红军发现敌情规模超出预判后调整行动；不把局部接战写成全歼。",
        "TUCHENG", "红3、5军团与郭勋祺部；红2师投入")]
    phases["crossing_one"]["operations"] = [operation(
        "LM03-CS-crossing-one-Jan29", "movement", "1935-01-29",
        ["cs.red.crossing"],
        ["土城", "元厚"],
        "一渡赤水。中央红军渡河集合由土城、元厚等处西渡并向扎西集结；渡河是有限河线上的分批运输，不等同于所有部队同刻完成。",
        "HISTORY", "四次渡河的方向、地域和日期")]
    phases["crossing_two"]["operations"] = [operation(
        "LM03-CS-crossing-two-Feb18", "movement", "1935-02-18",
        ["cs.red.crossing"],
        ["太平渡", "二郎滩"],
        "二渡赤水。中央红军经太平渡、二郎滩等渡点回师黔北；各部起止不同时，仍须按渡口容量和排队计算。",
        "HISTORY", "四次渡河的方向、地域和日期")]
    phases["crossing_three"]["operations"] = [operation(
        "LM03-CS-crossing-three-Mar16", "movement", "1935-03-16",
        ["cs.red.crossing"],
        ["茅台"],
        "三渡赤水。中央红军经茅台方向西渡，继续调动追击军；此事件只登记渡运任务，不生成敌军在渡口的接触。",
        "HISTORY", "四次渡河的方向、地域和日期")]
    phases["crossing_four"]["operations"] = [operation(
        "LM03-CS-crossing-four-Mar21-night", "movement", "1935-03-21至1935-03-22 21日晚起",
        ["cs.red.crossing"],
        ["二郎滩", "九溪口", "太平渡"],
        "四渡赤水。主力折返并利用二郎滩、九溪口、太平渡等渡点渡河，佯动分队与主力分离；不把3月22日15时的叙述窗口当作所有后卫同刻到达。",
        "HISTORY", "四次渡河的方向、地域和日期")]
    value["coverage"]["notes"].append(
        "1.1.0将土城接战及四次渡河窗口绑定到固定来源事件；渡口战术坐标、部队现员、装备与战损仍未知，不能宣称完整历史会战复原。"
    )
    hi.validate_definition(value)
    return value


def main():
    value = build()
    serialized = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    if OUT.exists():
        if OUT.read_text(encoding="utf-8") != serialized:
            raise SystemExit(f"已发布版本内容不一致：{OUT.relative_to(ROOT)}")
    else:
        OUT.write_text(serialized, encoding="utf-8")

    binding_path = ROOT / "data/historical_objective_bindings.json"
    bindings = json.loads(binding_path.read_text(encoding="utf-8"))
    profile = bindings["profiles"][PROFILE]
    binding = copy.deepcopy(profile[SOURCE_VERSION])
    binding["initial_definition_hash"] = hi.digest(value)
    if profile.get(VERSION) not in (None, binding):
        raise SystemExit("拒绝覆盖已有不同的四渡赤水1.1.0目标绑定")
    profile[VERSION] = binding
    binding_path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
