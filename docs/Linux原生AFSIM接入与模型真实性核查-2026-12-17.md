# Linux 原生 AFSIM 接入与模型真实性核查（2026-12-17）

- 范围：Linux 原生 AFSIM 2.9.0 接入 AFSIM 启动层、Gentactix 后端与 DSH 原生 MCP；AFSIM 交战/武器/毁伤/补给/通讯/行军地形等模型的真实性分析；不出现“不符合实情研判”的标签与规则修正；同时处理 C2 重编续接声明、3 个既有失败脚本、M3/M6/L03 与 verify_all 映射。
- 结论一句话：**原生 Linux AFSIM 已在本机后端与 DSH 全链路跑通，Wine 回退保留；但 AFSIM 中实际建立的是“平台/mover + 项目自定义 WSF Script 聚合教学方程”，没有使用 AFSIM 原生武器、传感器、通信、DEM/地形模型。当前推演是教学级聚合近似，不能当作真实武器效能、历史标定或真实通信/情报/后勤仿真。**
- 完整模型证据：[模型真实性分析报告](../.cache/qa/model-audit-20261217/REPORT.md)；原生接入证据：[native-runtime REPORT](../.cache/qa/native-runtime-20261217/REPORT.md)；在线验收证据：[live-native REPORT](../.cache/qa/live-native-20261217/REPORT.md)。

## 1. Linux 原生 AFSIM 接入

### 1.1 原生运行包与启动器

- 运行包：`vendor/afsim/local/afsim/runtime/afsim-2.9.0-linux-x86_64/`（约 380 MB），由新增 `tools/afsim/install_native_runtime.py` 从原有 `vendor/afsim/local/afsim/build/linux-2.9.0-ubuntu22/` 组装：
  - `bin/mission`（x86-64 ELF，WSF 2.9.0，`Compiler: lnx_120300_64bit_release-hwe`）、`bin/mission_plugins/`、`bin/wsf_plugins/`、`wsf_scenario_analyzer_data/`；
  - `lib/`（44 个 `.so`，含 `libwsf_oms_uci` 依赖的 `asb-RHEL7.2_gcc4.8.5.so`）；59 个 ELF 的 RPATH 已原地改为相对 `$ORIGIN/../lib`，不修改原 build/源包；
  - `demos/`、`documentation/`、`resources/` 默认以软链指向项目内授权源包 `afsim-2.9.0-kylin_v10_sp1_x86_64/`（供 `afsim_types`/`afsim_command`；`--data-mode copy` 可复制，约 4.2 GB）；`installation.json` 记录来源、哈希与改写结果。
  - 系统依赖仅需 glibc/libstdc++/libgcc/libm/libdl/libpthread/librt；最高符号要求 GLIBC_2.35、GLIBCXX_3.4.30、CXXABI_1.3.13（Ubuntu 22.04+ / Debian bookworm+）。
- `tools/afsim/launch.py`（以当前 H17 超时为基线合入双平台，未直接覆盖旧文件）：
  - Linux `auto` 优先原生；无原生包时自动回退项目内 `runtime/afsim-2.9.0-win64` + `local/afsim/compat` 的 Wine。Windows 原生行为保持。
  - 新增 `GENTACTIX_AFSIM_ENGINE=auto|native|linux|windows|wine`、`GENTACTIX_AFSIM_RUNTIME_ROOT`、`--engine`、`--runtime-root`；保留 `GENTACTIX_PROJECT_ROOT` / `GENTACTIX_AFSIM_ROOT` 兼容。
  - `status()` 返回 `available, verified, missing, errors, mode, runtime, runtime_kind, note`；原生模式检查 mission 可执行 ELF、Wine 模式保持 mission.exe/wine/prefix 检查。
  - 原生执行清除 `WINE*`，设置 `LD_LIBRARY_PATH` 到 runtime 的 `bin:lib:lib64`、`PATH` 前置 runtime/bin；`--prepare` 原生模式不创建/触碰 Wine prefix；MCP 子进程注入 `AFSIM_ROOT/BIN/DEMOS_DIR/...` 及 `GENTACTIX_PROJECT_ROOT/AFSIM_RUNTIME_ROOT/AFSIM_ENGINE`。
  - 保留 H17 超时（`GENTACTIX_AFSIM_TIMEOUT_SECONDS` / `--timeout` / `configured_timeout_seconds`）、`mission_proxy` 超时返回 124、错误参数退出 2、H17 诊断与错误分类、E17 `event_output` 默认关闭（opt-in）。
