"""Add a sourced Iron Triangle blocking phase to the Fifth Campaign archive."""
import argparse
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
SOURCE_VERSION = "1.0.0"
VERSION = "1.1.0"
PHASE = "iron_blockade"


def evidence(source, locator):
    return [{"source_id": source, "locator": locator}]


def build():
    definition = copy.deepcopy(hi.definition(BATTLE, SOURCE_VERSION))
    definition["version"] = VERSION
    definition["sources"]["KW5_IRON_CN"] = {
        "title": "铁原阻击战：临危受命 力挽狂澜",
        "url": "https://cpc.people.com.cn/n1/2022/1106/c443712-32559739.html",
        "publisher": "中国国防报／中国共产党新闻网，2022-11-06",
        "evidence_kind": "official_history",
        "original_archive_examined": False,
        "limitations": "公开战史回顾；用于时间节点、军师部署和接替关系，不提供逐单位同日兵额、装备库存或精确阵位。",
    }
    definition["sources"]["KW5_IRON_MOD"] = {
        "title": "抗美援朝铁原阻击战：志愿军第63军一战铸就“英雄铁军”",
        "url": "https://www.mod.gov.cn/gfbw/gfjy_index/15989018.html",
        "publisher": "中华人民共和国国防部／解放军报，2021-10-31",
        "evidence_kind": "official_history",
        "original_archive_examined": False,
        "limitations": "公开战史回顾；用于5月28日17时命令、作战地域、进攻阶段和6月12日任务完成，不把叙述换算成伤亡配额。",
    }
    units = {unit["id"]: unit for unit in definition["units"]}
    template = units["kw.cn.corps63"]
    extra = [
        ("kw.cn.division188", "志愿军第188师", "formation", "师", "kw.cn.corps63", "KW5_IRON_CN", "第188师预备队与后续接替"),
        ("kw.cn.division194", "志愿军第65军第194师（配属）", "formation", "师", None, "KW5_IRON_CN", "第194师配属玉女峰、内洞、朔宁、下浦"),
        ("kw.cn.regiment563", "志愿军第188师第563团", "formation", "团", "kw.cn.division188", "KW5_IRON_CN", "6月4日高台山及后续阻击"),
        ("kw.cn.regiment564", "志愿军第188师第564团", "formation", "团", "kw.cn.division188", "KW5_IRON_MOD", "6月9—10日内外加小孤山阻击"),
        ("kw.un.division1cav", "联合国军美骑兵第1师（对象参考）", "formation", "师", None, "KW5_IRON_MOD", "6月4日后进攻方向对象"),
        ("kw.un.division3", "联合国军美第3师（对象参考）", "formation", "师", None, "KW5_IRON_CN", "铁原方向四师进攻对象"),
        ("kw.un.division24", "联合国军美第24师（对象参考）", "formation", "师", None, "KW5_IRON_CN", "铁原方向四师进攻对象"),
        ("kw.un.division25", "联合国军美第25师（对象参考）", "formation", "师", None, "KW5_IRON_CN", "6月3日加入攻击对象"),
    ]
    for identity, name, role, echelon, parent, source, locator in extra:
        if identity in units:
            raise ValueError("identity already exists: " + identity)
        ref = evidence(source, locator)
        units[identity] = {
            "id": identity, "name": name, "team": "red" if identity.startswith("kw.cn") else "blue",
            "role": role, "echelon": echelon, "parent_id": parent, "evidence": ref,
            "facts": {
                field: {"value": None, "evidence": [], "scope": "铁原阶段未核逐单位同日人数、分类装备和精确阵位；保持未知。"}
                for field in ("personnel", "equipment", "position")
            },
            "presence": [
                {"phase_id": "campaign_reference", "status": "campaign_participant", "evidence": copy.deepcopy(ref)},
                {"phase_id": "gloster_final_morning", "status": "outside_scope", "evidence": copy.deepcopy(ref)},
            ],
        }
    definition["units"] = list(units.values())
    ref_cn = evidence("KW5_IRON_CN", "铁原阻击战：临危受命、三师配置、189师交接和6月12日转向休整")
    ref_mod = evidence("KW5_IRON_MOD", "5月28日17时命令、25公里正面、6月1日进攻及12日任务完成")
    iron = {
        "id": PHASE,
        "label": "铁原阻击战：第63军阻击阶段",
        "date": {"label": "1951年5月28日至6月12日", "precision": "range", "evidence": copy.deepcopy(ref_cn)},
        "scope": "第五次战役后期涟川—铁原阻击工作范围；不含雪马里4月25日局部，也不把第60军第180师春川以北损失移入本阶段。",
        "evidence": copy.deepcopy(ref_cn),
        "execution_window": {
            "start": "1951-05-28T17:00:00", "end": "1951-06-13T00:00:00", "kind": "model_scope_limit",
            "note": "5月28日17时为命令锚点，6月12日19时30分为转向休整节点；零时和截止边界是离散化模型边界，不代表所有单位同刻到场或撤出。",
            "evidence": copy.deepcopy(ref_mod),
        },
        "geographic_scope": {
            "center": {"lat": 38.14788, "lng": 127.3042}, "radius_km": 25, "kind": "model_scope_limit",
            "note": "铁原现代地名参考中心和25公里工作半径，不是1951年阵地或工事边界；铁原气象站坐标仅作现代地名定位。",
            "evidence": [{"source_id": "KW5_IRON_CN", "locator": "涟川—铁原之间正面约25公里、纵深约20公里"}],
        },
        "operations": [],
    }
    def op(identity, kind, date, units_list, places, description, refs, reference_ids=()):
        scopes = {}
        for uid in units_list:
            scopes[uid] = {
                "extent": "reference" if uid in reference_ids else "elements",
                "scope": "来源记录指挥或当面对象关系；不作为独立步兵实体、整建制人数、装备或库存计算。"
                if uid in reference_ids else
                "来源明确提及该单位或其投入部；未声明完整现员、装备、精确阵位或同刻到场。",
                "evidence": copy.deepcopy(refs),
            }
        return {
            "id": identity, "kind": kind,
            "date": {"label": date, "precision": "hour" if "时" in date else "period"},
            "unit_ids": units_list, "unit_scopes": scopes,
            "places": [{"name": p, "position": None, "evidence": copy.deepcopy(refs)} for p in places],
            "description": description, "evidence": copy.deepcopy(refs),
            "limitations": "来源过程关联，不生成逐小时战损、弹药配额或必然历史胜负。未知兵额、装备、阵位和伤亡保持未知。",
        }
    iron["operations"] = [
        op("KW05-Iron-order-May28-17", "command", "1951-05-28 17时",
           ["kw.cn.corps63", "kw.cn.division194"], ["涟川", "铁原"],
           "志愿军司令部命令第63军并指挥第65军第194师在涟川—铁原之间组织阻击，掩护主力、伤员和物资转移。",
           ref_mod, ("kw.cn.corps63",)),
        op("KW05-Iron-deployment-May30", "defense", "1951-05-30",
           ["kw.cn.division187", "kw.cn.division189", "kw.cn.division188", "kw.cn.division194"],
           ["玉女峰", "内洞", "朔宁", "下浦"],
           "第187师右翼、第189师左翼、第188师预备队和第194师配属防御进入阵地；不表示各下级满编到场。", ref_cn),
        op("KW05-Iron-assault-Jun1", "defense", "1951-06-01",
           ["kw.cn.division187", "kw.cn.division189", "kw.un.division1cav", "kw.un.division3", "kw.un.division24", "kw.un.division25"],
           ["涟川山口", "铁原交通线"],
           "联合国军试探后转入全面进攻，主要矛头指向第187师防守的涟川山口及交通线。", ref_mod,
           ("kw.un.division1cav", "kw.un.division3", "kw.un.division24", "kw.un.division25")),
        op("KW05-Iron-relief-Jun3", "relief", "1951-06-03",
           ["kw.cn.division189", "kw.cn.division188", "kw.cn.regiment563"], ["铁原西侧", "高台山"],
           "第189师战斗减员严重，阵地逐步移交第188师；第563团准备接替并继续迟滞。", ref_cn),
        op("KW05-Iron-563-Jun4-6", "defense", "1951-06-04至06-06",
           ["kw.cn.regiment563", "kw.cn.division188", "kw.un.division1cav"], ["高台山", "207高地"],
           "第563团及其分队在高台山、207高地等要点抗击装甲与炮火支援的进攻；公开资料不提供逐连完整编制。", ref_mod,
           ("kw.un.division1cav",)),
        op("KW05-Iron-564-Jun9-10", "defense", "1951-06-09至06-10",
           ["kw.cn.regiment564", "kw.cn.division188", "kw.un.division1cav"], ["内外加小孤山", "87号公路"],
           "第564团第5连两个排以水库爆破迟滞沿公路推进的装甲部队，随后在失联和弹药耗尽条件下完成阻击。", ref_mod,
           ("kw.un.division1cav",)),
        op("KW05-Iron-withdraw-Jun12", "withdrawal", "1951-06-12 19时30分",
           ["kw.cn.corps63", "kw.cn.division188", "kw.cn.division189"], ["铁原以南", "伊川"],
           "第63军奉兵团命令转向伊川休整；阻击任务完成，不等同于铁原城区继续由志愿军控制。", ref_cn, ("kw.cn.corps63",)),
    ]
    for unit in definition["units"]:
        existing = {row["phase_id"] for row in unit.get("presence", [])}
        if PHASE not in existing:
            involved = any(unit["id"] in operation["unit_ids"] for operation in iron["operations"])
            unit["presence"].append({"phase_id": PHASE, "status": "reported_present" if involved else "outside_scope", "evidence": copy.deepcopy(ref_cn)})
    definition["phases"].append(iron)
    definition["coverage"]["notes"].append("1.1.0新增铁原阻击战独立阶段：保留5月28日命令、63军三师配置、194师配属、189师交接、563/564团要点和6月12日转休整；不把雪马里、180师或公开总损失强行合并。")
    hi.validate_definition(definition)
    return definition


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = ROOT / "data/historical_initial" / PROFILE / f"{VERSION}.json"
    serialized = json.dumps(build(), ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if not path.is_file() or path.read_text(encoding="utf-8") != serialized:
            raise SystemExit(f"Out of date: {path.relative_to(ROOT)}")
    else:
        if path.exists():
            raise SystemExit(f"已发布初态不可覆盖，须另建版本：{path.relative_to(ROOT)}")
        path.write_text(serialized, encoding="utf-8")
    print(f"PASS Iron blockade {('checked' if args.check else 'published')}; distinct from Wanjialing and 180th Division")


if __name__ == "__main__":
    main()
