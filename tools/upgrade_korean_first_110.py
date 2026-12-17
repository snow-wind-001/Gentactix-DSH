"""Bind the sourced Liangshuidong and Unsan windows for the First Campaign."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi

BATTLE = "抗美援朝-第一次战役-1950.10.25至1950.11.05"
PROFILE = "KW01-first"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def refs(source_id, locator):
    return [{"source_id": source_id, "locator": locator}]


def operation(identity, kind, date, unit_ids, places, description, source_id, locator):
    evidence = refs(source_id, locator)
    return {
        "id": identity,
        "kind": kind,
        "date": {"label": date, "precision": "period"},
        "unit_ids": unit_ids,
        "unit_scopes": {
            uid: {
                "extent": "elements",
                "scope": "来源只确认该单位或参战部在本地窗口承担接敌、阻击或配属火力任务；未核同日现员、装备、精确阵位或完整后续梯队。",
                "evidence": copy.deepcopy(evidence),
            }
            for uid in unit_ids
        },
        "places": [{"name": place, "position": None, "evidence": copy.deepcopy(evidence)} for place in places],
        "description": description,
        "evidence": copy.deepcopy(evidence),
        "limitations": "仅绑定公开战史中的局部过程；未知兵额、装备、阵位、航空和后续救援保持未知，不写入运行账。",
    }


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    liang = next(p for p in value["phases"] if p["id"] == "liangshuidong_opening")
    unsan = next(p for p in value["phases"] if p["id"] == "unsan_evening")
    liang["operations"] = [operation(
        "KW01-LSD-contact-Oct25-1020", "combat", "1950-10-25 10时20分至12时",
        ["kw.cn.regiment354", "kw.rok.regiment2.battalion3"], ["两水洞"],
        "第354团与韩军第2团加强第3营在两水洞方向前期接触；中午后的韩军主力救援及14时30分第353团部分参战留在后续时序。",
        "KW1_LSD", "10时20分主力进入设伏地段；中午开始韩第2团主力救援；14时30分353团部分兵力参战")]
    unsan["operations"] = [operation(
        "KW01-UNSAN-ground-attack-Nov1-1700", "combat", "1950-11-01 17时至21时",
        ["kw.cn.division115", "kw.cn.division116", "kw.cn.division117",
         "kw.us.cavalry8.battalion1", "kw.us.cavalry8.battalion2", "kw.us.cavalry8.battalion3",
         "kw.rok.regiment15", "kw.us.artillery99.battery_c", "kw.us.tank70.company_b.attached_platoon"],
        ["云山"],
        "第39军115、116、117师按三路任务对云山方向发起地面主攻，蓝方登记第8骑兵团第1—3营、韩军第15团及配属炮兵和坦克排；不跨入2日救援、航空或后续突围。",
        "KW1_UNSAN", "39军115、116、117师的三路任务；总攻提前至17时；中文配属番号与美方分项交叉核对")]
    value["coverage"]["notes"].append(
        "1.1.0将两水洞前期接触与云山11月1日晚地面主攻绑定到来源操作；后续救援、航空、撤退和完整战役过程仍未纳入本地执行窗口。"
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
    path = ROOT / "data/historical_objective_bindings.json"
    bindings = json.loads(path.read_text(encoding="utf-8"))
    profile = bindings["profiles"][PROFILE]
    binding = copy.deepcopy(profile[SOURCE_VERSION])
    binding["initial_definition_hash"] = hi.digest(value)
    if profile.get(VERSION) not in (None, binding):
        raise SystemExit("拒绝覆盖已有不同的第一次战役1.1.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