- 原生实测：真实场景 exit 0、无 stderr、`WSF Version: 2.9.0`、`Simulation complete`；`--mcp` 5 工具（`afsim_types` 657 类型、`afsim_command` 17 forms、`run_mission/analyze_run/launch_afsim_tool`），`/proc` 子进程为 runtime/bin/mission，无 Wine；首次 catalog 构建约 40 s（缓存后约 2 s）。证据见 [native-runtime 证据目录](../.cache/qa/native-runtime-20261217/)。

### 1.2 后端与 DSH 打通

- `backend/harness_engine.py`：AFSIM 启用时 MCP overlay 从代码根 `ROOT/tools/afsim/launch.py` 启动（冻结入口保留 `--afsim-mcp`），`cwd`/`GENTACTIX_PROJECT_ROOT` 指向数据根，并显式注入选定 runtime/engine；`enable_afsim_runtime` 合并 `missing+errors` 报错；保留 `toolCallTimeoutMs=130000`、工具白名单/审批/DSH 原生 MCP。
- `backend/afsim_world.py`：`run_scene` 证据新增 `engine`、`runtime_mode`、`runtime_kind` 及从原生输出解析的 `compiler`/`built`；仍校验 `WSF Version: 2.9.`、`Simulation complete`、超时/取消/日志归属/结果回执。
- `backend/main.py`：`/api/health` 的 `afsim` 透出 `mode`（Linux 原生为 `native-linux`）、`runtime_kind`、`errors`；`afsim_execution.model_boundaries` 暴露通信/传感器/地形/补给边界；`afsim_state.MODEL_BOUNDARIES` 与观察中的 `effects.communication/sensors/terrain/supply` 提供机读口径，并把 DSH 估计与 AFSIM 原生教学结果区分。
- `plugins/dsh-afsim/scenario-schema.mjs`：修复 H18 漂移，campaignScope 版本枚举加入 `campaign-oob-window-1`；43 个当前会战窗口模板结构 0 漂移；真实 `get_scenario_basis`/`update_scenario_configuration` 的窗口 globals 与 6 个 actor 分片 schema 0 错误、20 个 filled fixture 的 globals patch 均 0 错误；仍拒绝非法值/未知字段。遗留：prompt 允许“基线仅写 assumption 的 actor 最小 patch”而 schema 要求完整 actor 字段；运行时 raw schema 不做输入校验，且既有测试要求 actor.required 含 formation，本轮保留严格 schema 并记录；`clock.mode` enum 仍含后端不接受的 `calendar`（非当前生成字段）。见 [backend-native REPORT](../.cache/qa/backend-native-20261217/REPORT.md)。
- 在线实测：
  - **DSH 原生 MCP → 原生 AFSIM**：`campus_shuttle` 原生最终 R03（11:39:22–11:42:03）：normal 2.507 s、pause 1.101 s、stop(stopped)、crash(rc247)、fresh_start 2.494 s 全通过；长暂停 122.2 s / 整次 124.709 s；6 作业×2 冷重查 12 dispatch 一致；7 作业默认均无 events.evt。`/proc` cmdline/exe 为选中 `runtime/afsim-2.9.0-linux-x86_64/bin/mission`，无 `wine/mission.exe`。Wine 回退（`--engine wine`）生命周期、长暂停 127.433 s、冷重查均通过（cmdline `mission.exe`、exe=compat wine64）。
  - **真实后端在线**：隔离目录/端口 `19480` 启动 uvicorn（wargame Python），`/api/health` 返回 `mode=native-linux`、`available=true`、`runtime_kind=linux`、`model_boundaries`；会话 `0633631fc339`（`CA-AJ18-v1`，`execution_backend=afsim`）初始化 2.247 s，人工命令推进 3 回合（1.254/1.090/1.135 s，`model_skipped=true`），每回合 evidence `engine/runtime_mode/runtime_kind=native-linux`、`compiler=lnx_120300_64bit_release-hwe`、transport=`dsh-native-mcp`。覆盖回合1交战/航空/防空/补给（与 s1 基线逐项一致：六单位减员 64/4/18/11/65/18、空袭 2 架/0 损/11 人+2 装备、AA 余量 0.258511、被动 +24/+16 与扣油 5 L、延迟 207/208 s、事件 215.928 s）、回合2 机动 0.899 km 至桥 366 m + fortify 10→30 + red/blue resupply + 第二次航空、回合3 build_bridge 进度 0→49、设施材料 40→36、单位材料 16→12；3 回合人员/装备守恒全通过；`/proc` 捕获 4 个原生 mission 子进程、无 Wine 子进程、无残留；**201 项检查通过**、源文件 pin 不变。证据：[backend/result.json](../.cache/qa/live-native-20261217/backend/result.json)。
  - **真实模型在线**：既有只读 LLM 配置（`qwen3.8-flash-next-iq3_s`，HTTP 200）在隔离 DSH home 下完成两类真实模型验证：`campus_readback` 模型读回 6 个采样与记录一致；真实后端 `/next` 由模型规划（非人工跳过）生成 6 条单位命令、DSH 域工具返回模型、原生 AFSIM 执行并捕获 native mission，**28 项检查通过**（[backend-model/result.json](../.cache/qa/live-native-20261217/backend-model/result.json)）；未泄露密钥、未写用户会话。
  - **H19/H17**：原生默认不生成 events.evt、job 保留 result.json；`GENTACTIX_AFSIM_EVENT_LOG=1` 显式开启后生成 168 B/2 行非空 events.evt；长暂停 R03 已复验（H19 7 checks、H17 122 s 暂停）。证据：[live-native REPORT](../.cache/qa/live-native-20261217/REPORT.md)。

