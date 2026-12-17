"""Pin source-scoped objective guidance for the Iron Triangle phase."""
import argparse
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gentactix import historical_initial as hi

BATTLE = "抗美援朝-第五次战役-1951.04.22至1951.06.10"
PROFILE = "KW05-fifth"
VERSION = "1.1.0"
PHASE = "iron_blockade"


def build_pin():
    definition = hi.definition(BATTLE, VERSION)
    phase = next(row for row in definition["phases"] if row["id"] == PHASE)
    evidence = [
        {"source_id": "KW5_IRON_CN", "locator": "铁原阻击战：第63军三师配置、189师交接和6月12日转休整"},
        {"source_id": "KW5_IRON_MOD", "locator": "5月28日17时命令、25公里正面、6月1日进攻及6月12日任务完成"},
    ]
    for item in evidence:
        if item["source_id"] not in definition["sources"]:
            raise ValueError("objective source missing from historical definition")
    guidance = {
        "team": "red",
        "profile": "delay",
        "objective_label": "涟川—铁原阻击地域与南撤通路",
        "scope_note": (
            "只计算第63军及配属第194师的铁原阻击工作范围；目标是保持阻击通路和保存可用编组，"
            "不把铁原城区控制、第五次战役总结果或公开总损失换算成必达条件。"
        ),
        "not_covered": [
            "第五次战役完整三阶段和跨阶段兵力继承",
            "逐单位同日人员、装备、弹药、精确阵位及战损",
            "联合国军完整师团序列、航空火力与历史效能标定",
        ],
        "evidence": copy.deepcopy(evidence),
    }
    return {
        "initial_definition_hash": hi.digest(definition),
        "phases": {
            PHASE: {
                "guidance": guidance,
                "source_hashes": {
                    item["source_id"]: hi.digest(definition["sources"][item["source_id"]])
                    for item in evidence
                },
            }
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = ROOT / "data/historical_objective_bindings.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    profile = data.setdefault("profiles", {}).setdefault(PROFILE, {})
    wanted = build_pin()
    actual = profile.get(VERSION)
    if actual is not None and actual != wanted:
        raise SystemExit("existing Iron objective binding differs; review explicitly")
    if args.check:
        if actual != wanted:
            raise SystemExit("Iron objective binding missing")
        print("Iron objective binding: checked")
        return
    if actual is None:
        profile[VERSION] = wanted
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Iron objective binding: published; old default and historical facts unchanged")


if __name__ == "__main__":
    main()
