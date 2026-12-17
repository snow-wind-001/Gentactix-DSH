"""Explicit QA estimates for the sourced Iron Triangle historical phase."""
import copy

from gentactix import combined_arms, historical_initial, historical_operations

BATTLE = "抗美援朝-第五次战役-1951.04.22至1951.06.10"
VERSION = "2.2.0"
PHASE = "iron_blockade"
NOTE = "QA估计：人员、装备、库存、部署和效能非史实实到量，仅验证所选铁原历史版本的AFSIM装载与账目守恒。"


def inputs(version=VERSION):
    snapshot = historical_initial.initial(BATTLE, PHASE, version=version)["historical_initial"]
    parameters = historical_operations.configuration_template(snapshot)
    phase = next(row for row in snapshot["definition"]["phases"] if row["id"] == PHASE)
    center = copy.deepcopy(phase["geographic_scope"]["center"])
    units = {unit["id"]: unit for unit in snapshot["definition"]["units"]}
    for index, identity in enumerate(parameters["actors"]):
        unit = units[identity]
        team = unit["team"]
        artillery = "炮" in unit["name"] or "炮兵" in unit["name"]
        row = parameters["actors"][identity]
        row.update(
            personnel=3000 if team == "red" else 5000,
            position={
                "lat": center["lat"] + (-0.012 if team == "red" else 0.012) + (index % 3) * 0.002,
                "lng": center["lng"] + (index % 3) * 0.003,
            },
            type="炮兵" if artillery else "步兵",
            speed=3,
            attack_range_m=1800 if artillery else 1000,
            ground_control_radius_km=0.25,
            equipment={"armor": 0, "artillery": 6 if artillery else 0, "air_defense": 0,
                       "engineer": 10, "transport": 4},
            logistics={"food": 100, "ammo": 100},
            formation={
                "role": "artillery" if artillery else "infantry", "fatigue": 10,
                "suppression": 0, "entrenchment": 20, "dispersion_km2": 1,
                "protection": 0.2, "motorized": False, "fuel_liters": 0,
                "spares": 10, "materials": 20, "shells": 400 if artillery else 0,
                "aa_rounds": 0, "reload_remaining": 0, "intel_age_min": 10,
                "intel_confidence": 80, "signal": 90,
            },
            assumption=NOTE,
        )
    parameters.update(
        clock={"start": "1951-05-30 00:00", "time_step": "6小时", "assumption": NOTE},
        area={"center": center, "radius_km": 25, "terrain_factor": 1.6, "assumption": NOTE},
        assumptions=NOTE,
    )
    parameters["initial_command"]["assumption"] = (
        NOTE + " 本次QA开局采用铁原阶段已登记的第63军对第194师临时作战指挥关系；"
        "不按后续史料日期自动转隶。"
    )
    # Version 2.2 explicitly declares the 188th Division parent as a
    # reference while its 563rd/564th Regiments are the calculation leaves.
    # The 187th/189th parent formations likewise retain unknown remainder
    # policies when the newly sourced 561st/566th regiments are calculated.
    # The QA fixture therefore excludes unquantified parent remainders instead
    # of allowing the template's unresolved policy to pass silently.
    if parameters.get("oob_coverage"):
        for remainder in parameters["oob_coverage"]["remainders"].values():
            remainder.update(
                policy="excluded_unquantified",
                assumption=NOTE + " 本阶段仅计算已登记的下级投入，父级未投入余部保持未知。",
            )
    parameters["rules"] = {
        **copy.deepcopy(combined_arms.RULES), "era": "korea", "air_support": False,
        "motorized": False, "goal_profile": "delay", "required_survivors": 1,
        "convoy_km_per_turn": 3, "bridge_enabled": False,
    }
    parameters["support"] = {
        team: {
            "position": {"lat": center["lat"] + (0.03 if team == "red" else -0.03), "lng": center["lng"]},
            "stock": 400,
            "inventory": {"fuel_liters": 1000, "spares": 40, "materials": 50,
                          "shells": 8000, "aa_rounds": 0},
            "assumption": NOTE,
        }
        for team in ("red", "blue")
    }
    parameters["facility"] = {
        "id": "calculation-hub", "name": "计算汇总点（非史实桥梁）", **center,
        "progress": 0, "integrity": 0, "materials": 0, "capacity": 0, "used": 0,
    }
    parameters["goal"] = {
        "profile": "delay", "team": "red", "objective": center,
        "exit": {"lat": center["lat"] - 0.1, "lng": center["lng"]},
        "radius_km": 0.5, "deadline_turn": 4, "required_turns": 1,
        "required_survivors": 1, "description": "QA目标，不代表铁原历史胜负。",
        "assumption": NOTE,
    }
    return snapshot, parameters