### 1.3 系统与部署边界

- 本机源码/后端/DSH 已默认原生；`python tools/afsim/launch.py --status` 返回 `native-linux`；`--engine wine` 可显式回退。
- **本机桌面安装版已重建并替换**：2026-12-17 用当前源码重新打包 3.7.6-beta.1 AppImage/deb/tar.gz，安装 `~/.local/share/GenTactix-DSH/GenTactix-DSH.AppImage`，桌面启动/health 实测 `afsim.mode=native-linux`（旧 3.7.5 包已备份）；打包环境已由 SDK rc2 补齐到 rc5。详见[桌面安装版原生 AFSIM 更新](桌面安装版原生AFSIM更新-2026-12-17.md)。
- 已发布 Docker 镜像与 `release/` 旧发布资产**尚未**按原生运行包同步重建；公开镜像仍为 Wine 方案（README 已注明）。原生镜像需要额外打包 `lib/`、MCP 数据目录（demos/documentation/resources）并确认体积与授权边界，列为后续打包任务。
- 源包 `demos/documentation/resources` 为 4.2 GB；当前运行包用软链指向项目内授权源包。分发/跨机部署须使用 `--data-mode copy` 或按需裁剪数据，不能把绝对软链当作可分发包。

## 2. 模型真实性分析（核心回答）

详见 [模型真实性分析报告](../.cache/qa/model-audit-20261217/REPORT.md)（497 行，含代码行号、公式、11 个原生探针与独立复算）。

### 2.1 当前“AFSIM 中”到底建立了什么

