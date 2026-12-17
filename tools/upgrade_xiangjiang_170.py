"""Bind sourced opening events to the executable Xiangjiang local windows."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi

BATTLE = "红军长征-湘江战役-1934.11.25至1934.12.01"
PROFILE = "LM01-xiangjiang"
SOURCE_VERSION = "1.6.0"
VERSION = "1.7.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def evidence(locator):
    return [{"source_id": "XJ_GX", "locator": locator}]


def operation(identity, date, unit_ids, places, description, locator):
    refs = evidence(locator)
    return {
        "id": identity,
        "kind": "defense",
        "date": {"label": date, "precision": "period" if "上午" in date else "day"},
        "unit_ids": unit_ids,
        "unit_scopes": {
            uid: {
                "extent": "elements",
                "scope": "来源明确该单位或其投入部在本地窗口承担防御/阻击；未核同日现员、装备、阵位或整建制到场。",
                "evidence": copy.deepcopy(refs),
            }
            for uid in unit_ids
        },
        "places": [{"name": place, "position": None, "evidence": copy.deepcopy(refs)} for place in places],
        "description": description,
        "evidence": copy.deepcopy(refs),
        "limitations": "本事件仅把已有局部计算身份绑定到来源过程；未知人员、装备、坐标、战损和后续增援保持未知。",
    }


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    xinxu = next(row for row in value["phases"] if row["id"] == "xinxu_nov28")
    guanghuapu = next(row for row in value["phases"] if row["id"] == "guanghuapu_nov30_morning")
    xinxu["operations"] = [operation(
        "LM01-XJ-xinxu-opening-Nov28", "1934-11-28",
        ["lm.red.regiment14", "lm.red.regiment15", "lm.red.cmc_artillery_battalion", "lm.gx.division44"],
        ["新圩"],
        "新圩首日，红三军团第5师第14、15团及配属炮兵在新圩方向阻击桂军第44师；29日起的桂24、45师增援仍留在后续事件。",
        "新圩：28日与后续投入")]
    guanghuapu["operations"] = [operation(
        "LM01-XJ-guanghuapu-opening-Nov30-morning", "1934-11-30 上午",
        ["lm.red.regiment10", "lm.gx.division43"],
        ["光华铺", "界首"],
        "光华铺上午，红三军团第4师第10团承担通道阻击，桂军第43师局部投入；红5师的午后或晚间接替保留为另一个阶段事件。",
        "光华铺上午红10团与桂43师")]
    value["coverage"]["notes"].append(
        "1.7.0将新圩首日和光华铺上午两个可执行局部窗口绑定到来源事件；不提前纳入后续增援、不补造逐单位初态，不改变1.6.0及更早版本。"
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
        raise SystemExit("拒绝覆盖已有不同的湘江1.7.0目标绑定")
    profile[VERSION] = binding
    binding_path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
