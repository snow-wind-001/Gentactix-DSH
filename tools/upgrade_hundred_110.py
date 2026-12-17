"""Bind the sourced Shinaoshan covering action in the Hundred Regiments profile."""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi


BATTLE = "抗日战争-百团大战-1940.08.20至1941.01.24"
PROFILE = "AJ14-hundred"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "shinaoshan_aug21")
    evidence = [{"source_id": "BT_YANGQUAN", "locator": "狮脑山14、769团与阳泉独立混成4旅团有关部队"}]
    phase["operations"] = [{
        "id": "AJ14-HUNDRED-shinaoshan-cover-0821",
        "kind": "combat",
        "date": {"label": "1940-08-21 06时至14时", "precision": "period"},
        "unit_ids": [
            "ww2.cn.regiment14",
            "ww2.cn.regiment769",
            "ww2.jp.independent_battalion15",
        ],
        "unit_scopes": {
            "ww2.cn.regiment14": {
                "extent": "elements",
                "scope": "来源确认第14团承担狮脑山掩护破袭任务；未核本窗口现员、装备和精确阵位。",
                "evidence": copy.deepcopy(evidence),
            },
            "ww2.cn.regiment769": {
                "extent": "elements",
                "scope": "来源确认第769团参与狮脑山方向掩护；不把第129师其他部队或全战役105团并入本窗口。",
                "evidence": copy.deepcopy(evidence),
            },
            "ww2.jp.independent_battalion15": {
                "extent": "elements",
                "scope": "仅登记独立混成第4旅团所属狮脑山方向第15大队；不把旅团全部守备和后续扫荡部队物化。",
                "evidence": copy.deepcopy(evidence),
            },
        },
        "places": [{"name": "狮脑山方向", "position": None, "evidence": copy.deepcopy(evidence)}],
        "description": (
            "第14团与第769团在狮脑山方向承担交通破袭的掩护任务，"
            "日军独立步兵第15大队作为当地守备方向部队记录；本窗口不代表全战役铁路瘫痪或反扫荡结局。"
        ),
        "evidence": evidence,
        "limitations": (
            "仅绑定狮脑山局部掩护窗口；未纳入铁路桥隧逐目标破袭、全战役105团、"
            "后续据点攻坚、反扫荡、现员装备或历史战损。"
        ),
    }]
    value["coverage"]["notes"].append(
        "1.1.0将1940年8月21日狮脑山第14、769团掩护破袭窗口绑定到来源操作；全战役105团和后续反扫荡保持独立。"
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
        raise SystemExit("拒绝覆盖已有的百团大战1.1.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