- 生成的全部 WSF 脚本只使用 `WSF_PLATFORM`、`WSF_GROUND_MOVER`、`WSF_SURFACE_MOVER`、`WSF_AIR_MOVER`、`route`、`execute at_time/at_interval_of`、`script`、`AuxData` 等内核/运动能力。全树 0 处 `WSF_WEAPON`、`WSF_RADAR_SENSOR`、`WSF_ESM/OPTICAL_SENSOR`、`WSF_COMM*`、`WSF_DEM/TERRAIN/WEATHER` 等原生模型。
- 交战、武器效能、毁伤、补给、油弹、压制、情报时效、工事、渡运、航空、指挥/目标标记全部是**项目自定义 WSF Script 聚合方程**（`backend/afsim_combined.py`、`afsim_air.py`、`afsim_supply_schedule.py`、`afsim_continuous_motion.py`、`afsim_campaign.py`、`afsim_crossing.py`、`afsim_ferries.py` 等编译），在 AFSIM 脚本回调中执行；Python 宿主只校验输入、回执、守恒与落盘，不重算候选回合。
- 独立复算与原生逐位吻合：s7 单直射原生蓝方 64 人（16 阵亡/48 负伤）、14 周期、`active_fire_s=1584`、小武器尝试 26508，与 `fire_process.FORMULAS` 独立计算 64.73→64、26508 一致；s8 单炮击 33 人（8/25）、7 周期、160 发，独立计算 33.4619→33。

### 2.2 逐域建模情况

| 域 | 当前实现 | 真实度/主要边界 |
| --- | --- | --- |
| 交战 | 直射/间瞄/压制/航空打击/防空/工事防护/目标选择/射程射界/延迟/火力周期；WSF Script 聚合方程 | 教学级。聚合先验：接敌射手 0.15、6 发/分、命中 0.01、120 s 周期、阵亡比例 0.25、压制与防护系数、AA 0.015；无逐兵器、弹道、CEP、雷达、真实射表；`fire_sector` 可选默认无。 |
| 武器 | 仅 5 类装备计数（armor/artillery/air_defense/engineer/transport）+ 航空架次/油弹工作单位；炮弹/防空弹“发”计数 | 无具体枪炮/导弹/飞机型号；通用弹药/粮为 0–100 工作单位；装填为周期/`reload_remaining_s`；无挂载、弹种、穿甲、引信、真实射表。 |
| 毁伤 | 人员分类（阵亡/负伤/失踪/被俘/未分类/非战斗）与分类装备账守恒；阵亡比例固定 0.25；装备 `floor(hit/2)` 毁、维修每轮≤2 件；工事防护静态系数/可选完整性降损 | 聚合先验，非历史标定；失踪不生成、被俘仅会战受降；无伤员归队/替换/真实战损标定；无独立工事修复物理。 |
| 补给 | 分类粮弹、人员口粮/缺粮债/非战斗失能、仓库、运输载重、定时配送、微升燃油、渡运/舟艇、桥梁材料、被动/主动补给 | 已建但为聚合抽象：默认连通即被动到货 2 份（整建制 24 炮弹/16 防空弹）并扣车队油；运输=卡车×0.15 t×路程因子；吨位/吞吐/车队/道路为工作当量而非实测；M6 修复见 §2.5。 |
| 通讯/C2 | **无独立通信模型**。主树只有 `signal`→命令延迟 `round(60+(100-signal)*6+到仓库距离*12)`、`restore_comms +25`、减员/50 降信号、`network`（rail ±40/+25）、`organization`；`force_organization`/`force_task_execution`/`campaign_plan` 为宿主编排与目标评分 | 无电台/通信距离/中继/干扰/丢包/带宽/指挥链时延；主树无 `communication_recovery`/`command_reception`/`timed_comms`（E48/E49 属未合入分支）；`network/信号`是评分标量，不能当真实通信。 |
| 行军/地形 | WSF mover 直线 route 与渡运/渡河服务；`local-terrain-1` 有限线段障碍（宿主直接拒绝穿越，无绕障）与起终点均在宽度/2 内的直线道路速度因子；连续机动、疲劳、燃油、舟艇、桥梁 | 无 DEM/高程/坡度/天气/路网/拥堵；航路为直线/登记路径；情报全知，只有 intel_age/confidence 标量；连续机动为实验门控（`GENTACTIX_NATIVE_CONTINUOUS_PREVIEW=1`，拒绝渡运/航空/海军）。 |
| 情报/传感 | 无雷达/目视/声学/FOW；全局全知；`intel_age_min`/`intel_confidence` 标量衰减与 `recon` 重置；航空全知目标 | 不能将观察结果当真实探测/侦察；`recon` 重置需成功回执且不早于命令延迟，但不建立探测概率/覆盖。 |

