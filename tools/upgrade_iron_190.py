"""Record the sourced command-date variant for Iron 1.9.0."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi

BATTLE = "抗美援朝-第五次战役-1951.04.22至1951.06.10"
VERSION = "1.9.0"
OUT = ROOT / "data" / "historical_initial" / "KW05-fifth" / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, "1.8.0"))
    value["version"] = VERSION
    operation = next(row for phase in value["phases"] for row in phase.get("operations", [])
                     if row["id"] == "KW05-Iron-order-May28-17")
    operation["date_variants"] = [{
        "label": "1951年5月27日",
        "precision": "day",
        "scope": "部分公开战史回顾将接到死守铁原的紧急命令记为5月27日，但未提供与5月28日17时相同的钟点精度；该说法不覆盖主时间锚点。",
        "evidence": [{
            "source_id": "KW5_IRON_CN",
            "locator": "5月27日第63军军长接到死守铁原紧急命令",
        }],
    }]
    value["coverage"]["notes"].append(
        "1.9.0保留5月28日17时为主时间锚点，并登记部分公开回顾所写5月27日的日期差异；日期差异不改写事件排序、模型时钟或单位到场。"
    )
    hi.validate_definition(value)
    return value


def main():
    value = build()
    OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path = ROOT / "data" / "historical_objective_bindings.json"
    bindings = json.loads(path.read_text(encoding="utf-8"))
    profile = bindings["profiles"]["KW05-fifth"]
    profile[VERSION] = copy.deepcopy(profile["1.8.0"])
    profile[VERSION]["initial_definition_hash"] = hi.digest(value)
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
