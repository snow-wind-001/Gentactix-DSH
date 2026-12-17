"""Bind sourced Luding Bridge windows to executable historical operations."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi

BATTLE = "红军长征-强渡大渡河与飞夺泸定桥-1935.05.24至1935.05.29"
PROFILE = "LM05-dadu"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def evidence(locator):
    return [{"source_id": "XINHUA", "locator": locator}]


def operation(identity, kind, date, unit_ids, places, description, locator):
    refs = evidence(locator)
    return {
        "id": identity,
        "kind": kind,
        "date": {"label": date, "precision": "hour"},
        "unit_ids": unit_ids,
        "unit_scopes": {
            unit_id: {
                "extent": "elements",
                "scope": "来源只确认该参战部在泸定桥局部窗口承担到桥、组织或突击任务；未核同日现员、装备、精确桥头阵位或全团到场。",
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
        "limitations": "事件绑定公开战史中的泸定桥局部窗口；铁索攀爬、桥板损坏、增援抵达、全军通过和战损仍未标定。",
    }


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(row for row in value["phases"] if row["id"] == "luding_may29")
    unit_ids = ["dd.red.reg4", "dd.blue.reg38"]
    phase["operations"] = [
        operation(
            "LM05-DD-luding-arrival-May29-06", "concentration", "1935-05-29 06:00",
            unit_ids, ["泸定桥西端"],
            "红4团于6时许到达泸定桥西端，进行侦察、组织突击和铺板；川军第38团泸定桥守备部作为当面守备身份登记。",
            "29日6时到桥、16时突击及红4团连级分工",
        ),
        operation(
            "LM05-DD-luding-assault-May29-16", "combat", "1935-05-29 16:00",
            unit_ids, ["泸定桥"],
            "16时，红4团22人突击队发起夺桥行动，后续分队铺板跟进并扩大控制；22人是突击梯队规模，不作为全团现员或固定损失。",
            "29日6时到桥、16时突击及红4团连级分工",
        ),
    ]
    value["coverage"]["notes"].append(
        "1.1.0将泸定桥6时到桥和16时夺桥两个公开窗口绑定到固定操作；安顺场船渡、两岸纵队、铁索攀爬效能、桥板状态、全军通过与战损仍需独立建模。"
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
        raise SystemExit("拒绝覆盖已有不同的大渡河1.1.0目标绑定")
    profile[VERSION] = binding
    binding_path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