### 2.3 最影响“不符合实情研判”的风险

1. **把聚合先验当历史效能**：接敌比例、射速、命中概率、阵亡比例、装备易损与防空系数、周期时长均为显式教学先验，未逐兵器、逐战役标定；推演伤亡/战果不能作为历史实证结论。
2. **时间覆盖不一致（s7，待决策）**：每 120 s 周期按完整周期累计伤害，即使末周期距回合结束仅约 24 s；`active_fire_s` 却只记 1584 s，改回合长度可能改变末周期是否计入；`fire_process` 已文档化“末发起始可跨轮、active_fire_s 截于轮末”，单边修复会与 DSH 周期上界冲突，需跨模块版本化决策。
3. **全知 + 无传感器/通信/真实道路**：目标由指挥者/模型指定精确敌方单位名；补给“未切断”是仓库—单位几何控制区检查，不代表真实通信/道路/运输队；“恢复联络”只减少后续命令延迟，不影响补给连通或情报获取。
4. **被动补给与燃油口径**：非定时模式下连通单位每轮自动获 2 份被动粮弹并扣车队油；界面“吨/升/发”多为模型数量/工作当量，非实测吨位/实弹；s7 静止单位油 2000→1995 L。
5. **航空/防空固定系数**：合成 8 架、每批 2 架、防空系数 0.015；s1 两架出动 0 损失、11 人减员；无雷达/空战/机场/气象/DEM/跨回合在途。
6. **规则缺陷**：M3 工程进度/完整度双计、M6 零运输车到货/物理燃油冲突、L03 96 次边界，以及 s2（道路+定时补给被宿主误拒）、s4（1 分钟渡运被陆上预算误拒）；本轮已修（§2.5）。

### 2.4 标签与“不出现不符合实情研判”的处置

- 已有：`analysis_prompt`/`planning_prompt`、`AFSimPanel.vue`、`CombinedArmsPanel.vue`、`combat_reference`、`air_operations.assumptions`、`terrain_model`、`evidence.scope` 多处标注“教学/未标定/全知”；`effects.weapons/visibility/terrain_occlusion` 等字段。
- 本轮加强：
  - 更新 `gentactix/battlefield.py` 的 `CAPABILITY_NOTE`：明确 AFSIM 后台是版本化教学方程，不是原生武器/传感器/通信/地形模型；列明聚合先验、全知视图、几何补给、无 DEM/弹道/通信；区分 DSH 估计与 AFSIM 教学结果；修正旧文案“仅 mission 固定局部教学/无工事毁伤”的过时表述。
  - 新增机读 `MODEL_BOUNDARIES`（communication/sensors/terrain/supply）并暴露于 `/api/health` 和观察 `effects`，供 DSH 与审查直接引用。
  - 区分 DSH 估计与 AFSIM 原生教学模型的 `effects` 标签（见 §3）。
- 仍需注意：`effects`/`ledger` 的实现细节标签、UI “吨/联络状态/情报置信”就近说明、以及 `docs/AFSIM功能审计与改进-2026-10-27.md`/`docs/AFSIM团级装备与航空建模.md` 的旧时间点表述；阅读时以本文与模型报告为准。

### 2.5 本轮修复的模型规则缺陷

