"""Bind the sourced Maryang San 317-heights window for the Autumn 1951 campaign."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi


BATTLE = "抗美援朝-夏秋季防御战役-1951.08.18至1951.10.22"
PROFILE = "KW06-autumn1951"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "maryang_oct5")
    evidence = [{"source_id": "KW6_AWM", "locator": "5日04时接近、10时雾散与317高地第一线"}]
    ids = ["kw.cn.regiment571", "kw.au.rar3"]
    phase["operations"] = [{
        "id": "KW06-MARYANG-317-Oct5-0400",
        "kind": "combat",
        "date": {"label": "1951-10-05 04时至12时", "precision": "period"},
        "unit_ids": ids,
        "unit_scopes": {
            "kw.cn.regiment571": {
                "extent": "elements",
                "scope": "来源确认第571团在317高地方向防御；未核本阶段现员、装备、精确阵位和后续换防。",
                "evidence": [{"source_id": "KW6_DVA", "locator": "Forces involved：571团防线"}],
            },
            "kw.au.rar3": {
                "extent": "elements",
                "scope": "来源确认3RAR于10月5日向317高地发起攻击；不提前计入次日主峰巩固或后续反扑。",
                "evidence": copy.deepcopy(evidence),
            },
        },
        "places": [{"name": "马良山317高地", "position": None, "evidence": copy.deepcopy(evidence)}],
        "description": (
            "3RAR于10月5日凌晨接近，10时雾散后攻击马良山317高地第一线；"
            "第571团登记为当面防御。炮兵、坦克支援身份保持历史参考，不在本窗口凭空生成库存或射击量。"
        ),
        "evidence": evidence,
        "limitations": (
            "仅绑定10月5日317高地局部窗口；未把355高地、10月6—8日巩固、11月4日反击、"
            "坦克炮兵具体配属、现员装备或战损写入运行账。"
        ),
    }]
    value["coverage"]["notes"].append(
        "1.1.0将马良山317高地10月5日04—12时攻防窗口绑定到来源操作；后续巩固、反扑和坦炮协同仍未纳入。"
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
        raise SystemExit("拒绝覆盖已有的夏秋季防御战役1.1.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
