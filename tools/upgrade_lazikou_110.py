"""Bind the sourced Lazikou night-assault sequence to executable operations."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi

BATTLE = "红军长征-腊子口战斗-1935.09.16至1935.09.17"
PROFILE = "LM08-lazikou"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def evidence(locator):
    return [{"source_id": "XINHUA", "locator": locator}]


def operation(identity, kind, date, unit_ids, description, locator):
    refs = evidence(locator)
    return {
        "id": identity,
        "kind": kind,
        "date": {"label": date, "precision": "period"},
        "unit_ids": unit_ids,
        "unit_scopes": {
            unit_id: {
                "extent": "elements",
                "scope": "来源只确认该参战部在腊子口夜间攻坚的相应阶段承担任务；未核同日现员、装备、精确工事阵位或整建制到场。",
                "evidence": copy.deepcopy(refs),
            }
            for unit_id in unit_ids
        },
        "places": [{"name": "腊子口", "position": None, "evidence": copy.deepcopy(refs)}],
        "description": description,
        "evidence": copy.deepcopy(refs),
        "limitations": "仅绑定公开战史中的夜间攻坚过程；攀崖耗时、守军增援、武器效能和战损仍未标定。",
    }


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(row for row in value["phases"] if row["id"] == "night_assault")
    unit_ids = ["lz.red.reg4", "lz.blue.div14"]
    phase["operations"] = [
        operation("LM08-LZ-front-contact-Sep16-evening", "combat", "1935-09-16 晚间", unit_ids,
                   "红4团进攻隘口，正面攻击受阻后调整部署。", "16日晚进攻至17日突破"),
        operation("LM08-LZ-cliff-flank-Sep16-night", "combat", "1935-09-16至1935-09-17 夜间", unit_ids,
                   "组织正面牵制和攀崖迂回，登崖人员为后续突击创造通道。", "16日晚进攻至17日突破"),
        operation("LM08-LZ-bridge-breakthrough-midnight", "combat", "1935-09-16至1935-09-17 半夜时分", unit_ids,
                   "正面进攻与侧后突击呼应，红军突破桥头守备；半夜保留为时段，不换算为00时。", "16日晚进攻至17日突破"),
        operation("LM08-LZ-follow-through-after-breakthrough", "movement", "1935-09-17 突破后", unit_ids,
                   "红4团通过桥头并追击，17日仅作为本地教学窗口收束，不表示已核到具体结束时刻。", "16日晚进攻至17日突破"),
    ]
    value["coverage"]["notes"].append(
        "1.1.0将腊子口晚间接触、攀崖迂回、桥头突破和后续通过四个公开过程窗口绑定到固定操作；精确阵位、攀登效能、兵力和战损仍未知。"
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
        raise SystemExit("拒绝覆盖已有不同的腊子口1.1.0目标绑定")
    profile[VERSION] = binding
    binding_path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