- **M3 工程进度重复计量**：`gentactix/crossings.py` 改为 progress 正增量 + integrity 正增量共享同一预算（`max(0,Δp)+max(0,Δi)≤limit`），新增 `construction_allocation` 参考分配（progress 优先、剩余给 integrity）；`backend/afsim_combined.py` 原生镜像按同一共享预算/材料扣减实现；host 允许任意不超预算的分配，native 与 host 结果一致。原“10 工兵/1 h/4 材料同时 progress 0→50、integrity 50→100”反例现被拒。
- **M6-1 非分类/非 split 运输能力**：`gentactix/resource_accounts.py` 将运输载重校验提升到所有非定时补给路径，复用 `crossings.transport_capacity`（含渡河/路线），并与原生统一；零运输车 `CA-AJ18-v1` 的 DSH `delivery=2` 现被拒，原生为 0。
- **M6-2 物理 scheduled v2 燃油**：新增 `_physical_fuel`，按 `motion_state`/`timed_fuel` 微升时间账核验，不再用旧整数升下限误拒合法物理回执。
- **L03 96 次边界**：`gentactix/supply_schedule.py` 定义期按最坏累计时钟相位 `ceil(seconds/period)≤96` 校验；96×period 合法，96.5 分钟/59 s 等最坏 97 次在定义期拒绝；运行期保留 fail-closed。
- **s2 道路+定时补给误拒**：`supply_schedule._event_position` 使用目的地相关机动预算/路径口径，合法原生回执不再被“越野速度”误拒（原生+宿主实测通过）。
- **s4 1 分钟渡运误拒**：`backend/afsim_combined.py` 非 movement 路径的渡运/渡河里程与陆上 `move_km` 预算分离，1 分钟渡运不再出 `GTXERROR|combined_move_budget`，5 分钟原行为保持。
- **s7 全额周期伤害**：未在本轮单边修改（需与 `fire_process` 契约、DSH 周期上界及版本化一起设计）；已在模型报告与本文登记为待决策 P1/P2。
- 其他：`convoy_km_per_turn`/`build_gain/build_materials` 作为显式共存/旧规则保留，运输容量与路线已统一由 `crossings.transport_capacity` 提供；**残余**：不含 `crossing_model` 的 legacy 桥施工仍走 `progress+50/integrity+25` 且 host 无预算校验（为旧局兼容未改，建议后续版本化）；MF2 连续机动整局仍门控。回归见 [model-fixes REPORT](../.cache/qa/model-fixes-20261217/REPORT.md)。

## 3. 本轮其他修复

- **C2 重编续接（方案确认）**：本轮明确**不支持**运行时重编的跨阶段完整继承，保持 fail-closed；在 `GET /api/sessions/{sid}/phase-continuation` 返回 `continuation: {supported, regroup_present, regroup_transaction_count, reason, future_contract}`，前端加载候选即显示限制并禁用“检查继承账/继承并打开下一阶段”，preview/continue 在读草稿前 422 且无副作用；`verify_phase_continuation_declaration.py` 6 tests、Chrome 15 checks、既有回归与 typecheck/build 通过。后续完整继承所需身份映射/完整状态/命令与绑定/同 tick 与窗口时钟合同见 [C2 决策文档](C2-重编续接决策-2026-12-17.md)。
- **3 个失败脚本**：
  - `verify_scenario_resume`：`backend/scenario_builder.py` 失败收尾 `persist(allow_cancelled=True)` 保存 interrupted 检查点，取消守卫 `HTTPException` 经 `_assembly_failure` 转 409 dict（含 assembly_id/progress），不半提交；18 tests PASS，`test_draft_lifecycle` 9 tests PASS。
  - `verify_history_figure_projection_audit`：helper 改为 L06 单文书页全量语义；6 tests PASS，`verify_history_commentary` 201 tests PASS。
  - `verify_afsim_script_layout`：默认无 `event_output`/新四哈希；`GENTACTIX_AFSIM_EVENT_LOG=1` 旧 gold 保持；11 tests PASS。
