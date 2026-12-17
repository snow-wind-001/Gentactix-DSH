"""Publish the Iron Blockade process handoff and aggregate-loss references.

This is a new, immutable historical snapshot.  The added loss rows are source
measurements only.  They do not populate unit facts, deduct personnel, or set
AFSIM effectiveness parameters.
"""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi

BATTLE = "抗美援朝-第五次战役-1951.04.22至1951.06.10"
SOURCE_ID = "KW5_IRON_XH"
VERSION = "1.8.0"
OUT = ROOT / "data" / "historical_initial" / "KW05-fifth" / f"{VERSION}.json"

SOURCE = {
    SOURCE_ID: {
        "title": "军史回眸之铁原阻击战：志愿军出色的战术素养击败美军优势火力",
        "url": "https://www.xinhuanet.com/mil/2021-02/21/c_1211034081.htm",
        "publisher": "新华网转载中国军网，2021-02-21",
        "evidence_kind": "published_secondary",
        "original_archive_examined": False,
        "limitations": "公开战史回顾；“部队伤亡达两万余人”是第63军阶段总量口径，不提供逐师逐日伤亡或伤亡类别，不能反推本局人员扣减。",
    }
}


def _measurement(*, identity, metric, quantity, statistic, label, population,
                 evidence, limitations, row_id):
    return {
        "id": row_id,
        "date": {"label": label, "precision": "period"},
        "unit_ids": [identity],
        "metric": metric,
        "quantity": quantity,
        "statistic": statistic,
        "population": population,
        "evidence": evidence,
        "limitations": limitations,
    }


def build():
    value = copy.deepcopy(hi.definition(BATTLE, "1.7.0"))
    value["version"] = VERSION
    value["sources"].update(copy.deepcopy(SOURCE))
    phase = next(row for row in value["phases"] if row["id"] == "iron_blockade")

    relief = next(row for row in phase["operations"] if row["id"] == "KW05-Iron-relief-Jun3")
    relief["transitions"] = [{
        "id": "KW05-Iron-handoff-189-to-188-Jun3",
        "kind": "relief",
        "from_unit_ids": ["kw.cn.division189"],
        "to_unit_ids": ["kw.cn.division188"],
        "scope": "第189师在连续阻击后建制受损，阵地逐步移交第188师；第563团为第188师所属接替分队，不能把本事件解释为第189师全部人员已转入第188师。",
        "evidence": [{
            "source_id": "KW5_IRON_CN",
            "locator": "第189师交接与第188师接替",
        }],
    }]

    phase["measurements"].append(_measurement(
        identity="kw.cn.corps63",
        metric="personnel",
        quantity={"relation": "gt", "lower": 20000, "upper": None, "unit": "persons"},
        statistic="reported_casualties",
        label="1951年5月下旬至6月上旬铁原阻击阶段",
        population="新华网公开战史回顾所称第63军部队伤亡总量；范围为军级阶段概数，未拆分为阵亡、负伤、失踪或非战斗减员。",
        evidence=[{"source_id": SOURCE_ID, "locator": "连续抵抗十几天后部队伤亡达两万余人"}],
        limitations="军级阶段总量，不能与第189师不足万人、第563团时间快照或第五次战役全军减员相减相加，不写入unit facts。",
        row_id="KW05-Iron-M-63-casualties",
    ))
    phase["measurements"].append(_measurement(
        identity="kw.un.division1cav",
        metric="personnel",
        quantity={"relation": "gt", "lower": 15000, "upper": None, "unit": "persons"},
        statistic="reported_casualties",
        label="1951年5月下旬至6月上旬铁原阻击阶段",
        population="中国军队公开战史对美军4个师轮番进攻造成的毙伤总量表述；以美骑兵第1师作为当面联合国军统计对象参考，不代表该师单独损失。",
        evidence=[{"source_id": "KW5_IRON_MIL2024", "locator": "第189师阶段及铁原阻击战共歼敌一万五千余人的公开战史表述"}],
        limitations="这是中方公开的毙伤合计口径，统计对象覆盖当面进攻部队而非单一师，不能转成AFSIM逐回合阵亡或负伤。",
        row_id="KW05-Iron-M-un-casualties",
    ))

    value["coverage"]["notes"].append(
        "1.8.0将第189师向第188师的阶段性接替登记为事件级relief关系；新增第63军自身伤亡两万余和当面联合国军毙伤一万五千余的只读统计口径，不把任一数字分摊到单位或裁决回合。"
    )
    hi.validate_definition(value)
    return value


def main():
    value = build()
    OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    bindings_path = ROOT / "data" / "historical_objective_bindings.json"
    bindings = json.loads(bindings_path.read_text(encoding="utf-8"))
    profile = bindings["profiles"]["KW05-fifth"]
    profile[VERSION] = copy.deepcopy(profile["1.7.0"])
    profile[VERSION]["initial_definition_hash"] = hi.digest(value)
    bindings_path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value),
                      "measurements": len(next(row for row in value["phases"] if row["id"] == "iron_blockade")["measurements"])},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
