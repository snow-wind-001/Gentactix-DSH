"""Publish the source-backed tactical detail for Iron Blockade 2.2.0.

This snapshot refines the event chain without turning narrative battle results
into executable personnel, equipment, or casualty allocations.  The source
describes several companies and battalions, but the archive only creates a
unit identity when its parent and the historical role are explicit.  Unknown
strength, equipment, and exact positions remain unknown.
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
PROFILE = "KW05-fifth"
SOURCE_VERSION = "2.1.0"
VERSION = "2.2.0"
PHASE = "iron_blockade"
OUT = ROOT / "data" / "historical_initial" / PROFILE / f"{VERSION}.json"

TACTICAL_SOURCE = {
    "title": "铁原阻击战：临危受命 力挽狂澜",
    "url": "https://www.81.cn/js_208592/jdt_208593/10197124.html",
    "publisher": "中国国防报／中国军网，2022-11-04",
    "evidence_kind": "official_history",
    "original_archive_examined": False,
    "limitations": "公开战史回顾；用于561团第3营、189师566团、563团高台山分队、564团第5连及5月28日至6月12日过程节点，不提供完整逐连名册、同日现员、装备库存或精确阵位。",
}
SOURCE_ID = "KW5_IRON_81"


def evidence(locator):
    return [{"source_id": SOURCE_ID, "locator": locator}]


def unknown_facts(scope):
    return {
        field: {"value": None, "evidence": [], "scope": scope}
        for field in ("personnel", "equipment", "position")
    }


def add_unit(value):
    units = {row["id"]: row for row in value["units"]}
    if "kw.cn.regiment566" in units:
        raise ValueError("kw.cn.regiment566 already exists")
    template = copy.deepcopy(units["kw.cn.regiment565"])
    template.update({
        "id": "kw.cn.regiment566",
        "name": "志愿军第189师第566团",
        "parent_id": "kw.cn.division189",
        "evidence": evidence("6月2日第233.2高地、种子山及五峰寺方向"),
        "facts": unknown_facts("公开战史明确该团参加6月2日至3日阻击和夜袭，但未核本阶段实到人数、分类装备或精确阵位。"),
    })
    for row in template["presence"]:
        if row["phase_id"] == PHASE:
            row["status"] = "reported_present"
            row["evidence"] = evidence("6月2日至3日第566团夜袭种子山并参加左翼阻击")
    units[template["id"]] = template
    value["units"] = list(units.values())

    division = units["kw.cn.division189"]
    division["children_coverage"] = {
        "status": "partial",
        "scope": "公开战史明确第565、566团在不同阶段出现，但未提供第189师完整团营序列、余部和同日下级到场；仅登记可核身份。",
        "evidence": evidence("第189师下属第566团在6月2日至3日承担夜袭与阻击"),
    }

    regiment561 = units["kw.cn.regiment561"]
    for row in regiment561["presence"]:
        if row["phase_id"] == PHASE:
            row["status"] = "reported_present"
            row["evidence"] = evidence("第561团第3营在涟川山口榛田里北山、新村北山及162、167.1高地阻击")


def scope(unit_ids, *, reference=()):
    refs = set(reference)
    return {
        uid: {
            "extent": "reference" if uid in refs else "elements",
            "scope": (
                "来源仅将该建制作为方向、指挥或当面对象参考，不作为本操作独立人员、装备、库存或战损实体。"
                if uid in refs else
                "来源明确提及该单位或其投入分队；未声明完整现员、装备、精确阵位或同刻到场。"
            ),
            "evidence": evidence("铁原阻击战战术节点与单位投入关系"),
        }
        for uid in unit_ids
    }


def operation(identity, kind, date, unit_ids, places, description, *, reference=()):
    refs = tuple(reference)
    return {
        "id": identity,
        "kind": kind,
        "date": {"label": date, "precision": "hour" if "时" in date else ("day" if date.count("-") == 2 else "period")},
        "unit_ids": unit_ids,
        "unit_scopes": scope(unit_ids, reference=refs),
        "places": [{"name": place, "position": None, "evidence": evidence("铁原战术节点的公开地域叙述")} for place in places],
        "description": description,
        "evidence": evidence("铁原阻击战逐日战斗过程与分队行动"),
        "limitations": "来源过程关联，不生成逐小时战损、弹药配额或必然历史胜负；缺载兵额、装备和阵位保持未知。",
    }


def measurement(identity, metric, quantity, statistic, label, population, limitations, row_id):
    return {
        "id": row_id,
        "date": {"label": label, "precision": "period"},
        "unit_ids": identity,
        "metric": metric,
        "quantity": quantity,
        "statistic": statistic,
        "population": population,
        "evidence": evidence("公开战史对该战术节点的结果概数"),
        "limitations": limitations,
    }


def build():
    value = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    value["version"] = VERSION
    value["sources"][SOURCE_ID] = copy.deepcopy(TACTICAL_SOURCE)
    add_unit(value)
    phase = next(row for row in value["phases"] if row["id"] == PHASE)
    operations = phase["operations"]

    deployment_index = next(i for i, row in enumerate(operations)
                            if row["id"] == "KW05-Iron-deployment-May30")
    operations.insert(deployment_index, operation(
        "KW05-Iron-contact-May28-30", "defense", "1951-05-28至1951-05-30",
        ["kw.cn.division187", "kw.cn.division189", "kw.cn.division194",
         "kw.un.division1cav", "kw.un.division3", "kw.un.division24", "kw.un.division25"],
        ["文岩里", "朔宁", "涟川", "铁原"],
        "5月28日起联合国军持续向涟川—铁原方向反扑；第63军在部队转移和整顿尚未完成时进入阻击地域，至5月30日完成主要阵地展开。",
        reference=("kw.cn.division187", "kw.cn.division189", "kw.cn.division194",
                   "kw.un.division1cav", "kw.un.division3", "kw.un.division24", "kw.un.division25")))

    # Keep the 6月1 event as the full-attack anchor while making the earlier
    # contact explicit.  This prevents a false gap between the order and the
    # first contact without changing its established primary date.
    assault = next(row for row in operations if row["id"] == "KW05-Iron-assault-Jun1")
    assault["description"] = (
        "6月1日敌军在试探后转入全面进攻，主要矛头指向第187师第561团第3营承担的涟川山口；"
        "第189师方向同时承受炮火、航空与装甲支援的轮番攻击。"
    )
    assault["evidence"].append({"source_id": SOURCE_ID, "locator": "6月1日全面进攻与涟川山口主攻"})

    relief_index = next(i for i, row in enumerate(operations)
                        if row["id"] == "KW05-Iron-relief-Jun3")
    operations.insert(relief_index, operation(
        "KW05-Iron-189-566-Jun2-3", "defense", "1951-06-02至1951-06-03",
        ["kw.cn.division189", "kw.cn.regiment566", "kw.un.division25"],
        ["233.2高地", "种子山", "五峰寺"],
        "6月2日第189师在233.2高地、种子山和五峰寺方向遭轮番攻击；当晚第566团组织敢死队，3日凌晨夜袭并夺回种子山等失守阵地，随后第189师因建制严重受损移交主要阵地。",
        reference=("kw.cn.division189", "kw.un.division25")))

    detail_index = next(i for i, row in enumerate(operations)
                        if row["id"] == "KW05-Iron-563-Jun4-6")
    detail = operations[detail_index]
    detail["places"] = [{"name": place, "position": None, "evidence": evidence("6月4日至6日高台山、207高地及255.1、200高地战斗")} for place in
                        ("高台山", "207高地", "255.1高地", "200高地")]
    detail["description"] = (
        "6月4日晨第188师第563团进入高台山，尚未完成通信架设即遭美骑兵第1师前锋攻击。"
        "6月5日至6日，第563团第1连第2排固守207高地，第8连固守255.1和200高地，"
        "在坦克、飞机和炮火支援下反复阻击；公开回顾记载分队伤亡、弹尽和失联过程，但不提供完整团级现员。"
    )
    detail["evidence"].append({"source_id": SOURCE_ID, "locator": "第563团高台山、207高地和第8连战斗过程"})

    last_detail = next(row for row in operations if row["id"] == "KW05-Iron-564-Jun9-10")
    last_detail["description"] = (
        "6月9日下午第188师第564团第5连两个排约70余人进入内外加小孤山，"
        "依托87号公路旁水库爆破迟滞美军装甲机动。6月10日晨爆破后继续承受航空、炮兵和坦克攻击，"
        "下午约14时最后通话后失联；该分队完成迟滞任务，不能据此反推第564团全团损失。"
    )
    last_detail["evidence"].append({"source_id": SOURCE_ID, "locator": "第564团第5连内外加小孤山水库爆破与14时通话"})

    withdraw_index = next(i for i, row in enumerate(operations)
                          if row["id"] == "KW05-Iron-withdraw-Jun12")
    operations.insert(withdraw_index, operation(
        "KW05-Iron-new-line-Jun11", "defense", "1951-06-11",
        ["kw.cn.corps63", "kw.cn.division188"], ["铁原以南"],
        "6月10日北部交通方向被突破后，志愿军在铁原以南形成新的防线；6月11日敌军进入铁原，未能继续按原速度向北推进。",
        reference=("kw.cn.corps63", "kw.cn.division188")))

    phase["measurements"].extend([
        measurement(
            ["kw.cn.regiment561", "kw.un.division1cav"], "personnel",
            {"relation": "gt", "lower": 1300, "upper": None, "unit": "persons"},
            "reported_enemy_casualties", "1951年6月1日至6月4日",
            "公开战史记载第561团第3营在榛田里北山、新村北山、162和167.1高地坚守4天3夜，毙伤当面敌1300余人；该数为敌方损失概数。",
            "敌方毙伤概数，不是第561团自身减员，不写入人员账、AFSIM初态或回合战损。",
            "KW05-Iron-M-561-enemy-casualties"),
        measurement(
            ["kw.cn.regiment564", "kw.un.division1cav"], "tanks",
            {"relation": "gt", "lower": 10, "upper": None, "unit": "vehicles"},
            "reported_equipment", "1951年6月10日",
            "公开战史记载美军10余辆坦克沿87号公路推进并受水库爆破阻滞；该数描述当面装甲群，不代表全师坦克库存或确认全部毁伤。",
            "当面装甲群规模概数，不写入敌方全师库存、固定损失或本局交战结果。",
            "KW05-Iron-M-564-tanks-water"),
    ])
    value["coverage"]["notes"].append(
        "2.2.0补入中国军网公开战史的5月28日至6月12日细化节点：561团第3营、189师第566团、563团两个要点分队和564团第5连；新增敌方毙伤及装甲群只读统计，均不转成初态或裁决数值。"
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
    path = ROOT / "data" / "historical_objective_bindings.json"
    bindings = json.loads(path.read_text(encoding="utf-8"))
    profile = bindings["profiles"][PROFILE]
    binding = copy.deepcopy(profile[SOURCE_VERSION])
    binding["initial_definition_hash"] = hi.digest(value)
    if profile.get(VERSION) not in (None, binding):
        raise SystemExit("拒绝覆盖已有不同的铁原2.2.0目标绑定")
    profile[VERSION] = binding
    path.write_text(json.dumps(bindings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"path": str(OUT), "version": VERSION,
                      "definition_hash": hi.digest(value),
                      "units": len(value["units"]),
                      "operations": len(next(p for p in value["phases"] if p["id"] == PHASE)["operations"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