- **verify_all 映射**：`STREAMLIT_CHECKS` 加入 `verify_streamlit_width`、`verify_battlefield`、`verify_adjudicator`（共 11 项）；dry-run 确认 `.venv` 仅分配这 11 项、其余 313 条走 wargame；`.cache/qa/results.json` SHA 保持未覆盖。未原样全量运行 `verify_all.py`。
- **H18 schema**：`campaign-oob-window-1` 加入 enum；真实窗口 globals/actor 分片验证；保留非法值拦截。
- **O6/O7 新回执登记**：`docs/qa-monitor/evidence.json` 与 `WORKLIST.md` 登记 O6 新回执（17 tests/540.93 s）及 O7 新回执（455.97 s），运行 `tools/qa/defect_monitor.py` 生成报告验证 O6/O7 仍为 ✅、无新增失败线索。
- **文档**：`README.md`/`README.en.md`/`plugins/dsh-afsim/README.md`/`vendor/afsim/README.md` 更新原生优先、Wine 回退、数据目录与 Docker 原生镜像待重建说明；`CAPABILITY_NOTE`、`MODEL_BOUNDARIES` 更新。

## 4. 验证与证据

| 项目 | 结果 | 证据 |
| --- | --- | --- |
| 原生 runtime/launcher/MCP | 真实场景 exit 0，WSF 2.9.0/Compiler lnx；MCP 5 工具；`verify_afsim_components` 11/11、`verify_afsim_runtime_platforms` 24/24、timeout 6/6、execution_errors 7/7、job_logging 10/10、H17 回归等 151 项通过 | [native-runtime REPORT](../.cache/qa/native-runtime-20261217/REPORT.md) |
| 后端/DSH | 真实 uvicorn+DSH 原生 MCP+原生 AFSIM 3 回合 201 项检查通过（战后/装备守恒、build_bridge、resupply、航空、job 保留、/proc 原生、无 Wine）；真实模型规划 28 项检查通过；health native-linux + boundaries；后端回归 184 tests OK；H18/assembly/audit 103 tests OK | [live-native/backend/result.json](../.cache/qa/live-native-20261217/backend/result.json)、[backend-model/result.json](../.cache/qa/live-native-20261217/backend-model/result.json)、[backend-native REPORT](../.cache/qa/backend-native-20261217/REPORT.md) |
| 在线 R03/H17/H19 | 原生 R03 长暂停 124.709 s（含 122.2 s 暂停）、生命周期/冷重查/模型读回通过；Wine 回退 R03 长暂停 127.433 s、生命周期通过；原生 job 无 events.evt、保留 result.json；H19 7 checks PASS | [live-native REPORT](../.cache/qa/live-native-20261217/REPORT.md)、`logs/` |
| 模型真实性 | 497 行报告 + 11 原生探针 + 独立复算；无原生武器/传感器/通信/地形；s7/s8 逐位吻合；风险与优先级；在线 9 场景 99 项原生实测通过（含 s7/s8/s1/s2b/s2 road/s3/s4b/s4 1min/terrain） | [model-audit REPORT](../.cache/qa/model-audit-20261217/REPORT.md)、[model-truth/result.json](../.cache/qa/live-native-20261217/model-truth/result.json) |
| 模型规则修复 | M3/M6-1/M6-2/L03 + s2/s4 修复；`verify_model_rule_fixes.py` 20/20；73 个独立 verify 文件 902 项 unittest 全部 OK；原生 staging 4 场景（M3/s2/s4/M6 零运输）通过 | [model-fixes REPORT](../.cache/qa/model-fixes-20261217/REPORT.md) |
| 3 个失败脚本 + verify_all | 18/6/11 tests PASS；related 33/16/7/14/14/22/12/6/7 等通过；verify_all 映射 dry-run 通过 | [test-fixes REPORT](../.cache/qa/test-fixes-20261217/REPORT.md) |
| C2 声明与回归 | 新增 6 tests、Chrome 15 checks、phase/formation/audit 回归与 typecheck/build 通过 | [C2 证据 README](../.cache/qa/c2-declaration-20261217/README.md) |
| QA 监控 | O6/O7 新回执登记后仍 ✅、人工复核记录变更无、无新增失败线索 | [monitor 报告](qa-monitor/20261217-113000-109536.md) |
| 桌面安装版 | 3.7.6-beta.1（2026-12-17 12:32 重建，含原生 AFSIM + 标题栏白边修复）替换原 3.7.5；安装后经 `launch.sh` 启动，`/api/health` 返回 `native-linux`、`runtime_kind=linux`、`build.revision_status=current`；旧包已备份 | [桌面安装版更新](桌面安装版原生AFSIM更新-2026-12-17.md)、[标题栏修复](桌面标题栏与顶部白边修复-2026-12-17.md) |
| Lead 最终回归 | 环境隔离下运行 28 个 AFSIM/后端/模型/阶段/场景/提示脚本 + `measure_turn_degradation`：wargame 下 27/28 个 verify 通过；`verify_engine` 因 wargame 无 Streamlit 归入 `STREAMLIT_CHECKS`，在 `.venv` 下 10 tests OK；`measure_turn_degradation` 6 通过/0 失败；无产品失败 | [run_final.out](../.cache/qa/lead-integration-20261217/run_final.out)、[verify_engine-venv.log](../.cache/qa/lead-integration-20261217/final-logs/verify_engine-venv.log) |

