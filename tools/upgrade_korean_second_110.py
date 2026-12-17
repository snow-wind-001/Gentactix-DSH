"""Bind sourced Samsori and Chosin East local windows for the Second Campaign."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi

BATTLE = "抗美援朝-第二次战役-1950.11.07至1950.12.24"
PROFILE = "KW02-second"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def operation(identity, kind, date, unit_ids, places, description, locator):
    evidence = [{"source_id": "KW2_CN", "locator": locator}]
    return {
        "id": identity,
        "kind": kind,
        "date": {"label": date, "precision": "period"},
        "unit_ids": unit_ids,
        "unit_scopes": {
            uid: {
                "extent": "elements",
                "scope": "来源只确认该单位或参战部在本地局部窗口承担主攻、阻击或被围任务；未核同日现员、装备、精确阵位、航空和后续梯队。",
                "evidence": copy.deepcopy(evidence),
            }
            for uid in unit_ids
        },
        "places": [{"name": place, "position": None, "evidence": copy.deepcopy(evidence)} for place in places],
        "description": description,
        "evidence": copy.deepcopy(evidence),
        "limitations": "仅绑定公开战史中的局部过程；未把战役总兵力、冻伤、航空、后续撤离或宣传战果写入运行账。",
    }


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    samsori = next(p for p in value["phases"] if p["id"] == "samsori_blocking")
    chosin = next(p for p in value["phases"] if p["id"] == "chosin_east_nov30")
    samsori["operations"] = [operation(
        "KW02-SAMSORI-blocking-Nov29", "combat", "1950-11-29 00时至06时",
        ["kw.cn.division113", "kw.us.cavalry_division1"], ["三所里", "价川以南走廊"],
        "志愿军第113师在三所里方向对美骑兵第1师相关部队实施道路阻击，作用是迟滞和抢占退路，不预设整师歼灭。",
        "西线反击：113师与美骑1师，11月28—29日")]
    chosin["operations"] = [operation(
        "KW02-CHOSIN-xinxing-Nov30-evening", "combat", "1950-11-30 18时至24时",
        ["kw.cn.division80", "kw.cn.division81", "kw.us.regiment31.task_force"], ["新兴里", "长津湖东岸"],
        "第80、81师在长津湖东岸新兴里方向发起夜间主攻，美第31团级战斗队作为当面被围任务群登记；不写成陆战第1师全歼，也不提前投入第26军。",
        "东线推进：30日晚第80、81师主攻")]
    value["coverage"]["notes"].append(
        "1.1.0将三所里道路阻击和长津湖东岸新兴里11月30日晚两个局部窗口绑定到来源操作；后续救援、航空、冻伤、兴南撤离和完整战役过程仍未纳入。"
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
        raise SystemExit("拒绝覆盖已有不同的第二次战役1.1.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
