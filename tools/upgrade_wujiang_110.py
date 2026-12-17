"""Bind the sourced Jiangjiehe bridge and follow-on crossing windows."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi

BATTLE = "红军长征-强渡乌江-1935.01.01至1935.01.06"
PROFILE = "LM02-wujiang"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.1"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def evidence(source_id, locator):
    return [{"source_id": source_id, "locator": locator}]


def operation(identity, kind, date, unit_ids, places, description, source_id, locator):
    refs = evidence(source_id, locator)
    return {
        "id": identity,
        "kind": kind,
        "date": {"label": date, "precision": "period"},
        "unit_ids": unit_ids,
        "unit_scopes": {
            unit_id: {
                "extent": "elements",
                "scope": "来源只确认该参战部在江界河局部窗口承担桥头、浮桥或后续通行任务；未核同日现员、装备、精确河岸阵位或整建制到场。",
                "evidence": copy.deepcopy(refs),
            }
            for unit_id in unit_ids
        },
        "places": [{"name": place, "position": None, "evidence": copy.deepcopy(refs)} for place in places],
        "description": description,
        "evidence": copy.deepcopy(refs),
        "limitations": "仅绑定公开回忆与战史中的江界河局部过程；渡场容量、工程时间、人员装备和非战斗损失仍未标定。",
    }


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(row for row in value["phases"] if row["id"] == "follow_on_jan3")
    red = ["lm.red.cmc", "lm.red.cmc_column", "lm.red.corps5"]
    phase["operations"] = [
        operation(
            "LM02-WJ-jiangjiehe-bridge-open-Jan3-morning", "combat", "1935-01-03 当日上午",
            red + ["lm.blue.jiangfang", "lm.blue.regiment3", "lm.blue.training", "lm.blue.independent"],
            ["江界河"],
            "江界河浮桥架成，桥头夺取与持续渡运开始衔接；架桥完成不等于军委纵队和红5军团已经全部通过。",
            "WJ_MEMOIR", "编者导语：至3日军委纵队和红5军团由江界河过江；再强渡、猛追两节",
        ),
        operation(
            "LM02-WJ-follow-on-crossing-Jan3-afternoon", "movement", "1935-01-03 12:00至17:00",
            red, ["江界河", "北岸集结地域"],
            "浮桥开放后的整建制通行与北岸集结，按有限河线、排队和容量计算；17时只是局部模型上界，不强制历史战果。",
            "WJ_MEMOIR", "编者导语：至3日军委纵队和红5军团由江界河过江；再强渡、猛追两节",
        ),
    ]
    # The Jiangfang headquarters is a sourced command reference in this
    # operation. Its three subordinate units are the calculable local leaves.
    phase["operations"][0]["unit_scopes"]["lm.blue.jiangfang"].update(
        extent="reference",
        scope="来源确认江防指挥部作为当面指挥参考；实际局部守备由所列三个下属单位计算，避免父子身份双计。",
    )
    value["coverage"]["notes"].append(
        "1.1.0将江界河浮桥架成与后续通行两个局部窗口绑定到来源操作；此前的猴场、回龙场和1月2日试渡事件仍属于阶段前置参考，未被错误迁入1月3日执行窗口。"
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
        raise SystemExit("拒绝覆盖已有不同的乌江1.1.0目标绑定")
    profile[VERSION] = binding
    binding_path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