## 5. 未解决、限制与后续路线

1. **模型真实性（最大限制）**：当前是教学级聚合/近似，不是商业级或历史标定模型。若要求“符合真实情况”的会战结论，需按数据类型逐项补：真实编制/装备表、武器射表/弹道/引信/装甲、传感器与 FOW、通信网络/干扰/指挥链、DEM/道路网/天气、历史战损标定，并做区间敏感性与回放对照；本轮只做了真实性盘点与局部正确性修复，不能声称完成历史校准。
2. **s7 时间语义**：末周期完整伤害与 `active_fire_s` 不一致，需要 `fire_process`/`afsim_combined`/DSH 周期上界协同版本化；当前未改。
3. **其他标签/文档/规则**：UI “吨/升/联络状态/情报置信”就近说明、10-27/团级建模文档过时表述、legacy 无 `crossing_model` 桥施工预算、actor partial patch schema 描述差异、`clock.mode=calendar` 枚举；本轮已加 `MODEL_BOUNDARIES` 与 `CAPABILITY_NOTE` 并修 DSH 估计标签，其余建议后续统一。
4. **C2**：完整运行时重编继承未实现；本轮明确声明+拒绝+UI 禁用；需要新合同与完整验收（见 C2 文档）。
5. **打包**：本机桌面安装版已重建并验证；Docker 与 `release/` 公开资产尚未按原生运行包同步重建（当前公开镜像仍 Wine；原生镜像需打包 `lib/` + MCP 数据目录并确认体积/授权）。
6. **验收范围**：未重跑全量 321 脚本 `verify_all.py`（仅相关回归与 3 失败修复）；45 场/270 格/48 小时/Kylin/Windows 实机/商业整体验收仍不具备条件；本轮只声明原生接入、在线链路、模型盘点与局部规则修复的证据。

## 6. 关键文件

- 原生：`tools/afsim/launch.py`、`tools/afsim/mission_proxy.py`、`tools/afsim/install_native_runtime.py`、`tools/afsim/README.md`、`vendor/afsim/local/afsim/runtime/afsim-2.9.0-linux-x86_64/`、`verify_afsim_runtime_platforms.py`、`verify_afsim_components.py`。
- 后端/DSH：`backend/harness_engine.py`、`backend/afsim_world.py`、`backend/main.py`、`backend/afsim_state.py`、`plugins/dsh-afsim/scenario-schema.mjs`。
- 模型：`backend/afsim_combined.py`、`backend/afsim_air.py`、`gentactix/combat_effects.py`、`gentactix/fire_process.py`、`gentactix/crossings.py`、`gentactix/resource_accounts.py`、`gentactix/supply_schedule.py`、`gentactix/battlefield.py`。
- C2/测试：`gentactix/phase_continuity.py`、`backend/phase_routes.py`、`frontend/src/components/PhaseContinuation.vue`、`backend/scenario_builder.py`、`verify_all.py`。
