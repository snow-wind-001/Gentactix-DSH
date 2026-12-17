"""Bind the sourced Chipyong-ni second-night window for the Fourth Campaign.

This is an additive historical-initial revision.  The 1.0.0 record remains
unchanged so saved games and earlier evidence keep their original hash.
"""
import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gentactix import historical_initial as hi


BATTLE = "抗美援朝-第四次战役-1951.01.25至1951.04.21"
PROFILE = "KW04-fourth"
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
OUT = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"


def _operation():
    evidence = [
        {"source_id": "KW4_CN", "locator": "2月14日晚调整六个团攻击部署"},
        {"source_id": "KW4_US", "locator": "砥平里23团与法国营防御"},
        {"source_id": "KW4_PRESS", "locator": "砥平里37野战炮兵营支援"},
    ]
    unit_ids = [
        "kw.cn.division119",
        "kw.cn.division115.chipyong_elements",
        "kw.cn.division126.chipyong_elements",
        "kw.us.infantry_regiment23",
        "kw.fr.battalion",
        "kw.us.artillery37",
    ]
    return {
        "id": "KW04-CHIPYONG-second-night-Feb14-1800",
        "kind": "combat",
        "date": {"label": "1951-02-14 18时至24时", "precision": "period"},
        "unit_ids": unit_ids,
        "unit_scopes": {
            "kw.cn.division119": {
                "extent": "elements",
                "scope": "来源确认第119师在14日晚继续攻击；未核本阶段现员、装备、精确阵位和15日后续增援。",
                "evidence": [{"source_id": "KW4_CN", "locator": "14日晚119师全部攻击"}],
            },
            "kw.cn.division115.chipyong_elements": {
                "extent": "elements",
                "scope": "仅指来源明确投入的第115师两个团，团号未载；不代表第115师全师。",
                "evidence": [{"source_id": "KW4_CN", "locator": "14日晚115师2团投入"}],
            },
            "kw.cn.division126.chipyong_elements": {
                "extent": "elements",
                "scope": "仅指来源明确投入的第126师一个团，团号未载；不把阻援主力提前并入砥平里。",
                "evidence": [{"source_id": "KW4_CN", "locator": "14日晚126师1团投入"}],
            },
            "kw.us.infantry_regiment23": {
                "extent": "elements",
                "scope": "仅计美第23团有机部队；法国营和37炮营另列，避免战斗队重复累计。",
                "evidence": [{"source_id": "KW4_US", "locator": "23团与配属法国营防御"}],
            },
            "kw.fr.battalion": {
                "extent": "elements",
                "scope": "计入配属美第23团战斗队的法国营；不把战斗队总数重复计入美第23团。",
                "evidence": [{"source_id": "KW4_US", "locator": "配属23团战斗队"}],
            },
            "kw.us.artillery37": {
                "extent": "elements",
                "scope": "登记37野战炮兵营的支援作用；未核本阶段实际炮数、弹药和射击时序。",
                "evidence": [{"source_id": "KW4_PRESS", "locator": "战例序列与炮兵支援"}],
            },
        },
        "places": [{
            "name": "砥平里及周边防御地域",
            "position": None,
            "evidence": copy.deepcopy(evidence),
        }],
        "description": (
            "2月14日晚志愿军第119师、115师参战两个团和126师参战一个团继续攻击，"
            "美第23团、法国营与第37野战炮兵营承担砥平里防御及火力支援；"
            "本窗口截止24时，不提前生成15日骑兵第5团坦克增援。"
        ),
        "evidence": evidence,
        "limitations": (
            "仅绑定公开战史中的砥平里第二夜局部过程；未把战役总兵力、未知团号、"
            "现员装备、完整道路、航空、坦克增援或后续突围写入运行账。"
        ),
    }


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    phase = next(p for p in value["phases"] if p["id"] == "chipyong_second_night")
    phase["operations"] = [_operation()]
    value["coverage"]["notes"].append(
        "1.1.0将砥平里2月14日18—24时攻击与防御窗口绑定到来源操作；15日坦克增援、后续突围和全战役过程仍未纳入。"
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
        raise SystemExit("拒绝覆盖已有的第四次战役1.1.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
