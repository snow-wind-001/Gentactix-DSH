# 本地复现与功能验收

## 2026-12-17 追加复核与半小时跟踪

[缺陷工作列表](docs/qa-monitor/WORKLIST.md) · [最新增量报告](docs/qa-monitor/latest.md) · [优先提示](docs/qa-monitor/ALERTS.md) · [监测方式与范围](docs/qa-monitor/README.md)

登记 72 项，保留 C1–C2、H1–H22、M1–M12、Low、原始离线问题和新增回归项。已核验范围见各行的原始回执。通用会话测试、固定史料、公开文书及配置检查不抵销实际推演验收缺口。发布边界脚本通过，产品依然仅限内部教学。统一回执未覆盖当前全部验证脚本。

### 2026-12-17 本地 DSH、Qwen 与 AFSIM 无对抗运行复核

- [实测报告](docs/qa-monitor/campus-shuttle-20261217.md) · [终态复查](.cache/qa/monitor-20261217-shuttle/readback/result.json) · [实机运行](.cache/qa/monitor-20261217-shuttle/lifecycle/result.json)
- O2 目录同步和 O4 完整脚本通过。C1、H1、H11 的通过范围见工作列表。H7 还需要模型异常响应重试证据，C2 仅验证保护性拒绝。
- R03 取得原生进程级证据。应用的多点入口、暂停控件、断点续跑和恢复后的执行次数仍需单独验收。

### 2026-12-17 草稿取消和写入先后顺序

- N17 覆盖取消已确认仍覆盖文件、双击重复发送、迟到成功结果触发自动启动。临时目录模拟文件同步与替换。Chrome、Firefox 和 Linux WebKit 各连续取消两次，不同请求有不同编号，每次双击只发送一次取消。
- L10 中 7 个接口的操作编号、读取期资料取消、取消后返回 409 已测。原生超时、其他会话接口和实际推演仍待验。
- [报告与截图](.cache/qa/monitor-20261217-cancel/report-zh.md) · [说明书 U15](docs/user-guide-zh.md#u15-取消草稿操作) · [复测步骤](tools/qa/README.md#draft-cancellation)

### 2026-12-17 浏览器同源入口及重启续读

- N16 修复源码版提示同源访问但没有工作台入口的问题。无代理的 Chrome、Firefox、Linux WebKit 均从原提示进入新标签页，从第 2 条读到第 3 条，重启本地后端后恢复原档案，再用键盘继续到第 4 条。每个浏览器仅两次主动写入，恢复期间零写入。
- L09 仍保留原始跨端口直连限制。新入口没有放宽页面连接策略，也未复测系统代理配置。固定史料翻页不验证实际推演。
- [实测及截图](.cache/qa/monitor-20261217-ipv6/report-zh.md) · [操作说明](docs/user-guide-zh.md#u14-从-ipv6-连接提示恢复工作台) · [复测步骤](tools/qa/README.md#ipv6-workbench-recovery)

### 2026-12-17 日期范围与回执审核

- H9 对 480 份档案中的 11 条跨年标签逐日检查，1,875 次比较的误判从 12 次降至 0 次。同月简写、混合精度和旧档兼容专项也通过。
- O3 原失败用例与另一条公开统计测试通过，整份脚本仍待验证。N9 的 22 项隔离测试通过，包括无有效结果的回执、审核中断及恢复。
- [实测数据和复测命令](.cache/qa/monitor-20261217-dates/report-zh.md) · [日期用例](tools/qa/test_phase_calendar.py) · [监测器用例](tools/qa/test_defect_monitor.py)

### 2026-12-17 日志、取消与进程超时

- N15 覆盖默认日志、预先取消、失败诊断、超时参数。Linux 上用本地 AFSIM 2.9 和隔离的 Wine 目录运行三个无实体计时场景。普通日志三次均保留，额外事件日志仅在明确开启时生成。
- H17 的三个入口分别用独立休眠进程验证 122 秒等待和短时超时。H19 的额外日志、插件清理已专项验证。真实长时负载、其他生成问题均未验收。
- [本轮实测报告](.cache/qa/monitor-20261217-storage/report-zh.md) · [复测方法](tools/qa/README.md#process-and-log-checks) · [空间增量](docs/qa-monitor/README.md#磁盘增量)

### 2026-12-17 共享存档库的导入与断连

- N13 在两套本地后端共用临时目录时复现预览误报、同编号冲突后无法重试、数字编号触发 500 等问题。固定阅读、公开文书讲解在 Chrome、Firefox 与 Linux WebKit 的 6 个组合均完成重新校验、竞争写入和恢复原条号。校验时不会保存，确认时重新检查目标。导入前后请参阅 [操作说明 U05](docs/user-guide-zh.md#u05-导出可恢复的备份先预览再导入)。
- N14 在预览后移走原目录。确认导入不得创建另一份同名目录，恢复后可重试。另测存档目录断开时的保存、退出及重新启动。当前验证使用临时目录改名，未进行物理拔盘或断电测试。
- [复测记录与截图](.cache/qa/monitor-20261217-import/report-zh.md) · [复测命令](tools/qa/README.md#shared-library-import-and-disconnection)

### 2026-12-17 出处、端口与回执审核

- L08 已验证主进程与预加载脚本的 21 组端口输入，另有 4 组外链检查。Linux 源码桌面两次实际终止讲解后端并重连，均未变更原存档位置。
- N12 在 Chrome、Firefox 和 Linux WebKit 各验证 14 组出处与 2 组旧版弹窗。桌面外链使用系统接口替身，未访问真实外站。
- L09 仍有残留。三种浏览器从 IPv4 页面跨端口直连 [::1] 均被拦截。无代理时的同源访问、localhost 和手动恢复提示通过。N9 审核器 12 项隔离测试通过。
- [本轮范围和原始回执](.cache/qa/monitor-20261217-links/report-zh.md) · [复测方法](tools/qa/README.md#citation-and-desktop-checks)

### 2026-12-17 窗口切换与公开笔记

- N10 覆盖会话切换、同一编号重新打开、回合变更、组件卸载、回执乱序、加载失败及刷新后保留手稿。实际 Vue 组件使用可延迟的本地接口替身。Chrome、Firefox 和 Linux WebKit 各通过 23 个场景。
- N11 覆盖两个 FastAPI 进程共用临时目录、两个标签页并发编辑、同编号备份重导、写锁冲突、写入失败和冷恢复。三种浏览器均得到首次保存 200、旧版冲突 409、刷新后提交 200。只在隔离档案中使用公开演示文字，讲解由本地固定回复提供。
- [本轮范围和回执](.cache/qa/monitor-20261217-panels/report-zh.md) · [复测方法](tools/qa/README.md#panel-isolation-and-documentary-notes)

## 2026-12-17 审计问题复核与修复

| 审计项 | 当前工作区实测 |
| --- | --- |
| Linux 构建脚本的同目录导入 | 已有修复仅调整 `sys.path`，`runpy.run_path` 仍可能受调用方已缓存的同名模块影响。新增测试复现 `ModuleNotFoundError`。脚本按自身路径读取随附校验模块后，构建依赖测试 10 项通过。隔离环境使用声明的 SDK 和运行时，通过 `pip check` 及实际构建预检。 |
| H22 的 Streamlit 宽度兼容 | 旧的统一版本门槛在 1.48.0 把字符串宽度传给侧栏图片，实测触发 `TypeError`。按控件支持版本选择宽度参数后，用实际 Streamlit 的 1.40.0、1.48.0、1.49.1 分别验证了应用首页和图片、表格、普通按钮、下载按钮。 |
| H20 的 Docker 网页恢复 | 核实当前源码已经识别桌面存档 IPC 能力。实际 Nginx 同源网关中，Chromium、Firefox 和 Linux WebKit 各用两个标签页，分别让 IndexedDB 和本地镜像写入失败，均只读回较新的档案并补写存储。浏览器零档案写入，两个检查点 SHA-256 一致。测试使用已固定的 Core 镜像和本次构建的前端。 |
| H12 的固定史料解读写入 | 用已推进的固定史料检查点验证两种解读参数均受控返回 409，模型调用为零，存档登记、条号和文件字节一致。存档恢复套件共 23 项通过。 |
| 万家岭两个封存窗口的来源绑定 | 当前专项扫描通过。两个窗口的 `change_kind` 都是 `review_required`，需复核字段为 `objective_bindings`。 |
| 根目录的 `./-` | 核对为未追踪的 AppImage 文件清单，已移入本轮 QA 目录，保留原始字节及 SHA-256。 |

[详细回执](.cache/qa/commercial-2026-12-17/followup-audit/report-zh.md) · [Docker 双标签回执](.cache/qa/commercial-2026-12-17/followup-audit/docker-resume-request-verified/result.json) · [隔离构建预检](.cache/qa/commercial-2026-12-17/followup-audit/package-preflight-clean.log)

## 2026-12-11 推演验收工作排序

当前不能签署「推演功能验收通过」。固定史料、公开文书讲解和档案管理有独立通过回执，不能算成 DSH / AFSIM 运行或运动任务通过。按下列依赖关系排期，不以单终点、分轮提交或静态展示替代原要求。

| 顺序 | 工作项 | 判定及现状 |
| --- | --- | --- |
| P0-1 | 核实多路径点入口与单次提交的范围（M01–M03、M05） | 仍以**同一单位、同一决策周期、一次提交多个有序点及各点多项操作**为要求。已在当前源码对三次独立选点做只读探针，界面每次只保留一个目的地，旧值被替换。没有调用提交接口或执行引擎，P0-1 未通过。 |
| P0-2 | 建立独立的无对抗运动生命周期证据（M04、R03） | 已有三站接驳车的进程级回执。下一步从应用界面验证断点续跑，区分已确认和未确认的进度，核对跳步和重复执行。 |
| P0-3 | 单列实际 DSH / AFSIM 多点军事运行及恢复（R04、M05） | 保留为未运行、未验收。不得使用连接探测、课堂路线、无对抗测试、史料阅读或模型讲解代签。此轮不实施或调用军事动作编排及执行。 |
| P0-4 | 核对是否具备签署完整推演验收的证据 | 逐项核对 P0-1 至 P0-3，缺失证据标为未验收，不能给出整体验收通过。本轮签署结论为不通过验收门槛，未作产品整体失败判定。 |
| P1 | 固定史料、文书讲解及档案管理回归（F01–F13、R01–R02） | 沿用独立测试报告。当前 Linux 源码桌面另实测真实 Qwen 连接及首条公开文书讲解、单份公开文书的问答及复盘、两种出处往返和强退恢复。两份测试档案冷重开均未重复调用模型。不抵销 P0 缺口。 |

非作战课堂导览 M06–M09 可单独验证，结果不计入推演签署。P0-1 本轮证据是源码级界面探针，不是真实浏览器执行回执。三次虚构选点均只有一个目的地。[当前探针回执](.cache/qa/commercial-2026-12-11/simulation-acceptance-intake/ui-single-destination.json) · [被测源码摘要](.cache/qa/commercial-2026-12-11/simulation-acceptance-intake/probed-source-sha256.txt) · [已通过范围的报告](.cache/qa/commercial-2026-12-11/unified-after-cold-reader-performance/report-zh.md)

P1 本轮用只读 CC Switch 配置接入 `qwen3.8-flash-next-iq3_s`。空库测试包含真实连接和第 1 条讲解，各一次上游请求，验证开档后的键盘焦点和重开后仍显示原讲解。另一份准备好的《终战诏书》第 3 条档案测试问答和复盘，初次生成共有八次流请求，含只读文书查找的续接。进程强退后从原档案只读找回两项，出处均可打开并返回。重开零生成请求、零存档写入，检查点不变。两条是独立的源码桌面专项，不等同于连续生成整本档案、安装版或任何运动及军事执行通过。[真实连接与首条](.cache/qa/commercial-2026-12-11/live-qwen-after-cold-optimization/first-document/result.json) · [真实问答、复盘与强退恢复](.cache/qa/commercial-2026-12-11/live-qwen-after-cold-optimization/annotations/result.json)

## 2026-12-09 多路径点与完整执行流程验收清单

单次路线含多个有序路径点、多个对象各自有路线、逐轮修改单一目的地是三个不同用例，不能互相代替。完整流程的运行结论必须区分正常完成、受控拒绝、取消、失败未提交、进程异常退出及重启恢复。测试夹具使用无武器、无对抗的教学数据；固定史料读到末条的结果不记为运动执行通过。

| 编号 | 要验收的行为 | 验收判据 | 当前状态 |
| --- | --- | --- | --- |
| M01 | 同一对象依次添加、移动、删除、重排三个以上路径点 | 地图、列表、保存、重开一致；再次选点不能默默覆盖已有整条路线 | 源码确认当前指挥界面只保存一个 `destination`，再次选点会替换；多点入口未实现 |
| M02 | 两个对象分别保存多点路线，交错编辑和重开 | 路线身份和顺序独立，不串对象或串存档 | 未执行，多点入口未实现 |
| M03 | 重复点、缺失点、非法坐标、删除全部、尚未完成时重试 | 明确提示或拒绝，不隐式提交、不改旧进度 | 多点专用校验未执行 |
| M04 | 无对抗路线逐点执行、暂停与恢复、到达终点 | 有可见的每段进度；不跳点、不重跑已提交的段；终点状态只确认一次 | 原生测试路线的六次采样和进程暂停已测。前端多点操作和恢复待验 |
| M05 | 同一决策周期内一次提交，同一单位包含多个有序路径点，并允许多个路径点各有多项操作 | 用三个路径点复测，至少两个点各含两项操作。须保留完整节点顺序和节点内操作顺序；不同单位各有一个终点、同一单位分多轮提交、史料列表均不计为通过。完整运行、异常退出和恢复须独立核对，不借用 F01–F04 的固定史料结果 | 当前界面没有该入口；军事指令编排未实现、未执行、未验收 |
| M06 | 非作战课堂路线草稿，同一条路线至少三个地点，同一地点至少两项阅读或观察记录 | 调整地点顺序后，记录仍跟随原地点；保存和冷重开后，地点顺序、记录顺序和完成标记均一致 | 待验收。仅限课堂记录，不下发指令，不启动仿真引擎 |
| M07 | 非作战课堂路线草稿在保存过程中取消、失败或意外退出 | 分别核对未保存变更与上一次成功保存的草稿；重新打开不会出现部分写入、重复记录或错误的完成标记 | 待验收。固定史料恢复结果不代替草稿恢复 |
| M08 | 在一个课堂活动中打开三个按序排列的阅读站，每站完成两项课堂任务 | 使用馆内展点甲、乙、丙。依次打开每站的公开史料，填写一条观察记录，核对顺序、各站完成状态和最终摘要。反复预览、返回上一站或刷新不得新增记录。全部必做任务完成前不得显示整条路线已完成 | 待实现、待测试。仅在独立课堂导览中验收，不调用推演引擎 |
| M09 | 在第二个阅读站完成一项任务后退出，重开并完成剩余部分 | 分别测试正常退出、窗口强退、保存失败。已保存的任务和笔记须恢复，未确认保存的任务不得标成已完成。补齐其余任务后才可显示完成。区分页面崩溃、保存错误和正常退出，并记录复现步骤 | 待实现、待测试。须以课堂导览自身的存档、界面和退出记录为证据 |
| F01 | 初始化、连续执行、完成、冷启动恢复及导出 | 每次提交可核对，末条明确完成；完成后继续请求受控拒绝；重启位置一致 | 固定史料逐条读完 67 条。另用讲解夹具从界面连续读完 12 条，末条丢回执仍可恢复完成状态，跨进程冷重开不改存档；本地 Qwen 实测末条通过。运动执行未测试 |
| F02 | 多客户端和同一对象的重复提交 | 各对象不串状态，同一对象只提交一次；冲突后可重新读取 | 固定档案同进程和 Linux 双后端并发均已复测。旧进程不会回退公开文书讲解或覆盖轨迹，刷新也能发现另一进程新建和导入的讲解存档。讲解翻页迟到的回执不覆盖换档或重新连接后的进度。多点执行未测试 |
| F03 | 运行中取消、丢失回执、失败与超时 | 区分失败与未确认；不自动重发，不生成半成品，允许明确重试 | 固定史料和公开文书讲解的残缺翻页回执可只读核对，可停止等待后切换档案，不重发已提交的翻页。公开文书问答区分明确失败与保存结果未确认；前者不保存，后者重连时不重复生成已保存问答。多点执行未执行 |
| F04 | 执行过程中进程异常退出，重新打开并继续 | 上次成功提交保留，未完成进度不冒充完成；可重新启动并继续，记录退出码 | 固定史料和本地 Qwen 公开史料讲解均通过后端强制退出、冷恢复和手动重试。实际问答在候选文件写完、正式替换前强退时，重启清理未提交暂存并保留原档。运动执行未测试 |
| F05 | 资料、用途、运行方式选择与初始化 | 数据缺失、初始化失败或服务断开时明确提示，不登记不完整记录 | 固定史料与讲解档案均在首条保存成功时登记。讲解首条生成失败无档案文件；丢回执后，同标签刷新和 Linux 源码桌面强退重开均可只读找回原档。其他模式分开验收 |
| F06 | 草稿编辑、预览、取消、确认及错误输入 | 预览/取消不写入，错误输入不登记，确认不重复提交 | 固定史料预览有回归；公开史料讲解档在读取响应不完整时保留旧选择并允许重试。多点路线编辑未执行 |
| F07 | 地图、进度与结果摘要 | 状态和版本引用同一份已提交数据，未完成不冒充完成，页面不白屏 | 固定史料验收有覆盖，运动结果未执行 |
| F08 | 报表、史料讲解与出处 | 原始资料、生成解读与错误结果分开显示；失败输出不进入正式结果 | 讲解、问答和复盘丢失回执后可只读核对，带原标识重试不会重新生成已提交的问答或复盘。提问条目与检索出处分开显示，跳转不改变阅读位置。未验证运动结果 |
| F09 | 保存、导出、导入和删除 | 可识别旧文件、保留版本，拒绝重复覆盖，取消或收不到回执不造成重复写入，旧窗口不得删除或导出同 ID 的替换档案 | 固定史料并行导入、独立删除和替换隔离通过。公开文书讲解通过两种备份格式迁移，拒绝错绑讲解；同一文件重导后，旧窗口不能删除或导出替换档案。运动存档未测试 |
| F10 | 运行状态、模型配置、断线与重连 | 运行方式不可用时准确提示；已读内容可打开；重连不重做任务 | 源码核验失败、离线及史料恢复已复测。公开文书冷重开时，进度读取独立超时不锁住想定管理。可从原存档只读核对，后台仍有写入时不开放翻页。用本地 Qwen 验证史料讲解的角色记忆不会跨同 ID 重导串档 |
| F11 | 窄屏、键盘、连续与并发稳定性 | 主要操作可达，记录崩溃、异常、超时和复现步骤 | 固定史料在 Chromium、Firefox 和 Linux WebKit 验证窄屏侧栏、宽屏地图及调整宽度的键盘焦点。另在新 AppImage 上通过实际桌面窗口从 1440 缩到 960 像素再放宽的测试。未做真机 Safari |
| F12 | 区分后端停止、浏览器退出、桌面渲染进程退出、桌面进程退出和整机重启 | 分别记录哪一层退出、重新打开后的状态以及能否继续 | 后端终止、独立浏览器进程强制终止、Linux 桌面渲染单独崩溃以及整应用正常与强制退出均已复测；整机重启未执行 |
| F13 | Linux 发布候选、用户安装和首次启动 | 产物与当前源码匹配；首次和重复启动可加载固定史料，退出后可重新打开 | 冷启动修复后重建三种 Linux 候选，均通过固定史料启动、恢复及继续。AppImage 在隔离用户安装中验证升级回滚；Debian 是只读解包运行，未执行系统级安装或正式发布 |

### 实际运行与结果完整性专项

分别记录真实模型运行、仿真引擎接入状态、无对抗运动和军事动作执行。启动探测、接口夹具和史料阅读的通过结果不计为完整运动执行通过。

| 编号 | 独立验收项 | 必须观察的结果 | 当前状态 |
| --- | --- | --- | --- |
| R01 | Linux 安装版连接真实 DSH / Qwen，从空库保存首条公开文书讲解，另验公开史料问答和复盘 | 核对实际模型、完成状态、出处与已保存记录；桌面强退重开不重发模型请求、不重写检查点 | 两条 AppImage 流程分别通过。空库流程见 `.cache/qa/commercial-2026-12-10/live-user-guide-first-document/summary.md`，问答和复盘见 `.cache/qa/commercial-2026-12-10/unified-post-native-settings/qwen-installed/result.json`。不运行 AFSIM 或运动命令 |
| R02 | Linux 安装版真实 DSH / Qwen 任务中断、停止与明确重试 | 正文传输中断后停止，不保存截断内容；后台仍可用；明确重试只保存一份结果，冷重开不重发 | 最新 AppImage 实测通过。真实正文中断后按 Enter 停止，约 74 毫秒收到取消结果，保留草稿且不保存截断问答；明确重试并冷重开后找回原结果，不补写或重发。回执见 `.cache/qa/commercial-2026-12-10/unified-post-native-settings/qwen-cancel-retry-installed/result.json` |
| R03 | 无武器、无对抗的运动任务生命周期 | 分别检查启动、暂停、继续、停止、正常完成、异常退出与恢复；无未完成步骤被误标为完成 | 三站接驳车已实跑。进程暂停、主动停止、异常退出和重启后查旧结果已验。前端、断点续跑和防重复执行待验 |
| R04 | AFSIM 与实际多点军事动作 | 与静态史料及连接探测分开记录，不用其他模式的回执替代 | 未运行、未验收。民用接驳车结果不计入 R04 |

多点需求的粒度是同一个决策周期、同一对象、多个有序路径点，并可在不同点安排多个活动。单终点、分回合拆单或静态地图标注不计为该需求已实现。可单独验收不执行军事指令的课堂路径，例如排序、阅读史料、记录观察、保存和恢复。军事动作编排未实现或验收。

选点本身另外执行了源码探针。给同一界面选点处理器依次传入三个无实战含义的点，每次都仅保留最新的一个目的地。探针没有提交指令或启动引擎。回执见 `.cache/qa/commercial-2026-12-09/process-lifecycle/point-selection.json`。

在隔离 Linux 后端上实际连续推进固定史料 66 次到第 67 条，正常流程约 77 秒，没有意外退出；末条再推进受控返回 409。故障注入在下一检查点写入前，主动终止本轮创建的测试进程，退出码为 `-9`。重启后，已完成档案和中断档案的两个检查点与终止前字节一致。中断档案保留在第 2 条，明确重试后才到第 3 条；相同位置再次提交被拒绝。已完成档案冷恢复后可导出 29,139,422 字节的紧凑文件。

15 组 Chromium 用例、76 项定向单测和前端构建通过。复现脚本为 `tools/qa/fixed_reader_process_lifecycle.py`，本轮完整回执在 `.cache/qa/commercial-2026-12-09/process-lifecycle/final/result.json`。未启动模型或 AFSIM；这些结果不等同于多路径点、全功能运动推演或安装包验收通过。

## 2026-12-11 开档后快速刷新与后台状态故障（U01、U07、U12、F03、F05）

原版固定史料完成开档时，工作台通常发出 3 次后台状态查询，前两次因本地选择写入和工作台状态切换取消。Linux WebKit 在此时马上刷新会记录一条访问检查日志。检查器协议将它标为 JavaScript 级控制台日志，记录的页面没有触发 `error` 或 `unhandledrejection`。同源 Core、从页面内发起的刷新以及没有请求拦截的探针均复现。用 XHR 替换 Fetch 未消除日志，未保留该试验改动。

现只在本地选择记录完成后打开正式状态观察。已确认的首条回执不再额外启动固定史料的旧任务恢复，待核对回执的流程仍保留。真实开档的前置状态查询由 3 次减为 1 次。源码 Linux WebKit 用两种方式各快速刷新三次，均未出现原日志、重复开档或错误条号。按同一构建链得到的 Core 镜像中，三浏览器快速刷新、确认只创建一份以及容器冷重启全部通过。

新增固定史料专用回归 `archive-progress-reload`。服务端实际握住在途状态请求，刷新时核对旧请求断开。Chromium、Firefox、Linux WebKit 都能恢复到同一档案的第 1 条，检查点字节不变且没有额外写入。保留新页面并让同一只读状态接口真实返回 503，界面仍须显示「进度暂不可用」，只在成功读回状态后清除。这个用例不会屏蔽真实的页面脚本异常或将写入结果不明视作成功。

另把首个状态响应继续延迟，先让另一个客户端保存下一条，再在新打开的原窗口按一次推进。三浏览器的旧条号提交均受控返回 409，界面只读同步到对方已保存的第 2 条，不会再写第 3 条。该独立回归可加 `--peer-first` 运行。

```bash
python -m tools.qa.archive_progress_reload --out .cache/qa/archive-progress-reload --engines chromium firefox webkit
```

完整回归保留原 83 项并新增本项，共 84 项。首轮 83 项通过、1 项删除回执脚本超时、0 项未运行。超时发生在脚本按下尚未启用的工作台按钮后，尚未提交删除。让脚本等待按钮实际可用后，用相同前端构建定向重跑，三浏览器全部通过。首轮和定向回执分别保留。基线、镜像和复验记录见 `.cache/qa/commercial-2026-12-11/webkit-refresh/report-zh.md`。

## 2026-12-11 首次开档在存档卷写满时的处理（U01、U04、U12、F03、F05）

用独立 8 MiB tmpfs 分别复现固定史料和公开文书的首次开档。旧固定史料仅返回通用 500，旧讲解返回 502 并显示操作系统的满盘错误。两者均没有创建档案，但没有给出准确的处理提示。现在仅在确认未创建时按存档写入原因解释问题。空间或配额不足返回 507，选中的版号和执行方式保留。释放空间不自动开档，手动再确认才创建一份档案，冷重启仍然只打开第 1 条。存档暂不可读且不能证实是否存在时，保留待核对记录，不按未创建处理。

源码三浏览器各验证两种阅读模式的真实满盘，以及真正写入后收到另一开档请求的错误。错配错误不释放本窗口的待核对记录。同一标签页刷新后只读找回原档，提交一次、核对一次。公开文书另实测角色状态或回放记录和存档放在同一满卷的情况。两次故障都没有创建档案，保留预览所选版号，恢复空间后才成功创建。角色状态预写失败在模型调用前确认。后端单测也覆盖只读、I/O 错误、模型传输错误和正式文件已发布但目录同步未确认。后者仍保留原回执，不重复生成。另以本地真实 Qwen 启动公开文书首条，强退后的冷重开未重发模型请求。

Docker Core 当前源码候选中，三浏览器经同源 Nginx 验证真实满盘和复原。真实容器以普通 UID 运行。轮换两个容器后，在同一专用数据卷只读找回原档，既有档案和已开档案字节不变。旧构建 Linux WebKit 在开档成功马上刷新时记录了进度 GET 被取消，已确认没有重复创建、档案仍可恢复。保留这条旧记录，后续开档交接修复和刷新复验见上节。

```bash
unshare --user --map-root-user --mount --propagation private \
  python -m tools.qa.archive_launch_disk_full --out .cache/qa/archive-first-launch
```

用 `--reader dsh` 切换到公开文书夹具，用 `--crossed-receipt` 测真正写入后的错配回执。公开文书可加 `--shared-volume roles` 或 `--shared-volume trace` 核对同卷辅助写入。每次使用新的输出目录。补齐同卷分支前完成了 83 项完整回归，0 失败、0 未运行。补齐后以最终源码重跑 13 项核心回归、同卷专项、真实模型冷恢复和 Core 镜像，均通过。复验和保留的快速刷新失败记录见 `.cache/qa/commercial-2026-12-11/launch-disk-full/report-zh.md`。

## 2026-12-11 目标卷写满时恢复备份（U05、U12、F03、F09）

以第 2 条的真实紧凑备份，在使用已填满的专用 8 MiB Linux tmpfs 的隔离库完成预览，再确认导入。基线返回 HTTP 500，虽然磁盘上没有导入档案，页面仍把错误显示为回执未确认，隐藏了释放空间的提示。用户必须再查一次回执才能继续。

修复后，固定史料与有封存出处的公开文书备份都区分明确未写入与回执丢失。空间不足返回 507，路径中不暴露本机存储细节。已选文件和预览保留，已有存档字节不变，候选文件清理。释放空间不会自动提交，再按一次**确认导入并打开**才写入。三浏览器分别在真实满盘下验证两种阅读模式，冷重开均位于第 2 条。公开文书使用离线讲解夹具，刷新后不会重新出现已经确认失败的回执。

单测覆盖配额、只读卷、权限、写入异常和无法获得锁。只有正式文件尚未发布的失败才返回明确未导入。若正式文件已发布、目录同步未确认，仍返回可核对的成功回执，并保留存储提示。三浏览器还在真正写入之后拦截成功回执，注入另一档案的 507 错误。界面只读核对到原档，保持一次写入。标签页存储失效和 Linux 源码桌面冷启动找回导入回执也已复测。

```bash
unshare --user --map-root-user --mount --propagation private \
  python -m tools.qa.archive_import_disk_full --out .cache/qa/archive-import-disk-full
```

对同一测试使用 `--reader dsh` 验证公开文书，或使用 `--crossed-receipt` 验证错档网关回执。每次指定新的输出目录。日志和前后对照见 `.cache/qa/commercial-2026-12-11/import-disk-full/report-zh.md`。

## 2026-12-10 固定史料存档卷空间不足（F03、F09、F11）

在独立 Linux 命名空间内填满专用 8 MiB 存档卷。旧版第 1 条翻页返回通用 502 和操作系统英文错误，虽保住旧检查点却不提示恢复方法。修复后，确认未提交的固定史料翻页按错误来源显示可执行的中文提示。磁盘空间或配额不足返回 507，目录只读或权限不足返回 503，不把本机路径传给页面。已写入但目录同步未确认仍保持原先的单独提示，不会报成未保存。

Chromium、Firefox、Linux WebKit 的 390 像素视口均实测真实满盘。三者保留第 1 条和旧检查点，失败候选文件已清理。释放空间不会自动推进，焦点回到翻页按钮，按 Enter 才提交一次并到第 2 条。冷重启后仍是第 2 条，检查点逐字节不变，无页面异常。覆盖配额及只读目录的错误分类由后端故障注入验证，没有耗尽宿主机磁盘或修改真实用户目录。回执见 `.cache/qa/commercial-2026-12-10/fixed-archive-disk-baseline/` 和 `fixed-archive-disk-final-{chromium,firefox,webkit}/`。未重新打包，未运行模型或 AFSIM。

随后隔离重建仅含 AppImage 的候选。比较了 945 个阅读载荷文件、实际使用的前端产物和 Electron 脚本。已安装候选在包内后端报出 507 及中文恢复提示后，保持存档卷满盘并强退整个桌面。强退后新包内后端仍只读恢复第 1 条，旧检查点未变。删除测试填充文件后没有自动保存，手动按 Enter 才写入第 2 条。正常关闭并再次重开仍在第 2 条，没有补发。包内后端日志只有一次 507 和一次 200 翻页请求。29 项打包及安装回归通过。复现选项为 `--verify-checkpoint-disk-full`，回执与候选 SHA-256 见 `.cache/qa/commercial-2026-12-10/linux-disk-failure-candidate/`。未替换正式安装或更新 Debian、便携包。

### 2026-12-11 公开文书讲解存档的写入前失败与写入后同步（U04、F03、F04、F09）

旧版在未启用角色记忆时，讲解档案替换正式文件后没有同步目录。向临时文件同步注入 ENOSPC 时，旧版保留原条目，但返回通用 502 并带出临时文件路径。新版统一在首条、后续翻页和问答保存后由存档写入器同步目录。翻页候选尚未发布时的满盘返回 507 和恢复提示，不回显路径。若文件已发布、目录同步未确认，仍返回新位置，工作台显示独立提示，不要求重试原请求。移除同一请求末尾的冗余保存，保证翻页回执和随后读回的状态一致。[旧版回执](.cache/qa/commercial-2026-12-11/documentary-fsync/before-proof/result.json)

三浏览器在公开文书夹具中验证写入前失败停在第 1 条、清理临时文件，未改已保存阅读内容。失败审计可单独保留。明确重试后第 2 条已可打开，目录同步失败提示持续可见，且不进入导出。开启角色记忆的补测还发现，初步修复会在确认角色记忆时重复同步目录。最终改为角色记忆使用同一个存档确认结果，不重试目录同步。故障期间不将本次记忆标为可恢复。随后保存一条公开问答，创建并确认新的角色记录，提示清除。后端冷重开保持原讲解、问答和档案字节，不启动模型。复现入口为 `python -m tools.qa.documentary_sync --frontend frontend/dist --out <新回执目录>`。[角色确认中间构建对照](.cache/qa/commercial-2026-12-11/documentary-fsync/role-confirm-before/result.json) · [最终三浏览器与冷恢复回执](.cache/qa/commercial-2026-12-11/documentary-fsync/final-verified/result.json)

另用独立 Linux 命名空间的 8 MiB 临时卷制造实际满盘。失败时返回 507，检查点逐字节不变，无遗留候选文件。释放空间后读取仍在第 1 条，手动再提交一次才到第 2 条，冷重开后内容和字节一致。只影响该测试卷，不依赖模型服务。复现可用 `unshare --user --map-root-user --mount --propagation private python -m tools.qa.documentary_sync_volume --out <新回执目录>`。目录同步失败来自故障注入，不代表整机断电实测。[实际满盘回执](.cache/qa/commercial-2026-12-11/documentary-fsync/final-kernel-volume/result.json)

在另一份隔离档案中，正式文件已替换但目录同步未确认时强退测试后端。新的后端能按原字节读回第 2 条及讲解，角色记忆仍待确认，没有把失败状态当成可恢复状态。下一问从新记忆记录开始。此试验是进程退出，不模拟机器断电。源桌面另以 CC Switch 本地 Qwen 实际完成连接与首条公开文书讲解，强退后读回原讲解，无重写或重复模型调用。[发布后强退回执](.cache/qa/commercial-2026-12-11/documentary-fsync/post-publish-crash/result.json) · [真实模型冷恢复](.cache/qa/commercial-2026-12-11/documentary-fsync/final-live-qwen/result.json)

73 项后端定向回归通过。另在同次前端的固定史料原模式复测真实满盘，按键重试和冷恢复正常。当前本地 Core 镜像的三个变更后端文件与源码逐字节一致。通过包内网关导入大备份后，三浏览器从原数据卷读回第 67 条，零额外写入。此 Core 测试覆盖固定史料回归，不计作带讲解的包内满盘测试，也未发布镜像。[后端回归](.cache/qa/commercial-2026-12-11/documentary-fsync/final-contracts.log) · [固定史料满盘](.cache/qa/commercial-2026-12-11/documentary-fsync/fixed-volume/result.json) · [Core 镜像回执](.cache/qa/commercial-2026-12-11/documentary-fsync/core-reader/result.json)

最终构建统一回归共 83 项，**82 通过、1 首轮未通过、0 跳过**。原 82 个用例编号全部保留，新增 `documentary-checkpoint-sync` 已通过。首轮未通过的是 Linux WebKit 导出身份检查，原断言没有记录触发失败的具体子条件。没有更改导出业务代码，只把检查点、写入和页面异常的断言分开。使用同一生产构建定向复测时，三浏览器均通过，WebKit 随后又连续三次通过，未确认首轮失败的原因。首轮统一结果不改写为全绿。[83 项首轮报告](.cache/qa/commercial-2026-12-11/documentary-fsync/final-unified/summary.md) · [三浏览器导出复测](.cache/qa/commercial-2026-12-11/documentary-fsync/export-identity-diagnostic/result.json) · [最后一轮 WebKit 定向复测](.cache/qa/commercial-2026-12-11/documentary-fsync/export-webkit-3/result.json)

## 固定史料源码验收入口

`python -m tools.qa.fixed_reader_acceptance --out .cache/qa/fixed-reader-core` 运行基本回归。加 `--profile full --desktop` 可运行完整固定阅读、故障注入、备份往返及 Linux 源码桌面回归。默认跑 Chromium、Firefox 和 WebKit，可用 `--browser-cache` 指定已有浏览器目录。每次选择一个新的输出目录。

[中文操作说明书](docs/user-guide-zh.md)包含 U01–U13。可用 `python -m tools.qa.user_guide_walkthrough --frontend frontend/dist --out <新的回执目录>` 按手册走一遍固定史料和独立目标库的操作。此入口不使用真实模型账户，连接错误为故障注入。U09 的桌面快捷键由 `python -m tools.qa.desktop_exit_lifecycle <新的回执目录> --verify-launcher-shortcuts` 运行。U10 用独立的 Docker Core 专项验收，见下方启动器端口和后端延迟专项。真实文书另有两条安装版流程。用 `python -m tools.qa.live_documentary_desktop_reopen --appimage-launcher <隔离安装的启动脚本> --first-launch --out <新的回执目录>` 从空库实际按 U08 测试连接、按 U04 生成首条、按 U07 核对恢复。用 `--archive <隔离测试档案>` 替换 `--first-launch`，另验已准备的档案里的问答、复盘及出处。两种流程都不修改日常使用的安装或存档。

`--profile full` 同时按手册做三浏览器存档走查，包含模型地址不合法时拒绝保存、保留草稿、改正后重启读回。另核对键盘开档、返回工作台后的焦点和翻页，不抢占已打开的弹窗。Linux 上加 `--multiprocess` 运行六组真实双后端用例。首次打开、翻页、导入、删除及模型配置冲突用隔离 Chromium，首页讲解恢复按所选浏览器复测。双后端导入用同一次验收刚读完并保存的私有档案。通过判定核对具体回执，包括写入中的拒绝、实际强退、重启结果和提交次数。模型配置核对过期连接测试被拒绝、两个写入只成功一次、草稿和密钥保留。首页另验证从状态按钮发现另一进程修复及仅恢复密钥，在模型仍不可用时也能打开固定史料。

加 `--archival-regressions` 会统一运行 24 组档案故障用例。除残缺存档、导入和首条回执、标签页存储不可用、翻页错配与恢复、出处预览、问答和复盘回执、备份编码及多窗口隔离外，还验证存档不可读与确实删除的区别、移出坏档后的启动告警，以及后台状态、冷恢复、史料预览、返回保存位置、补充出处及名单复核不采用错档结果。另用隔离 Chromium 完成 12 条公开文书读完与冷重开，使用离线模型夹具。同时选择 `--desktop` 时，还核对 Linux 桌面后端强退和重连、问答及复盘重开、损坏的最近选择以及检查点冷恢复。报告核对各浏览器回执中的检查点、提交次数与页面异常等结果，不能仅凭子命令退出码记为通过。

```bash
python -m tools.qa.fixed_reader_acceptance --profile full --desktop --multiprocess --archival-regressions --out .cache/qa/full-archive-acceptance
```

内存紧张时添加 `--jobs 1` 串行执行，使用同一组用例和通过判据。

汇总分别记录通过、失败和未运行。生产构建失败时不以旧产物继续核验。每组保留运行命令、日志和适用的测试回执。该入口验证固定史料、已选的公开文书和模型设置，不替代上方多路径点测试，不调用真实模型，不运行 DSH 或 AFSIM，也不重新打包。

### 操作说明书与回执对照

下表的验收项可在每次运行的 `run/result.json` 中按 `id` 查找。真实模型和安装版回执单列，不计入源码统一入口的通过数。

| 手册步骤 | 复验时至少核对 | 统一入口对应项 |
| --- | --- | --- |
| U01 从首页选档、选版、确认 | 页面资源加载失败时可用键盘重新载入，保留工作台地址且不写入。确认前不写入，打开正确版号及第 1 条，键盘焦点落在摘要。自动恢复迟到不打断新选择。标签页存储不可用并丢失回执时，同一标签页能只读找回原档 | `startup-assets`、`user-guide`、`archive-open-focus`、`archive-launch-restore-race`、`archive-versions`、`archive-launch-storage` |
| U02 推进、查找、临时预览及双窗口核对 | 成功推进才更新保存位置，预览及回看出处不推进，末条显示已读完。切换统计范围及打开关联文书不改变末条位置。预览或位置错送不退出阅读，确实替换时再重新打开。旧窗口的翻页被拒后，只读核对成功才重新开放推进，不取消另一窗口的操作 | `browser-reader`、`complete-reader`、`archive-snapshot-preview`、`archive-preview-identity`、`archive-return-identity`、`saved-library`、`archive-peer-recheck` |
| U03 地图离线与恢复 | 地图可操作，故障提示不遮挡控件。键盘跳过被右栏遮住的原生图层菜单，用顶部控件切换底图，回到史料后预览和保存位置都不变 | `launch-map-notices`、`map-base`、`map-base-fallback`、`narrow-map-focus` |
| U04 讲解、问答、复盘和出处 | 讲解与原文分开，问答和复盘分别保存。没有可阅读正文不推进。讲解翻页丢回执后可停止等待，换档或刷新后只读核对。翻页取消只作用于本次已确认的任务。取消回执丢失时不猜终态，收到翻页结果后不留错误。强退后找回已保存结果，不再生成。标签页存储不可用时仍能独立核对问答和复盘 | `documentary-body-output`、`documentary-advance-wait`、`documentary-advance-cancel`、`documentary-cancel-receipt`、`documentary-terminal`、`archive-snapshot-annotation`、`archive-annotation-storage`、`desktop-documentary-citations`。首次真实模型操作另见 [隔离安装回执](.cache/qa/commercial-2026-12-10/live-user-guide-first-document/summary.md) |
| U05 导出、选文件、预览和确认导入 | 下载的备份对应原档案。本机检查点、未知格式、错配和损坏条号都不能通过预览和确认。预览明确指出如何换文件，无法核对配套关系的早期文件显示提示。取消重开后迟到的预览不能替换当前文件，旧记录清理也不会打断新预览。重复导入不覆盖。不同本机记录不一致时，优先只读核对最新一次导入 | `import-preview`、`import-file-order`、`import-receipt-cleanup`、`import-receipt-order`、`legacy-import-pair`、`archive-import-encoding`、`export-identity`、`compact-roundtrip`、`peer-import`、`archive-import-storage` |
| U06 存档列表、检索、打开与删除 | 首次点击不被目录异步加载打断。多份同名档案按编号精确选中，编号匹配但暂不可读与确实无匹配分开。程序运行时收到大档案，按**刷新存档列表**分批核验，保留全角编号搜索，只打开匹配档案。刷新发现当前行已移除或替换后，焦点回到搜索框且不误操作。取消删除保留副本，确认只移除所选档案。多笔回执分别只读核对，保留重导的新档 | `user-guide`、`saved-tab-startup`、`saved-library`、`warm-archive-library`、`saved-list-focus`、`saved-search-status`、`delete-receipt`、`peer-delete`、`archive-delete-storage` |
| U07 正常退出及冷恢复 | 条号、版号一致，恢复本身不写入。分批核验后打开的同一登记在新进程中仍能恢复到原位置。无法核对最近档案时保留原选择，重新连接后能找回。错送的恢复响应不误报换档。若用户主动切到存档列表，慢读恢复记录不会抢回控制权。损坏恢复记录时可以手动选档 | `complete-reader`、`warm-archive-library`、`missing-identity`、`resume-mirror`、`archive-restore-identity`、`archive-launch-restore-race`、`source-desktop`、`desktop-corrupt-resume` |
| U08 配置保存、检查连接 | 错误地址不改生效配置，改正后冷启动可读。两个后端不互相覆盖，保存回执丢失或网关响应不明确时可只读核对。连接测试结果与已保存配置一致才显示通过。延迟响应到达后核对不到新配置时不能显示旧成功，键盘可从冲突提示继续读取及重测 | `user-guide`、`model-config-peer`、`model-connection-stamp`、`model-conflict-focus`、`model-save-receipt`、`model-receipt-binding`、`documentary-model-readiness`。真实连接另见 [当前源码桌面回执](.cache/qa/commercial-2026-12-10/current-guide-qwen-source-desktop/result.json) 与 [隔离安装回执](.cache/qa/commercial-2026-12-10/live-user-guide-first-document/summary.md) |
| U09 桌面快捷键与弹窗 | 原生键盘不抢输入焦点、不叠开弹窗，已选版号和原档案保留。导入记录慢读时可关闭导入窗口，迟到结果不改变模型设置或重开的导入窗口 | `desktop-launcher-shortcuts`、`import-modal-open` |
| U10 Docker Core 启动和恢复 | 启动器给出真实发布端口，端口占用时不跳转。真实网关先出网页但 API 未起时，依次核对状态、重读目录、确认固定史料。确认前不写入，开档只写一次。保留原数据卷重启服务，通过原收藏链接和普通刷新恢复同一档案与条号，恢复不写入 | 独立专项 `docker.qa.launcher_public_port --nested-bookmarks`，不计入源码统一入口 |
| U11 从第 1 条逐条读完、导出并迁移末条 | 示例封存版 1.4.0 共 67 条。66 次推进不缺条、不跳号，末条禁用推进。备份字节通过校验；源库和目标库冷重开后均在末条，目标库拒绝重复导入 | `complete-reader`、`compact-roundtrip` |
| U12 按实际反馈核对后再决定重试 | 未确认的开档、翻页、导入、删除和模型配置分别走对应只读核对路径。翻页读取不匹配或残缺时继续保留原位置和键盘重试入口。恢复网络、窗口刷新和焦点转移均不自动重复写入 | `advance-receipt`、`archive-advance-readback`、`import-preview`、`delete-receipt`、`model-save-receipt`、`documentary-checkpoint-sync` |
| U13 跨环境交接、独立重开及清理测试副本 | 导入预览取消不建档，重新选文件才可确认。源、目标各用新进程重开，同为第 2 条且零写入。清除搜索后焦点回到搜索框，取消删除保留目标副本，确认后只移除目标副本。源档字节不变，仍可打开 | `user-guide` 新增回执判据 |

### 2026-12-11 大档案优化后的完整联合回归（U01–U13）

在上一轮确认提速的同一源码上重新构建，原 90 组全部执行。首轮 **85 组通过、5 组超时、0 组未运行**。保留首轮回执和超时日志。降低并发、按原时限复测，底图自动离线、两个后端的开档和翻页恢复、跨窗口位置核对四组通过。地图键盘用例的 Chromium 在低并发仍未通过。旧用例只允许首个被请求的瓦片加载，该瓦片可能因调整窗口而离开画面。测试改为按瓦片坐标同时提供成功和失败响应，仍需看到加载瓦片、局部缺失提示并完成离线及在线切换，且不改变档案和预览。没有改地图前端。修正夹具后用 Chromium、Firefox 和 Linux WebKit 重测通过。因此合并首轮、降并发及夹具复测证据后，90 组均有通过记录，并非首轮全绿。[首轮报告](.cache/qa/commercial-2026-12-11/unified-after-cold-reader-performance/run/summary.md) · [降并发回执](.cache/qa/commercial-2026-12-11/unified-after-cold-reader-performance/serial-recheck/summary.md) · [地图夹具复测](.cache/qa/commercial-2026-12-11/unified-after-cold-reader-performance/map-fixture-recheck/summary.md)

三浏览器逐条推进共 198 次，末条导出、独立环境迁移、拒绝重复导入和冷重开均通过。晚到的大档案保留全角搜索和原登记，冷读为 3.8、4.3、2.9 秒，均低于界面 15 秒的等待时限，检查点不变。另逐份核对 45 个最新封存档案。首轮 44 份通过，一份独立冷读超过探针时限，原样复测后通过。合并核对 793 条、793 次只读预览、374 项档内文书、45 次错版拒绝，以及 90 个从独立进程读回的中点或末条。读回摘要与上一版逐份相符。仅只读核对当前 CC Switch 模型目录中存在所需模型 ID，本轮未调用模型生成或 AFSIM，也没有发布安装包或镜像。[总核对回执](.cache/qa/commercial-2026-12-11/unified-after-cold-reader-performance/release-evidence-check.json) · [武汉会战封存版复测](.cache/qa/commercial-2026-12-11/unified-after-cold-reader-performance/catalogue-recheck/01/results.json)

### 2026-12-11 减少大档案冷重开时的重复编码（U06、U07、U10、U11）

固定档案在通过内容校验后，仅在后端私有会话中共用字节形式完全一致的封存资料。签名仍基于原有顺序、数值类型和编码的完整 JSON，改为逐段计算摘要，不再为摘要重组整份档案。默认存档解码和便携备份不改变数据形态，也不降低结构、有限值或档案身份校验。已有记录只读恢复后不会被重写。

对同一份 16,623,281 字节、第 67 条的固定档案，以 8 个新后端交替执行旧算法对照和当前实现，共四对。通过 HTTP 冷读的中位耗时从 3.14 秒降到 2.63 秒，约少 16%。新后端打开前只有登记、没有已加载会话，打开后恰好一份。退出前后原检查点字节一致。另将文件读、解压解析、结构检查与摘要分开测量，摘要中位数从约 856 毫秒降到 279 毫秒。数字只代表本机与相同测试档案。[交替对照](.cache/qa/commercial-2026-12-11/cold-reader-performance/paired.json) · [分项计时](.cache/qa/commercial-2026-12-11/cold-reader-performance/comparison.json)

78 项定向测试通过。Chromium、Firefox 和 Linux WebKit 各推进 66 次到第 67 条，核对末条禁用推进、导出及新后端回读。三浏览器另复验 44 份混合存档和运行中晚到的三份大档案。在第 67 条写入临时文件并同步后、发布前强退，冷重开仍为第 66 条，原检查点不变，只在明确重试后写入第 67 条。Docker Core 通过真实同源网关和两个独立容器复验。未运行模型或 AFSIM，未重新发布镜像，未把此次定向回归计作 90 组全量重跑。[浏览器回执](.cache/qa/commercial-2026-12-11/cold-reader-performance/complete-browser/result.json) · [强退回执](.cache/qa/commercial-2026-12-11/cold-reader-performance/process-exit/result.json) · [Docker 回执](.cache/qa/commercial-2026-12-11/cold-reader-performance/core-verified/result.json)

### 2026-12-11 按说明书复验存档核验、查找和冷重开（U06、U07、U10–U13）

在原统一验收基础上新增 `warm-archive-library`。首轮并行时，Chromium 的批次、全角搜索和打开动作已经通过，测试脚本随后用通用 4 秒时限读大档案，冷读超时。保留原失败日志。仅把探针改为应用读档所用的 15 秒时限，仍读取一次并核对文件身份、条号和耗时，不移除任何检查。用同一前端构建和同一份第 67 条检查点复测，Chromium、Firefox、Linux WebKit 均按 `3 / 4 / 5` 份档案、`2 / 1 / 0` 份待核验逐批显示，原编号搜索保留。按键打开原登记，冷读三次分别约 3.0、2.8、3.0 秒，五份文件均未改写。[定向复测回执](.cache/qa/commercial-2026-12-11/unified-after-warm-library/warm-library-recheck/result.json)

Docker 专项独立执行。使用已固定的本地 Core 镜像挂载本轮两份后端源码和网页产物。Chromium 经实际同源网关复验相同流程。新容器从 API 读取相同登记和第 67 条，两次容器退出码均为 0，五份档案的 SHA-256 前后一致。没有构建或推送镜像，也未执行军事动作。[容器回执](.cache/qa/commercial-2026-12-11/unified-after-warm-library/core-warm-clean/result.json)

首轮 90 组全部执行，其中 **89 组通过、1 组探针超时、0 组未运行**。定向复测通过后，90 组都有通过记录，但不把定向复测算作首轮全绿。首轮包括三浏览器逐条读完 67 条、末条迁移、44 份混合库存档核验，以及 Linux 源码桌面和双后端的异常恢复。真实 Qwen 另见前次验收，不计入本轮 90 组。[首轮逐项结果](.cache/qa/commercial-2026-12-11/unified-after-warm-library/run/summary.md) · [本轮汇总](.cache/qa/commercial-2026-12-11/unified-after-warm-library/report-zh.md)

### 2026-12-11 运行中收到的大档案也分批核验（U06、U07、U11）

旧版后端会对启动后新出现的大档案走一次性读取路径。把三份独立的第 67 条固定史料文件放入正在运行的隔离存档目录，旧版首个增量请求仍完整加载三份档案，未核验计数为 0。旧版浏览器有一次等待刷新响应超时。修复后，后来出现的大档案沿用冷启动的分批验证策略，不以文件头代替完整核验，列表不把大档案长期注册为打开的会话。[旧版真实 API](.cache/qa/commercial-2026-12-11/warm-large-library/api-baseline/result.json) · [旧版浏览器超时](.cache/qa/commercial-2026-12-11/warm-large-library/browser-baseline/chromium/browser.log)

Chromium、Firefox、Linux WebKit 的真实接口首三批均列出 3、4、5 份档案，待核验数依次为 2、1、0。搜索最后登记的全角编号时先提示已核验范围内无匹配，原搜索词保留，核验完成后可直接按键打开目标第 67 条。只打开选定档案，重启后读回同一登记和条号，五个文件字节不变。另验单个大档案的读取锁不阻塞列表核验其余档案。没有调用模型或 AFSIM。[隔离浏览器及冷恢复](.cache/qa/commercial-2026-12-11/warm-large-library/browser-verified/result.json)

另复测 36 份短档案与 8 份完成档案混合的冷启动。三浏览器均列出 44 份，以编号找到第 67 条档案并导出，备份身份及摘要正确，存档零写入、检查点不变。87 项存档、讲解并发和界面契约通过。本轮未重跑全套统一入口。[44 份混合库回执](.cache/qa/commercial-2026-12-11/warm-large-library/44-archive-cold-regression/result.json) · [专项报告](.cache/qa/commercial-2026-12-11/warm-large-library/report-zh.md)

### 2026-12-11 全角年份检索与真实拼音输入（U01、U04、U08）

旧版 Chromium 中，输入 `1945` 会找到三份档案，输入 `１９４５` 却显示空目录。战役资料库现在沿用已保存战局的检索归一化，仅在匹配时统一字符，不改搜索框内容、原档案名称或排序。Chromium、Firefox、Linux WebKit 均复验全角和半角结果完全一致，核对之后按原说明书继续开档、阅读、备份、跨库导入和恢复。全角用例已纳入手册走查的验收判据。[旧版复现](.cache/qa/commercial-2026-12-11/ime-workbench/width-baseline/chromium/manual-browser.log) · [三浏览器手册走查](.cache/qa/commercial-2026-12-11/ime-workbench/width-verified/result.json)

在私有 X11 显示和 D-Bus 会话中使用 Fcitx5 拼音。真实 Chrome 与源码 Electron 均能输入「长沙」筛选史料。输入法组合期间按 Enter 未保存模型设置，也未误发史料问题。另用一次明确的 Enter 才发出一条问答夹具请求。三浏览器的标准和兼容组合事件回归也通过。没有调用真实模型或 AFSIM，也没有重跑全套统一验收。[专项报告](.cache/qa/commercial-2026-12-11/ime-workbench/report-zh.md)

### 2026-12-11 最新封存目录和真实桌面重载复验（U01、U04、U06、U07、U11、U12）

旧全目录工具把「启动时已读入整份快照」当作恢复成功的必要条件，误报了按需加载的大档案。保留首轮回执，改用存档列表、精确身份和条号核对，再打开原档并核对只读预览。45 个最新版封存档案共读取 793 条、只读预览 793 次，完成 374 次档内文书对照。中点和末条共启动 90 个独立进程读回，其中 11 次为按需登记的大档案。45 次旧版摘要错送均被拒绝。末条再推进也受控拒绝。未改封存史料，未调用模型或仿真。[全目录回执](.cache/qa/commercial-2026-12-11/unified-after-startup-reload/catalogue-verified/results.json) · [覆盖与次数复核](.cache/qa/commercial-2026-12-11/unified-after-startup-reload/catalogue-evidence-check.json)

Linux 源码桌面增加组合故障复验。标签页存储不可用、已成功开档但回执被保留、入口资源随后缺失时，通过原地址键盘重载并按**核对打开结果**找回第 1 条。新旧档案的检查点均保持，原生待核对记录清理，无第二次开档。另用 CC Switch 本地 Qwen 核对真实连接、首条讲解、键盘焦点及强退重开。只有测试连接与首条的两次模型请求，重开零补发。两组独立记录，不计作 AFSIM 推演通过。[桌面组合故障](.cache/qa/commercial-2026-12-11/unified-after-startup-reload/native-startup-receipt-verified.log) · [真实本地模型](.cache/qa/commercial-2026-12-11/unified-after-startup-reload/qwen-first/result.json)

从启动重载修复后的源码重新构建，统一验收 **89 组通过、零失败、零未运行**。三浏览器各完成 66 次推进到第 67 条，跨库导入、重复拒绝、末条及冷恢复均通过。Linux 源码桌面、双后端和按手册操作也一并覆盖。全目录、真实模型和桌面组合故障另列，不计入 89 组。未发布正式镜像或安装包。[逐项统一报告](.cache/qa/commercial-2026-12-11/unified-after-startup-reload/run/summary.md) · [本轮验收报告](.cache/qa/commercial-2026-12-11/unified-after-startup-reload/report-zh.md)

### 2026-12-11 启动重载不丢待核对记录（U01、U05、U06、U10、U12）

Chromium 旧版实测在标签页存储不可用、开档成功但回执没收到时，将待核对定位记录在网址片段。入口脚本与样式返回 404 后，原「重新载入页面」链接会清掉片段。修复改为重载完整地址，不重发写入。独立重载脚本也读不到时，显示浏览器刷新或桌面重开说明，不显示会清掉原地址的链接。[修复前回执](.cache/qa/commercial-2026-12-11/startup-reload-receipt/baseline/chromium/browser.log)

Chromium、Firefox、Linux WebKit 各验证固定史料和公开文书开档、两种备份导入，以及两笔删除结果，均只读找回并保持检查点。三组已纳入统一验收回执判据。真实 Linux Electron 也在工作台路径保留片段的情况下恢复同一档案第 2 条，零写入。桌面仍校验发送窗口、主帧及完整文档地址，仅不把片段当作另一个文档。修改路径、查询参数、非主帧或非本窗口仍被拒绝。真实 Linux Compose 的 7 项通过，包含 Nginx 从站点根路径返回独立重载脚本和带片段的深层收藏恢复。60 项报告与界面测试、构建和类型检查通过。[专项报告](.cache/qa/commercial-2026-12-11/startup-reload-receipt/report-zh.md)

### 2026-12-11 Docker 收藏链接恢复及桌面资源回归（U02、U07、U10）

在真实 Core 网关上复现深层收藏链接始终停在「正在载入工作台」。页面虽返回 200，旧前端却把主脚本请求发到深层路径，网关以 `text/html` 返回入口页，手动重新载入仍失败。Docker 网页产物改从站点根路径定位脚本、样式和图标，Electron 仍从本地入口旁加载。U10 增加了同源收藏链接冷恢复的按键、预期和旧版首页绕行办法。[修复前回执](.cache/qa/commercial-2026-12-11/docker-nested-reader/baseline-result.json)

用当前网页构建叠加隔离的真实 Core 和 Linux Compose，4 项端口及 3 项浏览器流程均通过。后端晚就绪时，三浏览器按键重查状态和目录，不建档。明确打开和前进各写一次。重启同一服务并复用原卷后，三浏览器重开或普通刷新收藏链接，均回到同一档案第 2 条，零写入且检查点不变。真实 Linux Electron 的 `file://` 图标、强退重开和全屏阅读也通过。此组单列，未重建或发布正式镜像，未运行 AFSIM。[七项 Docker 回执](.cache/qa/commercial-2026-12-11/docker-nested-reader/compose-after-settle/result.json) · [Linux 桌面回执](.cache/qa/commercial-2026-12-11/docker-nested-reader/desktop-result.json)

同一源码的普通前端构建在三浏览器复测手册里的开档、预览、导出、独立库导入、冷启动及清理测试副本。两边检查点不变，清理不影响源档。[手册走查](.cache/qa/commercial-2026-12-11/docker-nested-reader/guide/result.json) · [专项报告](.cache/qa/commercial-2026-12-11/docker-nested-reader/report-zh.md)

### 2026-12-11 Linux 装包、坏包回退及原生恢复专项（U05–U07、F09、F10、F12、F13）

以 89 组联合验收的前端和已核验冻结后端制作私有阅读验收包，关闭原生运行时并排除仿真适配目录。独立解包确认安装文件内 34 个前端文件与当前构建一致，943 个史料数据及语料文件与冻结候选一致。测试只改动隔离用户目录。

用现有旧 AppImage 完成实际升级。等长度坏包有、无校验文件均拒绝，旧安装五项文件不变，旧版仍只读恢复第 2 条。正常更换后保留存档、最近选择、加密设置和原密钥，冷开零写入。原生备份取消、另存、明确覆盖和第 67 条重导通过。另验端口占用、存档目录暂不可达、渲染进程单独退出、导入及删除回执冷恢复、实际窗口缩放和中文长临时路径。此组单列，不计入 89 组，也不证明正式交付包或 AFSIM 运行通过。[安装版专项报告](.cache/qa/commercial-2026-12-11/installed-reader-current/report-zh.md)

### 2026-12-11 阅读与存档流程联合回归及真实本地 Qwen（U01–U09、U11–U13）

以当前构建运行 `--profile full --desktop --multiprocess --archival-regressions`，**89 组通过、0 失败、0 未运行**。保留上轮 84 个用例，新增预览错送、返回位置、冷重开、后台状态和翻页恢复五组。三浏览器各读完 67 条，共 198 次推进，核对末条备份、跨库导入、重复拒绝和冷恢复均通过。Linux 源码桌面退出、强退、后端重连、导入与删除核对、快捷键及双后端冲突专项通过。[逐项联合报告](.cache/qa/commercial-2026-12-11/unified-after-readback-hardening/run/summary.md) · [用例对比](.cache/qa/commercial-2026-12-11/unified-after-readback-hardening/matrix-comparison.json)

另以 CC Switch 的本地 `qwen3.8-flash-next-iq3_s` 实测空库连接与首条讲解、取消回执丢失后明确重试、问答复盘及出处往返。三种流程强退重开均未补发模型。画面外瓦片处理、真实满盘导入错回执、备份等待约 61 秒仍完成本机校验分别单列，不计入 89 组。未更新正式安装，也未执行 AFSIM 实际多路径点动作或完整推演。[真实模型和补充专项](.cache/qa/commercial-2026-12-11/unified-after-readback-hardening/report-zh.md)

### 2026-12-11 翻页恢复保留原史料与键盘重试（U02、U04、U12、F02、F03、F07）

Chromium 在固定史料和公开文书分别复现两类错误。翻页真实保存后，读到另一登记的回复会误关闭工作台。翻页成功回复缺封存条目索引时，旧版会采用该结果并丢掉查找入口。修复后直达回执和只读核对都要与原登记、封存条目及本文相符。核对失败留在旧位置，保留查找和按 Enter 重试，不重新提交翻页。真实同编号重登记仍需明确打开。

Chromium、Firefox 和 Linux WebKit 各通过两类故障、错误正文、重试焦点和真实重登记，冷启动检查点保持不变。真实 Linux 源码桌面后端退出重启后回复残缺，保留第 1 条画面。只读重试找回保存的第 2 条，手动继续才到第 3 条。Chromium 公开文书夹具从第 1 条读完 12 条，末条确认丢失也找回完结状态。66 项报告与并发自检、21 项界面契约及类型和构建通过。纳入统一验收，本轮不计为 AFSIM 推演通过。[专项报告](.cache/qa/commercial-2026-12-11/advance-recovery-binding/report-zh.md)

同一候选构建在三浏览器各读完固定史料 67 条，共 198 次推进，末条备份及冷重开通过。另按说明书复验双库交接及恢复，目标副本清理不影响源档。默认前端产物与测试候选的 34 个文件逐字节一致。本轮未执行完整发布矩阵。[完整阅读回执](.cache/qa/commercial-2026-12-11/advance-recovery-binding/complete-candidate/result.json) · [手册走查](.cache/qa/commercial-2026-12-11/advance-recovery-binding/guide/result.json)

### 2026-12-11 后台状态带正确编号也须核对原登记（U02、U06、F07、F09、F10）

Chromium 旧版在固定史料及公开文书中收到同编号、不同登记的后台状态时误退出阅读。修复后另以原登记只读核对。收到错送状态、空登记或核对接口 503 不退出，保留第 4 条预览和原保存条号。真实替换返回 409，明确重新打开后才采用新登记。删除结果核对收到同编号但错登记的响应也保留待核对状态，不重发删除。

Chromium、Firefox、Linux WebKit 均通过新专项和删除核对、刷新状态、删除回执及公开文书取消回归。Chromium 另复测暂停后端约 13 秒后只读找回固定史料末条，第 8 条冷重开无写入。65 项报告与并发自检、21 项回放界面契约和前端类型、构建通过。新专项纳入统一验收，本轮未运行完整发布矩阵。[复现与回执](.cache/qa/commercial-2026-12-11/progress-registration/report-zh.md)

### 2026-12-11 冷重开及桌面重连核对原档案登记（U07、F04、F10、F12）

同一封存版的另一份响应可让旧版浏览器误报同编号换档，也能让实际重启后端的 Linux 桌面退出原工作台。修复后用原存档登记进行独立只读核对。没有核对成功时保留选择或已打开的画面，不认定档案替换。真实更换登记仍需用户明确打开。手动从列表选择新档后，迟到的二次核对不得覆盖新选择。

Chromium、Firefox 和 Linux WebKit 验证固定史料与公开文书、缺登记的旧回复、迟到回复、真实换档及冷恢复无额外写入。实际终止 Linux 源码桌面管理的后端后，错误快照不关档，按**重试读取存档**恢复已保存的第 2 条，不再次提交翻页，两份检查点和最近选择不变。另通过残缺快照、最近选择和冷恢复边界回归。64 项报告与并发自检、21 项界面契约、类型检查与生产构建通过。新浏览器专项纳入统一验收，本轮未重跑完整发布矩阵。[专项报告](.cache/qa/commercial-2026-12-11/restore-registration/report-zh.md)

### 2026-12-11 返回已保存位置时拒绝错送的登记（U02、U04、U11、F07、F08）

在固定史料与公开文书分别注入错送的位置响应和完整快照，Chromium 旧版四次都误退阅读。修复后原文、出处、保存位置和键盘重试保留。已验证的登记不会被缺字段的快照清掉。真实重新登记由独立只读查询确认后才退出，手动重新打开可读新登记。Chromium、Firefox、Linux WebKit 均通过，公开文书还能按原按钮返回复盘并恢复焦点。冷重开无额外写入或检查点变化。[专项报告](.cache/qa/commercial-2026-12-11/archive-return-identity/report-zh.md)

相同构建下三个浏览器通过复盘及问答出处往返和四组相邻档案回归。Chromium 另完成固定史料从第 1 条连续到第 67 条、末条禁用推进、紧凑备份校验和后端冷重开。63 项报告与并发自检、21 项界面契约、前端类型检查和构建通过。新增 `archive-return-identity` 纳入统一回归，本轮未重跑全部项目或实际推演。[出处往返](.cache/qa/commercial-2026-12-11/archive-return-identity/review-source/result.json) · [完整固定史料回执](.cache/qa/commercial-2026-12-11/archive-return-identity/complete-reader/result.json)

### 2026-12-11 史料预览错送时保留正文和阅读位置（U02、F07、F08）

在 Chromium 对固定史料和公开文书各打开第 3 条预览，然后请求第 4 条。将另一份同封存版、正文相同但登记不同的真实成功响应交给当前窗口。旧版没有核对原登记便退出工作台。修复后保留第 3 条预览、原出处与顶部保存条号，允许重新选条。发现另一登记时使用只读接口核对原登记。核对失败不关闭当前档案，模型讲解或固定正文不会因响应错送被替换。只有后端确认已替换时才退出旧档，读者可明确打开新登记。[专项报告](.cache/qa/commercial-2026-12-11/archive-preview-identity/report-zh.md)

Chromium、Firefox、Linux WebKit 均通过新专项与四组相邻回归。另按说明书在三种浏览器走查固定史料、备份迁移、独立冷重开及清理测试副本。源库和目标库冷开均为第 2 条，无额外写入，原检查点不变。62 项报告与并发自检、21 项回放界面契约、前端类型检查和生产构建通过。新专项纳入后续统一验收，本轮没有执行全套统一入口。[专项回执](.cache/qa/commercial-2026-12-11/archive-preview-identity/verified-guarded/result.json) · [手册走查](.cache/qa/commercial-2026-12-11/archive-preview-identity/guide/result.json)

### 2026-12-11 地图离线切换及错误提示按当前画面判断（U03、F07、F11）

旧版在 Chromium 先加载地图，再用键盘平移六次。新画面的 8 个请求全部失败，可见的已加载瓦片为 0，但画面外缓存的 8 块仍阻止地图自动离线。另一条路径中，平移回正常区域后还缓存着 4 块画面外的失败瓦片，旧版仍显示载入错误。修复后只统计与当前画面相交的瓦片，移动结束后重新核对，暂时离线也不覆盖保存的图层偏好。

Chromium、Firefox、Linux WebKit 分别复验两个缺陷、整图失败、持续等待、部分可见、迟到瓦片、键盘恢复和宽屏预览不被遮挡。首页地图覆盖 390、1024、1440 像素，共 9 组。Linux 源码桌面通过实际键盘进入和退出全屏、延迟及拒绝、强退与正常退出后的只读恢复。浏览器专项均无额外写入或未处理页面异常，冷开仍在原条目。55 项固定阅读自检、21 项回放界面检查、前端类型检查和生产构建通过。瓦片响应为可控模拟，未验收真实图源或 AFSIM，未更新正式安装。[专项报告](.cache/qa/commercial-2026-12-11/map-viewport-fallback/report-zh.md)

### 2026-12-11 同一档案的导入成功及失败回执绑定（U05、U12、F03、F09）

用真实不可写入的满盘目标复现第一笔失败，再释放空间并真实提交第二笔。旧版在错收同一编号的旧 507 时仍认定本次未导入。另用已删除的旧登记成功回执，复现尝试打开旧登记并丢失本次核对入口。修复后，史料档案的直接成功回执和明确存储失败均标明本次请求，不能只凭档案编号和封存摘要认定为当前结果。不匹配时不打开旧登记、不重传，保留只读核对入口。

Chromium、Firefox、Linux WebKit 分别连源码和冻结后端验证两条分支。刷新同一标签页后，只读查到本次写入，打开正确登记并在冷启动后保持第 2 条，原文件字节和其他档案不变。同一修复兼容直接成功回执缺请求号但只读回执可核对的较早后端。公开文书实际满盘、Linux 源码桌面强退后恢复、三浏览器回执顺序和原手册流程另通过。80 项定向单测、前端类型检查和生产构建通过。[复验报告](.cache/qa/commercial-2026-12-11/archive-import-request-binding/report-zh.md)

### 2026-12-11 区分下载无数据与本机校验（U05、U12、F03、F09）

旧版在真正的 29,139,422 字节长档案完整接收后，若本机校验尚未结束，下载阶段的 60 秒计时仍会触发。Chromium 中暂停正常的本地哈希计算并实际等待 61 秒，释放后出现「超过 60 秒未收到数据」，没有下载。新版收齐响应后停止下载计时并显示「正在校验备份完整性」，完整性校验仍是保存的前置条件，用户仍可取消。用冻结后端重复实际 61 秒流程，完成后只保存一份文件，大小和摘要都与响应一致。[旧版真实等待](.cache/qa/commercial-2026-12-11/archive-export-verification/baseline-real-minute-v2/result.json) · [修复后真实等待](.cache/qa/commercial-2026-12-11/archive-export-verification/verified-real-minute-frozen/result.json)

三浏览器另验已经接收 2 MiB 后确实不再收到数据的流程，触发传输计时仍不下载半文件。校验期间键盘取消恢复阅读操作的焦点，校验期间换档也不会在另一份档案上保存旧文件。Chromium 实际传输 343,444,918 字节展开格式，验证先断线、再接收 2 MiB 后取消，二者均不生成文件。手动重试落盘摘要一致，冷启动保持第 67 条。Linux 源码桌面另验证原生取消、拒绝覆盖、手动替换和重导。55 项验收报告单测、21 项界面契约、类型检查及生产构建通过。[专项报告](.cache/qa/commercial-2026-12-11/archive-export-verification/report-zh.md)

### 2026-12-11 删除失败回执与本次请求的绑定（U06、U12、F03、F09）

真实目录不可写时，首次删除返回 500 且文件仍在。恢复权限后，第二次删除已实际成功，验收程序却把第一笔失败响应送给前端。旧版 Chromium 接受同一档案的旧回执，错误显示「战局已保留」，并开放再次确认。现由后端在明确的存储拒绝中返回存档编号与删除请求号。新版前端只有在两者与本次提交一致时，才允许按确认按钮重试。旧版无请求号或跨次的拒绝先标记为待核对，不自动重删。[基线](.cache/qa/commercial-2026-12-11/delete-rejection-binding/baseline-verified/result.json)

三浏览器分别连源码和冻结后端验证只读目录、旧格式失败和同档案旧回执。旧格式失败走只读检测，确认原档仍在。迟到失败之后刷新同一标签页，待核对仍在。核对目标获得匹配的 404 后移除原行，不再提交删除。另一份档案逐字节未改，冷启动列表只恢复未删档案。另复测成功回执错配、手册原流程、Linux 桌面删除回执冷恢复和报告契约。60 项定向单测、前端类型检查与生产构建通过。[分项验收](.cache/qa/commercial-2026-12-11/delete-rejection-binding/report-zh.md)

### 2026-12-11 模型配置在本机磁盘写满时的恢复（U08、U12、F03、F10）

旧版首存会先创建本机密钥的正式路径，再写入密钥内容。在可用空间真实为零的独立 8 MiB tmpfs 上，旧版留下零字节文件。即使释放空间，手动再按**保存配置**也仍返回 503。当前版本先写入并同步私有暂存密钥，成功后才发布。不同项目共享同一密钥时也有独立的创建锁。若之前从未保存过配置，可在明确保存时恢复符合权限和身份要求的旧空密钥占位。已有加密配置而密钥为空时，不替换任何文件。[真实满盘基线](.cache/qa/commercial-2026-12-11/model-settings-disk-full/baseline/result.json)

用 Chromium、Firefox 和 Linux WebKit，对源码和冻结后端各复验首次保存满盘及更新时满盘。写失败返回有明确空间提示的类型化 503，当前配置和修订号不变，保留设置草稿。首次保存不产生正式密钥或配置文件，已有设置和密钥逐字节保留。释放空间后直接按原按钮成功，冷启动保留修订后的配置且不回显密钥。另用真实满盘重跑旧空密钥场景。三浏览器对模糊网关回执继续使用只读核对。冻结双后端也通过过期修订拒绝、锁竞争、手动重试和冷重开。25 项定向单测通过。[分项验收](.cache/qa/commercial-2026-12-11/model-settings-disk-full/report-zh.md)

源码桌面另实测 CC Switch 本地模型的保存、连接和公开文书首条讲解。强退后原存档只读恢复且零追加模型调用。这个独立真实连接用例并非在满盘情况下执行。[真实连接与冷恢复](.cache/qa/commercial-2026-12-11/model-settings-disk-full/live-local-settings/result.json)

### 2026-12-11 Linux 原生备份的迟报写入错误（U05、U12、F09、F12）

以前的 Linux 保存流程只等待目标卷复制完成，便发布新备份或替换旧文件。存储可能在同步阶段才报告空间不足或 I/O 错误。现先同步目标卷上的暂存文件，再发布最终路径。若目录同步在发布后失败，单独显示「备份已保存，存储同步未确认」，保留已经出现的文件。此阶段不回滚，也不提示用户直接再次覆盖。[Linux 文件与目录同步语义](https://www.man7.org/linux/man-pages/man2/fsync.2.html)

在隔离源码桌面的真实原生对话框中注入同步错误。旧版会跳过注入点并替换旧备份。新版在暂存文件同步时报 `ENOSPC` 时保留旧备份及其 `0400` 权限，首次保存报 `EIO` 时不发布目标文件，目录同步 `EIO` 时保留完整备份并给出独立提示。另选新位置手动保存成功，摘要和 29,139,422 字节导出一致。全程不改变第 67 条检查点，不留暂存残件。复验目标卷不支持硬链接的兼容路径后，新建成功且同时出现的其他文件未被覆盖。[旧行为](.cache/qa/commercial-2026-12-11/native-backup-sync/baseline/result.json) · [修复回执](.cache/qa/commercial-2026-12-11/native-backup-sync/final-source/result.json) · [无硬链接](.cache/qa/commercial-2026-12-11/native-backup-sync/no-hardlink.log)

复现使用 `python -m tools.qa.desktop_exit_lifecycle <证据目录> --export-sync-mode verify --native-export-source <固定史料测试检查点>`。同步迟报是测试注入，不作为真实故障盘、断电或拔盘验证。61 项报告与备份发布单测，以及 Electron 分支和 5 项暂存清理检查通过。

新 AppImage 隔离安装后，用 12 MiB 专用 tmpfs 复测实际目标卷写满，旧备份不变，扩容后显式重试才替换。另在安装版的保存对话框和覆盖确认阶段强退，两次都保住原档、清理暂存且不自动再导出。源码桌面补验目标卷已写入 1 MiB 的中断点。将安装版手动重试生成的同一备份交给三种浏览器，各自导入并冷重开，保留第 67 条并拒绝重复导入。[逐项回执](.cache/qa/commercial-2026-12-11/native-backup-sync/report-zh.md)

### 2026-12-11 手册跨库交接、异常恢复与 Linux 升级复验（U01–U13）

扩展中文手册的按钮索引、只读版本对照和跨库交接。Chromium、Firefox、Linux WebKit 三种环境都从第 5 条预览导出第 2 条的真实备份。目标预览取消不建档，确认后拦截重复导入。两边独立冷启动均在第 2 条，零写入且检查点字节不变。确认删除只移除目标副本，源库重新打开不写入。手册回执已接入统一验收判据，这次只复测手册和相关专项，未重跑整个统一矩阵。[走查回执](.cache/qa/commercial-2026-12-11/manual-button-acceptance/guide-contract/result.json)

三浏览器分别逐条完成 67 条档案，核对了 66 次推进、最后一次键盘焦点、导出和冷启动零写入。将末条备份导入独立目标库，拒绝重复导入，目标后端重启仍在第 67 条。另在第 67 条原子替换前强制停止隔离后端，重开仍是第 66 条且原文件不变，只在人工重试后到达第 67 条。真实 Docker Core 端口和 API 晚就绪专项、Linux 原生快捷键、三浏览器进度读取消与真实 503 的区分均通过。[逐条阅读](.cache/qa/commercial-2026-12-11/manual-button-acceptance/all-entries-ui/result.json) · [末条迁移](.cache/qa/commercial-2026-12-11/manual-button-acceptance/terminal-transfer/result.json) · [末条写入故障](.cache/qa/commercial-2026-12-11/manual-button-acceptance/last-checkpoint/result.json) · [Docker Core](.cache/qa/commercial-2026-12-11/manual-button-acceptance/docker-core/result.json)

U07 升级时，旧安装器会接受内部损坏但总长度不变的 AppImage 并覆盖可运行旧版。当前构建发布 `.AppImage.sha256`，安装器在替换前核对暂存包，有校验值时检查全部文件字节。旧包可用系统 `unsquashfs` 做内部文件读取检查。实测有、无校验文件的两种坏包路径均拒绝，五个已安装文件不变，旧版仍冷开第 2 条，零写入。随后用正常包升级，保留加密配置、原档和选项，手动推进才到第 3 条。[旧版本复现](.cache/qa/commercial-2026-12-11/appimage-integrity/baseline-result.json) · [真实包升级回执](.cache/qa/commercial-2026-12-11/manual-button-acceptance/upgrade/result.json)

以新构建的包内冻结后端复测 CC Switch 本地 `qwen3.8-flash-next-iq3_s`。真实连接与公开文书首条讲解、另一次档内问答和复盘及两个出处返回均通过。隔离桌面强退重开后零追加模型调用，检查点不变。55 项验收报告契约测试、31 项 Linux 安装与构建回归通过。未替换正式安装，未执行 AFSIM 或多路径点军事动作。[首条讲解](.cache/qa/commercial-2026-12-11/manual-button-acceptance/live-public-document/result.json) · [问答与复盘](.cache/qa/commercial-2026-12-11/manual-button-acceptance/live-qa-review-v2/result.json)

### 2026-12-11 中文手册逐键走查及末条备份（U01–U12）

补齐了全程读完、按可见状态决定下一步，以及底图、开档、导出和核对按钮的用法。三浏览器走查新增三条硬性判据。视图停在第 5 条预览时，导出并在目标库恢复的仍是第 2 条。目标库已存在同编号时预览可以读取，但确认按钮不可用。用键盘从已保存标签进入编号搜索框，以大写编号仍能找到准确存档。删除只移除测试目标库副本，源库冷启后条号和原文件字节不变。

另将版本 1.4.0 从第 1 条逐条读到第 67 条。Chromium、Firefox 和 Linux WebKit 各推进 66 次，不缺条、不跳条。末条显示已读完，下载备份分别通过校验。完全重启源库与目标库后均回到第 67 条，恢复零写入。Linux 源码桌面实际快捷键、真实 Docker Core 镜像的端口与启动延迟均复测。CC Switch 对应的本地 Qwen 完成连接测试、首条讲解、公开文书问答、复盘与出处跳转。强退后只读恢复，未重发模型请求。此次没有替换正式安装，也没有执行 AFSIM。

若另有进程正重建 `frontend/dist`，可在构建结束后复制一份稳定的静态产物，用下方 `--frontend` 指向副本。一次并行走查在 Firefox 冷重开时停在载入工作台，与另一次构建有时间重叠；该次缺少资源请求记录，不判定生产缺陷。使用独立静态副本后，三个浏览器全部通过。

```bash
python -m tools.qa.user_guide_walkthrough --frontend frontend/dist --out .cache/qa/manual-walkthrough
python -m tools.qa.full_fixed_reader_browser --out .cache/qa/manual-complete-reader --complete-reader --engines chromium firefox webkit
```

三浏览器还各验证了 343,444,918 字节展开文件在实际收到 2 MiB 后的两条分支。一次由测试服务切断响应，另一次用键盘按**取消导出**。两次均未出现下载文件，取消后焦点回到**阅读操作**。手动重试各下载且校验一份完整文件。大文件按上限被导入窗口在上传前拒绝。三份原存档都未变，重启保持末条。

本轮重新构建前端，并按 `--profile full --desktop --multiprocess --archival-regressions --jobs 4` 运行与上轮相同的 83 个用例编号，**83 通过、0 失败、0 未运行**。回执在 `.cache/qa/commercial-2026-12-11/manual-followup/unified/summary.md`，手册和真实模型、Docker 专项的对照在同目录的 `report-zh.md`。旧版全量报告的一次 Linux WebKit 导出身份断言未通过保留原记录。本轮专项和统一回归的导出组通过，但目前只新增了失败阶段、页面异常及失败传输诊断，未确认旧失败根因。

2026-12-10 将备份编码、双窗问答拒绝与状态失联取消纳入统一入口，同时将回执判定自检设为验收项。统一首轮 45 组全部执行，42 组通过，3 组浏览器用例未通过。其余用例包含三浏览器各 66 次固定史料推进、末条备份冷重开、双后端、桌面及后端强退恢复。保留首跑数据。对失败项分别调整测试时序和隔离方式，存档恢复等目标及断言不变。三浏览器定向复测均通过，另有 18 项最新验收入口自检通过。状态失联脚本此前会先打开未带隔离后端参数的页面，诊断确认 WebKit 异常来自该旧页请求默认 8700 端口，修正后只会连接隔离后端。详情见 `.cache/qa/commercial-2026-12-10/unified-with-encoding-and-annotation/summary.md`。复测未将首轮失败改写为统一全绿。

修正验收脚本后重新构建前端并运行同一套 45 组，45 组通过，0 失败，0 未运行。逐项比对确认没有移除或跳过首轮用例，三组此前未通过的恢复记录、出处预览和状态失联取消均在本次完整运行中通过。Chromium、Firefox 和 Linux WebKit 各完成 66 次固定史料推进、末条下载、紧凑备份往返和冷重开，始终保留第 67 条。公开文书离线夹具读完 12 条。双后端回执、Linux 源码桌面强退及从原档只读找回已保存问答和复盘均通过。正式回执见 `.cache/qa/commercial-2026-12-10/unified-after-harness-repairs/summary.md`，首轮未通过记录仍保留。本次未调用真实模型、重新打包或验证多路径点执行。

同日保留原 45 组，并加入读取异常冷重开、两组出处核对、两组源码桌面选择与检查点恢复。当前源码使用 `--jobs 1` 全部执行 50 组，首轮 46 组通过、4 组双后端超时、无跳过。三浏览器各读完 67 条并冷重开，5 组源码桌面用例全部通过。使用相同前端产物定向复测，首次打开、翻页、删除先通过。大档案导入在稳定测试环境、改用应用自带离线底图后通过原回执断言，29,139,422 字节备份仅上传一次，强退前落盘，冷启动找回第 67 条且未重传。首轮与复测结果分别保留，见 `.cache/qa/commercial-2026-12-10/unified-current/summary.md`。本轮未运行真实模型、安装包或 M05。

模型设置和原生滚动区修复后，从同一份当前源码构建重新运行全部既有用例，并增加坏档告警专项。`--profile full --desktop --multiprocess --archival-regressions --jobs 2` 首轮 51 组通过，0 失败、0 跳过。另在最新 AppImage 上分开运行真实 Qwen 的完成、强退恢复、正文中断后停止和明确重试，见 R01、R02。固定档案验收与真实模型回执在 `.cache/qa/commercial-2026-12-10/unified-post-native-settings/summary.md`。没有执行 AFSIM 或实际多点军事动作。

纳入手册走查和双后端模型设置后，保留原 51 组并运行新增两组。统一首轮 53 组执行，51 组通过、2 组未通过、无跳过。两个新增用例均通过。Firefox 恢复记录的验收脚本曾等待一个没有终态事件的网络请求，改以页面实际读完进度响应作为信号。底图部分可用用例曾只成功返回到达顺序中的第一块瓦片，改用固定交错列分布模拟同一视口同时有成功和失败瓦片。两组修复验收脚本后，在 Chromium、Firefox 和 Linux WebKit 分别通过原判据，保留首轮失败状态。证据见 `.cache/qa/commercial-2026-12-10/unified-with-model-configuration/`。

统一运行结束后另修复公开文书生成仍使用旧进程配置的问题。旧行为在首条、后续翻页、问答和复盘的隔离调用点均读到旧模型。新工作在调用模型前核对已保存配置，读取失败不发起调用，也不影响只读档案和已保存结果。新增专项已纳入 `--archival-regressions`。修复后 36 项定向用例、离线 12 条完整阅读和源码桌面真实 Qwen 首条讲解及强退冷恢复通过。未把最后修复的定向通过计作重新跑完统一全量，也未重打包。[统一与专项记录](.cache/qa/commercial-2026-12-10/unified-with-model-configuration/summary.md)

模型配置同步和首页可用性修复后，以 `--profile full --desktop --multiprocess --archival-regressions --jobs 3` 重跑统一入口。保留先前 53 组，加入文书生成刷新与首页恢复，**55 组通过、0 失败、0 未运行**。上一轮未通过的 Firefox 恢复记录与部分底图用例也在这次完整运行中通过。三浏览器各完成 67 条固定史料、末条紧凑备份及冷重开，离线公开文书完整读到第 12 条，桌面强退与出处恢复也在同轮通过。没有运行真实模型或 AFSIM。逐项结果见 `.cache/qa/commercial-2026-12-10/unified-after-documentary-readiness/run/summary.md`。

到达工作台后的键盘焦点修复是在上述 55 组运行之后合并。使用 `--profile full --desktop --multiprocess --archival-regressions --jobs 3` 从当前源码重新构建，56 组全部通过，0 失败、0 未运行。原有 55 组完整保留，只增加键盘开档、返回、重开和弹窗保护。三浏览器按手册操作，并各读完 67 条固定史料，备份往返和冷重开保留末条。12 条公开文书离线夹具和 Linux 源码桌面恢复也通过。汇总见 `.cache/qa/commercial-2026-12-10/unified-after-archive-focus/summary.md`。独立 AppImage 与真实 Qwen 结果不计入这 56 组，未执行 AFSIM 或多点军事动作。

### 2026-12-10 键盘开档与重开后的焦点（F05、F11）

旧版用键盘新开或从存档列表手动重开固定史料后，焦点落回页面正文。修复后，主动打开或返回固定史料、公开文书阅读工作台时，焦点在没有其他控件接收的情况下落到当前条目摘要。摘要包含条号和已知日期，接续按 Tab 可到已启用的下一事件按钮；按 Enter 不会在摘要上触发翻页。打开存档期间若主动打开设置弹窗，后台完成不能抢走弹窗焦点。

源码首轮通过前端类型检查、构建及三浏览器在 390 和 1440 像素下的六组定向复测。实测首次开档、第 2 条手动重开、返回当前档案和弹窗保护。每组只有首次开档和一次明确翻页两次写请求，其余操作不写档。另从同一构建执行手册三浏览器走查并通过。证据见 `.cache/qa/commercial-2026-12-10/archive-open-focus/summary.md`。

随后重建并隔离安装 Linux AppImage。使用旧包在 960×780 的原生窗口重现三处焦点回到正文。新包在 960×780 和 1440×900 的原生窗口均通过，Electron 无障碍树可读取摘要的组角色、条号和日期。Tab 到下一事件，弹窗焦点不受后台开档影响，正常关闭并启动新包内后端后保留第 2 条，存档字节不变、零冷启动写入。两次实际提取的阅读载荷各 945 个文件，以构建产物为基准无差异。另按 U08、U04、U07 使用 CC Switch 本地 `qwen3.8-flash-next-iq3_s` 测试连接、生成《受降总览》`1.4.0` 首条和强退重开。首条焦点正确，重开可见原讲解，未补发模型请求或写入。75 项定向回归通过。证据见 `.cache/qa/commercial-2026-12-10/linux-archive-focus-candidate/summary.md`。没有替换日常安装和存档，未检查系统屏幕阅读器的语音输出，不涉及 AFSIM 或多点军事动作。

### 2026-12-10 首页选档和选择版本的键盘路径（F05、F11）

旧版从首页开始按 Tab 会先进入七个地图焦点位置，窄屏上大部分被想定窗口遮住。按「阅读固定史料」进入确认页或按「返回选择」，焦点都会丢回正文。修复后，窗口展开时窄屏 Tab 跳过背景地图，收起后可用键盘访问地图。宽屏保持可访问，地图持有焦点时缩窄会把焦点交给可见窗口标题。进入固定史料确认页后，焦点在标题，返回选择则回到原阅读按钮。

Chromium、Firefox、Linux WebKit 各通过 390 和 1440 像素测试。用实际 Tab 和方向键将档案从默认的 `2.3.26` 改为 `2.3.25`，返回再进入仍保留搜索、档案和版号。正式确认前零写入，实际提交及保存均使用 `2.3.25`；此后只有一次明确翻页写入。「重开、返回和弹窗焦点保护」继续通过。另在 1440×900 的 Linux 源码 Electron 实际窗口复测选版到重开并正常退出，桌面管理的独立后端随之退出。25 项验收报告单测通过。复现入口是 `tools.qa.archive_open_focus`，回执和旧版基线见 `.cache/qa/commercial-2026-12-10/archive-launch-tab/summary.md`。本次未更新安装包、未测系统输入法或屏幕阅读器语音。

本轮当时另记录了宽屏首页底图提示重叠。阻断在线瓦片后，Chromium 在 1024×900 与 1440×900 下，右下「地理总览」覆盖底图错误提示及部分「仅显示离线轮廓」文字。按钮中央仍可点击，属于文字可读性缺陷。基线回执与截图在 `.cache/qa/commercial-2026-12-10/archive-launch-tab/map-label-overlap/`，后续修复见下节。

同日从当前源码重建并重复运行原有 56 组，首轮 55 通过、1 失败、0 未运行。首页全程按键及手册走查通过，三浏览器各读完 67 条，备份和冷重开保留末条；12 条公开文书夹具和 Linux 桌面退出恢复通过。失败组的 Firefox 在准备阶段点击「已保存战局」后档案按钮不可见，未进入该子场景的回执故障注入。用同一构建独立复测三浏览器通过，上一版 Firefox 对照也通过，新旧各六次的启动点击诊断均未复现。另补充首次点击目标、标签状态和失败截图的采集，三浏览器带诊断复测通过。首轮未改写为全绿，未判定偶发问题已修复。见 `.cache/qa/commercial-2026-12-10/unified-after-launch-tab/summary.md`。

### 2026-12-10 首页底图提示、键盘离线切换和恢复（F07、F11）

「地理总览」和底图提示已放进同一个地图区域的不同排。窄一些的窗口先收起想定面板，再显示完整状态及离线按钮，避免被前景面板裁掉。宽屏仍可直接操作，状态放在面板右侧。有焦点的状态按钮因缩窄而隐藏时，焦点交给想定面板标题。在线恢复使按钮消失时，焦点回到地图。

使用同一断言在旧前端重现 1024 像素叠字，修复后 Chromium、Firefox、Linux WebKit 在 390、1024、1440 像素共九组通过。测试模拟瓦片加载失败和恢复，核对提示、归属和面板无重叠、按钮可命中和恢复焦点，未创建档案或发送档案写请求。另在 1024×900 和 1440×900 的 Linux 源码 Electron 实际窗口通过，后者原生缩窄和放宽也通过。两组均正常退出，独立后端随之退出。本轮未更新 AppImage。复现入口为 `tools.qa.launch_map_notices`，回执及截图见 `.cache/qa/commercial-2026-12-10/launch-map-notices/summary.md`。

以底图修复后的前端快照重跑，原 56 组保留，新增首页地图提示，57 组通过、0 失败、0 未运行。此前 Firefox 偶然失败的回执恢复组在该次运行通过。另用同一快照在源码桌面用 CC Switch 本地模型生成首条公开文书讲解，强退并重开后原检查点不变、零重发。该完整结果不包含随后单独修复的存档标签。逐项证据见 `.cache/qa/commercial-2026-12-10/unified-after-launch-map-final/summary.md`。

### 2026-12-10 资料目录加载期间的「已保存战局」点击（F05、F11）

延迟真实战役目录响应，先在标签上按下鼠标，等目录进入页面后才在原坐标松开。旧版 Firefox 1200、1440 像素的窗口上移 92.75 像素，松开时点击没有落到原标签。此路径与上一轮偶发问题相符，上一轮缺少点击落点记录，不能确认是同一次原因。固定资料选择页位置后，前一个目录标签显示两位计数还会水平推移约 5.55 像素，390 像素视口的标签左缘仍可漏点。给标签计数预留宽度后，Chromium、Firefox、Linux WebKit 在 390、1200、1440 像素共九组横纵位移均为零，第一次真实点击就能打开已保存战局列表，随后可打开原档第 1 条。未发出档案写请求，原检查点字节不变。

用最新前端另跑三引擎首页底图、键盘开档和导入及首条回执的定向复测，全部通过。27 项报告自检通过。复现入口为 `tools.qa.saved_tab_startup`，已加入下一轮完整验收。旧版指针事件、失败断言、最新专项回执见 `.cache/qa/commercial-2026-12-10/saved-tab-stability/summary.md`。

另用隔离 X11 的原生鼠标在 Linux 源码 Electron 实际窗口复验点击竞态。仅修复纵向移动的前端在 1200×900 窗口仍横移 6.36 像素，第一次点标签左缘未选中。最新版在 1200×900 和 1440×900 窗口均没有偏移，真实鼠标按下、松开和点击都落到原标签。实际打开第 1 条，正常退出后以新后端重开仍在同一档案第 1 条，存档字节不变，无档案写请求。两次桌面使用与最新版网页构建相同的 38 个文件。见 `.cache/qa/commercial-2026-12-10/latest-native-saved-tab/summary.md`。

### 2026-12-10 当前固定史料全目录复验（F01、F08、F09）

对当前 45 个档案的最新封存版重跑实际接口，793 条固定史料和 793 次只读预览全部通过。45 个档案各重读中间及末条检查点，共 90 次，拒收携带上一版摘要的预览共 45 次。另对照 374 份文书、68 次分页和 56 组日期。用独立目录复核确认封存摘要、检查点、条数和版本完整，读取器实际源码指纹一致。这里的 90 次恢复是从磁盘重读，不是 90 次新后端进程冷启动。命令为 `tools.qa.history_source_replay_audit --guard-previous --verify-document-dates --verify-documents` 及 `tools.qa.history_reader_receipts --require-current-reader`。证据见 `.cache/qa/commercial-2026-12-10/current-full-catalog/summary.md`。不调用模型或 AFSIM，不以固定史料通过替代军事推演验收。

另用当前网页构建按实际操作逐个打开全部 45 档。Chromium 在 1440 像素验证 23 档、390 像素验证 22 档。每档的默认版号与独立目录一致，实际开档回执对应同版封存摘要，打开第 1 条后能返回想定管理。总计 45 次开档、无额外写入、无页面异常。第一次脚本在返回时未等工作台操作按钮可用，修正同步方式后使用同一应用代码复验通过。此项不是每档三浏览器全程阅读。见 `.cache/qa/commercial-2026-12-10/current-catalog-browser/summary.md`。

### 2026-12-10 首页两处修复的统一验收及原生快捷键（F05、F11、F12）

包含首页底图提示及存档标签两处修复的构建运行 58 组，全部通过，无失败或未运行。新增存档标签用例在三浏览器三个宽度通过，45 档独立接口验收不计入 58 组。三浏览器各读完 67 条、备份往返及冷启动恢复均保留末条。12 条公开文书离线夹具、双后端并发及桌面强退恢复通过。独立源码桌面实际调用本地 Qwen 生成首条公开文书讲解，强退重开后原档未变、零写入、零重新生成。证据见 `.cache/qa/commercial-2026-12-10/unified-after-saved-tab/summary.md`。

另用 Linux 源码桌面原生键事件复现 Ctrl+N 的缺陷。想定窗口收起后，旧版菜单命令刷新存档列表，但没有重新显示该窗口。修复后重新展开并聚焦标题，保留此前核对的版号，设置弹窗打开时 Ctrl+N 不抢焦点。Ctrl+, 打开模型配置，从阅读工作台返回想定管理再找回原档以及冷重开均通过，原档字节不变。主进程和预加载桥接文件未改。该项在 58 组快照之后定向验收，未更新 AppImage。见 `.cache/qa/commercial-2026-12-10/native-launch-shortcut/summary.md`。

原生快捷键已纳入统一入口。独立命令为 `python -m tools.qa.desktop_exit_lifecycle <新回执目录> --verify-launcher-shortcuts`。实际调用“两键”通过私有 Xvfb 的原生窗口完成，结果核对弹窗保护、标题焦点、选版保留、同档新后端恢复与后端日志零档案写入。新增证据校验后 28 项报告单测通过。[专项标准输出](.cache/qa/commercial-2026-12-10/native-launch-shortcut/integrated-targeted.log)

从包含快捷键修复的同一生产构建完成 59 组统一复验，0 失败、0 未运行。原 58 组保留，只新增 Linux 源码桌面的原生快捷键。三浏览器各完成 67 条阅读、备份往返和冷重开，12 条公开文书夹具及双后端回执恢复通过。先前一次运行在 13 项后以 143 中断，没有完整回执，独立复跑保留两个目录及相同的前端文件摘要。原生快捷键及 45 档的网页首条开档与前端构建相符，网页全目录走查不计入 59 组。见 `.cache/qa/commercial-2026-12-10/unified-after-native-shortcuts-retry/summary.md`。

按说明书复测模型配置快捷键时，在隔离的 Linux 源码桌面窗口复现两处问题。设置打开后再次按 Ctrl+, 发出一次额外配置读取，延迟响应期间输入框被禁用。导入弹窗打开时按 Ctrl+, 会叠开设置弹窗。修复后，重复按键不发配置请求，模型输入框保持可用和有焦点，导入弹窗也不被覆盖。原生快捷键项已增加四个浏览器断言及回执门槛，28 项报告自检通过。定向回归确认 Ctrl+N、版号保留与同档冷重开仍正常，新后端未收到档案写请求。未更新 AppImage。见 `.cache/qa/commercial-2026-12-10/settings-shortcut-reentry/summary.md`。

修复后从当前前端源码再构建并完整重跑，**59 组通过、0 失败、0 未运行**。逐项对比确认没有移除或跳过旧用例。原生快捷键回执核对额外配置读取为 0、弹窗未叠开、检查点不变且同档新后端冷恢复。三浏览器手册走查、各读完 67 条、紧凑备份恢复和 12 条公开文书离线夹具均通过。未重新调用真实模型，未执行实际多路径点或 AFSIM。见 [本轮统一报告](.cache/qa/commercial-2026-12-10/unified-after-settings-shortcut/summary.md)。

### 2026-12-10 模型配置保存回执丢失（U08、F03、F10）

旧版在 Chromium、Firefox、Linux WebKit 均复现真实加密写入成功但浏览器收不到回执的情况，界面仍允许再次保存，又无只读核对入口。新版规定在结果未确认时先读取当前生效配置，同时保留需核对的草稿。三浏览器复测覆盖写入后断线、第一次核对断线、请求未到服务器、成功响应不完整及超过等待时限。重开设置不会自动补发保存，冷重启后配置文件逐字节不变。读取掩码不会宣称已核对新密钥。未发送模型请求。29 项报告自检及 43 项模型设置检查通过，新增 `model-save-receipt` 用例到统一全量入口。[专项回执](.cache/qa/commercial-2026-12-10/model-save-receipt/summary.md)

从当前源码重建并运行完整入口，**60 组通过、0 失败、0 未运行**。与上一轮比对保留全部 59 个旧用例，只增加配置保存回执项。三浏览器均完成本轮专项与手册走查。67 条固定史料阅读、备份往返及冷重开、12 条公开文书离线夹具、双后端并发与源码桌面退出恢复均通过。未运行真实模型、重新打包或执行 AFSIM 与多路径点军事推演。[本轮统一报告](.cache/qa/commercial-2026-12-10/unified-after-model-save-receipt/summary.md)

### 2026-12-10 标签页存储拒绝时恢复开档回执（U01、U04、F03、F05）

旧版三浏览器均复现首次开档已经落盘、响应丢失和标签页存储拒绝同时出现时，刷新丢失核对入口，再次手动开档得到第二份。新版用当前页面的随机标识查找本地备用记录，不把存档号或内容写进地址。Chromium、Firefox、Linux WebKit 实测固定史料与公开文书离线夹具均只提交一次，刷新后核对原档成功，之后清理本次记录并保留原地址片段。若连备用入口都不能使用，则不发送开档写入，原档仍可恢复。Linux 源码桌面强退冷重开另验原生记录，检查点不变，零写入。30 项报告自检、21 项界面契约及生产构建通过。[专项回执](.cache/qa/commercial-2026-12-10/launch-without-tab-storage/summary.md)

从当前源码重建，完整入口 **61 组通过、0 失败、0 未运行**。比对确认保留全部 60 个已有用例，只新增 `archive-launch-storage`。三浏览器均完成手册走查、67 条端到端阅读、备份往返及末条冷恢复。12 条公开文书离线夹具、双后端及源码桌面退出恢复均通过。未重新打包、调用真实模型或执行实际军事推演。[统一报告](.cache/qa/commercial-2026-12-10/unified-after-launch-storage-recovery/summary.md)

### 2026-12-10 标签页存储拒绝时恢复备份导入回执（U05、F03、F09）

三浏览器复现固定史料和公开文书备份已保存为本机档案、响应却没收到的情况。旧版刷新后只显示选文件，无法直接核对。新版重新打开导入窗口后只读核对同一次导入，不需要再选或上传文件。清除成功的导入记录不影响开档标识与原地址片段。两种记录途径都不可用时，保留已经校验的文件，不提交导入。独立 Linux 源码桌面强退后找回公开文书备份第 3 条，零补发、检查点不变。31 项报告自检、21 项界面契约以及构建通过。[专项回执](.cache/qa/commercial-2026-12-10/import-without-tab-storage/summary.md)

完整入口首轮 **61 组通过、1 组未通过、0 未运行**，保留先前 61 个用例且新增的 `archive-import-storage` 通过。唯一未通过是 Chromium 部分底图恢复步骤未发瓦片请求。未修改前端或判据，以同一构建分别进行了 Chromium 单引擎复测和三浏览器复测，该项均通过。首轮失败回执保留，尚未确认具体触发条件，不把定向复测计作全量通过。未更新安装包或执行实际军事推演。[统一与复测回执](.cache/qa/commercial-2026-12-10/unified-after-import-storage-recovery/summary.md)

### 2026-12-10 宽屏史料抽屉与地图图层（U03、F07、F11）

对旧版 Chromium 做定向诊断。1440 像素打开史料抽屉后，其后方的地图图层按钮仍能接收焦点。在同一事件任务中展开 Leaflet 菜单并点选地形时，下一动作被控件防连点逻辑忽略，离线选项不变且瓦片请求为 0。这个受控现象与上轮失败吻合，不能断言上轮也是同一次时序。修复后隐藏被覆盖的地图角落菜单，收起抽屉可再次使用。验收按手册用顶部地图图层和地形底图按钮切换，并要求看到实际地形瓦片请求，而不是直接触发内部单选框。Chromium、Firefox、Linux WebKit 均通过部分失败保持在线、重新打开第 5 条预览、地图仍位于已保存第 1 条及冷重开零写入。31 项报告自检、21 项界面契约通过。[专项回执](.cache/qa/commercial-2026-12-10/map-layer-control-recovery/summary.md)

重新构建并运行原来全部 62 组验收，**62 通过、0 失败、0 未运行**。上一轮未通过的底图项在本轮使用真实工具栏按键和更严格的回执判据，通过全部三浏览器。确认为相同用例集合，无删除或跳过。独立 Linux 源码桌面在 1530 像素窗口验证全屏时图层菜单可用，退出后抽屉仍覆盖则退出焦点，不改档。未更新安装包或执行实际军事推演。[统一报告](.cache/qa/commercial-2026-12-10/unified-after-map-layer-control/summary.md)

### 2026-12-10 标签页存储不可用时恢复多笔删除回执（U06、F03、F09）

旧版在三浏览器均复现实际删除两份测试档案后，响应丢失与标签页存储拒绝同时出现时，刷新丢失两项核对入口。新版保留彼此独立的删除核对记录，匹配存档编号与本机登记身份。三个浏览器均实测先核对一份同编号重导的新档，保留其文件，再刷新并只读核对另一份已删除档。全流程只有两次明确发起的 DELETE。备用核对记录也不可用时不发送删除，旧档案保持不变。32 项报告自检、21 项界面契约和前端构建通过。[专项回执](.cache/qa/commercial-2026-12-10/delete-without-tab-storage/summary.md)

当前源码重构建后完整运行，**63 组通过、0 失败、0 未运行**。保留上轮所有项，只新增删除回执备用记录。三浏览器各读完 67 条、备份往返及末条冷恢复，底图、开档与导入回执、12 条公开文书离线夹具、Linux 源码桌面退出恢复都通过。另在两种浏览器记录方式都被禁用时，Linux 源码桌面实际强退，新后端仅使用桌面记录只读核对，无关档案不变且零重复删除。未更新安装包、调用真实模型或执行军事推演。[统一回执](.cache/qa/commercial-2026-12-10/unified-after-delete-storage-recovery/summary.md)

### 2026-12-10 标签页存储不可用时恢复公开文书问答和复盘（U04、F03、F08）

三个浏览器均复现旧版已经保存结果但刷新后重复提交的情况。公开文书离线夹具各保存一次问答和复盘，故意使初次回执不可用。新版在同一标签页核对问答、再次刷新再核对复盘，两项都只读找回，不重新提交，档案逐字节不变。备用记录仅保存摘要和请求编号，不增加问题正文。两条浏览器记录途径均不可用时不派发新请求，原问题草稿保留。Linux 源码桌面关闭两种浏览器记录途径，强退并冷重开后只使用原生记录恢复两项、往返出处，零补发，检查点不变。33 项报告自检、21 项界面契约与构建通过。[专项回执](.cache/qa/commercial-2026-12-10/annotation-without-tab-storage/summary.md)

同一源码构建另通过 CC Switch 使用本地 `qwen3.8-flash-next-iq3_s`，实际完成《终战诏书》第 3 条的一次问答和一次复盘。初次生成期间有 5 次上游请求，包括只读工具续接。强退 Linux 源码桌面后，从同一档案只读找回两项并往返出处，零新增模型请求和档案写入，检查点逐字节不变。此项不计入离线统一回归，不验证军事推演。[真实模型回执](.cache/qa/commercial-2026-12-10/annotation-without-tab-storage/live-public-document/result.json)

当前源码重构建后完整运行，**64 组通过、0 失败、0 未运行**。保留现有全部 63 个用例，仅加入问答和复盘备用核对记录。三浏览器完成手册走查、67 条阅读、备份往返和冷重开，12 条公开文书离线夹具、底图、开档、导入、删除及源码桌面恢复均通过。未更新安装包或执行军事推演。[统一报告](.cache/qa/commercial-2026-12-10/unified-after-annotation-storage-recovery/summary.md)

### 2026-12-10 多份同名档案的检索、打开和备份（U05、U06、F09、F11）

在隔离环境中冷启动装有 44 份档案的本机库，包括 36 份首条档案和 8 份读完 67 条的长档案。旧版 Chromium 在 390 像素宽度可以分批列出全部 44 份，但只有逐行定位入口，同名标题还可能被截断。旧版从开始导航到出现首批为 2.57 秒，到最后一批响应为 20.18 秒。[旧版回执](.cache/qa/commercial-2026-12-10/saved-library-before-confirmed/result.json)

按 U06 新增检索操作进行复验。Chromium、Firefox、Linux WebKit 的首批均为 37 份，导航后约 2.5–3.9 秒能看到首批档案，约 21–25 秒核验完全部 44 份。该时间是本机观测值，不是性能承诺。人工延迟第二个增量请求时，三个浏览器都区分「当前已核验的存档中没有匹配项」与全批完成后的无匹配。标题和版号组合匹配 36 份，按编号只匹配目标档案。清除筛选返回输入框，刷新保留关键词，取消删除后能打开同一档案的第 67 条。按 U05 实际下载备份并核对档案编号、完成位置和 HTTP 回执摘要。44 份原检查点摘要全相同，无写请求、无浏览器未捕获异常。此项不验证实际军事推演。[三浏览器专项回执](.cache/qa/commercial-2026-12-10/saved-library-after-verified/result.json)

统一入口的 `saved-library` 用例另验手册 U02 的统计控件。三个浏览器用键盘从战役资料库切到已保存战局，打开目标档案第 67 条，在 6 条关联统计和 12 条全档统计之间切换，再从统计项打开第 3 条文书预览，返回后依然是已保存第 67 条。34 项验收报告自检和 21 项界面契约另验通过。[含统计操作的三浏览器回执](.cache/qa/commercial-2026-12-10/unified-after-saved-library/run/saved-library/result.json)

从当前源码重新构建后，完整入口 **65 组通过、0 失败、0 未运行**。逐项比对保留原有 64 组，只新增 `saved-library`。三浏览器按手册走查并各读完 67 条，备份往返和冷重开均保留末条。Linux 源码桌面的快捷键、正常退出、强退后的回执核对与恢复均通过。本轮未使用真实模型、未更新安装包、未执行实际军事推演。[统一报告](.cache/qa/commercial-2026-12-10/unified-after-saved-library/run/summary.md)

### 2026-12-10 按编号找回暂不可读的存档（U06、F09、F11）

在隔离库把一份已保存到第 2 条的检查点替换成截断 JSON，保留原文件名。旧界面按编号查找时说「没有匹配的已保存战局」，与此同时启动告警列出该文件，容易让用户误以为档案已删除。[旧版回执](.cache/qa/commercial-2026-12-10/saved-search-unreadable-baseline/result.json)

现在编号查询能识别确实存在但暂不可读的文件，能同时列出可读匹配数量和暂不可读数量。按标题查询无可读结果时说明未能核对坏档标题。未核验完的档案仍按原流程提示，不误报绝对无匹配。Chromium、Firefox、Linux WebKit 在 390 像素窗口复验了启动时与运行中两种损坏，在 320 像素确认提示无横向溢出。恢复测试文件并刷新后保留筛选词，打开原档第 2 条。测试使用真实本机文件和读取接口，应用未改写或删除测试文件，无未捕获页面异常。[三浏览器专项回执](.cache/qa/commercial-2026-12-10/saved-search-unreadable-fixed/result.json)

三种浏览器另通过 44 份档案分批核验、按编号打开第 67 条并下载备份，320 和 1200 像素的列表焦点回归亦通过。Linux 源码桌面核对了按编号显示启动时的读取故障，移出隔离坏档、刷新及打开正常档不需重载或写入。42 项报告校验自检、前端类型检查与生产构建通过。未更新 AppImage 或调用模型。[44 份档案冷库](.cache/qa/commercial-2026-12-10/saved-search-unreadable-44/run/result.json) · [原生窗口回执](.cache/qa/commercial-2026-12-10/saved-search-unreadable-desktop.json)

### 2026-12-10 刷新列表后不让键盘误操作同编号替换档（U06、F09、F11）

在隔离环境中，先暂停列表的真实读取请求，再从另一客户端删除并重新导入同一编号、同一版号的档案。旧版 Chromium 在 320 和 1200 像素下都把焦点留在重用的删除按钮，按 Enter 会打开新档案的删除确认。只移除存档、不导入替换档时，旧版焦点落到页面主体。[旧版回执](.cache/qa/commercial-2026-12-10/list-focus-before/result.json)

修复后，Chromium、Firefox、Linux WebKit 在两个宽度下都将焦点移回搜索框，保留筛选词并说明原因。此时按 Enter 不打开删除确认。若焦点所在存档未变化，刷新时保留焦点；用户正在输入搜索词时不打断。确认两份保留检查点逐字节不变，页面零写请求、零未捕获异常。测试只使用隔离档案和真实读取回执。[专项回执](.cache/qa/commercial-2026-12-10/list-focus-after/result.json)

从当前源码重建后，统一入口 **66 组通过、0 失败、0 未运行**。和上一轮逐项比对，保留全部 65 组，只新增 `saved-list-focus`。三浏览器按手册走查，均完成全 67 条固定史料阅读、备份往返和冷恢复。44 份档案的大库和 Linux 源码桌面退出、异常恢复也再次通过。未调用真实模型、更新安装包或执行实际军事推演。[逐项验收报告](.cache/qa/commercial-2026-12-10/unified-after-saved-list-focus/run/summary.md)

### 2026-12-10 导入双文件时避免主备份读取被打断（U05、F03、F09）

用可控的本机读取延迟复现。旧版 Chromium 在主备份尚未读完时允许选择配套快照，导致主文件的读取结果被丢弃。虽然仍显示主文件名，却提示先选择主文件，迟到的文件读取完成后也没有出现预览。目标库未写入档案。[旧版回执](.cache/qa/commercial-2026-12-10/import-order-before/result.json)

修复后，主备份读取期间暂停选择配套快照，仍接受更换主备份。Chromium、Firefox、Linux WebKit 实测迟到的配套文件事件不会作废主读取，已换掉的主文件不会再发送预览。另用真实校验响应验证取消并重开导入窗口后，即使上一次校验才送到，也不会覆盖新的预览。每种浏览器在确认前均无档案写入，确认后只导入一次，提交的是当前选中的文件，源检查点字节未变化。36 项报告自检通过。[三浏览器专项回执](.cache/qa/commercial-2026-12-10/import-order-after/result.json)

首次统一回归的测试进程以 143 退出，没有生成完整报告。保留该轮输出，不计入复测结果。同一源码在独立目录重跑后，**67 组通过、0 失败、0 未运行**。逐项对照保留原有 66 组，只新增 `import-file-order`。原有 UTF-8 拒绝、预览与提交绑定、67 条长档案备份往返及 Linux 源码桌面导入回执恢复均通过。本次未调用真实模型、未更新安装包、未执行实际军事推演。[首轮中断记录](.cache/qa/commercial-2026-12-10/unified-after-import-order/run/interruption.md) · [重跑逐项报告](.cache/qa/commercial-2026-12-10/unified-after-import-order-retry/run/summary.md)

### 2026-12-10 拒绝旧版备份与其他快照拼接（U05、F09）

用无单位、无仿真运行的课堂档案复现。旧版预览接受四种不匹配输入，实际确认后能写出一份标题源于乙文件、内容源于甲文件的混合档案。[旧版复现](.cache/qa/commercial-2026-12-10/legacy-pair-before/result.json)

修复后，预览和直接确认接口都拒绝存档编号、保存回合、回合字段格式或档案内容的冲突，不写入目标库。以真实 JSON 文件文本和旧式对象两种请求分别复验。同回合、同日期但内容不同的配套文件也被拒绝，正确的配套快照即使 JSON 键顺序不同也能恢复。只有规则元数据、没有可对照内容的极早文件保持兼容，但预览会明确提示无法核对。Chromium、Firefox、Linux WebKit 各从错误配套文件改选正确文件，确认前零写入，确认后只恢复一份并核对回合与内容。37 项验收报告自检通过。[API 和三浏览器专项回执](.cache/qa/commercial-2026-12-10/legacy-pair-after/result.json)

当前源码统一回归 **68 组通过、0 失败、0 未运行**，保留原有 67 组，只新增 `legacy-import-pair`。紧凑备份往返、三浏览器手册走查、双后端导入和 Linux 源码桌面强退恢复均通过。未调用真实模型、更新安装包或执行实际军事推演。[逐项验收报告](.cache/qa/commercial-2026-12-10/unified-after-legacy-pair/run/summary.md)

### 2026-12-10 本机检查点和未知格式不进入旧版导入（U05、F09）

隔离后端复现了两种旧行为。标作本机检查点 V3 的文件被误提示为缺少旧版快照。另一份人工构造的未知版本文件带有旧版镜像字段，配上有效快照后既能预览又能确认，实际只恢复镜像，新格式独有的批注未出现在恢复后的导出里。[修复前回执](.cache/qa/commercial-2026-12-10/backup-format-baseline/result.json)

预览和确认现在都拒绝本机 V3 检查点及未知格式。空字符串、空值和对象格式标记同样拒绝，只有没有格式键的早期文件走旧版双文件流程。五种输入分别用原始文本和旧式对象提交，有无配套文件均不写入目标库。有效的 V1 和 V2 备份仍通过预览。回归另发现一个损坏定义字段会使导入返回服务端 500，现改为拒绝并显示具体字段错误。Chromium、Firefox 和 Linux WebKit 均按手册复验拒绝提示、禁用确认、换回正确文件后只恢复一份，以及无未捕获页面异常。[专项回执](.cache/qa/commercial-2026-12-10/backup-format-final/result.json)

同一前端构建下的三浏览器手册走查通过 U01、U02、U03、U05、U06、U07 和 U08 的离线配置流程。浏览器及后端冷重开后保留原档第 2 条，存档字节相同，恢复零写入。U08 的连接失败是故障注入，未联系实际模型。[手册走查回执](.cache/qa/commercial-2026-12-10/user-guide-after-backup-format/result.json)

源码统一回归共 **71 组通过、0 失败、0 未运行**。包括三浏览器的完整 67 条固定史料阅读、紧凑备份往返、双后端导入和 Linux 源码桌面快捷键及恢复。未重新打包或更新已有安装，未执行 AFSIM 或多点军事动作。[逐项验收报告](.cache/qa/commercial-2026-12-10/unified-after-backup-format/run/summary.md)

#### Linux AppImage 安装后复验

同一组测试文件在两个隔离的已安装 AppImage 中，通过实际文件选择按钮交给程序。旧包把本机检查点提示为缺少旧版快照，未知版本配上快照后也错误启用了确认按钮，测试停在预览，没有写入。新包在包内后端拒绝这两种输入，另拒绝定义字段损坏的文件。按同一窗口的文件按钮换回正常备份，预览显示原版号和第 2 条，按确认后只写入一份。正常退出并启动新包内后端后仍停在第 2 条，恢复没有写请求，存档字节不变。两个原生窗口均无未捕获页面异常。[旧包回执](.cache/qa/commercial-2026-12-10/linux-backup-format-candidate/baseline-final.json) · [新包回执](.cache/qa/commercial-2026-12-10/linux-backup-format-candidate/candidate-final.json)

候选只构建 AppImage，隔离安装没有替换现有安装。实际运行包中的 945 个阅读载荷文件与构建产物一致，安装前后 AppImage 字节一致，29 项打包与安装回归通过。另复验两个编码损坏文件在客户端被拒绝，含 BOM 的正常备份可导入，导入回执丢失并强退后仍能冷重开，中文标题及存档字节保持不变。未使用实际模型或 AFSIM。[包体核对](.cache/qa/commercial-2026-12-10/linux-backup-format-candidate/package-payload.json) · [编码及回执回归](.cache/qa/commercial-2026-12-10/linux-backup-format-candidate/encoding-regression.json)

### 2026-12-10 固定史料备份的阅读位置必须是整数（U02、U05、U07、F09）

从已验证的第 2 条存档取一份测试副本，只把当前条目索引的 JSON 数字 `1` 改成布尔值 `true`，其余阅读记录保持不变。旧后端预览和确认均返回 200，打开档案和重新导出的文件都显示底层记录仍是 `true`。原因是 Python 的普通比较会把布尔值与数字视为相等。[修复前回执](.cache/qa/commercial-2026-12-10/reader-integrity-baseline/result.json)

现在对当前帧、上一帧和阅读记录中的前后帧分别校验条号与总条数。V1 展开及 V2 紧凑备份的预览和确认接口均拒绝四种位置字段异常，不写入目标库。直接放入隔离存档目录的损坏文件也不加载，但原文件字节不变。固定阅读、检查点和验收报告合计 93 项定向回归通过。

Chromium、Firefox 和 Linux WebKit 都验证了同一窗口内拒绝损坏条号、禁用确认、换回正常备份后恢复第 2 条。原来打开的另一档没有改动。三个隔离后端冷重开均保留原进度、存档字节不变，随后逐条读到第 12 条。再次推进返回 409 且不写入。未调用实际模型或 AFSIM。[三浏览器回执](.cache/qa/commercial-2026-12-10/reader-integrity-fixed/result.json)

同一源码下，按手册做三浏览器基础走查，冷开保留第 2 条，没有写入。另读完 67 条长档案，下载本轮生成的实际备份并导入独立目标库。三种浏览器均拒绝重复覆盖，冷启动后仍在第 67 条，存档字节不变。未更新 AppImage。[手册走查](.cache/qa/commercial-2026-12-10/user-guide-reader-integrity/result.json) · [67 条完整阅读](.cache/qa/commercial-2026-12-10/reader-integrity-long/run/result.json) · [67 条备份往返](.cache/qa/commercial-2026-12-10/reader-integrity-transfer/run/result.json)

### 2026-12-10 公开文书拒绝仅含不可见字符的结果（U04、U07、F08）

在隔离《受降总览》档案中，让模型夹具返回已正常结束、正文仅有 BOM 和换行的结果。旧版把空白首条讲解、问答、复盘和下一条讲解当成成功，后一项还实际推进了条号。[修复前回执](.cache/qa/commercial-2026-12-10/documentary-hidden-body-reproduced/result.json)

现在文书讲解、问答和复盘必须有可阅读正文才能保存。仅含空白、控制字符和 Unicode 格式字符的结果被拒绝，正常正文中的格式字符不改写。保留既有失败接口状态。Chromium、Firefox、Linux WebKit 都按手册触发四类失败，核对界面说明、问答草稿、已保存原文及讲解。每项手动重试一次后成功。新后端冷重开保留第 2 条和原结果，存档字节不变，不重发模型夹具。失败审计可记录，正文及原阅读位置不应因失败改变。73 项定向测试通过。[三浏览器回执](.cache/qa/commercial-2026-12-10/documentary-hidden-body-verified/result.json)

用 CC Switch 已有的本地 `qwen3.8-flash-next-iq3_s` 做正常输出对照。在隔离 Linux 源码桌面实际测试连接、生成《受降总览》首条讲解，并强退冷重开。另在《终战诏书》独立档案生成真实问答和复盘，模拟回执未到后重开，两项结果都能只读找回并往返原出处。所有重开均未补发模型请求，检查点和原测试档案不变。空白注入与这两次真实模型运行是不同用例。[首条讲解回执](.cache/qa/commercial-2026-12-10/documentary-body-qwen-first/result.json) · [问答和复盘回执](.cache/qa/commercial-2026-12-10/documentary-body-qwen-annotations/result.json)

独立冻结后端构建通过，825 份阅读数据、49 份语料、8 个阅读相关模块与源码一致。实际启动该后端，预览和确认都拒绝把已有讲解改成不可见内容的副本，未写入不完整档案。换回真实 Qwen 生成的原备份可导入并冷重开到第 1 条，未启动模型运行时。未重新打包 AppImage。[冻结后端回执](.cache/qa/commercial-2026-12-10/documentary-body-frozen/result.json)

源码统一回归 **72 组通过、0 失败、0 未运行**。包括新增的四类文书空白结果测试、67 条固定史料完整阅读及备份往返、双后端并发以及 Linux 源码桌面重开。未执行 AFSIM 或多路径点军事动作。[逐项验收报告](.cache/qa/commercial-2026-12-10/unified-documentary-body-final/run/summary.md)

### 2026-12-10 讲解翻页等待可退出，换档和刷新后可核对（U02、U04、F03、F11）

在公开文书隔离档案里，通过夹具把正在生成的下一条讲解留在后台，丢弃浏览器原回执。旧版刷新后确实看到后台仍在运行，但没有停止等待按钮，想定管理也不可用。此时存档仍安全保留在第 1 条。[修复前回执](.cache/qa/commercial-2026-12-10/documentary-advance-wait-before/result.json)

现在依据实际后台状态识别讲解翻页，不把问答或复盘当作翻页。Chromium、Firefox、Linux WebKit 均验证停止等待和核对按键的焦点、切至另一份档案、原任务继续运行、刷新后重新获得等待控制、随后只读核对第 2 条。即使状态接口单独中断，未提交时仍保留核对入口，保存后可从同一档案的较新快照恢复。每个浏览器仅提交一笔翻页，另一档和刷新后的检查点字节不变。[三浏览器专项回执](.cache/qa/commercial-2026-12-10/documentary-advance-wait-status-proof/result.json)

原有丢回执、请求未送达、错进度核对、12 条文书读完及冷重开均通过。另复验保存已成功但状态接口中断的原有流程，核对不重传。43 项报告自检、类型检查与生产构建通过。未调用模型或 AFSIM。[独立状态故障回执](.cache/qa/commercial-2026-12-10/documentary-wait-progress-fallback-verified/result.json)

同一构建的统一回归中，Chromium 的错档告警等待和入口故障截图首跑未通过。Firefox 和 Linux WebKit 的这两项均通过。用原构建和原断言定向复测，三个浏览器均通过，并验证后端冷重开不新增写入、检查点不变。错档首跑的告警缺失未在复测中重现，不能判定其根因。[错档定向复测](.cache/qa/commercial-2026-12-10/documentary-advance-missing-identity-recheck/result.json) · [入口资源定向复测](.cache/qa/commercial-2026-12-10/documentary-advance-startup-recheck/result.json)

同一前端构建的隔离 Linux 源码桌面按 U08 → U04 → U07 另做真实模型走查。CC Switch 本地 `qwen3.8-flash-next-iq3_s` 两次实际请求分别用于连接检测和生成《受降总览》首条讲解。正常生成后焦点落在条目摘要。强退退出码为 `-9`，新后端重开后仍在原档案第 1 条，讲解可读，检查点字节不变，额外模型请求为零。此实测不计入离线统一回归，未更改 CC Switch 配置或正式安装。[真实连接与恢复回执](.cache/qa/commercial-2026-12-10/current-guide-qwen-source-desktop/result.json)

本轮统一回归 **74 组全部执行，首跑 72 组通过、2 组未通过、0 组未运行**。新增的文书翻页等待、已保存战局检索、U01–U03 和 U05–U08 的三浏览器走查、U09 的 Linux 源码桌面快捷键均通过。三种浏览器各完成 67 条固定史料阅读，12 条公开文书完成与冷重开使用离线讲解夹具单独验证。前段所列两项定向复测不覆盖首跑记录。未重新打包、未执行 AFSIM 或实际多点军事动作。[本轮逐项报告](.cache/qa/commercial-2026-12-10/unified-documentary-advance-status-proof/run/summary.md)

### 2026-12-10 公开文书冷重开时，进度接口单独超时（U04、U07、F10）

Chromium 在隔离的空闲公开文书档案重开时复现旧行为：文书可读、后台没有任务，但进度读取失败后不能切换档案，且没有可用的核对入口。修复后，状态读取耗尽等待时间时，另给只读存档核对独立的时限。存档确认可读且条号一致时，继续阅读无需重试生成。真实后台仍有写入时，保存核对返回 409，翻页继续禁用，但可以切换档案。两个读取都失败时，核对按钮仍可用，只恢复存档读取也能找回原条号。[修复前回执](.cache/qa/commercial-2026-12-10/documentary-cold-inaccessible-before/result.json) · [三浏览器修复回执](.cache/qa/commercial-2026-12-10/documentary-cold-final-proof/result.json)

Chromium、Firefox、Linux WebKit 分别验证了应用主动中止超时读取、端点返回 503、存档守卫拒绝并发写入中的读取、换档及提交后的只读恢复。每种浏览器仅提交一笔真实后端翻页，讲解使用离线夹具。另一档案和重开前后检查点均未改变，无未捕获页面异常。中间一次复验与生产构建共用前端输出目录，导致浏览器读到临时目录列表。最终定向复验改用与生产构建逐文件对应的静态快照，不覆盖中间报告。

错档 404 的冷重开测试现在先退出旧页面，再确认新页面确实接收指定的外档 404。入口故障截图等待页面绘制，仅在 Chromium 报指定的暂态截图错误时限次重试。不改原软件行为断言。统一报告要验证两项的关键动作，45 项报告自检通过。手册常规流程和入口资源定向均在三个浏览器通过。[错档复测](.cache/qa/commercial-2026-12-10/reception-harness-missing/result.json) · [入口资源复测](.cache/qa/commercial-2026-12-10/documentary-cold-fixed-startup/result.json) · [手册走查](.cache/qa/commercial-2026-12-10/documentary-cold-regression-guide/result.json)

另在相同前端快照的 Linux 源码桌面用本地 Qwen 实际测试连接和首条公开文书讲解。强退后原档第 1 条和讲解可读，检查点字节不变，没有额外模型请求。不计入离线回归，未更新正式安装或运行引擎。[本地模型对照](.cache/qa/commercial-2026-12-10/documentary-cold-qwen-source/result.json)

重新生产构建后以三浏览器、Linux 源码桌面、双后端和档案专项完整运行。保留前轮全部 74 个用例编号，**74 组通过，0 组失败，0 组未运行**。错档 404 本轮三个浏览器都记录了真实注入已送达新页面，入口故障截图三者均在第一次捕获成功。扩充后的冷重开进度故障也在同轮通过。该结果只用于固定史料、公开文书和工作台通用操作，不作为 AFSIM 或多点军事执行验收。[本轮完整报告](.cache/qa/commercial-2026-12-10/unified-documentary-cold-status/run/summary.md)

### 2026-12-10 文书翻页取消的任务归属（U04、F02、F03）

Chromium 旧版在当前窗口的请求尚未送到后端时，把另一窗口同档案翻页的活动编号作为可取消目标，按 Enter 确实终止了对方的翻页。另一个用例里，自己的翻页已有活动编号，单独关闭进度查询后却无法取消。现将公开文书翻页的请求编号带入该任务的进度。提交中的窗口只接收匹配的任务，进度断线时只有此前核对过的活动编号可用于取消，后端仍核对精确的操作编号。[修复前](.cache/qa/commercial-2026-12-10/documentary-advance-cancel/before/result.json)

Chromium、Firefox、Linux WebKit 复测均通过。等待窗口不发送取消，对方翻页完成。进度读返回 503 时，本窗口仅发送一次绑定到自己任务的取消，原史料、讲解、轨迹和阅读位置不变，存档只增加一笔取消审计。按键取消后焦点回到推进按钮，刷新可找回取消状态，明确重试才进入第 2 条。丢回执和只读核对的既有测试也通过。可用 `--cancel-mode verify` 复测。[三浏览器专项](.cache/qa/commercial-2026-12-10/documentary-advance-cancel/verified/result.json) · [回执专项复测](.cache/qa/commercial-2026-12-10/documentary-advance-cancel/receipt-regression/result.json)

另用相同前端快照和 CC Switch 里的本地 Qwen 实测《终战诏书》正文中途断流。中断返回 502，刷新仍在第 2 条，既有讲解和历史记录未改，明确重试后到第 3 条，原文一致且完成讲解独立保存。不计入离线回归，不执行 AFSIM 或实际多点军事动作。[真实模型断流回执](.cache/qa/commercial-2026-12-10/documentary-advance-cancel/qwen-stream/result.json)

再保持一笔真实 Qwen 翻页任务运行到讲解正文已送达，只切断工作台进度查询。工作台经已核对编号发出取消，后端接受并使该轮返回 409。第 2 条原史料及讲解不变，没有保存中断文本；刷新后可从原任务的进度回执读到取消状态。显式重试完成并保存第 3 条的讲解。该试验与普通断流分别执行，没有改动 CC Switch 账户。[真实模型取消回执](.cache/qa/commercial-2026-12-10/documentary-advance-cancel/qwen-cancel-verified/result.json)

额外按手册 U08 → U04 → U07 在 Linux 源码桌面从空档案库复测。两次真实 Qwen 调用分别通过连接检测并生成《受降总览》第 1 条讲解。首条保存后焦点落在条目摘要。强退桌面后的新进程恢复原档第 1 条，讲解可读、检查点字节一致，没有追加模型调用。[桌面真实模型回执](.cache/qa/commercial-2026-12-10/unified-documentary-advance-cancel/guide-live-qwen-desktop/result.json)

统一首跑的 `archive-launch-storage` 在 Firefox 等待全页网络空闲时超时，服务端日志仍在正常返回该档案的周期性进度查询。修改测试脚本，在成功完成该档的一次状态查询后刷新，不再等待整个页面空闲。软件和原测试判据均不改。开档、导入、删除三个涉及同一刷新逻辑的专项，均以同一前端快照复测，并用原验收判据核对 Chromium、Firefox 和 Linux WebKit 的回执。[首跑超时日志](.cache/qa/commercial-2026-12-10/unified-documentary-advance-cancel/run/archive-launch-storage/run/firefox/browser.log) · [开档复测](.cache/qa/commercial-2026-12-10/unified-documentary-advance-cancel/storage-retest-launch/result.json) · [导入复测](.cache/qa/commercial-2026-12-10/unified-documentary-advance-cancel/storage-retest-import/result.json) · [删除复测](.cache/qa/commercial-2026-12-10/unified-documentary-advance-cancel/storage-retest-delete/result.json)

统一回归保留上轮全部 74 个编号，并纳入翻页取消测试。**75 组全部执行，首跑 74 组通过、1 组未通过、0 组未运行**。唯一未通过项是上段的 Firefox 测试脚本超时，三浏览器定向复测不覆盖首跑记录。手册浏览器走查、Linux 源码桌面快捷键、三浏览器各 67 条固定史料完整阅读，以及 12 条公开文书离线完整阅读均通过。实测 Qwen 单列，不计入 75 组。未更新正式安装，未运行 AFSIM 或实际多点军事动作。[统一逐项报告](.cache/qa/commercial-2026-12-10/unified-documentary-advance-cancel/run/summary.md) · [手册走查回执](.cache/qa/commercial-2026-12-10/unified-documentary-advance-cancel/run/user-guide/run/result.json)

### 2026-12-11 安装版真实模型取消后的状态与焦点（U04、U07、F02、F03、F12）

在含中文和空格的隔离路径安装当时的 AppImage。CC Switch 的本地 Qwen 已返回《终战诏书》讲解的部分正文时，只切断桌面进度查询，再用 Enter 取消。包内后端正确保留第 2 条，却把运行时的 `aborted` 当成普通模型错误返回，页面误提示检查配置且没有恢复焦点。核对旧检查点确认只增加取消审计。[旧安装包复现](.cache/qa/commercial-2026-12-10/linux-advance-cancel-candidate/real-cancel-reopen/desktop-qa/browser.log)

现在已确认的公开文书翻页取消返回 `documentary_advance_cancelled`，明确提示原史料和讲解保留。不曾请求取消而模型自行中断仍按生成失败处理。老包和修复包的对照未修改正式安装。重建并实装的修复包在真实 Qwen 正文送达后收到一次取消，保留第 2 条并恢复顶部翻页按钮的键盘焦点。刷新找回取消审计，用户手动提交一次后保存第 3 条。强退再开由新包内进程恢复第 3 条，检查点逐字节不变，零写入、零模型调用。[安装版详尽回执](.cache/qa/commercial-2026-12-10/linux-advance-cancel-candidate/real-cancel-reopen-fixed/result.json)

Chromium、Firefox、Linux WebKit 均以模拟原生中断的错误复测，确保状态失联仍可取消当前已确认的任务，不取消另一窗口的任务。安装包另经双档只读恢复专项，通过包内前端、8 个冻结阅读模块、825 个阅读数据文件和 49 个教学 Markdown 的一致性检查。桌面所有权测试补齐备份暂存模块的测试替身，未改实际桌面启动逻辑。[三浏览器取消实测](.cache/qa/commercial-2026-12-10/linux-advance-cancel-candidate/browser-cancel-fixed/result.json) · [包内只读恢复](.cache/qa/commercial-2026-12-10/linux-advance-cancel-candidate/cold-progress-fixed/result.json) · [包体一致性](.cache/qa/commercial-2026-12-10/linux-advance-cancel-candidate/payload-proof-fixed.log)

同一修复包另从空库按 U08 → U04 → U07 测试。实际连接检测通过，保存第 1 条讲解后焦点落到条目摘要。强退冷开仍在第 1 条，窗口零写入、后端无模型请求。手册三浏览器常规走查及 311 项定向回归通过。未重新运行 75 组全量入口，未运行 AFSIM 或实际多点军事动作。[安装版手册联测](.cache/qa/commercial-2026-12-10/linux-advance-cancel-candidate/real-guide-first-fixed/result.json) · [三浏览器手册复测](.cache/qa/commercial-2026-12-10/linux-advance-cancel-candidate/guide-browser-fixed/result.json) · [定向回归日志](.cache/qa/commercial-2026-12-10/linux-advance-cancel-candidate/contracts.log)

随后按 `--profile full --desktop --multiprocess --archival-regressions --jobs 4` 从原生中断修复版本重新构建。**75 组全部通过，0 组失败，0 组未运行**。逐项比对保留前一轮所有用例编号。先前 Firefox 开档存储等待超时的用例在三个浏览器都通过，三个浏览器各读完 67 条，公开文书离线夹具读完 12 条，桌面关闭、重开和原生快捷键通过。前端与当时的安装包验证快照逐文件一致。该报告早于下一节取消回执提示修复。[全量逐项报告](.cache/qa/commercial-2026-12-11/unified-native-cancel/run/summary.md) · [前端快照核对](.cache/qa/commercial-2026-12-11/unified-native-cancel/frontend-proof.json)

### 2026-12-11 取消回执与翻页终态分开显示（U04、F02、F03）

旧版 Chromium 在公开文书进度查询返回 503 时复现两条路径。取消已送达而回执丢失，随后翻页实际取消，保留原条目。取消没有送达，随后原翻页实际保存下一条。两个终态都有明确回执，页面却都留下红色 `TypeError: Failed to fetch`。新版在取消回执未知时只显示等待提示，收到原翻页结果后按实际取消或保存显示，不留下网络错误，不自动重发取消或翻页。[旧版实测](.cache/qa/commercial-2026-12-11/cancel-receipt-order/baseline/result.json)

Chromium、Firefox、Linux WebKit 分别复验两条路径。每组仅有一笔翻页和一笔用户明确发起的取消。取消送达时只增审计，讲解和旧位置未改，键盘焦点回到翻页。取消未送达时照常保存第 2 条，未新增取消审计。既有双窗口取消归属也用相同构建复测。`documentary-cancel-receipt` 已纳入统一入口。[三浏览器复测](.cache/qa/commercial-2026-12-11/cancel-receipt-order/verified/result.json) · [取消归属回归](.cache/qa/commercial-2026-12-11/cancel-receipt-order/ownership-regression/result.json)

Linux 源码桌面用本地 Qwen 在真实讲解正文送达后屏蔽进度查询，再丢弃一笔实际被接受的取消回执。后端保留第 2 条，原翻页的取消结果清掉等待提示并恢复焦点。手动继续一次才进第 3 条。强退重开后原文、讲解和检查点不变，恢复零写入、零模型调用。实测中继允许在送出正文前正常完成出处查阅，仍要求实际切断的未完正文只有一笔。复测入口 `--cancel-advance --drop-cancel-ack`。未重打包或替换正式安装，也未运行 AFSIM。[真实 Qwen 回执](.cache/qa/commercial-2026-12-11/cancel-receipt-order/live-qwen-verified/result.json)

本轮修改构建的三浏览器手册走查另行通过，覆盖开档、底图、备份、存档恢复和配置校验。[三浏览器手册回执](.cache/qa/commercial-2026-12-11/cancel-receipt-order/user-guide-regression/result.json)

本轮最新源码重建后，**全量 76 组通过，0 组失败，0 组未运行**。逐项核对保留上一轮的 75 个编号，仅新增 `documentary-cancel-receipt`，其三浏览器均分别收到实际的 409 取消和 200 保存，无残留错误。原先的 Firefox 开档回执恢复也通过。三个浏览器各完成 66 次固定史料推进并在新后端恢复第 67 条，公开文书离线夹具完成 12 条，Linux 源码桌面退出、恢复和快捷键通过。本机并行回归中每种浏览器的 66 次固定史料推进，P95 为 1.29–1.45 秒，非发布性能指标。真实 Qwen、原生保存对话框和下节的实际备份跨浏览器恢复均单列，不计入 76 组。[全量逐项报告](.cache/qa/commercial-2026-12-11/unified-cancel-receipt/run/summary.md) · [推进实测时间](.cache/qa/commercial-2026-12-11/unified-cancel-receipt/run/fixed-reader-observation.json)

### 2026-12-11 Linux 原生备份跨浏览器导入及恢复（U05、U07、F09、F12）

以已经读完 67 条的固定史料档案为源，使用本轮前端的 Linux 源码桌面复测两次强退。分别停在原生保存对话框和「确认覆盖备份」对话框，退出码均为 −9。冷启动每次都清除本次下载暂存，原检查点、已有备份和无关文件不变，没有自动重发导出。另用真实展开导出取消及中断两条路径在接收 2 MiB 后停止，两者均未留下部分文件；手动重试保存了 343,444,918 字节的完整展开文件。把展开文件选入导入对话框，系统在上传前提示改用紧凑存档。[原生对话框回执](.cache/qa/commercial-2026-12-11/native-backup-controls/dialog-exit.log) · [展开文件回执](.cache/qa/commercial-2026-12-11/native-backup-controls/native-expanded.log)

随后直接使用原生窗口重试写出的同一份 29,139,422 字节紧凑文件，核对文件摘要后分别导入 Chromium、Firefox、Linux WebKit 的空测试库。各浏览器先取消一次预览，库仍为空；再明确确认一次，导入版号 `2.3.26` 和第 67 条。换用新浏览器进程和新后端后，能从列表只读打开末条，仍显示已读完；再选同一备份只生成预览冲突，无第二次提交。三个目标检查点在冷重开前后逐字节一致，原备份未改。此专项不计入统一入口，未运行模型或 AFSIM。[同一原生文件的跨浏览器回执](.cache/qa/commercial-2026-12-11/native-backup-controls/portable-native-backup/result.json)

同一前端的 Linux 源码桌面另从第 1 条连续推进到第 67 条。第 34 条强退整个软件后由新后端只读恢复；第 60 条停住并终止在途翻页的后端时，桌面窗口保持打开，重连后仍在第 60 条。明确继续后才到第 67 条，完整过程只成功推进 66 次。末条导出交给桌面后正常退出，重开仍显示已读完，三处恢复均不写存档、原检查点逐字节不变。这里的末条导出只验证前端向桌面传递的备份，原生保存对话框由前两项单独验证。[Linux 桌面 67 条全流程回执](.cache/qa/commercial-2026-12-11/native-backup-controls/full-native-reader.json)

### 2026-12-11 最新修复构建的 Linux AppImage 安装复验（U04、U05、U07、U08、F09、F12、F13）

用通过 76 组的前端重新构建，只安装在含中文和空格的隔离目录。程序由测试安装入口启动；安装副本与候选包字节一致。解包核对前端与 76 组的快照逐文件一致，Electron 与源码一致，8 个冻结阅读模块、825 个史料数据文件及 49 份教学 Markdown 均匹配。[候选包摘要](.cache/qa/commercial-2026-12-11/appimage-cancel-receipt/artifact-sha256.txt) · [包内一致性记录](.cache/qa/commercial-2026-12-11/appimage-cancel-receipt/payload-proof.log)

从不同摘要的旧 AppImage 升级时，先提交仅 1 MiB 的截断候选。安装器拒绝并保留可执行文件、启动脚本、快捷方式、菜单和图标。完整升级保留隔离加密配置、用户密钥和旧存档，第 2 条只读恢复，明确继续后才到第 3 条。另验冷开端口被其他本地服务占用时，几次健康探测不会引出档案请求，释放端口后原窗口仍能只读找回第 2 条。[升级回执](.cache/qa/commercial-2026-12-11/appimage-cancel-receipt/upgrade-proof/result.json) · [启动冲突回执](.cache/qa/commercial-2026-12-11/appimage-cancel-receipt/cold-conflict.json)

在安装版用本地 Qwen 从空库测试连接、保存首条公开文书讲解，强退重开不重新生成。另用第 2 条准备档案，在原生运行时已收到《终战诏书》讲解正文后切断进度查询，并丢弃后端已接受的取消回执。最终回执取代等待提示，焦点回到翻页按钮，第 2 条和原讲解保留，只有手动重试才保存第 3 条。强退重开由新包内进程恢复第 3 条，没有重发模型或写存档。[真实模型首次开档](.cache/qa/commercial-2026-12-11/appimage-cancel-receipt/first-installed-qwen/result.json) · [真实模型取消回执](.cache/qa/commercial-2026-12-11/appimage-cancel-receipt/live-installed-qwen/result.json)

原生保存对话框实测了取消、另存、保留旧文件和明确替换。取消时没有落盘，保留旧文件时文件不变，明确替换后保存出与后端摘要一致的 29,139,422 字节紧凑备份，权限保留。用该备份重新导入并冷开仍在第 67 条。导入兼容专项另拒绝 7 份不合规备份，其中包括无正文的文书讲解备份；只允许合法备份明确确认一次，冷开保留第 2 条。此组复验与源码 76 组分别记录；未更新正式安装，未构建其他平台安装包，也未执行 AFSIM。[原生保存回执](.cache/qa/commercial-2026-12-11/appimage-cancel-receipt/native-save.json) · [导入兼容回执](.cache/qa/commercial-2026-12-11/appimage-cancel-receipt/backup-validation.json)

### 2026-12-11 Debian 与 Linux 便携包的默认配置和冷恢复（U07、U08、F10、F12、F13）

重建与 76 组回归前端逐文件一致的 Debian 和 `.tar.gz`。从实际分发文件读取 `app.asar`、冻结后端和阅读资源，各 945 份载荷与共同构建逐项一致。Debian 解包到只读隔离目录，没有运行系统安装脚本。便携包解压到含中文和空格的可写目录。两个测试都从包内可执行文件启动。[Debian 包内核对](.cache/qa/commercial-2026-12-11/linux-deb-portable-receipt/deb-payload.jsonl) · [便携包内核对](.cache/qa/commercial-2026-12-11/linux-deb-portable-receipt/portable-payload.jsonl)

两种格式都实际打开「模型配置」，读取界面显示的加密配置路径，再用键盘按 **保存配置**。在没有覆盖路径的情况下，Debian 将设置写入隔离用户应用目录，便携包将设置写入可写的解压程序目录。均只提交一次设置，不联系模型。单独终止渲染进程时，两种格式的桌面和后端仍然存活，重新载入可只读回到第 2 条。强退整个桌面再重开，设置和检查点字节不变，下一次明确翻页才到第 3 条。[Debian 界面和恢复回执](.cache/qa/commercial-2026-12-11/linux-deb-portable-receipt/deb-ui-profile.json) · [便携包界面和恢复回执](.cache/qa/commercial-2026-12-11/linux-deb-portable-receipt/portable-profile.json)

另用 CC Switch 的本地 Qwen 在 Debian 解包版从空库完成连接检测、首条公开文书讲解和强退后冷恢复。便携包复测《终战诏书》正文到达后丢失取消回执，收到最终取消确认后无残留错误且焦点回到翻页，手动重试一次到第 3 条。两个冻结后端均在冷重开保留原讲解，零存档写入、零重复模型调用。此组不计入 76 组源码回归，未发布或更改正式安装，未执行 AFSIM。[Debian 真实模型回执](.cache/qa/commercial-2026-12-11/linux-deb-portable-receipt/deb-live-qwen-first/result.json) · [便携包真实模型回执](.cache/qa/commercial-2026-12-11/linux-deb-portable-receipt/portable-live-qwen-cancel/result.json)

### 2026-12-11 Docker Core 网页入口与数据卷冷恢复（U01、U05、U07、U08、F05、F09、F10）

启动修复前的真实 Core 镜像，容器内后端已就绪且浏览器能取得 HTML、JS 与 CSS，网页却没有加载同源配置。核对镜像发现 `container-config.js` 存在，但 HTML 没有引用。原构建规则只替换空的应用节点，先前加入启动提示后该替换静默失效。现改用独立的容器构建占位符，在应用加载前加载同源配置。占位符缺少或重复时直接报构建错误，不再产出无法正确连接的页面。普通桌面及源码前端不加载容器脚本，构建比对只有 `index.html` 的占位注释变化，原加载提示和重试链接仍在。[旧镜像核对](.cache/qa/commercial-2026-12-11/web-delivery-qa/old-image-bootstrap-proof.json) · [旧镜像实际网页失败](.cache/qa/commercial-2026-12-11/web-delivery-qa/core-web-smoke/warm-chromium.log) · [占位符回归](.cache/qa/commercial-2026-12-11/web-delivery-qa/bootstrap-unit.log) · [普通前端构建比对](.cache/qa/commercial-2026-12-11/web-delivery-qa/desktop-bootstrap-parity.json)

重建后的 Core 镜像用真实 Nginx 和非特权用户，在与交付 Compose 相同的只读根目录及临时目录约束下启动。浏览器真实保存测试配置、打开《受降总览》第 1 条并推进到第 2 条，再通过网关预览并导入由 Linux 原生桌面保存的 29,139,422 字节紧凑备份。预览不登记档案，确认后到第 67 条。退出并替换容器时复用原测试数据卷，Chromium 自动恢复，Firefox 和 WebKit 从列表只读打开末条。两个检查点与配置字节不变，三个浏览器恢复均零写入。普通前端另在三个浏览器通过入口资源失败和重载回归。此组不计入此前 76 组，不运行模型或 AFSIM，也未更新正式镜像。[只读 Core 镜像回执](.cache/qa/commercial-2026-12-11/web-delivery-qa/core-web-readonly/result.json) · [普通前端入口回执](.cache/qa/commercial-2026-12-11/web-delivery-qa/non-container-startup-verified/result.json)

旧 Streamlit 的 Cloudflare Worker 仅核对了 TypeScript、Worker dry-run 打包和 Miniflare HTTP 夹具。该结果不代表实际 Worker 与远端容器联通，也不等于上述 Vue 网页镜像通过。未部署到云端。[Worker 打包日志](.cache/qa/commercial-2026-12-11/web-delivery-qa/worker-dry-run.log) · [Worker HTTP 夹具](.cache/qa/commercial-2026-12-11/web-delivery-qa/worker-runtime.log)

### 2026-12-11 Docker 启动器端口与后端延迟（U01、U10、F05、F10）

同一 Core 镜像在旧版 Linux 启动器下已通过网页健康检查，Compose 根据 `.env` 实际开放 `32953`，启动器却返回成功且打开 `8080`。Linux 和 Windows 启动器源码已改为读取 Compose 已发布的端口，保留 `localhost`。修复后在真实 Linux Docker Compose 上复验四种情况。`.env` 自定义端口、启动环境覆盖 `.env`、由 Docker 分配端口均打开实际就绪的入口。端口被占用时启动退出失败，没有尝试打开浏览器。没有 Windows 实机执行结果。[旧启动器实测](.cache/qa/commercial-2026-12-11/compose-launch-port/before/result.json)

另在真实 Core 镜像中延迟 API 进程，原 Nginx 先正常发出网页，API 实际返回 502。首轮测试定位器将报错文字和内嵌按钮当作一个精确文本，未跑完。修正定位器后，Chromium、Firefox 和 WebKit 都按 U10 走通。看到「后端未连接」和目录暂不可读后，启动真实 API，按 **重新检查运行状态**，再按 **重试读取战役目录**。三浏览器均可用键盘选《受降总览》`1.4.0`，确认前零写入，按 **进入回溯分析** 后只写一次并到第 1 条，未捕获未处理的页面异常。此专项共 7 项通过，不计入 76 组源码回归，不连接模型、不运行 AFSIM，未替换线上镜像。[首轮回执](.cache/qa/commercial-2026-12-11/compose-launch-port/walkthrough.log) · [七项复验回执](.cache/qa/commercial-2026-12-11/compose-launch-port/walkthrough-verified/result.json)

可用 `python -m docker.qa.launcher_public_port --image-id-file <本地Core构建镜像ID文件> --browser-cache <浏览器目录> --out <新的回执目录>` 复验。省略 `--browser-cache` 只执行四项 Linux 启动器用例。

加上 `--nested-bookmarks` 可按 U10 从带路径、查询参数和片段的收藏链接开始，重启同一服务后复验普通刷新、目录恢复、原档案条号及检查点。若复用隔离 Core 后端，可用 `--frontend <已注入容器配置的网页产物目录>` 和 `--nginx-config <候选网关配置>` 只读挂载。该结果只证明组合通过，不是整镜像构建验收。

### 2026-12-11 Docker Core 换镜像后的首页缓存与同标签恢复（U07、U10）

使用真实 Nginx 网关、固定史料存档和同一浏览器标签页，在原端口更换隔离容器并保留数据卷。两个入口页取自不同前端构建，实测字节长度相等。测试将它们的修改时间设为同一个值，复验可复现构建或复制产物时保留时间戳的边界。未经修复的网关对 `/`、`/index.html` 和页面回退路径分别错误返回 304，Chromium 普通刷新继续读到旧入口，而新容器已经对其引用的旧脚本返回 404。[旧网关回执](.cache/qa/commercial-2026-12-11/core-entry-cache/before/result.json)

新版网关的首页使用 `no-store`，并避免按旧 ETag 或修改时间返回 304。三个入口均实测返回新内容和 HTTP 200，带指纹的资源仍保留长期缓存。从旧缓存升级时，Chromium 和 Linux WebKit 普通刷新取得新版，Firefox 在这轮实测仍先用了客户端旧缓存。用带新查询参数的同源地址重新载入后，也回到原档第 2 条。随后模拟两代均使用新版缓存规则，三种浏览器均通过普通刷新读取新首页并恢复第 2 条。全部恢复零写入，检查点字节不变。两类路径分开记录，并已补充到 U10。[从旧缓存升级](.cache/qa/commercial-2026-12-11/core-entry-cache/verified-legacy/result.json) · [后续正常刷新](.cache/qa/commercial-2026-12-11/core-entry-cache/verified-next-upgrade/result.json)

同一个未经挂载替换的最新版 Core 镜像另实测了原生备份导入和数据卷恢复。真实网关先开档并前进到第 2 条，再导入原生保存的大备份至第 67 条。更换容器后，三种浏览器都从原测试卷读回第 67 条，配置与检查点字节一致。此项独立于源码统一回归，没有调用模型、运行 AFSIM 或发布镜像。[完整 Core 镜像实测](.cache/qa/commercial-2026-12-11/core-entry-cache/stock-image-reader/result.json)

还发现启动器测试给无标签镜像加临时标签后，清除此唯一标签会删除本地候选镜像。测试现在让 Compose 直接使用镜像 ID，并在结束后核对该 ID 仍可用。用同一无标签镜像重跑 Linux Compose 的四项端口用例及三浏览器的延迟启动用例，**7 项通过**。隔离测试容器和卷已清理，候选镜像仍可读取。[启动器复验](.cache/qa/commercial-2026-12-11/core-entry-cache/launcher-readonly-image/result.json) · [本轮测试报告](.cache/qa/commercial-2026-12-11/core-entry-cache/report-zh.md)

### 2026-12-11 首页操作优先于迟到的冷恢复（U01、U07、F03、F05、F11）

旧版 Chromium 从已有档案的第 2 条重开。让真实后端先返回原档，再暂留这条成功响应，等读者在首页搜索、选择版本并停在确认页后才放行。旧版跳回原档，未确认的选择和焦点丢失。现在输入、选档、切换页签等明确操作会停止自动恢复，原档案和上次选择均保留。即使浏览器还没读完最近选择，用户已经在首页开始操作时，也不再后台跳转。[修复前回执](.cache/qa/commercial-2026-12-11/archive-launch-restore-race/before/result.json)

使用当前生产构建，在 Chromium、Firefox、WebKit 各跑四种情况。迟到的成功响应不打断确认页且保留焦点，最近选择慢读时用 `End` 转到**已保存战局**后停在该页。两种情况均可手动打开原档到第 2 条。没有用户操作时仍能正常自动恢复。读档暂返 503 时保留档案标识，按**重新连接**后找回第 2 条。12 个组合零写入，只保留原检查点且内容逐字节相同。首轮 WebKit 因旧页面正在读取进度而受到跨源取消干扰，后续只等待真实完成的读取和已启用的翻页按钮后再重开。端点 503 与浏览器最近选择慢读均为故障注入。没有调用模型或运行 AFSIM。[三浏览器复验](.cache/qa/commercial-2026-12-11/archive-launch-restore-race/three-browser-final/result.json)

这组已纳入统一验收，编号 `archive-launch-restore-race`。可独立运行 `python -m tools.qa.archive_launch_restore_race --frontend frontend/dist --out <新的回执目录>`。

另用更新后的本地 Docker Core 镜像走了打包版的正常路径。真实网页打开首条、推进到第 2 条、预览并导入约 29 MB 的固定史料备份。更换容器后复用原数据卷，Chromium 自动恢复到第 67 条，Firefox 与 WebKit 从列表读回第 67 条，恢复零写入。两个检查点和测试配置字节未变。此组验证打包版正常冷恢复，不把源码的延迟故障注入算作打包版用例。未发布镜像。[Docker Core 实测回执](.cache/qa/commercial-2026-12-11/archive-launch-restore-race/core-runtime/result.json)

在本次代码上用 `--profile full --desktop --multiprocess --archival-regressions --jobs 3` 重建并复验。**77 组通过，0 失败，0 未运行**。逐项比对保留前次全部 76 组，只加入上述首页恢复组。真实 Linux 源码桌面、双后端和三浏览器的完整固定史料往返均在本次通过。另有 51 项报告判定与桌面启动自检通过，与 77 组分开记录。不包含 AFSIM 或军事多路径动作执行。[统一回归报告](.cache/qa/commercial-2026-12-11/archive-launch-restore-race/unified/summary.md) · [51 项自检](.cache/qa/commercial-2026-12-11/archive-launch-restore-race/report-and-launcher-contracts.log)

### 2026-12-11 导入回执清理不打断下一份备份（U05、F03、F09、F11）

让真实后端只读核对出「暂未找到本次导入的存档」，再延迟桌面清理记录的返回。旧版 Chromium 在用户已选择并预览另一份备份时显示上一份的提示，焦点从确认按钮跳到文件选择框。若此时用 `Esc` 关窗再开，已核对过的旧记录会再次出现并阻止选文件。修复后立即显示对应的核对结果，清理工作不再修改下一步界面。同一工作台只忽略已经核对并清理的旧请求，更新的待核对记录仍可正常打开。[旧版复现](.cache/qa/commercial-2026-12-11/import-receipt-cleanup/before/result.json)

Chromium、Firefox、WebKit 各复验两种时序，覆盖选新备份时清理迟到以及关窗再开时旧记录仍可读。三种浏览器均保留新预览及焦点，确认前没有上传，确认后只写一份并打开原备份的第 2 条，源文件字节不变。另在同一构建上复验导入窗口互斥、文件选择顺序、标签页存储不可用时的回执和已保存回执丢失后的重开。56 项报告、启动器及档案回执契约测试通过。新专项已加入后续全量入口，编号 `import-receipt-cleanup`，本轮没有重跑上节的 77 组统一入口或运行 AFSIM。[本轮三浏览器回执](.cache/qa/commercial-2026-12-11/import-receipt-cleanup/verified/result.json) · [丢回执后只读恢复](.cache/qa/commercial-2026-12-11/import-receipt-cleanup/commit/result.json) · [存储不可用的回执](.cache/qa/commercial-2026-12-11/import-receipt-cleanup/lost-storage/result.json) · [56 项自检](.cache/qa/commercial-2026-12-11/import-receipt-cleanup/contracts.log)

Linux 源码桌面另用同一前端构建，让固定备份已写入但回执未到，再强退整个程序。重开真实 Electron 后用原回执只读找回第 2 条，重新预览和上传次数均为零。已保存检查点未变，桌面核对记录正常清除，最后正常退出。这组验证真实桌面的冷恢复，浏览器专项中的清理延迟仍是故障注入。[Linux 桌面实际回执](.cache/qa/commercial-2026-12-11/import-receipt-cleanup/desktop-cold-import.json)

### 2026-12-11 不同本机记录保留了不同的导入回执（U05、F03、F09）

先后真实写入停在第 1 条与第 2 条的两份备份，丢弃新备份成功回执，再刷新同一标签页。旧 Chromium 在桌面侧或浏览器备用记录还停在前一份时会查错并打开旧档。若旧值留在标签页存储，旧版能打开新档，但再次打开导入窗口时会提示已经放弃核对的旧记录。两份档案在复现时均未被覆盖。[旧版三种情况](.cache/qa/commercial-2026-12-11/import-receipt-order/before/result.json)

新提交的同一份回执使用同一个顺序标记。读取时以较新的提交为准，已经核对的旧副本不再被当作待处理，即使一种存储暂时无法删除它。旧格式仍能读取。本机桌面消息继续校验请求编号、档案编号、资料摘要和顺序标记，不更换后端的只读核对或身份校验。多个旧格式副本尚无顺序信息时，保留升级前的兼容规则。

Chromium、Firefox、WebKit 各验证四种存储情况，共 12 项。覆盖旧桌面记录、旧备用记录、旧标签页记录和迟迟无法清理的桌面旧记录。另模拟时钟回拨，确认新提交仍排在旧提交之后。每次刷新只核对并打开最新的第 2 条，不重新上传，不覆盖旧检查点，源备份不变。公开文书备份在三种浏览器重开后均只读找回原第 3 条和原讲解，没有启动模型。[固定史料回执](.cache/qa/commercial-2026-12-11/import-receipt-order/verify-final/result.json) · [公开文书回执](.cache/qa/commercial-2026-12-11/import-receipt-order/documentary/result.json)

真实 Linux 源码桌面另复验了冷重开，以及同一个桌面窗口重新载入时桌面标记与标签页标记不一致。测试先确认同一次提交在两处保有相同顺序标记，再仅在隔离配置中换回一份真实、较早的桌面回执。刷新后只读查找最新一份，保留两份检查点字节，正常清除桌面旧记录。本次身份错配由测试注入，不代表观察到了真实磁盘写入失效。未修改正式安装。[真实桌面回执](.cache/qa/commercial-2026-12-11/import-receipt-order/real-native-order.json)

用本次源码重建并执行 `--profile full --desktop --multiprocess --archival-regressions --jobs 3`，**79 组通过、0 失败、0 未运行**。逐项核对前次 77 组全部保留，新增 `import-receipt-cleanup` 和 `import-receipt-order`。三浏览器各读完 67 条固定史料并冷恢复，大备份和双后端回执均通过。54 项报告、桌面启动边界及存档回执自检单列。未发布安装包、未运行真实模型或 AFSIM。[统一回归报告](.cache/qa/commercial-2026-12-11/import-receipt-order/unified/summary.md) · [54 项自检](.cache/qa/commercial-2026-12-11/import-receipt-order/contracts.log)

### 2026-12-11 Linux AppImage 的旧版导入回执和真实讲解复验（U04、U05、U07、U08、F09、F12、F13）

用通过打包预检的独立 Python 3.11 环境重建 AppImage，隔离安装在含中文和空格的用户目录。从安装入口启动，菜单文件通过校验，安装前后 AppImage 完全一致。实际解包的 945 个阅读载荷与构建候选无差异。包内前端及 Electron 主进程和预加载脚本逐文件比对相同。前端 30 个带内容哈希的资源名也与 79 组统一回归使用的构建一致。此轮不把前次源码回归当作安装版回归。[载荷回执](.cache/qa/commercial-2026-12-11/ordered-receipt-appimage/payload.jsonl) · [前端对照](.cache/qa/commercial-2026-12-11/ordered-receipt-appimage/previous-frontend-build-parity.json) · [候选校验值](.cache/qa/commercial-2026-12-11/ordered-receipt-appimage/SHA256SUMS)

在已安装的真实窗口确认导入后扣留成功回执，并在隔离配置中留下兼容的旧格式标记。强退并由安装入口重新打开，按 **核对导入结果** 读回第 2 条，正常清除标记。随后让桌面保留上一份真实回执而标签页登记新回执。重新载入后仍打开最新档案第 2 条，两轮恢复均为零预览、零上传，两份检查点不变，最后正常退出。旧格式标记和记录错配是故障注入，没有替换正式安装或执行旧二进制升级。复验参数为 `--appimage-launcher <隔离启动器> --verify-import-order --legacy-import-order-marker`。[已安装 AppImage 回执](.cache/qa/commercial-2026-12-11/ordered-receipt-appimage/installed-order.json)

同一安装候选另从空库按 U08、U04、U07 实测 CC Switch 的本地 `qwen3.8-flash-next-iq3_s`。两次实际模型请求分别用于连接检测和《受降总览》`1.4.0` 首条公开文书讲解，均在强退前成功结束。生成后焦点在条目摘要。冷重开确认使用新冻结后端，自动找回第 1 条及原讲解，零新增模型调用和存档写入，检查点不变。未修改 CC Switch 配置，未发布测试包，未运行 AFSIM。[真实模型与冷恢复回执](.cache/qa/commercial-2026-12-11/ordered-receipt-appimage/installed-qwen/result.json)

安装模式及报告判定另有 53 项契约自检通过。[契约回归](.cache/qa/commercial-2026-12-11/ordered-receipt-appimage/qa-contracts.log)

### 2026-12-11 网关保存错误与迟到的模型连接回执（U08、F03、F10）

隔离 Chromium 中，先让真实后端成功写入加密配置，再把浏览器收到的成功应答替换为网关 503。旧版当作明确保存失败，仍允许重复按保存。另把一个已完成且返回 200 的连接测试暂留在传输层，待另一后端实际保存新模型才放行。旧版把这条回执显示为旧模型连接通过。新代码只将后端有明确错误码的加密配置写入拒绝当作未保存。含糊结果保留草稿，并提供只读核对。连接成功提示前校对回执中的模型与配置版本，并读取当前配置，避免显示已不生效的结果。[Chromium 基线](.cache/qa/commercial-2026-12-11/model-receipt-binding/before/result.json)

Chromium、Firefox、WebKit 均通过网关 503 后核对、明确写入拒绝仍可重试、迟到的旧成功拦截、模型或版本不匹配、核对接口失联、重测及服务断线。专项使用两个真实后端及模拟模型回执，核对过程不自动重发写入，不建立存档，配置密文不因连接测试变化。55 项证据门槛和配置契约自检通过。Chromium 另验证了读取、保存和模型测试等待超时后仍可继续操作，关闭窗口不锁住应用。[三浏览器专项](.cache/qa/commercial-2026-12-11/model-receipt-binding/verified/result.json) · [等待与重试专项](.cache/qa/commercial-2026-12-11/model-receipt-binding/wait-adjacent/result.json) · [契约自检](.cache/qa/commercial-2026-12-11/model-receipt-binding/contracts.log)

同一前端构建另用 Linux 源码桌面连接 CC Switch 的本地 `qwen3.8-flash-next-iq3_s`。实际通过连接检测和《受降总览》首条公开文书讲解，两次上游请求均完成。强退重开仍在第 1 条并显示原讲解，检查点不变，未重发模型请求。未运行 AFSIM。[源码桌面真实模型](.cache/qa/commercial-2026-12-11/model-receipt-binding/live-qwen/result.json)

以相同前端和新冻结后端重建并隔离安装 AppImage。包内前端与源构建逐文件一致，945 个阅读载荷没有差异。真实桌面设置只提交一次保存，确认后端已写入，再注入浏览器侧网关 503。按 **读取当前配置并核对保存结果** 找回设置，退出重开仍可查看同一配置，配置密文字节未变，未启动模型或写档。用同一安装包另走真实 Qwen 连接与首条公开文书讲解，强退冷重开恢复第 1 条，零重发、零存档写入。未更改正式安装或发布镜像与安装包。安装版故障注入的复现参数为 `--verify-model-gateway-receipt`。[真实 AppImage 网关回执](.cache/qa/commercial-2026-12-11/model-receipt-binding/appimage-gateway.json) · [安装版真实模型](.cache/qa/commercial-2026-12-11/model-receipt-binding/appimage-live-qwen/result.json) · [载荷核对](.cache/qa/commercial-2026-12-11/model-receipt-binding/appimage-payload.jsonl)

以本次源码重新运行 `--profile full --desktop --multiprocess --archival-regressions --jobs 3`，**80 组通过，0 失败，0 未运行**。逐项核对上一轮 79 组全部保留，只增加 `model-receipt-binding`。原 67 条完整固定史料阅读、三浏览器备份往返、双后端核对和 Linux 桌面退出恢复均复验通过。实际本地模型与安装包专项上述单列，不包含 AFSIM 或军事多路径点执行。[80 组统一回归](.cache/qa/commercial-2026-12-11/model-receipt-binding/unified/summary.md)

### 2026-12-11 固定档案双窗口的翻页拒绝与位置核对（U02、F02、F03）

按操作说明书 U02，用两个 Chromium 窗口分别连接两个共享隔离存档库的后端。第一种情况下，另一窗口已写入第 2 条，当前窗口提交旧位置被后端拒绝，随后读取位置的响应被注入一次 503。第二种情况下，另一后端在原子替换前真实持有写入锁，当前窗口的翻页请求被拒绝。旧界面在两种情况下都仍显示第 1 条，重新开放**下一事件**，没有只读核对按钮。[旧行为 Chromium 回执](.cache/qa/commercial-2026-12-11/archive-peer-recheck/before/result.json)

修复后，Chromium、Firefox、Linux WebKit 的两种场景均通过。未确认保存位置前仍显示第 1 条并禁用**下一事件**。**核对保存位置**只读取，不重发翻页，也不接管另一窗口的任务。另一后端尚持有写入锁时，核对仍不能把旧档当成最终结果。完成写入后核对到第 2 条，文件内容不变，键盘焦点回到**下一事件**，再按一次才写入第 3 条。独立运行 `python -m tools.qa.archive_peer_recheck --frontend frontend/dist --out <新的回执目录> --engines chromium firefox webkit`。此项纳入统一入口 `--multiprocess`，不调用模型或 AFSIM。[三浏览器专项回执](.cache/qa/commercial-2026-12-11/archive-peer-recheck/verified/result.json)

在 390 像素视口用三浏览器另测保存位置读取正常的分支。另一后端写到第 3 条后，旧窗口从第 1 条发出的请求被拒，并自动只读同步到第 3 条，无需按核对按钮。随后显式翻页才到第 4 条。三个浏览器均只有一次被拒请求和一次成功写入，没有未捕获的页面错误。[窄屏正常同步回执](.cache/qa/commercial-2026-12-11/archive-peer-recheck/narrow-healthy-read/result.json)

补测保留原档案编号、摘要和条号，但在读取回执里截短封存条目列表的 HTTP 200。初次修复的构建误接受这份回执。最终构建要求核对读回的条目与封存内容一致。三浏览器均保留第 1 条、保留核对按钮并禁止推进，直到读到完整快照后才显示第 2 条，核对期间零写入。[中间构建失败回执](.cache/qa/commercial-2026-12-11/archive-peer-recheck/partial-before/result.json) · [最终双窗口专项](.cache/qa/commercial-2026-12-11/archive-peer-recheck/final-verified/result.json)

最终构建在三种浏览器按手册复测 U01、U02、U03、U05、U06、U07 和 U08 的地址校验。冷启动都回到原档第 2 条，核对无写入；模型连接失败为注入，未请求模型。另复测翻页回执异常及跨窗口预览读取的既有保护。前端类型、生产构建和 52 项报告判定自检通过。[手册走查回执](.cache/qa/commercial-2026-12-11/archive-peer-recheck/final-manual-walkthrough/result.json) · [翻页回执](.cache/qa/commercial-2026-12-11/archive-peer-recheck/final-advance/result.json) · [预览回执](.cache/qa/commercial-2026-12-11/archive-peer-recheck/final-preview-position/result.json)

用最终构建另做 390 像素 Chromium 实测。在第一后端持有写入锁且尚未替换旧文件时，强制退出这一个隔离后端。第二个后端继续提供服务。旧窗口先收到明确的写入拒绝，再按**核对保存位置**，核对到未改动的第 1 条，没有自动写入。再手动按一次**下一事件**才到第 2 条。[隔离后端强退回执](.cache/qa/commercial-2026-12-11/archive-peer-recheck/final-writer-terminated/result.json)

在首次修复构建上执行统一入口，**81 组通过，0 失败，0 未运行**，比上一轮新增 `archive-peer-recheck`。补强完整封存内容校验后，再以最终构建执行 `--profile full --desktop --multiprocess --archival-regressions --jobs 4`，原 81 项编号全部保留，**81 组通过，0 失败，0 未运行**。实际运行的前端与最终构建逐文件一致。67 条连续阅读、末条备份迁移、Linux 源码桌面退出及快捷键恢复均通过，双窗口用例明确验证了残缺的 HTTP 200 不算核对成功。[最终构建统一回归](.cache/qa/commercial-2026-12-11/archive-peer-recheck/final-unified/summary.md) · [首次修复构建统一回归](.cache/qa/commercial-2026-12-11/archive-peer-recheck/unified/summary.md) · [手册与复测报告](.cache/qa/commercial-2026-12-11/archive-peer-recheck/manual-validation-zh.md)

另补测 U02 的双窗口末条场景。使用《万家岭战役》`2.3.26`，先在隔离后端真实读取到第 66 条，复制检查点到三种浏览器各自的共享测试库。第一窗口保存第 67 条。第二窗口收到旧位置拒绝，首次查询保存位置由隔离后端返回 503，仍显示第 66 条并禁用推进。再次核对后显示第 67 条及**已读完**，键盘焦点回到**阅读操作**。三种浏览器都成功导出 29,139,422 字节的紧凑备份，文件摘要与响应一致。重新打开仍在第 67 条，检查点不变。复现用 `python -m tools.qa.archive_peer_recheck --frontend frontend/dist --out <新的回执目录> --terminal`。[三浏览器末条回执](.cache/qa/commercial-2026-12-11/archive-peer-recheck/final-terminal-verified/result.json)

末条专项最先两次在 Linux WebKit 观察到翻页请求预检后中断，未收到预期的 409，保留为未通过。之后将旧窗口实际带到前台并等上一笔进度读取完成，在不改变业务判据的情况下重新执行，三浏览器均通过。未将该时序现象判为已定位的产品缺陷。另在 WebKit 明确注入翻页请求中断，验证没有确认回执也能找回真实末条，未补发翻页，仍可导出和重开。[首轮 WebKit 记录](.cache/qa/commercial-2026-12-11/archive-peer-recheck/final-terminal-race/webkit/browser.log) · [改用后端注入的第二次记录](.cache/qa/commercial-2026-12-11/archive-peer-recheck/final-terminal-backend-fault/webkit/browser.log) · [明确注入中断的回执](.cache/qa/commercial-2026-12-11/archive-peer-recheck/final-terminal-transport/result.json)

### 2026-12-11 网页升级后保留模型设置与出处登记入口（U02、U05、U08、F08、F10）

让 Chromium 打开旧工作台，分别拒绝旧版模型设置和档案出处登记的独立脚本及样式。旧工作台能读原档案，导入弹窗也能打开，但设置只显示空弹窗，出处登记只展开空区域，后端没有收到这两次数据读取。两个核心模块改为随工作台加载，模型设置的表单和数据读取仍等用户第一次按键才启动。[旧版 404 回执](.cache/qa/commercial-2026-12-11/archive-upgrade-assets/before/result.json)

当前构建在 Chromium、Firefox 和 Linux WebKit 中打开已保存第 2 条，然后使旧页面后续请求的前端脚本和样式全部返回 404。两个出处登记入口仍正确显示 `1.4.0`，导入可打开和取消，模型设置可打开、关闭、重开及撤销草稿。实际只读取一次设置，两次核对出处，档案与设置零写入，检查点字节不变。额外请求一个已加载的脚本，确认确实收到 404。此项加入统一验收，也可用 `python -m tools.qa.archive_upgrade_assets --frontend frontend/dist --out <新的回执目录>` 单独复测。此条浏览器专测不调用真实模型或 AFSIM。[三浏览器专项回执](.cache/qa/commercial-2026-12-11/archive-upgrade-assets/verified-cutoff/result.json)

同一构建的 Linux 源码桌面另用 CC Switch 本地 `qwen3.8-flash-next-iq3_s` 实际测试首次打开设置、连接和《受降总览》首条公开文书讲解。两次上游调用均正常完成。强退后由新后端打开原档第 1 条，已保存讲解仍可读，检查点未改，无追加模型调用。它不代表安装包重新发布或 AFSIM 实际运行通过。[真实模型与桌面冷恢复](.cache/qa/commercial-2026-12-11/archive-upgrade-assets/live-qwen/result.json)

合并文件后的入口脚本与样式合计 gzip 325,679 字节。旧版入口加上原本就会在启动时请求的模型设置文件，合计 325,619 字节。这里只比较这些构建文件的 gzip 大小，不代表启动耗时或整个页面的流量。

同一最终构建完成统一回归，**82 组通过，0 失败，0 跳过**。上一轮 81 个用例编号均保留，只增加 `archive-upgrade-assets`。新用例核对了真实的 404 故障控制、两个出处入口和零写入；原有 67 条连续阅读、大备份迁移、Linux 桌面强退与冷恢复均通过。[最终构建统一回归](.cache/qa/commercial-2026-12-11/archive-upgrade-assets/unified/summary.md) · [本轮专项报告](.cache/qa/commercial-2026-12-11/archive-upgrade-assets/report-zh.md)

### 2026-12-10 Linux AppImage 的冷重开与断线恢复（U04、U07、F12、F13）

重建一份隔离 AppImage 并安装到含中文和空格的测试目录。新旧包对照使用同一份已保存公开文书。先强退桌面，确认包内后端退出并由下次启动重新拉起，再在桌面页面重载时对进度接口注入 503。旧包可读第 1 条但锁住换档，没有核对入口。新包可独立读取原档。进度与核对两个接口同时失联时，允许离开当前档，但不会开放翻页。只恢复核对接口后，按 **核对保存位置** 找回第 1 条，能往返两个档案。两份检查点字节不变，浏览器零写入，原选择仍保存在桌面。故障测试全程不启动模型。复现参数为 `--cold-progress-archive`。 [新旧包对照及范围](.cache/qa/commercial-2026-12-10/linux-cold-status-candidate/summary.md)

解包后的 945 个阅读载荷文件与同一构建一致。包内前端逐文件匹配上轮 74 组回归所用快照，Electron 脚本与源码一致。另验截断更新被拒，旧包和四个配套文件未改，完整升级保留档案及隔离模型配置；冷重开在第 2 条，确认后手动推进才到第 3 条。70 项打包、安装和报告自检通过。单独运行的真实本地 Qwen 从空库生成首条讲解，强退重开后仍在第 1 条，无模型请求重发。未替换日常安装、未发布、未升级 Debian 或便携包，未运行 AFSIM。

### 2026-12-10 安装器在替换文件途中被强退（U07、F13）

用真实安装器加轻量可运行夹具，在不同重命名完成后执行 `SIGKILL`。修复前，提前换掉的启动器会使旧程序读取新项目；首次安装先写出菜单后，用户可看到入口但启动返回 127。修复后先安放已校验的完整 AppImage，再更新启动器，最后发布图标和菜单。正常写入异常仍逆序回退。若某一步不能回退，保留此前已就位的依赖和恢复文件，不再把只能配合新包的启动器留给旧包。3 项新故障回归和既有回退回归通过，共 73 项自检。[基线与回归明细](.cache/qa/commercial-2026-12-10/appimage-install-interruption/summary.md)

用两个真实 AppImage 分别在「换完程序」「换完启动器」后强退安装器。两个测试都启动完整新包并从包内后端只读恢复原档第 2 条，存档、原模型配置及隔离密钥文件字节不变。第一种仍读原项目，第二种已经按明确选择使用新项目。重新安装后可以确认所选项目，用户手动继续才到第 3 条。截断包也再次受控拒绝，原安装五个文件不变。测试仅限隔离安装进程强退，不代表断电验收，不替换日常安装，也不启动模型或仿真。

另在全新隔离安装中刚写出应用菜单便强退。桌面快捷方式还没发布，已有菜单指向的启动器和完整 AppImage 已可用。通过该启动器启动包内后端并打开固定史料，正常退出后再次重开仍在第 2 条，零冷启动写入。[首次安装桌面回执](.cache/qa/commercial-2026-12-10/appimage-install-interruption/first-menu-native.json)

### 2026-12-10 读取上次导入记录时不叠开模型设置（U05、U09、F09、F11、F12）

隔离 Chromium 使用受控延迟替代桌面导入记录读取。旧版先等待读取，界面仍无导入窗口。期间触发模型设置菜单，随后让读取返回。实际同时出现两个模态窗口，焦点从正在编辑的模型表单跳到了导入窗口。[旧版对照](.cache/qa/commercial-2026-12-10/import-modal-before/result.json)

修复后，导入窗口立即显示读取状态，文件输入在记录读取前不可用，**取消**和 Esc 可关闭窗口。Chromium、Firefox、Linux WebKit 分别验证设置快捷键不打断现有弹窗，取消后迟到结果既不重新弹窗，也不夺走设置焦点或覆盖草稿。按 Esc 关闭后立即重开，先返回的旧结果也不改变新窗口。能重新读取原导入记录，有待核对记录时聚焦核对按钮，无记录时聚焦文件选择。用例未提交导入或设置写入，浏览器无未捕获异常。38 项验收报告自检通过。[三浏览器延迟注入回执](.cache/qa/commercial-2026-12-10/import-modal-after-keyboard/result.json)

另在隔离的 Linux 源码桌面按 `--verify-import-encoding` 验证真实文件选择。主文件与配套文件的两次损坏 UTF-8 选择均被本地拒绝，接受正确备份后只预览并提交一次。强退后只读核对原回执，保留第 2 条和原始标题，检查点不变，零重新上传。此专项与浏览器延迟注入分开记录，不计入统一用例数。[桌面操作回执](.cache/qa/commercial-2026-12-10/import-modal-native-encoding/run/isolated-desktop-49ic0s60/browser.log)

当前源码完整回归 **69 组通过、0 失败、0 未运行**。保留原 68 组，只增加 `import-modal-open`。三浏览器手册走查、67 条完整阅读、紧凑备份往返、双后端回执以及 Linux 源码桌面快捷键和恢复均通过。未调用真实模型、更新安装包或执行实际军事推演。[逐项验收报告](.cache/qa/commercial-2026-12-10/unified-after-import-modal/run/summary.md)

### 2026-12-10 连接测试期间另一后端保存时丢弃旧结果（U08、F02、F10）

两个独立的隔离后端共享同一份加密配置。用可控的模型连接返回暂挂第一个后端的测试，在它等待时让第二个后端实际保存新模型。旧版测试返回 200，Chromium 界面仍显示旧模型「连接通过」，而实际保存的配置已更新。[旧版复现](.cache/qa/commercial-2026-12-10/model-connection-stamp-before/result.json)

新版在返回前复核配置版本。同一后端仍不能在测试期间保存，另一后端仍可保存。接口实测旧成功和旧失败均返回 409，不显示为当前配置的结果。没改配置时，注入的连接失败仍按原规则返回 502。Chromium、Firefox、Linux WebKit 均验证旧结果不显示，先读取最新配置，再成功测试新模型的夹具返回，测试不改密文。配置专项 43 项和验收报告自检 39 项通过。并发专项使用模拟模型返回，不调用真实 Qwen 或 DSH 运行时。[接口和界面回执](.cache/qa/commercial-2026-12-10/model-connection-stamp-after/result.json)

另在隔离的 Linux 源码桌面用 CC Switch 选用真实本地 `qwen3.8-flash-next-iq3_s`。服务清单核对、连接测试以及《受降总览》`1.4.0` 首条公开文书讲解均通过。两次上游请求均发生在强退前，冷重开读取第 1 条及原有讲解，检查点不变，零模型重发。真实模型专项不计入离线统一回归，未运行军事推演。[真实连接及文书回执](.cache/qa/commercial-2026-12-10/model-connection-stamp-live-qwen/result.json)

首次统一回归进程以 143 终止，保留原始输出，不计为完整验收。以相同源码独立重跑，**70 组通过、0 失败、0 未运行**。逐项比对保留原 69 组，只新增 `model-connection-stamp`。三浏览器手册走查、全 67 条固定史料阅读、备份往返、双后端配置与导入、Linux 源码桌面异常恢复均通过。未更新安装包、未执行 AFSIM 或实际军事推演。[首轮中断记录](.cache/qa/commercial-2026-12-10/unified-after-model-connection-stamp/run/interruption.md) · [独立重跑逐项报告](.cache/qa/commercial-2026-12-10/unified-after-model-connection-stamp-retry/run/summary.md)

### 2026-12-10 窄窗口模型设置冲突后的键盘恢复（U08、F10、F11）

旧版 Chromium 在 320×420 像素下，从键盘发起连接测试后遇到另一后端更新配置，虽然已拦截旧结果，但冲突说明和重新读取按钮都在设置内容区的可视范围之外，焦点也未到重新读取按钮。[旧版回执](.cache/qa/commercial-2026-12-10/model-conflict-focus-before/result.json)

修复后，Chromium、Firefox、Linux WebKit 均验证冲突说明及恢复按钮同时可见，按 Enter 可重新读取，再按 Enter 测试当前配置，不自动重测。若用户主动把焦点移到**完成**，迟到结果不抢回焦点。另在既有双后端保存冲突用例中检查读回后保留本窗口草稿，焦点回到**保存配置**，等待用户确认。连接专项不写配置或存档，未调用真实模型。40 项验收报告自检通过。[三浏览器专项回执](.cache/qa/commercial-2026-12-10/model-conflict-focus-after/result.json)

完整跑了 71 组，**70 组通过、1 组未通过、0 组未运行**。保留原 70 组，新增的 `model-conflict-focus` 通过。唯一未通过是 `archive-launch-storage` 的 Firefox 分支在成功找回档案后等待全页网络空闲超时。原日志同时记录连续的状态轮询请求。脚本改为核对选中的存档及恢复记录，再等待当前档案的一次成功状态读取后重开，以避免在 WebKit 正中断该读取时触发访问错误。随后三浏览器定向复测通过统一报告的原判据，并额外核对重开后仍选择同一存档。未把定向复测计为一次全量全绿。未更新安装包、调用真实模型或执行军事推演。[首轮逐项报告](.cache/qa/commercial-2026-12-10/unified-after-model-conflict-focus/run/summary.md) · [定向复测回执](.cache/qa/commercial-2026-12-10/model-focus-archive-storage-retest-settled/result.json)

### 2026-12-10 真实本地 Qwen 的并发连接测试（U08、F02、F10）

两个隔离后端共享一份临时加密配置。通过只读 CC Switch 配置，连接真实本地 `qwen3.8-flash-next-iq3_s` 并核对服务模型清单。中继先接收完整且成功的旧测试模型结果，再暂缓将其交给第一个后端。第二个后端把同一模型的超时从 45 秒保存为 70 秒后，才放行旧结果。旧请求返回 409；读取 70 秒配置后，明确重测返回 200，且回执绑定最新配置版本。两个上游模型响应均为 200 并正常结束，测试未改写加密文件或创建存档，不涉及推演。初试有一条请求在中继边界被拒绝，未转发模型，单独保留。[真实并发回执](.cache/qa/commercial-2026-12-10/model-connection-stamp-live-conflict-verified/result.json) · [初试边界记录](.cache/qa/commercial-2026-12-10/model-connection-stamp-live-conflict/result.json)

测试脚本修正后，以当前源码重新构建并完整重跑。**71 组通过、0 失败、0 未运行**，与首轮用例集合完全一致。原先 Firefox 超时的 `archive-launch-storage` 在统一运行中此次通过所有三种浏览器，也重新验证了完整阅读、备份往返、双后端一致性、Linux 源码桌面异常恢复和快捷键。真实 Qwen 并发专项独立执行，不计入这 71 组。未更新安装包、未执行 AFSIM 或实际军事推演。[统一重跑报告](.cache/qa/commercial-2026-12-10/unified-after-model-focus-harness/run/summary.md)

2026-12-10 纳入窄屏地图焦点、跨窗口同步残缺快照、桌面强退后问答及复盘出处往返后，从当前源码重新构建并运行完整入口。41 组全部通过，0 失败，0 未运行，另有 13 项验收入口自检通过。Chromium、Firefox 和 Linux WebKit 各完成 66 次推进，冷重开和紧凑备份往返均保留第 67 条。公开文书夹具完成 12 条；末条回执丢失后仍确认读完，冷重开零额外提交。实际强退桌面后，两项已保存的问答和复盘均从原档找回，可按键往返出处，检查点不变、零写入。逐项结果见 `.cache/qa/commercial-2026-12-10/unified-with-review-and-peer-preview/summary.md`。本次统一验收未调用真实 Qwen，也未执行多路径点或完整推演。

2026-12-10 运行上述完整统一验收，37 组通过，0 失败，0 未运行。Chromium、Firefox 和 Linux WebKit 各完成 66 次推进到第 67 条，冷重开没有额外写入，紧凑备份往返保留第 67 条。公开文书夹具从第 1 条读到第 12 条，共提交 11 次，末条回执丢失后仍恢复完成状态，冷重启零额外提交。三浏览器均通过 7 组档案异常回归。实际终止 Linux 桌面管理的后端后，原窗口连接新进程，没有采用异常快照，只读核对回到第 2 条，手动推进后才到第 3 条。另有 9 项验收入口自检通过。逐项证据见 `.cache/qa/commercial-2026-12-10/unified-archive-verified/summary.md`。

纳入底图自动离线及恢复按钮遮挡回归后，用同样的完整参数从当前源码重跑，38 组通过，0 失败，0 未运行。Chromium、Firefox、Linux WebKit 再次读完 67 条，备份往返和冷重开均保持末条，无重复写入。12 条公开文书夹具、三浏览器档案异常组、Linux 双后端回执和桌面强退重连均通过。逐项证据见 `.cache/qa/commercial-2026-12-10/unified-with-map-fallback/summary.md`。此次统一入口未调用真实模型或执行推演；用同一份前端产物和新冻结后端构建的 Linux 三格式、真实 Qwen 和满盘专项另见 `.cache/qa/commercial-2026-12-10/linux-map-current-candidate/summary.md`。

2026-12-09 用 `--profile full --desktop --multiprocess` 从当日源码构建并验收，28 组通过，0 失败，0 未运行。17 组浏览器用例及备份往返均覆盖 Chromium、Firefox 和 Linux WebKit。三个浏览器从第 1 条读到第 67 条，冷重开及备份往返均保留第 67 条。四组双后端用例通过写入中保护、强退与回执核对。Linux 源码桌面强制退出后可只读核对导入和删除，未自动补发写请求。另有 5 项验收入口自检通过。汇总和逐项回执在 `.cache/qa/commercial-2026-12-09/fixed-reader-integrated-multiprocess/`。

2026-12-10 用相同参数从修复后的源码重建并复测，28 组通过，0 失败，0 未运行，另有 5 项验收入口自检通过。Chromium、Firefox、Linux WebKit 均完成 66 次推进到第 67 条。冷重启及紧凑备份往返后均保留第 67 条，无页面异常、重复写入或检查点变化。四组 Linux 双后端回执用例通过。Linux 源码桌面正常退出码为 0，故障注入强退码为 -9，冷重开能核对已导入的第 2 条及删除结果。汇总见 `.cache/qa/commercial-2026-12-10/fixed-reader-post-documentary/result.json`。未重新打包，未执行多点路线、DSH 或 AFSIM 实际推演。

2026-12-10 在史料出处绑定修复后，以本次生产构建另行复测公开文书讲解。Chromium 使用模型夹具从首条读到第 12 条，共提交 11 次推进。末条写入返回 HTTP 200，浏览器丢失回执后仍找回完成状态。冷重启换用新进程，复开时检查点逐字节不变，没有再次提交，也没有未捕获页面异常。4 项双后端讲解并发回归通过，覆盖跨进程发现新建及导入档案、同档重新初始化、同 ID 重导和读写一致性。回执见 `.cache/qa/commercial-2026-12-10/documentary-terminal-post-review/result.json` 与 `.cache/qa/commercial-2026-12-10/documentary-concurrency-post-review.log`。本次未调用本地 Qwen 或执行 AFSIM。

2026-12-10 在讲解档案并发读取、导入和删除修复完成后，再次从当前源码执行 `--profile full --desktop --multiprocess`，28 组通过，0 失败，0 未运行。Chromium、Firefox 和 Linux WebKit 各完成 67 条固定史料、备份导入和冷重开；四组双后端及 Linux 源码桌面强退回执恢复通过。汇总见 `.cache/qa/commercial-2026-12-10/fixed-reader-after-archive-hardening/result.json`。

同一源码下，公开文书 12 条完整阅读及冷重开、6 项讲解档案双后端回归通过。真实 `qwen3.8-flash-next-iq3_s` 再次完成《终战诏书》问答和复盘，桌面强退后只读恢复两项，零写入、零模型请求，检查点逐字节不变。真实模型首轮复测的 502 由验收中继此前额外限制四轮请求造成；现去掉重复上限，由应用本身的运行预算控制，另有 3 项中继边界回归通过。首轮证据见 `.cache/qa/commercial-2026-12-10/qwen-desktop-after-archive-hardening/model-calls.json`，通过回执见 `.cache/qa/commercial-2026-12-10/qwen-desktop-after-archive-budget-retest/result.json`。本轮未重新打包，也未执行 AFSIM 或多路径点推演。

## 2026-12-09 三浏览器完整阅读、末条键盘操作与备份（F01、F09、F11）

基线在 Chromium 从首条读至第 67 条时复现键盘焦点丢失。按钮变为「已读完」后不能再取得焦点，键盘用户不能从原位置直接继续操作。修复后，最后一次按 Enter 完成阅读时，在读者未移走焦点的前提下，将焦点移到「阅读操作」。

Chromium、Firefox 和 Linux WebKit 均在 390 像素视口从第 1 条完整推进 66 次。逐次核对预期游标、封存版本和存档身份，耗时约 67–70 秒。不允许末条继续推进。三个浏览器都从末条焦点用键盘进入阅读操作并发起真实下载，每份紧凑备份 29,139,422 字节，落盘 SHA-256 与该响应一致。完成后及重启均无额外写入、无未捕获页面异常，检查点逐字节不变。21 项界面契约、前端类型检查和构建通过。

在跨浏览器阅读命令上添加 `--complete-reader` 可复现。汇总、逐条耗时与修复前后截图见 `.cache/qa/commercial-2026-12-09/reader-terminal-keyboard/summary.json` 及对应运行目录。此处验收的是固定史料阅读全程，不是运动推演全程。

## 2026-12-09 封存版本列表无回执时的超时与重试（F05、F10、F11）

旧版实际收到固定史料版本请求后，如果响应一直未送达，390 像素视口里只显示正在读取，没有重试入口。现在列表读取达到 8 秒会明确提示超时，仍禁止在版本未确认时建档。键盘重试失败时焦点回到重试按钮，成功后移到版本下拉框。原请求迟到不会覆盖后一次结果。

Chromium、Firefox 和 Linux WebKit 各用独立档案，依次验证无回执、部分版本不可读、刷新时断线、手动重试。返回资料库后搜索词不变，重试后仍保留手选的可读旧版。故障期间零建档请求，明确打开后各只建档一次。重启后仍在第 1 条，同一检查点逐字节不变。21 项界面契约、2 项后端专项、前端类型检查、生产构建及 Chromium 常规阅读回归通过。

在跨浏览器阅读命令上添加 `--inventory-retry` 可复现，回执见 `.cache/qa/commercial-2026-12-09/source-inventory-retry/{baseline,final}/result.json`。仅覆盖固定史料版本目录与打开流程，未调用模型或执行运动推演。

## 2026-12-09 固定史料出处核对的超时与切换版本（F05、F08、F11）

固定档案出处核对原来在响应一直未到时停在加载界面，没有重试入口。现在约 8 秒后允许手动重试，不阻挡打开和阅读档案。缺少必需字段的成功响应提示核对失败，不渲染部分结果。兼容旧接口缺少可选逐阶段登记时，会保留正确的版号并明确标示该项缺载。

在 390 像素宽的 Chromium、Firefox 和 Linux WebKit 验证实际响应延迟、缺少字段、迟到旧版和键盘重试。失败后焦点回到重试，成功后移到结果版号。切换版本后，迟到的旧版结果不覆盖当前版。打开前的出处核对无写入，明确打开后只登记一次，在阅读页核对同一版。重启后仍在第 1 条，检查点逐字节不变。21 项界面契约、2 项后端专项、前端类型检查和生产构建通过。

在跨浏览器阅读命令上添加 `--archive-comparison` 可复现。回执见 `.cache/qa/commercial-2026-12-09/archive-provenance-retry/{baseline,final}/result.json`。测试只读出处登记，不执行推演。

## 2026-12-09 三种浏览器的固定史料阅读与筛选（F01、F06、F08、F11）

Linux WebKit 的原生下拉外观把史料筛选框绘成近白背景，原主题的浅色选项文字难以辨认。固定史料的类型、阶段、关联项和日期口径筛选改用与工作台一致的深色外观，保留原生选择控件和强制高对比度模式的默认表现。修复前后的 WebKit 控件截图均已保存。

Chromium、Firefox 和 Linux WebKit 各自从资料库打开同一封存版本但分别登记存档。在 390 像素下用键盘连续读到第 3 条，按文书类型筛选，预览第 5 条并逐项比对 3 处地点及出处。返回后焦点回到原结果。开启预览时刷新会恢复第 3 条，不把预览误记为进度。重启后端并以 1440 像素打开新浏览器上下文，三份档案仍各自在第 3 条，检查点逐字节不变，恢复没有写请求或未捕获页面异常。21 项界面契约检查、前端类型检查和生产构建通过。

复现命令为 `python -m tools.qa.full_fixed_reader_browser --engines chromium firefox webkit --out <测试目录>`，需安装对应的 Playwright 浏览器引擎。回执与截图在 `.cache/qa/commercial-2026-12-09/cross-browser-reader/`。本轮未验证真机 Safari、安装包、模型或 AFSIM。

### 工作台加载后不再依赖额外下载史料面板

旧版单独的史料面板脚本加载失败时，已打开的档案仍在，但史料页留白。试用提示加普通重载只能恢复 Chromium 和 Firefox，Linux WebKit 在实际收到 HTTP 503 后仍可能不重新取同一模块。因此把核心史料面板并入首屏资源，而不是依赖用户刷新尝试。入口 JS 的 gzip 体积增加约 18 kB，非核心分析模块仍按需载入。

Chromium、Firefox 和 Linux WebKit 均在浏览器拒收后续前端脚本和样式的情况下，成功打开史料面板并预览第 5 条。后端 API 保持在线，保存位置仍在第 3 条，没有附加资源请求、额外写入或页面异常。刷新和冷重启后仍保留第 3 条，检查点逐字节不变。前端类型检查、生产构建、21 项界面契约和 Chromium 常规阅读回归通过。追加 `--history-panel-load` 可复现，回执见 `.cache/qa/commercial-2026-12-09/history-panel-load/bundled-final/result.json`。未涵盖首次打开应用时已离线的场景。

后续阻断独立工作台和导入资源时，基线能保存首条，却只显示页头，导入按钮也没有弹窗。工作台和备份导入窗口现一并随入口加载，入口 JS 的 gzip 体积在上一轮基础上增加约 7 kB。三种浏览器在启动时拦截这三项独立资源、进入档案后拦截额外 JS 与 CSS，仍能打开工作台、阅读并预览史料，从启动页和工作台均可打开导入窗口。无效 JSON 仍在本地被拒绝，Escape 可关闭窗口，不改动保存的位置。冷重开仍在第 3 条。另用 Chromium 验证实际紧凑备份下载、校验重试和显式导入，冷重开仍在第 67 条。入口仍为 `--history-panel-load`，回执在 `.cache/qa/commercial-2026-12-09/core-ui-assets/`。此测试未模拟首次应用入口文件或后端不可用。

再检查首次打开页面，基线中独立启动页脚本失败和主脚本失败均只留下空白。启动页现直接随应用入口加载。主脚本与主样式都不可用时，由 HTML 提供静态提示和同页重载链接，不要求已载入任何 JavaScript。Chromium、Firefox 和 Linux WebKit 均验证了在资源恢复后按键重载能进入同一后端，故障期间没有写入。重载后仍通过工作台、只读查阅及导入窗口回归，冷重开保留第 3 条及原检查点；Chromium 另复测了版本超时和保留手选版本。21 项界面契约、类型检查和生产构建通过。回执及截图见 `.cache/qa/commercial-2026-12-09/launch-shell-recovery/`，复现入口为 `--history-panel-load`。未重新验收安装包，也不把提示可见当作离线可用。

Linux 源码 Electron 随后用独立副本和实际 `file://` 窗口验证了两种情况。缺少主 JS/CSS 时，静态重载入口仍可用。缺少整个 `index.html` 时，原生「窗口恢复」对话框打开。分别恢复缺失文件后，按键回到原本的本地页面，与同一后端继续阅读第 2 条。未产生新档案或重做翻页，存档和启动记录逐字节不变，正常退出后各自的后端也退出。常规桌面退出和冷恢复同轮通过。复现入口为 `python -m tools.qa.desktop_exit_lifecycle <测试目录> --verify-startup-assets`，回执和截图见 `.cache/qa/commercial-2026-12-09/desktop-startup-assets/`。未改动源构建或本机安装版。

## 2026-12-09 固定史料窄屏页头的翻页与状态断线（F01、F03、F10、F11）

三种浏览器均复现了 320 CSS 像素时阅读计时覆盖已保存条目编号的问题。修复后，宽度不超过 420 像素的固定史料工作台在上行显示保存位置，下行显示状态和操作。等待前后页头高度不变，其他工作台布局不受影响。

Chromium、Firefox 和 Linux WebKit 各自从第 1 条发起一次键盘翻页，在检查点提交前暂停后端。取消按钮正常可用时和故意断开一次进度请求时，条目编号、日期区域、状态和按钮都保持分离，按钮未被裁切。状态失联时取消按钮按原规则暂不可用。释放后各仅保存一次，读至第 2 条且焦点回到翻页按钮。冷重开停在原位置，检查点逐字节不变。390 像素的阅读、筛选、预览和刷新恢复也在三种浏览器回归通过。

在跨浏览器阅读命令上添加 `--narrow-controls` 可复现。修复前后回执和截图在 `.cache/qa/commercial-2026-12-09/reader-320/`。21 项界面契约、前端类型检查和生产构建通过。本组未在真机执行，也未触发模型或运动推演。

### 窄屏页头完整显示保存日期

三种浏览器的基线都在 320、390 和 480 像素截断史料日期、时间范围和文书日期。固定史料页头现在在 480 像素及以下将日期放在条目编号下方，允许换行，不再以省略号隐藏日期。文书日期与事件日期仍分开标示，只读预览不替换保存日期。

Chromium、Firefox 和 Linux WebKit 在 320、390、480 与 1440 像素共完成 36 组可见区域校验。320 像素下翻页、进度断线及后端重启另行复测，日期、状态和按钮互不遮挡，进度保存一次。21 项界面契约、前端类型检查和生产构建通过。回执及截图见 `.cache/qa/commercial-2026-12-09/reader-date-narrow/`，复现入口为 `tools/qa/archive_saved_date_browser.js` 及 `--narrow-controls`。

## 2026-12-09 只读预览失败后的键盘重试（F03、F06、F11）

在 390 像素宽的 Chromium、Firefox 和 Linux WebKit 复现两处焦点丢失。预览读取失败时，正获得焦点的取消按钮随等待区消失。返回保存位置时，按钮在核对期间被浏览器移出焦点，失败后也未恢复。

修复后，读取失败只在焦点原本位于取消按钮时将焦点还给原结果。原结果已被筛掉则返回查找框，焦点已移到其他控件时不打断读者。返回按钮在核对期间保留焦点但不接受重复触发。模拟一次 HTTP 503 后，三个浏览器都可直接按 Enter 重试，预览期间没有额外写入，保存位置仍在第 3 条。重启后检查点逐字节不变。

标准跨浏览器阅读命令已包含这些断言。另用 Chromium 复测了实际预览超时、加载取消、旧后端回退和读到其他客户端的新保存位置，6 组通过。21 项界面契约、前端类型检查和生产构建通过。修复前后和生命周期回执在 `.cache/qa/commercial-2026-12-09/preview-keyboard-recovery/`。不计入运动执行验收。

### 只读预览成功后保留读者主动切换的焦点

基线在 390 像素宽的 Chromium、Firefox 和 Linux WebKit 均复现。真实预览请求成功时把焦点从查找框移到预览标题，返回保存位置成功时把焦点从筛选器移回旧结果。修复后，如果读者已移到仍可使用的控件，响应只更新内容，不移动焦点。焦点仍在原操作时，正常移到预览标题或还给结果，失败后仍能用键盘重试。

标准跨浏览器阅读命令在真实后端成功响应上验证这两条时序，保留关键词、筛选值与第 3 条保存位置。冷重启恢复没有写入请求，检查点逐字节不变。回执见 `.cache/qa/commercial-2026-12-09/reader-success-focus/`。仅针对固定史料阅读，不执行模型或 AFSIM。

### 输入法取消组合不关闭史料抽屉

旧版在查找框收到带输入法组合标记的 Esc 时，会阻止该键并关闭抽屉。现在浏览器标记为合成中或使用兼容的组合键码时，抽屉不接管 Esc。普通 Esc 仍能关闭抽屉并将焦点还给「史料」标签。

Chromium 基线复现两种标记下的误关闭。修复后在 Chromium、Firefox 和 Linux WebKit 注入两种键盘事件，搜索词和焦点保留，后续筛选、只读预览及冷重开通过，没有额外写入或存档变化。Linux 源码 Electron 的普通快捷键、全屏和退出恢复也通过了回归。21 项界面契约、前端类型检查和生产构建通过。证据见 `.cache/qa/commercial-2026-12-09/reader-ime-escape/`。本专项模拟浏览器组合事件，未接入系统输入法的候选窗口。

### 2026-12-10 窄屏抽屉遮住地图时的键盘焦点

Chromium 390 像素基线在第 5 条只读预览打开时，Tab 仍能聚焦被侧栏盖住的「恢复在线底图」，实际点位命中的是预览抽屉。修复后，固定史料在窄屏侧栏打开时暂时禁用后方地图的交互焦点，不卸载地图。Esc 收起侧栏后回到原标签，明确选择「专注地图」可重新用键盘操作地图。宽屏仍可同时操作地图和抽屉。宽屏同时开启两个侧栏再缩窄时，只保留正在用的侧栏和焦点；若变化前焦点在地图上，则移到可见的侧栏标签。

Chromium、Firefox 和 Linux WebKit 实测 390、820、1440 像素切换。第 5 条只读预览保留，保存位置仍为第 1 条，全程无额外写入或未捕获页面异常。冷重开检查点逐字节不变。新增 `--narrow-map-focus fixed`，并加入完整固定史料验收。基线、三浏览器回执和截图分别见 `.cache/qa/commercial-2026-12-10/narrow-map-focus-baseline/` 和 `narrow-map-focus-verified/`。本轮修改只针对固定史料工作台，未更新安装包或执行推演。

随后在隔离 Linux 用户目录安装重建的 AppImage。在私有 Xvfb 上实际调整同一个 Electron 窗口为 1440 × 900、960 × 780，再恢复到 1440 × 900；对应页面视口宽度一致，原生菜单占用 29 像素高度。不使用浏览器设备模拟。缩窄时焦点回到史料标签，Tab 跳过后方地图，原第 5 条预览保留。放宽后原预览焦点保留，按 Esc 和「专注地图」可重新进入地图。全屏回归、强退后冷重开以及 40 项打包和验收工具自检通过。原存档保持在第 2 条，用户明确推进后才到第 3 条。945 个阅读载荷文件以及前端、Electron 脚本均匹配构建。见 `.cache/qa/commercial-2026-12-10/linux-narrow-focus-candidate/summary.md`。未重建 Debian 或便携包，也未替换正式安装。

### 2026-12-10 史料问答的输入法候选确认

Chromium、Firefox 和 Linux WebKit 按「组合中按下回车、结束组合、无组合标记再抬键」的顺序复现旧版误发问答。修复后，发送仅响应明确的非组合回车按下。组合标记、兼容键码 229 和长按产生的重复事件均不会提交。三个浏览器均保留候选确认后的草稿，后续普通回车和点击「发送」各只提交一次，无页面异常。

另在私有 X11 显示使用真实 Chrome 与 Fcitx5 拼音，实际输入、确认候选及再次按回车均通过。该组合会接管确认候选的回车，旧版在本机没有复现误发；模拟浏览器事件的复现与真实输入法兼容验证分开统计。问答回执重试、21 项界面契约、类型检查和构建通过。复现入口 `python -m tools.qa.documentary_question_ime --frontend <构建目录> --out <回执目录>`，加 `--native-ime` 可在具备 Xvfb、Fcitx5 拼音和图形版 Chrome 的 Linux 环境执行实际输入法。证据见 `.cache/qa/commercial-2026-12-10/documentary-question-ime-{baseline2,final}/` 和 `.cache/qa/commercial-2026-12-10/documentary-question-native-ime-confirm/`。未验证 Windows 或 macOS 系统输入法，也未调用真实模型。

## 2026-12-09 固定史料文书日期的中文输入（F06、F08、F11）

三个浏览器的基线都只在补零的 ISO 日期下提供文书日期口径。现在也识别中文年月日、全角数字和不补零的月份或日期，并在搜索框下提示输入示例。不存在的日子、缺日的月份和日期范围仍按关键词处理，不会误作精确日。

回归使用 `2.3.26` 的第 67 条公开文书。10 月 31 日只按条目日期命中，9 月 30 日只按所述日期命中，中文与 ISO 写法使用同一份封存记录。测试包含 390 和 1440 像素宽度、恢复关键词搜索以及冷重开，复现入口为标准跨浏览器阅读命令。证据位于 `.cache/qa/commercial-2026-12-09/local-document-date/`。改动只在阅读界面，未改变原生工具日期参数、档案或推演功能。

## 2026-12-09 文书多地点及只读恢复（F06、F07、F11）

固定史料的文书地点区现在显示登记数量和编号，各地点继续独立列出记载范围、具名主体与出处。编号是档案登记顺序，不是移动路线，也不证明到场或部署。

在 390 和 1440 像素的 Chromium 各实测 8 条预览，覆盖无地点、单地点和多地点，共核对 7 份文书的 11 处地点。在预览之间逐项比对登记顺序、范围、出处题名和定位，并核对具名主体仍位于原地点下。两种视口都未发现页面异常或额外写请求。390 像素下从首条连续推进 66 次至第 67 条，用时 88.94 秒。冷重启后仍是已读完，同一存档逐字节不变，完成档案可导出。6 项定向单测、21 项界面契约检查、前端类型检查和生产构建通过。

复现入口为 `tools.qa.full_fixed_reader_browser`，回执在 `.cache/qa/commercial-2026-12-09/document-place-preview/final/result.json`。本轮未调用模型或 AFSIM，不计作 M01 至 M05 的通过实例。

## 2026-12-09 跨浏览器长篇固定史料备份往返（F01、F09、F11）

Chromium、Firefox 和 Linux WebKit 分别从自己的固定史料测试副本导出第 67 条存档。三种浏览器都完成了真实下载，文件各为 29,139,422 字节，SHA-256 分别与对应的响应一致。用下载文件预览时，同 ID 冲突阻止覆盖，原检查点逐字节不变。仅移除该浏览器自己的隔离副本后，使用下载文件重新导入一次。档案版本、资料摘要和第 67 条已读完状态保留，新登记使用独立身份。

完成导入后分别选择超过 64 MiB 的测试文件和损坏的 JSON。界面给出对应提示、禁止确认，不发出预览或导入请求，也不改动已恢复的存档。重启后端并打开新的浏览器上下文，三个浏览器各自恢复第 67 条，检查点逐字节不变，没有重复写入或未捕获页面异常。

复现使用 `python -m tools.qa.full_fixed_reader_browser --engines chromium firefox webkit --transfer-source <隔离测试的末条检查点> --out <测试目录>`。回执见 `.cache/qa/commercial-2026-12-09/cross-browser-transfer/final/result.json`。仅验证紧凑备份，未覆盖展开版文件下载、真机 Safari、模型或 AFSIM。

### 导入预览服务临时不可用时重用原文件选择

旧版在预览接口返回 HTTP 503 后只显示接口错误，没有直接重试入口。现在临时故障显示「重试校验当前文件」，沿用已选择并解析的内容，只重发预览请求。校验完成前确认仍禁用。损坏 JSON、超出 64 MiB 的文件不提供重试，也不上传。

跨浏览器紧凑备份命令已包含该回归。Chromium、Firefox 和 Linux WebKit 模拟第 67 条存档的预览失败后，按 Enter 重试，核对选取文件动作只有一次、确认前服务端无新存档、成功后焦点移到确认。随后手动确认一次，检查版号、独立存档身份及冷重开进度。21 项界面契约、4 项导入专项、前端类型检查和生产构建通过。复验回执在 `.cache/qa/commercial-2026-12-09/import-validation-retry/{baseline,final}/result.json`。

## 2026-12-09 紧凑备份已接收数据后连接中断（F03、F09、F11）

从第 67 条固定史料导出紧凑备份，浏览器显示已接收 2 MiB 后，隔离服务主动断开未结束的 HTTP 响应。旧版没有误存文件，但 Chromium、Firefox 和 Linux WebKit 分别露出不同的英文错误，Firefox 的提示还容易被误读为主动取消。新版统一提示“下载中断，未保存文件。请重试。”，不将用户主动取消或无数据超时归为下载中断。

三种浏览器均未生成半截文件、未自动重试、未产生业务写入或未捕获页面异常。手动重试各下载一次 29,139,422 字节的完整文件，落盘 SHA-256 各自与服务端一致。后端重启后仍在第 67 条，原存档逐字节不变。21 项界面契约检查、前端类型检查及生产构建通过。

另在 Chromium 复测键盘取消、切换档案后丢弃旧响应、异常响应拒绝以及实际无数据超时。超时约 60.1 秒出现专用提示，未保存文件，手动重试成功。

在跨浏览器备份命令后追加 `--interrupt-transfer` 可复现断线。断线回执在 `.cache/qa/commercial-2026-12-09/interrupted-export/{baseline,final}/result.json`，取消和超时回执在同目录的 `related/result.json`。未覆盖展开版中途断线、真机 Safari、模型或运动执行。

## 2026-12-09 展开 JSON 的真实下载、取消与导入上限（F01、F03、F09、F11）

Chromium、Firefox 和 Linux WebKit 各用独立的第 67 条固定史料存档，先在请求尚未转发时点击取消，确认没有下载、写入或档案变化，再明确重试。三种浏览器实际落盘的展开 JSON 各为 343,444,918 字节，大小和 SHA-256 各自与服务端响应一致。用独立 JSON 解析器完整读取 WebKit 保存的文件，确认是 V1、固定档案版 `2.3.26`、第 67 条已读完，来源摘要与原档一致。

界面明确提示展开文件超过 64 MiB 并指向可迁移进度的紧凑备份。实际选择下载的展开文件时，浏览器不上传，导入按钮保持禁用。重启后端后三份档案仍各在第 67 条，检查点逐字节不变，无自动写入、额外下载或未捕获页面异常。本机单次从操作到收到响应约 8.6–9.2 秒，到下载落盘约 12.3–24.7 秒。此回归只覆盖收到响应前的取消，未模拟大文件下载中途断网，也不代表真机 Safari 或推演引擎通过。

在跨浏览器备份命令后追加 `--expanded-export` 可复现。回执与独立解析结果见 `.cache/qa/commercial-2026-12-09/expanded-browser-transfer/`。

### 展开备份在已接收数据后断线或主动取消

Chromium、Firefox 和 Linux WebKit 各用独立的第 67 条档案，分别在已接收 2 MiB 时用测试服务断开 HTTP 连接、用键盘取消。界面正确区分失败与主动取消。两种情况均未生成文件或后台重试，也没有业务写入、未捕获异常或存档变化。取消后键盘焦点回到工具菜单。

三个浏览器各手动重试一次，下载的 V1 文件都是 343,444,918 字节，SHA-256 与对应响应一致。独立解析 WebKit 文件也通过，确认来源摘要和末条位置。选择文件导入时，界面在上传前指出超出 64 MiB 并指向紧凑备份。后端重启后仍打开第 67 条且原存档逐字节不变。21 项界面契约和 4 项导出接口及编码专项同时通过，Chromium 紧凑断线用例重跑通过。

在复现命令中同时使用 `--expanded-export --interrupt-transfer`。回执及独立解析在 `.cache/qa/commercial-2026-12-09/expanded-interrupted-export/`。未覆盖真机 Safari 或推演执行。

## 2026-12-09 展开固定史料导出的序列化优化（F09、F11）

旧版要为长档案里反复引用的同一份封存数据多次生成缩进 JSON。新版只在本次固定史料导出内复用相同对象的排版结果，并按原嵌套层级补回缩进。普通战局导出、紧凑格式、身份核对、字段顺序与 V1 布局保持不变。遇到输入文字或键与内部占位符重合时，仍走原序列化。

同一第 67 条私有测试检查点上三组配对测试，完整 API 响应生成时间中位数从 8.72 秒降至 2.46 秒。343,444,918 字节的输出长度与 SHA-256 均不变，而且与优化前浏览器真实落盘的同一档案匹配。47 项存档、编解码和边界测试，另加 3 项固定导出身份、摘要及重新导入专项测试通过。回执为 `.cache/qa/commercial-2026-12-09/expanded-encoding/api-comparison.json`，复现入口为 `tools.qa.fixed_reader_export_benchmark --expanded`。此优化不改变文件体积。

Chromium、Firefox 和 Linux WebKit 的真实客户端下载复验通过。此次本机各一次测试的首个响应等待为 2.4–5.0 秒，完整落盘为 7.7–18.8 秒，均核对实际文件摘要，也验证了响应前取消、超限导入拒绝和后端重启后的第 67 条恢复。回执见 `.cache/qa/commercial-2026-12-09/expanded-encoding/browser-final/result.json`。未重新打包，未调用模型或 AFSIM。

### 同一档案的重叠展开导出

隔离后端用同一登记的第 67 条档案发起两次重叠的真实 HTTP 下载。基线为同一份 343,444,918 字节的文件运行了两次序列化。现在同一已捕获档案的重叠请求共用一次生成，两个响应仍各自提供完整文件，并与基线的字节数及 SHA-256 一致。生成结束后再次下载会重新构建，不留大文件缓存。不同登记或内容对象不同的档案不共用结果，即使保存位置相同。

在导出生成被测试夹具暂缓期间，另一份隔离档案实际翻页成功。两次导出和再次下载都没改原档案。另有 5 项专项覆盖失败重试、档案隔离及 HTTP 导出身份与摘要。可用 `python -m tools.qa.fixed_reader_export_overlap --source <隔离末条检查点> --out <新测试目录>` 复测。结果见 `.cache/qa/commercial-2026-12-09/overlapping-expanded-export/`，不代表高并发容量保证。

Chromium 复测收到部分数据后的断线和主动取消，以及明确重试、下载摘要和冷重开。恢复后仍在第 67 条，存档字节不变，没有额外写入。未重新打包，未调用模型或 AFSIM。

## 2026-12-09 多份长篇档案与冷启动（F09、F10、F11）

8 份各 67 条、登记身份各不相同的固定史料本机对照中，旧版先展开所有大存档才启动接口。新版先启动应用，最近选择的档案按需恢复，其余逐份核验。列表只保留通过校验的摘要，不长期持有其他档案的完整阅读记录。不开启逐步读取的旧客户端仍可一次获取完整列表。读取不存在、文件损坏和目录不可读仍分别处理，没有迁移任何存档。

后端就绪从 19.74 秒降到 2.11 秒，从启动到最近档案可读从 19.82 秒降到 4.24 秒，列表全部核验后的常驻内存从约 2.66 GiB 降到 1.26 GiB。完成整个列表仍需逐份读盘，不把首批时间当作全部完成时间。390 像素 Chromium 冷打开第 67 条用时约 4.12 秒，列表仅核验 2 份时可切换到另一份已列档案，其余 6 份补齐后没有改动新选择。8 份文件逐字节不变，浏览器无写请求及页面异常。另有 78 项后端回归、10 组浏览器主流程和双后端发现专项通过。结果见 `.cache/qa/commercial-2026-12-09/fixed-library-cold/`。未调用模型或 AFSIM。

### 分批核验没有进展时保留已加载的存档

开启增量列表后，其他读取请求占用档案锁时，列表可能持续返回成功但待核验数量不变。Chromium 基线注入该响应，最后一次进展后超过 9 秒仍在轮询，累计 50 次部分响应，重试按钮不可用。现在每次待核验数量降到新低都会重新计时。约 8 秒没有新进展时停止轮询，保留已核验的条目，说明尚有多少份未核验，并允许手动重试。

Chromium、Firefox 和 Linux WebKit 均通过部分响应故障注入、键盘发起真实 API 重试、原档案重新打开和后端冷重启。最后一次进展约 8.3 秒后提示可重试，没有额外写入、检查点变化或未捕获页面异常。另在 Chromium 从实际磁盘分批核验 8 份完整的 67 条档案，中途可打开其他已核验档案，列表正常完成，选择与 8 份检查点均未改变。18 项存档后端回归、21 项界面契约、类型检查与构建通过。使用 `--saved-list-stall` 复现故障注入，回执见 `.cache/qa/commercial-2026-12-09/saved-list-stall/`。

## 2026-12-09 依次打开多份长档案（F09、F11）

接续冷启动专项，开完 8 份各 67 条的独立固定档案，再访问最先打开的一份。旧实现将每页中重复的封存史料包和初态定义分别保留在内存。现在后端在登记经过验证的固定档案前，把同档内编码逐字节相同的只读定义复用为一份。各档案、正文位置、状态和名册仍独立，磁盘格式和可移植导入导出不变。同值但字段顺序、数字类型或零符号有差异的块不合并。

全部访问后的后端常驻内存由约 2.70 GiB 降到 1.44 GiB（约 47%）。本机单次对照的首次打开中位数由 2.25 秒变为 2.65 秒，已访问档案仍约 0.07 秒。390 像素 Chromium 独立复测访问全部 8 份并返回最先打开的一份，仍在第 67 条，没有写请求或页面异常，8 份磁盘文件逐字节不变。另从首条连续读到第 67 条，冷重开后位置、地点出处与导出均通过。81 项后端定向回归，以及双后端发现、导入、同档并发和替换隔离专项通过。使用 `tools.qa.fixed_reader_library_cold --visit-all` 复核，回执在 `.cache/qa/commercial-2026-12-09/warm-library/`。未调用模型或 AFSIM。

## 2026-12-09 同一长档案的并发打开（F02、F09、F11）

本机用 4 个请求同时打开一份 67 条档案，另 1 个请求打开不同档案。旧版对同一文件分别解码 4 次。修复后同一进程内按档案合并读取，启动列表与直接打开重叠时也可交接已校验的候选，列表单独读取时不保留整份档案。不同档案仍独立读取，候选交接时核对文件状态，读到一半被删除的存档不会重新登记。

HTTP 单次对照中第一份文件由 4 次解码降到 1 次，第二份始终 1 次。首批同档请求的完成中位数由约 10.65 秒降至 5.33 秒，进程峰值常驻内存由约 2.55 GiB 降至 1.76 GiB。最终用五个互相独立的 390 像素 Chromium 窗口复测，包含各自的启动列表请求。两份档案各解码一次，所有窗口仍在第 67 条，没有额外写入或页面异常，两份存档逐字节不变。86 项定向回归及双后端发现、写入隔离专项通过，覆盖冷打开、已加载档案更新、列表与打开交接、文件中途被删除。复测入口为 `tools.qa.archive_parallel_reads --browser --expect-one`，回执在 `.cache/qa/commercial-2026-12-09/parallel-reader-load/`。未调用模型或 AFSIM。

## 2026-12-09 固定史料后段保存耗时与末条提交中断（F01、F04、F09）

旧实现保存长档案时，每次把此前条目中重复引用的同版史料和初态定义重新编码。现在同一次保存只编码这些已核对的相同引用一次，写出的 V3 展开内容、摘要校验和可移植导出格式保持不变。末条检查点的展开正文为 71,375,114 字节，三次抽样中序列化和压缩合计中位数由 1,209 毫秒降至 501 毫秒，解压后逐字节一致。390 像素 Chromium 从首条连续读到第 67 条用时 64.85 秒，上一轮同脚本为 88.22 秒。冷重开仍显示已读完，存档字节不变且可导出。

故障测试在末条临时文件已经同步写盘、正式存档尚未替换时强制终止隔离后端（退出码 `-9`）。重启识别到的仍是第 66 条，正式检查点逐字节不变。用户明确重试后只提交一次第 67 条，旧游标再次提交受控拒绝，临时文件不再残留。前段提交中断、末条冷恢复、导出和 90 项定向回归均通过。复现脚本为 `tools.qa.fixed_reader_capture_benchmark` 和 `tools.qa.fixed_reader_process_lifecycle --late-fault`，回执在 `.cache/qa/commercial-2026-12-09/reading-save/`。未调用模型或 AFSIM。

## 2026-12-09 同一后端的档案保存与取消隔离（F02、F03、F04、F09）

在同一个隔离后端中，将 A 档案停在临时文件同步写盘之后。无论停在进入发布阶段之前，还是停在发布锁内、尚未替换文件时，旧版 B 档案都不能在 1.5 秒的观察期内完成翻页。改成同文件串行、不同文件分别写入后，B 在 A 仍未释放时分别用约 41 和 62 毫秒完成保存。同一档案的重复提交继续返回 409。在 A 持有发布锁时，B 的另一次翻页仍可取消，B 上次已提交的文件不变。

两个独立的 390 像素 Chromium 窗口复测时，B 在约 107 毫秒内显示第 2 条，A 仍显示第 1 条。释放 A 后两份档案都只前进一步，无未预期的写入和页面异常。六份测试档案冷重开仍在第 2 条，文件逐字节不变。另验证完整的 67 条阅读、末次替换前强制退出与重试，及 92 项定向回归。复现入口为 `tools.qa.archive_parallel_commits --browser --expect-independent`，回执在 `.cache/qa/commercial-2026-12-09/commit-isolation/`。未调用模型或 AFSIM。

## 2026-12-09 大档案导入期间的资料库与回执（F02、F03、F09、F12）

导入 29,139,422 字节的固定史料备份，在临时文件已同步、尚未替换正式文件时暂停。旧版在 1.7 秒观察期内既没有返回资料库列表或导入回执，也没有完成另一份备份的导入。新版按存档 ID 和回执标识分别处理确认，写盘不持有全局登记锁。同一档案的两个确认仍不会覆盖或重复登记，同一请求也不会被另一份文件占用。写盘期间资料库和另一份导入均可用，正在导入的档案不出现在已保存列表，只有匹配的回执报告正在保存。

两个独立的 390 像素 Chromium 窗口复测通过。一个窗口停止等待后仍可只读核对状态，另一个可以打开现有档案。完成后从原回执恢复到第 67 条，浏览器只提交一次导入，没有自动重传。另在正式文件已替换、还未登记及返回回执时强制终止隔离后端（退出码 `-9`）。重启只读找回回执，仍在第 67 条，检查点逐字节不变，无需再次提交。93 项定向回归、21 项界面契约检查、前端类型检查和生产构建通过。复现入口为 `tools.qa.archive_import_parallel`，可分别加 `--browser` 或 `--abrupt-exit`，回执在 `.cache/qa/commercial-2026-12-09/import-isolation/`。未调用模型或 AFSIM。

### 刷新后由另一后端核对尚在写入的导入回执

固定史料导入尚未替换正式文件时，负责写入的后端会报告进行中，但另一后端的旧版查找却会误报「未找到」，导致刷新后的浏览器丢掉原回执。两种打开回执现在共用只读状态核对。另一进程仍持有写锁时，界面保留原请求并提示稍后再核对，不要求重选原文件，也不再上传。

以 29,139,422 字节的真实紧凑备份复现。Chromium 刷新后通过第二个后端核对，写入完成后仍能用原请求打开第 67 条。整个浏览器流程只预览一次、提交导入一次。另复测导入落盘后强退及首条建档强退，分别按原回执恢复。25 项后端定向测试、21 项界面契约、类型检查和构建通过。用 `tools.qa.archive_import_parallel --browser --peer-receipt --expect-peer-busy` 复测，基线和修复回执见 `.cache/qa/commercial-2026-12-09/peer-import-receipt/`。未调用模型或 AFSIM。

### 2026-12-10 导入明确被拒与成功后丢回执分别恢复

在预览通过之后，由另一请求先导入同 ID 的固定史料备份。旧版收到 HTTP 409 后仍可继续确认，关闭再打开还把该笔已明确失败的导入误报为待核对。修复后，这类冲突禁止再次确认旧预览并清除已拒绝的回执标记。换成截断的 JSON 时浏览器本地报错，不发出预览或确认请求，再换一份有效文件可正常导入。当前打开的档案和另一请求成功导入的档案逐字节不变。

Chromium、Firefox 和 Linux WebKit 各通过上述复测。再让后端提交成功但浏览器丢失回执，关闭重开仍能保留原标记，用户只读核对一次即可打开，无需重传。7 项后端定向回归、21 项界面契约、类型检查和构建通过。前一轮含问答与复盘的公开文书，两种备份格式的六次浏览器往返也已复测通过。可运行 `python -m tools.qa.fixed_import_rejection --frontend <构建目录> --out <测试目录>`。回执见 `.cache/qa/commercial-2026-12-10/fixed-import-rejection-{baseline,final}/` 与 `.cache/qa/commercial-2026-12-10/documentary-backup-after-import-rejection/`。未调用模型或 AFSIM。

### 2026-12-10 拒绝备份中损坏的 UTF-8（F01、F06、F09）

把已导出的展开备份中的一个汉字字节改坏，外层 JSON 语法仍可被解析。Chromium 基线会用替换字符掩盖解码错误，给出正常预览并把乱码保存进档案。修复后主文件与旧版快照输入均严格检查 UTF-8，无法解码时提示换用原始备份，不发预览或提交请求。合法的 UTF-8 文件头标记（BOM）仍兼容。

Chromium、Firefox、Linux WebKit 均拒绝两个损坏输入。三者各只提交一次合法文件，保留中文标题和第 2 条，重启后存档字节不变。后端从该存档继续逐条读到第 12 条；末条再推进返回 409，不写盘。另复测三浏览器本地读取失败、停止等待和预览绑定，以及已保存问答和复盘的两种备份格式往返。55 项定向回归、21 项界面契约、类型检查和生产构建通过。可在 `tools.qa.fixed_import_rejection` 的原命令中追加 `--encoding` 复测。证据见 `.cache/qa/commercial-2026-12-10/import-utf8/summary.md`。未重新打包或运行推演引擎。

后续从通过统一 45 组验收的源码构建重打 AppImage，实际安装到含中文和空格的隔离用户目录。安装版分别拒绝损坏的主文件和旧版快照，两个文件都未上传。正常 UTF-8 备份带 BOM，导入仅提交一次。测试在服务端提交后扣留回执并强退桌面，重开时先保留原档案选择，主动核对后才打开导入档第 2 条。重开未重传、中文标题不变、存档逐字节不变、待核对标记清除。同一候选的解包桌面用 CC Switch 的本地 Qwen 完成并保存问答与复盘，强退后只读找回两项，零额外模型调用和写入。44 项定向回归通过。证据见 `.cache/qa/commercial-2026-12-10/linux-utf8-candidate/summary.md`。未替换正式安装或运行运动推演。

## 2026-12-09 长档案紧凑导出编码与冷重开（F01、F09）

第 67 条固定档案紧凑导出时，旧版重复编码各条引用的同一封存定义。现在在一次下载内复用确实共享且只读的定义，不跨下载缓存。V2 下载文件及其校验摘要都保持不变。同一私有样本三次本机抽样的生成中位数由 1,715.7 毫秒降至 622.6 毫秒，生成的 29,139,422 字节逐字节一致。解码后与原可移植会话的 JSON 字节一致。

Chromium 下载过程中有字节进度，重复导入被拒绝。在独立测试目录移除原副本后，重新导入下载文件，仍是同一封存版本和第 67 条。后端冷重启后仍显示已读完，再导出的文件摘要与旧版相同，检查点字节不变。94 项定向回归通过。复现入口为 `tools.qa.fixed_reader_export_benchmark` 和 `tools/qa/archive_export_large_browser.js`，回执在 `.cache/qa/commercial-2026-12-09/export-encoding/`。未调用模型或 AFSIM。

## 2026-12-09 当前版本全目录阅读与冷恢复（F01、F04、F11、F12）

本轮在同一次源码前端构建上，将目录中 45 个档案按各自最新登记版分成 8 个隔离批次，未复用旧浏览器回执。每份档案从「阅读固定史料」进入，浏览至中点后正常关闭浏览器与后端，从新进程的已保存战局重开，再浏览至末条。逐条核对 793 条正文、日期与精度、起始资料覆盖提示、中点检查点摘要与登记身份、末条完成状态和禁用的继续按钮。45 份全部通过，无页面异常。

独立读取 45 份最终检查点，再次核对全部 793 条的正文、日期、版本和位置，38 份 V3 和 7 份 V2 均通过。复现入口为 `tools.qa.history_reader_restart --all` 与 `tools.qa.history_reader_catalog_audit`。目录覆盖回执、逐档检查点核验和末条截图保存在 `.cache/qa/commercial-2026-12-09/catalog-final/`。测试入口与末条按钮断言已更新为当前界面。本轮不包括旧版档案遍历、整机断电、安装包或交互推演，未调用模型或 AFSIM。

## 2026-12-09 固定史料保存后的目录同步（F01、F04、F09）

Linux 本机调用顺序复验显示，旧版只同步临时文件并替换正式文件，没有同步存档目录。新版在固定史料文件替换成功后同步目录，再返回结果。临时文件同步失败仍不替换原存档。若正式文件已替换但目录同步失败，不报「未保存」或回退游标，而是提示已写入、最后一步同步未确认。提示是本机运行状态，不写入检查点或导出文件。后续保存成功后清除提示。

390 和 1440 像素 Chromium 下均用键盘推进两次。注入目录同步失败后，第 2 条立即可读、可导出。第 3 条正常保存后提示消失，冷重启仍在第 3 条，检查点逐字节不变，无页面异常。另重跑 67 条完整阅读，在末条替换前强制退出后仍恢复到第 66 条，手动重试只提交一次末条。98 项定向回归、前端类型检查和生产构建通过。回执及调用顺序的基线见 `.cache/qa/commercial-2026-12-09/archive-directory-sync/`。这里验证的是文件系统调用顺序、失败后的状态和进程重启，未做整机断电试验。

## 2026-12-09 删除等待期间的资料库与状态核对（F02、F03、F09）

同一后端里暂缓 A 档案的文件删除。旧版虽然允许另一份已打开的固定史料翻页，但资料库列表在 1.5 秒的观察期内没有返回。新版只在核对登记与发布结果时持有列表登记锁，文件删除期间资料库照常返回，其他档案可以打开和翻页。同一份档案的第二次删除仍被拒绝。若删除失败，原档与阅读位置保持不变。

两个独立的 390 像素 Chromium 窗口实测，停止等待后核对会显示「后台仍在处理删除」，不解锁再次确认。注入文件删除失败后核对才显示原档仍在，用户手动重试后删除成功；另一档案仍在第 2 条。浏览器只有两个手动删除和一次翻页请求，无页面异常。另在文件已移除、回执未返回时强制停止隔离后端（退出码 `-9`）。冷重启只读核对返回确认不存在，另一份档案仍在原位置，文件逐字节不变。99 项定向回归、双后端发现和写入隔离专项、前端类型检查及生产构建通过。复现入口为 `tools.qa.archive_delete_isolation`，可加 `--browser` 或 `--abrupt-exit`，回执在 `.cache/qa/commercial-2026-12-09/delete-isolation/`。未调用模型或 AFSIM。

## 2026-12-09 源码桌面端的完整长档案、双层中断与导出（F01、F03、F04、F12）

用当前 Linux 源码 Electron 和它自己启动的隔离后端，实际点击推进 66 次，读完同一版的 67 条。第 34 条强制终止桌面进程，约 0.55 秒后伴随后端也退出。冷重开自动恢复第 34 条，原检查点逐字节不变，没有翻页请求。第 60 条时暂停隔离后端，确认桌面已发出下一条请求后终止后端。桌面窗口未退出，展示上一次保存的第 60 条；通过窗口的重启入口恢复后端后，不重发原请求。用户手动再点才推进到第 61 条。

读完后，桌面端交给保存操作的 29,139,422 字节紧凑备份与后端摘要相符。正常关闭并冷重开仍显示第 67 条已读完，存档未变。4 项后端生命周期检查、Electron 进程归属与恢复回归、21 项界面契约检查通过。复现入口为 `tools.qa.desktop_exit_lifecycle --verify-long-reader`，回执在 `.cache/qa/commercial-2026-12-09/desktop-long-reader/final/`。此次验证到原生保存交接为止，未操作系统保存对话框、更新安装包或调用模型与 AFSIM。

## 2026-12-09 Linux 原生保存对话框与档案往返（F01、F04、F09、F12）

在隔离的 Linux 源码 Electron 中打开固定史料版 `2.3.26` 的末条存档。首次从工作台导出并在真实 GTK 保存对话框中取消，没有留下备份或下载临时文件。再次导出，在对话框中输入含空格的文件名并点击保存。落盘文件为 29,139,422 字节，SHA-256 与后端导出响应完全一致，原检查点未改动。

只删除测试配置中的旧登记，再从界面选择刚保存的文件。预览显示原版本和第 67 条／共 67 条，不提前写入存档；确认后只提交一次导入，资料摘要未变。正常退出并冷重开后仍显示第 67 条已读完，没有重复写入或未捕获的页面异常。4 项后端生命周期检查、桌面进程归属与恢复回归及 21 项界面契约检查通过。此测试仅覆盖当前 Linux 源码桌面，不代表安装包或其他操作系统通过。未调用模型或 AFSIM。

复现命令为 `python -m tools.qa.desktop_exit_lifecycle <证据目录> --native-export-source <隔离测试的末条检查点>`。需要具备项目后端依赖的 Python、Playwright、Xvfb 和当前探针匹配的 GTK 对话框布局。回执位于 `.cache/qa/commercial-2026-12-09/native-desktop-export/real-dialog/result.json`。

## 2026-12-09 Linux 原生导出同名覆盖保护（F09、F12）

原版本实测，输入同名文件并点击原生保存时，34 字节的隔离测试文件未经过覆盖确认就变为 29,139,422 字节的备份。修复后，Linux 桌面先接收完整备份，再让用户选保存位置。目标已存在时由应用明确确认，默认保留现有文件。选择替换后先在目标目录完成复制，再替换原文件，并保留原有权限位。浏览器版下载和其他操作系统的代码路径不变。GTK 文件选择器也有同类上游报告。 [Electron #56118](https://github.com/electron/electron/issues/56118)

原生对话框专项覆盖取消首次保存、新建文件、拒绝覆盖、明确替换及替换后的重新导入。拒绝覆盖后原文件与存档不变，没有下载或暂存残件。确认替换后的文件摘要与导出响应一致，原权限位仍为 `0600`。重新导入后冷重开仍在第 67 条，没有重复请求或未捕获页面异常。复现使用同一 `--native-export-source` 命令，回执位于 `.cache/qa/commercial-2026-12-09/native-desktop-export/overwrite-release-regression/result.json`。此次是 Linux 源码版测试，未重新打包，也未调用模型或 AFSIM。

## 2026-12-09 Linux 导出对话框中断与冷恢复（F04、F09、F12）

旧版在系统保存对话框和应用覆盖确认框各强制终止一次，确认均在写目标文件之前发生。旧备份与当前档案均未改动，重开仍在第 67 条，但两次退出累计留下两份各 29,139,422 字节的暂存文件。修复后，Linux 桌面在取得单实例锁后清理应用私有目录中遗留的导出暂存。只处理当前用户所有且具有预期权限和内容的暂存目录，不跟随符号链接，不删除其中身份不明的文件。

用真实对话框重跑，两个中断点的退出码均为 `-9`。每次冷重开均无导出自动重试、无写入、无暂存残件。刻意准备的半成品暂存被清理，名字相似的无关目录、符号链接和链接目标保留。原档案与旧备份逐字节不变，用户手动重新导出后得到 29,139,422 字节的完整备份，SHA-256 与响应一致。另复测未中断时的新建、取消、覆盖和导回。这里只验证对话框阶段中断，不覆盖目标目录实际写入中的断电、Linux 安装包或其他操作系统。

在 `--native-export-source` 命令后追加 `--verify-export-dialog-crash` 可复现。基线、修复验证和正常路径回执见 `.cache/qa/commercial-2026-12-09/desktop-export-crash/`。未调用模型或 AFSIM。

## 2026-12-09 Linux 备份写入失败与覆盖期间目标变化（F09、F12）

原先的保存失败提示无法区分目录不可写和目标文件已经变化。新版分别提示更换有写入权限的位置，或核对目标后重新选择。磁盘空间和配额不足的消息也有单元回归，未做真实满盘试验。

在 Linux 源码桌面原生覆盖框打开时分别触发四种情况。把目标目录改为不可写时旧备份未改动。用另一份文件替换目标、原地编辑目标以及删除目标，均未被再次覆盖或重新创建。四次失败都显示对应提示，关闭提示后没有暂存残件。换新文件名手动重试成功，29,139,422 字节备份的 SHA-256 与响应一致，原检查点不变，工作台仍在第 67 条。正常取消、保存、覆盖和重新导入另行复验。

在 `--native-export-source` 命令后追加 `--verify-export-write-failure` 可复现。基线、修复与正常路径回执在 `.cache/qa/commercial-2026-12-09/desktop-export-write/`。未重新打包，未调用模型或 AFSIM。

## 2026-12-09 Linux 备份目标卷真实空间不足（F09、F12）

在独立的 Linux 用户与挂载命名空间里，为原生保存对话框提供一个专用 tmpfs 目标卷，不占满宿主机磁盘。工作台以普通用户运行，未关闭 Electron 沙箱。完成导出暂存并打开覆盖确认后，把目标卷容量限制为 12 MiB，实际仅剩 10,641,408 字节可用，无法写入 29,139,422 字节的新备份。

明确替换后，原生对话框实际显示「备份磁盘空间不足」。旧备份的摘要、权限及原检查点均未改变，关闭提示后没有留下半写入文件。把专用卷扩至 64 MiB，再从工作台手动导出并确认替换成功，落盘文件与后端 SHA-256 一致，工作台仍在第 67 条，无页面未捕获异常。退出后专用卷已卸载。此次只验证目标卷空间不足，不代表应用配置卷、磁盘配额或安装包通过。

复现需启用 Linux 用户命名空间，通过 `unshare --user --map-root-user --mount --propagation private --` 启动现有 `--native-export-source` 命令并追加 `--verify-export-disk-full`。回执位于 `.cache/qa/commercial-2026-12-09/desktop-export-disk-full/final/result.json`。未调用模型或 AFSIM。

## 2026-12-10 Linux 备份写入途中强退（U05、F09、F12）

在真实覆盖确认后，让已隔离的源码 Electron 先把 1,048,576 字节写进目标目录，再终止桌面。旧版保住原备份和第 67 条检查点，但冷重开后，目标目录里仍留有半成品。修复后使用同一目标卷上的私有暂存，并在应用配置目录记录该目录的身份。重开只清理身份吻合、内容符合预期的暂存，不枚举或删除同目录的相似文件，且不会自动重做导出。目录身份不符、换成链接或内容不明时保留原物。目标卷不能提供私有目录权限时保留原有保存方式，不自动清理该兼容路径上的异常退出暂存。复现 `--export-copy-crash-mode verify`。[修复前](.cache/qa/commercial-2026-12-10/export-target-copy-crash/baseline.json) · [强退恢复](.cache/qa/commercial-2026-12-10/export-target-copy-crash/verified-compatible.json)

修复后的重开仍在第 67 条，零自动导出、零写入，原备份、权限、档案及旁边的无关文件保持不变。手动确认替换后完整文件为 29,139,422 字节、SHA-256 与响应一致。另在源码桌面复测正常取消、首次保存、拒绝覆盖、明确覆盖与重新导入，以及真实目标卷只有约 10 MiB 可用的故障。释放空间后仍需明确重试。5 项文件身份和兼容检查、73 项打包与报告回归通过。没有调用模型、AFSIM 或执行多点军事动作。[保存导入往返](.cache/qa/commercial-2026-12-10/export-target-copy-crash/normal-native.json) · [目标卷满盘](.cache/qa/commercial-2026-12-10/export-target-copy-crash/full-volume-native.json)

同一改动重建并隔离安装 AppImage。实际启动包内后端，使用原生对话框分别复验保存、拒绝覆盖、确认替换、导回冷重开以及真实目标卷空间不足。不足时旧备份和权限不变，空间恢复后手动重试成功。操作完没有暂存回执残留。包内两份 Electron 脚本与源码逐字节相同，945 个阅读载荷文件比对无差异。强退复制中的确定性插桩只在源码桌面使用，未放入安装包或替换日常安装。[分项验收](.cache/qa/commercial-2026-12-10/export-target-copy-crash/summary.md)

### 2026-12-10 Linux 目标卷不支持硬链接时新建备份（U05、F09）

在 Linux 源码桌面向不存在的文件名保存大备份，让真实保存流程收到硬链接 `EPERM`。旧版回退为直接写最终路径，复制 1 MiB 后强退并重开，半成品仍以用户选的正式文件名存在。修复后，备用路径使用 Linux 的 `renameat2(RENAME_NOREPLACE)` 发布已完成的同卷暂存。如果发布前目标已被其他应用创建，这一步会拒绝，不会覆盖。不能安全发布时显示换位置的提示，不再回退为直接复制。[Linux 文件重命名手册](https://man7.org/linux/man-pages/man2/rename.2.html) · [修复前后证据](.cache/qa/commercial-2026-12-10/export-atomic-no-link/summary.md)

源码桌面在注入硬链接失败后保存完整 29,139,422 字节，未进入直接复制路径。再于发布前创建同名测试文件，收到目标变化提示且原字节、权限及第 67 条检查点不变。冻结后端发布命令在本机的真实系统调用记录中也通过了成功和拒绝覆盖两种情况，没有启动模型或服务端口。新 AppImage 的正常原生保存、覆盖、导回与冷重开通过，包体 945 个阅读载荷文件比对一致。相关 Python 自检 79 项通过。未在实体移动盘上测试，也不作为物理断电或军事动作执行的结论。

## 2026-12-09 固定史料全屏地图与离线提示（F07、F11）

旧版第 67 条实测无法用键盘进入地图全屏，鼠标进全屏后也不再显示史料说明或离线切换。现在 Enter 可进入、空格可退出，全屏画面保留地图署名、史料说明和离线切换。浏览器拒绝或迟迟无法完成全屏时，原地图仍可操作并显示提示。Linux 桌面放行的仅为当前工作台主页面的常规全屏请求，自动全屏和其他页面的请求仍被拒绝。

390、1440 像素 Chromium 在第 67 条验证了上述动作及刷新后保留离线选择，源码 Electron 在第 2 条复测通过。另通过底图断线与恢复、完整文书日期、只读预览、出处超时及重试、10 组浏览器主流程和 18 项桌面定向测试。全屏专项没有写入，检查点未改变。在线瓦片在测试中模拟，未调用模型或 AFSIM。截图及回执见 `.cache/qa/commercial-2026-12-09/archive-fullscreen/`。

### 底图切换后保留键盘操作位置

Chromium 基线在 390 和 1440 像素视口均复现两处焦点丢失。在线瓦片失败后按 Enter 切到离线轮廓，焦点没有留在「恢复在线底图」；恢复在线后，提示消失时焦点也回到了页面正文。现在切换离线后同一按钮变为「恢复在线底图」，可以再次按 Enter。恢复在线且提示移除时，只有原本聚焦在该按钮的用户会被带回地图。

Chromium、Firefox 和 Linux WebKit 通过两种宽度的键盘往返。宽屏在只读预览第 5 条时切换底图，预览保持打开，已保存位置仍为第 1 条。后端重启后检查点不变，无额外写入或未捕获页面异常。Linux 源码 Electron 另通过全屏键盘、离线选择、刷新和退出恢复回归。21 项界面契约、类型检查和生产构建通过。瓦片响应在浏览器内模拟，复现入口为 `--map-base-keyboard`，回执见 `.cache/qa/commercial-2026-12-09/map-base-keyboard/`。

### 在线底图请求未响应时仍可切换离线

Chromium 基线中，恢复在线底图后已发出瓦片请求，但故意暂扣响应时，地图不再显示底图状态或地图旁的离线入口。现在当前底图有瓦片等待时会显示「正在载入在线底图…」，保留「仅显示离线轮廓」。切换离线会清除旧图层的等待状态，随后到达的旧响应不能改变离线选择。

Chromium、Firefox 和 Linux WebKit 在 390、1440 像素视口均通过未响应提示与恢复测试。宽屏只读预览中还能在响应到达前切到离线，释放旧请求后仍保持离线，再明确恢复才加载在线瓦片。只读预览未关闭，保存位置与冷重启后的检查点均不变，没有额外写入或未捕获页面异常。Linux 源码 Electron 全屏和退出恢复、21 项界面契约、前端类型检查和生产构建通过。测试拦截外部瓦片请求并模拟响应，未调用地图供应商。回执见 `.cache/qa/commercial-2026-12-09/map-base-pending/`。

### 2026-12-10 固定史料底图自动离线及预览旁恢复

Chromium 基线中，当前底图瓦片全部失败后，缩放仍会继续请求同一供应商。固定史料页现在只有在所有瓦片失败，或等待 5 秒仍没有成功瓦片时，才临时切到本地地理轮廓。部分瓦片可用时保留在线。自动切换不覆盖读者保存的底图偏好，也不自动尝试恢复。超时请求晚到不会重新占用地图。

宽屏截图还发现，右侧史料预览会遮住底图恢复按钮。提示现放在史料地图说明下方。Chromium、Firefox、Linux WebKit 均在 390 像素地图以及 1440 像素宽屏打开第 5 条预览时，核对按钮实际可点且键盘焦点保留。三者均实测全失败、超时、部分失败及手动恢复。预览持续显示，地图位置仍是已保存第 1 条，冷重开不写入，检查点逐字节不变。相同构建另通过三浏览器手动键盘切换、Chromium 两种宽度的底图切换与导入换档、以及 Linux 源码 Electron 地图全屏和冷重开专项。已将回归加入固定史料完整验收。复现使用 `--map-base-fallback fixed`，回执见 `.cache/qa/commercial-2026-12-10/map-fallback-final/result.json`。瓦片由浏览器模拟，未联系供应商，未更新安装包或执行仿真。

### 地图标明已保存的史料条目

在已保存第 1 条、右侧打开第 5 条只读预览时，基线的地图定位按钮仍称「定位本条地名」，地图没有标明显示哪一条。固定史料地图现标示保存条号，通过可访问说明与地图区域关联。定位按钮明确定位已保存条目。只读预览不会改变地图或保存进度，不会把预览的地点写入原档案。

Chromium、Firefox 和 Linux WebKit 在 390 和 1440 像素宽度通过预览、定位及底图切换。另复现运行提示遮住地图说明，修复后提示展开及收起均自动留出空间。Chromium 完整核对 67 条的条号及冷恢复；Linux 源码桌面全屏仍显示地图说明。21 项界面契约、类型检查及生产构建通过。复现入口为 `--map-base-keyboard` 及 `--complete-reader`，结果见 `.cache/qa/commercial-2026-12-09/archive-map-saved-entry/`。测试仅读取封存史料，不执行路线指令或仿真。

### 固定史料强退后回收未提交的临时文件

固定史料在取得跨进程档案写锁后使用独立的 `.fixed.tmp`。Linux 后端启动时只检查这种命名的普通文件，只有取得同一档案写锁且文件未被替换才清理。正式存档不参与清理，也不删除旧 `.tmp`、符号链接或目录。未取得跨进程锁的平台不启用这项清理。

末条写入后、正式替换前暂停进程，在同一隔离存档目录启动另一个后端。第二个进程能读取第 66 条，但不能推进同一档案，也不会删除正在使用的候选文件。强退原后端后，新进程只清理未提交的候选文件，仍保留第 66 条及原存档字节，用户手动重试才到第 67 条。复现入口为 `tools.qa.fixed_reader_process_lifecycle --late-fault`，回执见 `.cache/qa/commercial-2026-12-09/fixed-staging-restart/`。

本次实际清理 16,623,277 字节的候选文件。24 项定向回归及双窗口 Chromium 检查通过。写入同一档案继续返回冲突，另一份档案可独立保存。未更改存档格式，未调用模型或 AFSIM。

## 2026-12-09 逐条浏览 67 条固定史料与末条重开（F01、F11、F12）

旧版在键盘翻页成功后丢失按钮焦点，需要重新 Tab 找回。旧版冷重开第 67 条时，即使翻页已禁用，按钮仍会在状态请求返回前显示「处理中」。现在连续 Enter 可以逐条翻页，用户在等待时主动移开焦点不会被抢回；冷重开末条立即显示「已读完」，辅助技术读到的也是完成状态。

390 像素 Chromium 从资料库选择固定版本后实际推进 66 次，逐条核对请求游标、档案身份和界面位置。自动化过程共 104.32 秒，单次从操作到页面更新中位数 1.34 秒，最慢 2.29 秒。结束后重启后端，以 1440 像素重开并延迟状态轮询，仍立即显示第 67 条已读完，无写请求，无页面未捕获异常。检查点内容不变，紧凑导出为 29,139,422 字节。阅读工具栏 5 组、浏览器主流程 10 组、源码桌面退出恢复、前端类型检查和构建通过。回执和截图见 `.cache/qa/commercial-2026-12-09/full-browser-fixed-reading/`。未调用模型或 AFSIM。

## 2026-12-09 删除回执未到时刷新或重开窗口（F09、F12）

旧前端在存档实际已删除、响应被阻断时刷新，原行消失，也没有核对入口。新版在「已保存战局」显示待核对项，按原存档 ID、登记身份和资料指纹查找。原档已删除时结束待核对状态；原档仍在时须由用户重新确认；同 ID 已换为另一份时，旧确认不能用于删除新档。

390 像素 Chromium 验证删除已执行、未送达以及重开前同 ID 已替换。Linux 源码桌面强制退出后冷重开验证只读核对，另一份已打开档案的选中项和存档字节均未改变。回归包含原有等待、超时和代理 404 专项、10 组浏览器主流程、18 项桌面定向测试及前端类型检查和构建。回执见 `.cache/qa/commercial-2026-12-09/fixed-delete-window-reopen/`。未调用模型或 AFSIM，未更新安装包。

### 删除未完成时由另一后端核对

删除进程仍持锁时，另一后端的旧版核对在文件移除前会误提示可再次确认，刚移除后又会过早确认不存在。固定史料的删除核对现等待明确状态。探测到另一进程仍在写入时保留待核对标记，不重发删除，也不解锁确认按钮。

在真实双后端和 390 像素 Chromium 验证暂停删除、失败后手动重试，以及文件移除后、回执到达前强退。另一档案可同时翻页，重启后只读确认原档已删除。另有 25 项后端定向测试、21 项界面契约和 Chromium、Firefox、Linux WebKit 的回执绑定复测通过。用 `tools.qa.archive_delete_isolation --browser --peer-receipt --expect-peer-busy --abrupt-exit` 复现，证据见 `.cache/qa/commercial-2026-12-09/peer-delete-receipt/`。未调用模型或 AFSIM。

## 2026-12-09 导入回执未到时刷新或重开窗口（F09、F12）

旧前端在后端已保存导入档案、回执被拦截时刷新，导入窗口找不到上次请求。现只保留会话编号、请求编号和资料指纹，不持久化原文件内容。打开导入窗口可只读核对，确认登记身份匹配后才打开。请求未送达时提示重新选文件，发现同 ID 已被替换则不打开替换档案。

390 像素 Chromium 实测已写盘、未送达、同 ID 替换以及不同标签隔离。Linux 源码桌面在保存后、回执未到时强制终止整个应用，冷重开保留此前选择，手动核对后打开原导入登记第 2 条。重开无预览或导入 POST，原存档字节不变，核对完成后清除待核对标记。10 组主流程、18 项桌面定向测试、前端类型检查和构建通过。回执见 `.cache/qa/commercial-2026-12-09/fixed-import-window-reopen/`。未调用模型或 AFSIM，未更新安装包。

## 2026-12-09 未收到固定史料打开回执时重开窗口（F03、F05、F12）

旧前端在首条档案已保存、响应被延迟时刷新，核对入口消失。现在发出请求前保留请求编号、资料名称和版本。浏览器按标签和后端地址保存，Linux 桌面在当前用户配置中保存。重开时提示核对原请求，不自动创建，也不会在核对之前替换上次选择。若确实未保存，用户仍可明确用同一请求重试。

390 像素 Chromium 用真实后端验证，刷新后只读找回第 1 条，不同标签不共享待核对状态，核对完成后再刷新会正常恢复阅读。Linux 源码桌面在档案已写盘但回执未到时强制停止整个应用，冷重开后核对至原档案第 1 条，检查点未改动，重开过程中无写请求，待核对标记已清除。另覆盖未送达请求的同编号重试、窄屏超时、代理 404 和单独渲染进程崩溃。10 组浏览器主流程、18 项桌面定向回归、前端类型检查和构建通过。回执见 `.cache/qa/commercial-2026-12-09/fixed-launch-window-reopen/`。本轮未调用模型或 AFSIM，未更新安装包。

## 2026-12-09 Linux 桌面单独渲染崩溃后的恢复（F12）

旧的解包候选中，仅让窗口渲染进程崩溃时，Electron 和后端仍运行，但阅读工作台没有自动恢复。源码版现在仅重开原工作台，保留原后端和已保存的阅读进度。短时间内再次失败时停止自动重开，提供手动重试和退出。

在隔离 Linux 桌面中向实际渲染进程注入崩溃后，工作台恢复至同一存档第 2 条。Electron 和后端身份不变，恢复期间无写请求，存档内容和最近打开记录不变。随后再分别验证桌面整进程强制退出及正常关闭，重开后仍保留位置，明确翻页才到第 3 条。18 项桌面与打包预检定向测试通过，连续崩溃和原界面加载失败分支由启动器测试覆盖。回执见 `.cache/qa/commercial-2026-12-09/desktop-renderer-exit/`。修复在源码版复测，未重新打包或发布。

源码桌面同轮还复测了存档目录恢复、导入回执丢失后的只读核对及导出交付给保存操作的字节。未自动操作系统保存对话框，未调用模型或 AFSIM。

## 2026-12-09 运行中单份存档损坏不会影响其他档案（F09、F10）

旧版在已加载的固定史料文件被截断后，列表继续显示上次缓存的进度。现在列表会单独列出暂不可读的文件和原因，不把它列为可打开的存档。直接打开旧列表中的该文件也会提示读取失败和原文件保留。其他正常存档仍可打开。

390 像素 Chromium 在同一后端验证了从旧列表打开损坏档案、打开正常档案第 2 条、放回原文件后恢复同一登记第 2 条。错误提示随恢复消失，无页面重载、浏览器写请求或未捕获页面异常。故障期间原文件和正常档案均未被应用改写。41 项后端定向测试、10 组浏览器主流程、5 组冷启动浏览器回归、前端类型检查和构建通过。

本轮也复测了双后端发现，以及固定史料连续 67 条、冷启动导出、写盘前强制终止后恢复第 2 条和单次重试到第 3 条。未调用模型或 AFSIM。回执见 `.cache/qa/commercial-2026-12-09/archive-file-isolation/`。

## 2026-12-09 存档目录热断开后的识别与恢复（F09、F10、F12）

旧版在后端已加载固定史料第 2 条后移走存档目录，列表仍返回 HTTP 200 和旧进度。修复后，列表、指定存档和回执核对会明确报告目录不可读，不把缓存当成磁盘上已确认的结果。未创建过目录的首次使用仍显示为空；已读出的页面保留。扫描后生成列表期间若目录断开，也不会返回带旧进度的成功响应。

390 像素 Chromium 中人为断开和恢复同一 Linux 后端的隔离存档目录。页面始终未重载，旧选中项保留，重试后重新打开同一登记的第 2 条。浏览器无写请求、无页面异常，检查点字节未改变。41 项定向后端测试与 10 组浏览器主要流程通过。回执见 `.cache/qa/commercial-2026-12-09/archive-warm-outage/`。

最终版本复测了 Linux 双后端的新档发现和并发翻页。正常完整阅读 67 条，77.71 秒内推进 66 次，冷启动后仍可导出；写盘前强制终止后端，重启仍在第 2 条，手动重试只提交到第 3 条。两个检查点在故障后均按预期保留。未调用模型或 AFSIM。

### 刷新存档列表失败后可以直接按键重试

Chromium 基线用 Enter 刷新时，按钮一进入等待状态就失去焦点。响应失败、请求超时或刷新成功后，焦点均未回到按钮。现在刷新期间保留原焦点，同时拒绝重复启动刷新。失败后可再次按 Enter 重试。

Chromium、Firefox 和 Linux WebKit 在 390 像素视口注入 HTTP 503 和不返回响应的请求，分别在约 8.3–8.4 秒进入可重试状态，再通过真实后端恢复列表。每种浏览器三次明确操作对应三次读取，等待时额外按 Enter 不发请求，迟到响应未清空已恢复的列表。原存档可重新打开，冷重启仍在第 1 条，检查点逐字节不变，无额外写入或未捕获页面异常。另通过 Chromium 阅读与预览回归、21 项界面契约、类型检查和生产构建。使用 `--saved-list-retry` 复现，回执见 `.cache/qa/commercial-2026-12-09/saved-list-keyboard-retry/`。

## 2026-12-09 已运行的后端可发现另一边新建的固定史料（F02、F09）

两个 Linux 后端都先启动，再由一侧新建档案。旧版另一侧的列表仍为零条，直接打开和核对创建回执也都返回 409。现在另一侧刷新时只读识别新出现的完整固定史料。发布前重新校验磁盘检查点；读取期间已移除的文件不重新登记。无变化的非固定检查点不反复解码，也不会被动态载入。

双后端实测新建档案、导入档案、直接打开、创建回执与导入回执均可互查。同一导入请求仍返回原登记，文件不变。旧版创建流程生成的未初始化档案不会提前出现，初始化提交后可被刷新发现。390 像素浏览器从空列表刷新后打开新建档案第 2 条，再显式选择另一后端导入的档案第 1 条，页面未重载，浏览器未写入。跨进程翻页冲突回归、磁盘故障专项、10 组浏览器主流程及 37 项后端定向测试通过。

重新跑完 67 条固定史料阅读，77.88 秒内连续推进 66 次。检查点写入前强制停止后端，重启后仍在第 2 条，手动重试推进到第 3 条，未重复提交。冷重启后，已删除档案未重现，其余档案仍在原位置；读完的档案仍可导出。回执见 `.cache/qa/commercial-2026-12-09/archive-live-discovery/`。本轮未调用模型或 AFSIM。

## 2026-12-09 双后端固定史料翻页不会回退进度（F02）

修复前，两个真实后端共享同一隔离存档目录。一个已保存第 3 条，另一个仍能从第 1 条提交成功，把文件写回第 2 条。现在 Linux 多进程对同一档案使用独立写锁，锁内按磁盘记录核对登记和游标。正在保存一份档案时，其他档案仍可推进。已删除档案不被旧请求复活，同 ID 替换不会被旧翻页或旧删除请求改动。

390 像素 Chromium 实测旧请求返回 409，只读同步到第 3 条，用户重新点击后才到第 4 条。两个真实后端都读到相同进度。另验证持锁时同档第二次写请求被拒绝、不同档案可提交，及替换、删除和磁盘故障。35 项后端定向测试、10 组浏览器主流程通过。回执见 `.cache/qa/commercial-2026-12-09/archive-cross-process/`，复现入口为 `tools.qa.archive_cross_process`。本轮只验收同一存档目录下采用该写锁的 Linux 后端与固定史料流程。

另重新运行 67 条完整阅读，82.06 秒完成 66 次推进。写盘前强制终止后端，重启仍停在第 2 条，手动重试后推进一次。已完成档案重启后仍可导出；源码桌面版退出及冷重开也保留原位置，恢复无重复写请求。本轮未调用模型或 AFSIM，未重新打包。

## 2026-12-09 退出旧进程不再回写固定史料副本（F09、F12）

用修复前的两个后端共享同一隔离存档目录。一个进程读到第 2 条、删除另一档案并同 ID 替换第三个档案。另一个仍有旧副本的进程执行全局保存或退出，两种都使进度退回第 1 条、已删除档案重现、替换版本被覆盖。

修复后，固定史料只由创建、导入或实际翻页提交。全局保存和关停不再重写内存里的阅读副本，可编辑会话仍按原方式保存。两项操作分别复测，并从第三个新进程读取结果，第 2 条、删除和替换都保留，前后检查点字节一致。35 项后端定向测试及 10 组浏览器主流程通过。复现脚本为 `tools/qa/archive_passive_checkpoint.py`，基线与修复回执见 `.cache/qa/commercial-2026-12-09/archive-passive-checkpoint/`。这项验证不等同于跨后端同时翻同一档案。

同轮重新完成 67 条固定史料的完整阅读，79.5 秒内推进 66 次。另在检查点写入前强制终止隔离后端，重启后仍停在第 2 条，手动重试只推进到第 3 条；两个检查点均未改变，已完成档案仍能导出。源码桌面版正常关闭、强制结束后重开及目录重新可读后的恢复也通过。本轮未调用模型或 AFSIM。

## 2026-12-09 存档目录不可读后直接恢复（F09、F12）

冷启动时以普通测试文件挡住存档目录，旧版存档列表实际返回 HTTP 200 和空数组。现在目录不可读会返回有明确原因的 503，前端不显示零份存档，也不清除上一次选择。目录恢复后可直接重试读取。首次使用、尚未创建的目录仍正常显示空列表。

390 像素 Chromium 在目录被挡住、临时缺失时都得到明确错误。恢复原目录后，同一个后端和浏览器恢复原档案第 2 条，检查点字节不变，浏览器没有提交写请求。源码 Electron 也从同类故障恢复到第 3 条，未重启其已运行的后端。另覆盖逐文件错误单独显示、扫描后文件被移除不重新登记、读取时不覆盖内存中的更新。33 项后端定向回归、10 组浏览器主流程、5 组启动回归、手动打开专项、前端类型检查和生产构建通过。回执见 `.cache/qa/commercial-2026-12-09/archive-storage-reconnect/`。未测试物理断电，未调用模型或 AFSIM，也未重新打包。

### 2026-12-10 移出损坏的存档后清除过期启动告警

旧版把启动时记录的坏档告警一直显示到进程重启，即使用户已将文件移出目录。新版本以一次成功的目录扫描判断哪些启动告警仍对应在场文件。移出一份只清除对应告警，仍在的坏档和不符合存档命名的 JSON 继续提示。目录失联仍报 503，不会被当作正常的空目录。Chromium、Firefox 和 Linux WebKit 在 390 像素窗口通过键盘刷新，告警由 2 条逐步降为 0 条，原后端继续运行，健康档案仍能打开第 2 条。无页面重载、异常或写请求，健康档和移出的文件字节不变。19 项存档后端回归、21 项报告自检通过。已加入统一验收，独立入口为 `tools.qa.archive_startup_warnings`。证据见 `.cache/qa/commercial-2026-12-10/saved-library-startup-warnings/summary.md`。

继续核对工作台时复现另一处错误。列表的坏档提示已清除，但打开健康档案后，工作台仍从全局通知队列显示两条启动时的旧提示。启动恢复失败现只进后端日志和存档列表，不出现在无关档案的工作台，已有的工作台告警仍被传回。更新同一验收项后，三个浏览器在打开第 2 条时未再显示旧提示，目录最后一条警告仍按预期随文件状态更新。20 项存档回归、21 项界面契约和 21 项验收入口自检通过。见 `.cache/qa/commercial-2026-12-10/isolated-workspace-notices/summary.md`。

同日从当前源码重建 AppImage，并在含中文和空格的隔离用户目录实装。上一版安装包用相同脚本复现移出坏档后刷新仍报告两条旧告警。新包单独复测通过，键盘刷新后告警由 2 条降到 1 条再到 0 条，工作台打开第 2 条未再提示旧告警。无页面重载、存档写请求或页面异常，应用正常退出。实际运行载荷与新构建的 945 个档案相关文件一致。首轮新包连接桌面测试工具超时，未进入功能断言，与后续通过结果分别记录。见 `.cache/qa/commercial-2026-12-10/linux-library-warnings-candidate/summary.md`。

## 2026-12-10 底图修复后 Linux 三格式联合验收（F07、F08、F09、F12、F13）

用本轮源码验收的同一份生产前端和新冻结后端构建 AppImage、Debian 和便携 `.tar.gz`。核对 40 个前端及 Electron 文件、7 个冻结后端模块，并对三种格式各比较 945 个阅读载荷文件，无差异。三种包均实测瓦片失败后自动离线，缩放不再向失败图层发请求，全屏中可以切换底图。强退后重开均保留第 2 条且没有补发，明确操作才推进到第 3 条。

临时用户安装的 AppImage 另通过导入、删除回执和存档卷满盘期间的强退恢复。便携包用 CC Switch 的本地 Qwen 完成《终战诏书》问答及复盘，5 次流请求均发生在强退前，重开只读找回两项，不重复写入或调用模型。39 项验收及打包工具自检通过。回执及校验值见 `.cache/qa/commercial-2026-12-10/linux-map-current-candidate/summary.md`。Debian 仅解包启动，未执行系统级安装，未发布、未运行 AFSIM 或多路径点推演。

## 2026-12-10 当前源码 Linux 安装候选回归（F09、F12、F13）

在 50 组源码验收后另从当前源码重建 AppImage，通过中文及空格路径的临时用户安装入口启动。安装前后包字节一致，运行时解包的 945 个档案载荷与构建候选一致。通过 CC Switch 只读加载本地 `qwen3.8-flash-next-iq3_s` 配置，实际完成《终战诏书》第 3 条的问答与复盘。共五次模型流请求，均在强退前。重开确认两项均从原档只读找回，沿两条出处链接可返回对应按钮，无重发、无写入、无页面异常，检查点不变。新增 `--appimage-launcher` 入口核对两次启动实际使用安装版冻结后端。另通过检查点损坏与删除的区分、UTF-8 备份拒绝与导入回执恢复，以及 33 项定向自检。证据见 `.cache/qa/commercial-2026-12-10/linux-current-unified-appimage/summary.md`。本轮未替换正式安装、发布产物或运行军事推演。

隔离重建 AppImage、Debian 和便携 `.tar.gz`。三种格式与实际运行的共同解包候选各比较了 945 个阅读载荷文件，均无差异。包内前端构建与 Electron 脚本也与本次构建一致。冻结后端核对 825 份史料数据、49 份语料和 7 个阅读及档案模块，全部匹配。扩大模块核对后，确实能拒绝仓库原有冻结后端，其 5 个对照模块内容不同，另缺 2 个公开文书模块。

AppImage 在中文及空格路径的临时用户目录实际安装。Debian 从只读解包目录启动，设置写入隔离配置目录，没有执行系统级安装脚本。便携包从独立目录解包启动。三种包均实测从第 1 条读到第 2 条，手动强退后冷重开仍在第 2 条，无新增写入，原检查点不变；明确推进后才进入第 3 条，再正常退出。AppImage 另验证导入、删除回执丢失后的只读核对，未重复提交。

原打包预检误把带有过时 `enum34` 的 Conda 环境判为可用。预检现用实际构建解释器提前启动 PyInstaller，复现环境返回明确错误且不生成文件，独立打包环境通过。27 项打包回归通过。详情见 `.cache/qa/commercial-2026-12-10/linux-current-artifacts/summary.md`。未改动正式安装、未发布产物，也未运行真实模型或 DSH／AFSIM 推演。

### 2026-12-10 模型配置两项修复的 AppImage 实装（F10、F12、F13）

从当前源码独立重建 AppImage。旧候选实装版仍接受端口 `0`，两个旧冻结后端共享配置时也能回退另一进程刚写入的设置。新候选装入中文及空格路径，两个实际包内后端共用一份隔离配置。桌面端用键盘依次得到无效地址 422、旧草稿冲突 409、核对后保存 200。重开读到新模型和合并的超时设置，密文不变且不回显密钥。核对了三项冻结配置模块、40 项界面与桌面文件、945 个实际运行的档案载荷。另在独立空库使用真实本地 Qwen 完成公开文书首条讲解，强退后只读找回，重开不再次调用模型。见 `.cache/qa/commercial-2026-12-10/linux-model-config-peer-candidate/`。未替换正式安装或执行 AFSIM、多路径点军事动作。

独立固定史料用例强退后只读恢复第 2 条，用户按键才推进到第 3 条。首条已保存但回执未送达的档案也能在重新打开时恢复，无重复创建，检查点不变。38 项打包、安装和进程生命周期自检通过。

## 2026-12-09 当前源码 Linux 安装候选回归（F13）

从当前源码隔离构建 AppImage、Debian 包和便携 `.tar.gz`。三种产物的 945 个阅读载荷文件逐项与解包候选一致，其中包含冻结后端与实际运行的前端。AppImage 用临时用户配置安装在含中文和空格的路径，菜单快捷方式校验通过，没有修改正式安装。Debian 包只解包并以只读安装目录启动，设置保存到可写用户目录，重启后可读。便携包从独立解包目录实际运行。

三种产物均完成首次打开、强制退出、正常关闭并重开。每次恢复仍在第 2 条，没有额外提交，用户明确推进后才到第 3 条。用户级安装的 AppImage 与解包基准都验证了真实导入回执丢失，只有一个预览请求和一次导入提交。核对后可以打开同一登记的存档，应用重开后仍为第 2 条，检查点逐字节不变。两者也核对了交给保存操作的导出字节，未自动操作系统保存对话框。

打包入口现会提前拒绝 PATH 中不兼容的 Node.js。实测 Node.js 12 被拒绝前没有生成构建文件，Node.js 22 与 Python-only 预检均通过。18 项应用生命周期、部署、运行时标识及打包预检回归通过。回执、三种包的摘要及载荷比较见 `.cache/qa/commercial-2026-12-09/linux-current-candidate/`。未调用模型或 AFSIM，未发布产物。

## 2026-12-09 AppImage 原生备份与强退恢复专项（F09、F12、F13）

核对上一候选与仓库原有发布构建的 `app.asar`，两者皆未包含新增的覆盖保护和启动暂存清理。另在测试根目录中用当前 Electron 主进程与 Vue 构建打出 AppImage，沿用当日上一候选的冻结后端。验证前端入口、Electron 主进程和相应构建文件的 SHA-256 一致，安装前后的 AppImage 也逐字节一致。此产物是桌面备份专项候选，不代表冻结后端已同步全部当前源码。

候选实际安装在含中文和空格的隔离用户路径，运行页面来自包内 `app.asar`，API 由包内冻结进程提供。新建、取消、拒绝覆盖、明确替换、重新导入 29,139,422 字节备份与冷重开均通过。确认替换后保留权限，文件摘要一致，重开仍在第 67 条。另在安装版的保存对话框与覆盖确认框分别强制终止桌面进程，复验每次重开都清理暂存、不自动重新导出、原文件不变，手动重试成功。同次生成的解包候选复验了目录不可写、目标被另存替换、原地编辑或删除四种写入故障。

前端类型检查、生产构建和桌面定向回归通过。记录位于 `.cache/qa/commercial-2026-12-09/linux-export-candidate/`。没有替换正式安装，没有发布产物，未调用模型或 AFSIM。此专项未重打 Debian 或便携归档。

## 2026-12-09 Linux 用户安装的长临时目录启动（F12、F13）

把同一个 AppImage 安装在隔离用户目录，并指定含中文和空格的 217 字节临时路径。旧启动器在创建单实例套接字时以 127 退出，日志明确记录路径过长，窗口未打开。新安装脚本生成的启动器只为过长的绝对临时目录建立短私有别名，实际临时存储位置不变。短路径和未设置 `TMPDIR` 的启动方式保持原样。

用相同 AppImage 复测，套接字路径缩短为 56 字节，并确认解析后仍在用户选定的临时目录。第二次启动复用原窗口与后端，正常退出后移除别名，冷重开仍在第 67 条。存档逐字节不变，恢复无写入和未捕获页面异常。3 项启动器定向单测还覆盖多字节计数、参数保真、子进程错误退出码和只删除别名。普通路径的原生保存、覆盖、重新导入也通过回归。

在安装版的 `--native-export-source` 命令后追加 `--verify-appimage-long-tmpdir` 可复现。证据位于 `.cache/qa/commercial-2026-12-09/appimage-long-tmpdir/`。未替换正式安装，未重打 AppImage 或执行系统安装，未调用模型或 AFSIM。

## 2026-12-09 最小 Linux 环境的 AppImage 用户安装（F13）

旧版在找不到 `desktop-file-validate` 时以 1 退出，此时 AppImage 和菜单文件已经写入，但桌面入口未创建。安装脚本现按可用性调用桌面集成工具，缓存刷新失败会提示但不阻断安装。空值或相对路径的 `XDG_DATA_HOME` 回退至用户目录，不把安装文件写进当前工作目录。

用已有 AppImage 在无桌面集成工具的安装环境里实装，安装前后包字节相同，菜单和桌面入口均经独立校验。实际启动后打开固定史料至第 2 条，重复启动复用原窗口和后端。强制结束主进程及正常关闭后，重开均保留第 2 条，恢复过程零写入，检查点不变；明确推进才到第 3 条。51 项 Linux 安装、桌面生命周期和后端定向回归通过，其中删除写盘失败回归同时断言结构化错误码及原存档保留。回执见 `.cache/qa/commercial-2026-12-09/linux-minimal-installer/`。未替换正式安装，未重打包，未调用模型或 AFSIM。

### AppImage 升级准备失败保留原安装

基线在 `--project-root` 无效或菜单校验失败时已替换原 AppImage。内核在复制途中拒绝继续写入时，旧版还留下半截临时文件。现在更新前先验证参数，并在每个目标目录内独立暂存 AppImage、图标、启动器、菜单及快捷方式。准备失败时不会替换已有文件，临时目录也会清理；准备完成后逐个原子替换，不声称多个目录之间支持整体回滚。

用既有 AppImage 在隔离用户目录实装，再分别实测错误项目路径与内核文件大小限制。原包、启动器、菜单、桌面图标和隔离资料样本的字节不变，没有遗留半截文件。失败后仍能运行原 AppImage。固定史料在强退与正常关闭后都恢复到第 2 条，未补发写入，明确操作后才到第 3 条。54 项定向回归通过。证据见 `.cache/qa/commercial-2026-12-09/linux-upgrade-interruption/`。未更新正式安装或重打包，未调用模型或 AFSIM。

### 2026-12-10 AppImage 升级保留原项目配置

用两个不同摘要的真实 AppImage 在同一隔离用户目录原位升级。基线首次安装显式绑定项目，升级省略 `--project-root` 后，应用不再从该项目读取模型配置。密文和密钥实际都在，史料也正常打开。修复后的安装器只读取它此前生成的启动器中的项目路径，不执行旧脚本。更新不带参数时保留路径；传入新目录可显式切换，`--clear-project-root` 可取消固定绑定，不删除原配置。

用相同两份包再次升级，模型名称、47 秒超时和已配置密钥状态按原设置读回，密文和密钥的摘要均未变化。第 2 条打开时没有写入，明确推进才到第 3 条。28 项定向回归通过。回执见 `.cache/qa/commercial-2026-12-10/linux-appimage-upgrade-verified/summary.md`。本次修复的是用户级安装脚本，未重建包、未替换正式安装、未启动模型。

### 2026-12-10 AppImage 下载截断时保留可用旧版（F04、F12、F13）

从真实新包取前 1 MiB 并保留 `.AppImage` 扩展名。旧安装器退出码为 0，且覆盖了原本 343,208,595 字节的可运行程序。随后 AppImage 运行时退出码为 1，无法提取 `AppRun`。修改后在发布文件前读取暂存包的 ELF 和 SquashFS 文件系统长度，无需运行待装文件。截断包被拒并建议重新下载，首次安装也不会生成不可用的入口。这是结构检查，不验证签名，也不保证发现同长度的任意损坏。[AppImage Type 2 文件结构](https://docs.appimage.org/reference/architecture.html)

在独立 Linux 用户目录实际复测。失败后旧程序、启动器、图标、应用菜单和桌面入口五份文件字节未改变。打开旧版窗口仍从第 2 条恢复，零写入，且配置目录不变。用户换用完整包后正常升级，再次从第 2 条恢复，只有主动前进才保存第 3 条。33 项安装、启动和构建回归通过。证据见 `.cache/qa/commercial-2026-12-10/linux-incomplete-update/`，可给 `tools.qa.desktop_appimage_upgrade` 加 `--truncated-update` 复现。未更新正式安装，未调用模型或推演引擎。

### 2026-12-10 合并档案校验与文书修复的 AppImage 候选（U04、U05、U07、F12、F13）

用上一候选和当前源码构建的新候选，在同一隔离安装中走升级流程。先交给安装器一个截断至 1 MiB 的包，安装被拒，五个原安装文件字节未变，原包仍能从第 2 条恢复且不写入。再安装完整新包，仍恢复同一档第 2 条。恢复过程中存档、上次选择、配置密文与测试密钥不变，明确按推进后才保存第 3 条。[实装升级回执](.cache/qa/commercial-2026-12-10/linux-documentary-current/upgrade/result.json)

新包实测 U05。文件选择后拒绝本机检查点、未知格式、字段损坏、损坏条号及空白讲解备份，确认按钮不启用。换回正常固定史料备份后，仅导入一份并打开原版第 2 条。冷开后停在同一条目，存档字节不变。29 项打包和安装回归通过，实际运行包的 945 个阅读载荷文件与构建一致，安装前后 AppImage 文件摘要一致。[原生导入回执](.cache/qa/commercial-2026-12-10/linux-documentary-current/native-backups.json) · [包体核对](.cache/qa/commercial-2026-12-10/linux-documentary-current/package-payload.json)

同一新包使用 CC Switch 的本地 `qwen3.8-flash-next-iq3_s` 实测连接、首条公开文书讲解、问答和复盘。强退重开后首条讲解恢复，问答和复盘分别只读找回，出处链接往返仍在第 3 条。没有重发模型请求，隔离存档字节不变。未更新正式安装，未构建其他安装格式，未执行 AFSIM 或多路径点军事动作。[首条讲解回执](.cache/qa/commercial-2026-12-10/linux-documentary-current/qwen-first/result.json) · [问答与复盘回执](.cache/qa/commercial-2026-12-10/linux-documentary-current/qwen-annotations/result.json)

## 2026-12-09 导入回执丢失后只读核对（F09）

旧版在导入已写盘、回执被拦截 13.2 秒后仍锁住对话框，重新确认会重传原文件。现在可以停止等待，关闭再打开对话框仍保留待核对请求。只读查询按原导入请求与存档 ID 核对，代理普通 404 不会解锁重传，也不会打开同 ID 的替换档案。若未找到原记录，只有用户明确操作才用同一请求重试。

桌面与 390 像素 Chromium 复测通过。真实 29,139,422 字节的第 67 条档案在回执被拦住后仍能打开，浏览器只上传一次。并行导入、替换和删除隔离、10 组浏览器主流程、24 项后端定向测试、前端类型检查与生产构建通过。回执见 `.cache/qa/commercial-2026-12-09/import-receipt-check/`。本轮未调用模型或 AFSIM。

另实际停止并重启后端，保留原浏览器窗口。只读核对恢复了原档案第 2 条，重启后没有导入 POST，文件字节不变。回执为同目录的 `cold-post-result.json`。

### 本机备份文件读取失败与停止等待

读取失败原先只显示浏览器异常，并保留输入框的旧文件选择。现在显示可执行的提示，清空该次选择，使读者可以重新选同一个备份。本机读取与后端校验分开标示。停止等待读取后焦点回到文件选择框，已经发起的本机读取若迟到，结果被丢弃，不上传也不成为下一次预览。

用 Chromium、Firefox 和 Linux WebKit 的独立备份，注入一次本机读取失败及一次延迟完成。专项检查同文件明确重选、未发预览请求、未导入、未改原存档，并继续核对真实预览与明确确认。使用 `--import-preview-binding` 可复测，证据见 `.cache/qa/commercial-2026-12-09/import-local-file-recovery/`。未调用模型或 AFSIM。

固定史料源码完整验收 `--profile full --desktop` 共 24 组通过、0 失败。三种浏览器各读完 67 条并完成真实下载、导入往返和冷重开。源码 Electron 通过强制退出后导入及删除回执的只读恢复。识别出的故障和修复回执在同目录的 `baseline/` 和 `final/`。未重新打包。

## 2026-12-09 固定史料首条与存档同时保存（F05）

旧版创建请求已写盘、但回执未送达时，前端等待 12.6 秒仍不能操作，后端同时出现一个没有首条内容的登记。现在首条内容与本机存档在同一次提交中保存，失败前不会发布不完整记录。可主动停止等待或在 12 秒后只读核对。代理返回普通 404 不会解锁重复创建。若原请求未到达，用户可用同一请求标识重试，不会把已打开或已推进的档案重置到首条。

Chromium 桌面与 390 像素专项均成功找回已保存的首条，各只有一次写请求。未送达专项仅在明确操作后重试，复用原请求标识且只产生一份完整档案。磁盘故障不留新存档，恢复后才可打开。冷重启后打开同一份档案第 1 条，浏览器未写入，检查点摘要不变。四窗口并发、10 组浏览器主流程、21 项后端定向测试、前端类型检查与生产构建通过。复测脚本为 `tools/qa/fixed_source_launch_browser.js`，回执见 `.cache/qa/commercial-2026-12-09/fixed-source-launch/`。本轮未调用模型或 AFSIM。

源码 Electron 实际强制退出与正常退出均通过。再次打开仍为第 2 条，期间检查点逐字节不变且恢复没有写请求，手动推进后才到第 3 条。本轮未重新打包，桌面回执为同目录的 `desktop-run.log`。

### 首条写入途中强退与双后端重新核对

首条内容已写到候选文件、正式档案尚未发布时，另一个 Linux 后端原来会返回「未找到」，虽然写进程仍持有档案锁。现在跨进程核对会在回报确实不存在前重新检查写锁和正式档案。其他进程仍在写时返回明确的忙状态，不创建锁文件，也不开放错误重试。当正式档案已经可读时，仍直接返回原打开回执。

用真实 Chromium 提交首条后，在正式替换前以 `-9` 结束测试后端。冷启动回收候选文件，档案列表没有半成品。刷新只恢复原打开请求，先只读确认尚未保存，再用相同请求号手动重试一次。另一个后端随后读到同一份第 1 条，先前未提交的审计记录单独保留。24 项后端定向测试通过。证据见 `.cache/qa/commercial-2026-12-09/fixed-first-launch-crash/`。用 `python -m tools.qa.fixed_launch_crash --expect-busy --out <新测试目录>` 可复现。未调用模型或 AFSIM。

## 2026-12-09 翻页回执丢失后允许继续浏览其他档案（F03）

旧版在读到后台仍活跃、随后丢失进度的情况下，等了 21.2 秒仍锁住工作台。现在可以停止等待，或在额外等待 12 秒后自动释放界面。返回同一档案仍须核对保存位置，期间不能再提交下一条。检查先确认后台不再活跃，再读取同一登记的存档，避免将提交前的快照当作最终结果。代理无类型 404 不会当作失败已确认或存档已删除。

实际 Chromium 在桌面宽度用键盘停止等待，在 390 像素宽度触发自动释放。两次都能打开另一档案，再回到原档核对第 2 条，浏览器各只发一次原始 POST，未自动重试。启动时接管后台活动、翻页回执、两处翻页按钮、末条状态和 10 组浏览器主流程均通过。前端类型检查、生产构建及 19 项后端定向回归通过。复现脚本为 `tools/qa/archive_receipt_detach_browser.js`，回执见 `.cache/qa/commercial-2026-12-09/archive-receipt-detach/`。本轮未调用模型或 AFSIM。

完整流程重新实跑，75.22 秒内推进 66 次至第 67 条并正常结束。另在第 3 条写入前强制终止隔离后端（退出码 `-9`），重启后两份检查点的字节未变，中断档案停留第 2 条，明确重试后才到第 3 条，未重复提交。已完成档案仍可在重启后导出。回执见同目录的 `lifecycle/result.json`。

### 另一后端核对正在写入的翻页回执

下一条已写入候选文件、尚未替换正式存档时，另一后端没有原进程的运行状态。旧版会用仍在磁盘上的上一条结束核对，并重新启用「下一事件」。现在只有翻页回执的快照核对需要取得只读锁。另一进程仍持有写锁时保持待核对，不把旧条目当成结果。普通查阅仍可读上一条，不受影响。

双后端试验在隔离 Chromium 让翻页回执超时，随后只读核对。提交期间新一轮翻页保持禁用，另一档案仍可推进。正式保存后明确核对一次，打开第 2 条，两个窗口各只有一次原始翻页提交。Chromium、Firefox 和 Linux WebKit 的请求编号和档案身份回归通过；另实测后端挂起约 13 秒后恢复末条，未自动重发。24 项后端定向测试、21 项界面契约、类型检查和构建通过。用 `tools.qa.archive_parallel_commits --browser --peer-receipt --expect-peer-busy` 复测。基线和修复证据见 `.cache/qa/commercial-2026-12-09/peer-advance-receipt/`。未调用模型或 AFSIM。

### 翻页成功回执必须对应本次读取请求

Chromium 基线中，把另一份同源档案的真实第 2 条快照作为返回结果，并让回复中的编号、登记和游标看起来与当前预期一致，旧版即显示第 2 条。实际检查点仍在第 1 条，刷新才纠正。现在固定史料翻页的成功回执只在本次检查点提交后回送请求编号。编号缺少或不匹配时，界面保留已确认的位置，并只读核对存档，不会自动重发翻页。请求编号不写入检查点或普通快照。

Chromium、Firefox 和 Linux WebKit 各拒绝缺少编号及旧编号两类假回执，再接受匹配回执，并通过只读核对恢复一条确实已保存但未携带编号的兼容响应。每种浏览器最终只实际保存两条，重启仍为第 3 条。Chromium 在 58.14 秒内连续读完 67 条，冷重启后仍为已读完，可导出 29,139,422 字节备份。真实暂挂后端的回执丢失专项也通过，恢复后未重复提交。2 项后端定向测试、21 项界面契约、前端类型检查及构建通过。使用 `--advance-response-binding` 复现，回执见 `.cache/qa/commercial-2026-12-09/advance-response-binding/`。

### 后端原进程暂挂时找回已经保存的末条

末条已落盘、响应未交给页面时，约 13 秒挂起隔离 Linux 后端。三个浏览器都留在先前已显示的位置，提示未能确认，不关闭档案或自动重做翻页。恢复同一进程后，按 Enter 只读核对，显示已保存的末条。旧版在核对成功后丢失焦点，修复后三种浏览器均可直接继续用键盘打开「阅读操作」。

每份档案只有一次登记和七次翻页写入，故障期间及核对后无额外写入。另做实际冷重启，均恢复第 8 条，检查点与末条写入后逐字节一致。Chromium 的 320 像素翻页回归、21 项界面契约、类型检查和生产构建通过。跨浏览器命令追加 `--paused-receipt` 可复现，修复前后回执及截图见 `.cache/qa/commercial-2026-12-09/backend-pause-receipt/`。未覆盖整机睡眠、模型或运动执行。

## 2026-12-09 删除存档收不到回执（F09）

复现时后端已经删除存档，旧版前端在 13.1 秒后仍锁住对话框，也没有停止等待或核对入口。现在既可用键盘停止等待，也会在删除等待 12 秒后释放界面。未确认时，同一对话框重新打开也不能直接重发删除。只读核对有独立的 8 秒上限。后端确认原存档不存在才清理该选择，代理普通 404 保留原状态，同 ID 已有替换时旧确认失效。

1280、390 像素 Chromium 均通过。各次专项只发送四个手动触发的 DELETE，没有自动写入或浏览器未捕获异常。并发读取和磁盘故障回归也通过。后端真实重启后，已删除项不再恢复，保留项仍在第 2 条，并发用例的检查点字节不变。前端类型检查和生产构建、19 项后端定向测试、10 组浏览器主流程通过。复现脚本为 `tools/qa/archive_delete_wait_browser.js`，回执见 `.cache/qa/commercial-2026-12-09/archive-delete-wait/`。本轮仅验证固定史料存档，未调用模型或 AFSIM。

### 删除成功回执必须属于本次操作和原档登记

Chromium 基线收到同编号但不属于本次请求的成功回执后，会隐藏固定史料并清除最近选择，尽管磁盘文件仍在。现在成功回执必须同时匹配本次请求编号和被删除档案的登记身份。错配或缺少这些信息的旧版回执不会移除记录，用户可以只读核对，不会自动重发删除。

Chromium、Firefox 和 Linux WebKit 各拦截旧请求、不同登记、无绑定旧版三类成功回执。每次都保留原档与选择，只读核对未额外发起删除。最后一次明确确认实际删除了目标，另一份档案与冷重启后的阅读位置不变。Linux 源码 Electron 另通过真实删除后回执丢失、强制退出及重开只读核对。后端替换隔离专项、21 项界面契约、前端类型检查和生产构建通过。使用 `--delete-receipt-binding` 复现，回执见 `.cache/qa/commercial-2026-12-09/delete-receipt-binding/`。

### 另一编号的不存在响应不能清除当前存档

Chromium 基线中，把后端对另一编号返回的真实「存档不存在」404 交给当前档案的启动恢复请求，旧版会清除最近选择，磁盘存档却仍在。不存在响应现带有对应的档案编号。前端启动恢复、直接打开、预览、删除核对及相关状态读取只接受与本次档案编号一致的不存在响应。兼容旧服务时只接受其标准消息中明确匹配的编号。无法核对的响应视为暂时失败，不删除列表项或清除选择。

Chromium、Firefox 和 Linux WebKit 均复测启动恢复、旧式预览 404、删除及删除只读核对的错档响应。重新连接、再次预览、实际只读核对均可恢复，冷重启后检查点不变。Linux 源码 Electron 的真实删除、回执丢失及冷重开核对仍通过，Chromium 的 10 项主要流程也验证匹配的 404 仍能清除不存在的选择。3 项后端专项、21 项界面契约、类型检查与构建通过。使用 `--missing-session-identity` 复现，回执见 `.cache/qa/commercial-2026-12-09/missing-session-identity/`。

## 2026-12-09 同 ID 重新导入与旧窗口隔离（F02）

基线中，删除固定档案并用同 ID 导入不同版本后，如果阅读位置恰好相同，旧窗口的翻页请求会返回 200，把新档案从第 1 条错误推进到第 2 条。新版界面提交固定档案的来源摘要和本机登记标识，后端在写入前核对。每次重新导入重新登记，即使重导的是同一版本和同一份文件。旧检查点保留读兼容，不因读取而重写；携带标识的新请求才启用这一保护，旧 API 请求仍兼容。

浏览器实测不同版本替换后，旧点击返回 409 并回资料库，新档案位置不变。同版本重导时，旧窗口仅靠轮询就退出，不发起翻页写入。明确重新打开后，点击一次正常到第 2 条。真实后端重启后保留本机登记标识、阅读位置和检查点原字节。本机登记标识不随导出文件传递。

11 项后端定向回归、10 组浏览器主流程、6 组史料预览回归、前端类型检查与生产构建通过。回执见 `.cache/qa/commercial-2026-12-09/archive-replacement/`。本轮未调用模型或 AFSIM。

## 2026-12-09 模型配置的双窗口冲突（F10）

基线中，一窗口先保存新模型，另一窗口只改超时，旧草稿按全量保存后把模型改回了旧值。现在保存和测试连接都核对读取时的配置版本，过期请求返回 409。重读时只保留本窗口实际编辑过的字段，两边都改过的字段会提示核对，不自动提交。若地址变化，不会把尚未保存的密钥草稿带到新地址，清除密钥也需要重新确认。

两个真实 Chromium 窗口通过不同字段合并、同字段冲突、旧配置连接测试和更换地址的回归。真实后端冷启动后，已保存配置仍能读取，重启前的请求被拒绝，测试密文逐字节不变。31 项配置回归、10 项浏览器主流程、配置超时和丢失保存回执回归、前端类型检查及生产构建通过。回执见 `.cache/qa/commercial-2026-12-09/model-config-revision/`。未使用个人凭据，也未调用模型或 AFSIM。

### 2026-12-10 两个 Linux 后端共用加密模型配置（F10）

原双窗口回归使用同一后端。补测启动两个独立后端并共享一份测试密文和密钥。旧进程只改超时，仍用进程内的旧版本保存，回 HTTP 200 并把模型和占位密钥一起回退。修复后，读设置可采用另一进程已经保存的配置，存储锁覆盖版本核对与写入。旧草稿的保存和连接测试返回 409，正在写入的锁也会拦下并发保存。活动中的本地模型操作不会因重读设置而中断。

真实双后端同时保存时只有一方成功。Chromium 双窗按 U08 走查，第二窗重读后保留本窗超时草稿，并采用第一窗的新模型；明确保存后两个后端读到一致结果。冷进程仍读到新模型与超时，最终密文保留更新后的占位密钥，无凭据回显。23 项定向回归通过。未使用真实模型或重新打包。[复现说明](tools/qa/README.md#keep-stale-windows-from-overwriting-or-testing-changed-model-settings)，回执见 `.cache/qa/commercial-2026-12-10/model-config-peer/`。

### 2026-12-10 修复配置后从首页恢复讲解入口（F05、F10、F13）

旧进程在另一后端修复损坏配置后，首页点「重新检查运行状态」仍报告不可用。状态接口现在只读核对最新密文和密钥，不启动模型、不停止正在执行的任务，也不改写配置。仅恢复有效密钥也能使讲解入口重新可用。模型仍不可读时，固定史料可照常打开。

在两个源码后端及两个包内冻结后端上分别用 Chromium、Firefox 和 Linux WebKit 复测。均在原进程确认「修复后可用、密钥移出后不可用、恢复密钥后可用」；模型配置不可读时实际打开固定史料第 1 条，没有启动模型或暗中提交其他写操作。58 项定向测试通过。新 AppImage 在隔离安装中另验证模型配置冲突与冷恢复，以及真实 Qwen 首条公开文书讲解强退冷恢复。结果见 `.cache/qa/commercial-2026-12-10/documentary-launch-readiness/summary.md`。未更换日常安装，未执行 AFSIM 或实际军事路径点。

## 2026-12-09 模型配置等待超时与断线恢复（F10）

基线中，测试连接无响应时没有停止等待入口，关闭配置窗口后存档操作仍被锁住。现在可以停止等待或关闭对话框，旧响应不会显示为新测试结果。提示不把结束界面等待当成后台请求已停止。读取配置 8 秒、保存 12 秒无回应后均可重试；保存结果不明时保留用户输入，重新打开对话框也不会覆盖草稿。连接测试按已保存的模型超时并预留目录核对和网络时间。

Chromium 验证使用真实配置读写和模拟连接响应，覆盖了保存已在后端提交但客户端没收到回执、取消和关闭后释放界面、否定的 HTTP 200 不显示成功，以及明确重试。另有 30 项定向配置回归、10 项浏览器主流程、390 像素离线运行状态检查、前端类型检查与生产构建。回执见 `.cache/qa/commercial-2026-12-09/model-config-wait/`。使用隔离空密钥配置，本轮未接触实际模型账户或调用 AFSIM。

### 2026-12-10 更换模型地址时丢弃旧地址的未保存密钥

旧版在填写新密钥后手工更换地址，会把原草稿与新地址一起保存。隔离后端用占位密钥复现，并在冷启动后确认旧版确实将密钥登记到新地址。修复后主动更换地址时清除未保存的密钥及原地址的清除勾选，提示需要时重新填写。仅调整末尾斜杠不清除草稿，切回原地址也不会恢复已丢弃的密钥。三浏览器实测保存新地址不会提交旧密钥，明确重新输入后才保存密钥，两种操作均无凭据回显。界面重开和后端冷启动读回一致，密文不被读取操作改写。23 项定向回归、前端类型检查和生产构建通过。独立复现入口为 `tools.qa.model_key_draft`。证据见 `.cache/qa/commercial-2026-12-10/model-key-address/summary.md`。本轮未使用 CC Switch 实际凭据或调用模型。

### 2026-12-10 手册 U08 的模型端口校验与修正后冷重开（F06、F10）

旧版保存端口 `0` 时回 HTTP 200，把无效地址写入加密配置，并因地址发生变化清除原配置中的占位密钥。现在输入了无效端口、畸形地址、查询参数或片段时，保存返回 422，保留原生效配置、密文及配置版本号，不重置运行时。IPv6、留空使用协议默认端口、末尾斜杠和已支持的旧接口迁移仍可用。先前误存的无效地址不再被应用，原密文保留，可重新保存有效配置。

按手册在 Chromium、Firefox 和 Linux WebKit 的 390 像素视口复测。错误地址和同一次编辑的超时草稿保留，连接按钮不可用。修正地址重新保存后，隔离后端冷重开读到正确地址和 70 秒超时，且未改写密文。19 项定向回归和前端生产构建通过。此次的连接错误为故障注入，未调用真实模型，也未替换安装包。回执见 `.cache/qa/commercial-2026-12-10/model-config-invalid-address/verified/result.json`。

### 2026-12-10 模型配置表单窄屏与宽屏排版（F10、F11）

实测旧版在 320 和 390 像素下拆行显示 API 地址标签，1440 像素窗口内的表单反而挤在 170 像素宽的左列。修复后窄屏标签在各自控件上方，宽屏在同一行对齐标签和输入，Chromium 的 1440 像素窗口实测表单可用宽度恢复为 710 像素。Chromium、Firefox 和 Linux WebKit 均在 320、390、1440 像素实测配对及无横向溢出，320 像素下用 Tab 从预设到地址、用 Enter 展开和收起高级设置，再用 Enter 保存一次并重启核对。独立入口 `tools.qa.model_key_draft --layout`。见 `.cache/qa/commercial-2026-12-10/model-settings-layout/summary.md`。

当前 AppImage 隔离安装后复测两项改动。原生窗口中的标签与输入框同行对齐，实际换地址后的第一次保存不带旧草稿，明确填写后第二次保存才登记占位密钥。正常关闭和重开后，配置密文未改变，UI 不回显密钥。原生截图仍看到对话框外层额外的滚动条，已留存待修。另在同一安装包的全新隔离配置中由 CC Switch 的本地 Qwen 实际完成《终战诏书》问答与复盘。六次模型流请求均在强退前，重开后两项和出处只读找回，无补写或重复模型调用。已核对 40 个前端及 Electron 文件、实际运行的 945 个档案载荷及 7 个冻结模块。未替换正式安装或验收多路径点推演。见 `.cache/qa/commercial-2026-12-10/linux-model-settings-candidate/summary.md`。

随后复现并关闭模型配置对话框的外层滚动条问题。旧 AppImage 的外层横竖各溢出 1 像素，新 AppImage 两个方向都为 0，表单垂直滚动范围仍为 348 像素。原生键盘保存和关闭后焦点恢复通过，冷启动读回相同配置且不回显密钥。Chromium、Firefox 和 Linux WebKit 在 320 × 420 像素下也通过内层滚动、键盘保存、高级设置和可见底栏专项。新安装只用于隔离验收，未替换正式版本或调用模型。见 `.cache/qa/commercial-2026-12-10/native-settings-scroll/summary.md`。

## 2026-12-09 阻止损坏的导出文件被保存（F09）

基线中，带有正常首尾标记、但内部 JSON 语法错误的 HTTP 200 响应会被保存为文件。新版后端提供响应原始字节的 SHA-256 摘要，支持该校验的浏览器会在触发下载前比较摘要。旧后端不提供摘要，或当前渲染器不支持摘要计算时，仍检查完整 JSON 与基本存档结构。

Chromium 实测拦截了语法损坏、缺少紧凑格式字段、摘要格式错误和正文被改动四种情况。有效旧文件仍可下载。29,139,422 字节的第 67 条档案下载与源文件逐字节一致，重新导入位置不变。60 秒无数据时未留下局部下载，用户可重试。源码 Electron 也能读取摘要并向保存操作交付一致的字节，本轮未验收系统保存对话框。17 项后端定向回归、10 项浏览器主流程、跨窗口导出检查、前端类型检查和生产构建通过。回执见 `.cache/qa/commercial-2026-12-09/archive-export-integrity/`，未调用模型或 AFSIM。

### 备份校验通过也必须核对档案身份

Chromium 基线将完整的另一份备份连同它自己的正确 SHA-256 作为导出响应送达，旧版会实际保存该文件。现在后端从本次导出的记录填入档案编号、登记身份和来源摘要，前端先核对身份，再核对响应字节。文件格式和字节未因新增响应头而改变。旧版响应没有身份头时会核对文件内容中的档案编号和来源摘要。该兼容路径不能验证未写入便携文件的本机登记身份。

Chromium、Firefox 和 Linux WebKit 各拒绝 4 种错配，覆盖另一档案、有无身份头、同编号但不同登记及旧式同编号不同来源。随后显式重试成功保存正确的旧式和当前响应，核对磁盘文件 SHA-256、无额外写入、存档与冷重启位置不变。Chromium 另实测第 67 条的 343,444,918 字节展开下载及正确拒绝超限导入，并回归了缺少 SubtleCrypto、坏摘要和无摘要旧响应。2 项后端专项、21 项界面契约、前端类型检查和生产构建通过。使用 `--export-identity` 复现，回执见 `.cache/qa/commercial-2026-12-09/export-response-identity/`。

## 2026-12-09 史料预览、出处和返回阅读位置（F08）

基线中，同一文件用同 ID 重导后，旧窗口的条目预览仍返回 200。现在条目预览、出处索引、名单复核和阅读位置都核对打开时的登记标识。旧窗口不采用替换档案的结果。名单出处复核增加 8 秒读取时限，超时后仍可查看原编制，也可手动重试。

Chromium 实测在轮询尚未收到替换通知时发起预览，旧请求返回 409；模拟代理丢掉身份参数并返回 200，前端仍拒绝替换档案的出处索引和阅读位置。名单复核约 8.4 秒后提示超时，迟到回执未覆盖提示，手动重试成功。专项没有提交写入或改动检查点。16 项后端定向回归、6 项预览生命周期检查、10 项浏览器主流程、跨窗口阅读和文书讲解模拟中断回归、前端类型检查及生产构建通过。回执见 `.cache/qa/commercial-2026-12-09/archive-citation-identity/`，未调用模型提供方或 AFSIM。

## 2026-12-09 导入回执与打开档案一致（F09）

基线中，导入 1.2.0 写盘成功但回执尚未送达时，另一客户端可删掉它并用同 ID 导入 1.2.4。旧窗口收到原回执后会直接打开 1.2.4。新版回执包括该次登记的来源摘要和本机标识，只有快照匹配时才打开。同一文件重新导入也属于新的登记。若已确认替换或删除，原回执不能再重试打开；若只遇到临时读取故障，重试仅重新读取快照，不再次提交导入。

Chromium 实测了不同版本替换、同文件重导、确认删除和临时 503。即使代理忽略身份参数并返回 200，前端仍会拒绝不匹配的快照。后端真实重启后重试丢失的回执仍打开原档案，原检查点逐字节不变。两个窗口并行导入、约 29 MB 的第 67 条档案往返、15 项后端定向回归、10 项浏览器主流程、前端类型检查与生产构建均通过。回执见 `.cache/qa/commercial-2026-12-09/archive-import-open-identity/`。未调用模型或 AFSIM。

### 确认导入只保存已校验的文件

Chromium 基线中，选中甲文件后若收到了完整的乙文件预览，旧版会展示乙并启用确认。确认后却实际写入甲，回执才报告无法核对。现在前端先核对文件中的档案编号、进度与来源，并核对当前校验请求。新后端还会在写盘前比较本次提交与预览时上传的 JSON 文本摘要，包括选用的旧版快照。摘要不符则拒绝写入，并允许重新校验当前文件。旧后端没有校验绑定时仍可按文件元数据核对预览，但不具备新版的二次文本核对。

Chromium、Firefox 和 Linux WebKit 均拒绝错档预览和校验后发生变化的提交。重新校验并确认后各只登记一份档案，原档不变，冷重启保留正确进度。Chromium 另实测约 29 MB 的第 67 条紧凑备份往返，Linux 源码 Electron 通过导入回执未到时强制退出、重开后只读找回第 2 条且不重新上传。3 项后端专项、21 项界面契约、类型检查与生产构建通过。使用 `--import-preview-binding` 复现，回执见 `.cache/qa/commercial-2026-12-09/import-preview-binding/`。

## 2026-12-09 浏览器存储恢复后保留最新选择（F09、F12）

基线中，打开 A 后阻止 IndexedDB 写入，再打开 B。备用存储记住了 B，刷新恢复 IndexedDB 后却自动打开了旧档案 A。现在两份按后端保存的记录使用同一版本号。启动选用较新的记录，并补写另一份。确认清除只使对应版本的选择失效，旧窗口不能清除较新的选择。

Chromium 双向注入存储写入故障，复测 IndexedDB 恢复后继续打开 B、清除 B 后不再请求已删除存档，以及备用记录不可写时由更新的 IndexedDB 正常恢复。专项未捕获异常为零，唯一后端写入是用户确认的删除。10 项浏览器主流程、5 项启动回归、跨后端记录隔离、两窗口迟到删除响应、独立 Chrome 强制退出、源码 Electron 冷恢复及前端构建通过。回执见 `.cache/qa/commercial-2026-12-09/resume-storage-recovery/`，测试脚本为 `tools/qa/archive_resume_storage_recovery_browser.js`。本轮未调用模型或 AFSIM。

### 浏览器的档案身份记录损坏时不自动打开同编号档案

Chromium 基线中，另一客户端删除并用同编号重新导入同一份文件后，如果浏览器的档案身份记录损坏且 IndexedDB 不可用，旧版会退回只含编号的旧键，自动打开新登记的档案。现在仅在浏览器中没有当前后端的记录时才读取旧键。已有记录损坏时，若无法从 IndexedDB 找回身份，则留在启动页，由用户从存档列表重新选择。服务端存档不受影响。

Chromium、Firefox 和 Linux WebKit 均测试了损坏的 JSON 和缺少登记身份的记录。三种浏览器在用户选择前未发出档案快照请求，明确打开后均记住正确登记。IndexedDB 正常时能修复损坏的镜像，真正的旧版记录仍可迁移。重启后端并从独立浏览器上下文打开时仍在第 1 条，检查点逐字节不变，没有额外浏览器写请求或未捕获页面异常。21 项界面契约、类型检查和生产构建通过。使用 `--resume-mirror` 复现，回执见 `.cache/qa/commercial-2026-12-09/corrupt-resume-mirror/{baseline,final}/result.json`。

启动页现会说明无法确认上次打开的存档，并提供「查看已保存战局」。三种浏览器在 390 像素视口均通过 Enter 打开存档列表，焦点转移到选中的「已保存战局」标签。选中并打开档案后，再返回启动页不再显示提示。此前的错误打开、旧版迁移、检查点和后端重启回归同轮通过。Linux 源码 Electron 另外复测了同 ID 换档阻止自动打开、强制退出后恢复并继续阅读、正常退出，未在 Electron 注入浏览器存储损坏。回执见 `.cache/qa/commercial-2026-12-09/resume-mirror-notice/` 和 `resume-mirror-notice-desktop/`。

### 2026-12-10 桌面恢复记录损坏时不自动打开旧档（F09、F10、F12）

旧版把桌面恢复记录不存在、损坏和暂时无法读取混为同一状态。隔离 Linux 桌面上实测截断恢复记录后，旧版直接打开浏览器缓存中的另一份档案，并用旧选择覆盖损坏的记录。新版只在桌面记录不存在时迁移旧镜像。记录损坏时保留原文件和镜像，在启动页提示用户从列表重新选择。

复现命令为 `python -m tools.qa.desktop_exit_lifecycle <回执目录> --verify-corrupt-resume-marker`。修复后启动没有读取旧档，回车进入列表时焦点正确，明确选择另一份档案后，下次冷重开恢复这份档案。独立验证缺失记录仍可迁移，显式空记录不会被旧选择覆盖。两个档案的检查点逐字节不变，五段验证均无档案写请求、无未捕获页面异常，窗口正常退出。28 项桌面和安装器单测通过。回执见 `.cache/qa/commercial-2026-12-10/desktop-resume-marker/summary.md`。

## 2026-12-09 浏览器恢复记录按后端分开（F09、F12）

基线中，同一个网页地址切换两个本地后端，只在 A 打开过 1.2.0，首次访问 B 却自动打开 B 中同 ID 的 1.2.4。原因是浏览器的持久化记录虽按后端保存，回退路径仍会采用全局最近 ID。现在浏览器回退记录也按后端保存，清除选择时保留该后端的空记录，不再借用另一个后端的 ID。只有能归到当前后端的旧记录才会迁移，保留了仅有一条无归属旧记录时的首次恢复兼容。

隔离 Chromium 复测中，首次进 B 保持在资料库，未请求跨后端的档案。A、B 分别选择后可独立恢复，确认删除 B 的档案不会清除 A 的选择。IndexedDB 禁用与旧记录迁移两种专项通过，浏览器读流程未写入 API。另通过 10 项主流程、5 项启动回归、同 ID 冷恢复与删除专项、源码 Electron 强制退出和重启回归、前端类型检查及生产构建。回执见 `.cache/qa/commercial-2026-12-09/resume-backend-scope/`。本轮未调用模型或 AFSIM。

## 2026-12-09 冷启动不自动打开同 ID 的另一份史料（F09、F12）

基线中只保存会话 ID，曾打开 1.2.0，关闭后用同 ID 导入 1.2.4，再打开应用会直接进入 1.2.4。现在浏览器和桌面端同时记住来源摘要与本机登记标识。重启发现不匹配时留在资料库并提示核对，即使替换前后是同一版、同一个文件也要明确选择。旧版仅含 ID 的恢复记录仍可读取，首次成功打开固定史料会补充登记信息。另一窗口先选择新档案后，迟到的旧档案删除回执不会清除这个选择。

实际 Chromium 在 IndexedDB 可用和不可用两种情况下均通过替换、重新打开和迟到 404 测试。另用独立 Chrome 强制退出并恢复原位置。源码 Electron 真正退出并重启后拒绝自动打开替换档案，明确选择后读取 1.2.0，检查点逐字节不变。10 项核心浏览器主流程、5 项启动回归、4 项相邻浏览器专项、Electron 本地 IPC 回归、前端类型检查和生产构建通过。回执见 `.cache/qa/commercial-2026-12-09/cold-archive-identity/`。未调用模型、AFSIM 或重打安装包。

## 2026-12-09 从存档列表打开时的超时、取消和替换（F06、F10、F11）

故障基线中，后端已生成快照但浏览器一直未收到。如果挂起 16.2 秒，当前和其他档案的打开按钮仍不可用，页面没有取消入口或失败提示。现在可以用键盘取消读取，15 秒还未读完时会提示超时并重新启用存档入口。取消和超时都保留原来的选择，旧响应不能覆盖随后主动选中的档案。

实际 Chromium 暂缓真实快照响应，超时提示在约 15.4 秒出现。390 像素宽度下可用键盘取消并返回原按钮，随后能另选或重试。还测了同 ID 替换后必须核对刷新后的档案再选、临时 503 保留列表和选择、确认 404 仅移除不存在的档案。专项中浏览器写入和未捕获异常均为零。13 项后端定向回归、10 项浏览器主流程、5 项启动回归、同 ID 删除和启动 404 专项、前端类型检查及生产构建通过。复现和截图在 `tools/qa/archive_manual_open_browser.js` 和 `.cache/qa/commercial-2026-12-09/manual-archive-open/`。本轮未调用模型或 AFSIM。

## 2026-12-10 打开存档时的快照不完整故障（F06、F10、F11）

用真实隔离后端保存两份公开史料讲解档案，在浏览器只修改指定读取请求的 HTTP 200 响应。旧版手动打开后没有错误提示，冷启动则在恢复失败后仍提供「返回当前战局」。修复后，手动打开和自动恢复均先核对存档标识、已初始化状态和工作台所需字段。无效响应不进入工作台，也不清除上次选择，用户可以显式重试。

Chromium、Firefox 和 Linux WebKit 均复现旧行为，修复后均通过。手动失败提示获得键盘焦点，返回原档仍是第 3 条，明确重试可打开另一档的第 2 条。冷启动失败不暴露返回按钮，重新连接可恢复原档。检查点逐字节未变，浏览器无写请求或页面异常。复现命令 `python -m tools.qa.archive_open_snapshot --frontend frontend/dist --out <新回执目录>`，修复后回执见 `.cache/qa/commercial-2026-12-10/archive-open-snapshot-final-position/result.json`。固定史料核心回归 12 组通过、0 失败，完整模式另有 16 项未在本轮运行，回执见 `.cache/qa/commercial-2026-12-10/fixed-reader-after-snapshot-check/result.json`。本轮不调用真实模型或执行 AFSIM。

## 2026-12-10 导入与首次打开时的快照不完整故障（F05、F09）

在真实存档提交之后，仅修改发到浏览器的 HTTP 200 快照。旧版导入会关闭对话框而未打开档案，首开固定史料或史料讲解也会失去核对入口。三个入口均可能在工作台尚未打开时记录新档为最近选择。现先校验可打开的快照。失败保留原选择和本次回执，用户可从原入口核对或重试打开，不会重新导入或创建。

用 `python -m tools.qa.archive_open_snapshot --commits --frontend frontend/dist --out <新回执目录>` 复现。Chromium、Firefox 和 Linux WebKit 的九组用例均通过，覆盖正常提交、首次快照缺字段、刷新后再次收到不完整快照、最终只读找回原存档。每档仅提交一次，恢复前后检查点逐字节不变。三浏览器导入冲突回归、六项讲解并发测试、前端类型检查及生产构建均通过。回执见 `.cache/qa/commercial-2026-12-10/archive-commit-final/result.json` 和 `.cache/qa/commercial-2026-12-10/fixed-import-rejection-archive-commit/result.json`。史料讲解使用隔离夹具，不连接真实模型或执行 AFSIM。

## 2026-12-10 连续翻页时的残缺回执与只读核对（F03、F07）

固定史料和公开文书讲解均在真实检查点写入后注入残缺的 HTTP 200 回执，随后两次核对也返回不完整快照。旧版把第一次残缺反馈当成成功，未提供核对入口。修复后画面停在最后确认的条目，暂停再次翻页。键盘可选择「核对保存位置」，读到有效快照后恢复实际位置并回到翻页按钮。

三种浏览器的六组用例均通过，每组只有一次推进请求，核对前后检查点逐字节一致，没有页面异常。使用 `python -m tools.qa.archive_open_snapshot --advance --frontend frontend/dist --out <新回执目录>` 复现。回执见 `.cache/qa/commercial-2026-12-10/archive-advance-final2/result.json`。讲解回执丢失、请求未送达后手动补翻和多窗口位置冲突也已复测。另使用讲解夹具从第 1 条读完第 12 条，末条丢回执后恢复完成状态，后端冷重启后仍停在第 12 条，未重新推进或写档。回执见 `.cache/qa/commercial-2026-12-10/documentary-terminal-verified-advance/result.json`。本轮未连接真实模型或执行 AFSIM。

同一构建在 Chromium、Firefox 和 Linux WebKit 各执行 66 次固定史料推进，均到达第 67 条并导出紧凑备份。冷重启后仍在第 67 条，零写请求、零页面异常，检查点未变。完整链路回执见 `.cache/qa/commercial-2026-12-10/fixed-reader-complete-after-advance/result.json`。

## 2026-12-10 史料讲解换档与重连时的迟到翻页回执（F02、F07、F10）

用真实隔离后端提交翻页，再延迟成功响应。档案同 ID 重新初始化后，旧版已打开的新档第 1 条会被迟到回执覆盖成旧档第 3 条。模拟桌面报告后端退出并重新连接后，旧版也会把已同步的第 3 条退回第 2 条。两个场景的磁盘记录均未回退，问题发生在浏览器。修复后，换档或断开连接时取消旧请求，应用响应前验证请求仍属于当前档案且不比当前进度旧。取消的是浏览器对旧响应的等待，不撤销后台已提交的翻页。

用 `python -m tools.qa.archive_open_snapshot --delayed --frontend frontend/dist --out <新回执目录>` 复现。三浏览器的六组用例均取消旧请求并保留正确进度，每组浏览器仅发一次翻页，恢复未改写磁盘且无页面异常。此专项的桌面状态通知由浏览器模拟，档案读写由真实后端完成，回执见 `.cache/qa/commercial-2026-12-10/archive-delayed-verified/result.json`。另有 Linux 源码 Electron 的问答及复盘冷恢复回归，实际强退码为 −9，新后端只读恢复两条回执且未改写检查点，回执见 `.cache/qa/commercial-2026-12-10/documentary-desktop-cold-after-advance-ownership/result.json`。

## 2026-12-10 Linux 桌面后端实际退出与重连快照校验（F04、F10）

在原桌面窗口中延迟一次已保存的翻页成功响应，向该窗口管理的测试后端发送 SIGKILL，确认旧进程退出并由窗口启动新 PID。新后端返回第 2 条，测试只在送到桌面界面的 HTTP 200 响应里删除必要字段。旧版采用残缺快照，出现渲染异常并隐藏了重试入口。修复版保留第 1 条旧画面并提供「重试读取存档」。迟到的旧响应被取消。只读重试恢复第 2 条，存档字节不变；手动再翻一次才保存第 3 条，无页面异常。

以 `python -m tools.qa.desktop_documentary_launch_reopen --backend-reconnect --frontend frontend/dist --out <新回执目录>` 复现。这里实际退出和重启的是隔离 Linux 源码桌面管理的后端，未重启桌面窗口。仅故障快照经过注入，检查点来自真实后端。这不是安装包或 DSH／AFSIM 运行验收。回执见 `.cache/qa/commercial-2026-12-10/desktop-reconnect-snapshot-final/result.json`。

## 2026-12-10 Linux 桌面长档案导出与完整恢复（F01、F04、F09）

67 条完整回归发现末条紧凑备份导出失败。实际 Electron 测试里，HTTP 200 后将响应流直接转成 Blob 会报下载中断；同一响应逐块读取完整得到 29,139,422 字节。修复后，桌面端直接读取响应流，再组装文件并沿用原有档案身份和完整性校验，网页端路径不变。原生保存测试另关闭调试工具对下载目的地的默认覆盖，验证真正的桌面保存流程。

Linux 源码桌面重新执行 66 次翻页，在第 34 条经历桌面强退并恢复，在第 60 条经历后端中断并恢复，到第 67 条完成且成功交接备份，正常关闭后冷重开仍为第 67 条。三个恢复点没有重复写入或页面异常。另用系统保存对话框验证取消、新建文件、拒绝覆盖、明确替换、重新导入和冷重开。备份字节与服务端摘要一致，重新导入仍在第 67 条。记录见 `.cache/qa/commercial-2026-12-10/desktop-long-reader-final2/isolated-desktop-b95a3jvi/browser.log` 和 `.cache/qa/commercial-2026-12-10/d-native-verified/isolated-desktop-wq9wquts/browser.log`。本轮没有验证展开 JSON 的桌面导出、安装包、多路径点或 DSH／AFSIM 推演。

## 2026-12-10 Linux 桌面展开 JSON 的大文件导出与中断恢复（F03、F09）

给第 67 条固定史料档案发起展开 JSON 导出。测试后端在真实响应传出 2 MiB 后分别等待键盘取消和模拟连接中断。取消将焦点还给阅读操作，断线明确报告未保存，均没有自动重发、残留文件或修改检查点。手动重试后，实际 Linux 系统保存对话框写入 343,444,918 字节，格式为展开 V1，整文件摘要与服务端一致。选择该大文件导入时，在任何上传前拒绝并提示使用紧凑档。桌面冷重开仍停在第 67 条，原检查点逐字节未变。

复现入口为 `python -m tools.qa.desktop_exit_lifecycle <新回执目录> --verify-native-expanded --native-export-source <隔离测试的末条检查点>`。回执见 `.cache/qa/commercial-2026-12-10/desktop-expanded-verified/result.json`。同一构建也复测了紧凑档的原生保存、拒绝覆盖、明确替换、重导和第 67 条冷恢复。此专项是 Linux 源码版的本机 QA，未执行安装包或 DSH／AFSIM 推演。

## 2026-12-10 只读预览的正文、出处与固定档案一致性（F07、F08）

旧版只校验预览回执的外层标识和条目编号。保留这些字段而串入另一条正文、改动出处页码或移除史料条目，均可能进入预览。修复后先校验预览结构，再将条目与已打开存档中的冻结记录逐项比较，包括日期、正文和出处。JSON 对象字段顺序变化不影响正常读取。错误响应会显示提示并保留上次有效的预览，正确重试后可返回已保存位置，键盘焦点回到原条目入口。

复现入口 `python -m tools.qa.archive_open_snapshot --preview --frontend frontend/dist --out <新回执目录>`。Chromium、Firefox 和 Linux WebKit 对固定史料与公开文书讲解均通过，拒绝三类错误响应，正确重试后可键盘返回。浏览器无写请求和页面异常，检查点逐字节不变。三个浏览器的日期检索、只读预览、断线焦点与后端冷重开回归也通过。回执见 `.cache/qa/commercial-2026-12-10/archive-preview-snapshot-final/result.json` 和 `.cache/qa/commercial-2026-12-10/fixed-reader-after-preview-binding/result.json`。该专项不调用真实模型或执行 AFSIM。

### 2026-12-10 补充出处搜索拒绝陈旧与错档结果（F07、F08）

基线复现补充出处读取失败后继续显示旧匹配，重复条目能被采用，以及另一档案同一封存版本的成功回执误关掉当前阅读页。新版每次重新读取只采用当次通过校验的索引，校验会话、档案登记、封存摘要、条目范围和重复条目。补充出处失败不阻断冻结史料本身的检索。与当前档案不符的成功回执只拒绝这次辅助结果，不宣布当前档案已替换。接口返回会话标识并禁止缓存，仍兼容能核对档案登记的旧索引回执。

使用 `python -m tools.qa.archive_open_snapshot --review-sources --frontend frontend/dist --out <回执目录>` 可复现。Chromium、Firefox 和 Linux WebKit 验证读取失败、重复条目、错档及错会话标识、部分可查和完整重试。预览后返回原保存条目，键盘焦点回到原入口，无额外写入，两个隔离档案的检查点逐字节不变。另做三浏览器预览回归、4 项后端定向回归、21 项界面契约、前端类型检查与生产构建。见 `.cache/qa/commercial-2026-12-10/review-source-search/summary.md`。

### 2026-12-10 名单出处复核区分错送响应和真正替换（F07、F08）

旧版在复核说明缺失时仍显示已复核条目，也会用另一份档案的成功回执关闭当前名单。现在先核对会话、档案登记、封存摘要、名单定义以及复核说明和状态。失败时保留冻结名单和原出处，可重新读取复核。只在同一会话的登记疑似变更时另读一次受登记标识保护的轻量位置接口，经后端确认后才关闭旧档。名单复核和补充出处索引都采用这一确认方式。

使用 `python -m tools.qa.archive_open_snapshot --parent-reviews --frontend frontend/dist --out <回执目录>` 复现。测试独立覆盖缺失说明、相互矛盾的复核状态、其他档案错送及旧格式复核，再在隔离后端真实重新登记同一文件以检验确认替换。回执和截图见 `.cache/qa/commercial-2026-12-10/roster-source-reads/summary.md`。

## 2026-12-10 问答和复盘回执的请求编号与内容核对（F03、F08）

真实后端成功保存后，在浏览器将 HTTP 200 响应中的正文与请求编号换成无关内容，保留外层档案标识和条目。旧版显示了错误内容并移除待核对标记。修复后同时校验存档、史料条目、本次请求编号和已保存输出；不匹配或快照不完整时先按原档案只读查找，不清理待核对标记。只读响应仍不完整时提示保存结果尚未确认，问答保留原问题，用户可以用同一请求重试。

Chromium、Firefox 和 Linux WebKit 的 12 组夹具用例通过。可读时只提交一次操作；只读核对失败后，手动重试复用原编号，检查点逐字节未变。正常复盘、旧复盘被后续复盘替代、刷新后恢复、超过最近 20 组的问答标记回归也通过。复现入口 `python -m tools.qa.archive_open_snapshot --annotations --frontend frontend/dist --out <新回执目录>`，故障复测见 `.cache/qa/commercial-2026-12-10/archive-annotation-snapshot-final/result.json`。

同一构建通过 CC Switch 中的本地 `qwen3.8-flash-next-iq3_s` 实际完成《终战诏书》的公开史料问答和复盘。两项各提交一次，桌面强退后从同一存档只读找回，两项回执均清理，冷重开无写请求、模型调用或页面异常。原文和磁盘检查点未改动。回执见 `.cache/qa/commercial-2026-12-10/qwen-annotation-snapshot-desktop/result.json`。未执行 AFSIM 或多路径点推演。

## 2026-12-10 问答和复盘重连后丢弃迟到回执（F02、F08、F10）

先让真实后端保存一次问答或复盘并延迟响应，另一个客户端在同档同条保存更新的结果，模拟桌面断线并重新连接。旧版先读回新结果，随后又被迟到的旧响应覆盖，磁盘未受影响。现断线、中途换档或关闭窗口时取消对旧请求和核对响应的等待。重连后的界面保留真实已保存的新结果，旧请求编号不会误清除。离线可继续编辑问题，但不能提交问答或复盘。

复现入口 `python -m tools.qa.archive_open_snapshot --annotation-reconnect --frontend frontend/dist --out <新回执目录>`。Chromium、Firefox 和 Linux WebKit 的 9 组用例通过。未到达后端的原问题仍可继续编辑或复用编号重试，最终只保存一组问答。桌面状态通知由浏览器模拟，两个客户端的提交均使用真实隔离档案后端。回执见 `.cache/qa/commercial-2026-12-10/archive-annotation-reconnect-verified/result.json`。Linux 源码 Electron 另做系统强退与冷恢复回归，两项回执均只读找回，检查点不变。回执见 `.cache/qa/commercial-2026-12-10/desktop-annotations-after-reconnect/result.json`。问答取消、草稿隔离和异常回执回归也通过。未执行 AFSIM 或多路径点推演。

## 2026-12-09 过期删除确认与启动恢复（F09、F10）

基线实测，删除弹窗打开后，若另一窗口删掉原档案并用同 ID 导入新档案，旧弹窗确认会返回 200 并删掉新档案。现在删除固定史料时，服务器在移除文件前核对弹窗所显示的来源版本与本机登记标识。不一致返回 409，检查点字节不变。旧确认按钮停用，焦点移到原因提示，只能关闭弹窗并核对刷新后的记录再确认。普通 API 旧调用仍兼容。另复现启动时普通代理 404 导致最近打开记录被清除；现在只有服务器确认原存档不存在的带标识 404 才清除。浏览器实测普通 404 后可按「重新连接」恢复原位置，没有后台写入。

13 项后端定向回归、两项新 Chromium 专项、10 项史料主流程、5 项启动回归，以及已打开档案被删除、并发翻页与删除、磁盘故障和删除回执丢失专项通过。前端类型检查与生产构建通过。回执见 `.cache/qa/commercial-2026-12-09/archive-delete-identity/`。本轮未调用模型或 AFSIM。

## 2026-12-09 导出时确认打开的是同一份固定史料（F09）

旧版在删除并用同 ID 重新导入后依然返回 200，旧窗口能下载替换后的档案，即使导出请求带的是原档案标识。现在紧凑和展开 JSON 在生成文件前都核对当前登记标识与来源摘要，档案替换返回 409 且不附下载文件。服务端确认档案已删除才返回带标识的 404。新版请求不使用缓存，旧版没有附带标识的 API 请求仍兼容。

Chromium 专项在轮询尚未看到替换时实点导出，并暂缓送达另一个已经返回 200 的请求，覆盖替换后发起和替换前已经发起两种情况。旧窗口不会下载文件，明确重新打开后只下载当前档案。两种格式、下载取消、60 秒无数据后重试均通过。第 67 条的 29,139,422 字节档案下载与源文件逐字节一致，重新导入和刷新后位置不变。12 项后端定向回归、前端类型检查与生产构建通过。复现脚本为 `tools/qa/archive_replaced_export_browser.js`，回执见 `.cache/qa/commercial-2026-12-09/archive-replaced-export/`。本轮未调用模型或 AFSIM。

### 另一档案的后台状态不能关闭当前阅读工作台

Chromium 基线收到另一份固定史料的真实状态响应后，会把当前档案误判为已替换并退出阅读，原存档实际没有变化。现在普通进度和删除核对响应都标明档案编号，前端先核对编号再采用状态。旧版响应没有编号且声称档案身份有变化时，只读获取当前档案快照核对，不根据单份状态响应退出。

Chromium、Firefox 和 Linux WebKit 均拒绝带错编号及无编号的错档状态，并在删除核对收到错档状态时保留当前选择。真实用同编号重新登记档案后，界面仍会退出原阅读并要求明确打开新登记。后端冷重启保持新登记与保存位置，未自动删除或重复提交。新增回归已经纳入固定史料基本验收，新一轮基本矩阵 12 组通过，未选用的 12 组单列为未运行。另通过实际暂停后端的末条恢复、2 项后端专项、21 项界面契约、类型检查与构建。回执见 `.cache/qa/commercial-2026-12-09/progress-session-binding/`。

## 2026-12-09 另一窗口删除已打开的固定史料（F09）

基线中，另一窗口删除固定史料以后，原窗口仍显示该档案，翻页按钮保持可用，并持续请求已经找不到的档案。修复后，只有后端核实档案不存在才退出失效的工作台。从已不存在的档案返回资料库时，停止旧轮询，键盘焦点落在原因提示上。未标识的 404 或磁盘上仍有原文件的情况不会被当作删除。

桌面和 390 像素 Chromium 双窗口复测通过。普通代理 404 未关闭原档案，确认删除后停止提交和轮询，另一窗口较新的存档选择保留并可在刷新后打开。如果被删除的是最后一个选择，持久化记录正确清除，即使向浏览器镜像放回旧 ID，刷新也不会再请求被删除的档案。10 组相邻浏览器主流程、11 项后端定向回归、前端类型检查和生产构建通过。回执见 `.cache/qa/commercial-2026-12-09/archive-stale-reader/`。本轮未调用模型或 AFSIM。

## 2026-12-09 固定史料删除与并发翻页（F09）

基线中模型操作锁占用会让固定史料删除误报 409，已删除档案的重试也会收到同样的 409。现在固定史料删除只占用目标档案的操作标记，核对已删除档案不占模型锁。若磁盘上还有原文件，仍明确保留而不报已删除。普通战局删除保留原模型锁与运行时清理规则。

浏览器实测在 A 档案写入前暂缓翻页。同一档案的删除被拒绝，B 档案能独立删除，A 仍正常推进到第 2 条。冷重启后只恢复 A，检查点逐字节不变。另一组浏览器实测注入磁盘访问故障，确认删除失败仍保留原存档，且成功删除但丢失回执时可重试核对。11 项定向回归通过。回执见 `.cache/qa/commercial-2026-12-09/archive-delete-concurrency/`。本轮未调用模型或 AFSIM。

## 2026-12-09 两窗口并行导入固定史料（F09）

故障基线中，两个窗口同时确认导入不同固定史料，其中一次返回 409。独立复现证明：全局操作锁被占用时，旧版文件预览返回 200，但确认导入被误报为模型正在工作。现在仅已完整校验的纯史料导入不占模型锁。提交时在存档锁内重新核对 ID、磁盘文件和导入回执，写盘成功后才登记。

两个 Chromium 标签页同时确认不同档案，均成功，各自恢复到第 1 条和第 2 条。第三个标签页预览同 ID 文件时，确认按钮不可用。测试后重新启动真实后端，两份检查点逐字节不变，阅读位置正确。定向回归还覆盖模型锁占用、相同回执并发仅一次写盘、同 ID 不覆盖、相同回执不能绑定不同文件、写入失败不登记及重试、冷启动找回已提交回执。普通战局导入的模型锁规则未更改。

12 项定向回归通过。回执见 `.cache/qa/commercial-2026-12-09/import-concurrency/`。本轮没有运行模型、AFSIM 或运动执行，也未重打包。

## 2026-12-09 Linux 候选包与用户安装（F13）

新增可复现的完整隔离构建入口。后端、候选安装包和 Electron 构建配置写入同一个临时测试根目录，不替换仓库已有的发布文件或冻结后端。冻结验收中，825 份参考数据、49 份教学 Markdown 和固定阅读模块均与当前源码一致。

实际用户级 AppImage 安装复现目录含空格时快捷方式被错误放到默认桌面。安装器现按 XDG 用户目录配置读取自定义桌面。使用带空格的配置目录、带中英文和空格的目标桌面复测，菜单和桌面快捷方式校验通过，默认桌面未被创建。实际启动已安装的 AppImage，第二次启动未替换后端，原窗口刷新后仍能打开原档案。沙箱未禁用。

AppImage、Debian 包和便携 `.tar.gz` 中的 945 个阅读资源文件与被测试的候选目录逐项一致。分别从用户级安装的 AppImage、Debian 解包目录和便携目录实际启动。固定史料读到第 2 条后强制退出，重开自动恢复第 2 条，没有再次提交请求。正常退出重开后，手动推进一次到第 3 条。Debian 解包版还模拟了只读安装目录，实际把配置保存到可写用户目录，重启后仍能读取。

21 项定向 Python 回归、前端类型检查和生产构建通过。运行与校验回执见 `.cache/qa/commercial-2026-12-09/linux-candidate/`。测试未调用模型或 AFSIM，未执行 Debian 系统级安装脚本，也未发布任何产物。

## 2026-12-09 独立浏览器异常退出与冷恢复（F12）

旧版强制终止 Chrome 浏览器进程后，后端原 PID 继续在线，固定史料仍保存于第 2 条，但浏览器重开停留在启动页。网页端现在按后端地址持久化最近打开的存档标识，存档内容仍由后端负责。用户进入工作台前等待标识写入完成，存储不可用时保留原浏览器恢复方式。Electron 继续使用独立的桌面恢复记录。

在独立 Chrome 和 Playwright 自带 Chromium 的临时浏览器配置中复测。浏览器退出码为 `-9`，后端 PID 未变，存档文件逐字节一致。两个浏览器都自动恢复到第 2 条，没有重新提交，手动翻页一次到第 3 条。自动化激活实际操作标签页后再点击，避免崩溃后浏览器恢复多个标签页时测到后台标签页。Electron 源码版退出与冷恢复也通过相邻回归。

浏览器默认存储和注入存储不可用两种情况下，各通过 10 组串行主流程回归。该轮另在两个窗口并行运行时观察到不同存档的导入提交发生一次 409，后续修复见 F09。前端类型检查和生产构建通过。回执见 `.cache/qa/commercial-2026-12-09/browser-exit/`。本轮未重打包、未做整机重启，未调用模型或 AFSIM。

## 2026-12-09 Linux 桌面退出与冷恢复（F12）

旧版强制退出桌面主进程后，同一后端 PID 仍监听端口并返回 HTTP 200。修复中还复现了另一个问题，存档及读取位置已经提交，但强制退出后 Chromium 的上次打开记录可能未落盘，启动页不会恢复该存档。现在只有桌面拥有的后端随桌面连接关闭而退出，单独启动的 API 不受影响。桌面在打开成功后原子保存最近会话标识，重开时按标识读取原存档，未找到时不猜测或替换成其他存档。

源码 Electron 和带本轮冻结后端的 Linux 解包目录分别执行“读到第 2 条 → 强制终止桌面 → 自动恢复第 2 条 → 正常关闭 → 重开 → 手动推进至第 3 条”。两次退出码分别为 `-9`、`0`。退出和重开之间存档字节不变，自动恢复没有提交请求，手动推进仅提交一次。观察到退出后约 0.5–0.7 秒后端和监听端口都关闭，重开均启动不同 PID 的后端。

两组真实桌面全链路、10 组 Chromium 相邻主流程、13 项 Python 回归、Electron 所有权与 IPC 边界检查、类型检查和生产构建通过。冻结资源与源数据一致。回执在 `.cache/qa/commercial-2026-12-09/desktop-exit/`。未重启整机，未测试安装器，也未启动模型或 AFSIM。

## 2026-12-09 Qwen 连接与密钥操作冲突（F10）

基线在已配置凭据时同时提交“填写新密钥”和“清除已有密钥”。旧 API 返回 200，但没有保存新值，旧密钥也被清除。现在填写新密钥会取消清除选项，草稿未保存前不能测试旧连接。直接提交两种互斥操作时 API 返回 422，保留正在使用的凭据和原加密配置文件。单独更换或单独清除仍可保存。

从 CC Switch 的 `Strata` 只读取局域网服务配置，没有修改原账户。Chromium 使用独立加密配置，在 45 秒改为 70 秒的过程中验证冲突拦截、保存失败保留草稿和重试。实际通过 DSH 连接 `qwen3.8-flash-next-iq3_s`，服务清单列出该模型。后端完全重启后再次连接通过，仍读取到 70 秒。两次分别约 2.45 和 3.29 秒，配置接口没有回显密钥，存档数量始终为 0。23 项定向回归、前端类型检查和生产构建通过。回执见 `.cache/qa/commercial-2026-12-09/model-update/`。本轮真实请求仅为通用连接检查，没有发送推演内容或测试 AFSIM。

## 2026-12-09 后端健康状态与源码核验独立（F10）

故障基线中，源码核验一旦遇到读取错误，`/api/health` 返回 500，资料目录实际仍返回 200。修改后健康接口维持 200，并通过 `revision_status` 区分版本一致、确已更新和暂无法核对。暂无法核对只提示版本状态，仍可打开固定史料。部署校验继续拒绝未核对版本，不会把未知结果当作一致。

在 390 和 1440 像素 Chromium 上用真实 HTTP 注入临时源码读取故障。新建固定史料、初始化并冷恢复成功，恢复未再次发起写请求。确认存在源码变更时显示重启提示，恢复核验并手动检查后清除提示。专项 4 组、相邻主流程 10 组浏览器用例均通过，无未捕获页面错误。8 项版本核验及健康用例、1 项真实后端重启测试、前端类型检查和生产构建通过。

同一环境用 FastAPI 测试客户端比较各 31 次稳定健康请求，累计源码内容读取由约 90.8 MB 降到 0，响应中位数从 16.4 毫秒降到 5.1 毫秒。修改时间过近的文件仍重新读取，不依赖快速等长写入时可能相同的文件元数据。回执和截图在 `.cache/qa/commercial-2026-12-09/build-health/`。本轮未调用模型、未运行 AFSIM，也未验收安装包。

## 2026-12-09 史料预览、迟到响应与返回保存位置

旧版在打开预览后由另一客户端保存进度时，返回仍显示旧条目。关闭查找后，迟到的响应也会重新打开预览。现在返回时会核对当前保存位置。位置未变只读游标，变化时才读取快照；核对失败会保留预览，可重试或明确返回本机当前显示的位置。关闭查找、收起抽屉、取消读取或另选条目，不会再应用被撤销请求的响应。

在 390 和 1440 像素 Chromium 中真实复现另一客户端保存到第 2 条并返回。还验证补充出处与预览各自约 8 秒超时，原条目仍可查，两个请求均可重试。兼容旧后端缺少游标接口时的一次快照读取。第 67 条大存档的位置核对响应为 149 字节，完整快照为 1,124,030 字节。窄屏实测返回第 67 条只读一次游标，未重新下载快照，也未发送写请求。

20 组浏览器用例、76 项定向单测、24 项界面契约、前端类型检查与生产构建通过。专用脚本为 `tools/qa/archive_preview_lifecycle_browser.js`，运行回执、旧版故障基线和截图在 `.cache/qa/commercial-2026-12-09/preview-lifecycle/`。本轮未调用模型或 AFSIM，未重新验收安装包。

### 2026-12-10 跨窗口同步不得用残缺快照关闭预览（F02、F07、F08）

两个独立窗口打开同一档案。第二个窗口保存下一条后，第一个窗口从预览返回，在游标接口返回正确位置的前提下收到了缺少冻结目录的 HTTP 200 快照。旧版接受该响应，关闭第 5 条预览，把页头切到新位置，同时使「查找史料条目」消失。检查点实际没有损坏，问题出在前端用不完整的响应替换了工作台。

新版同步完整快照时核对当前条目、出处和原冻结目录。测试分别移除整个目录、截短目录、换成错误条目的正文，三种情况下均保留第 5 条预览与原焦点，可直接按 Enter 重试。有效响应到达后才切到另一窗口已保存的位置。游标没变时仍只读取轻量位置接口，不下载完整快照。

Chromium、Firefox 和 Linux WebKit 共通过六组固定史料及公开文书讲解用例。第二个窗口正常保存一次后，核验窗口零写入、零页面异常，检查点逐字节不变。另通过六组正文及出处校验、复盘返回、双后端过期翻页恢复、21 项界面契约、11 项后端回归和前端类型检查与构建。复测入口为 `tools.qa.archive_open_snapshot --preview-position`，证据见 `.cache/qa/commercial-2026-12-10/archive-return-sync/summary.md`。未调用真实模型或推演引擎。

## 2026-12-09 固定史料操作、文书日期与多窗口存档列表

固定史料工作台左栏改为只读的档案资料，显示封存版本、保存位置和日期。阅读操作不再提供初始化、模型复盘、模型配置或重复的紧凑导出入口。旧版地图自检开关虽然能点，但在固定史料中没有渲染示例标记；本次移除了这个无效控件。顶部和抽屉共用翻页条件，检查点写入中、回执待核对、桌面连接离线或档案读完时同步停用。读完仍可以预览史料、核对来源和切换图层。

旧版在固定档案 `1.2.4` 的第 8 条把 `2015-03-05 · 未载钟点` 直接显示在顶栏。现在区分史料日期与文书条目日期，窄屏在档案资料中可查看完整内容。Chromium 实测先在第 1 条预览第 8 条，顶栏保持第 1 条的保存状态；真正打开已保存的第 8 条才显示文书日期。读取和预览不写入、不改变档案。

返回想定管理会刷新存档列表，并保留已经在读取的请求。停留在列表时也可用键盘手动刷新。用第二个 API 客户端真实新增、删除普通测试存档，当前窗口同步了变化，没有打开其他档案、改变当前存档指针或发送写请求。冷启动读回第 2 条、迟到列表不会恢复已删除记录、暂时失败与文件不存在区分等场景继续通过回归。

在使用项目锁定 DSH SDK/runtime `0.2.1rc5` 的隔离 Linux 环境中复测，26 组浏览器用例、75 项定向单测、24 项界面契约、类型检查和生产构建通过。桌面离线使用模拟状态事件连接真实读取 API，文书讲解使用受控故障夹具，未调用模型提供方或 AFSIM，未重新验收安装包。回执与截图见 `.cache/qa/commercial-2026-12-09/`。

## 2026-12-08 导出中断、换档与大文件往返

旧版 Chromium 实测两类错误。旧档案导出未返回时，新档案的导出按钮也被锁住；旧响应返回后仍会下载旧档案。HTTP 200 的 HTML 网关错误页也会被保存成 `.json`。导出现在只属于当时选中的存档，换档会结束旧下载，迟到的文件或错误不再影响当前档案。等待时可以取消。界面会检查 JSON 响应类型与便携存档格式标记，完整内容仍在导入时校验。

真实 API 在发送部分存档后人为暂停，浏览器约 60.2 秒退出等待，没有生成半截文件、没有写入存档，点击重试后下载成功。390 像素下用键盘取消并恢复焦点。1440 像素下验证换档、拦截 HTML／错误 JSON／截断文件，并成功重试紧凑和展开两种格式。

第 67 条的 29,139,422 字节紧凑档案显示了已接收数据，下载文件与原样本逐字节一致。重复导入被拒绝，移除独立 QA 副本后用下载文件重新导入，刷新后仍是第 67 条，版号和封存来源摘要一致。6 组专项及 10 组史料主流程、97 项定向回归、22 项界面契约、前端类型检查和生产构建通过。脚本与证据见 `tools/qa/archive_export_recovery_browser.js`、`tools/qa/archive_export_large_browser.js` 和 `.cache/qa/commercial-2026-12-08/export-recovery-*`。本轮未调用模型、AFSIM，也未重新验收安装包。

本次还发现固定史料的操作抽屉重复显示紧凑导出，并暴露初始化及模型复盘入口。实点复盘时后端拒绝请求，未启动模型、未改存档。该界面问题已在上方 2026-12-09 的验收中修复。旧版证据见 `.cache/qa/commercial-2026-12-08/fixed-reader-toolbar-before.json`。

## 2026-12-08 固定史料翻页回执丢失恢复

旧版实测后端已保存第 2 条并结束任务，浏览器因为没收到成功回执仍停在第 1 条。现在固定史料翻页等待回执有 8 秒期限。缺少回执时只查询保存位置和后台状态，不自动重发翻页；若后端仍在处理，继续保护当前任务。若暂时读不回存档，保留原画面并显示“核对保存位置”，该按钮只读取。

在 390 和 1440 像素 Chromium 中用真实隔离 API 验证四条路径。完全拦住成功回执后约 8.5 秒打开已保存的第 2 条，迟到回执和刷新均不改变位置。翻页请求未到达时仍停留在第 1 条，明确再次点击后才推进。真实检查点在途时保持推进限制。提交后收到代理 503 且暂时无法读回时，错误档案摘要不会覆盖界面；恢复后用键盘核对会读取第 2 条并把焦点还给“下一事件”。恢复阶段没有额外写请求。

4 组专项、3 组进度断线、1 组取消恢复、10 组史料主流程、75 项定向回归、22 项界面契约、前端类型检查及生产构建通过。复现见 `tools/qa/archive_advance_receipt_browser.js`，原始证据和截图见 `.cache/qa/commercial-2026-12-08/advance-receipt-*`。本轮未调用模型或 AFSIM，未重新验收安装包。

## 2026-12-08 后台进度掉线时继续阅读固定史料

旧版在恢复固定史料时，如果仅进度查询持续返回 503，即使真实后端没有后台任务，界面仍停在“操作中”，不能翻页。现在首次查询失败或超时后，固定史料恢复可读，窄屏顶部显示“进度暂不可用”，查询会自动重试；之前确实确认了任务的情况仍保留推进限制，掉线期间不能发送取消。

Chromium 390 像素实测一份存档在另一个窗口已推进，本窗口仍用旧位置提交时由真实 API 拒绝，只同步到第 2 条，用户再次点击才推进至第 3 条。针对完全无响应的进度请求，约 5.5 秒后退出首次确认等待，没有自动写入。1440 像素实测进度断线时保留真实在途任务，恢复后收到原提交，只推进一次。

3 组掉线专项、1 组后台取消恢复、10 组史料主流程、75 项定向回归、22 项界面契约、前端类型检查与生产构建通过。脚本见 `tools/qa/archive_progress_recovery_browser.js`，运行记录和窄屏截图见 `.cache/qa/commercial-2026-12-08/progress-recovery-*`。本轮未调用模型或 AFSIM，未重新验收安装包。

另一次故障注入发现翻页成功回执丢失也能卡住界面。与进度查询断线不同，该问题已在上方“固定史料翻页回执丢失恢复”一节修复并复测。

## 2026-12-08 冷启动恢复与迟到的存档列表

旧版要等战役目录和存档列表返回后才请求上次打开的存档。用 Chromium 拦住列表请求时，实测未发出存档读取请求，界面也未恢复。现在恢复与目录、列表分别读取。目录和列表有各自的加载、失败和重试状态，失败时不会误报为空。

Chromium 在 390 像素下同时拦住目录与列表，仍从真实检查点打开第 2 条，未发出写请求。在 1440 像素下复测手动选择优先，迟到的原存档响应不会抢回工作台，迟到的旧列表不会复活确认删除的记录。后端完全冷启动后，磁盘上仍在但未载入的坏存档返回 409，界面保留存档 ID 并列出未恢复文件。确认不存在的存档返回 404，界面清理 ID；坏文件逐字节未改。

5 组专项浏览器用例、10 组固定史料主流程、96 项后端回归、22 项界面契约、前端类型检查和生产构建通过。主流程复测含目录搜索、打开固定版、翻页、地图、刷新、导出、导入、删除和断线重试，无未捕获页面异常。脚本见 `tools/qa/startup_read_browser.js`，证据见 `.cache/qa/commercial-2026-12-08/startup-read-*`。本轮未调用模型、未运行 AFSIM，未重新验收安装包。

## 2026-12-08 DSH 文书讲解与中断恢复

旧版能拦截预算耗尽的半截正文，但讲解失败后的进度接口没有失败回执，刷新后无法确认原因。现在失败和取消均保留可恢复的状态记录，不推进史料条目。确认取消与原子写盘按同一提交边界判定，取消落在提交前就保留上一条及原讲解。

已保存条目的模型讲解在史料和战报面板单列，标明由 DSH 生成。展示前核对条目和封存档案摘要；预览其他条目时不沿用当前讲解。旧版合并战报仍可读取。

- 从 CC Switch 的 `Strata` 配置使用本机 Qwen，以真实 DSH 讲解固定版 `1.4.0` 的《终战诏书》广播条目。源正文逐字一致。切换到另一条只读预览不会带入讲解。完全重启 API 并停用模型后，390 像素 Chromium 仍可从存档打开第 3 条及讲解，检查点逐字节一致。
- 独立浏览器测试注入模型预算耗尽，刷新后显示已拒收的结果，存档保持第 1 条，没有半截正文。明确重试后只推进到第 2 条。

76 项定向回归、21 项界面契约、前端类型检查和生产构建通过。脚本见 `tools/qa/document_commentary_browser.js`，证据见 `.cache/qa/commercial-2026-12-08/doc-commentary-*`。真实模型验证仅覆盖这条公开文书讲解，不代表一般讲解的事实准确率。未执行 AFSIM，未更新安装包。

### 2026-12-09 CC Switch 本地 Qwen 浏览器复测

只读使用 `Strata` 本地配置，服务模型列表确认 `qwen3.8-flash-next-iq3_s` 可见。隔离的 Chromium 通过真实 DSH 完成固定版 `1.4.0` 第 3 条《终战诏书》的公开文书讲解。浏览器仅提交一次，封存原文逐字一致，生成讲解分栏显示且不串到另一条预览，刷新后仍可读。

完全重启后端并禁用模型后，390 像素窗口仍恢复第 3 条与已保存讲解，未请求推进且检查点逐字节不变。独立故障夹具模拟生成截断，确认刷新可见失败、保留上一条、未保存残稿，明确重试后才推进。三组均无未捕获页面异常。汇总在 `.cache/qa/commercial-2026-12-09/qwen-documentary-retest/result.json`。本复测只适用于这条公开文书讲解，不计入多路径点、军事动作或 AFSIM 验收。

#### 真实正文流中断与手动重试

使用同一 CC Switch 本地模型和真实 DSH 讲解第 3 条《终战诏书》。测试中继允许只读史料查询，在转发第一段非空讲解正文后、收到结束标志前断开连接，并保持中断故障直至用户重试。

- 中断后返回 HTTP 502。刷新仍停在第 2 条并显示失败提示，已保存的史料、讲解和历史记录未改动。
- 解除故障后，用户点击一次推进。模型返回完整结束标志，接口返回 HTTP 200，只前进至第 3 条。封存原文逐字一致，讲解独立保存，刷新后仍可读。
- 两次浏览器操作无未捕获页面异常。逐流证据见 `.cache/qa/commercial-2026-12-09/qwen-sse-interruption/result.json`。

同步校正四项过期回归断言。固定阅读写盘故障从实际持久化入口注入，仍检查旧存档逐字节不变、失败记录不留轨迹文件、重试后只提交一次。出处查询核对只读和档案身份，轨迹检查共享封存数据时各帧状态仍独立。缺少封存登记时必须拒绝读取，不用可编辑资料库重建旧版。

#### 讲解生成中后端退出、冷恢复及丢失回执

- 真实 DSH 使用 CC Switch 的本地 Qwen 讲解第 3 条公开史料。收到正文后、完成前对隔离后端施加 SIGKILL，退出码为 -9。禁用模型冷启动后仍停在第 2 条，既有讲解可读，无活动任务、自动写请求或第 3 条半成品轨迹，检查点逐字节不变。恢复模型后手动重试一次，只推进至第 3 条，原文不变。证据见 `.cache/qa/commercial-2026-12-09/qwen-commentary-crash/result.json`。
- 另用真实后端和讲解夹具复现回执丢失。旧版服务端已提交第 3 条，页面仍显示第 2 条，第二次点击返回 409。修复后只读核对并恢复已保存讲解，不刷新、不再提交。请求未送达时保持第 2 条，只有明确重试才推进。另一个窗口已推进而本窗口收到 409 时，仅同步最新讲解。
- 用已构建的前端执行 `python -m tools.qa.document_commentary_receipt --out .cache/qa/document-commentary-receipt` 可复测回执分支，不需要模型账号。该专项不涉及 AFSIM 或运动执行。

#### 公开史料讲解备份与恢复

使用本地 Qwen 已保存的第 3 条《终战诏书》讲解，在 Chromium 分别下载紧凑与展开 JSON，导入两个隔离实例。实例均禁用模型。两种格式都保留阅读位置、封存原文、讲解和历史记录，刷新后仍可查看。同 ID 的文件不能覆盖原档，原检查点逐字节不变。

旧版允许导入讲解绑定到另一条目的文件，导入报告成功，但打开时讲解被隐藏。现在预览和确认均返回 HTTP 422，并说明讲解与封存条目不一致。实测改写原文、错绑讲解后都不能确认导入，替换为原始备份即可恢复。旧版没有独立讲解字段的备份仍可预览，原合并战报保留。回归见 `verify_history_commentary.py`，浏览器证据见 `.cache/qa/commercial-2026-12-09/qwen-commentary-transfer/result.json`。

2026-12-10 使用真实 Qwen 已保存问答和复盘的第 3 条《终战诏书》档案，覆盖 Chromium、Firefox 和 Linux WebKit 的两种备份格式，共六次往返。各实例禁用模型。保留封存原文、条目、讲解、问答、复盘及其出处。刷新后两项均能打开第 3 条只读预览，重启导入后端再次读取仍一致。读回与出处预览不改检查点，原始档案逐字节不变。

旧版预览接受答复注明的档案条目与提问记录相矛盾的文件。现在导入预览和确认都会返回 HTTP 422，校验资料摘要、条目范围以及已登记的提问条目。已被旧版接受的档案仍可读取问答正文，页面和重新导出的备份只省去矛盾链接，不修改原存档。无出处字段的旧问答不补造出处。Firefox、Chromium 和 Linux WebKit 都验证错绑文件无法确认，换回原始备份后能导入。复现命令为 `python -m tools.qa.documentary_backup_transfer --frontend <构建目录> --archive <含问答和复盘的第3条公开文书检查点> --out <新回执目录>`，回执见 `.cache/qa/commercial-2026-12-10/documentary-full-backup-final/result.json`。本次使用已保存输出，未调用模型或 AFSIM。

#### 讲解档案已保存但导入回执丢失

2026-12-10 使用真实 Qwen 已保存结果的《终战诏书》紧凑备份模拟导入成功、浏览器丢失回执。旧版同一标签刷新或 Linux 源码桌面整进程强退后，仍显示原先打开的另一档案，但失去本次导入的核对入口。再次选原备份只得到同 ID 冲突。现在已封存的讲解档案也能保留待核对编号，旧的三字段纯史料回执仍可识别。恢复时按原请求只读查找，并核对档案类型、资料摘要与本机登记，不会自动切换当前档案或上传文件。

Chromium、Firefox、Linux WebKit 同标签刷新及 Linux Electron 强退冷重开均通过。用户明确点击核对后打开原存档第 3 条，保留讲解内容，零预览或提交写请求，检查点逐字节不变，确认后清除标记。桌面标记权限为 0600。另复测纯史料导入拒绝、纯史料已保存但回执丢失和 4 项双后端讲解用例。浏览器入口 `python -m tools.qa.documentary_import_receipt --frontend <构建目录> --archive <紧凑备份> --out <回执目录>`，桌面可用 `python -m tools.qa.desktop_documentary_launch_reopen --frontend <构建目录> --import-archive <紧凑备份> --out <回执目录>`。基线及结果在 `.cache/qa/commercial-2026-12-10/documentary-import-{web,desktop}-{baseline,final}/`。未启动模型或 AFSIM。

#### 双后端并发保存同一份公开史料讲解

旧版中，两个 Linux 后端共享存档目录。A 保存到第 3 条后，停在第 1 条的 B 仍能提交成功，检查点回退到第 2 条，原轨迹文件也被替换。现在讲解会话写入前核对磁盘版本，旧请求返回 409；Chromium 不刷新也能从 B 读取第 3 条及其已保存讲解，没有再次提交，检查点和轨迹逐字节不变。

同一条目的两个并发请求只提交一次。另起一个保持旧视图的进程，显式保存和正常退出均未改动新检查点；删除后旧进程也不会重建档案。可用 `python verify_documentary_concurrency.py` 重跑真实多进程回归。使用公开史料讲解夹具，未启动模型或 AFSIM。逐项证据见 `.cache/qa/commercial-2026-12-09/documentary-concurrent-save/`。

#### 生成讲解期间导入另一份封存讲解备份

2026-12-10 在两个独立的 Chromium 窗口中，让甲档保留一个正在处理的史料问答，再从乙窗确认已通过预览的另一份封存讲解备份。旧版返回 HTTP 409「模型正在工作」。修复后乙窗返回 HTTP 200，打开原备份的第 2 条及已保存讲解。同请求再次提交也只返回原回执，甲档问答仍保持运行，随后可独立取消，原文、讲解和已保存问答不变。开放类型的导入仍保留原处理限制。

双后端另验证，若另一进程已替换同 ID 档案，旧进程在问答运行中不能拿缓存确认旧回执。核验暂缓时不写存档，问答结束后旧回执返回冲突，新登记逐字节不变。5 项文书双后端回归、5 项导入兼容回归及 Linux 桌面导入后强退恢复通过。双窗口对照、修复与桌面回执分别在 `.cache/qa/commercial-2026-12-10/documentary-parallel-import-baseline3/`、`.cache/qa/commercial-2026-12-10/documentary-parallel-import-final/` 和 `.cache/qa/commercial-2026-12-10/documentary-desktop-after-parallel/`。复现入口 `python -m tools.qa.documentary_question_retry --parallel-import --frontend <构建目录> --out <回执目录>`。问答等待使用夹具，未调用真实模型或 AFSIM。

#### 问答运行时读取另一后端替换的讲解档案

2026-12-10 双后端复现同 ID 替换。在读者后端保持另一份文书的问答运行时，写入后端将目标档案更新到第 3 条、删除旧登记并重新导入。旧版打开、史料预览和导出均误用缓存中的旧登记，导入回执因全局模型占用无法确认。修复后，目标档案未变化时仍可读取已提交页面。发现磁盘版本变化时，只核对目标档案自己的写入锁；锁占用期间返回「正在写入」而不读旧数据。释放后不用等待无关问答，旧登记的打开、预览、导出和导入回执均返回冲突，新登记可正常打开、预览和导出。已保存列表同步显示第 3 条，检查点逐字节不变。

5 项双后端讲解回归、4 项相邻固定史料回归通过。另复验 Chromium 双窗并行导入，以及 Chromium、Firefox、Linux WebKit 刷新后的讲解导入回执。复现入口 `python verify_documentary_concurrency.py`，对照和修复日志为 `.cache/qa/commercial-2026-12-10/documentary-concurrent-read-{baseline,final}.log`，三浏览器回执见 `.cache/qa/commercial-2026-12-10/documentary-import-after-read/`。未调用真实模型或 AFSIM。

#### 问答运行时删除另一份封存讲解档案

2026-12-10 双后端复现，甲档问答运行时，删除不相关的乙档会因模型占用被旧版拒绝。修复后，Linux 上已封存的讲解档案删除按目标档案独立处理，不调用模型。甲档仍持有自己的写锁，任一后端都不能同时删除它。乙档用同 ID 重导后，原登记也不能再删除替换档案。问答可独立取消，原文、讲解和已保存问答不变。

390 像素 Chromium 双窗口验证，甲档问答期间乙档只发出一次删除。后端删除成功而浏览器丢失回执后，用户只读核对即可确认原档已删除，不重发删除。另注入删除尚未完成及文件系统失败，核对先显示正在处理，失败后原档逐字节保留，可明确重试。6 项双后端讲解、5 项固定史料删除和 1 项讲解删除失败回归通过。复现浏览器入口 `python -m tools.qa.documentary_question_retry --parallel-delete --frontend <构建目录> --out <回执目录>`。对照和结果见 `.cache/qa/commercial-2026-12-10/documentary-parallel-delete-{baseline,final}.log` 和 `.cache/qa/commercial-2026-12-10/documentary-parallel-delete-browser/result.json`。使用问答夹具，未调用真实模型或 AFSIM。

#### 已打开窗口发现另一后端新建或导入的讲解

旧版中，另一后端新保存的讲解会话无法出现在先打开的「已保存战局」列表，直接读取也返回 409。修复后，只有已初始化且通过存档校验的公开史料讲解可被发现。未初始化的登记不会提前出现，普通可编辑会话不会因此自动跨进程载入。

Chromium 实测在旧窗口刷新列表，能看到另一后端新建和导入的讲解及封存版本。继续保存后，列表正确显示第 3 条，打开即可阅读原文及讲解。旧窗口只读，无写请求或模型启动。API 回归另覆盖直接打开、导入回执的只读核对，以及删除后不再列出。证据见 `.cache/qa/commercial-2026-12-09/documentary-discovery/browser-result.json`。

#### 讲解完整阅读、末条回执与键盘焦点

Chromium 从启动页选择封存版 `1.4.0`，用讲解夹具初始化首条，再连续推进到第 12 条。逐条核对封存正文和已保存讲解。末条写入后人为丢弃网络回执，页面只读确认并显示「史料讲解已读完」；没有重复提交，额外推进请求返回 409，不产生第 13 条。完全重启后端后，同地址自动打开完成状态，没有写请求，检查点逐字节不变。

旧版用 Enter 推进后焦点落到网页正文。现在中途回到推进按钮，完成后转到工作台工具入口。等待期间主动转移焦点不会被抢回。已构建前端可运行 `python -m tools.qa.documentary_terminal --out .cache/qa/documentary-terminal` 重跑整个浏览器流程。

另用 CC Switch 的本地 Qwen 和真实 DSH 讲解第 12 条《汕头受降仪式》，只提交一次，模型完整结束，封存原文不变，按钮停用。该实测只覆盖末条真实生成，前 11 条完整链路用讲解夹具验证。证据见 `.cache/qa/commercial-2026-12-09/documentary-terminal/` 和 `.cache/qa/commercial-2026-12-09/documentary-terminal-live/result.json`。

#### 讲解存档同 ID 重导后的操作隔离

旧版在删除讲解存档、再用同一备份重导后，原窗口仍可导出替换后的文件，甚至删除它。现在新建和导入分别生成本机登记标识。即使会话 ID、封存摘要和当前条目完全相同，新版界面的旧删除、导出、预览和推进也只能针对原登记。登记标识不会随备份迁移，旧存档首次读取无需重写文件。

Chromium 在请求发出时完成替换，旧导出与删除均返回 409，未下载文件，替换档案及讲解仍可读取。双后端回归还验证旧打开、预览与推进被拒绝，替换检查点逐字节不变。证据见 `.cache/qa/commercial-2026-12-09/documentary-replacement/`，回归入口为 `python verify_documentary_concurrency.py`。

#### 史料问答的档案与条目绑定

旧版在同 ID 重导后仍接受原窗口发送的史料问题，替换档案因此新增一条问题和一条回答。现在新版界面的问答和复盘在启动模型前核对档案登记和当前条目，错误登记或旧条目返回 409。Chromium 实测旧问题没有落盘；另让旧答复在打开替换档案后才到达，页面没有采用该答复，也没有覆盖新草稿。明确打开替换档案后可正常提问。

使用 CC Switch 的本地 Qwen 和真实 DSH 询问第 3 条《终战诏书》的广播日期与出处，确认日期与固定条目一致，来源帧和已保存讲解未改动，问答刷新后仍可读。本次真实回答没有生成结构化来源跳转，不计为引用跳转验收。浏览器证据见 `.cache/qa/commercial-2026-12-09/documentary-question-binding/browser-result.json` 和 `.cache/qa/commercial-2026-12-09/documentary-question-live/result.json`。

#### 史料问答与复盘写盘失败

旧版在无法替换检查点时仍返回 HTTP 200，页面读到了只存在内存中的新答案和复盘，文件却没有更新。现在先提交检查点，再发布结果；保存失败返回 HTTP 502，保留原有问答、复盘和核对过的史料。未发布的复盘文件不作为正式记录，提交前取消同样不新增问答。

Chromium 实测在替换检查点时注入写入错误。问答原问题回到输入框，未显示半保存答案；复盘没有误显示成功。解除故障后，分别手动重试才保存一次，刷新仍能读取两项结果。两项回归覆盖实际写入失败和发布前取消，见 `verify_history_commentary.py`。证据见 `.cache/qa/commercial-2026-12-09/documentary-annotation-durability/browser-result.json`。

修复后用本地 Qwen 再次实测《终战诏书》广播日期问答。正常写盘和刷新恢复通过，原文与既有讲解不变。本次回答带有结构化出处记录，未单独测试点击跳转。证据见 `.cache/qa/commercial-2026-12-09/documentary-annotation-live/result.json`。

#### 史料复盘丢回执后的核对与重试

基线在复盘已保存后重复提交同一请求，会再次运行模型并覆盖先前的复盘。修复后，史料复盘在保存结果时一并存入请求标识和条目。回执丢失先只读核对，不自动重发。核对暂不可用时，手动重试沿用原标识；若原复盘已被更新的结果替换，则确认原请求曾保存，并保留当前复盘。主动发起新复盘仍可生成新结果，旧请求标识不能改绑其他条目。

真实 DSH 和 CC Switch 的本地 Qwen 对《终战诏书》所在档案保存一次复盘，冷重开后以相同标识重试返回原结果，对照未新增模型请求，检查点逐字节不变。390 像素 Chromium 另验证自动只读找回、核对不可用后的手动重试，以及另一客户端已经更新复盘后的旧回执。单测核对请求与原条目绑定及拒绝非法回执。190 项讲解回归、前端类型检查及生产构建通过。复测入口 `python -m tools.qa.documentary_question_retry --review-receipt --frontend <构建目录> --out <新回执目录>`，证据见 `.cache/qa/commercial-2026-12-10/documentary-review-receipt/`。未执行 AFSIM 或多路径点推演。

2026-12-10 补测同一标签刷新。旧版复盘已保存，但浏览器丢失提交回执且首次只读核对失败。刷新后虽能读到原复盘，再点击却用新编号生成第二份结果。现在待核对编号随同一标签保留，按后端、档案登记和史料条目隔离，不在浏览器中额外保存复盘正文。390 像素 Chromium 复测刷新本身不发起复盘，首次点击只读找回原结果，不改变运行编号或产物。确认后再次刷新，主动点击可正常新建复盘。另复测自动找回、原编号手动重试、较新复盘已经覆盖以及出处只读预览。191 项讲解回归、类型检查和生产构建通过。对照见 `.cache/qa/commercial-2026-12-10/documentary-review-reload-baseline2/result.json`，修复回执见 `.cache/qa/commercial-2026-12-10/documentary-review-reload-final/result.json`。本次使用公开文书夹具，未验收关闭标签或桌面应用后恢复这项回执。

#### 史料复盘的出处与当前阅读位置

旧版史料复盘会附上通用推演账本摘要，翻页后也未标明复盘究竟依据哪一条文书。严格讲解档案现在只保存文献解读正文和绑定的出处，不追加推演账本。复盘面板标明所依据的条目；阅读位置不同时并列显示两者。打开原史料只进入只读预览，不改保存位置。没有绑定的旧复盘仍可读，不补造出处；导入时发现已有绑定与档案摘要不一致则拒绝。

390 像素 Chromium 已验证第 2 条的复盘留在第 3 条阅读位置时仍能打开第 2 条原史料，除了用户明确推进外没有写入请求。另用真实 DSH 和 CC Switch 的本地 Qwen 验证《终战诏书》条目的文献复核，记录带正确出处绑定且不附加账本，冷重开查回同一结果且未重新调用模型。191 项讲解回归、旧备份兼容专项、前端类型检查和生产构建通过。执行 `python -m tools.qa.documentary_question_retry --review-source --frontend <构建目录> --out <新回执目录>` 可复测，回执见 `.cache/qa/commercial-2026-12-10/documentary-review-source/`。

补测了复盘到出处的返回路径。旧版在第 3 条阅读位置打开第 2 条的复盘出处后，只提供「返回已保存位置」。新版保留原选项，另加「返回本次复盘」，返回后焦点回到原出处按钮。读取延迟时，已经聚焦的返回按钮不会被新内容替换。明确取消或读取失败后，无需重新找按钮，按 Enter 即可回到原复盘。

Chromium、Firefox 和 Linux WebKit 在 390、1440 像素宽度通过，原问答返回路径也未受影响。所有出处往返中没有写请求或页面异常，阅读位置仍是第 3 条，复盘记录不变。21 项界面契约、11 项后端定向回归、类型检查和生产构建通过。报告见 `.cache/qa/commercial-2026-12-10/review-source-return/summary.md`。只使用公开史料夹具，未调用真实模型或推演引擎。

### 2026-12-10 本地 Qwen 复盘口径与真实冷重开（F03、F04、F08、F10、F12）

从 CC Switch 只读取得 `Strata` 的本地服务配置，核对模型列表中的 `qwen3.8-flash-next-iq3_s`，在当前 Linux 源码桌面测试《终战诏书》第 3 条。基线运行的问答及复盘均能在强退后找回出处，但复盘一面引用 8 月 14 日颁布、录音的记载，另一面把 8 月 12 至 14 日整段概括为未知。问题出在把相邻条目之间没有单独登记与史料没有记载混在一起。

修订只读史料解读规则后，用同一档案和同一模型重跑。复盘区分没有单独条目、8 月 14 日确有颁布及录音记载、8 月 15 日正午广播，以及不由该文书证明的各地进度。两次有效输出各保存一次。提交回执丢失后实际以 `-9` 结束桌面进程，冷重开从原档找回问答和复盘。两者都能按键打开第 3 条原文并回到出处按钮，保持原阅读位置和检查点；冷重开零写入、零模型调用、零页面异常。10 项定向回归、6 项离线退化检查通过。复现给 `tools.qa.live_documentary_desktop_reopen` 加 `--evidence-navigation`，证据见 `.cache/qa/commercial-2026-12-10/qwen-reader-evidence-current/summary.md`。只验证这份已封存的公开文书，未调用推演引擎或更新正式安装。

#### 史料问答丢回执后的核对与重试

旧版正常保存一组问答后丢失回执，用户手动再次发送会得到两组相同问答。现在，问答记录携带请求标识。未收到回执时先只读查找原问题和配对回答，不自动发送。无法核对时保留问题，手动重试沿用标识；仍在存档问答记录中的同一请求直接返回现有内容。新发起的相同文字使用新标识，仍可作为另一次提问。

Chromium 分别验证了「已保存但回执丢失」「已保存但核对暂不可用」「原请求未送达」。后两种手动重试均沿用原标识，已经保存时没有再次运行模型。后端回归还检查重新从磁盘载入后的重试、同标识改变文本和跨条目误用标识。浏览器证据见 `.cache/qa/commercial-2026-12-09/documentary-question-receipt/browser-result.json`。

通过 CC Switch 的本地 Qwen 和真实 DSH 提问第 3 条《终战诏书》的出处及广播日期。服务器正常提交后，浏览器层拦截回执，随后只读恢复同一组问答。全程只有一次提交，原文与讲解不变，刷新后仍可读取。证据见 `.cache/qa/commercial-2026-12-09/documentary-question-receipt-live/result.json`。

另在正式检查点已替换并同步、HTTP 回执和角色确认尚未返回时，强制结束真实 DSH 与本地 Qwen 流程的隔离后端，退出码为 −9。基线浏览器将后台已保存的答复标成「未完成」。修复后 390 像素 Chromium 保留原问题并提示「保存结果尚未确认」，1440 像素状态栏也显示「结果未确认」。冷启动后可先只读查到原问答。同一窗口主动重试沿用原请求标识，没有额外 Qwen 请求，档案逐字节不变，刷新仍只有一组问答。另注入明确的档案写入失败，仍显示失败而非未确认，也不丢失草稿。前端类型检查、生产构建、时钟契约及三项后端专项通过。浏览器测试见 `tools/qa/documentary_question_postcommit_browser.js`，基线、修复回执和截图见 `.cache/qa/commercial-2026-12-09/documentary-answer-postcommit-crash/`。未重新打包或验收 AFSIM。

#### 两条问答先后丢失回执

同一窗口在同一史料条目中发送两条不同的问题。两条均保存成功，浏览器分别丢失回执且首次只读核对各返回 HTTP 503。基线只记住最后一个待核对请求，依次重试两个问题时改用了新标识，档案从两组问答变成四组。修复后，待核对标识按会话、档案登记、资料版本、条目和问题文字独立保留，确认一条不清除另一条。390 像素 Chromium 验证两个重试都复用各自的标识、没有新的运行记录，档案仍为两组。确认后主动再次提出相同问题仍使用新标识，作为新的问答。该恢复范围是同一窗口保留的待核对请求，不承诺跨关闭窗口恢复。

使用真实 DSH 和 CC Switch 的本地 Qwen，在《终战诏书》档案重复同一浏览器故障流程。五次浏览器提交中，只有首次两问和确认后主动发起的新问生成了回答；两次重试没有运行模型，也没有增加问答。命令 `python -m tools.qa.documentary_question_retry --frontend <构建目录> --out <新回执目录>` 可用夹具复测。前端类型检查、生产构建和后端问答去重专项通过。基线、修复及真实模型回执见 `.cache/qa/commercial-2026-12-10/documentary-multiple-receipts/`。

2026-12-10 补测同一标签刷新时的两条独立待核对问答。旧版刷新后丢失两个编号，重试将两组问答变成四组。修复后，在支持 Web Crypto 的浏览器环境中，待核对编号按后端、档案登记、资料版本、条目和问题摘要分别保留，浏览器存储不额外保存问题或答案正文。390 像素 Chromium 实测刷新不发起提交，对已保存的两条分别重试均只读找回，对未送达的一条显式重试则沿用原编号并首次提交成功。确认后清除编号，主动再问相同问题仍能生成新回答。另复测同窗口不刷新、较早问答已移出对话、问答取消、草稿隔离和复盘回执。运行 `python -m tools.qa.documentary_question_retry --reload-questions --frontend <构建目录> --out <新回执目录>` 可复现。对照见 `.cache/qa/commercial-2026-12-10/documentary-question-reload-baseline/result.json`，修复回执见 `.cache/qa/commercial-2026-12-10/documentary-question-reload-contract-final/result.json`。本次使用公开文书夹具，恢复范围不含关闭标签或桌面应用。

#### 讲解档案首次打开与丢回执

基线浏览器在第一条讲解已提交后丢掉回执，再点「进入回溯分析」产生第二份档案。修复后，启用 DSH 讲解的新档案由一次带请求标识的提交同时生成首条讲解和登记档案。生成尚未完成时状态为待保存，没有档案文件；明确失败也不写空档案。核对回执不启动模型，找回已保存的原档案。同一请求不能改绑另一份配置，原档案被重新初始化后旧打开回执不会返回新一轮内容。已存在的两段式 API 保持兼容，启动页不再用它打开此类新讲解档案。

390 像素 Chromium 注入首条提交后的回执丢失，旧版留下两份档案，修复后刷新同一标签再核对只保留原档案，只有一次创建请求。另用讲解夹具从第 1 条读到第 12 条，末条回执丢失可找回完成状态，冷重开检查点逐字节不变。首条回执已确认时可以立即推进，不进入额外的后台任务确认等待。首次生成失败、待保存、冷重开、配置冲突和固定史料创建回归均通过。复现入口为 `python -m tools.qa.documentary_question_retry --launch --frontend <构建目录> --out <新回执目录>`。证据见 `.cache/qa/commercial-2026-12-10/documentary-first-launch/`。首条讲解的「停止等待」不取消后台生成。本轮未验收桌面进程强退后的讲解打开回执，也未执行 AFSIM。

#### 桌面进程强退后的首条讲解回执

实测在首条讲解已写入、回执还未送到窗口时，用 SIGKILL 终止隔离 Linux Electron 主进程。旧版冷重开会打开原先选中的另一份档案，待核对入口消失。修复后桌面主进程按本机端口将讲解打开标记存入用户目录，文件权限为 0600。只接受当前可信窗口经窄 IPC 传入的校验字段，固定史料标记独立，过期请求不能清除当前标记。

重开由新后端读取原档案，先显示待核对提示，旧选择保留到用户确认。显式核对只发起读取，不重新建档或生成，检查点逐字节不变，确认后清除标记。实际 Electron 对照、7 项桌面专项（含主进程与预加载参数校验）、前端类型检查和构建通过。复现入口 `python -m tools.qa.desktop_documentary_launch_reopen --frontend <构建目录> --out <新回执目录>`，证据见 `.cache/qa/commercial-2026-12-10/documentary-desktop-receipt/`。源代码模式使用讲解夹具，未重新打包，未验收整机断电或 AFSIM。

#### 桌面进程强退后的史料问答与复盘回执

2026-12-10 在真实 Linux Electron 源码桌面上注入两种情况。问答已保存但浏览器未收到回执且只读核对失败，复盘已保存但成功响应尚未送达。对隔离桌面主进程施加 SIGKILL，退出码为 -9，冷重开由新后端恢复同一份档案。旧版显式重试发起两次写请求，问答从一组变两组，原复盘被再次生成的结果替换。修复后两项显式重试均只读找回原结果，桌面重开和核对全程零写请求，检查点逐字节不变。

桌面待核对标记按本机后端端口存放，仅保存绑定摘要和请求编号，权限 0600。主进程只接受当前可信主窗口经定向 IPC 按编号查询、保存或清除。实测无效参数被拒绝，旧编号不能清除新标记，两项回执确认后均清理。原首条讲解冷恢复、Chromium 问答和复盘刷新恢复、前端类型检查及构建均通过。执行 `python -m tools.qa.desktop_documentary_launch_reopen --annotations --frontend <构建目录> --out <新回执目录>` 可复现。对照见 `.cache/qa/commercial-2026-12-10/desktop-annotations-baseline/result.json`，修复回执见 `.cache/qa/commercial-2026-12-10/desktop-annotations-final/result.json`。本次使用公开文书夹具，未验证整机重启、安装包或 AFSIM。

同日用 CC Switch 的 `Strata` 配置和真实 DSH 复测第 3 条《终战诏书》。只读确认服务模型为 `qwen3.8-flash-next-iq3_s`，问答和复盘分别完成一次真实生成。每项均经过模型工具调用轮次，随后收到完整正文和结束标志。强退后冷重开，核对两项结果共发出零次写请求，后端没有启动 DSH，模型中继也没有收到新推理请求，封存原文、讲解和检查点均保持不变。复测入口 `python -m tools.qa.live_documentary_desktop_reopen --frontend <构建目录> --archive <第3条公开文书验收档案> --out <新回执目录>`，回执和模型阶段计数见 `.cache/qa/commercial-2026-12-10/desktop-annotations-qwen-live/`。本次未更改 CC Switch 配置，未执行 AFSIM。

相同源码下第二次完整复测也通过。首轮有 4 次、第二轮有 5 次模型流请求，均发生在强退之前，计数包含工具调用前后的独立请求。两次冷重开均为零写请求、零模型流请求，检查点逐字节不变。第二轮回执见 `.cache/qa/commercial-2026-12-10/desktop-annotations-qwen-repeat/`。

随后从已核对 SHA-256 的当前源码 Linux 便携包解包复测。启动与冷重开均核对进程实际运行包内冻结后端，并使用独立用户目录。通过 CC Switch 的同一本地 Qwen 完成《终战诏书》第 3 条问答和复盘，各提交一次。3 次模型流请求均发生在强退前。真实桌面强退后，新的包内后端只读找回两项记录，零写请求、零推理请求、零未捕获页面异常。封存原文、已有讲解、检查点和原验收种子均保持不变。新增 `--bundled <解包目录>/gentactix-dsh` 路径，6 项验收工具单测和源码桌面冷重开夹具均通过。回执见 `.cache/qa/commercial-2026-12-10/qwen-packaged-documentary/`。本轮不代表 AppImage 或 Debian 的真实模型专项已执行，也未运行 AFSIM 或作战推演。

#### 取消首条讲解和停止等待

讲解启动页现在分别提供「停止等待」和「取消生成」。前者只结束浏览器等待，仍可核对原请求；后者先核对该号对应的活动生成，再按操作编号取消。旧编号不能取消重试后启动的新任务，已正式保存的首条也不能被撤回。取消若发生在正式提交前，前端显示「首条讲解已取消，未创建档案」。

390 像素 Chromium 使用阻塞讲解夹具验证生成中取消，以及停止等待后后台仍在运行、再明确取消。两次均没有档案登记。后端另测模型已完成且候选文件已写入、尚未正式替换时取消，候选文件被清理；旧编号和发布后的取消均不生效。首条丢回执核对、讲解回归、前端类型检查及构建通过。复现入口 `python -m tools.qa.documentary_question_retry --cancel-launch --frontend <构建目录> --out <新回执目录>`，证据见 `.cache/qa/commercial-2026-12-10/documentary-launch-cancel/`。本轮用模型夹具验证提交边界，未测原生模型取消时延或 AFSIM。

#### 真实 Qwen 问答取消与用户提示

使用 CC Switch 的本地 Qwen，在封存《终战诏书》档案上收到回答正文后暂缓转发其余内容，再向真实 DSH 发出取消请求。基线的原始运行结果为 `aborted`，没有提交问答，但 API 和已保存的运行记录却提示检查模型配置。修复后，史料问答与复盘的明确取消统一返回 `documentary_annotation_cancelled`；运行记录和界面清楚说明结果未保存。不带取消标记的模型中断仍按失败处理。

本机复测中，取消接口返回 200，DSH 在测试中继释放剩余内容前主动断开，原问答请求在发起取消后约 57 毫秒以 409 结束。原文与原讲解不变，问题和答复均未保存。冷重开后另一条公开文书问题返回 200，只保存一组问答，没有带入已取消问题的合成标记。390 像素 Chromium 用可控取消夹具验证前端显示「已取消」、保留问题草稿、不出现模型故障条。57 毫秒为本次本机观测，不代表服务商推理进程的停止时间。复现浏览器入口为 `python -m tools.qa.documentary_question_retry --cancel-question --frontend <构建目录> --out <新回执目录>`；对照与回执见 `.cache/qa/commercial-2026-12-10/documentary-qwen-live-cancel/`。这里实测的是已打开档案的问答取消，不是首条讲解启动取消，也未执行 AFSIM。

#### 真实 Qwen 问答收到正文后断线

测试中继把《终战诏书》第 3 条的一段真实问答正文转给 DSH 后，在模型完成标志前断开。旧版守住了存档，但把服务错误显示成检查密钥与预算的通用提示。现在史料问答和复盘遇到服务错误或传输不可用时明确说明本次未保存，可以稍后重试。明确取消和鉴权故障仍按各自原因处理。

Linux 源码桌面实测问答以 HTTP 502 结束，同一后端继续运行，待处理状态解除，草稿保留。浏览器在明确重试前只提交一次。故障期间，测试中继挡下了 DSH 自动发出的 5 次内部重试，没有转发给模型服务。存档只追加一条失败审计，原文、讲解和阅读位置不变，没有半截问答。手动重试沿用原请求编号，最终只保存一组完整问答。再故意丢失保存回执并强退桌面，重开后仍能只读找回答复和复盘并往返出处，零重复提交。可在 `tools.qa.live_documentary_desktop_reopen` 上用 `--interrupt-question --evidence-navigation` 复测。这是单份公开文书的实测，不表示供应商推理进程已经停止，也不覆盖推演引擎。证据见 `.cache/qa/commercial-2026-12-10/qwen-question-stream-failure/summary.md`。

#### 史料问答可见重试状态并允许立即停止等待

旧版在 390 像素宽度隐藏模型重试阶段，只显示通用的问答状态和「取消」。新版在史料问答或复盘自动重试时直接显示「重试中」和「停止重试」。320 至 480 像素宽度让阅读位置与重试控件分行显示。停止确认后，键盘焦点回到原问答输入框，草稿保留；若读者已切换档案或移动焦点，不抢回焦点。Chromium、Firefox 和 Linux WebKit 在 320、390 和 1440 像素宽度通过浏览器回归。

用 CC Switch 的本地 `qwen3.8-flash-next-iq3_s` 复测真实问答正文中断。运行时尚在自动重试时按 Enter 执行「停止重试」，本次从按键至桌面收到取消约 60 毫秒，HTTP 409。这个时长不包括此前生成和排队，也不测服务端推理停止时间。没有保存半截问答，后台可继续用。手动重试沿用原编号，只保存一组完整问答；随后强退冷重开，出处往返不补发提交。21 项界面契约、7 项中继回归、前端类型检查与生产构建通过。默认模型重试策略和 CC Switch 设置没有改动。可用 `--cancel-question --retry-stop` 复测浏览器，用 `--stop-question-retry --evidence-navigation` 复测真实桌面。证据见 `.cache/qa/commercial-2026-12-10/qwen-stop-retry/summary.md`。

#### 进度查询失败时仍可取消已确认的史料问答

旧版在进度查询返回 HTTP 503 后禁用取消，即使原问答仍在运行、取消接口正常。新版只对当前窗口已确认编号的史料问答或复盘保留取消，继续由后端核对编号。还未确认编号时不发送请求，过期编号不影响当前操作。320、390 像素布局把阅读位置、进度故障提示和取消按钮分开，取消后焦点回到问题输入框。

Chromium、Firefox 和 Linux WebKit 均用同一个真实隔离后端通过恢复用例。Linux 源码桌面再用 CC Switch 的本地 Qwen 实测，令模型正文中断且窗口的进度读取持续返回 503，按 Enter 后约 58 毫秒收到原请求的取消结果。期间后端未退出，草稿保留，未保存部分问答。显式重试只保存一组答复；再强退并冷重开，问答与复盘仍可只读找回和往返出处，没有重复写入或模型调用。11 项定向回归、21 项界面契约、类型检查与生产构建通过。证据见 `.cache/qa/commercial-2026-12-10/documentary-cancel-status-loss/summary.md`。未修改账户配置或默认重试策略，未执行推演引擎。

#### 同档双窗口的史料问答取消目标（F02、F03、F11）

用两个独立窗口打开同一公开史料档案。第一个窗口正在提问，第二个窗口的问答被模型互斥锁拒绝。人为延迟第二个窗口的 409 回执时，旧版会把第一个窗口的操作识别成第二个问题的进度，第二个窗口按 Enter 可以实际取消第一个问题。现在提交中的问答和复盘只接受对应请求编号及操作类型的进度，另一请求不提供取消目标。模型占用的回执明确告知本次问题或复盘未开始，可手动重试，不再要求取消当前操作。原有单模型互斥规则不变。

Chromium、Firefox 和 Linux WebKit 在 390 像素视口用同一隔离后端复测。第二个窗口未发出取消，第一窗口仍可停止自己的任务。第二个问题保留文字及请求编号，手动重试只保存一次，不推进阅读位置。Chromium 另通过进度失联后的已知编号取消和复盘丢回执恢复。26 项后端定向回归、21 项界面契约、类型检查和生产构建通过。可用 `python -m tools.qa.documentary_question_retry --parallel-question --frontend <前端构建目录> --out <测试目录>` 复现。

双窗口测试使用可控模型夹具。另用 CC Switch 配置的 `qwen3.8-flash-next-iq3_s` 和 Linux 源码桌面验证真实模型中断后仍能按已确认的编号取消，约 56 毫秒收到回执，草稿及原档不变。显式重试并强退桌面后，冷重开只读找回问答和复盘，未重复生成。证据见 `.cache/qa/commercial-2026-12-10/documentary-concurrent-annotation/summary.md`。

补测第二窗口已经收到明确拒绝、第一窗口仍在提问的情况。上一次修复后的基线仍会自动接管同档任务，清掉拒绝提示，第二窗口重新可以取消第一窗口的任务。现收到拒绝的窗口保留原提示和草稿，不接管任务。另一窗口完成后，只读同步已保存结果，不替换本次拒绝状态，也不重发问题。Chromium、Firefox 和 Linux WebKit 各验证零跨窗取消、零自动重试、原问题完成、第二个问题手动重试后恰好保存一次。16 项定向回归、21 项界面契约、类型检查和生产构建通过。在双窗口复现命令中追加 `--after-conflict` 可复测，证据见 `.cache/qa/commercial-2026-12-10/documentary-post-conflict/summary.md`。

随后从当前源码重建 Linux AppImage。实际解包的前端和 Electron 脚本共 40 个文件与本次构建一致，945 个阅读载荷文件与打包前候选一致，7 个冻结阅读模块与源码一致。原生桌面接入 CC Switch 的本地 Qwen，同时从独立 HTTP 客户端发起同档问答。桌面收到 409 时保留拒绝提示与草稿，零取消请求、零补发；独立客户端可用原任务编号取消自己的中断流。桌面显式重试复用本请求编号，只保存一次，再保存复盘。强退并冷重开后两项结果均可只读找回并往返出处，零写入、零模型调用。另将同一产物安装到隔离用户目录，固定史料在强退及正常退出后均保留第 2 条，明确推进才到第 3 条。41 项打包、安装和进度回归通过。证据见 `.cache/qa/commercial-2026-12-10/linux-annotation-candidate/summary.md`。未替换正式安装或发布其他格式。

#### 切换讲解档案或史料条目时隔离问答草稿

旧版工作台共用一个问答输入框。390 像素 Chromium 实测甲档的未发送草稿出现在乙档，乙档草稿又会带回甲档并跟到下一条史料。现在同一窗口按档案登记、资料版本和条目分别保留草稿。切回原档原条目可继续编辑，新条目不会带入旧问题；同 ID、同资料、同条目的重导也不会读到旧登记中的草稿。草稿不写入档案，也不在刷新或关闭窗口后保存。

浏览器复测两个讲解档案、一次推进和一次同 ID 重导，整个切换过程发起零次问答请求，两份档案均无问答写入。另用真实 DSH 和 CC Switch 的本地 Qwen 验证，两条已保存问答丢回执后的重试仍未触发模型。前端类型检查、生产构建和存档恢复契约通过。执行 `python -m tools.qa.documentary_question_retry --drafts --frontend <构建目录> --out <新回执目录>` 可复测，证据见 `.cache/qa/commercial-2026-12-10/documentary-draft-isolation/`。

#### 超出最近 20 组对话后的旧回执

基线在第 21 组问答将第一组移出对话后，再提交第一组的原请求标识会重新调用模型。修复后，讲解档案在缩减对话的同一次提交中保存旧请求标识、问题的 SHA-256 校验值和条目编号，不延长存档中原问答正文的保留。同一请求返回已提交回执，界面说明原答复已超出保留范围，既不补造答复，也不再次生成。原标识改绑另一问题仍返回 409。修复前已经移出的旧问答无法补建回执。

后端验证冷重开和两种备份往返后仍能确认回执，拒绝非法回执字段。390 像素 Chromium 在首次回执丢失后用 20 组夹具填满对话，明确重试仍只显示原有 20 组，运行编号与对话均不变。用真实 DSH 和 CC Switch 中的本地 Qwen 回答首问，加同样的 20 组夹具复测，Qwen 只完成了首问一次，重试没有再次调用。183 项讲解回归、3 项双后端并发、前端类型检查与构建通过。复测入口 `python -m tools.qa.documentary_question_retry --trimmed --frontend <构建目录> --out <新回执目录>`，证据见 `.cache/qa/commercial-2026-12-10/documentary-rolling-receipts/`。

#### 问答出处与原提问条目

实际 Qwen 结果存在两种情况。有检索工具回执的答案能从「本次检索关联的档案条目」打开对应正文；直接根据当前史料回答、不调用检索时，旧版没有跳转入口。新问答单独记录并显示「提问时的档案」，不冒充模型实际检索的出处，也不按当前游标补写旧问答的来源。

390 像素 Chromium 验证两条入口均为只读。保存位置为第 3 条时，用新入口打开提问时的第 2 条，再返回仍在第 3 条，没有写请求。另用本地 Qwen 生成《终战诏书》问答，即使没有检索回执，也能通过新入口预览封存原文，刷新后入口仍在。证据见 `.cache/qa/commercial-2026-12-09/documentary-source-navigation/result.json` 与 `.cache/qa/commercial-2026-12-09/documentary-source-navigation-live/result.json`。

#### 从出处预览返回原问答

从史料问答打开原条目或检索出处后，可直接「返回本次问答」。原有「返回已保存位置」仍留在史料面板。新入口保留原问答的滚动位置和键盘焦点；从检索列表发起时还会展开原列表。预览请求失败也能回到原问答，不需要重新查找。

390 像素 Chromium 使用两份已保存的本地 Qwen 问答，分别核对提问条目和检索链接的往返。再用多轮问答夹具验证预览返回 HTTP 503 时，仍回到原答复和原出处按钮，未误选另一条。过程没有写请求，检查点逐字节不变。结果与窄屏截图见 `.cache/qa/commercial-2026-12-09/documentary-source-return/`。

#### 同 ID 重导与 DSH 角色记忆隔离

在开启角色记忆的隔离《终战诏书》档案中，先用本地 Qwen 保存带合成课堂标记的问答，再用不含该问答的同 ID 备份替换。旧版虽将存档对话恢复为空，DSH 的下一次模型请求仍附带旧标记。测试中继在发往模型前拦住了这次请求。

修复后，讲解、问答与复盘的 DSH 角色会话按本机登记和重新初始化代次共同区分。同 ID、同代次的新登记不再复用旧运行记录。真实 DSH 与本地 Qwen 复测使用两个角色会话，新请求没有旧标记，问答正常保存。完全重启后端后，新登记继续使用自己的角色日志，新请求保留该档上一问，仍没有旧标记。旧运行日志未删除，旧版已保存问答仍可读。证据见 `.cache/qa/commercial-2026-12-09/documentary-role-isolation/`。

#### 同一讲解档案重新初始化后拒绝旧窗口写入

基线重新初始化既有讲解档案后，档案 ID、资料摘要和第 1 条的位置相同，旧窗口的问答、复盘、推进和再次初始化都返回 HTTP 200。修复后，重新初始化的候选档案和新 DSH 角色使用新的登记标识，只有档案写入成功才切换。带旧标识的四类请求返回 HTTP 409，不改检查点或启动模型。写入失败时保留原登记和原问答；冷重开后新登记保持不变。旧版不携带登记的 API 调用保持兼容，未计入旧窗口隔离。

390 像素 Chromium 用实际档案 API 在旧窗提交问题前注入另一窗口初始化。旧窗显示档案已替换，显式重开后只保存新的问题。184 项讲解回归与 4 项双后端测试通过。使用 `python -m tools.qa.documentary_question_retry --restarted --frontend <构建目录> --out <新回执目录>` 复现，证据见 `.cache/qa/commercial-2026-12-10/documentary-restart-window/`。本轮使用讲解模型夹具，未执行 AFSIM。

#### 同一档案中未保存的模型记忆

在开启角色记忆的同一份《终战诏书》档案中，用真实 DSH 和 CC Switch 的本地 Qwen 完成问答生成，并让档案文件替换失败。旧版返回 HTTP 502，档案内没有问答，但冷重启后的下一次模型请求仍带有上次未保存的课堂标记。对照测试在转发前拦截了该请求。

现在启用角色记忆时，生成前标记该次角色会话尚未提交，档案保存后才确认该角色日志可以复用。取消、保存失败或确认写入失败时，下次不复用未确认的日志。已保存的问答仍从档案读取，不删除现有运行日志。修复后用同一份档案重启，下一问不含旧标记，返回 HTTP 200 并且只保存一组问答。再次重启后复用已确认的角色，下一问保留上一条已保存问答，仍不含旧标记，档案共两组问答。182 项讲解回归、3 项双后端并发回归及 5 项验收结果校验通过。新增或扩展的专项用例覆盖讲解与问答取消、问答和复盘保存失败，以及记忆登记或确认写入失败。证据见 `.cache/qa/commercial-2026-12-09/documentary-failed-memory/`。

#### 模型问答在保存过程中强退

真实 DSH 和本地 Qwen 回答《终战诏书》公开史料问题后，在候选检查点已写入并同步、正式文件尚未替换的时刻终止隔离后端，退出码为 −9。旧版重启不改变正式文件，但继续保留含未保存问答的 `.tmp`。修复后讲解档案在跨进程锁下使用独立的 `.documentary.tmp`。启动清理仅移除没有活动写入者的专用临时文件，不动正式档案、旧命名的 `.tmp`、符号链接及目录。

Linux 复测确认强退前的正式档案逐字节不变，重启时未提交文件已清理，明确重试只保存一组问答，未保存内容也没有进入下一次模型请求。专项测试确认固定档案和讲解档案的活动写锁都能阻止误清理。固定史料另实测双后端与第 67 条强退，另一后端不删除活动候选，原进程退出后清理未提交文件，明确重试才完成第 67 条。182 项讲解、3 项双后端、2 项清理和 5 项验收校验通过。对照与修复回执见 `.cache/qa/commercial-2026-12-09/documentary-failed-memory/abort-baseline.json`、`abort-result.json` 和 `fixed-reader-regression/result.json`。这不是整机断电测试，也未执行 AFSIM。

## 2026-12-08 Electron 本机后端崩溃与恢复

实际 Electron 源码窗口在读取第 2 条时强制结束后端，旧版仅在下一次操作时显示网络错误，没有应用内重启入口。现在会显示后端退出提示，保留最后读到的画面并暂停推进。重启只启动应用自己的同配置后端，重新读取原存档，不自动重做未确认的请求。

实测用独立服务占用相同端口并返回看似健康的响应。重启明确拒绝接管，界面请求未转发到该服务。释放端口后，同一窗口启动新的本机进程并恢复第 2 条；再由用户点击一次，才推进至第 3 条。退出桌面窗口后，替换进程已退出，端口已释放。使用隔离 Xvfb 和测试存档，未关闭 Electron 渲染器安全边界。

91 项后端与桌面回归、21 项史料界面契约、前端类型检查和生产构建通过。桌面单测还覆盖错误来源 IPC、重复重启、退出中断重启和已启动的开发外部服务。复现入口为 `tools/qa/desktop_recovery_browser.js`，证据见 `.cache/qa/commercial-2026-12-08/desktop-recovery-*`。实际界面测试针对当前 Electron 源码和直接启动的 Python 后端，不是新安装包验收，未执行 DSH 生成或 AFSIM。

### 2026-12-10 安装版冷启动被占用时留在恢复窗口（F04、F10、F12、F13）

旧版 AppImage 在首次连本机后端时，一旦端口已占用或后端启动失败，便弹出错误并退出，只能重新启动应用。新版保留同一桌面窗口，显示冲突地址以及重试入口。未确认所属后端前禁止工作台请求，保持只允许连接自有进程的规则。开发模式原有的外置开发后端用法不变。

将新 AppImage 安装在隔离目录，先保存固定史料第 2 条并退出，再让独立本地服务占用端口后冷开。占用服务只收到两次健康探测，没有收到档案读取、写入或导入请求。仍被占用时按 Enter 重试，窗口不退出且保留键盘焦点。释放端口后在同一窗口手动启动新后端，恢复第 2 条且检查点逐字节不变；明确推进才到第 3 条。源码桌面运行中强退后端、三浏览器常规阅读、43 项定向回归、Electron 进程归属专项、类型检查和生产打包均通过。复现选项为 `--verify-cold-port-conflict`，见 `.cache/qa/commercial-2026-12-10/desktop-cold-port-recovery/summary.md`。未动正式安装或调用模型与推演引擎。

### 2026-12-10 打包桌面的后端慢启动与超时重试（F04、F10、F12）

后端进程已启动但未就绪时，旧桌面卡在无窗口状态。新版先显示启动提示，保留原有后端归属检查，并延迟加载模型设置。单次健康探测的耗时也计入后端启动的 60 秒总预算。未就绪时不开放工作台，超时后保留窗口与键盘可达的重试入口。后端在时限内就绪或用户重试成功后，先读取已保存的位置，不自动重做上一次操作。

在隔离的 Linux 解包副本中，可用 `python -m tools.qa.desktop_exit_lifecycle <回执目录> --bundled <解包目录>/gentactix-dsh --verify-slow-cold-start` 复测。脚本仅在临时副本中延迟后端进程，同时检查超时重试、延迟后正常就绪、存档与选择标记未变、显式继续和正常退出。此项是固定史料阅读流程的生命周期回归，不计为 M05 推演通过。

实测自桌面启动起 61.38 秒出现超时提示，可以用键盘重试。手动重试和后端在时限内自行就绪两条路径均在原窗口恢复第 2 条，恢复期间没有写请求，检查点和选择标记逐字节不变。两次恢复各读取一次战役目录。只有手动继续才推进到第 3 条，退出码为 0。实际桌面截图和回执见 `.cache/qa/commercial-2026-12-10/desktop-slow-start/summary.md`。本次替换的是隔离解包副本中的 Electron 应用资源，沿用原打包后端，未替换正式安装、调用模型或运行仿真引擎。

### 2026-12-10 AppImage 升级失败的文件回滚（F12、F13）

旧安装器先依次发布图标、启动器和菜单，最后替换 AppImage。如果最后一步被拒绝，旧程序仍在，但启动器可能已被改成另一个项目目录。在首次安装时，相同故障可能留下指向不存在程序的入口。新版先检查所有目标并保留旧文件，发布失败便回滚已替换的内容。如果系统也拒绝回滚，报告未恢复的文件位置并保留备份，供用户找回。

安装器与桌面生命周期共 28 项定向回归通过。用当前构建的真实 AppImage 写入含中文和空格的隔离用户目录，并在第二次安装注入最后一步失败。AppImage、启动器、菜单、快捷方式、图标五个文件均保持原内容，原项目位置没有变化。之后同一安装的桌面能启动包内后端，遇到端口冲突可在原窗口重试并只读恢复第 2 条。详细回执见 `.cache/qa/commercial-2026-12-10/linux-cold-release/summary.md`。未对正式安装做更改，也未测试断电或安装进程被强制终止的提交边界。

当前源码同时重建 AppImage、Debian 和便携 `.tar.gz`。三种产物各有 945 个固定史料相关文件与共同构建一致。Debian 在只读解包目录启动，把测试配置保存到隔离用户目录。便携包的渲染进程意外退出后，原桌面进程和后端均未退出，约 3.4 秒恢复第 2 条。三个产物恢复时无写请求，手动继续才到第 3 条，均可正常退出。未执行系统级安装、实际模型或军事推演。

### 2026-12-10 上次存档不可读和已不存在使用不同恢复提示（F09、F10、F12）

基线在冷启动时用同一个重新连接提示代替文件不可读原因，确认上次存档已经不存在时则静默清除选择。现在确认文件不可读时保留原文件和选择，并提供「重试打开上次存档」。确认同一份存档确实不存在时才清除选择，并提供「查看已保存战局」。与当前记录无关的 404 仍不能清除选择。

复测入口为 `tools.qa.archive_open_snapshot --cold-outcome` 和 `tools.qa.desktop_exit_lifecycle --verify-checkpoint-resume-outcomes`。Chromium、Firefox、Linux WebKit 与 Linux 源码桌面通过实际文件损坏、修复后恢复第 2 条，以及真实删除后从列表选择另一份存档。保留的文件逐字节不变，恢复与重选没有发出存档写请求。三浏览器的外档 404 隔离回归也通过。回执见 `.cache/qa/commercial-2026-12-10/cold-restore-outcomes/summary.md`。本轮未重新打包、调用模型或运行仿真。

## 2026-12-08 启动页运行状态与固定史料入口

旧版启动页在模型加密配置损坏时仍允许启动讲解；组件缺失没有明确原因；当健康响应宣称 AFSIM 已验证却缺少 DSH 原生运行时字段时，界面仍会启用该选项。现在启动页与工作台共用同一判定，区分组件缺失、状态读取失败、系统不支持、原生运行时关闭、状态缺项及尚未验证。重新检查不会自动换引擎，当前选择失效时也不会创建会话。模型配置明确损坏时，直接调用讲解会话创建接口也返回 503，未写存档。

用真实隔离 API 验证缺失的组件与损坏的测试配置。额外让组件路径形成循环符号链接，健康检查和战役目录仍各返回 HTTP 200，组件状态明确为读取失败，未调用运行时。Chromium 在 1440 和 390 像素下分别注入其余状态及断线，确认只发出一次创建请求，并且为固定史料 `1.2.4`。本轮未执行 AFSIM，未调用模型，也未更新安装包。

89 项后端定向回归、21 项界面契约、10 组固定史料主流程、前端类型检查和生产构建通过。复现脚本见 `tools/qa/startup_runtime_status_browser.js`，证据见 `.cache/qa/commercial-2026-12-08/runtime-status-*`。

## 2026-12-08 课堂地图的离线切换与档案换场

复现了两处底图故障。在线请求一直没有返回时，旧界面没有离线入口；从海洋底图切换到离线后，恢复按钮错误地载入了卫星底图。现在可随时选离线轮廓，刷新后保留该选择且不发起在线瓦片请求。恢复时回到原先选中的在线底图。

同一档案内翻页保留用户的缩放。打开没有地名坐标的另一档案时，地图回到概览，不沿用前一档案的局部视角，也不显示未有出处的点位。窄屏把缺载说明、离线控制和地图署名分开排布，按钮不会被换行后的署名挡住。

Chromium 在 1440 和 390 像素下验证了慢请求、失败、恢复、刷新、缩放保持和真实导入换档。外部瓦片在测试中模拟，未调用地图供应商。75 项定向回归、21 项界面契约、前端类型检查及生产构建通过，两种屏宽均无未捕获异常。复现脚本为 `tools/qa/archive_map_base_browser.js`，证据和截图见 `.cache/qa/commercial-2026-12-08/map-base-*`。本轮未调用 DSH 或 AFSIM，未更新安装包。

## 2026-12-08 导入换档与回执丢失恢复

修复前，校验文件期间不能更换文件或关闭窗口；真实导入已提交但浏览器未收到回执时，重试只会返回同 ID 冲突。

现在可在校验期间换文件、关闭窗口，迟到的预览不会覆盖当前所选文件，也不会写入存档。确认导入后，重试原请求会复用保存在本机检查点内的回执。只有同一次请求和完全相同的文件可以恢复确认，不会覆盖现有同 ID 存档。回执不包含在公开界面或导出的档案内。

Chromium 实测两份固定史料文件快速切换、取消尚未完成的校验和丢失真实写入回执。保持导入窗口打开，完全停止并重启后端，原请求重试返回成功并打开第 2 条。目录仍只有一份检查点，重启与重试前后逐字节一致。另用 29.1 MB 的 V2 存档完整上传、预览、导入并刷新到第 67 条。新请求仍被禁止覆盖同 ID 存档。

80 项后端定向回归、21 项界面契约、前端类型检查及生产构建通过，两组浏览器验收无未捕获异常。脚本见 `tools/qa/archive_import_recovery_browser.js`，证据见 `.cache/qa/commercial-2026-12-08/import-retry-*`。本轮未调用模型、AFSIM，也未更新安装包。

## 2026-12-08 存档创建、删除和冷恢复

修复前，首次写盘失败后，API 返回 500，但会话列表仍多一条没有对应文件的记录。另一处故障发生在导入的旧存档中。旧文件把可选字段 `command_state` 记为 `null` 时，删除已经成功移除文件，接口却因清理步骤报 500。

现在创建必须先写入检查点，再加入列表。删除提交后的运行时清理问题不会被误报为文件删除失败，底层审计文件保留。若删除回执丢失，重试只在服务端确认记录和对应文件均不存在时更新界面。未载入的损坏存档不会被误判为已删除，原文件保留。

Chromium 实测阻塞临时存档目录。创建失败时保留当前配置且没有多余记录，删除失败时保留原档。解除故障后，真实删除成功；模拟丢失成功回执，点击重试即可恢复正确的列表和当前存档指针。完全停止后端后用普通 API 冷启动，已删除存档没有恢复，另一份存档仍打开在第 2 条，检查点文件逐字节一致。

80 项定向回归和前端类型检查、生产构建通过。脚本见 `tools/qa/archive_storage_fault_browser.js`，回执见 `.cache/qa/commercial-2026-12-08/save-management-*`。本轮未调用模型、AFSIM，也未更新安装包。

## 2026-12-08 同一史料存档的多窗口阅读

在第二次长沙会战固定档案 `1.2.4` 复现。另一客户端已保存至第 2 条，旧窗口收到第 4 条的有效预览却连续两次拒绝；连续两次点击下一事件也都以过期位置提交，返回 409，界面停在第 1 条。

修复后，预览只核验固定档案摘要、条目身份和只读标记，不要求当前窗口的显示位置等同于服务端保存位置。返回时同步已保存位置并恢复键盘焦点。如果同步断线，保留正在看的预览，可直接重试。尝试从过期位置翻页时，界面读取最新位置并提示本次未推进。必须再次点击，才会提交下一条，避免跳读。

Chromium 在 1440 与 390 像素下均验证通过。旧位置写入返回 409，自动同步不再发起写入。显式重试只推进一条，版号和摘要不变。另验证拒绝异常预览响应、同步故障后重试、键盘焦点和页面异常为零。52 项后端定向回归、21 项史料界面契约、10 组固定史料主流程，以及前端类型检查和生产构建通过。

复现脚本见 `tools/qa/archive_external_cursor_browser.js`，回执见 `.cache/qa/commercial-2026-12-08/archive-external-*.json`。本轮未调用模型或 AFSIM，未更新安装包。

## 2026-12-08 模型设置保存、重启与 Qwen 连通性

- 修复未保存的新配置会误用旧配置测试的问题。模型 ID、角色预算、密钥和超时四类改动均经过 Chromium 验证。草稿阶段不会发起连接请求，保存或撤销后才可测试。
- 修复加密配置替换失败会使原路径消失的问题。注入最终文件替换故障，API 返回可重试的 503；原文件和备份逐字节保持，临时文件已清理，重新加载仍识别原解密故障。取消故障后可重新保存，浏览器遇到保存失败也不会丢弃草稿。
- 从 CC Switch 的 `Strata` 配置只读取得本机服务凭据。把临时配置的超时从 45 秒改为 70 秒后，通过 Vue → FastAPI → DSH 连接 `qwen3.8-flash-next-iq3_s`。完全停止后端并重新启动后，仍读到 70 秒，且通过同一连接检查。两次均核对了服务模型清单，约 3.22 秒和 3.37 秒。浏览器与公开接口未回显密钥，存档数未变化。

32 项模型设置回归、前端类型检查与构建、10 组固定史料浏览器回归通过。脚本见 `tools/qa/model_settings_lifecycle_browser.js`，回执为 `.cache/qa/commercial-2026-12-08/llm-settings-*.json`。实际模型请求仅为无业务状态的简短连接检查，未测试 AFSIM 或发布新安装包。

## 2026-12-08 主流程与翻页取消复验

本轮在当前 Vue 生产构建与隔离 API 上，逐项复测固定史料工作台。Chromium 在 1440 和 390 像素下跑完 10 组检查，无未捕获页面异常。

| 主功能 | 本轮结果 |
| --- | --- |
| 选档与版本 | API 与界面均列出 45 档，分类、空搜索、版本选择和入口限制通过 |
| 事件、地图与史料 | 第二次长沙会战 `1.2.4` 从第 1 条推进到第 2 条，版本固定，地图图层支持 Escape 与焦点返回 |
| 恢复与重连 | 临时断连保留位置，重连恢复第 2 条。确定不存在的会话清除旧指针。存档列表可独立重试 |
| 保存、导入导出与删除 | 导出后可回导至第 2 条，拒绝无效 JSON 和同 ID 覆盖，取消删除不影响存档 |
| 模型设置和问答入口 | 读取设置不回显密钥。注入连接故障后可重试，问答入口保留未发送草稿 |

修复前，空闲时发送取消返回 200，但随后一次翻页返回 409，游标停在第 1 条。当前前端仅在确认后台任务 ID 后允许取消，旧 ID 和迟到回执不影响新任务。固定史料检查点写到临时文件后仍可取消，已原子替换的检查点则不会被撤销。回归验证取消前后的存档逐字节一致、临时文件已清理，重试可正常落盘。浏览器额外覆盖刷新时接管后台任务、重复点击、迟到失败回执和刷新后恢复进度。

55 项定向后端回归、前端类型检查和构建通过。证据见 `.cache/qa/commercial-2026-12-08/primary-browser.log` 和 `.cache/qa/commercial-2026-12-08/cancel-*`。本轮未调用真实模型或 AFSIM，未更新安装包。连接故障测试不能替代 DSH 或 AFSIM 原生功能验收。

## 2026-12-08 长档案导出与导入复验

对同一份第 67 条的固定史料存档测量，导出从 **4.56 秒降至 1.93 秒**，导入预览从 **5.73 秒降至 2.31 秒**（本机进程内 HTTP 对照）。固定史料导出直接序列化已捕获的只读帧。导入使用刚解析的独占数据，不重复深复制。29.1 MB 的 V2 文件与原编码器的输出逐字节一致，现有摘要校验和 V1/V2 格式保持不变。

在空白测试存档目录，用实际 Chromium 上传该文件。预览约 4.53 秒，无写入。确认导入并打开约 7.31 秒。成功打开 `2.3.26` 的第 67 条，来源摘要与原存档一致。随后刷新保持位置，独立进程从磁盘读回的文件与原检查点逐字节一致。同 ID 再次预览展示冲突，确认按钮禁用。这个浏览器耗时包含读取文件、发送请求和页面状态更新，不与上面的进程内计时直接相比。

导入上限按 UTF-8 字节核对，和界面所示的 64 MiB 一致，涵盖旧版快照文件。测试还人为阻断了保存，确认只显示可重试的写盘错误，不登记并未写成的会话。复现脚本见 `tools/qa/long_archive_transfer_browser.js`，回执见 `.cache/qa/commercial-2026-12-08/transfer-*.json`。本轮未重打安装包，未调用模型或 AFSIM。

## 2026-12-08 长档案检查点性能与回退兼容

以万家岭固定版 `2.3.26` 为样本，第 64 条翻页的检查点保存占绝大部分耗时。末条展开的 JSON 约 71.4 MB，其中此前各条重复包含同一封存来源包和初态。V3 写入现仅为内容逐字节相同的大块复用压缩结果。不改变存档格式、展开内容、摘要检查、原子替换，也不改变公开的 V1/V2 导出。

| 检查 | 优化前 | 优化后 |
| --- | ---: | ---: |
| 同一份晚期样本的压缩阶段（含前置校验） | 824 ms | 591 ms |
| 同一份晚期样本的完整翻页请求 | 2.17 s | 1.95 s |
| 同机连续 66 次翻页的 HTTP P95 | 1.93 s | 1.81 s |
| 末条检查点文件大小 | 16.1 MB | 16.6 MB |

当前源码后端实测推进至第 67 条，末条再推进返回 409。将该存档逐字节复制，用上一轮已冻结 Linux 测试候选的后端独立启动。末条、版号和来源摘要均一致，存档副本内容未被改写。紧凑导出 29.1 MB，耗时约 4.8 秒；导入预览约 6.5 秒，识别末条并拒绝同 ID 覆盖。迁移性能仍待优化。这些数值是本机样本，不是生产时延保证。

证据见 `.cache/qa/commercial-2026-12-08/reader-perf-*.json`。本轮未重新发布安装包，未调用模型或 AFSIM。

### 2026-12-09 长档案重复来源扫描

在第 67 条、展开后 71,375,114 字节的固定史料检查点上，先用短前缀查找，再逐字节核对整块。遇到多次近似但不相同的块时回到原查找方式，不把前缀相同当成内容相同。

在同一份样本交替执行原、新两种查找各 9 次。V3 压缩及组包中位数由 401.3 ms 降至 264.3 ms；每次生成的检查点文件相互逐字节一致，解压内容一致，写入协议不变。这是压缩阶段对照，不是整次翻页或整机性能结论。可用 `python -m tools.qa.fixed_reader_capture_benchmark --compare-source-scan --source <固定史料V3检查点> --out <结果路径>` 复测。近似前缀、写盘失败、取消和存档恢复的 27 项定向回归通过。证据见 `.cache/qa/commercial-2026-12-09/archive-compression-scan/`。

隔离后端在末条临时文件已同步但尚未替换正式存档时以 `-9` 终止。冷重启仍在第 66 条，原检查点逐字节不变，手动重试只提交一次第 67 条。Chromium 连续推进 66 次、冷重开及 29,139,422 字节的紧凑备份下载均通过。未调用模型或 AFSIM，未重打包。

## 2026-12-08 固定史料并发与长档案稳定性

同一本机隔离 API 上，修复前四份不同档案同时翻页的结果为 `200/409/409/409`，失败请求被错误提示为模型忙。固定史料不使用模型，现按存档身份协调推进，不与另一个存档或模型测试共用该锁。同一存档的双击、过期游标和与写入冲突的删除仍拒绝处理。读档快照、列表和导出均使用同一游标下的引用，防止读到混合帧。

| 检查 | 结果 |
| --- | --- |
| 四份独立档案并发推进 | 修复后四次均 HTTP 200。同一档案的两次并发推进仍只成功一次，另一次为 409 |
| 浏览器并发 | 4 个独立 Chromium 上下文、390 像素宽，均从自己的会话推进至第 2 条，无未捕获异常。原有 10 组阅读浏览器检查复跑通过 |
| 长档案 | 万家岭固定版 `2.3.26` 连续推进 66 次至第 67 条。单次 HTTP 中位数 1.23 秒，P95 为 1.93 秒，最慢 2.10 秒；末条再推进返回 409。未调用模型或 AFSIM |
| 长档案重启 | 进程正常退出，重新启动后加载 20 个测试存档，错误数为零。第 67 条、版号、档案摘要与约 16.1 MB 的检查点内容均保持不变 |
| 回溯配置 | 说明为只读。移除不影响固定事件序列的回合跨度与规则开关，历史推演及合成演习的可编辑项保留 |

6 个定向回归脚本全部通过，其中含 91 个 `unittest` 用例。前端类型检查与生产构建通过。本轮是本机单进程、固定史料的有界测试，不是互联网多用户压测或长时间稳定性结论。长档案后段仍比前段慢，不应将并发修复理解为存储性能问题已解决。本次改动在源码后端与当前 Vue 构建复验，上一轮 Linux 候选未重打。复现脚本为 `tools/qa/reader_load_smoke.py` 和 `tools/qa/parallel_archives_browser.js`，日志见 `.cache/qa/commercial-2026-12-08/reader-load-*.json`。

## 2026-12-08 Linux 桌面交付与存档恢复

用无系统站点包的 Python 3.11 环境、项目固定的 DSH SDK/runtime rc5 和当前 Vue 构建创建了隔离候选。没有覆盖仓库原有安装包、Ubuntu 用户菜单或真实对局。

| 检查 | 结果 |
| --- | --- |
| 冻结后端与包内阅读资料 | 暂存后端及 Electron 包内后端各通过 825 个 JSON、49 份 Markdown 和 2 个冻结模块的对照，无差异 |
| 桌面端口归属 | 打包版现仅接受自己启动的后端进程。使用第二个隔离用户目录复现端口占用，明确显示报错；没有打开工作台或启动第二个后端。开发版保留预启动 API 的用法 |
| 旧存档副本 | 两份湘江 `1.7.3` 旧测试存档被识别，原有第 1 条及版号可读。以错误摘要请求预览返回 409；退出后两份存档副本内容未变 |
| 新存档与完整重启 | 第二次长沙 `1.2.4` 在第 3 条退出，真实关闭 Electron 和后端，再以新进程恢复同一 ID、游标与档案摘要。推进至第 8 条后按钮禁用 |
| 真实 AppImage 安装 | 临时用户目录生成菜单和启动器，从安装的 AppImage 打开桌面。可见全部 45 个条目和 3 份迁入存档，并从列表恢复第 8 条，版号及摘要一致 |
| 损坏存档与写入故障 | AppImage 标明损坏的测试文件，其他三份可打开。人为阻断检查点写入时推进返回 502，阅读游标保留；撤除故障后只推进一条，重复旧游标返回 409 |
| 三种 Linux 分发格式 | AppImage、deb、tar.gz 与实测的解包桌面候选均有 945 个阅读载荷文件一致，无差异。包括 `app.asar`、冻结可执行文件、内置数据和教学文档。deb 和 tar.gz 本轮做内容比对，未做系统安装 |

8 个定向回归脚本共 108 项通过。阅读验证没有调用模型或 AFSIM。测试结果和截图存放于 `.cache/qa/commercial-2026-12-08/`，其中 `staged-backend.txt` 指向隔离构建目录。原有 AppImage 的摘要与上一轮核对记录一致，本次候选未发布。实际安装仅发生于临时用户目录，不等于其他旧版本的数据升级、系统级安装或跨平台交付已验收。

## 2026-12-08 Qwen 局域网服务实测

使用本机 CC Switch 的 `Strata` 配置，只读获取凭据，实际服务模型 ID 为 `qwen3.8-flash-next-iq3_s`。独立后端使用临时配置、角色目录和存档目录。请求内容为无业务状态的短中文输出与连接检查，未执行开放推演或 AFSIM。

| 检查 | 结果 |
| --- | --- |
| 服务直连 | Messages、Chat Completions、SSE 均返回预期中文。SSE 正常结束，无效凭据返回 401 |
| Vue → FastAPI → DSH → Qwen | 冷启动 1.77 秒，两次复用约 0.69 秒，均 HTTP 200、`completed`，原生运行时连接正常，存档数量不变 |
| 两个连接检查同时发起 | 一次 200、一次 409，随后重试成功 |
| 无效模型接口地址 | 保存返回 422，保留已生效配置 |
| 不存在的模型 ID | 修复前上游以实际已加载的 Qwen 代答，界面错误显示配置 ID 可用。修复后返回 502 并提示核对清单，恢复正确 ID 后连接通过 |
| 模型设置回归 | 31 个定向用例通过，前端类型检查与生产构建通过 |

OpenAI 兼容服务如提供有效模型清单，连接测试会在发起生成前核对配置 ID。清单不可读取或协议不适用时，界面只报告 DSH 连接结果，不宣称核验过模型 ID。清单列出模型不证明推理最终由哪套权重执行。浏览器复现可用 `tools/qa/live_model_connection_browser.js`，它只操作 `18701` 上已单独配置的验证后端。

## 2026-12-08 商业化验收第一轮

**结论：当前源码的固定史料阅读主路径通过，现有 Linux 冻结产物不能视为本次验收的发布候选。** 本轮启动 Vue 工作台、FastAPI 和独立的临时存档目录。未覆盖用户配置、原有对局或已有安装包。

### 架构与主要问题

- 当前产品入口是 Vue 地图工作台与 Electron 入口，FastAPI 负责状态和接口，DSH 与 AFSIM 通过适配层接入。`app.py` 是旧版 Streamlit，Cloudflare Worker 的 TypeScript 校验不能代替当前工作台验收。
- 引擎状态要区分后端可访问、DSH 已连接、AFSIM 组件已发现和 AFSIM 已通过本机验证。本机组件可发现但 `verified=false`。浏览器确认 AFSIM 不可选，固定版史料阅读仍可用。没有把这个结果记为 AFSIM 计算通过。
- 启动恢复原来已有区分 404 和暂时错误的实现，但旧测试仍要求遇到任何错误清掉会话 ID。另一个旧断言把封存版 `1.3.1` 和可持续更新的当前史料目录当成同一版本。已修正两项回归，保留原本的恢复语义和封存史料。
- 当前 `dist-backend` 与工作树比对，史料数据或登记文件 756 项不同、Markdown 31 项不同、冻结阅读模块 2 项不同。这个结果说明产物与当前源码不是同一构建基线，不代表逐项史料有误。已更新打包回归，验证冻结后实际安排了产物一致性检查，并隔离测试的进程环境。
- `App.vue` 同时负责启动、存档、运行进度和分析面板，跨功能状态容易互相影响。这次将存档列表重试与自动恢复分开。下一步宜优先把「目录与引擎健康」「会话恢复」「运行中状态」拆成可独立测试的模块，而不更改业务口径。

### 浏览器验收记录

开发前端和静态构建预览均连接真实隔离 API，使用 Chromium，桌面窗口 1440 × 900，窄窗口 390 × 844。具体复现命令见 [QA 运行手册](tools/qa/README.md#fixed-source-reader-and-failure-recovery-with-the-real-api)。

两种前端各完成 10 组浏览器检查，无未捕获的页面异常。前端类型检查和生产构建通过。20 个定向回归脚本全部通过，其中含 199 个 `unittest` 用例，未跳过。本轮没有跑完整仓库门禁。日志与截图保存在 `.cache/qa/commercial-2026-12-08/`。

| 验收组 | 结果 | 证据 |
| --- | --- | --- |
| 资料库 | 通过 | 45 条与 API 一致，分类、搜索、空结果提示正常 |
| 三种用途与引擎选择 | 通过 | 三种用途切换可用，固定史料入口仅在回溯模式出现，未验证的 AFSIM 不可选 |
| 键盘与问答失败 | 通过 | 方向键、Home、End 切换及焦点正常，模拟 503 后输入保留 |
| 模型配置 | 部分通过 | 真实读取隔离配置、密钥不回显，模拟连接失败后能重试，未连实模 |
| 健康检查中断和窄屏 | 通过 | 无响应时显示运行状态未知，窄屏可重试，固定史料仍能打开 |
| 固定史料与地图 | 通过 | 第二次长沙会战 `1.2.4` 保持版号，事件推进、史料只读提示和地图面板 Esc 焦点回归通过 |
| 刷新与临时错误恢复 | 通过 | 模拟 503 不清除存档指针，恢复后回到同一阅读位置 |
| 导入、导出、删除 | 通过 | 无效 JSON 与冲突 ID 拦截，取消删除不改数据，紧凑存档往返保持第 2 条事件 |
| 存档列表重试 | 通过 | 列表 503 后重试，仍留在列表，不自动跳回当前战局 |
| 存档指针 404 | 通过 | 只清除无法解析的浏览器指针，解除故障后仍可从列表主动打开 |

### 下一轮发布验收顺序

1. 先固定源码、数据与依赖版本，单独生成候选安装包，运行包内史料一致性检查，并在干净机器验证安装、卸载和旧存档升级。现有包不应顶替新候选包。
2. 把本轮浏览器脚本放进合并前门禁，保留实际打包结果、故障复现和窄屏截图。Windows 原生、其他浏览器、并发和长时间稳定性仍未验收。
3. 单独补课堂规模的资料检索、地图首次渲染和长档案翻页性能基线。如果上线形态改为多用户共享服务，另验身份、授权和数据隔离，不能沿用单机部署的验收结论。

## 当前基线（2026-11-22）

本轮新增第四次战役 `KW04-fourth/1.1.0` 砥平里 1951 年 2 月 14 日 18—24 时、夏秋季防御战役 `KW06-autumn1951/1.1.0` 马良山 317 高地 10 月 5 日 04—12 时、秋季战术反击作战 `KW07-counter1952/1.1.0` 高阳垈西山首夜、上甘岭战役 `KW08-sangganling/1.1.0` 597.9 高地首日、夏季反击战役 `KW09-summer1953/1.1.0` 白虎团方向穿插、平型关伏击战 `AJ03-pingxingguan/1.1.0` 乔沟地面窗口、台儿庄战役 `AJ05-taierzhuang/1.1.0` 城内前期窗口、太原会战 `AJ02-taiyuan/1.1.0` 忻口局部窗口、第一次长沙会战 `AJ08-changsha1/1.2.0` 新墙河局部窗口、淞沪会战 `AJ01-shanghai/1.1.0` 上海开局窗口、第二次长沙会战 `AJ09-changsha2/1.2.0` 大云山序战窗口、第三次长沙会战 `AJ10-changsha3/1.1.0` 城市开局窗口、桂南会战与昆仑关攻坚 `AJ11-kunlun/1.1.0` 开局反攻窗口、衡阳保卫战 `AJ13-hengyang/1.1.0` 张家山局部窗口、豫湘桂战役总览 `AJ12-ichigo/1.1.0` 衡阳方向窗口、徐州会战总览 `AJ04-xuzhou/1.3.0` 台儿庄城内前期窗口、百团大战 `AJ14-hundred/1.1.0` 狮脑山掩护破袭窗口、车桥战役 `AJ17-cheqiao/1.4.0` 据点初攻窗口、包座战役 `LM07-baozuo/1.1.0` 攻点—打援窗口、嘉陵江战役 `LM10-jialing/1.1.0` 塔子山先遣渡江窗口、百丈关战役 `LM11-baizhang/1.1.0` 百丈地区争夺窗口、湘西会战 `AJ18-xiangxi/1.1.0` 洞口方向窗口、直罗镇战役 `LM14-zhiluo/1.1.0` 首轮围攻窗口、全面反攻与受降总览 `AJ20-reception/1.1.0` 张家口局部攻坚窗口、长征剩余四个局部版本 `LM04-jinsha1935/1.1.0`、`LM12-wumeng/1.1.0`、`LM13-jinsha1936/1.1.0`、`LM09-red25/1.1.0`，以及最后四个档案 `AJ15-jizhong/1.1.0`、`AJ16-counter1944/1.1.0`、`AJ19-burma/1.1.0`、`CP01-changping/1.1.0` 的局部事件绑定，旧版 `1.0.0`、用户配置和已有对局未修改。使用含 DSH SDK 的 `.packaging-venv` 运行全量离线门禁，**280/280 checks passed、2790 个 unittest cases、0失败、1个框架标记的跳过项**，日志为 `.cache/qa/full-gate-wanjialing-window-110-lag-20261122.log`。前端 `npm run typecheck`、`npm run build` 通过，最大 JS 为 488,580 字节；周期探针为 `pass`。这些证据只证明代码合同和局部资料结构回归通过，不证明 45 场完整历史会战已经可执行。

当前最新只读资料审计为 45 个档案、671 个单位节点、135 个阶段、158 个带范围操作和 0 个未消歧父子重叠。78 个阶段含局部操作，57 个阶段仍无结构化操作。人员/装备/位置非空事实为 0/0/1，完整历史过程可执行阶段仍为 0，发布边界仍为 `teaching_internal_only`。窗口级估计参数现在可由 `estimated_process_readiness` 单独报告，但不会改变严格历史准入。具体未完成项见[当前系统状态与未完成任务清单](docs/当前系统状态与未完成任务清单-2026-11-21.md)。

万家岭最新窗口 `WJL-oct6-10/1.8.0` 和 15 时指挥窗口 `WJL-oct6pm-10/1.1.0` 已绑定 `AJ07-wanjialing/2.3.0` 定义哈希并通过 22 身份版本回归。此前窗口版本和旧存档保持可读，版本升级只对新建草稿生效。

周期探针新增窗口版本滞后计量。当前 0 个窗口 ID 的最新注册版本仍绑定旧历史初态，旧窗口版本继续保留并可恢复。

## 2026-11-24 历史窗口与史料检索

隔离前端与本地资料 API 实测 59 项通过，页面异常 0，写入请求 0。覆盖万家岭、武汉北线和过草地的窗口选择，过草地旧窗口仍固定到原史料版本。运行记录见 `.cache/qa/window-browser-20261124-n0rsbv/scope-browser-result.json`。本次浏览器验收使用关闭原生运行时的测试服务。

史料检索在马良山和铁原复现了两处来源信息遗漏。修复后，历史关联、数值资料、铁原、马良山及回放讲解的 46 项定向回归通过。另按 45 个档案的最新版本逐帧核对 158 个已绑定事件，检索结果中的证据引用均可解析到固定出处。

回放审计按冻结来源包统计实际关联。45 个档案的最新版本共 412 个事件，158 个已绑定，254 个未关联，未解析的事件键和来源包冻结失败均为 0。腊子口突破后条目有一处日期范围差异，保留资料卡与关联条目的各自记载。审计明细见 `.cache/qa/history-event-binding-20261124.json`。

窗口刷新后的全量离线回归通过 280/280 组，共 2790 个 unittest 用例，失败 0，跳过 1。日志见 `.cache/qa/full-gate-all-window-refresh-20261124.log`。本次回放审计和出处增量由后续专项验证，历史过程、史料关联和回放合计 44 项通过，最终审计与发布边界检查也通过。

单位证据显示增量通过 81 项历史相关回归、前端类型检查与隔离构建。复核 45 个最新档案的 158 个已绑定事件帧，160 条仅关联参考和 296 条部分部队记载均按来源范围显示，阵位与实到人数保持未知。旧快照按原格式校验，单位详情与只读观测按已冻结的投入范围显示。

隔离 Chromium 在 1440 与 880 像素宽度下使用真实本地 API 冷载入新旧快照，通过万家岭第58师和第90师共四组单位面板核对。键盘打开、焦点转移、史料标签和只读状态均通过，页面异常与写入请求为零。测试存档准备阶段使用固定讲解文本。记录见 `.cache/qa/replay-unit-evidence-20261124-gQ45El/browser-result.json` 与同目录的 `catalog-audit.json`。

新建回溯入口恢复优先选择最新收录版本，兼容默认版仍可手选。隔离 Chromium 对第二次长沙会战复现了修复前自动选择 1.1.0 的问题，修复后新建选择 1.2.0，显式选择 1.1.0 后冷恢复仍显示 1.1.0。1.10.0 与 1.9.0 的数字顺序通过受控目录响应验证。建局与保存使用隔离 API，讲解使用固定文本。另有 37 项历史回归、前端类型检查与隔离构建通过。

45 场档案的兼容默认版合计 311 个事件，最新收录版合计 412 个，其中 158 个具备结构化关联。比较与浏览器记录见 `.cache/qa/replay-source-selection-20261124-CHAd5B/catalog-comparison.json` 与同目录的 `before.log`、`after.json`。

「仅浏览固定史料」通过第二次长沙会战 1.2.0 的隔离浏览器全程验证。真实本地 API 提交全部 6 帧，5 次刷新均恢复到正确帧，新后端进程恢复末帧。DSH 与 AFSIM 调用数为零，末帧锁定推进，模型问答、复盘和标注草稿入口已关闭。原 DSH 讲解失败不提交的行为继续通过回归。历史回放、检查点和标注相关 78 项测试通过，前端类型检查和构建通过。证据见 `.cache/qa/replay-source-only-20261124-ShfUu6/browser-final.json`、`restart-check.json` 和 `regression.log`。

史料日期关系校验覆盖 45 个档案的 412 帧。除 45 个首帧外，140 条日期晚于上条，22 条早于上条，71 条日期重合，134 条无法直接比较。腊子口有一处本帧与关联条目记载范围不同。界面和只读观测按固定来源提示日期关系，不改变档案顺序或摘要。80 项历史回归、前端类型检查与隔离构建通过。Chromium 在 1440 和 880 像素下核对台儿庄、腊子口两处提示，页面异常和写入请求均为零，测试存档摘要一致。证据见 `.cache/qa/replay-timeline-20261124-F5GPhA`。

史料出处按当前回放存档的固定来源目录解析。158 个已绑定帧中共核对 1,065 条引用，其中 367 条不在所在帧的总书目。隔离 Chromium 使用实际本地 API 对照万家岭、铁原、湘江，核验关联事件、单位范围、地点、编制关系、接替与日期异文六类的标题、原定位和链接地址。页面异常与写入请求均为零，试验存档文件摘要一致。外部网页在线状态未计入验收。70 项相关回归、前端类型检查与构建通过。证据见 `.cache/qa/replay-citation-links-20261124-VAoQAy`。

版本化回放已改用存档内的固定地名参考解析事件，读取及后续推进无需访问当前地名目录。隔离测试在清空运行时地名目录后冷加载湘江 1.2.0、继续一帧并再次恢复，按原版本生成的前后帧逐字段一致，首次读取未改写存档。45 个档案的 134 个版本共对照 1,754 次地名查询，249 个匹配与原目录结果完全一致。94 项历史相关测试和 394 项锚点检查通过。证据见 `.cache/qa/replay-frozen-anchors-20261124-Rqvwak`。本轮兼容性证据适用于已固定来源包的回放。

固定史料导入预览显示档案版本、阅读位置、当前条目日期和执行方式。第二次长沙会战 1.2.0 普通 JSON 与紧凑 JSON 通过隔离目录的预览、恢复、继续阅读及同 ID 拒绝覆盖测试。紧凑 JSON 另经 Chromium 从第 2 条导入并读到第 3 条。接收端未读取当前史料目录，也未调用 DSH 或 AFSIM。源存档和资料摘要一致，预览不写入。86 项回归及前端类型检查、构建通过。证据见 `.cache/qa/replay-portability-20261124-6dFZvc`。

11 月 25 日用第二次长沙会战 1.1.0 复现两类存档恢复错误。当前帧或上一帧缺少固定史料时，旧预览仍返回成功。初态定义残缺时，旧预览返回 500。修复后，普通和紧凑 JSON 的导入预览及正式导入均返回 422 和明确原因。磁盘加载报告对应文件，文件内容保持原样。Chromium 验证界面说明原因并禁止确认，改选正常文件后恢复原版本第 2 条并读到第 3 条。**101 项相关回归通过**。273 个封存版本的首末位置共 546 帧及对应只读预览通过，读取阶段屏蔽了当前初态和史料目录。证据见 `.cache/qa/archive-restore-contract-20261125/`。

纯史料模式的全目录 API 验收通过。45 个最新档案共 412 帧，逐帧核对日期、事件原文、来源摘要和未知状态。45 个末帧都拒绝继续推进，清空内存会话后从磁盘恢复一致，恢复读取未改写检查点。DSH 和 AFSIM 调用均为零。串行总耗时约 526 秒，武汉 27 帧约 237 秒，万家岭 37 帧约 119 秒，湘江 29 帧约 87 秒，均含存档与恢复校验。证据见 `.cache/qa/source-catalog-acceptance-20261124-3n2CSc/all/results.json`。

纯史料提交改为仅复制待追加的记录列表，并取消原子提交后的重复保存调用。写入失败时原帧、旧轨迹和检查点保持相同，重试只提交一次。93 项定向回归通过，另核对该失败后重试用例。全目录复测仍为 45 个档案、412 帧，所有版本、资料摘要和帧数逐场相等。含存档与末帧恢复校验的串行耗时为 526.3 → 442.7 秒，武汉 237.3 → 206.9 秒，万家岭 118.8 → 92.2 秒，湘江 87.4 → 70.3 秒。证据见 `.cache/qa/source-reader-profile-20261124-fZ4FnB/comparison.json`。

纯史料检查点直接写入编码器已生成的 JSON 字节，继续使用现有普通和紧凑格式。两种格式均通过无损解码与模拟原子替换失败测试。全目录复测 45 个档案、412 帧全部通过，资料版本与摘要逐场相同。串行总耗时由 442.7 秒降到 393.3 秒，三个最大档案中武汉为 191.6 秒、万家岭为 78.1 秒、湘江为 59.3 秒。87 项定向回归通过。证据见 `.cache/qa/source-checkpoint-encoding-20261124-SxTfOC/catalog-comparison.json`。

纯史料查找使用固定档案的只读预览接口。45 个最新档案从首条直接读取末条，预览原文与来源摘要一致，已保存游标和检查点摘要全部不变。Chromium 在 1440 和 880 像素下验证武汉会战第 1 条查找第 27 条、空结果、键盘焦点和返回位置，写入请求和页面异常均为零。69 项相关回归及前端类型检查、构建通过。证据见 `.cache/qa/archival-event-preview-20261124-d645En`。

史料续页要求保留上一页返回的 `phase_id` 和 `definition_hash`。万家岭切换回放阶段后，新查询首屏跟随当前阶段，原查询续页仍返回原阶段的资料和版本。99 项定向回归通过。45 份档案的 134 个版本、526 个版本内阶段共核对 1,649 页，所有记录和出处与冻结定义一致，652 个缺少阶段或摘要的续页请求均被拒绝。验证覆盖本地 Native 应用分发，未调用实际模型或 AFSIM。证据见 `.cache/qa/archive-pagination-20261124-CCN0z9`。

史料过程审计为未关联条目保留档案版本、来源包摘要、条目编号、日期精度和现有出处，按数字版本号选取最新档案，并复用回放的关联校验。该次快照共 412 条记录，158 条通过关联校验，254 条缺事件键。其中 244 条有来源链接。原快照漏计事件层的 `source_locator`，按同一口径复核后确认这 254 条中有 149 条已存出处定位。可用 `python tools/qa/history_process_audit.py --output <输出路径>` 在独立目录重新生成清单。原始快照见 `.cache/qa/archive-binding-gap-index-20261124-cztGyh`。

全面反攻与受降档案 `AJ20-reception/1.2.0` 按日期显示 8 月 15 日广播、9 月 2 日东京湾签署及 9 月 9 日南京受降典礼，分列文书出处。回放和审计均可读取事件层已存的出处定位。全目录复核为 413 条记录，158 条已有结构化关联，255 条未关联，其中 150 条有出处定位。77 项回归、生成文件一致性、前端类型检查及隔离构建通过。Chromium 在 1440 和 880 像素下对三个条目逐一验证链接与定位，已保存位置和文件摘要保持一致。验证未调用 DSH 或 AFSIM。证据见 `.cache/qa/reception-archives-20261124-9wsyOZ`。

夏季反击总档案 `KW09-summer1953/1.2.0` 补核 6 月 8 日遣返协议、6 月 18 日相关公文、7 月 27 日签署落款与停战生效条款。全目录复核为 414 条记录、158 条已有结构化关联，256 条未关联，其中 154 条有出处定位、102 条待补。87 项定向回归通过。纯史料模式 8 帧全部通过并从磁盘恢复末条，Chromium 在 1440 和 880 像素下对四个条目复核链接与定位。DSH 只读观察与审计共用事件出处解析，应用分发验证读取已冻结文书且不写存档。真实模型与 AFSIM 执行不计入本次验收。证据见 `.cache/qa/armistice-archive-final-20261124-FoUYHQ`。

懋功会师档案补核五条出处，分列达维先头会师、懋功主力到达、班佑分批到达和两次巴西会议。全目录仍为 414 条记录、158 条已有结构化关联，256 条未关联，其中 159 条有出处定位、97 条待补。回放搜索覆盖来源编号、机构、标题和页码或条款定位，支持全角字符和空格差异。69 项定向回归、前端类型检查和隔离构建通过。Chromium 在 1440 和 880 像素下核对两个档案共 12 次出处查询与预览，写入请求和页面异常均为零。懋功纯史料模式 22 帧全部通过并从磁盘恢复末条。证据见 `.cache/qa/archive-citation-search-20261124-hKl59u`。

历史版本目录和结构审计统一按数字版本号排序。目标资料的引文必须有同版来源摘要和非空出处，缺失时返回明确错误并计入结构健康检查。第二次长沙会战三个版本分别按 5、5、6 帧完成纯史料浏览与磁盘恢复，`1.0.0` 继续显示原勘误提示，后两版分别核对各自的初态摘要。61 项回归通过，结构审计覆盖 45 场、136 份版本、530 个版本内阶段，现有模板无意外异常，最新注册窗口无来源版本滞后。证据见 `.cache/qa/archive-version-integrity-20261124-AkpMse`。

11 月 25 日补齐目标资料版本登记的校验。缺失版本、错配摘要、损坏阶段条目和无效的缺载说明计入结构异常。正常未登记资料的阶段保留空结果，第二次长沙 `1.0.0` 保留原勘误提示。周期探针将版本绑定或模板异常列入发布阻断原因。**23 项相关回归及 3 项发布门禁检查通过**。实仓只读审计覆盖 45 档、273 个版本、899 个版本内阶段及 34 个窗口版本，意外异常和最新窗口版本滞后均为零。证据见 `.cache/qa/objective-registry-integrity-20261125/`。

历史编制页可展开查看本版登记的直属下级、覆盖声明及出处。名单筛选只改变外层显示，直属下级仍依据整份冻结档案。结构审计逐一核对 136 份档案版本的 2,013 条直属登记。45 份最新档案中有 202 条可核对的父级记录，104 条未声明覆盖，51 条待核，47 条声明部分覆盖，0 条声明完整。Chromium 在 1440 和 880 像素下验证万家岭 `1.0.0` 和 `2.3.0` 的覆盖状态、键盘展开、名单筛选及出处；页面异常、写入请求和存档变更均为零。47 项定向回归、前端类型检查及隔离构建通过。证据见 `.cache/qa/archive-roster-coverage-20261124-XAMlYy`。

11 月 25 日修复已有覆盖声明、但无直属名单的上级条目被筛选遗漏的问题。45 档最新版本中，195 条上级编制有直属名单，202 条符合覆盖筛选。新增纳入的 7 条来自懋功和三大主力会师档案。详情明确显示名单缺载、余部未知及覆盖声明出处。只读接口同时提供两个口径，原直属名单计数保持兼容。**102 项相关回归、前端类型检查及隔离生产构建通过**。Chromium 在 1440、390 和 880 像素下通过筛选、键盘展开、缺载提示和旧版覆盖检查，页面异常、写入请求及存档变更均为零。证据见 `.cache/qa/archive-coverage-filter-20261125/`。

史料只读预览可打开本条具名单位的档案详情。详情从冻结档案读取身份与出处，从预览条目读取投入范围；切换条目时清除上条的选中单位。万家岭 `2.3.0` 在两条记录中核对同一单位的仅关联参考和部分部队两种标注，`1.1.0` 核对旧条目的具名但范围缺载。Chromium 在 1440 和 880 像素下共完成六次查阅，键盘焦点、返回位置、零写入及磁盘文件摘要一致通过。68 项定向回归、2 项界面合同、前端类型检查和隔离构建通过。证据见 `.cache/qa/archive-preview-unit-20261124-aaTLb7`。

纯史料预览直接读取冻结条目和日期关系。来源包、历史初态摘要、阶段和所选版本继续校验。45 份最新档案的 414 条预览与完整帧路径的返回内容逐项相等，两份早期测试存档冷读取一致。服务端单进程交替对照的中位耗时为武汉 72.91→22.01 毫秒、万家岭 43.91→16.00 毫秒、湘江 34.80→12.40 毫秒，每条路径各 15 次采样。102 项回归和四次浏览器单位预览通过，测试存档无写入。证据见 `.cache/qa/archive-preview-readpath-20261124-MVJfji`。

DSH 史料编制分页的 `view_version` 绑定冻结档案、当前条目和查询条件，续页及单条详情返回各自所需参数。外层单位和史料名录沿同一筛选和页边界，切换已读条目后拒绝使用旧参数。在本地 Native 应用分发核对 45 份最新档案、185 页、671 条登记，所有单位条目均可不重不漏读取。82 次切换条目后的旧请求均明确拒绝，96 项回归及插件参数校验通过。证据见 `.cache/qa/archive-roster-page-20261124-1MNpNI`。

隔离真实 DSH 会话在《朝鲜停战协定》条目实际读取两页，按首屏返回的完整参数续页，两次返回同一档案版本与游标。模型正确区分签署与生效时间并引用第 12、63 款。会话保持只读，无战局文件写入。证据见 `.cache/qa/live-readonly-archive-20261124-tIgkm8/result.json`。

全面反攻与受降档案 `AJ20-reception/1.3.0` 增补复电、芷江洽降、受降区划及广州、汕头受降五条文书史料。前端、回放和审计保留该版本的来源与逐条定位。默认版本仍为 1.0.0，1.2.0 的七条史料和冻结摘要与此前证据一致，新版十二条全部逐帧读取并恢复末帧。45 场最新档案共 419 条，其中 158 条绑定来源操作，5 条为本轮登记的文书史料，256 条仍待关联，其中 97 条待补出处定位。81 项回归、生成资料一致性、前端类型检查及隔离构建通过。Chromium 在 1440 和 880 像素下按出处定位预览五条文书，十次均通过，浏览器无写入请求及页面异常。受降档案验证使用纯史料路径，存档为隔离测试存档。证据见 `.cache/qa/reception-archive-version-20261124-SFg0Vf`。

DSH 原生 `retrieve_history(kind="documents")` 支持跨条目检索当前固定版本的文书并返回出处编号、链接与定位。同一档案翻帧后可继续分页，换版或更改检索范围会拒绝旧续页参数，旧版空结果不会回退到实时语料。45 份最新档案经 Native 应用分发核对 47 页，五份已登记文书无遗漏，全程未改变冻结资料或游标。93 项定向回归、6 项离线上下文检查及插件语法检查通过。真实 DSH 的显式两页测试通过，另一次自然语言提问主动选中该检索工具，正确返回广州与汕头受降的日期和出处编号。两个隔离会话均无战局文件写入。证据见 `.cache/qa/archive-document-native-20261124-NS8mzz` 和 `.cache/qa/archive-document-question-20261124-bwnYar`。

受降档案 `AJ20-reception/1.4.0` 与夏季反击总档案 `KW09-summer1953/1.3.0` 把七条既有广播、签署、遣返及生效记录登记为可检索文书。登记采用原条目摘要，正文、精度、出处和同日顺序逐项相等。原条目变更或重复时明确拒绝新建来源快照，已冻结回放仍可读。45 场最新档案共 419 条，158 条关联来源操作，12 条登记为文书，249 条仍待关联，97 条仍待补出处定位。85 项定向回归通过。两份档案的新旧四版共 40 帧经纯史料 API 逐帧检查、读到末帧并从磁盘恢复，两档案此前各版本的来源包摘要一致。真实 DSH 自行选择文书检索并正确给出停战协定签署和生效时间及第 12、63 款，无战局文件写入。证据见 `.cache/qa/archive-document-labels-20261124-0sx7hD`。

回放新建优先读取按版本登记的封存来源包。45 份档案、139 个版本全部登记，去重为 105 份来源包，含索引约 2.08 MB。在禁用当前资料目录及地名目录时逐版打开，初态、来源包和回放摘要与封存前全部相同，首末帧一致。受降、停战和懋功的纯史料 API 共 42 帧正常浏览至末帧并冷恢复，DSH 与 AFSIM 调用均为零。封存索引或来源包缺失、内容被改写以及初态摘要不匹配时明确拒绝，编辑目录中的重复条目也无法生成新封存包。121 项定向回归及 `python tools/freeze_replay_sources.py --check` 通过。隔离试验复核新版可登记编辑修订，旧版本的包保持一致，重复登记无变化。证据见 `.cache/qa/frozen-source-catalog-20261124-ECYpzO`。

长征三份档案追加来源版本。强渡乌江 `1.1.2` 补猴场会议报告制度的出处，四渡赤水 `1.2.0` 分列遵义会议委托起草、2 月 5 日常委分工和 2 月 8 日通过决议，红二十五军长征 `1.2.0` 补何家冲出发出处，并分列永坪的抵达、会合、合编决定与庆祝。亲历回忆按原页署名登记为陈鹤桥，保留后出叙述对会合和合编日期的不同口径。原 139 个封存登记的初态与源包摘要保持一致。全目录现有 142 个版本、422 条记录，待补出处定位由 97 条减至 95 条。102 项定向回归与生成一致性通过，禁用当前资料及地名目录后，三个新版共 38 帧浏览至末帧并冷恢复。真实 DSH 核对陈鹤桥署名及 17 日、18 日的不同事项，无战局文件写入。证据见 `.cache/qa/long-march-archival-evidence-20261124-6MaFFS`。

全目录封存回放验收通过。45 个最新档案的 422 帧逐条提交，各预览一次相邻条目。预览响应与封存来源一致，已保存位置及文件属性无变化。45 场均通过中途与末帧磁盘恢复，末帧拒绝再推进并保持检查点字节。各档案版本、帧数与源包摘要和独立目录审计一致。全程无 DSH、AFSIM、编辑资料或当前地名目录调用，串行案例合计 401.17 秒。另以两个不同的 Python 进程验证两份存档从第 2 条记录恢复至末帧，恢复时关闭安装版封存索引与编辑资料读取。81 项定向回归通过；缺少封存登记但编辑资料仍可用时，周期探针和发布就绪报告均为 `attention`。证据见 `.cache/qa/sealed-reader-full-catalog-20261124-tLmk5z`。

长平之战 `CP01-changping/1.2.0` 给原十条回放逐条补入《史记》卷七十三、卷八十一的链接与段落定位，新增一条战后统计口径说明。新版保留缺粮“四十六日”和“四十余日”两种原文精度，战后数字保持文献叙述。默认版本仍为 1.0.0，原 142 个封存登记摘要一致。新版 12 帧与 12 次预览经独立纯史料 API 验收，通过中途及末帧恢复。其余 44 场与先前全目录验收的源包、回放摘要和帧数逐场一致。当前目录共 143 个版本、109 个来源包、423 帧，20 个档案合计 85 条待补出处定位。69 项定向回归和封存一致性校验通过。证据见 `.cache/qa/changping-archive-20261124-uU56UP`。

嘉陵江战役 `LM10-jialing/1.2.0` 给 7 条既有回放补齐《中国国防报》的版次和段落定位，新增 1935 年 4 月 10 日《红星》报第 14 期刊载捷报。同日战事与刊载并列，均维持日级精度。刊号与日期核自院方展项说明，影像正文待校读。 [《中国国防报》战史回顾](https://www.81.cn/js_208592/jdt_208593/16209692.html) · [中央党史和文献研究院展项](https://www.dswxyjy.org.cn/GB/427277/462086/index.html)

DSH 文书检索保留来源证据类型和原件查阅标记，返回结果保持只读。新版 9 帧和 9 次预览均通过，中途及末帧可恢复。70 项定向回归、长征生成资料与封存校验通过，143 个既有登记的摘要一致。全目录现有 144 个版本、110 个来源包、424 帧及 13 条文书，19 个档案合计 78 条待补出处。证据见 `.cache/qa/jialing-archive-20261124-bmVWRS`。

乌蒙山回旋战 `LM12-wumeng/1.2.0` 补齐 6 条回放的逐项出处，分列 3 月 28 日红二军团、29 日红六军团的到达记载，以及 30 日的后续盘县会议。档案名称仍采用 2 月 27 日至 3 月 28 日，来源说明同时呈现 3 月 2 日至 29 日口径。新版 9 帧与 9 次预览通过纯史料 API 验收，中途及末帧可恢复。71 项定向回归、长征生成资料检查和封存校验通过，144 个既有版本登记摘要一致。 [《六盘水市大事记》第49页](https://dag.gzlps.gov.cn/ztzl/cqjd/202106/P020210624541937450441.pdf) · [文化和旅游部盘县会议专题](https://zhuanti.mct.gov.cn/history_detail/773.html) · [中央党史和文献研究院专题图集](https://www.dswxyjy.org.cn/GB/427277/462086/index.html)

历史面板增加可展开的“史料异文与缺载”。隔离生产构建在 Chromium 的 1440 和 880 像素宽度验证了键盘展开、3 月 29 日只读预览及返回已保存位置，另核对旧版仍显示其本身的资料说明。三次浏览无接口写请求或页面异常，隔离存档摘要一致。前端类型检查与生产构建通过。当前 45 个档案共 145 个版本、111 个来源包及 426 帧，18 个档案合计 72 条待补出处。证据见 `.cache/qa/wumeng-archive-20261124-A7xvZt`。

金沙江两份历史档案均追加 `1.2.0`。1935 年档案补齐 5 条既有出处，按第十二册刊本登记 5 月 2 日的计划电报和 5 日的军委纵队进度电报。5 月 9 日保留为皎平渡主力阶段的回顾记载。1936 年档案补齐 4 条出处，分列 25 日前卫抵达、26 日主力渡运、27 日主力过江及 28 日后卫续渡，并保留纪念馆介绍所记 27 日全部渡毕。 [文献选编第十二册](https://www.openstax.marxists.info/chinese/pdf/ccp/3/12.pdf) · [1935 年云南党史回顾](https://www.ynds.yn.gov.cn/html/2025/zhongyanghongjunqiaodujinshajiang_0428/1002831.html) · [1936 年经过回顾](https://m.yunnan.cn/system/2021/10/26/031732989.shtml) · [丽江纪念馆资料](https://www.ynds.yn.gov.cn/html/hongseyinji/2023/12/3/4ebe0df8-f81d-4dac-8cb7-3e7835414254.html)

两份新版合计 13 帧、13 次预览，均通过中途和末帧磁盘恢复。72 项定向回归、长征生成资料和封存校验通过，145 个既有登记摘要一致。前端显示“文书史料”和“原件待核”。隔离构建在 1440 和 880 像素下完成四次浏览器预览，日期、引用和文书范围区分正确，接口写请求及页面异常均为零。现有 147 个封存版本、113 个来源包、428 帧和 15 条可检索文书，16 个档案合计 63 条待补出处。证据见 `.cache/qa/jinsha-archives-20261124-LxvCsv`。

百丈关和直罗镇分别追加 `1.2.0`，共补齐 10 条回放的出处。百丈关分别保留 21 日撤出、同日黑竹关前锋后撤、战至 21 日主要阵地仍守，以及 19—25 日的地区综述。直罗镇区分 23 日午夜至 24 日上午的镇内收束、21—26 日的较宽综述和 30 日总结报告刊本。战报所载范围各自保留，报告原件待核。 [百丈关地方战史](https://news.rednet.cn/c/2014/12/02/4066470.htm) · [金昭典回忆](https://hajnd.org.cn/Item/1015_3.aspx) · [百丈关地区综述](https://www.81.cn/yw_208727/16343466.html) · [直罗镇战史回顾](https://www.cac.gov.cn/2016-08/22/c_1119432539.htm) · [直罗镇较宽综述](https://dangshi.people.com.cn/n1/2022/0117/c436975-32332657.html) · [总结报告刊本](https://www.99csw.com/book/608/18956.htm)

两份新版分别完成 6 帧和 8 帧回放、逐帧预览及中途和末帧恢复。73 项定向回归、长征生成资料和封存校验通过，147 个既有登记摘要一致。在 1440 和 880 像素下完成四次隔离浏览器预览并返回已保存位置，页面异常与接口写请求均为零，隔离存档摘要一致。现有 149 个封存版本、115 个来源包、430 帧及 16 条可检索文书，14 个档案共 53 条待补出处。证据见 `.cache/qa/baizhang-zhiluo-archives-20261124-StxX8I`。

红二十五军长征与甘孜至三大主力会师追加 `1.3.0`。前者补四条出处，将独树镇地方回顾的约 13 时标为先头到达记述。庾家河 12 月 10 日会议与同日落款的《什么是红军》传单分列。后者补岷洮西战役综述出处，新增 9 月 1 日哈达铺到达及 7 月 23 日张子意过草地日记。文书依据公开馆藏著录与引录，原件影像正文待校读。 [南阳独树镇回顾](https://www.nydi.gov.cn/sitesources/nysjwjw/page_pc/qlnyjsjxs/ljwhzpzb/article1f8e52a52e44457f936069efc3b3ea2e.html) · [湖北省档案馆传单展项](https://www.hbda.gov.cn/info/3547.jspx) · [哈达铺到达回顾](https://dangshi.people.com.cn/n1/2016/1020/c85037-28794827.html) · [张子意日记馆藏介绍](https://www.12371.gov.cn/web/article/1438665470022258688/web/content_1438665470022258688.html)

两份新档共 33 帧和 33 次预览，均通过中途及末帧恢复。75 项定向回归、长征资料生成和封存校验通过，149 个既有登记摘要一致。1440 和 880 像素下的四次浏览器预览没有接口写请求或页面异常，隔离存档摘要一致。目录审计和周期探针单列未关联事件中缺出处定位的数量。当前 151 个封存版本、117 个来源包、433 帧及 18 条文书，12 个档案中有 48 条待补出处。证据见 `.cache/qa/red25-reunion-archives-20261124-0dW3bw`。

四渡赤水 `LM03-chishui/1.3.0`、大渡河与泸定桥 `LM05-dadu/1.2.0`、包座 `LM07-baozuo/1.2.0` 合计补齐 10 条既有回放的出处定位。大渡河档案分列 5 月 26 日电报刊本与同日到达回顾，电报原件待核。包座保留 8 月 24 日深夜与 25 日的指令记载差异，并区分 8 月 31 日晚达金寺与 9 月 1 日凌晨的收束记录。 [四渡赤水回顾](https://www.mod.gov.cn/gfbw/gfjy_index/js_214151/4849498.html) · [大渡河战史](https://www.mod.gov.cn/gfbw/gfjy_index/js_214151/4850116.html) · [电报公开刊本](https://www.openstax.marxists.info/chinese/pdf/ccp/3/12.pdf) · [若尔盖县遗址资料](https://www.ruoergai.gov.cn/regxrmzf/c105376/202303/f66ee6ab86f044019bfbc9170a6fe707.shtml) · [包座战史回顾](https://www.81.cn/yw_208727/16491657.html)

三份新档全部 27 帧、27 次只读预览和中途及末帧冷恢复通过。77 项定向回归、长征资料生成和封存校验通过，151 个既有登记摘要一致。880 和 1440 像素下完成四次隔离浏览器预览，无接口写请求或页面异常，存档摘要一致。45 个最新档案的版本、帧数和来源摘要与分批验收证据全部相符。目录现有 154 个封存版本、120 个来源包、434 帧及 19 条文书。长征 15 个档案的未关联事件均有出处定位，剩余 38 条出处缺口分布于 9 个抗美援朝档案。证据见 `.cache/qa/chishui-dadu-baozuo-20261124-J7dfIy`。

抗美援朝第一至第三次战役分别追加 `1.2.0`，补齐 12 条回放的逐条出处。第一次区分 11 月 5 日西线收束与 7 日东线撤出，第二次区分 11 月 6 日前奏与 7 日战役起算、12 月 24 日兴南撤离与全战役结束，第三次保留英方团史 1 月 4 日单营损失初报及后续归队。 [第一次战役央视回顾](https://www.81.mil.cn/2022zt/2020-10/16/content_10205045.htm) · [第二次战役综述](https://www.gfbzb.gov.cn/zbbm/gfzs/201403/20140314/819925728.html) · [美海军编年](https://www.history.navy.mil/research/library/online-reading-room/title-list-alphabetically/k/korean-war-chronology/june-dec-1950.html) · [英国团史摘录](https://www.royal-irish.org/stories/battle-of-chaegunghyon-happy-valley)

新增出处测试先复现三个档案各缺 4 条，修订后 92 项定向回归通过。三档共 17 帧和 17 次只读预览通过，中途及末帧均可冷恢复，未调用 DSH 或 AFSIM。隔离前端在 880 和 1440 像素下完成三次预览并确认出处链接，无接口写请求或页面异常，存档摘要一致。154 个既有封存登记摘要一致，其余 42 个档案最新来源包摘要一致。封存总量为 157 个版本、123 个来源包，434 帧与 19 条文书总量不变，6 个档案仍有 26 条出处定位缺口。证据见 `.cache/qa/korean-early-source-review-20261124-FwOyHu`。

第四次 `KW04-fourth/1.2.0`、第五次 `KW05-fifth/2.3.0` 和夏秋季防御战役 `KW06-autumn1951/1.2.0` 共补齐 15 条出处。砥平里日期依据 1951 年军史年表，并标出美陆军纪念报道的年份笔误。第五次战役保留 4 月 29 日主力停止进攻与 30 日汉城以北战况两个记录，分别标注第 180 师损失和第 63 军铁原阻击出处。夏秋季防御将 10 月 5 日文登里和 13 日金城方向纳入上中旬的范围。 [美陆军军史年表](https://history.army.mil/portals/143/Images/Publications/catalog/19-4.pdf) · [美陆军纪念报道](https://www.army.mil/article/82510/) · [第五次战役战史](https://www.81.cn/2014zyjls/2014-03/26/content_5827961_2.htm) · [铁原阻击战](https://www.81.cn/yljnt_208627/lsda_208656/16329938.html) · [夏秋季防御战役分区记载](https://news.sina.com.cn/world/2000-06-20/99214.html)

三档共 27 帧和 27 次只读 API 预览，中途及末帧冷恢复通过。隔离前端三次预览均显示相关出处，可回到保存位置，页面异常和接口写请求均为零。107 项定向回归及 5 项全目录初态和目标版本校验通过，后者包含第二次长沙会战 `1.1.0` 的旧版来源回归。157 个既有封存登记及其余 42 个档案的最新来源包摘要一致。现有 160 个封存版本、126 个来源包、434 帧和 19 条文书，仍有 3 个抗美援朝档案共 11 条出处待补。证据见 `.cache/qa/korean-mid-source-review-20261124-7xDBbb`。

秋季战术反击 `KW07-counter1952/1.2.0`、上甘岭 `KW08-sangganling/1.2.0`、夏季反击含金城 `KW09-summer1953/1.4.0` 补齐最后 11 条回放出处。板门店 10 月 8 日休会按公布电报登记为文书，保留日级精度；上甘岭分列 10 月 30 日反击与 11 月 1 日接防记载；金城分别采用中方 7 月 13 日 21 时和美方入夜后的叙述精度。夏季反击四条既有文书逐项比对一致。 [秋季反击大事记](https://news.12371.cn/2014/10/23/ARTI1414067487798260.shtml) · [第286号电报刊本](https://history.state.gov/historicaldocuments/frus1952-54v15p1/d286) · [向守志回顾](https://dangshi.people.com.cn/n/2014/0909/c85037-25625008.html) · [李德生战史回顾](https://dangshi.people.com.cn/n1/2018/0408/c85037-29911025.html) · [金城战役中方战史](https://www.mod.gov.cn/gfbw/gfjy_index/16235847.html) · [美陆军军史第21章](https://webdoc.sub.gwdg.de/ebook/p/2005/CMH_2/www.army.mil/cmh-pg/books/korea/truce/ch21.htm)

封存工具直接校验初态文件，发现非法的未登记版本时返回档案 ID、版本及错误原因。回归先复现旧工具漏报，修复后报出该错误，114 项定向测试通过。三档共 18 帧和 18 次只读 API 预览，中途及末帧恢复通过。隔离前端三次预览正常，休会条目显示文书与原件待核，页面异常和接口写请求均为零。160 个既有封存登记保持一致。全目录 163 个封存版本、129 个来源包、434 帧及 20 条文书的最新版本与分批验收证据匹配，缺出处定位的条目为 0。该计数衡量引文定位，完整部署和原件核验另有要求。证据见 `.cache/qa/korean-late-source-review-20261124-lp527u`。

纯史料回放的「查找史料条目」可按已关联部队或地域、文书、待关联和关联待核筛选。检索范围扩展到固定版本的具名单位和地名，列表显示档案版本、命中数和保存位置。证据类别在正文中显示中文。万家岭 `2.3.0` 和夏季反击 `1.4.0` 在 1440 和 880 像素的隔离前端通过条目分类逐项比对、按单位及地名检索、按出处检索、键盘预览和返回焦点检查。前端分类与真实 API 一致，列表无横向溢出，接口写请求和页面异常为零，测试存档摘要保持一致。TypeScript、Vite 构建、2 项界面合同及 62 项回放相关回归通过。证据及截图见 `.cache/qa/source-evidence-browser-20261124-d9b35l`。

会师档案 `LM15-reunion/1.4.0` 将七条史料摘要绑定到对应的既有具名事件，合并七组重复帧。7 月 5 日甘孜整编新增部队和地名关联。10 月 22 日将台堡会合与同日发电分别保留，会宁 7—8 日到达异文仍单列。受降档案 `AJ20-reception/1.5.0` 将 8 月 9 日声明登记为文书，8 月 23 日张家口收复关联地区参战单位，两条均保持日级精度。新增关联仅供查阅史料，阵位、人数、装备和执行参数未据此填充。 [甘孜会师史料](https://www.mod.gov.cn/gfbw/gfjy_index/jt_214147/16418520.html) · [声明刊本](https://www.dswxyjy.org.cn/n1/2025/0826/c460582-40550634.html) · [张家口地区战史](https://dangshi.people.com.cn/n1/2018/0816/c85037-30231717.html)

共 24 帧 API 回放、24 次只读预览、中途及末帧恢复、4 次隔离浏览器预览和 99 项回归通过。两系列生成资料与 165 个封存版本校验通过，163 个既有封存登记及已收录文书逐项比对一致。会师三个注册窗口各追加 `1.2.0` 以匹配新版档案，范围、单位身份与目标定义一致。全目录模板健康审计的异常数和窗口版本滞后数均为 0。最新 45 档共 427 帧，其中 160 条关联具名事件、21 条文书、246 条待关联史料。分批 API 证据与当前版本摘要全部匹配。证据见 `.cache/qa/reunion-reception-link-20261124-C9apBO`。

懋功档案 `LM06-maogong/1.3.0` 合并两组重复帧，关联 6 月 12 日达维先头部队会师、18 日机关及主力到达懋功、8 月上旬沙窝会议。组织沿革保留 8 月 5 日作出决定与 8 日正式恢复总部两个时点。6 月 28 日决定登记为文书，和 26 日会议分列。8 月 24—26 日分批到达与 27 日巴西方向的记载分别保留。部队引用和地名仍为史料范围，位置、人数和装备未由此填充。 [会师大事记](https://cpc.people.com.cn/GB/64162/64164/4415983.html) · [两河口会议与决定日期](https://www.dswxyjy.org.cn/GB/434461/434467/434691/index.html) · [决定刊本](https://www.openstax.marxists.info/chinese/pdf/ccp/2/1-10a.pdf) · [沙窝会议与总部沿革](https://dangshi.people.com.cn/n/2015/0225/c85037-26595445.html)

目录审计按明确单日列出同日未关联条目及已关联帧，保留各自的序号与日期标签，供核对而不改变封存内容。发现 15 档 22 条候选，已涵盖同日独立事件的回归。懋功 20 帧及 20 次只读 API 预览、中途和末帧恢复、4 次隔离浏览器预览和 124 项定向回归通过。165 个既有封存登记及其余 44 个最新档案源包摘要一致。过草地窗口追加 `1.2.0` 对齐史料版本，范围和目标保持一致。全目录模板健康审计通过，窗口版本滞后为 0。最新全目录共 425 帧，163 条绑定、22 条文书、240 条待关联，缺出处定位为 0。证据见 `.cache/qa/maogong-record-review-20261124-E4lFt4`。

历史编制面板新增只读「史料数值」。默认浏览所选阶段，也可查看全档。每条显示统计口径、日期、数量关系和单位，展开查看统计对象、关联单位、核验范围及出处。湘江 `1.7.0`、万家岭 `2.3.0`、第五次战役 `2.3.0` 共 47 条逐项与冻结快照比对通过。湘江同源的当日现有人数、拟补充人数、含拟补充合计分别显示，旧版万家岭 `1.3.0` 显示缺载状态。1440 和 880 像素的隔离浏览器检查覆盖阶段切换、全档浏览、键盘展开和出处链接，无页面异常、横向溢出或 API 写请求，隔离存档摘要一致。TypeScript、Vite 构建以及 94 项定向回归通过。机构和部队仍以史料身份保留，未载的本帧人数和部署显示未知。证据及截图见 `.cache/qa/historical-measurements-roster-20261124-jpOq0V`。

红二十五军长征 `LM09-red25/1.4.0` 分列何家冲出发时 2980 余人与 2900 余人的两种记载，抵达陕北时 3400 余人单列为期间概数。红二、六军团抢渡金沙江 `LM13-jinsha1936/1.3.0` 登记各渡口累计完成人数约 1.8 万，红 12 团首夜实到继续显示未知。本次核读取自此前保存的公开网页全文，原始名册和分渡口登记待核。[人民政协报转载](https://www.hljzx.gov.cn/contents/68/14160.html) · [国家文物局综述](http://www.ncha.gov.cn/art/2026/8/10/art_2868_204248.html) · [文旅头条石鼓渡口报道](http://m.wenlvnews.com/p/527691.html)

两个新增用例先复现旧资料缺项，补档后 102 项历史相关回归、前端类型检查和隔离构建通过。两档合计 19 帧逐条 API 回放、19 次只读预览及中途和末帧恢复通过。Chromium 在 1440 和 880 像素下核对新版的数字、日期精度、统计范围、出处与两个旧版的缺载状态。无接口写请求或页面异常，隔离存档摘要一致。166 个既有封存登记保持一致。目录共 168 个版本、132 份来源包、425 条回放记录和 51 条分范围数值，模板审计异常和窗口绑定滞后均为 0。证据见 `.cache/qa/long-march-scope-counts-20261124-KdGMCK`。

懋功档案 `LM06-maogong/1.4.0` 登记红一、四方面军会师后总兵力十余万。会师档案 `LM15-reunion/1.5.0` 登记新华社回顾所报抵达同心城时三军三万余人，保留会宁和将台堡分别到场人数的缺载状态。公开回顾的留存正文已核读，原始点名册待核。长征教学资料卡同步核正以上两项和何家冲出发、石鼓渡江累计数的出处定位。[静宁县县志办](https://www.gsjn.gov.cn/zjjn/jnfz/art/2022/art_f50ab4aff934446c8967070a69859278.html) · [新华社会师全纪录](https://www.cac.gov.cn/2016-08/22/c_1119432029.htm)

两份新版本共 32 帧 API 回放、32 次只读预览及中途与末帧恢复通过。四个已注册窗口追加 1.3.0，人数条目仅在全档资料阶段可见。Chromium 宽窄屏对照两份新旧档案，出处可读，页面异常和接口写请求为零，隔离存档摘要一致。99 项定向回归及长征生成资料一致性检查通过。既有 168 个封存登记及目标绑定一致。证据见 `.cache/qa/reunion-statistics-20261124-koi84dof`。

逐场资料补全清单新增 `figure-review.csv`。按档案比较当前教学资料卡和最新封存包的数字记录，保留统计范围、原文口径、逐来源定位及引用链接。未知值在导出中保持 `null`，来源冲突沿用登记标签。审计发现何家冲出发及石鼓渡江累计两条记录的出处有版本差，追加 `LM09-red25/1.5.0`、`LM13-jinsha1936/1.4.0` 后两处资料目录一致；两份新包的差异限于数字表和摘要，既有 170 个封存登记及目标绑定一致。

全目录 45 个档案中，35 个提供 125 条数字表记录，91 条有数，34 条明确缺载。22 条有数记录缺至少一条出处定位，分布于 10 个长征档案。两份新版共 19 帧 API 回放和 19 次只读预览，中途及末帧恢复均已核对。45 项定向回归、长征生成资料和封存校验通过。证据见 `.cache/qa/historical-figure-review-20261124-XQKU2l`。

核读留存的公开正文，补齐 10 个长征档案中 21 条已有数字的逐项出处，另登记直罗镇战史两篇所载的 5300 余人与 5000 余人。包座的汇总与分项分别列示，四渡赤水的遵义阶段和较长统计范围分别列示。百丈关交通队个人回忆的原引用网页未能访问，保留待核标记。45 档合计 126 条数字表记录，92 条有数、34 条缺载；有数记录中剩 1 条缺逐项出处。[四渡赤水战史](http://www.mod.gov.cn/gfbw/gfjy_index/js_214151/4849498.html) · [包座战史及分项](http://www.81.cn/yw_208727/16491657.html) · [军史汇编](http://www.81.cn/yw_208727/16343466.html) · [直罗镇战役简史](https://www.81.cn/2018byzt/2018-07/31/content_8100125.htm)

10 个新封存版本共 86 帧 API 回放和 86 次只读预览通过，各档案均通过中途和末帧磁盘恢复。新增封存包仅数字表和摘要有变化，既有 172 个封存登记及目标绑定逐项一致。78 项定向回归、长征生成资料和封存校验通过。证据见 `.cache/qa/long-march-figure-locators-20261124-c6cskicc`。

「史料事件与来源」面板新增可折叠的「史料统计」。直接从存档的固定回放记录读取数值、口径、证据状态、出处位置与链接。旧档缺少逐条出处时可见缺载提示。直罗镇两版分列记载、百丈关待核条目、乌江限定范围零值与缺载、第五次战役空数字表共五个隔离案例通过。Chromium 覆盖 1440、880、390 像素，核对逐条内容、键盘展开、只读预览及返回焦点。无横向溢出、页面异常或接口写请求，测试存档摘要一致。前端类型检查、隔离生产构建、3 项界面合同和 72 项历史回归通过。证据和截图见 `.cache/qa/replay-figure-citations-20261124-dYL1HK/final`。

DSH 史料讲解的现有 `retrieve_history` 工具新增 `kind=figures`。历史战役回溯按当前封存版本分页读取全档数字表，保留原值、限定词、统计范围、证据状态及对应出处。页参数绑定档案摘要和筛选条件，切换同档案的回放条目后仍可续页。开放推演拒绝此入口。全目录 45 档通过 52 次分页核对，覆盖 126 条记录、34 个空值和 1 个有来源的限定范围零值。89 项定向回归和插件语法检查通过。在隔离 Cordis 测试上下文中加载实际 JavaScript 插件，经本地 HTTP 工具桥核对直罗镇两个并列值、续页和开放模式拒绝，回放状态摘要一致。本次未调用真实语言模型。证据见 `.cache/qa/dsh-archive-figures-20261124-Fk4R6K`。

局域网 vLLM 通过真实 DSH Native 运行三项史料数字问答，模型为 `qwen3.8-flash-next-iq3_s`，思考强度为中。直罗镇 1.3.0 原样续页，返回 5300 余、5000 余及各自统计范围与出处位置；1.2.0 只返回该版本收录的数值。乌江 1.1.2 正确区分限定范围零值和全战役合计缺载。三个结构化问答均正常完成，回放状态一致，无战局存档写入。耗时分别约 6.9、7.6、10.5 秒。证据见 `.cache/qa/dsh-live-figure-review-20261124-hw6TYM/result.json`。

应用入口复核中，直罗镇 1.3.0 经正常创建、初始化和问答 API 三次请求均返回 200。问答实际调用两页封存数字表，返回并列记录及各自来源。战局、游标、回放轨迹和磁盘恢复逐项一致。初始化及问答合计约 41.6 秒。首次验收脚本误从公开响应取内部轨迹字段，保留该次记录；复验改为对照内存与磁盘解码后的轨迹。最终证据见 `.cache/qa/dsh-live-figure-review-20261124-hw6TYM/application-final/result.json`。该测试验收结构化史料问答和存档一致性。

真实 DSH 自由讲解覆盖直罗镇新旧版、乌江、百丈关和红二十五军。相同五个问题在首轮指引调整前后共调用工具 35 次和 24 次。初测发现乌江标题直接判定非零，尽管正文登记全役合计缺载。增加标题、首句和结论的明确约束后，以原问题及从八人遇难反推全役的问法复核，均先说明全役合计缺载并分别引用局部证据。直罗镇旧版可区分数字表条目和注释异文，百丈关回忆维持待核且出处位置缺载。各批问答均保持战局、游标和原对局文件。结果见 `.cache/qa/dsh-natural-archive-20261124-ESC5s2`。

红二十五军讲解初测曾从仅有下界的概数引申净人数变化，并把三个统计条目称为三份来源。补充口径约束后的复验保留 2980 余、2900 余、3400 余三个条目，识别两个不同来源，明确无法由这些下界计算净变化或补员人数。90 项定向回归通过。此次实测评价上述问答的指定事实和引文边界，未认证一般自由讲解的逐句准确性。末轮证据见 `.cache/qa/dsh-natural-archive-20261124-ESC5s2/source-count/result.json`。

逐场过程审计复核 15 个档案的 22 条同日候选。8 条为不同环节，14 条的范围或时间精度不同，保留各自出处。审计现并列显示两侧文本、出处、复核理由，按候选帧、相关帧和已绑定操作的摘要匹配。一侧证据更新时旧结论在审计中列为待重新核对。全目录 45 个回放包摘要、163 条关联和 240 条待关联统计在复核前后逐项相同。76 项定向回归和 182 个封存版本校验通过。证据见 `.cache/qa/same-day-archive-review-20261124-mTWxdr/after.json`。

受降总览 `AJ20-reception/1.6.0` 根据已封存的国家档案局展项著录登记 8 月 26 日所列 16 个受降区和 100 处缴械点。这两项登记的是安排数量，各地办理完成情况需查地方记录。源页本轮无法重新访问，沿用既有展项定位和未核原件状态。数字与文书的关联随档案版本封存，关联不存在或不唯一时拒绝加载。旧版和新版的事件及部队参考逐项一致。[国家档案局展项](https://www.saac.gov.cn/zt/2014-08/25/content_63687.htm)

92 项定向回归、抗日战争生成资料、183 个封存版本、前端类型与构建通过。新版 12 条 API 回放、12 次只读预览及中途和末帧恢复通过。Chromium 在 1440、390 像素宽度通过两个数字分别打开同一文书并返回焦点，880 像素下验证旧版，页面异常、横向溢出和接口写请求为零。真实 DSH 用数字表的关联 ID 读取对应文书，核对日期、出处及两个安排数量，实际完成数返回空值。全目录 128 条数字表记录和编辑资料逐项一致，182 个既有封存登记一致。证据见 `.cache/qa/reception-figure-docs-20261124-5BONHA`。

新建历史回溯要求所选版本已有封存登记。回归从隔离索引移除万家岭 `1.1.0`，同时保留旧版登记。纯史料、DSH 讲解及 AFSIM 回溯三种建局请求均返回 422，错误包含具体版本，未组装实时资料、查询计算引擎或写入存档。已有 `1.0.0` 存档在封存索引和编辑资料不可用时，仍可从内嵌快照恢复、预览与续读。

94 项定向回归及发布边界检查通过。发布探针能报告缺失封存登记的战役及版本。在禁用编辑资料的条件下，45 个档案的 183 个版本全部读取到对应封存包。第二次长沙会战 `1.2.0` 的 6 帧、6 次只读预览、中途和末帧恢复通过。证据见 `.cache/qa/replay-seal-admission-20261124-oj9rhD`。

强渡乌江 `1.1.3` 登记猴场会议报告制度记载，保留 1934 年 12 月 31 日至 1935 年 1 月 1 日的跨日时段。四渡赤水 `1.4.1` 登记公开党史所记 1935 年 2 月 8 日通过遵义会议决议的条目，保留 1 月委托起草记录的独立日期。两条沿用已核可定位的公开出处，原件仍待核，本轮源站未能重新访问。数据校验允许对既有帧按原摘要登记文书，保留原序。插入新帧仍要求日期分组。懋功编辑资料卡补列六项先前已逐条使用的出处。

123 项定向回归及全目录封存校验通过。两个新版合计 25 帧回放、25 次只读预览、中途与末帧恢复均通过。真实 DSH 检索四渡赤水封存文书，区分委托起草月份与通过日期，并返回相应出处编号和原件待核状态。183 个既有封存登记及其目标绑定一致。全目录 425 帧中有 163 条关联来源操作、24 条文书、238 条待关联，待关联条目的出处定位缺口为零。证据见 `.cache/qa/long-march-decision-docs-20261124-6n6TQt`。

DSH 现有史料工具新增 `retrieve_history(kind="events")`。历史战役回溯可跨条目查询当前封存档案，按日期、正文、出处或具名关联筛选。结果保留日期精度、出处和关联状态。筛选与分页绑定版本摘要，切换同档案的阅读位置后仍可续页，换版或换查询时拒绝旧分页参数。开放推演拒绝该档案入口。

124 项定向回归及插件语法检查通过。禁止读取编辑资料、实时检索和当前地名目录时，Native 工具分发对 45 个档案逐档分页核对，通过 123 页、425 条记录，涵盖 238 条未绑定记录、163 条来源关联与 24 条文书。真实 DSH 从四渡赤水 2 月 8 日条目查询 2 月 5 日记载，返回原日期精度、未绑定状态及出处，阅读位置和会话状态一致。证据见 `.cache/qa/archive-event-search-20261124-sMwttJ`。

历史回溯问答从已配对的 DSH 工具调用和结果生成「本次查阅的档案条目」。链接逐条核对封存摘要、原文、日期和精度，重复读取合并。从问答打开链接进入原有只读预览，纯史料和带讲解回溯共用同一接口。旧存档无此字段时照常显示。浏览器实测发现模型把内部游标 5 当成界面条目号，新增只读 `entry_number` 后以相同档案复验为第 6 条。回溯模式标题明确显示 DSH 讲解。

真实 DSH 通过问答 API 查阅四渡赤水第 5 条史料，正确报告保存于第 6 条。1440 与 390 像素 Chromium 从已恢复的问答按键打开该条，逐项核对出处、焦点、返回位置和界面模式。每组只发一次预览 GET，页面异常、接口写请求和横向溢出均为零，隔离存档摘要保持一致。125 项定向回归、3 项界面合同检查、前端类型检查和隔离生产构建通过。证据见 `.cache/qa/history-chat-links-20261124-xC9Ekh/final`。

11 月 25 日，事件检索补齐按关联统计编号和指标查找文书。只调用数字表的问答也可链接到该数字关联的文书。链接核对档案摘要及统计条目的编号、数值和范围。无关联、回执摘要错配或数值被改写时，保持无链接。旧版事件检索续页会提示从第一页重新开始。**117 项回归、类型检查及隔离构建通过**。Native 工具分发核对 16 组新旧版数字与文书关联，覆盖最新档案的全部 5 组。1440 和 390 像素 Chromium 使用受控问答回执及实际资料 API，通过键盘打开、返回原保存位置及按指标再次检索。两组浏览器检查均无页面异常、写入请求或存档变更。证据见 `.cache/qa/archive-figure-event-links-20261125/`。

抗美援朝九个档案追加出处编号版本。为 40 个既有来源地址补齐 77 次引用的稳定编号。同一链接在不同战役和条目沿用同一编号，各段引文仍保留原有出处位置。新档案只追加编号，原文、精度、出处位置和单位、阶段记录一致。三个同日复核条目按相同正文与范围重新绑定摘要，全部 22 项复核仍有效。185 个既有封存登记和目标绑定逐项一致，兼容版资料原表字节一致。

九个新版通过 62 帧回放、62 次只读预览及中途、末帧恢复。真实 DSH 按 `KW_NARA_ARMISTICE` 找到两条停战协定记录，正确区分签署和生效时刻。Chromium 在 1440 和 390 像素以同一编号查找并预览，接口写入、页面异常和存档变化均为零。141 项定向回归、3 项界面检查、类型检查、隔离构建和 194 个版本的封存校验通过。全目录 543 次引用的编号均已登记，12 次引用仍缺单独的段落或页码定位，按引用计量与待关联条目计量分别报告。证据见 `.cache/qa/korean-citation-ids-20261124-uTe7Rq`。

强渡大渡河与飞夺泸定桥 `1.3.1` 和腊子口 `1.1.1` 从同一公开来源的既有关联记录及数字表补齐 6 处出处定位。新增定位按原条目摘要和来源编号绑定，原条目变更、引用不唯一或已有定位时拒绝覆盖。两档旧版和兼容资料原表保持一致。源站本轮未能重新访问，四渡赤水 S07 四处、红二十五军会合 S02 一处、腊子口 S11 一处仍缺独立定位，逐项列在审计中。

143 项定向回归、长征生成一致性及 196 个封存版本校验通过。两个新版共 11 帧回放、11 次只读预览及中途和末帧恢复通过。真实 DSH 对腊子口同一条目正确区分 S14 的定位和 S11 的缺载。Chromium 在 1440、390 像素核对新版的已知及未知定位，880 像素核对旧版；页面异常和接口写请求为零，隔离存档摘要一致。前端类型与隔离构建通过。194 个既有封存登记和目标绑定逐项一致。证据见 `.cache/qa/archive-locators-20261124-nHclma`。

历史回溯中的 `get_afsim_observation` 返回直属下级覆盖状态、档案登记数和未列成员是否未知。详细查询返回已列名录、覆盖范围及出处。前端历史编制可按覆盖状态筛选已列直属下级的上级节点。统计和详情均以当前封存版本为准，人数、装备和部署事实沿用原记录。

45 个档案通过 67 页 Native 工具分发核对，共 671 个单位。195 个已列直属下级的上级中，104 个未声明、51 个待核、40 个部分覆盖。真实 DSH 读取平北军分区详情并正确给出两条已登记下级、覆盖未声明、其余成员未知。首轮脚本对回答采用了过严的字段集合断言，后对照原工具回执验证所需字段和附加名称。Chromium 脚本增加异步面板等待后，万家岭 1440/390 像素及受降档案 880 像素的筛选、详情和空结果通过。接口写请求、页面异常及存档摘要变化均为零。147 项定向回归、3 项界面检查、类型检查和隔离构建通过。证据见 `.cache/qa/archival-child-coverage-20261124-JAJ3xP`。

受降总览、冀中反扫荡、红二六军团渡金沙江、直罗镇与嘉陵江的五个新版登记 21 个上级节点的直属下级资料范围。12 个标为部分覆盖，9 个标为待核，沿用原来源包。五个新版共 40 帧回放、40 次只读预览及中途、末帧恢复通过。三组浏览器核对通过，真实 DSH 通过原生工具正确报告平北军分区登记的两支下级和其余成员未知。证据见 `.cache/qa/archival-parent-scope-20261124-UWV9su`。

四渡赤水 `1.4.2`、红二十五军长征 `1.6.1` 和腊子口 `1.1.2` 根据三篇发布机构网页的留存正文补齐 6 处逐项出处。腊子口的两个来源各自显示突破日期，追击记载的边界和档案时间范围照录。 [中国科学院化学研究所党史栏目](http://dang.ic.cas.cn/dsjc/200401/t20040129_284278.html) · [国防部《红军长征中的会师》](http://www.mod.gov.cn/gfbw/gfjy_index/js_214151/16418521.html) · [中国军网长征战史汇编](http://www.81.cn/yw_208727/16343466.html)

61 项定向回归、长征资料生成一致性和 204 个版本的封存校验通过。此前 201 个版本的封存登记和目标绑定逐项一致。三个新版共 31 帧回放、31 次只读预览及中途、末帧恢复通过。腊子口在 Chromium 的 1440、390 和 880 像素宽度下核对新旧版出处，页面异常、浏览器写入请求与存档改动均为零。45 档最新版本的 425 帧含 543 次引用，缺编号和缺逐项定位均为零，238 条史料仍待关联。证据见 `.cache/qa/archive-locator-source-check-20261124`。

金沙江 `1.3.1` 与受降总览 `1.6.2` 将既有的 4 月 29 日文献记载和 8 月 10–11 日文献合述纳入文书检索。两条为公开党史资料里的摘述，保留来源编号、定位、原件核对状态及原有日期精度。只读文书检索与事件检索均返回档案保存的证据类型。全目录仍有 425 帧，文书从 24 项增至 26 项，待关联从 238 条减至 236 条。 [云南党史网回顾](https://www.ynds.yn.gov.cn/html/2025/zhongyanghongjunqiaodujinshajiang_0428/1002831.html) · [中共中央党史和文献研究院回顾](https://www.dswxyjy.org.cn/n/2014/0821/c244520-25512949.html)

110 项定向回归、长征和抗战资料生成一致性、206 个版本的封存检查通过。两个新版共 20 帧回放、20 次只读预览及中途和末帧恢复通过。Chromium 在 1440、390 和 880 像素下通过四组新旧版文书筛选，浏览器无写入请求或页面异常，存档摘要一致。隔离 Native 工具分发的四组新旧版用例核对了证据类型、原件核对状态和轨迹引用，未调用真实模型。此前 204 个版本的封存登记及目标绑定逐项一致。证据见 `.cache/qa/archival-doc-association-20261124`。

第一次战役 `1.2.2`、平型关 `1.1.1` 和中央红军巧渡金沙江 `1.3.2` 的历史编制追加 28 条覆盖范围说明，13 条为部分覆盖，15 条待核。已列直属下级的 195 个上级中，未声明范围的由 83 个降至 55 个。三档沿用原来源包与原目标内容。7 个阶段的新旧版对照显示，第一次战役两个新版局部模板共新增 6 条余部声明要求，省略声明或将部分覆盖申报为完整均被拒绝。旧版局部合同和历史事实准入判定保持一致。

139 项定向回归和后续 1 项余部声明专项通过。三档共 22 帧回放、22 次只读预览及中途和末帧恢复通过。隔离 Native 工具分发核对 28 个上级节点的新旧版共 56 次，返回的名单、完整度与出处符合封存定义。Chromium 在 1440、390、880 像素下核对三组编制筛选和详情，页面异常、接口写入及存档变化均为零。209 个版本封存检查通过，此前 206 个版本的封存登记与目标绑定逐项一致。证据见 `.cache/qa/roster-coverage-second-batch-20261124`。

追加抗美援朝七档及抗战、长征余下十四档的 55 条覆盖说明。45 个档案最新版本的 195 个已列直属下级上级节点，均可查看覆盖范围及出处。其中 110 个为部分覆盖，85 个待核。目录新增检查会报告已列下级却未登记覆盖范围或出处的新版本。旧档案读取沿用各自版次规则。此次登记没有新增编制成员或逐单位兵额、装备和阵位。

21 个新版沿用原来源包。46 个阶段的新旧版对照保留原目标及历史准入语义，台儿庄和徐州的三个既有模板共新增四条余部声明要求。遗漏声明或误报完整覆盖均被拒绝。7 个注册窗口的最新版绑定仍一致。最终 140 项定向回归通过，另有一项全目录覆盖专项通过。21 个新版的 139 帧回放、139 次只读预览和中途、末帧恢复通过。隔离 Native 工具分发共核对 110 次新旧版上级节点观察。两批共六组 Chromium 检查通过，页面异常、写入请求与存档变化均为零。此前 209 个版本的封存登记和目标绑定逐项保持，230 个版本的封存检查通过。证据见 `.cache/qa/korean-roster-coverage-20261124` 和 `.cache/qa/remaining-roster-coverage-20261124`。

19 档历史回放追加按所记日期分组的版本。审计对照日期区间，记录当前条目明确早于先前条目且两者不重叠的情况，跨过日期无法比较的条目继续检查。45 个档案最新版本的明确倒序由 32 条降至 0。对照同日顺序、完整条目集合、出处和事件关联，原有日期精度继续沿用。425 帧、543 次引用、26 项文书、236 条待关联和 22 条同日复核项均按原口径计数。

143 项定向回归通过。19 个新版共 144 帧回放、144 次只读预览以及中途和末帧恢复通过。52 个阶段的目标和历史准入对照通过，7 个注册窗口的最新绑定一致。Chromium 在 1440、390 和 880 像素下核对第二次长沙新旧版的排序说明、同日重合和旧版倒序提示，页面异常、接口写入及存档变化均为零。隔离 Native 工具按各自封存版本返回同一史料的对应条目序号，并拒绝跨版本分页参数。此前 230 个版本的封存与目标绑定逐项一致，249 个版本均通过封存检查。证据见 `.cache/qa/archive-chronology-20261124` 和 `.cache/qa/archive-chronology-extended-20261124`。

受降总览 `1.6.3` 和夏季反击总档案 `1.4.3` 登记三组双向文书关联。广州与汕头仪式、复电与芷江洽谈、停战协定签署与生效均按封存出处查阅。关联必须从同版的两个文书解析到唯一条目，出处须可定位。浏览器复用只读史料预览，DSH 文书与事件查询使用同一关联数据。两个版本沿用原来源包，原件核对状态沿用各出处记录。

145 项定向回归通过。两个新版的 20 帧回放、20 次只读预览及中途和末帧恢复通过。六个关联端点在隔离 Native 文书、事件查询中各核对一次。前端类型检查及隔离构建通过。Chromium 在 1440、390 和 880 像素下核对双向预览、键盘焦点、返回已保存位置、旧版兼容和原件核对状态。有关系的两个用例各发出两次只读请求，三个用例均无写入请求、页面错误或存档变化。251 个版本通过封存检查，此前 249 个版本的封存登记与目标绑定逐项一致。证据见 `.cache/qa/document-cross-references-20261124`。

受降总览 `1.6.4`、夏季反击总档案 `1.4.4` 和四渡赤水 `1.4.3` 为 8 条文书登记 9 处地点参照。每处地点随同版文书保留名称、记载范围和出处。前端与 DSH 可按名称或记载范围查阅。文书地点校验拒绝坐标字段和其他文书的出处。停战协定签署条目标明板门店，生效条目的地点字段按原档案空缺处理。

147 项定向回归、前端类型检查和隔离构建通过。三个新版的 33 帧回放、33 次只读预览及中途和末帧恢复通过。隔离 Native 工具通过 8 次当前帧观察和 18 次文书、事件查询。Chromium 在 1440、390、880 像素下核对地点检索、签署与生效的跳转、返回保存位置和旧版兼容，页面错误、写入请求及存档变化均为零。254 个版本的封存检查通过，此前 251 个版本的封存与目标绑定逐项一致。全目录审计显示 8 条有地点出处的文书、9 处地点参照和原 20 项坐标参考。证据见 `.cache/qa/archive-document-places-20261124`。

四渡赤水 `1.4.4` 和懋功 `1.4.1` 将会议叙述与其相关决定的文书条目连成双向只读预览。编译按原叙述摘要定位，两个条目须各自引用同一地址且有逐项出处。档案保存各自的日期和定位。受降总览 `1.6.5` 增加东京湾与南京两份投降文书的对照，夏季反击总档案 `1.4.5` 增加遣返协议与停战协定附件的对照。全目录共有 5 组文书关联与 2 组叙述及文书关联，后者仍按待绑定来源操作的叙述计量。

四个新版的 53 帧回放、53 次只读预览及中途和末帧恢复通过。隔离 Native 工具核对 14 次查询。Chromium 在 1440、390、880 像素下通过四组交互，包括对照查阅、键盘打开、返回保存位置和旧版兼容。页面错误、接口写入及存档变化均为零。前端类型检查及隔离构建通过。12 个阶段的新旧版目标、模板和准入对照通过。懋功既有窗口 `1.3.1` 追加新档案绑定并沿用原模型数据，7 个注册窗口的最新绑定一致。258 个版本通过封存检查，此前 254 个版本的封存和目标绑定逐项一致。证据见 `.cache/qa/narrative-document-context-20261124`。

扩展回归发现第二次长沙会战的健康检查仍固定为三个版本。该测试现按实际档案目录核对扫描范围，并逐一核验 `1.1.0`、`1.2.0` 和 `1.2.1` 的大云山模板使用各自版本及定义摘要。`1.0.0` 的勘误拒收仍逐项检查。修复后同组扩展回归 182 项全部通过。

四渡赤水 `1.4.5` 增收遵义会议传达提纲的文献考辨。成稿日期显式登记为空，回放及只读检索显示「日期未定」，可回查已有会议日期的叙述。湘西会战 `1.1.3` 依据国家档案局专题的留存目录核正第 5 项 4 月 24 日函电出处，单列第 8 项 6 月 7 日嘉奖电稿。两项按目录题名和日期登记，原件正文仍待核。编辑资料的时间轴和生成史料卡同步校正。最新目录共 427 帧、29 项文书、545 次引用和 235 条待关联。明确定日的条目倒序仍为零。

两个新版的 21 帧回放、21 次只读预览及中途和末帧恢复通过。隔离 Native 工具核对 6 次文书及事件查询。Chromium 核对 390、1440、880 像素下的未定日期展示、文书跳转、旧版出处和返回保存位置，页面异常、接口写入和存档变化均为零。260 个版本通过封存检查，此前 258 个版本的封存登记和目标绑定逐项一致。抗战和长征资料生成检查通过。证据见 `.cache/qa/archive-undated-sources-20261124`。

## 史料目录与回归（2026-11-25）

湘西会战和受降总览的资料卡补齐 3 项已被条目引用的来源。抗战与长征共用的导出器现在校验每条部队、事件和数字记录的来源均列入该场景的资料目录。受降审计测试按最新封存版逐帧核对文书、结构化事件和未关联事件计数，原 `1.2.0` 与 `1.3.0` 的回溯兼容断言继续通过。

最终史料专项扩展回归 **202 项全部通过**。抗战、长征资料生成校验及 45 个档案的 260 个版本封存校验通过。本轮变动限于编辑态资料目录、教学资料卡、导出校验和回归测试。证据见 `.cache/qa/archive-source-regression-20261124/final.log`。

腊子口 `1.1.3` 按新华网报道正文为 4 帧及已关联条目分别登记出处。追击经过有公开报道，结束日期和钟点缺载，关联条目的 17 日仍为教学收束。中国军网采用 16 日当晚的夺取日期。日期范围复核绑定原条目与关联记录的组合摘要，旧版及内容改变的条目不会自动沿用结论。 [新华网报道](https://www.xinhuanet.com/politics/2019-08/16/c_1124885996.htm) · [中国军网汇编](http://www.81.cn/yw_208727/16343466.html)

最终史料专项扩展回归 **204 项全部通过**。45 档全目录审计仍有 427 帧，1 处日期范围差异已复核，待复核与失效意见均为 0。新版 4 帧回放、4 次只读预览及中途和末帧恢复通过，Chromium 核对 390 像素新版与 880 像素旧版的双日期和独立出处，接口写入、页面异常及存档变化均为零。261 个版本封存校验通过，先前 260 个版本的封存登记和目标绑定逐项一致。证据见 `.cache/qa/lazikou-date-evidence-20261125/`。

百丈关 `1.3.1` 按国防部转载的《解放军报》正文核正交通队个案，将个人回忆中的 17 人阵亡与 20 余人负伤分列。具体统计起止日期和原始名册仍缺。全目录 35 档有数字表，129 条记录中 95 条有数且都有逐项出处，34 条保留缺载。编辑资料与最新封存数字表逐条一致。 [国防部转载报道](http://www.mod.gov.cn/gfbw/gfjy_index/16296109.html)

这一版史料专项回归 **205 项全部通过**。6 帧回放、6 次只读预览和中途与末帧恢复通过。Native 只读工具按版本检索并拒绝跨版本续页。Chromium 验证 390 像素新版与 880 像素旧版，页面异常、接口写入与存档变化均为零。262 个版本通过封存检查，先前 261 个封存登记和目标绑定逐项一致。证据见 `.cache/qa/baizhang-figure-provenance-20261125/`。

第二次战役 `1.2.4` 登记兴南平民海运撤离总数与单船子集。夏季反击 `1.4.6` 登记 60 天遣返期限和 6 席委员会，分别定位条款并连到签署文书。原档案不随新版数字表更新，兼容格式仍读取原数据。全目录 37 个档案有数字表，133 条记录中 99 条有数且均注明出处，34 条缺载。 [兴南史料](https://www.history.navy.mil/about-us/leadership/director/directors-corner/h-grams/h-gram-056/h-056-1.html) · [停战协定转录](https://www.archives.gov/milestone-documents/armistice-agreement-restoration-south-korean-state)

**207 项史料专项回归通过**。两档共 14 帧回放、14 次只读预览及中途和末帧恢复通过。Chromium 核对 390 像素兴南新版、1440 像素停战新版和 880 像素停战旧版，验证统计来源、文书跳转及返回已保存位置，页面异常、接口写入和存档变化均为零。264 个版本通过封存校验，先前 262 个封存登记和目标绑定逐项一致。证据见 `.cache/qa/korean-archive-figures-20261125/`。

文书关联校验要求数字与文书至少共享一项来源编号、网址均相同且各自有出处定位的引用。读取时按档案版本核对关联映射，并逐项核对该版本专属数字。修改数值、改挂同出处的另一文书、引用不同网址或缺少定位都会被拒绝。**209 项史料专项回归、264 个封存版本校验和三组浏览器兼容检查通过**。证据见 `.cache/qa/figure-document-integrity-20261125/`。

新增校验后的全目录纯史料 API 验收通过。45 档共 **427 帧回放、427 次只读预览**，每档均通过中途与末帧恢复。模型、推演引擎、编辑态史料与当前地名库调用次数均为零。逐档证据见 `.cache/qa/figure-document-integrity-20261125/catalog-replay/results.json`。

固定档案的文书与数字已支持双向查询。文书结果给出关联数字编号、指标、序号和总条数，小页只返回当前页上限内的索引。完整数字及出处可用文书编号或具体数字编号在 `figures` 中查询。**102 项相关回归通过**。7 个封存版本、14 条关联的只读调用全部通过，查询前后回放状态一致。跨档案版本的续页被拒绝。验证未调用生成模型。证据见 `.cache/qa/archive-cross-retrieval-20261125/`。

史料回放面板支持用统计指标或编号查找对应文书。文书默认列出关联统计，范围不足全档时提供切换。键盘可展开出处、跳转文书并返回已保存位置，焦点回到搜索框或发起跳转的按钮。Vue 类型检查、隔离生产构建和三项 UI 合同检查通过。Chromium 用实际资料 API 验证 390 像素搜索与往返、1440 像素已保存文书、880 像素旧档案三组用例。浏览器页面异常和 API 写请求均为零，测试存档摘要一致。证据见 `.cache/qa/archive-document-figure-ui-20261125/final/`。

长平 `1.2.1` 登记卷七十三的降卒、遣还和前后斩首与俘获合计，以及卷八十一的赵前后所亡。四条均标为传世文献，保留各自出处与范围。两篇同属《史记》。**54 项相关回归、12 帧回放、12 次预览、中途和末帧恢复通过**。Chromium 验证 390 像素新版及 880 像素旧版，无页面异常或 API 写请求，测试存档摘要一致。265 个版本封存校验通过，先前 264 个版本的封存登记与目标绑定逐项一致。证据见 `.cache/qa/changping-transmitted-figures-20261125/`。 [卷七十三](https://zh.wikisource.org/wiki/史記/卷073#白起) · [卷八十一](https://zh.wikisource.org/wiki/史記/卷081#附_趙奢)

第三次战役 `1.2.4` 分列首尔及周边南下估计与 1 月 4 日首尔留城数，第四次战役 `1.2.3` 登记 4 月 8 日城市人口。电报的相对时段和可能早于发报日的脚注均保留。展览年表未提供原始登记方法，两期数字各按原范围阅读。**55 项相关回归、合计 12 帧回放和预览、中途与末帧恢复、三组浏览器用例均通过**。267 个封存版本通过校验，265 个原封存登记和目标绑定逐项一致。40 档共 140 条数字表记录，106 条有数且出处均可定位，34 条明确缺载。证据见 `.cache/qa/seoul-population-evidence-20261125/`。 [第23号电报](https://history.state.gov/historicaldocuments/frus1951v07p1/d23) · [首尔历史博物馆年表](https://museum.seoul.go.kr/www/board/NR_boardView.do?bbsCd=1002&seq=00000000000000083&sso=ok)

第五次战役 `2.3.2` 收录 A/1801 的民事救济参与政府数与最初一批正式确认数。1952 年秋季反击 `1.2.4` 收录 9 月 28 日板门店会谈的三项遣返备选方案和十天休会。方案数可跳到 10 月 8 日的复会电报。保留旧 `1.2.3`，校正后的 `1.2.4` 将第 282 号电报两处错列的第 4 项改成第 2 项。 [联合国 A/1801](https://digitallibrary.un.org/record/863483/files/A_1801-EN.pdf) · [第282号电报](https://history.state.gov/historicaldocuments/frus1952-54v15p1/d282) · [第286号电报](https://history.state.gov/historicaldocuments/frus1952-54v15p1/d286)

**72 项相关回归、21 帧回放和预览、两档中途与末帧恢复、三组 Chromium 新旧版用例通过**。页面异常和 API 写请求均为零。270 个封存版本通过校验，269 个既有封存登记和目标绑定逐项一致。42 档共 144 条数字记录，110 条有数且出处均可定位，34 条缺载。证据见 `.cache/qa/korean-relief-diplomacy-20261125/`。

第一次战役 `1.2.4` 收录 1950 年 10 月 26 日救济草案拟设咨询委员会的 5 个会员国。夏秋季防御 `1.2.3` 收录 1951 年 10 月 16 日电报中建议释放的约 350 名朝鲜北方平民避难者。上甘岭 `1.2.3` 收录 1952 年 11 月 8 日电报所转述的印度初步遣返方案中拟列的 4 个中立国。各档保留日期、统计范围、限定说明和出处。 [第 425 次会议记录](https://digitallibrary.un.org/record/821102/files/E_SR.425-EN.pdf) · [第 645 号电报](https://history.state.gov/historicaldocuments/frus1951v07p1/d645) · [第 302 号电报](https://history.state.gov/historicaldocuments/frus1952-54v15p1/d302)

**73 项相关回归、15 帧回放、15 次只读预览及三档中途与末帧恢复**通过。Chromium 四组新旧版检查通过，页面异常和 API 写请求均为零，隔离验收存档摘要一致。273 个封存版本通过校验，原 270 项封存登记和目标绑定逐项一致。45 档共 147 条数字记录，113 条有数且出处均可定位，34 条缺载。证据见 `.cache/qa/korean-final-archive-tables-20261125/`。

11 月 25 日，全目录关联审计将 235 条未关联结构化事件的史料细分为 211 条尚无文书关联或复核登记、22 条经复核后独立保留、2 条已有同版文书上下文。真实目录关联校验错误为零。受控反例验证了无事件键的文书关联校验失败仍会列为错误。地点参照审计使用对应封存来源包，45 档原有的 46 条匹配一致，清空当前地名库的对照测试通过。**54 项相关回归、发布门禁检查及改用封存地名后的周期探针通过**。证据见 `.cache/qa/archive-association-review-20261125/`。

四渡赤水 `1.4.6` 增加 2 月 5 日常委分工叙述与 2 月 8 日决议通过条目的双向参照，日期按各自来源记录。同站《红军长征过扎西记略》将审查通过和发布分列为 2 月 7 日与 8 日。湘西会战 `1.1.4` 将 6 月 7 日会战终日叙述与嘉奖电稿目录条目关联。同一个专题页的概述与目录项采用各自的出处编号，电稿正文仍待核。 [云南党史大事记](https://www.ynds.yn.gov.cn/html/dangshiyanjiu/2016/8/19/dd639596-4e73-441b-a842-00872c3b1d83.html) · [同站日期记载](https://www.ynds.yn.gov.cn/html/zhongyanghongjunqiaodujinshajiang/2016/8/8/36d240f5-f8fb-4a6a-8413-c2d37a6aba6a.html) · [国家档案局目录](https://www.saac.gov.cn/zt/2014-09/15/content_67074.htm) · [新华社会战日期](https://www.zlb.gov.cn/2015-08/24/c_128160520.htm)

合并回归进程提前退出，拆批重跑后，**104 项回放回归和 40 项审计与版本回归通过**。两个新版共 21 帧及对应只读预览通过，三路共六次工具查询、各档中途与末帧恢复、四组 Chromium 新旧版验证通过。275 个版本通过封存校验，原 273 个封存登记与目标绑定逐项一致。全目录 427 帧中，4 条未关联结构化事件的叙述已有文书上下文，209 条尚无文书关联或复核登记，22 条经复核独立保留。证据见 `.cache/qa/archive-context-source-ids-20261125/`。

四渡赤水 `1.4.7` 收录《红军长征过扎西记略》所记 2 月 7 日审查通过与 2 月 8 日发布纲要两条资料。新增条目与本档已有的 2 月 8 日通过记载双向关联，日期和出处分别显示。湘西会战 `1.1.5` 在 6 月 7 日嘉奖电稿条目登记两页公开影像，分别定位首页日期栏及次页嘉奖文字。馆藏实体原件状态保留待核，电稿按日级记录。 [云南党史原文](https://www.ynds.yn.gov.cn/html/zhongyanghongjunqiaodujinshajiang/2016/8/8/36d240f5-f8fb-4a6a-8413-c2d37a6aba6a.html) · [国家档案局影像第 1 页](https://www.saac.gov.cn/zt/2014-09/15/content_67074.htm) · [影像第 2 页](https://www.saac.gov.cn/zt/2014-09/15/content_67074_2.htm)

**106 项回放回归与 40 项审计和版本回归通过**。两档共 23 帧回放、23 次只读预览及中途与末帧恢复通过。Chromium 三组检查覆盖日期异文跳转、公开影像链接和旧版目录记载。277 个版本通过封存校验，原 275 个封存登记及目标绑定逐项一致。全目录最新档案共 429 帧、31 条文书和 549 项可定位引用。证据见 `.cache/qa/archive-date-variants-20261125/`。

公开影像核读范围由独立的 `facsimile_review` 字段登记，馆藏实体原件状态继续沿用原字段。湘西会战 `1.1.6` 为两页嘉奖电稿影像分别登记核读范围。只读检索、正文引文和关联出处可展示该信息。纯目录来源及旧版保留原标签。空白或非文本核读范围被初态校验拒绝。

**107 项回放回归、40 项审计与版本回归、类型检查及隔离构建通过**。湘西 7 帧回放及预览、中途和末帧恢复、4 次新旧版工具查询通过。Chromium 在 1440、390 和 880 像素下核对影像范围和旧版标签，页面异常、写入请求及测试存档变更均为零。278 个版本封存检查通过，原 277 个登记及目标绑定逐项一致。证据见 `.cache/qa/archive-facsimile-status-20261125/`。

固定史料在首帧预览、导入和磁盘恢复前校验整个文书清单。湘西会战 `1.1.5` 初态配用 `1.1.6` 来源包时，普通和紧凑 JSON 的导入预览及正式导入均返回 422，磁盘恢复报告异常文件并保留其字节。秋季战术反击作战 `1.2.2` 的缺失和重复文书也在首帧被拒绝。109 项回放回归、56 项版本与审计回归、45 个档案的 278 个封存版本及 202 份去重来源包均通过。证据见 `.cache/qa/archive-document-seal-20261125/`。

禁用安装版封存索引和在编史料目录后，278 个版本的 556 个首末帧及相应预览逐项一致，涉及 169 条次文书。隔离 Chromium 验证错配文件明确说明原因并禁用确认。改选正常湘西旧版文件后恢复第 1 条并读到第 2 条，原存档摘要不变，页面异常与预览写入均为零。

在同一修复版本下，45 个最新档案全部通过纯史料 API 全程验收，合计 429 帧、429 次只读预览、45 次中途恢复和 45 次末帧恢复。所有末帧拒绝继续推进，恢复后存档摘要一致。DSH、AFSIM、在编史料和实时地名目录调用数均为零。汇总见 `.cache/qa/archive-document-seal-20261125/catalog-summary.json`。

第二次长沙会战 `1.2.0` 新增阶段事件完整性回归。移除档案末条阶段事件后，即使来源摘要与首帧都能自洽，普通和紧凑 JSON 的导入预览及正式导入仍返回 422，原档保留。首帧、事件检索、文书检索和数字检索也拒绝阶段关联缺失、重复或指错阶段的来源包。278 个封存版本检查通过。在隔离的固定来源路径下，45 个最新档案的 429 帧与只读预览逐项一致。

逐场审计新增阶段出处、固定回放条目序号和待绑定事件。135 个阶段中，80 个的全部已登记事件可定位，55 个尚未登记结构化事件，其中 8 个已有声明窗口。阶段关联齐全只表示已登记记录可定位。125 项回放与史料关联回归、57 项目录与版本审计回归通过。证据见 `.cache/qa/archive-stage-inventory-20261125/stage-evidence-final.json`。

红二十五军长征 `LM09-red25/1.6.2` 将两条误归入独树镇初遇的档案记录分别归回独树镇黄昏阶段和永坪会师阶段。永坪会师按 9 月 16 日登记，9 月 17 日合编决定和 18 日庆祝各自保留。新版本用原条目摘要关联既有 16 日记录，移除一条重叠概要。改写原条目后即使重新计算来源包摘要，读档仍拒绝该文件。原 278 个封存与目标登记逐项一致，默认版本保持 1.0.0。 [陈鹤桥回忆](https://www.dswxyjy.org.cn/n/2014/0121/c244516-24182609.html)

144 项定向回归及长征生成资料检查通过。新版的 13 帧经纯史料 API 完整推进并逐条预览，中途与末帧磁盘恢复通过。最新目录共 279 个封存版本、203 份去重来源包、428 帧。135 个阶段中，82 个已登记并能定位，53 个尚无结构化事件，其中 6 个已有声明窗口。证据见 `.cache/qa/red25-archive-stage-repair-20261125/`。

逐场审计和周期探针增加事件与所属阶段的日期范围对照。明确日期、同年同月简写和明确月份范围可比较。近似、开放或纪年无法解析的记录仍标为不可比较，模型窗口不参与判断。最新 45 档的 163 条结构化事件中，126 条落在所属阶段内，4 条部分重叠待复核，33 条不可比较，明确不相交为 0。279 个封存版本的兼容对照检出 7 处明确不相交，均为红二十五军长征旧版把永坪会师归入独树镇初遇。

回放日期检查拒绝非法小时、分钟及同日倒序钟点，保留史料原写的 24 时。184 项回归、发布准备检查及 279 个封存版本校验通过。2,850 个封存帧的新旧日期范围逐项一致。日期对照及旧版清单见 `.cache/qa/history-phase-date-20261125/`。

四处阶段日期部分重叠均补登记了复核意见。冀中区分 5 月 1 日开端与 1 至 10 日的史料范围。金城和乌蒙将精确结束时刻留在模型窗口，史料终点钟点仍待核。百丈关单列 11 月 21 日的后续决定与撤出记载。意见绑定所核版本、定义摘要、来源包摘要与阶段事件。摘要变化时重新列为待核。45 档审计逐项对照，除新增复核字段外，其余内容一致。新增的复核、待核、失效计数为 4、0、0。证据见 `.cache/qa/history-phase-scope-review-20261125/`。 [冀中史料](https://m.krzzjn.com/show-320-72570.html) · [金城战史](https://www.mod.gov.cn/gfbw/gfjy_index/js_214151/4843489.html) · [乌蒙山回顾](https://wcm1.cnr.cn/preview/en_US/js2014/ycdj/20160920/t20160920_523148598.html) · [雅安党史回顾](https://www.yasskl.org.cn/news/yaskl_0604/2025122/2512293445367033049.html)

76 项相关回归、周期探针的发布边界检查和 279 个封存版本校验通过。回归覆盖来源包或定义变更使复核失效，以及拒绝引用与阶段日期和事件都无关联的档内出处。

固定史料回放的 DSH 编制查询按当前条目绑定的阶段返回参战记载。无阶段关联的条目保持待核；详细查询给出阶段出处。当前条目的具名和投入范围仍由事件证据字段给出，直属下级与余部按全档覆盖声明显示。永坪会师、独树镇黄昏与未绑定条目通过 Native 工具分发验证。全目录 45 档、428 帧、871 页、10,030 条单位返回记录与冻结来源逐项对照，观察前后各快照摘要一致。184 项回归通过。证据见 `.cache/qa/archive-roster-stage-20261125/`。

DSH 阶段史料检索的续页标识绑定档案版本、阶段、资料类型、单位、关键词和页长。切换回放条目后可沿原 `next_args` 继续浏览同一阶段。更换查询条件从第一页开始。空筛选的 `unfiltered_args` 清除关键词并保留单位范围。返回的 `phase_origin` 和 `frame_phase_id` 标明查询阶段与当前回放条目的关系。隔离 Native 分发核对 45 档、135 个阶段、484 页，163 条事件、82 条编制关系和 53 条数值记录与原定义一致，79 次修改筛选后的续页均被拒绝，存档状态无修改。183 项相关回归及插件语法检查通过。证据见 `.cache/qa/archive-stage-query-20261125/`。

45 档审计新增事件接替索引，三条结构化记录均能定位到固定回放条目和出处。参与方投入范围沿引文保留，来源包无法打开时条目序号保持未知。前端标记为「本事件接替与任务变化」，并提示跨阶段人员、装备与库存继承待核。格式错误的接替类型和单位标识返回资料校验错误。146 项回归、3 项界面合同、前端类型检查与隔离生产构建通过。Chromium 在 1440、880、390 像素下从保存位置键盘打开三条预览，核对出处并返回，页面异常与接口写请求为零，测试存档摘要一致。证据见 `.cache/qa/archive-transition-evidence-20261125/`。

红二十五军长征 `LM09-red25/1.6.3` 在原 13 条回放内增加永坪会师与组织决定的双向只读引用。9 月 16 日会师、17 日联席会议决定合编及 18 日庆祝分别保留。组织决定登记为史料附录，阶段和会战配置入口均拒绝为附录生成推演配置。来源只支持上述日期和决定，实际交接时刻及逐部资源资料仍缺载。 [陈鹤桥回忆](https://www.dswxyjy.org.cn/n/2014/0121/c244516-24182609.html)

定向回归 180 项、13 条回放及预览、中途及末帧恢复、前端类型检查和隔离构建通过。Chromium 在 1440、390 像素下验证新版的双向键盘跳转和出处，在 880 像素下验证旧版展示。三组均回到原保存位置，页面异常、写入请求和存档变更为零。280 份版本登记通过封存检查，原 279 条封存与目标登记逐项一致。45 档仍为 428 条回放。136 个档案阶段中，83 个能定位结构化事件，53 个尚未登记。证据见 `.cache/qa/archive-phase-links-20261125/`。

旧版与新版通过四次隔离 Native 史料工具分发。45 档、428 条的固定来源与直接只读预览通过，其余 44 档的审计结果逐项一致。本轮全目录 API 复跑收到终止信号，已完成的 9 档、97 条全部通过。红二十五军新版的完整 API 验收已单独通过。

逐项核对上述 10 档的版本、来源包摘要、回放摘要和恢复结果后，分批补验其余 35 档。合并清单覆盖当时的全部 45 个最新封存档案，共 428 次回放、428 次只读预览、45 次中途恢复和 45 次末帧恢复，全部通过。模型、仿真引擎、在编史料和实时地名目录调用均为零。逐档结果与原始批次路径见 `.cache/qa/archive-phase-links-20261125/catalog-api-verification.json`。

嘉陵江 `LM10-jialing/1.3.2` 为鸳溪口、涧溪口—阆中、剑门关三个阶段登记四条具名与地域相关的史料。保留鸳溪口／鸢溪口异文，将涧溪口渡江日期范围与3月31日阆中记录分别登记。剑门关拂晓条目关联原帧，11时条目按同日不同环节独立保留。鸳溪口与剑门关可双向查看阶段出处，关联层级保留来源粒度。地点使用文字记载，逐部阵位、兵额及装备仍缺载。 [《解放军报》回顾](https://cpc.people.com.cn/n1/2025/0322/c443712-40444339.html) · [《中国国防报》文章转载](https://jtt.hunan.gov.cn/jtt/jjzdgz/wqzl/xxds/dszs/202303/t20230320_29278145.html)

159 项定向回归通过。四个既有窗口的新旧配置模板一致，目标内容一致并分别绑定对应版本。嘉陵江新版的 12 条回放及只读预览、中途和末帧恢复全部通过。Chromium 在 1440 与 390 像素下核对出处、双向跳转及返回保存位置，页面异常、接口写请求和存档变化均为零。原 280 个版本的封存与目标登记逐项一致，281 个封存版本通过校验。其余 44 档按精确版本和摘要复用 API 结果，最新 45 档合计 431 条。136 个档案阶段中，86 个已有结构化史料可定位，50 个待补，其中 3 个已有计算窗口。证据见 `.cache/qa/jialing-archive-phases-20261125/`。

车桥 `AJ17-cheqiao/1.4.3` 为两个计算窗口分别定位3月6日清晨和7日的撤离记述。两条史料各带另一说法及出处。第13日外围统计仍独立保留。 [党史研究院转载《解放军报》](https://www.dswxyjy.org.cn/n/2015/0722/c244523-27342895.html) · [淮安政协文史网](https://zx.huaian.gov.cn/col/13970_116131/art/m/17224416/1722842897870d2DUA0R9.html) · [粟裕回顾整理](https://m.ccdi.gov.cn/content/a4/71/5154.html)

第五次战役 `KW05-fifth/2.3.3` 新增雪马里4月25日235高地条目。8时按中方出处记录，英方出处用于高地与第1营的对应及相关部队说明。C分队保持参考身份。新版按原有日日期对回放分组，逐条核对原事件内容。两档均保留各自旧版及原计算窗口。 [中方战史转载](https://dangshi.people.com.cn/n1/2021/0830/c436975-32211838.html) · [英国国家陆军博物馆](https://www.nam.ac.uk/explore/battle-imjin)

151 项定向回归、两档共 24 条回放和预览及中途、末帧恢复通过。1440 像素车桥和 390 像素雪马里的只读浏览器检查通过，未发写入请求，隔离存档摘要一致。原 281 个版本的封存与目标登记逐项相同，283 个版本通过封存校验。其余 43 档经版本与摘要复核后沿用验收结果，最新 45 档合计 433 条。136 个档案阶段中，89 个已有结构化事件可定位，47 个待补。61 个已有声明窗口的阶段已全部有结构化事件。证据见 `.cache/qa/cheqiao-gloster-archive-20261125/`。

## 2026-11-26 湘江统计文书

湘江 `LM01-xiangjiang/1.7.2` 将10月8日人员统计表与减员研究原文分别挂接到原有六条数字。保留原数字、限定词和统计范围。拟补充、含计划合计及当日现有人数分别展示。可考部分减员、出发至战役后总体减员及红一军团损失各有统计范围，不能累加为全役阵亡。表按统计日登记，减员研究按刊载日登记。 [上海党史网图3](https://www.ccphistory.org.cn/shds/dsxx/content/064b44dc-971a-4c00-a790-895b669edfbc.html) · [《解放军报》第12版](https://rmt-static-publish.81.cn/file/20260129/5b2fb5208e44186f0e61997f8a3bc52b.pdf)

原数字条目、阶段统计与文书须共享可定位出处。已验证改数后重算来源包摘要、重复数字标识、阶段统计数量或来源不一致均被拒绝。161 项定向回归及新增数量和出处校验通过。新版 31 条全程 API 回放、只读预览及中途与末帧恢复通过。284 个版本通过封存校验，原 283 个封存与目标登记逐项一致。其余 44 档的史料审计结果一致，当前 45 档共 435 条固定来源直接只读预览通过。证据见 `.cache/qa/xiangjiang-statistics-documents-20261126/`。

Chromium 在 1440 和 390 像素下核对两份文书均只显示各自关联的三条数字，并能从文书返回原保存位置。880 像素旧版未出现新版链接。三组页面异常、接口写请求和隔离存档变更均为零。

武汉 `AJ06-wuhan/1.6.1` 新增6月安庆、马当史料。安庆失守的12日说来自文中转引的第五战区战后概要，正文另记13日夜，并把12日下午记作机场失守。日期按各出处保留，地名只作文字参考。北线窗口 `WH-northern-sep17-18/1.6.0` 仅追加版本及史料绑定，原窗口内容、估计参数和默认入口均已对照。 [《武汉文史资料》2025年第2期，第33至35页](https://www.whzx.gov.cn/zxzl/wsl/whwszl/202503/P020250318377940781771.pdf)

徐州 `AJ04-xuzhou/1.3.3` 分列1月上旬转移、2月6日命令及4月1日兰陵外围记载。领受命令不等于当日到场。3月31日电报按公开题录登记，电报日期与报告事件时刻分开。原台儿庄城内窗口的配置模板通过逐字段对照。 [鲁南战史](https://m.krzzjn.com/show-355-57482.html) · [山东地方志](https://shandong-chorography.org/database/f063/section/25/article/102/) · [国家档案局电报目录](https://www.saac.gov.cn/zt/2014-09/03/content_65285.htm)

170 项定向回归通过。武汉 29 条和徐州 10 条新版回放、只读预览、中途和末帧恢复全部通过。隔离浏览器在 1440 和 390 像素下核对异文、命令范围、文书及返回原保存位置，页面异常、接口写请求和隔离存档变更均为零。286 个版本通过封存校验，原 284 个封存与目标登记一致。当前 45 档合计 441 条，另外 43 档验收记录按版本与摘要复核后沿用。136 个阶段中，92 个已有结构化事件，44 个待补。证据见 `.cache/qa/wuhan-xuzhou-opening-20261126/`。

## 2026-11-26 平型关战前准备与直罗镇后续史料

平型关 `AJ03-pingxingguan/1.1.2` 新增 9 月 23 日上寨动员，关联冉庄与东长城村的师部记载、24 日勘察及午夜至次日拂晓前的时段。公开资料分别以师部和主力为叙述对象，师部作为联系史料的单位身份。阶段日期仍登记为 23 至 24 日，跨日条目保留次日记载，复核意见已登记。 [恭王府博物馆公开史料](https://www.pgm.org.cn/pgm/xxdt/202108/37d69929c37c425f956438806a97b89b.shtml) · [中国共产党新闻网战史](https://cpc.people.com.cn/BIG5/33837/2534373.html)

直罗镇 `LM14-zhiluo/1.3.2` 分列 11 月 20 日第 109 师相关部队到达、23 日第 106 与第 111 师相关部队西撤、23 日午夜至 24 日上午的土寨余部记载。张家湾后续事件未载单独钟点。乔沟与直罗镇既有计算阶段的参数模板通过逐字段对照。 [公开战史](https://www.cac.gov.cn/2016-08/22/c_1119432539.htm)

登记平型关跨日条目的复核意见并更新对应回归后，142 项定向测试全部通过。两档的 17 条固定史料回放、17 次只读预览及中途和末帧恢复通过。隔离 Chromium 在 1440 和 390 像素下核对事件限定语、出处与返回原保存位置，页面异常和接口写入均为零，隔离存档摘要一致。288 个版本通过封存校验，既有 286 个封存及历史目标登记逐项一致。其余 43 档的验收记录按版本和摘要复核后沿用。最新目录 45 档共 442 条，183 条关联结构化事件，136 个阶段中 95 个可定位到结构化事件，41 个待补。证据见 `.cache/qa/pingxingguan-zhiluo-archive-20261126/`。

## 2026-11-26 会战参战参考审计与两份电报

审计 JSON 新增 `phase_role` 和分用途计数。39 个未绑定结构化事件的条目中，37 个是会战累计参战参考，2 个是已有文书出处的湘江统计参考。61 个声明局部窗口的阶段及 30 个其他史料阶段均已有至少一条结构化事件，另有 1 个史料附录已绑定。每阶段的累计参战范围、详细过程和实际到场仍须逐项核实。

淞沪 `AJ01-shanghai/1.1.3` 补录 1937 年 8 月 27 日张治中报告第 87、88 师等部部署调整的电报题录。太原 `AJ02-taiyuan/1.1.3` 补录 10 月 17 日朱德、彭德怀向各师通报忻口战斗及第 9 军军长郝梦龄等殉国的电报题录。日期均为发报日，题录里的具名单位供查阅，具体事件日期、实到和位置另核。两个既有局部模板通过逐字段对照。 [国家档案局淞沪电报](https://www.saac.gov.cn/zt/2014-08/25/content_63842.htm) · [国家档案局忻口电报](https://www.saac.gov.cn/zt/2014-08/29/content_64743.htm)

168 项定向测试通过。两档 18 条回放、18 次只读预览、中途和末帧恢复通过。隔离 Chromium 在 1440 和 390 像素下核对出处链接、发报日期的口径及返回保存位置，页面异常和接口写入均为零。290 个版本通过封存校验，已有 288 个封存与历史目标登记逐项一致。其余 43 档按冻结版本及摘要沿用验收。最新 45 档合计 444 条，185 条关联结构化事件。证据见 `.cache/qa/shanghai-taiyuan-telegrams-20261126/`。

## 2026-11-26 万家岭番号勘误与直罗镇阶段索引

万家岭 `AJ07-wanjialing/2.3.1` 对照郭代习论文印刷第 121 页版面，把 10 月 16 日后退条目中的第 61 师订正为第 60 师，并移除由误读产生的参考节点。保留预备第 6 师，区分 12 日部署调整、16 日局部后退与 17 日开始总撤退。12 日薛岳电报另据公开题录登记发报日。原电话记录、具体离场时间和各部余量仍待核。 [论文第121页](https://www.krzzjn.com/uploadfile/2018/0604/20180604092232868.pdf) · [国家档案局电报](https://www.saac.gov.cn/zt/2014-09/05/content_65503.htm)

直罗镇 `LM14-zhiluo/1.3.3` 将 20 日到达、21 日首轮战事、23 日援军西撤与土寨余部记载按同一出处连接。新版沿用原封存来源包。两档共新增 5 组跨阶段双向查阅关联，页面保留各条记录的单位与日期范围。 [直罗镇战史](https://www.cac.gov.cn/2016-08/22/c_1119432539.htm)

万家岭 `WJL-oct6-10/1.9.0` 与 `WJL-oct6pm-10/1.2.0` 绑定订正后的档案，清除两份窗口中的误录参考节点。两个窗口的计算名单均仍为 22 个单位，参数和其他窗口字段逐项对照一致。旧版登记继续可读取。

174 项定向回归通过。两档的 46 条回放、46 次只读预览和中途、末帧恢复通过。首次浏览器脚本将日期标题定位在条目正文区域，修正定位后，1440 和 390 像素宽度的阶段跳转、出处和返回保存位置均通过。页面异常、写入请求和隔离存档变更均为零。292 个版本通过封存校验，原 290 个封存与目标登记逐项一致。其余 43 档按版本及摘要沿用验收，最新 45 档共 445 条。证据见 `.cache/qa/wanjialing-zhiluo-stage-links-20261126/`。

## 2026-11-26 万家岭军级统计出处与窗口版本顺序

万家岭 `AJ07-wanjialing/2.3.2` 将四条既有数字关联到郭代习论文印本第 124 至 125 页。第 66 军 10 月 7 至 12 日的累计参战为 8,815 人、伤亡为 3,613 人。第 74 军 9 月 30 日至 10 月 15 日的累计参战为 18,998 人、死伤及生死不明合计为 9,504 人。累计参战和两类损失分别标明统计对象，单位现员缺载。论文的精确刊日以及所引附表 7878203、7878204 的原件仍待核。 [论文印本第124至125页](https://www.krzzjn.com/uploadfile/2018/0604/20180604092232868.pdf)

两窗口仅更新史料绑定，版本分别为 `WJL-oct6-10/1.10.0` 与 `WJL-oct6pm-10/1.3.0`。版本目录首次出现双位数次版本时复现了按文件名排序的问题，后端改为按数字版本排序。真实本地 API 返回 `1.9.0`、`1.10.0` 的顺序，显式选择两个版本均得到原有 22 个执行单位，史料冻结在各自指定版本。

145 项定向回归通过。新版 39 条回放、39 次只读预览和中途、末帧恢复通过。隔离浏览器在 1440 与 390 像素下核验从数字跳转到论文出处、同页显示四条关联统计及返回保存位置。880 像素旧版按原文显示。首轮脚本错误假定无日日期的文书总是首帧，修正脚本后复测通过。页面异常、写入请求及隔离存档内容变化均为零。293 个版本通过封存校验，原 292 个封存与目标登记逐项一致。其余 44 档按版本及摘要复核沿用，全库 446 条。证据见 `.cache/qa/wanjialing-statistics-provenance-20261126/`。

## 2026-11-26 逐单位证据优先级与数字库存复核

资料补全队列与过程审计共用一套单位事实判断。P1 要求已封存事件记载整建制或投入部范围。参考身份与事件未绑定或范围缺载的记录列入 P2，并分开标注。缺少事件关联的身份列入 P3。队列逐条给出事件、阶段、范围和封存绑定状态。周期探针分别显示缺事实的单位数与字段数。

45 档经逐项对照，670 个单位共缺 2,009 个人员、装备或位置字段。215 个单位有已封存的投入范围，59 个仅有参考关联，396 个尚无事件关联。现有事件未出现范围或绑定缺载的中间组。万家岭分别为 13、13、12 个。P1 原报 274 个，其中包含仅供参考的 59 个。各档案的封存摘要、事件、阶段与事实值逐项一致。

数字库存会按编号、文书身份和原数字摘要核对由文书关联生成的身份。旧逻辑将万家岭和湘江的 10 个数字各标记一次已封存、一次原资料专有。修复后 147 条均能与对应编辑记录匹配，113 条有数且可定位，34 条保留缺载。不同数字、来源范围及独立数字标识继续分别核对。

85 项专项测试和发布边界检查通过。45 档的队列导出与过程审计重新生成并逐档对照。复核目录的 `comparison.json`、`after/queue.json` 和 `after/figure-review.csv` 位于 `.cache/qa/archive-evidence-priority-20261126/`。

## 2026-11-26 史料统计期间与出处绑定校验

史料编译、预览和存档导入会核对原数字所载的显式统计日或日期范围。万家岭的 4 条军级统计和湘江 10 月 8 日统计表的 3 条数字可直接比对。湘江的 3 条减员研究继续保留原文统计范围，日级起止仍待史料核定。原数字、阶段数值与所连文书必须有同一出处编号和网址，且三处均须有定位。

回归覆盖第 66 军数字误用第 74 军统计期间、将明确期间改为模糊日期、湘江统计日偏移、同编号异网址。普通和紧凑存档均验证了导入预览及正式导入返回 422。隔离测试原档摘要一致，拒收后未生成存档副本。复核覆盖固定史料的来源一致性，完整会战继续按独立要求验收。

130 项定向回归通过，原 293 个档案版本及 216 份去重来源包通过封存检查。万家岭和湘江共 70 条回放、70 次只读预览、中途和末帧恢复通过。45 档过程审计与上一轮逐项一致。证据位于 `.cache/qa/archive-figure-scope-integrity-20261126/`。

## 2026-11-26 武汉会战同期电报与民政记录

武汉 `AJ06-wuhan/1.6.2` 将 7 月 14 日陈诚九江守备代电和 9 月 24 日致第五、第九战区将领训令稿登记到累计参战参考。卷内 9 月 22 日潢川表彰电稿单列文书。题录日期与所述部队活动分别保留，现员、装备和阵位缺载。 [九江代电](https://www.saac.gov.cn/zt/2014-09/03/content_65302.htm) · [训令稿目录](https://www.saac.gov.cn/zt/2014-09/03/content_65306_4.htm) · [潢川电稿](https://www.saac.gov.cn/zt/2014-09/03/content_65305.htm)

新增 10 月 20 日武汉八路军办事处迁湘启事，以及 10 月 25 日两封同期电报。上午电报登记汉口民政和难民区的安排，将约 100 名留用警员作为领事报列的约数。下午电报转述同日上午的撤离宣布。前端可双向查阅两封电报，从民政电报打开关联约数和迁湘启事。启事日期、发报时刻、宣布时间和实际离开时间分别保留。 [武汉市档案馆](https://www.whda.org.cn/dawh/whjy/202512/t20251223_2699340.shtml) · [第326件电报](https://history.state.gov/historicaldocuments/frus1938v03/d326) · [第330件电报](https://history.state.gov/historicaldocuments/frus1938v03/d330)

过程审计支持明确的中文月份范围，包括跨年。武汉的两条题录可与档案所列 6 至 10 月比较，保留月级精度。武汉北线 `WH-northern-sep17-18/1.7.0` 更新史料绑定，8 个执行单位及其他参数逐项一致。隔离 Chromium 验证桌面与窄屏的题录出处、统计、关联文书与返回保存位置，页面异常、接口写入与存档内容变化均为零。

130 项专项回归通过，月份范围更新后另复测其中 41 项审计用例。武汉新版 35 条固定回放、35 次只读预览以及中途和末帧恢复全部通过。294 个版本通过封存校验，原 293 个档案封存和历史目标登记逐项一致。其余 44 档按当前版本摘要复核后沿用，最新全库共 452 条。证据见 `.cache/qa/wuhan-documentary-evidence-20261126/`。

## 2026-11-26 固定史料回放与标图响应

标图单位列表复用命令名册的身份与位置解析。原实现每次返回回放画面时，为武汉 148 个单位逐一计算命令能力和机动预算，然后丢弃这些字段。新增回归先复现这项调用，再核对新版的身份、图标、位置、缺席状态与原投影一致，包括同名单位、退役身份和再次登记的单位。

武汉 `1.6.2` 的隔离 API 对照采用同一开局和连续 8 次推进。初始化从 4.80 秒降到 0.73 秒，推进中位数从 6.03 秒降到 1.68 秒，预览约 30 毫秒，磁盘恢复约 1.5 秒。98 项相关回归和隔离前端构建通过。Chromium 在 1440 与 390 像素下验证武汉档案的出处、只读预览及返回位置，桌面组另从首条推进并刷新恢复。两组均无页面异常，只有主动推进产生一次写入。证据位于 `.cache/qa/source-replay-performance-20261126/`。

本轮串行重跑 45 档固定史料 API，共 452 帧、452 次只读预览、45 次中途恢复和 45 次末帧恢复全部通过，逐场版本、档案摘要、来源包摘要及终态检查点大小均与上次一致。武汉 35 帧完整验收耗时 126.13 秒，前次记录为 296.72 秒。全目录逐档耗时合计 320.78 秒。全程未调用 DSH、AFSIM、在编史料或实时地名目录。294 个版本及 217 份去重来源包通过封存检查。此项验收覆盖固定史料阅读和存档。

## 2026-11-26 固定史料检查点编码

纯史料写入端从独占的 JSON 快照生成检查点，只重建含替换引用的分支。公开编码接口继续返回独立对象。新增回归覆盖普通与紧凑格式，确认编码期间无需复制原快照且不修改输入。原子替换失败、旧格式读取、摘要损坏拒收及导入恢复仍由定向用例覆盖。99 项定向回归全部通过。

同一输入交错运行两版编码器，各 7 次。武汉第二条检查点编码中位耗时从 146.1 毫秒降至 77.5 毫秒，万家岭第 38 条（倒数第二条）从 803.0 毫秒降至 475.3 毫秒。每次输出均与对应检查点逐字节一致。此项计时仅含编码。Chromium 隔离复验了武汉的桌面推进与刷新恢复，以及窄屏的只读预览。证据位于 `.cache/qa/source-checkpoint-traversal-20261126/`。

45 档串行 API 复验通过 452 条回放、452 次预览及各档的中途和末帧恢复。逐档版本、来源摘要、回放摘要及终态检查点大小与上轮逐项一致。逐档耗时合计从 320.78 秒降至 285.97 秒，武汉 35 条从 126.13 秒降至 110.11 秒。两次均为隔离串行运行的观测值。DSH、AFSIM、在编史料和实时地名目录调用均为零。

## 2026-11-26 固定史料按阶段查阅

「查找史料条目」可按冻结档案阶段、条目类型与关键词组合筛选。各阶段显示实际绑定条数和档案登记条数。没有结构化事件的阶段显示缺载；无阶段关联的文书和叙述可单独查阅。归类使用固定事件关联，保留同日条目的各自出处。预览后返回原保存位置，键盘焦点回到发起预览的条目。

90 项定向回归、4 项界面合同、前端类型检查与隔离构建通过。Chromium 在 1440、390、880 像素下逐项核对武汉 `1.6.2`、万家岭 `2.3.2`、第二次长沙旧版 `1.1.0` 的 22 个阶段及 79 条记录。验证包含缺载阶段、无关联、组合筛选、预览、焦点返回和刷新。浏览器写入与页面异常均为零，三个隔离存档摘要一致并能冷载入。

45 档最新版本重新审计，共 136 个阶段或附录，98 个有可定位的结构化事件，38 个尚无结构化事件。38 个均为累计参战或统计参考。覆盖计数用于史料查阅。证据见 `.cache/qa/archive-phase-filter-20261126/`。

## 2026-11-26 逐阶段单位证据核对

过程审计与资料补全队列共用逐阶段单位证据规则。导出的 `phase-unit-review.csv` 保留档案版本、来源包摘要、阶段与单位身份、名册出场声明，以及每条事件的序号、投入范围和出处定位。同一单位在多条事件中的不同范围分别保留。父子重复检查采用同一规则，父级或下级标为仅供参考时，记录该项消歧。

45 档共 136 个阶段或附录，3,115 条阶段单位记录。其中 262 条至少有一个已绑定事件说明整建制或部分投入，137 条仅作事件参考，2,716 条仅有名册对应记录。万家岭有 6 条名册声明参战但无同阶段事件，武汉有 3 条。阶段单位计数允许同一单位跨阶段出现，供逐条核证。

98 项定向回归通过。过程审计、补全队列、CSV 与各版史料逐项对照一致。两项工具的 37 个父子重叠候选判定一致，未消歧数为零。原有事件、日期和全档事实缺载指标逐项一致。证据位于 `.cache/qa/phase-unit-evidence-20261126/`。

## 2026-11-26 万家岭与武汉名册阶段出处校核

万家岭 `2.3.3` 收录 10 月 6 日第一兵团电报的公开题录。10 月 7 日名册将第九战区司令部、第1兵团和日军第11军列作战役级参考。第90、51、58师的出处细分郭代习印刷第118页的6日部署与第119页的7至8日叙述，10月7日师级实际到场范围仍待核。 [国家档案局第2件](https://www.saac.gov.cn/zt/2014-09/05/content_65501.htm) · [郭代习论文](https://www.krzzjn.com/uploadfile/2018/0604/20180604092232868.pdf)

武汉 `1.6.3` 更正三条名册声明的出处。第87师列《大别烽烟》上篇第33至34页，第16师团先遣部队列上篇第33页，冈田支队列下篇第42页。前端编制卡的「所选阶段出处」显示这些页码。 [《大别烽烟》上篇](https://www.whzx.gov.cn/zxzl/wsl/whwszl/202508/P020250801384624511936.pdf) · [下篇](https://www.whzx.gov.cn/zxzl/wsl/whwszl/202509/P020250910402058831607.pdf)

99 项定向回归、前端类型检查及隔离构建通过。新版两档的 75 条固定回放、75 次只读预览、中途和末帧恢复通过。Chromium 在 1440、880 和 390 像素核对新旧阶段声明、出处链接和题录预览，写入与页面异常均为零，三个隔离存档恢复一致。296 个版本通过封存检查，原 294 个登记与历史目标记录逐项一致。三个窗口仅更新档案绑定，计算配置逐字段一致。最新全库 453 条，另 43 档按版本和摘要沿用前次验收。证据位于 `.cache/qa/pilot-presence-review-20261126/`。

## 2026-11-26 阶段统计文书直达

按固定档案查找阶段时，单列结构化事件和显式关联的统计文书。一份文书对应同阶段多条数字时只计一次，对应不同阶段时可在各阶段查阅。编制页的数值条目复用已有只读预览。关联须同时匹配本版阶段数值、冻结数字和文书条目。选择当前已保存的文书也可打开预览，再返回同一保存位置。

全部 45 档、296 个封存版本的前端关联函数通过核对。最新档中，湘江 6 条数值关联 2 份文书，万家岭 4 条数值关联同一份文书并涉及两个阶段。6 个缺数字、关联不一致或缺文书反例均隐藏跳转。

94 项定向回归、5 项界面合同、前端类型检查及隔离构建通过。Chromium 在 390、1440 和 880 像素下验证湘江统计阶段、万家岭跨阶段关联及旧版。新档共完成 6 次只读预览。首轮脚本选中了同阶段内无绑定的数值，复测分别验证有绑定和无绑定两种行为。页面异常及写入均为零，三份隔离存档摘要一致并可恢复。证据位于 `.cache/qa/archive-phase-documents-20261126/`。

## 2026-11-26 全国与地方受降文书

受降总览 `1.6.6` 追加 7 条文书资料。上海的文件呈递、受降仪式和党政接收委员会呈文分别按 8 月 20 日、9 月 11 日和 9 月 19 日登记。9 月 3 日安排代电与 8 月 26 日区划可双向查阅。9 月 4 日富阳条目保留专题和展陈对受降、洽降的称谓差异。汉口和蚌埠仪式分别引用 9 月 18 日、9 月 24 日的照片题录。 [上海呈递文件](https://www.saac.gov.cn/zt/2014-08/28/content_64540.htm) · [上海仪式与呈文](https://www.saac.gov.cn/zt/2014-08/28/content_64541.htm) · [9月3日代电](https://www.saac.gov.cn/zt/2014-08/25/content_63688.htm) · [富阳展陈](https://www.hzzx.gov.cn/cshz/content/2025-09/02/content_9074246.htm) · [汉口签字](https://www.saac.gov.cn/zt/2014-08/29/content_64582.htm) · [蚌埠仪式](https://www.saac.gov.cn/zt/2014-08/29/content_64584.htm)

新增两个只读阶段索引。全国声明、签署与受降安排含 9 条文书，地方洽降、受降与接收含 8 条。有版本的阶段引用须指向同一档案已登记的文书，非法阶段、缺失身份和重复身份均拒绝验证。既有阶段与名册逐项一致。

98 项定向回归、前端类型检查和隔离构建通过。新版 19 条固定回放、19 次只读预览、中途及末帧恢复通过。Chromium 在 1440、390、880 像素下核对新旧索引、组合筛选、相互跳转与恢复，页面异常和写入均为零。297 个封存版本通过检查，原 296 个登记及历史目标记录逐项一致。其余 44 档审计结果逐项一致，原 API 验收按版本及摘要沿用。全库最新版本合计 460 条。证据在 `.cache/qa/reception-document-stages-20261126/`。

## 2026-11-26 DSH 固定文书按阶段检索

原生 `retrieve_history(kind="documents")` 返回本版可查的 `document_phases`。调用可按 `phase_id` 限定文书，通过同版只读阶段索引或已校验的阶段统计关联定位。阶段内同一文书只计一次，跨阶段保留各自链接。续页标记绑定固定档案、阶段、关键词及页大小，换阶段或筛选时重新查第一页。旧版全档文书检索与翻页通过。

127 项定向回归、DSH 插件语法检查及 45 档 Native 工具分发通过。全目录核对 6 个文书阶段、21 个阶段与文书关联，取回的文书标识和回放序号与封存档案一致。结果未访问在编资料和实时检索。

两种真实 DSH 问法通过。显式参数查询约 9.4 秒并完成两页，自然问法约 11.1 秒先获取阶段索引，再按上海关键词准确续页。两次均正确返回 8 月 20 日文件呈递、9 月 11 日仪式及 9 月 19 日呈文的日期与出处编号，无会话文件写入。初轮自然问法复用旧续页标记，被工具拒收。补充首查与续页指引后，后续旧测试脚本曾误拒首查显式 `offset=0`，按现有接口合同修正并重跑通过。证据位于 `.cache/qa/native-archive-phase-documents-20261126/`。

## 2026-11-26 阶段日期边界校核

日期审计识别明确年月、点分日期、带同日钟点说明的条目，以及明示两日的跨日范围。月份仍保留原月级表述。含「前后」「日起」「及其后」、非法钟点或跨月缺载的范围继续待核。

45 档 187 项阶段日期比较由 144 项在阶段内、5 项部分重叠、38 项不可比较，变为 168 项在阶段内、6 项部分重叠、13 项不可比较。新识别的万家岭跨夜条目按第120页登记来源复核，保留10月10日阶段索引和条目的9日晚至10日记载。6 项日期差异均有复核意见。 [郭代习论文第120页](https://www.krzzjn.com/uploadfile/2018/0604/20180604092232868.pdf#page=10)

109 项定向回归、297 个封存版本校验通过。全目录对照显示，阶段日期审计之外的字段逐项一致，460 条固定史料顺序一致。验收及 13 条待核范围见 `.cache/qa/archive-date-bounds-20261126/comparison.json`。

## 2026-11-26 阶段文书日期与统计期间

审计按固定档案登记的阶段关系比较日期。直接挂接的文书使用题录所记日期，文书中的统计使用该项所载期间，并另外保留题录日期与原精度。两类对照各自汇总。累计数据与挂接阶段的日期差单独显示，保留原资料关联。

45 档共核对 6 个阶段。受降总览的 17 项文书日期均在所列阶段内。10 项统计期间中，3 项在阶段内、2 项部分重叠、2 项在所挂接阶段之前已结束、3 项缺确切日期范围。万家岭保留军级累计统计与撤出阶段的先后差异。湘江减员研究的 2026 年公开日期与 1934 年统计范围分别保留。

98 项定向回归和 297 个封存版本校验通过。全目录对照确认新增日期字段外的审计结果逐项一致，460 条固定回放维持原顺序。逐项比较见 `.cache/qa/archive-document-date-audit-20261126/comparison.json`。

## 2026-11-26 会宁会师贺电

会师档案 `LM15-reunion/1.5.1` 增录 1936 年 10 月 10 日通电及只读文书阶段。落款日期据公开影像，发送钟点缺载。会宁会合、联欢宣读和将台堡会合按各自出处及日期查阅。 [中央党史和文献研究院图录](https://www.dswxyjy.org.cn/GB/427277/462086/index.html) · [甘肃档案信息网题录](https://www.cngsda.net/hsgs/50114.jhtml)

只读附录跳过单方场景的计算阵营匹配。110 项定向回归通过，覆盖单方档案可附文书、普通阶段缺交互声明仍拒收、附录计算入口拒收，以及新版只追加一条文书。旧版减并条目数的断言固定到原版本，新版逐项验证原条目和新增文书。新版 13 条固定回放、13 次预览与中途、末帧恢复通过。45 档原生只读工具核对 7 个文书阶段及 22 组阶段与文书链接。298 个版本通过封存校验，先前 297 个封存与目标登记逐项一致。另 44 档以相同版本和来源包沿用既有验收。最新目录共 461 条。记录见 `.cache/qa/reunion-telegram-20261126/`。

## 2026-11-26 只读附录的前端入口和出处范围

编制页选中只读附录时显示该阶段的固定史料条目，普通阶段显示名册、到场声明与统计。附录按钮复用既有只读预览。回放页在每份出处下显示其登记的核读范围和证据限制。

7 项界面合同、前端类型检查及隔离构建通过。Chromium 在 390 至 1440 像素验证会宁新旧档案、永坪组织决定和全国受降文书索引，并复验湘江与万家岭统计文书跳转。8 个隔离会话完成 10 次只读预览，页面异常和写入请求均为零。8 份存档的文件摘要一致，均恢复到保存的首条。记录和截图见 `.cache/qa/roster-appendix-20261126/`。

## 2026-11-26 独立叙述条目的出处复核

登记巴西两条会议记录、永坪到达及联欢两条记录和哈达铺到达一条记录的复核意见。意见使用本帧可定位出处，并按条目及其引文摘要绑定。条目改变或获得结构化事件关联后，旧意见列为待重核。会议起止钟点、完整到场名单以及原有日期异文各按证据精度保留。 [若尔盖县会址说明](https://www.ruoergai.gov.cn/regxrmzf/c100134/201911/db408ab818ae4f109139b7c407754818.shtml) · [陈鹤桥回忆](https://www.dswxyjy.org.cn/n/2014/0121/c244516-24182609.html) · [人民政协报回顾](https://www.hljzx.gov.cn/contents/68/14160.html) · [哈达铺党史回顾](https://dangshi.people.com.cn/n1/2016/1020/c85037-28794827.html)

102 项定向回归和 298 个封存版本校验通过。45 档 461 条回放的对照显示，仅新增 5 条复核意见及对应状态。待复核从 198 降至 193，已有出处复核并独立保留的条目从 23 增至 28，失效意见为 0。逐项对照见 `.cache/qa/independent-source-review-20261126/comparison.json`。

## 2026-11-26 哈达铺到达日记摘录

会师档案 `LM15-reunion/1.5.2` 增列《两当县志》附录第807页刊载的《红二方面军长征日记（摘录）》九月一日条。已核公开刊本影像的篇名、期间及该条。到达钟点和完整名单仍按缺载处理，手稿另核。原党史回顾可与日记摘录双向预览，其出处复核意见继续有效。 [县志公开扫描第807页](https://www.gsdfszw.org.cn/gsxz/lns_274/ldx/201708/P020170821563220496823.pdf#page=807) · [党史回顾](https://dangshi.people.com.cn/n1/2016/1020/c85037-28794827.html)

165 项定向回归、新版 14 条回放与预览、中途和末帧恢复通过。Chromium 在 390 和 1440 像素验证新档双向跳转及保存位置，880 像素验证旧档。三份隔离存档一致，浏览器异常和写入请求均为 0。45 档原生只读检索核对 8 个文书阶段及 23 处关联。299 个封存版本校验通过，原 298 个封存和目标登记逐项一致。全库最新目录为 462 条，另 44 档按相同版本与资料摘要沿用原验收。记录见 `.cache/qa/hadapu-primary-20261126/`。

## 2026-11-26 固定档案事件检索分页

固定史料事件按部队名称和编号、地名、文书、出处及统计指标匹配，分页后构建当前页的完整详情。武汉每页一条时，详情构建次数从 35 次降至 1 次，含关键词和续页均通过。查阅前仍校验固定档案、来源摘要和关联完整性。

45 档共 632 个查询对照与 90 页验收通过。四档前后检索在同进程交错执行，各取 30 次中位数。武汉首屏从 25.80 降至 23.51 毫秒，万家岭从 16.66 降至 14.38 毫秒。关键词检索分别从 27.42 降至 26.22 毫秒和从 18.00 降至 15.48 毫秒。该计时覆盖只读查询函数。166 项定向回归和 299 个封存版本校验通过。证据位于 `.cache/qa/archive-read-performance-20261126/`。

## 2026-11-26 讲解检索保留出处适用范围

固定档案的事件、文书和数字检索保留封存出处中的 `limitations`。讲解提示要求引用与问题有关的摘录范围、缺载或统计口径。旧资料中缺该字段时维持缺载，查询命中与分页条件沿用原规则。

45 档通过原生只读工具逐项对照。覆盖 462 条事件、50 条文书和 148 条数字，分别核对 159、40 和 20 处已有出处限制。167 项定向回归和 299 个封存版本校验通过。真实 DSH 哈达铺问答用一次文书检索正确区分第807页刊本、缺载作者及到达钟点、馆藏手稿待核，耗时约 6.9 秒。会话状态一致，存档写入为 0。证据位于 `.cache/qa/archive-citation-scope-20261126/`。

## 2026-11-26 讲解回执的出处核对

讲解生成档案跳转时逐项核对回执出处与封存出处，核对字段包含编号、定位、网址及已登记的限制。事件和文书须对应固定条目，数字须对应有同版关联文书的原数字记录。出处有改写或缺失的回执不生成跳转。

168 项定向回归通过。45 档原生只读检索核对 462 条事件、50 条文书和 148 条数字，数字路径共生成 7 个按页去重的文书跳转。原有跳转保存和恢复用例通过。一次真实 DSH 哈达铺问答在约 6.6 秒内完成，公开回执生成固定档案第 7 条的正确地址，会话状态一致且无存档写入。299 个封存版本通过校验。证据位于 `.cache/qa/archive-evidence-receipts-20261126/`。

## 2026-11-26 武汉难民区提案与民政文书索引

武汉 `AJ06-wuhan/1.6.4` 增列 8 月 1 日领事转呈难民区提案及 10 月 17 日发电所附日方照会译文。照会署日为 14 日，电报记所收日期为 16 日。10 月 25 日上午电报明确回指 8 月 1 日资料，并登记当时拟接管安排。按 8 月 1 日电报名单计 9 位委员，入住人数和接管完成日期仍缺。5 份文书统一登记到只读阶段。 [提案及名单](https://history.state.gov/historicaldocuments/frus1938v03/d231) · [照会译文](https://history.state.gov/historicaldocuments/frus1938v03/d310) · [汉口民政电报](https://history.state.gov/historicaldocuments/frus1938v03/d326)

178 项相关回归、37 条回放和只读预览、中途和末帧恢复通过。Chromium 验证 390 和 1440 像素新档、880 像素旧档，三份存档恢复一致且写入请求为 0。真实 DSH 约 13.2 秒沿三页查阅五份文书，正确区分提案转呈、照会署日、收件日、发电及接管计划，并定位正确的封存条目。300 个封存版本通过校验，旧 299 个版本及目标登记逐项一致。其余 44 档审计一致，全库最新 464 条固定回放。记录见 `.cache/qa/wuhan-refugee-chronology-20261126/`。

## 2026-11-26 回溯向导的封存版本目录

回溯向导使用封存版本目录。目录读取时校验初态摘要、来源包摘要和史料关联，采用服务端给出的版本顺序。未登记的编辑版本不进入选项，损坏的封存版本单列不可读状态。无可读版本时提示重试。建局仍按所选版本重新校验。

153 项定向回归、前端类型检查与隔离构建通过。45 档 300 个封存版本均可列出。Chromium 桌面实测第二次长沙默认选择 `1.2.1`、显式选择并恢复 `1.1.0`。390 像素下验证无可读版本时阻止建局、重新读取后可选择武汉 `1.6.4`。两份隔离存档均由磁盘恢复到原版本。证据位于 `.cache/qa/sealed-archive-launch-20261126/`。

## 2026-11-26 固定史料检查点恢复

纯史料存档的磁盘解码复用刚解析的会话体。每处冻结定义引用独立展开，定义摘要、路径、展开大小和完整会话摘要照常校验。v1 和 v2 的磁盘读取、公开导入的独立副本、损坏拒收和原子写入由 132 项定向回归覆盖。

两份既有检查点在同一进程交替解码，每版各 7 次。武汉样本中位耗时从 204.4 降至 109.0 毫秒，万家岭倒数第二帧从 1,490.5 降至 805.7 毫秒。计时范围为 JSON 解析与存档解码。样本文件及展开后内容摘要逐次相同。原始样本和记录位于 `.cache/qa/source-checkpoint-restore-20261126/` 和 `.cache/qa/source-checkpoint-traversal-20261126/`。

45 档最新版本的 464 帧回放、464 次只读预览、45 次中途恢复与 45 次末帧恢复全部通过。恢复前后逐档核对磁盘文件摘要和 API 返回帧。42 份有同版基线的档案，其来源摘要、回放摘要和末帧检查点大小一致。逐档用时合计 298.615 秒，DSH、AFSIM、在编史料和实时地名目录调用均为零。逐档记录见 `.cache/qa/source-checkpoint-restore-20261126/catalog/results.json`。

## 2026-11-26 上海南市难民区文书

淞沪档案 `AJ01-shanghai/1.1.4` 增列 11 月 3 日中方公告、同日 18 时美国驻上海总领事发电，以及监督委员会所载 11 月 9 日 17 时开放三条记录。文书可选择记录已知的钟点，回放保持同日条目的原有分组顺序。中方公告所列七名委员按名单计，开放当日入住人数缺载。中方公告及开放声明见后刊的通报附件。 [红十字国际委员会第347号通报附录](https://library.icrc.org/library/docs/DOC/CIRC_1932_1941.pdf#page=295) · [领事电报第715件](https://history.state.gov/historicaldocuments/frus1937v03/d715)

158 项定向回归以及新版 13 帧回放、13 次预览、中途和末帧恢复通过。Chromium 在 390 和 1440 像素下核对公告与开放声明的双向跳转、电报钟点与来源定位，880 像素下复验旧版。三份隔离存档均恢复到保存位置，浏览器写入请求为零。真实 DSH 约 8.5 秒查阅两页文书，正确区分三个时间并将入住人数记录为空。45 档原生只读检索核对 10 个文书阶段及 31 处关联。301 份封存版本通过校验，既有 300 份封存记录和目标登记逐项一致。最新目录共 467 帧，另 44 档的资料审计逐项一致。记录见 `.cache/qa/shanghai-nantao-archive-20261126/`。

## 2026-11-26 同版初态与事件排序校验

对第二次长沙会战构造两份隔离错配档，一份仅来源包声明日期分组，另一份仅初态定义声明日期分组。两份档案的单项摘要均通过验证。旧向导把两份都列为可读。修复后，封存索引、回溯入口和存档读取使用同一事件排序合同。两份错配档在向导列为暂不可读，直接创建返回 422，测试确认未登记会话或写入存档。

166 项回归通过。45 档 301 个现有版本均可从真实目录接口列出，首末条共 602 次只读预览通过。第二次长沙四个真实版本完成 22 帧回放、22 次预览及各版的中途和末帧恢复。Chromium 在 1440 和 390 像素下连接隔离 API，确认故意错配的 `1.2.1` 无法选择，`1.2.0` 和 `1.1.0` 分别按所选版本创建、刷新并从磁盘恢复。全程使用固定史料路径。记录见 `.cache/qa/archive-order-compatibility-20261126/`。

## 2026-11-26 毛儿盖和俄界会议文书

懋功档案 `LM06-maogong/1.4.2` 增列三份刊本。分别登记 8 月 20 日补充决定通过日、8 月 24 日通报署日和 9 月 12 日俄界会议决定署日。原有 9 月 11 日晚到达俄界的叙述复核后独立保留。通报送达时点缺载。两份决定各自关联同日叙述，补充决定另与 6 月 28 日决定及 8 月 24 日通报双向关联。 [8 月 20 日刊本](https://www.marxists.org/chinese/pdf/ccp/2/1-10a.pdf#page=563) · [8 月 24 日刊本](https://www.marxists.org/chinese/pdf/ccp/2/1-10a.pdf#page=567) · [9 月 12 日刊本](https://www.marxists.org/chinese/pdf/ccp/2/1-10a.pdf#page=576) · [到达与会议叙述](https://www.qstheory.cn/books/2019-07/31/c_1119408590_12.htm)

167 项定向回归通过。新版 23 帧回放、23 次预览及中途和末帧恢复通过。Chromium 在 390 和 1440 像素验证文书与叙述跳转，880 像素复验旧版。三份隔离存档均恢复到保存位置，浏览器写入请求为零。真实 DSH 约 9.2 秒读取两页，正确区分三个日期并保留通报送达时间缺载。302 个封存版本通过校验，原 301 个封存和目标登记逐项一致。另 44 档资料审计一致，全库共 470 帧。

另核对七个注册窗口的初态摘要，七份都与各自绑定版本一致。五个窗口使用早于最新回溯版的档案。其已登记单位和阶段记录与最新史料版逐项一致。以上为只读对照。证据位于 `.cache/qa/maogong-muega-ejie-20261126/`。

## 2026-11-26 刊本访问链接兼容

核对三个最新档案中四处刊本引用，涉及两个旧镜像地址。旧域名 HTTPS 证书主机名校验失败。两个已核地址可以通过 HTTPS 完整读取 PDF。出处标题打开可访问副本，相邻的「原登记链接」保留冻结档案所载地址。备用规则按已核 PDF 路径匹配，可保留页码片段。 [《中共中央文件选集》第十册](https://www.marxists.org/chinese/pdf/ccp/2/1-10a.pdf) · [《建党以来重要文献选编》第十二册](https://www.marxists.org/chinese/pdf/ccp/3/12.pdf)

14 个链接用例、7 项界面合同、前端类型检查和隔离构建通过。Chromium 在 390、880、1440 像素下核对四份新旧档案的副本地址、原登记链接及出处定位，并从 API 复核冻结地址。四份隔离检查点均恢复到已保存位置，浏览器写入请求及页面异常为零。旧构建可以复现断链，最终构建复验通过。记录见 `.cache/qa/replay-publication-links-20261126/`。

## 2026-11-26 纯史料阅读记录连续性

存档校验逐条核对阅读序号、重开批次、档案摘要、所载日期和正文。相邻记录的前后帧须连续，当前及上一条须对应末条阅读记录。导入预览、正式导入和磁盘恢复使用同一校验。异常样本包含缺失或错用上一条、阅读记录缺条、前后帧不相接、早期钟点改写和正文不符。普通及紧凑两种 JSON 格式均拒收，原文件保留。

189 项定向回归及重开后新批次专项复测通过。隔离 Chromium 验证错档的拒收提示和禁用确认，改选正常旧档后可恢复第 2 条并读到第 3 条。武汉和万家岭的既有检查点复验通过。38 条万家岭样本的新增连续性检查中位约 37.3 毫秒，计时覆盖校验函数。记录见 `.cache/qa/archive-reading-chain-20261126/`。

全库 45 档最新版通过 470 帧回放、470 次只读预览和各 45 次中途及末帧恢复。对照同版基线，45 档的来源和回放摘要、末帧检查点大小均一致。逐档耗时合计 303.25 秒，DSH、AFSIM、在编资料和实时地名查询调用均为零。

## 2026-11-26 按出处说明查找史料

回放查找和 DSH 的 `retrieve_history` 可按固定出处的影像核读说明和适用限制命中资料。DSH 的事件、文书和数字查询均覆盖该字段。旧关键词续页标识会要求从第一页重新查询，空关键词分页沿用原标识。

159 项定向回归、7 项界面合同及前端类型检查和构建通过。45 档逐项核对 180 个查询、183 页和 260 处出处字段。Chromium 验证武汉提案、哈达铺日记和懋功末条可以通过出处说明直接打开，并验证早期档案返回空结果。四份检查点均从原位置恢复，浏览器写入为零。真实 DSH 从出处说明发起查询，约 8.7 秒按两页回读三份固定文书，并保留送达时点缺载。证据位于 `.cache/qa/archive-citation-discovery-20261126/`。

## 2026-11-26 桂林民事疏散文书

豫湘桂总览 `AJ12-ichigo/1.1.1` 新增桂林领事 5 月 25 日报告、昆明总领事 7 月 25 日报告和桂林居民疏散期限三条只读记录。两份领事报告分别提及 5 月 18 日与 12 日的劝离通告，目前无法由原件判定是否为同一通告。桂林市年鉴与地方报道分别将 9 月疏散令记在 11 日和 12 日，均载 14 日正午为撤离期限。领事报告的约 130 人仅涵盖报告所称截至发报前一周经桂林抵达昆明的白人美国侨民。桂林居民的实际疏散完成时刻和总数仍缺载。 [桂林领事报告](https://history.state.gov/historicaldocuments/frus1944v06/d76) · [昆明总领事报告](https://history.state.gov/historicaldocuments/frus1944v06/d124) · [《桂林市年鉴》](https://commons.wikimedia.org/wiki/File:NLC416-07jh009325-4427_桂林市年鑑.pdf) · [《桂林日报》](https://epaper.guilinlife.com/glrbh5/glrb/20250107/Articel08001NR.htm)

170 项定向回归通过。新版 9 帧回放、9 次只读预览、中途和末帧恢复通过。Chromium 在 390 和 1440 像素核对两份领事报告的双向跳转、两种日期差异及撤离期限，在 880 像素复验旧版。三份隔离存档均恢复至保存位置，页面异常和浏览器写入请求均为零。DSH 原生工具宿主在两页内返回三条记录和关联约数，会话内容一致。新版按所载日期分组，旧版 6 帧内容及原顺序保留。303 个封存版本通过校验，原 302 个封存登记及目标绑定逐项一致。45 档最新版共 473 帧，另 44 档审计结果逐项一致。证据位于 `.cache/qa/guilin-civilian-archives-20261126/`。

## 2026-11-26 定时交接前端探针

全量只读探针耗时约 92.9 秒，其中历史版本与模板审计的单独基准为 82.5 秒。交接脚本此前只等待 30 秒。本机交接现调用 `--write --static-only`，约 0.07 秒返回并写入 `latest-static.json`。交接同时摘录 `latest.json` 中最近一次全量审计的原时间、状态与发布边界。全量入口继续执行所有版本和封存包检查，本次通过 45 档、303 个封存版本，过程准入仍为 0，发布边界为 `teaching_internal_only`。

发布边界 5 项检查、历史目录 11 项回归通过。隔离交接脚本分别复验全量记录缺失与历史记录为 `attention` 的情况，静态结果正常写出，历史报告摘要不变。已有窗口版本差异逐项与窗口目录核对，回归保留五处滞后记录。日志在 `.cache/qa/periodic-probe-timing-20261126/`。定时器未手动启动，本机服务、配置和对局未修改。

## 2026-11-26 窗口与回溯档案版本差异核对

只读目录审计逐项比较窗口绑定版和最新回溯版。只读附录和展示资料可独立登记差异。既有出处被改写或移除、非附录阶段、编制、覆盖声明及目标登记发生变化时，审计报告列出需要复核的字段。缺失或摘要不符的目标登记同样列为待复核。分类结果随全量探针输出。发布条件继续按原规则评估。

本轮全量探针覆盖 45 档、303 个封存版本。7 个最新窗口中，过草地、甘孜、会宁、将台堡和武汉北线 5 处版本差异均属只读史料变更。14 项目录回归及 4 项定向发布边界检查通过。窗口文件、档案和回放索引、目标登记的摘要前后一致。证据见 `.cache/qa/archive-window-difference-20261126/`。

## 2026-11-26 懋功独立叙述与史料日期复核

对照固定版 `LM06-maogong/1.4.2`，复核 6 月 29 日、7 月 18 日、7 月 21 日、8 月 15 日、8 月 19 日、8 月 24 至 26 日与 9 月 9 日及随后七条叙述。纪事将芦花会议有关事项记在 7 月 21 日，另有资料记会议历时至 22 日。复核意见明确区分所述日期与会期，以及发电日与缺载的收报、后续事项时间。班佑地方说明支持分批到达日期，完整名单和钟点待核。复核意见以原帧摘要绑定，适用于资料审计。 [《中国共产党历史》第一卷第十二章](https://www.qstheory.cn/books/2019-07/31/c_1119408590_12.htm) · [芦花会议资料](https://fuwu.12371.cn/2012/06/11/ARTI1339400564382590_8.shtml) · [若尔盖县班佑条目](https://www.ruoergai.gov.cn/regxrmzf/c100134/201911/db408ab818ae4f109139b7c407754818.shtml)

67 项定向回归和 303 个封存版本校验通过。45 档 473 条回放的审计对照中，只有七条意见及对应状态变化。待复核条目由 190 降至 183，复核后独立保留的条目由 28 增至 35，失效意见为 0。懋功定义、回放索引和目标登记的摘要一致。证据位于 `.cache/qa/maogong-narrative-review-20261126/`。

## 2026-11-26 史料复核意见的只读预览

历史回溯的只读预览新增“史料复核意见”，与原条目分别展示。审计工具与预览接口共用复核登记校验。意见按档案身份及原帧完整摘要匹配，引用必须来自同帧可定位出处。旧版保有相同原帧时也可查看对应意见。登记内容损坏时预览仍返回原帧，并提示意见暂时不可读。当前保存位置也可通过“查找史料条目”打开只读预览。

161 项定向回归、8 项界面合同、前端类型检查与隔离构建通过。Chromium 在 1440、390、880 像素下共验证 6 次预览，覆盖懋功新旧档案、当前保存位置、意见区消失、出处链接点击区域及键盘焦点回退。三份隔离存档从原位置恢复，摘要一致，页面异常和浏览器写入请求均为 0。45 档审计与前版逐项一致，303 个封存版本通过校验。证据和截图位于 `.cache/qa/archive-preview-review-20261126/`。

## 2026-11-26 DSH 固定史料复核意见检索

只读 `retrieve_history(kind="events")` 在返回固定条目时附带精确匹配的 `archive_review`。意见含原帧摘要和同帧出处，讲解指令要求与原文分别引用。意见缺失或登记损坏时仍可查阅固定条目，损坏会显示为本页意见暂不可读。筛选和续页继续使用固定档案内容及原规则。

162 项定向回归和插件语法检查通过。逐页核对 45 档、473 条、73 页，13 份复核意见全部匹配原帧摘要，测试会话保持原样。真实 DSH 用时约 7.9 秒，沿两页核对懋功 7 月任命与芦花会议，并留下第 6、7 条固定回放链接。回答保留 18 日任命、21 日会议条目和复核意见中的 22 日会期结束，具体钟点为空。隔离验收未写入存档，冻结索引、懋功定义及目标登记摘要一致。证据位于 `.cache/qa/dsh-archive-review-20261126/`。

## 2026-11-26 芦花会议会期的独立补充出处

懋功芦花会议复核明确区分《党史》所载的 7 月 21 日条目与共产党员网所载的 7 月 21 至 22 日会期。补充出处登记独立编号、网页、段落位置及适用范围。只读预览与 DSH 讲解可分别引用两份材料。会议具体起止及任命生效钟点仍缺载。 [原条目出处](https://www.qstheory.cn/books/2019-07/31/c_1119408590_12.htm) · [会期补充出处](https://fuwu.12371.cn/2012/06/11/ARTI1339400564382590_8.shtml)

163 项定向回归、8 项界面合同、前端类型检查与隔离构建通过。Chromium 在 390、880、1440 像素验证原条目与补充链接分组、链接点击区域、键盘焦点回退及返回保存位置。真实 DSH 约 8.5 秒沿两页查阅，正确返回原出处 S26、补充出处 LM06_LUHUA_PERIOD_12371、会期结束日和缺载钟点。45 档审计除本条意见增补外逐项一致，303 个封存版本通过校验。三份隔离存档摘要保持一致。证据位于 `.cache/qa/archive-review-citation-20261126/`。

## 2026-11-26 淞沪与武汉会战收束叙述复核

淞沪三条复核分别保留 11 月 8 日开始撤离、9 日全线撤退的来源表述，以及 11 日和 12 日两种失守记载。12 日驻沪领事电的范围限于所述南市及邻近情况。各处实际交接时点仍待核。 [国家档案局淞沪专题](https://www.saac.gov.cn/zt/2014-08/25/content_63843_7.htm) · [纪念馆纪事](https://www.19371213.com.cn/sylm/xwzx/202111/t20211112_3189078.html) · [驻沪领事电](https://history.state.gov/historicaldocuments/frus1937v03/d743)

武汉两条复核保留中山舰 10 月 24 日沉没的日级纪事，以及 25 日会战综述的撤离日期。25 日上午宣布撤离决定、市政人员离开、拟接管难民区和 26 日所报汉口情况各有出处。难民区实际交接时刻保持缺载。 [中山舰馆介](https://hbwh.wenming.cn/zt2019/mljx20191017/rwdb/201910/t20191017_6105375.html) · [国家档案局武汉专题](https://www.saac.gov.cn/zt/2014-09/03/content_65309.htm) · [汉口民政电](https://history.state.gov/historicaldocuments/frus1938v03/d326) · [宣布撤离电](https://history.state.gov/historicaldocuments/frus1938v03/d330) · [次日报告](https://history.state.gov/historicaldocuments/frus1938v03/d335)

163 项定向回归、8 项界面合同、类型检查与隔离构建通过。三种视口共 6 次预览验证新旧档案、补充出处及保存位置，修复长出处标题横向溢出后复验通过。真实 DSH 约 12.2 秒沿三页分别核对 25 日会战综述、当日上午宣布撤离、26 日汉口报告与实际交接时刻缺载。全库待复核从 183 降至 178，43 档审计逐项一致，303 个封存版本通过校验。窗口、封存帧和三份隔离存档内容不变。证据位于 `.cache/qa/shanghai-wuhan-closing-review-20261126/`。

## 2026-11-27 撤离、会期及会合地点的出处复核

- **第二次战役**。全国征兵网记 12 月 24 日为全役结束日。美国海军年表也记同日兴南撤离完成，舰史所列平民人数覆盖撤离全过程。两种记录保留各自范围。 [全国征兵网综述](https://www.gfbzb.gov.cn/zbbm/gfzs/201403/20140314/819925728.html) · [美国海军年表](https://www.history.navy.mil/research/library/online-reading-room/title-list-alphabetically/k/korean-war-chronology/june-dec-1950.html) · [舰史](https://www.history.navy.mil/research/histories/ship-histories/danfs/j/james-e-kyes.html)
- **红二十五军长征**。出发记载保留 11 月 16 日和罗山何家冲，党史所载人数为约数，实到名册和出发钟点仍缺。庾家河的“上午”对应 12 月 10 日会议召开，会议结束及其他事项的钟点分别待核。 [陈鹤桥回忆](https://www.dswxyjy.org.cn/n/2014/0121/c244516-24182609.html) · [《中国共产党历史》第十二章](https://www.qstheory.cn/books/2019-07/31/c_1119408590_12.htm) · [湖北省委党史研究室](https://www.hbdsw.org.cn/tbgz/hsjsccjc/hssh/fbyz/202505/t4761413.shtml)
- **直罗镇**。公开综述分别采用 11 月 20 至 24 日、21 至 26 日。欧致富回忆刊本编者导语将 23 日镇内节点和后续至 26 日的叙述分列。 [《中国共产党历史》第十二章](https://www.qstheory.cn/books/2019-07/31/c_1119408590_12.htm) · [人民网专题](https://dangshi.people.com.cn/n1/2022/0117/c436975-32332657.html) · [回忆刊本](https://www.81.cn/wh_208594/9975365.html)
- **会宁会师**。《光芒》第 23 页左栏与静宁县志办“三军会师”段对 10 月 7 至 8 日的会合地点和到场范围有不同记载。保留两个原出处，分批会合是否能够解释差异仍待核。 [《光芒》刊页](https://www.gscn.com.cn/doc/003/006/910/00300691032_348ae422.pdf) · [静宁县志办](https://www.gsjn.gov.cn/zjjn/jnfz/art/2022/art_f50ab4aff934446c8967070a69859278.html)

163 项定向回归、8 项界面合同及 303 个封存版本校验通过。Chromium 在 390、880 和 1440 像素宽度共查阅五条新意见，核对了原出处、补充出处、键盘焦点与返回保存位置。四份隔离存档可恢复，浏览器写入和异常均为零。DSH 原生只读工具分发及回执链接核对通过。真实模型请求约 80.2 秒后以 `finish_reason=error` 结束，未到工具调用，随后两次到配置端点的 TCP 连接探测均超时。

全目录对照只变更四档的五条复核意见及状态，待复核由 178 降为 173，已独立复核由 40 增为 45。回放索引、目标登记和四档初态均通过原摘要比对。证据位于 `.cache/qa/chronology-scope-review-20261126/`。

## 2026-11-27 补充出处检索和五条史料复核

DSH 的 `retrieve_history(kind="events")` 支持按补充出处的编号、题名、定位和适用范围查找固定回放条目。只有与原帧摘要和原帧出处匹配的意见可以增加结果，重复命中合并，同页仍按封存顺序返回。补充出处导致结果集变化时，旧续页要求从第一页重查。复核意见不可读时，原史料依旧可检索，并附可读状态提示。

- **抗美援朝第一次和第三次战役**。第一次分别保存 11 月 5 日西线与 7 日东线的收束日期。第三次核对 1 月 4 日汉城易手与外交电报的日期和民政统计范围。电报署 1 月 6 日，编者认为可能更早拟稿。 [抗美援朝纪念馆综述](https://www.81.cn/2020zt/2020-10/15/content_9919252.htm) · [美国海军专题](https://www.history.navy.mil/about-us/leadership/director/directors-corner/h-grams/h-gram-058/h-058-2.html) · [美国外交文书第23件](https://history.state.gov/historicaldocuments/frus1951v07p1/d23)
- **缅北滇西反攻总览**。芒友会师、翌日会师典礼、通车车队抵昆及 3 月驻印军战斗结束各有出处。美国陆军运输史还单列较早抵昆的小车队。原帧所附新华网页的对应正文此次未能定位，复核意见公开这一缺口。 [黄埔军校同学会专题](https://www.huangpu.org.cn/hpzz/202502/202504/t20250403_12693655.html) · [《人民政协报》](https://dangshi.people.com.cn/n/2015/0507/c85037-26963346.html) · [美国陆军运输史印刷第584页](https://history.army.mil/portals/143/Images/Publications/catalog/10-21.pdf)
- **湘西会战**。会战综述与第四方面军统计表题录采用 4 月 9 日至 6 月 7 日的范围。精确开战钟点仍缺。 [会战综述](https://www.zlb.gov.cn/2015-08/24/c_128160520.htm) · [中国第二历史档案馆统计表题录](https://www.saac.gov.cn/zt/2014-09/15/content_67073.htm)

165 项定向回归、8 项界面合同和插件语法检查通过。原生工具实测按同一补充编号翻两页，返回两条缅北滇西史料及准确回放链接。Chromium 在三个视口查阅五条新意见，四份隔离存档按保存位置恢复，浏览器写入和页面异常均为零。配置端点 TCP 探测超时，真实模型检索未验收。

45 档审计和 303 个封存版本校验通过。待复核条目由 173 降为 168，已有独立复核的条目由 45 增为 50。全库仍有 473 帧；受影响四档的固定初态、回放索引与目标登记摘要一致。证据位于 `.cache/qa/continuation-citation-review-20261127/`。

## 2026-11-27 回溯面板检索补充出处

打开“查找史料条目”时，前端按当前会话和封存摘要读取只读索引。按补充出处的编号、题名、定位或适用范围可查到原条目，结果标为“补充出处匹配”，沿用原有的条目类型和档案阶段筛选。旧响应、摘要不符及部分出处不可读均有独立处理。索引不可用时原条目仍可检索，预览仍可返回已保存的阅读位置。

166 项定向回归、8 项界面合同、前端类型检查、隔离构建和 303 个封存版本校验通过。全目录 45 档、473 帧核对中，15 条带补充出处的原条目通过 21 个逐档出处编号的 DSH 原生检索对照。浏览器以 390 与 1440 像素验证缅北滇西新旧封存版、湘西档案恢复、单一出处的多条结果、筛选、键盘焦点、服务故障、错误摘要和延迟响应。三份隔离存档按原进度恢复，浏览器写入和异常均为零。证据位于 `.cache/qa/browser-supplementary-source-search-20261127/`。

## 2026-11-27 全目录目标资料版本核验

`python tools/pin_historical_objectives.py --check` 逐一核对档案、版本、初态摘要、已登记阶段、目标资料必填字段及同版来源。正式登记也沿用校验，并在有新增版本时原子写入。隔离夹具验证可追加单一缺失版本、原登记逐项保留、重复运行保持文件原样、已有损坏时拒绝写入。

实仓核对覆盖 45 档、303 个初态版本、1,061 个版本内阶段和 43 个注册窗口版本。387 条已登记目标资料均返回各自版本的出处及定位。第二次长沙 `1.0.0` 保留显式勘误，历史审计仍把它归为预期不可用。其余三个版本分别读取同版来源。四个版本合计 22 帧回放、22 次只读预览及每版的中途和末帧恢复通过，未调用 DSH、AFSIM 或可编辑语料。

76 项定向回归和 6 项发布边界检查通过。增加缺少必填字段、引用未登记阶段和缺少同版出处的反例。完整结构审计无意外异常，除实现摘要与采样时间外，修正前后的报告逐项一致。全部 303 个封存版本校验通过，回放索引、目标登记和初态目录文件摘要一致。证据位于 `.cache/qa/archival-version-contract-20261127/`。

## 2026-11-27 直属下级完整声明的名单校验

新封存档案若声明直属下级覆盖完整，须列出同版归属于该上级的全部直属身份。漏列、重复、跨父级和自指均拒收。旧格式声明仍可读，编制面板、只读观察和审计把缺少绑定名单的完整声明显示为待核，并保留原声明。完整声明的校验范围为所引史料及直属名单；人员、装备及实到状态沿用各自证据。

45 档、303 个版本中的 3,655 条直属关系与改动前逐项一致。各档最新版合计 437 条直属关系，202 个上级条目中 117 项为部分覆盖、85 项待核。当前封存档案没有声明完整的条目。303 个版本及三个索引和登记文件通过摘要核验。

78 项相关回归、60 项史料过程与专项回归、8 项界面合同、类型检查和隔离构建通过。Chromium 在 390、1440 像素下核对万家岭新旧档案和两种专用验收夹具，共 8 个视图。覆盖筛选、键盘打开、原出处及未知人数均可查阅，页面异常、接口写入和隔离存档变化均为零。证据位于 `.cache/qa/archival-parent-membership-20261127/`。

## 2026-11-27 逐上级覆盖复核清单

`tools/qa/historical_completion_queue.py` 在原有 JSON 和逐场摘要中增加待核上级及数量，另导出 `parent-coverage-review.csv`。每行保留初态及回放包摘要、上级身份出处、覆盖声明出处、直属名单及逐条身份出处。覆盖声明、身份来源、人数和装备等事实仍各按其证据记录。无直属名单且仅标注为未知的独立节点不会单独生成上级核查项。

实仓导出覆盖 45 档。35 档共 202 个上级待核，195 个已列部分名单或已有直属登记并待核范围，另有 7 个已有部分覆盖声明而未登记直属名单。CSV 202 行已逐行与清单及各版封存包比对。来源定位、原注释及链接均可核对。69 项相关回归、303 个封存版本和三个索引、登记文件的摘要校验通过。证据位于 `.cache/qa/archival-parent-review-queue-20261127/`。

## 2026-11-27 七项缺直属名单记录的引文复核

懋功会师的夏洮计划纪事列出临时混合编组。会宁五项所引《光芒》印刷第 23 页记录到达、会合及接应。将台堡一项所引文章第三节和电报区分已到人员与当时预计到达的余部。复核意见逐项记录篇页和适用范围，仍需另找能证明各级直属名单的史料。 [夏洮计划纪事](https://www.forestry.gov.cn/c/www/dszl/9451.jhtml) · [《光芒》第23页](https://www.gscn.com.cn/doc/003/006/910/00300691032_348ae422.pdf) · [《红旗漫卷六盘山》第三节](https://cpc.people.com.cn/n1/2026/1101/c443712-40825293.html)

七条意见分别绑定 `LM06-maogong/1.4.2` 和 `LM15-reunion/1.5.2` 的初态摘要及该上级原有的覆盖出处。逐上级清单中附带核读说明，同时保留七项直属名单缺口。摘要错配、引用非覆盖来源或引用不在本版待核清单的身份均拒收。71 项回归及 303 个封存版本校验通过。45 档、202 项清单逐行比对，新增七条引文意见，原直属关系和缺口状态保持一致。证据位于 `.cache/qa/archival-membership-citations-20261127/`。

## 2026-11-27 编制页与 DSH 查阅名单出处复核

固定档案的编制页面在原条目「来源与统计范围」中展示名单出处复核。阅览接口按会话和封存摘要核对版本。编制清单导出、阅览接口和 DSH 详细观察复用一套意见校验。DSH 的简略观察保持原有字段，`detail=true` 时可查意见和具体篇页。意见读取失败时保留原名单与范围，并提示复核暂不可读。

45 档最新版共核对七条意见，阅览投影与 DSH 原生详细观察逐项一致。180 项相关回归、8 项界面合同、前端类型检查、隔离构建和 303 个封存版本校验通过。Chromium 在 390 与 1440 像素宽度核对懋功、会宁和旧档场景，验证键盘查阅、出处链接、索引不可用、错误摘要及迟到响应。页面异常和写入请求均为零，三份隔离存档按原进度恢复。证据位于 `.cache/qa/archival-membership-review-reader-20261127/`。

## 2026-11-27 部分直属名单的引文复核

会宁与将台堡档案 `LM15-reunion/1.5.2` 新增五条复核。原文分别记录会合、接应与休整，所述单位和日期各有范围。万家岭 `AJ07-wanjialing/2.3.3` 新增第66军和第74军两条，分别标明投入部和归建记载可以支持的范围。名单缺项、实际到场人数和装备仍按原证据登记。 [《光芒》第23页](https://www.gscn.com.cn/doc/003/006/910/00300691032_348ae422.pdf) · [《红旗漫卷六盘山》第三节](https://cpc.people.com.cn/n1/2026/1101/c443712-40825293.html) · [郭代习《万家岭战役述评》第118—119页](https://www.krzzjn.com/uploadfile/2018/0604/20180604092232868.pdf#page=8)

45 档共 202 项逐上级清单与 CSV 逐行比对。仅七行增加复核意见并更新后续查证说明，系统已有 14 条引文复核。现有直属名单和缺口状态逐项一致。前端在 390、1440 像素下均查验 14 条意见，四份隔离存档恢复前后字节一致。14 条意见与 DSH 原生详细观察逐条一致，303 个封存版本和三个目录及登记文件通过校验。证据位于 `.cache/qa/archival-roster-scope-batch-20261127/`。

首轮回归有两条测试因只按单位标识取记录而选中了其他档案的同一标识。将测试索引改为按档案和单位共同定位后，181 项相关回归全部通过。纯史料路径使用本地 API 与 DSH 工具分发，模型和 AFSIM 调用均由测试拒绝。

## 2026-11-27 武汉会战编制引文复核

武汉会战 `AJ06-wuhan/1.6.4` 新增 47 条编制引文复核。其中 44 条核读公开第九战区名录，3 条核读国家档案局专题导言及题录。每项记录名录小节、所证范围和仍缺的依据。名录编成日缺载。军与军团连续排版、要塞兼管、另列防空部队，以及日军两军合计的师团统计分别标出。 [第九战区名录](https://jczs.sina.com.cn/2005-05-31/1538292922.html) · [国家档案局专题导言](https://www.saac.gov.cn/zt/2014-09/03/content_65304_2.htm) · [1938 年 7 月 14 日电报题录](https://www.saac.gov.cn/zt/2014-09/03/content_65302.htm)

逐项核对 45 档共 202 条编制复核记录和 CSV，新增意见及待查说明只出现在武汉的 47 项。档案累计 61 条引文意见，141 条仍待核读。武汉还剩 6 条待核引文，直属覆盖缺口沿用原登记。303 个封存版本及三个目录和登记文件通过校验。

武汉新版 47 条意见在历史 API 与 DSH 原生详细观察逐项一致。武汉旧版同单位保留原来源，万家岭同一单位标识仍返回该档案自己的意见。Chromium 两个视口分别验证 6 条武汉意见，以及切换旧版本、跨档案、错误摘要、索引不可用和迟到响应。三份隔离存档复核后字节一致。182 项相关回归通过。证据见 `.cache/qa/wuhan-roster-scope-review-20261127/`。

## 2026-11-27 武汉编制补充出处与剩余引文

武汉 `AJ06-wuhan/1.6.4` 的最后 6 条现有引文已核读。第10师团原引文的北线概要未点名冈田支队。补充出处采用同版支队身份已有来源，《大别烽烟》下篇印刷第39页明确记载该关系。第71军复核区分上篇第31页所记富金山范围和第34页的第87师后续记述。其余条目保留各自日期、参与与编制证据范围。 [无锡市党史方志办公室转载](https://daj.wuxi.gov.cn/doc/2015/08/06/2427003.shtml) · [《大别烽烟》上篇](https://www.whzx.gov.cn/zxzl/wsl/whwszl/202508/P020250801384624511936.pdf) · [《大别烽烟》下篇](https://www.whzx.gov.cn/zxzl/wsl/whwszl/202509/P020250910402058831607.pdf)

名单复核支持可选补充出处。补充材料须属于所选档案版本中上级或已登记直属下级的身份引文，登记须提供定位和适用范围。标题和链接由封存目录解析。缺少定位、重复引用、自填链接和无关来源均拒收。

45 档 202 项的清单及 CSV 逐项比对。全库 67 项已有引文意见，135 项待核读。武汉 53 条意见在只读 API 与 DSH 原生详细观察逐项一致。303 个封存版本与三个目录和登记文件通过校验，直属名单及缺口状态一致。类型检查、隔离构建和 8 项界面合同通过。Chromium 两个视口分别核验 9 条武汉意见，其中第10师团的两处链接可分别打开，补充出处在窄屏无溢出。三个隔离存档恢复前后字节一致。证据见 `.cache/qa/wuhan-roster-source-closure-20261127/`。

首轮整批回归收到 SIGTERM。保留首轮日志，分组重跑 167 项回放与接口回归、17 项清单与出处回归，合计 184 项通过。

## 2026-11-27 抗美援朝第一次战役编制引文复核

第一次战役 `KW01-first/1.2.4` 新增全部 20 项编制引文意见。公开序列表与分日叙述对第8集团军预备队及第42军第125师提供不同的时间和隶属范围。两水洞刊文区分整团番号与投入部记述。云山的个人档案分别支持原文所列连或配属排，师级意见逐条链接补充出处。 [全国征兵网战役综述](https://www.gfbzb.gov.cn/zbbm/gfzs/201403/20140314/819930541.html) · [国防部转载《两水洞遭遇战》](https://www.mod.gov.cn/gfbw/gfjy_index/js_214151/4874430.html) · [美国战俘与失踪人员统计局云山专题](https://dpaa-mil.sites.crmforce.mil/dpaaFamWebInBattleOfUnsan)

45 档 202 项清单及 CSV 逐项比对，新增复核只涉及第一次战役。全库 87 条已有意见、115 条待核读，原直属名单及缺口状态一致。20 条意见在只读 API 和 DSH 原生详细观察逐项一致。Chromium 在 390、1440 像素分别复验 6 条意见，含多条补充出处的展示和版本切换。三份隔离存档恢复前后字节一致，185 项相关回归与 303 个封存版本校验通过。证据见 `.cache/qa/korean-first-roster-source-review-20261127/`。

## 2026-11-27 万家岭编制引文复核与番号待核

万家岭 `AJ07-wanjialing/2.3.3` 完成最后 13 条引文复核，并修订第66军原意见。郭代习论文电子版印刷第119页在第159师后另一师番号末字缺显，早期意见将其读成确定番号。国家档案局公开的第66军详报影像目前未确认该处番号。冻结档案保留原读法，并在只读编制页面标记待核。论文第118页所列新编第13、15师的上级与武汉档案所引用的战区序列表相反，两份材料的适用时期和正式隶属仍需查证。 [郭代习论文印本](https://www.krzzjn.com/uploadfile/2018/0604/20180604092232868.pdf#page=9) · [国家档案局第66军详报](https://www.saac.gov.cn/zt/2014-09/05/content_65511.htm) · [武汉档案所用第九战区序列表](https://jczs.sina.com.cn/2005-05-31/1538292922.html)

新增可选的出处待核标记，清单提示核对原件或同日名册，前端与 DSH 传递同一标记。非布尔真值拒收。国家档案局导言中仅概称的下级，可查同版身份附有的补充出处及其支持范围。此轮变更适用于只读编制复核。

45 档 202 项与 CSV 逐项比对。仅万家岭增加 13 条意见并修订 1 条，新增 4 处出处待核标记。原直属名单不变。万家岭 15 条意见在历史 API 与 DSH 原生详细观察逐项一致。Chromium 两个视口检查 7 条意见，涵盖待核标记、正常引用、补充出处和跨版本。三个隔离存档恢复前后字节一致。186 项相关回归、8 项界面合同、前端类型检查、隔离构建和 303 个封存版本校验通过。全库累计 100 条已有意见，102 条待核读。证据见 `.cache/qa/wanjialing-roster-source-review-20261127/`。

## 2026-11-27 湘江战役编制引文复核

湘江 `LM01-xiangjiang/1.7.2` 的 11 项上级编制引文均补充范围说明。《红军长征过广西》把红三军团和军委纵队分列，只支持军委炮兵营的事件参与关系，军委直属范围仍待核。红五师所列三个团的参与口径按正文分开。红四师的三个团见于转引县志的段落，红三十四师三团的具名记载见于人物史料。两个来源均未提供统一时点的直属全表。10 月 8 日统计仍按其原日期、统计对象和出处单独查阅。 [《红军长征过广西》](https://www.dswxyjy.org.cn/n1/2026/0702/c244516-40752274.html) · [《兴安县志》转引](https://cpc.people.com.cn/GB/67481/68751/68760/4873839.html) · [红三十四师人物史料](https://cpc.people.com.cn/n1/2022/1108/c443712-32561457.html)

45 档 202 项清单及 CSV 逐项比对，新增 11 条意见及待查说明，仅 1 项标记出处范围待核。全库累计 111 条意见，91 条引文待核读。直属名单、身份和统计记录保持一致。湘江 11 条意见在只读 API 与 DSH 原生详细观察逐项一致。Chromium 两个视口分别复验 6 条意见，含军委直属范围待核和跨版本切换。三个隔离存档恢复前后字节一致，190 项相关回归、303 个封存版本和三个登记文件通过校验。证据见 `.cache/qa/xiangjiang-roster-source-review-20261127/`。

## 2026-11-27 冀中反扫荡与平型关编制引文

冀中 `AJ15-jizhong/1.1.2` 新增 10 条意见。战斗序列概要分列军分区、军区直属单位、同号的第34团和第34地区队。所引日方计划把坂本支队与第26师团的关系记为配属，正式直属、实际生效范围与期限标为待核。 [《冀中军区反五一大扫荡》](https://m.krzzjn.com/show-320-72570.html)

平型关 `AJ03-pingxingguan/1.1.2` 新增 7 条意见。八路军所列部分区分计划分工、预备队和正文具名的参加单位。日方所列两种材料区分师团与旅团的概述、第21联队辎重部分、第6兵站汽车队。不同层级的叙述分别保留出处及其适用范围。 [恭王府博物馆战役资料](https://www.pgm.org.cn/pgm/xxdt/202108/37d69929c37c425f956438806a97b89b.shtml) · [人民网转载及其日方材料](https://dangshi.people.com.cn/n/2015/0807/c85037-27427094.html)

45 档 202 项清单及 CSV 逐项比对，新增 17 条意见及待查说明，两项标记出处范围待核。全库累计 128 条意见，74 条引文待核读。两档 17 条意见在只读 API 和 DSH 原生详细观察逐项一致。Chromium 宽屏和窄屏分别复验 8 条，覆盖待核提示、编制补充出处和旧版隔离。四份隔离存档恢复前后字节一致，189 项相关回归、303 个封存版本与三个登记文件通过校验。证据见 `.cache/qa/jizhong-roster-source-review-20261127/`。

## 2026-11-27 第二次战役、包座与第五次战役编制引文

第二次战役 `KW02-second/1.2.4` 核读 6 项。东线综述分列军级与阶段单位，美方人员记述可分别核对团级战斗队编组及所属分队。分队与战斗队各自范围依出处查阅。 [全国征兵网综述](https://www.gfbzb.gov.cn/zbbm/gfzs/201403/20140314/819925728.html) · [美陆军人员纪念记录](https://www.army.mil/article/246784/ny_national_guard_honors_korean_war_mia_soldiers_return) · [DPAA 身份通报](https://www.dpaa.mil/News-Stories/ID-Announcements/Article/1315679/funeral-announcement-for-soldier-killed-in-korean-war-sadewasser-w/)

包座 `LM07-baozuo/1.3.1` 核读 6 项。红30军所列各团与两师的具名范围在文献中有差别，部分团的师级归属仍标待核。另列9月3日才到达的增援记载，与原守备及更早投入分开。 [《第十七章　过草地》](https://dangshi.people.com.cn/BIG5/n1/2016/0826/c406330-28669055.html) · [中国军网包座资料](https://www.81.cn/yljnt_208627/lsda_208656/16421653.html) · [新华网包座回顾](https://www.xinhuanet.com/20261008/9a5d1d00899e49abade1cca01d1d7c97/c.html)

第五次战役 `KW05-fifth/2.3.3` 核读 5 项。第63军各师在雪马里与铁原两段分别列述，第188师的预备、接替及所属团记载各保留日期。英第29旅的原属、附属和支援关系沿用博物馆文章分列。 [雪马里资料](https://www.81.mil.cn/2021zt/2021-09/07/content_10087100.htm) · [铁原资料](https://cpc.people.com.cn/n1/2022/1106/c443712-32559739.html) · [英国国立陆军博物馆](https://www.nam.ac.uk/explore/battle-imjin)

45 档 202 项与 CSV 逐项比对。新增 17 条意见及待查说明，一项标记出处范围待核。历史只读 API 与 DSH 原生详细观察逐项一致。Chromium 两个视口分别核对 9 条意见、新旧版本和补充出处。六份隔离存档恢复前后字节一致，303 个封存版本和三个登记文件通过校验。全库 145 条已有引文意见，57 条待核读。

## 2026-11-27 长征六档编制范围与嘉陵江异文

懋功、1935 年和 1936 年两次渡金沙江、嘉陵江、乌江及直罗镇追加 14 条编制出处意见。懋功的两条新增意见按 8 月编组计划核读，6 月会师范围独立保留。两次渡金沙江分别核对渡江事务指挥和编制记载。乌江注明三个团出自刘亚楼的回忆，直罗镇保留第 117 师另一路的出处范围。 [夏洮战役计划](https://www.forestry.gov.cn/c/www/dszl/9451.jhtml) · [中央红军巧渡金沙江](https://www.dswxyjy.org.cn/n1/2026/0723/c244516-40766567.html) · [红二、六军团渡金沙江](https://zhuanti.mct.gov.cn/history_detail/776.html) · [刘亚楼《渡乌江》转录](https://www.gzhongsejiyi.com/item/3671) · [直罗镇战役](https://www.cac.gov.cn/2016-08/22/c_1119432539.htm)

嘉陵江 `LM10-jialing/1.3.2` 将塔子山第 263 团与第 268 团两种记载并列。第 268 团的来源标记为「档案外对读」，链接随当前档案版本的编制复核意见展示；版本封存出处和编制身份继续按原登记读取。新增验证拒绝复用封存来源编号、非法链接或缺少适用范围的外部引文。另记第 89 师在来源中具名而未列入本版第 30 军下级。 [中国军网资料](https://www.81.mil.cn/2022zt/2021-10/17/content_10204931.htm) · [国防部网站地方史回顾](https://www.mod.gov.cn/gfbw/gfjy_index/xjdx/4872576.html) · [解放军报嘉陵江综述](https://cpc.people.com.cn/n1/2025/0322/c443712-40444339.html)

100 项史料专项回归、前端类型检查和隔离生产构建通过。六档 15 条当前意见（其中 14 条新增）在只读 API 与 DSH 原生工具宿主逐项一致。Chromium 两个视口各检查嘉陵江三条意见、档案外链接、旧版隔离、错误摘要和迟到响应。七份隔离存档恢复前后字节一致。45 档和 202 项 CSV 逐项比对，仅六档的复核意见与待查说明有增量。303 个封存版本及三个登记文件通过校验。累计 159 条已有引文意见，43 条待核读，11 条标记出处范围待核。测试产物见 `.cache/qa/long-march-parent-scope-review-20261127/`。

## 2026-11-27 抗日战争十三档编制引文复核

徐州会战和台儿庄战役各复核三项。第五战区所列部队分别对应档案目录中的不同方向和日期。日方目录及日次记录可核对第5师团坂本支队、第10师团濑谷支队的师团身份。4月1日起的资料仍按载录时段查阅。 [国家档案局台儿庄专题](https://www.saac.gov.cn/zt/2014-09/03/content_65289.htm) · [坂本支队电报目录](https://www.jacar.archives.go.jp/das/meta/C11111465600) · [日方作战经过概要](https://www.jacar.archives.go.jp/das/meta-en/C11110927600)

车桥把一师主持的临时编组和三师友邻策应分别记述。湘西说明会战指挥范围、军师身份和局部投入各自依哪份资料，并增列第四方面军指挥系统表目录供对读。其余意见补及淞沪、太原、第一次长沙、昆仑关、衡阳、百团大战、高沟、松山及张家口。车桥第3师与阳泉日军第4独立混成旅团的具体下级范围仍标待核。 [车桥战役](https://www.dswxyjy.org.cn/n/2015/0722/c244523-27342895.html) · [湘西会战指挥系统表](https://www.saac.gov.cn/zt/2014-09/15/content_67069.htm)

45 档与 202 项 CSV 逐项比对，13 档新增 22 条意见。101 项专项回归通过。只读 API 与 DSH 原生工具宿主逐项核对新增意见，14 份隔离存档恢复前后字节一致。浏览器首轮校验把两条「档案外对读」误设为单元素，改为检查两条链接后，1440 与 390 像素均通过，旧版隔离和摘要拒收通过。303 个封存版本与三份登记摘要通过校验。累计 181 项已有审查意见，21 项待核读，全部位于六个抗美援朝档案。证据在 `.cache/qa/anti-japanese-parent-scope-20261127/`。

## 2026-11-27 抗美援朝六档编制引文复核

第三、第四次战役、夏秋防御、秋季战术反击、上甘岭和夏季反击追加 21 条审查意见。砥平里并列美陆军纪念报道及嘉奖原令，注明报道误写 1950 年，原令列 1951 年 2 月。法军营和炮兵按文献所列的配属、支援与参战范围阅读。马良山分别呈现第 571 团所属、澳军第 3 营参加及协同支援。 [砥平里嘉奖原令](https://mcoecbamcoepwprd01.blob.core.usgovcloudapi.net/library/GeneralOrders/GO%201948-1952-C.pdf) · [澳大利亚退伍军人事务部马良山专题](https://anzacportal.dva.gov.au/wars-and-missions/korean-war/operations/battle-maryang-san-1951)

高阳垈西山新增美方军史与个人档案对读，分别标出美第 65 步兵团 B 连的建制隶属和临时指挥；中方第 348 团第 8 连的营级归属仍待编制或交接记录。上甘岭按美方军史分列 10 月 14 日与 15 日参战和配属单位。金城档案区分两个团的原属与所载临时编组。 [美陆军朝鲜战争军史](https://history.army.mil/portals/143/Images/Publications/catalog/20-3.pdf) · [美方个人查核档案](https://dpaa-mil.sites.crmforce.mil/dpaaProfile?id=a0Jt0000009QMQWEA4) · [国防部金城战役回顾](https://www.mod.gov.cn/gfbw/gfjy_index/js_214151/4843489.html)

102 项专项回归通过。六档的 21 条意见在只读 API 与 DSH 原生工具宿主逐项一致。1440 与 390 像素各复验高阳垈西山三条意见、档案外链接、旧版隔离、摘要拒收和迟到响应。七份隔离存档恢复前后字节一致。303 个封存版本及三份登记文件通过校验。全目录 45 档与 CSV 逐项比对，202 项现有引文均已有审查意见，其中 17 项的来源范围仍待核。202 项仍需要能证明完整名册或余部的材料。证据在 `.cache/qa/korean-parent-scope-final-20261127/`。

## 2026-11-27 直属名单与阶段关系的查阅

历史编制面板按所选阶段展示建制隶属、临时指挥或支援，逐条列出出处定位和适用范围。DSH 原生详细观察返回当前关联阶段的条目。编制复核 CSV 单列各阶段关系。全库 202 项待补名单或余部记录中，16 个上级已有 73 条阶段关系。其中无常设直属名单的 7 项里有两项已有阶段关系。红二方面军可分别查询甘孜整编所列的三个单位和将台堡阶段的所载单位。懋功右路军的四项关系按夏洮计划的临时指挥展示。完整直属、未列余部、人数及部署仍按原有证据精度显示。 [《中国共产党简史》](https://www.hbsjcj.gov.cn/sitesources/hbsjcj/page_pc/ztzl/dsxxjyzt/bnds/articlef5c9a6e1f6f748f9a7d22fb6da172b4e.html) · [夏洮战役计划](https://www.forestry.gov.cn/c/www/dszl/9451.jhtml)

会师档案另复核《红军长征过静宁》所载 10 月 17 日第 1 师第 1 团记述，以及新华网刊文所载 8 月底第 73 师第 217 团。两处分别受文献所载日期约束，10 月 7 日至 9 日的完整会合名单仍待同期记录。 [静宁县方志资料](https://www.gsjn.gov.cn/zjjn/jnfz/art/2022/art_f50ab4aff934446c8967070a69859278.html) · [新华网所刊张元和资料](https://www.xinhuanet.com/mil/2016-10/04/c_129310897_4.htm)

106 项专项回归、前端类型检查和隔离构建通过。原生工具宿主在三个固定阶段返回对应八条关系，简版观察沿用原有字段。Chromium 在 1440 与 390 像素下切换三个阶段，核对日期、关系类型、出处链接和缺载提示，两个隔离存档可原样恢复。45 档与 202 项 CSV 逐条比对及 303 个历史封存版本校验通过。首轮回归发现省略阶段的精简资料无法出表，修复后全组重验通过。证据在 `.cache/qa/dated-roster-relations-20261127/`。

## 2026-11-27 会师团级文书与版本回归

会师 `LM15-reunion/1.5.3` 增录三条固定文书。县志载 9 月 18 日红一军团第 1 师第 1 团活动于界石铺、高家堡等地，静宁地方史载 10 月 17 日该团参加接待红六军团。新华网刊文只载 8 月底红十五军团第 73 师第 217 团参与临时编组，具体日期继续留空。原文所载日期、地域和隶属关系分别呈现。 [《静宁县志》第399页](https://www.gsdfszw.org.cn/gsxz/pls_267/jnx/201708/P020171123338083164114.pdf) · [静宁地方史](https://www.gsjn.gov.cn/zjjn/jnfz/art/2022/art_f50ab4aff934446c8967070a69859278.html) · [新华网刊文](https://www.xinhuanet.com/mil/2016-10/04/c_129310897_4.htm)

新增版的第 73 师名单复核直接引用当版文书。来源标题、链接与定位取自封存记录。跨文书引用和重复出处会被拒收。甘孜、会宁、将台堡的窗口继续按注册版本解析，三组错配校验拒收后，配置入口均可使用原绑定读取。原版封存、目标登记和编制复核记录逐项比对通过。

121 项定向回归通过。新版 17 条固定回放、17 次只读预览、中途和末帧恢复通过。原生工具宿主验证三条文书翻页，并与 HTTP 编制出处逐项对读。Chromium 在 1440 和 390 像素复验两个档案版本，预览只发读取请求，两个隔离存档字节一致。全目录重导 202 项编制复核，另外 44 档清单逐项一致，304 个封存版本校验通过。全库最新版共 476 条固定条目。证据位于 `.cache/qa/reunion-regimental-archive-20261127/`。

## 2026-11-27 编制复核封存门禁与全目录回放

`python tools/freeze_replay_sources.py --check` 与新增来源包登记均核对编制复核的初态版本、摘要和同版文书。错误报告包含档案和版本。隔离夹具验证跨文书引用会在生成封存包前被拒绝，校验已封存版本时会报告损坏，并拒收找不到对应初态的复核登记。失败前后封存包和索引字节一致。59 项定向回归、发布边界检查和 304 个封存版本校验通过。

`tools/qa/history_source_replay_audit.py` 使用隔离 API 逐场运行 45 个最新档案。476 条固定回放、476 次只读预览和 90 次磁盘恢复通过。每版在中点和末帧各恢复一次，所有版本及来源包摘要与独立过程审计一致。模型、AFSIM、可编辑语料和当前地点目录的调用均为零。

同次串行验收中，武汉 `1.6.4` 约 135 秒、末帧检查点约 23.3 MB，万家岭 `2.3.3` 约 69 秒、约 13.0 MB。耗时包含逐条提交、只读预览和两次恢复，供定位大档案回放开销。证据位于 `.cache/qa/archive-review-publication-20261127/`。

## 2026-11-27 固定史料提交与轨迹写入性能

纯史料检查点用只读预览验证来源绑定，省去校验时额外生成的首帧名册。当前与上一帧仍按完整来源帧校验。固定史料的轨迹保留原始字段，使用紧凑 JSON 原子写入。定向回归覆盖来源或帧被改写时拒收、轨迹对象分离、原子写入失败与重试、旧检查点加载。

同一检查点交错运行修改前后各 5 次。武汉 `1.6.2` 推进中位耗时 1.432 → 1.175 秒，万家岭 `2.3.2` 末段 2.824 → 2.689 秒。单条轨迹字节数分别为 2,336,937 → 1,415,579 和 1,278,020 → 779,722，检查点字节数逐组相同。前后帧、记录正文、轨迹内容和只读预览逐项一致，轨迹写入时间按各次真实测量保留。万家岭这一轮的两项磁盘恢复计时均略高，恢复仍有优化空间。

104 项定向回归通过，另复核固定史料轨迹与会话快照的内部对象分离。武汉 `1.6.4` 在隔离 Chromium 桌面布局推进并刷新，恢复到同一条。390 像素宽复核查找、预览和返回保存位置，浏览器无异常，只有主动推进产生一次写入。证据位于 `.cache/qa/archive-late-step-performance-20261127/`。

全目录最新 45 档复测通过 476 条回放、476 次只读预览和 90 次恢复。两次串行验收分别用时约 329 和 303 秒，含提交、预览和恢复。逐档版本、回放摘要、封存包摘要及末帧检查点大小一致。DSH、AFSIM、编辑语料和实时地点目录调用均为零。

## 2026-11-27 会师文书所载单位与地域

会师 `LM15-reunion/1.5.4` 为 9 月 18 日和 10 月 17 日两条文书补充四项单位与地域关联。9 月 18 日的县志记载按团级名称关联界石铺、高家堡。10 月 17 日的地方史在静宁条下分别呈现红 6 军团到达与第 1 师第 1 团参加接待。具体会面地点、分队到场和兵力缺载。档案名册已有红 6 军团身份，第 1 团保留文书具名的粒度。 [《静宁县志》第399页](https://www.gsdfszw.org.cn/gsxz/pls_267/jnx/201708/P020171123338083164114.pdf) · [静宁地方史](https://www.gsjn.gov.cn/zjjn/jnfz/art/2022/art_f50ab4aff934446c8967070a69859278.html)

相关信息可按文书具名或同版编制编号在前端和原生只读检索中查询。身份名称错配、借用其他地点的出处和附加坐标字段均拒收。新老档案复用同一封存来源包，原条目、历史名册及阶段逐项一致。

125 项定向回归、305 个版本封存及对应目标绑定校验通过。新版 17 条固定回放、17 次只读预览和中途与末帧恢复通过。Chromium 在 1440 和 390 像素复验新旧两版的按编号查找、出处和返回保存位置。原生工具宿主与 HTTP 的文书地域结果一致，两份隔离存档字节一致。全目录审计相比上版只改变会师档案，仍为 45 档、476 条。证据位于 `.cache/qa/reunion-document-mentions-20261127/`。

## 2026-11-27 武汉、受降与停战文书的具名机构

武汉 `1.6.5` 补录难民区委员会在汉口、武昌的提案，武汉八路军办事处启事所列的武汉和湖南，以及领事电报中委员会拟接管汉口难民区的记载。前端分别展示提案、启事和拟接管的范围。 [难民区提案](https://history.state.gov/historicaldocuments/frus1938v03/d231) · [办事处启事](https://www.whda.org.cn/dawh/whjy/202512/t20251223_2699340.shtml) · [汉口领事电报](https://history.state.gov/historicaldocuments/frus1938v03/d326)

受降总览 `1.6.7` 区分芷江洽谈与上海市党政接收委员会呈文。夏季反击档案 `1.4.7` 在板门店签署条目下登记双方代表团。六条文书新增十项机构与地域关联。机构具有独立类型，校验拒绝为这类条目绑定推演编制身份。 [芷江洽降](https://www.saac.gov.cn/zt/2014-08/25/content_63805.htm) · [上海呈文](https://www.saac.gov.cn/zt/2014-08/28/content_64541.htm) · [停战协定签署栏](https://www.archives.gov/milestone-documents/armistice-agreement-restoration-south-korean-state)

127 项定向回归、308 个封存版本和目标绑定校验通过。三个新版共 64 条回放、64 次预览和 6 次恢复通过。浏览器在 1440 和 390 像素下核对武汉新旧版、提案范围和出处，原生只读工具与 HTTP 返回一致，隔离存档字节一致。其余 42 档审计逐项一致，三份新版均复用原封存来源包、单位和阶段。证据位于 `.cache/qa/document-organizations-20261127/`。

## 2026-11-27 早期史料阅读帧的存档校验

修复固定史料存档对早期阅读帧的检查。原校验会核对相邻记录、档案、事件和正文，早期帧上的文书地点、单位出处等字段仍可被成对改写。新版用该局封存档案重建所有早期帧，并复用同一份编制与文书索引。错误报告标明阅读条目和首个不一致字段。

隔离反例修改文书地点、单位出处及部署标记，同时保留相邻帧的一致性。三例均被导入预览、确认导入和磁盘恢复拒收。磁盘检查保留原文件。128 项相关回归通过，确认导入反例另行复验通过。

相同旧版检查点交错测试各 5 次，回放内容、存档体积和读写轨迹一致。武汉开头推进中位耗时 1.20 → 1.31 秒，万家岭末段 2.91 → 2.74 秒，本轮计时只用来复核校验开销。证据位于 `.cache/qa/archive-earlier-frame-check-20261127/`。

全库 45 个最新档案通过 476 条回放、476 次只读预览和 90 次磁盘恢复。版本、封存包、回放摘要和末帧检查点体积与各档同版基线逐项一致。模型、AFSIM、编辑语料和当前地名服务调用均为零。

## 2026-11-27 统计期间、文书题录与归档阶段

只读统计详情单列统计期间、文书题录日期、归档阶段和日期关系。固定档案预览与原生文书、数字检索沿用审计的日期解析。万家岭有两条累计统计与归档阶段部分重叠，另两条在挂接阶段开始前结束。湘江研究的刊发日期与所涉统计期间分别显示。10 条关联统计中，3 条在阶段内、2 条部分重叠、2 条早于归档阶段、3 条缺可比较日期。 [万家岭论文印本第124至125页](https://www.krzzjn.com/uploadfile/2018/0604/20180604092232868.pdf#page=14)

修复两处已有的资料核对问题。停战档案 `1.4.7` 依据相同封存包、阶段和出处承接原日期复核意见。哈达铺回归改用最新档案中的文书与关联叙述定位，避免把旧版帧号当成新版固定标识。全目录 6 项事件日期差异均已有版本对应的复核。

148 项相关回归及 308 个封存版本校验通过。45 档共 476 条只读预览的原有内容逐项一致，3 条文书返回新日期对照。前端类型检查、构建及 1440 和 390 像素浏览器验收通过。原生工具返回与 HTTP 相同，隔离存档字节一致。证据位于 `.cache/qa/archive-measurement-period-display-20261127/`。

## 2026-11-27 阶段日期复核的只读查阅

固定史料预览与 DSH 原生 `retrieve_history` 现在并列显示档案阶段日期、关联事件日期、复核意见和出处定位。两条路径共用阶段与事件出处校验，并按初态和来源包摘要匹配具体版本。登记读取异常或引用了本阶段日期及本事件以外的出处时，仍可读取原条目。

160 项回归及 308 个封存版本校验通过。逐条检查 45 档最新版的 476 个事件时，恰有六条返回复核，均与既有审计逐值相同。全量审计输出逐字节一致。万家岭 2.3.3 在 1440 和 390 像素宽度下通过键盘打开、出处核对和返回保存位置。2.3.2 未收到新版意见。原生工具与 HTTP 返回一致，浏览器无写请求，隔离检查点字节一致且可恢复。证据位于 `.cache/qa/archive-phase-date-review-20261127/`。

## 2026-11-27 中央红军巧渡金沙江文书与渡运记载

档案 `LM04-jinsha1935/1.3.3` 增列 4 月 29 日中革军委指示与 4 月 30 日总政治部训令。分别登记刊本印刷第 145—147 页和第 148—150 页。5 月 2 日电报登记计划，5 月 5 日电报所报渡毕对象为军委纵队。三条皎平渡原有叙述新增同篇回顾的上下文，渡运日期沿用各条所载范围。 [公开刊本](https://www.marxists.org/chinese/pdf/ccp/3/12.pdf) · [云南党史回顾](https://www.ynds.yn.gov.cn/html/zhongyanghongjunqiaodujinshajiang/2025/4/28/d8f9bf84-a40f-4139-8960-b6c7c22dc4eb.html)

新版 10 帧回放、10 次只读预览和中点、末帧恢复通过。浏览器在 1440、390 像素宽度验证文书间跳转和返回保存位置，DSH 原生工具与 HTTP 所列关联一致。另 44 档审计逐项相同，旧封存、编制复核和目标登记逐项保留。全库 309 个封存版本通过校验，最新版目录共 478 条。证据位于 `.cache/qa/jinsha1935-archive-context-20261127/`。

201 项史料、回放、版本绑定和资料队列回归通过。45 档 309 个版本的结构审计未发现意外模板错误。完整历史过程的可执行阶段仍为 0/135。

## 2026-11-27 万家岭开端史料与详报范围

档案 `AJ07-wanjialing/2.3.4` 将 9 月下旬万家岭和 10 月初白水街的概述关联到同篇专题导言，登记六个具名单位各自所涉地域。9 月 27 日按电报题录日期记录。公开影像第 3 页的 9 月 28 日批注另列，批注用途待核。第二十九军团详报封面列出白水街、万家岭、甘木关及 9 月 25 日至 10 月 16 日的覆盖期间，成文日期保持未知。 [专题导言](https://www.saac.gov.cn/zt/2014-09/05/content_65505_17.htm) · [电报公开影像](https://www.saac.gov.cn/zt/2014-09/05/content_65500_3.htm) · [详报封面](https://www.saac.gov.cn/zt/2014-09/05/content_65505.htm)

新版 43 条回放、43 次只读预览、中点与末帧恢复通过。浏览器在 1440 和 390 像素宽度验证单位出处、详报跳转与返回保存位置，无写请求。DSH 原生只读检索与 HTTP 返回的单位和地域关联一致。其余 44 档审计逐项一致，310 个封存版本校验通过。两个万家岭推演窗口仍固定于 2.3.3，差异审计只发现查阅资料增量。证据位于 `.cache/qa/wanjialing-opening-archive-20261127/`。

250 项史料、回放、版本绑定、资料队列和全目录结构回归通过。其中第二次长沙旧版和新版分别从各自来源解析目标，全目录未发现意外模板异常。

## 2026-11-27 阶段日期复核封存门禁

登记来源包和执行 `tools/freeze_replay_sources.py --check` 时，逐版核对日期复核意见与初态、来源包、阶段及事件摘要。复核须对应日期范围确有差异的回放事件，引用须属于该阶段日期或该事件。坏条目报告具体档案与版本。

隔离反例覆盖沿用旧版摘要、给范围一致的事件登记复核、引用同档其他事件的出处和找不到初态的版本。登记失败时不写出封存包与索引，检查失败时原文件字节一致。同一档案的旧存档仍能恢复，原条目可以继续查阅。176 项相关回归通过，45 档 310 个封存版本及其中 8 条日期复核登记通过。全目录过程审计与本次修改前逐字节一致。证据位于 `.cache/qa/phase-review-publication-20261127/`。

## 2026-11-27 武汉会战总览与田家镇附录

武汉 `AJ06-wuhan/1.6.6` 为 6 月外围、江北田家镇和江南万家岭三条概述补列同版出处。田家镇只读史料附录引用涂文学文章印刷第 32、33、36 页，分别保留 9 月 15 日先期交战及 17 至 29 日主要过程。新增 7 项文献所载单位与地域关联，记录各自的范围。 [专题导言](https://www.saac.gov.cn/zt/2014-09/03/content_65304_2.htm) · [新华网回顾](https://www.news.cn/20250729/8cf25eaa832449aca9734ac831aa1de4/c.html) · [武汉文史资料](https://www.whzx.gov.cn/zxzl/wsl/whwszl/202507/P020250707546220457948.pdf)

40 条回放、40 次预览、中点与末帧恢复通过。1440 和 390 像素浏览器验证阶段筛选、按单位查找、文献跳转和返回保存位置。DSH 原生只读检索与 HTTP 结果一致。204 项回归和 311 个封存版本校验通过，其余 44 档审计逐项一致。武汉北线窗口 1.8.0 继续绑定档案 1.6.3，最新回溯版本差异归为只读增量。证据位于 `.cache/qa/wuhan-tianjiazhen-archive-20261127/`。

## 2026-11-27 铁原日期范围与方位校订

第五次战役 `KW05-fifth/2.3.4` 将 6 月 11 日来源所载新防线方位校为铁原北部，保留文字地名及出处。6 月 12 日转向伊川的来源以第63军为对象，去掉了原条目中未逐师证实的投入关联。新增附录分别列全战役 6 月 10 日结束、军史总览所记 6 月 11 日铁原城区事件，以及美方部队史所记 6 月 12 日早晨具名巡逻分队入城。第63军当日19时30分奉命转向伊川继续独立登记。 [中方战史回顾](https://cpc.people.com.cn/n1/2022/1106/c443712-32559739.html) · [美国陆军军史总览](https://history.army.mil/Research/Reference-Topics/Army-Campaigns/Brief-Summaries/Korean-War/) · [部队史印刷第151页](https://history.army.mil/portals/143/Images/Publications/catalog/70-116-1.pdf)

新版 21 条回放、21 次只读预览以及中点、末帧恢复通过。隔离浏览器在 1440 和 390 像素宽度验证附录筛选、具名分队检索和跨文献跳转，无写请求。DSH 原生只读检索与 HTTP 内容一致。其余 44 档审计逐项一致，312 个封存版本校验通过。前版 17 帧按其原封存记录查阅。证据位于 `.cache/qa/iron-date-scopes-20261127/`。

248 项回归通过。铁原版本清单回归继续要求既有版本可读取，并验证唯一默认版本为 1.0.0。

## 2026-11-27 单位事实缺口的出处导出

资料补全工具新增 `unit-fact-review.csv`。每行固定到档案版本、初态摘要、来源包摘要和单位标识，分别列名册出处、阶段状态出处、已关联事件和同版文书。事件记录保留阶段日期、原回放日期、事件类别、记载范围、条目号和出处。文书仅在明确绑定本版名册身份时进入该单位的线索。

45 档 670 行覆盖 2,009 个缺失字段。逐行比对封存档案，核对 3,111 项阶段状态和 501 项事件关联。14 个单位有同版文书线索，其中 8 个尚无结构化事件关联。原缺口与证据分类保持一致。172 项回归通过。导出、引用复验和日志位于 `.cache/qa/archival-unit-fact-provenance-20261127/`。

## 2026-11-27 田家镇只读附录的日级事件

武汉 `AJ06-wuhan/1.6.7` 补录 9 月 15 日先期交战、18 日江北守军指挥归口、26 日具名指挥记载及 29 日北岸核心要塞失守。第2军与第57师在26日的指挥关系另列出处与范围。第9师和日军第6师团只登记文献所载部分部队。第2军与第57师作为指挥记载关联。 [《武汉文史资料》](https://www.whzx.gov.cn/zxzl/wsl/whwszl/202507/P020250707546220457948.pdf) · [湖北日报所载回顾](https://news.hubeidaily.net/pc/c_4469386.html)

44 条回放、44 次预览及两次恢复通过。1440 和 390 像素宽度均可按附录与事件查找，前端显示的单位范围与 DSH 原生只读检索一致。浏览器首次断言遗漏界面范围后缀，修正定位后通过。附录仍不能生成推演配置。旧初态名册与非附录阶段逐项一致，武汉北线 1.8.0 继续使用原绑定 1.6.3。207 项回归和 313 个封存版本校验通过，其余 44 档审计逐项一致。证据和最新资料补全 CSV 位于 `.cache/qa/tianjiazhen-dated-records-20261127/`。

## 2026-11-27 武汉会战七月指挥与行动记载

武汉 `AJ06-wuhan/1.6.8` 增列三项只读史料。7 月 4 日取《憲兵半年刊》印刷第 68 页表一的题列日期，第2军、第11军按表列上级节点登记。7 月 19 日是《武汉文史资料》印刷第 33 页转述的发令日期，第106师团按预定任务的对象登记。7 月 27 日按张莘回顾文章保留第106师团在德安方向的日期和所载范围。三项均引用公开刊本。同期发令原件和师团下级实到情况待核。 [指挥系统表](https://www.mnd.gov.tw/en/File/25961) · [九江战役文史研究](https://www.whzx.gov.cn/zxzl/wsl/whwszl/202504/P020250402579342749505.pdf) · [德安方向回顾](https://cpc.people.com.cn/n1/2023/1221/c443712-40143730.html)

新版 47 条回放、47 次预览和两个磁盘恢复点通过。隔离浏览器在 1440 和 390 像素宽度分别查阅指挥系统条目与行动条目，原生只读工具核对两个军级身份，浏览器无写入，存档字节一致。首轮浏览器定位同时匹配两个记录，改为按具名范围定位后通过。武汉北线 `1.8.0` 仍按 `1.6.3` 绑定，三份既有登记逐项一致，另外 44 个档案的阶段过程审计逐项一致。208 项相关回归、314 个封存版本和目标资料绑定均通过校验。

重新核对逐单位清单的 670 行及其出处。仅有同版文书线索而无结构化事件关联的单位从 4 个降到 1 个，剩余万家岭第32军的白水街记载精确到 10 月初。人员、装备及阵位缺口仍为 2,009 个字段。证据位于 `.cache/qa/wuhan-formation-records-20261127/`。 [国家档案局专题](https://www.saac.gov.cn/zt/2014-09/05/content_65505_17.htm)

## 2026-11-27 万家岭白水街时段与原条目绑定

万家岭 `AJ07-wanjialing/2.3.5` 沿用白水街原回放条目，登记史料所载的第32军等部、日军第27师团一部和白水街地域。条目继续显示“1938年10月初”，具体日期、下属部队到场、人数和阵位缺载。国家档案局专题导言为本条出处，第二十九军团详报题录保留原有覆盖范围。 [专题导言](https://www.saac.gov.cn/zt/2014-09/05/content_65505_17.htm) · [第二十九军团详报题录](https://www.saac.gov.cn/zt/2014-09/05/content_65505.htm)

修复原叙述绑定结构化事件后文书入口丢失的问题。回归覆盖正文和日期保留、两向文书入口、篡改原日期拒收与附录不可生成计算配置。新版 43 条回放、43 次只读预览和两个磁盘恢复点均通过。隔离浏览器在 1440、390 像素宽度通过文书双向跳转，原生只读检索返回相同两项投入范围，存档字节未变。

万家岭两个当前计算窗口继续使用 `2.3.3`，原阶段日期复核已登记到新版摘要。四份既有登记和另 44 个档案的审计逐项一致，224 项相关回归、315 个封存版本及目标资料绑定均通过。495 条最新版回放中有 195 条结构化事件，14 个有同版文书线索的单位均已关联结构化事件。单位事实缺口仍为 2,009 项。验收日志与逐单位 CSV 位于 `.cache/qa/wanjialing-baishuijie-period-20261127/`。

## 2026-11-27 按单位跨阶段查阅史料数值

历史编制面板增加关联单位筛选。从单位条目进入时自动显示本档各阶段的关联数值，并把键盘焦点移到单位筛选。条目分别显示统计期间、归档阶段、统计对象和出处，多单位记录在标题旁提示。原生 `retrieve_history` 使用 `kind=measurements`、`across_phases=true` 和 `unit_id`，每条结果保留归档阶段及已登记的关联文书。跨阶段分页同时绑定初态摘要、单位和检索条件，拒收混用阶段或变更单位的续页。

45 个最新封存档案抽取比对 53 项阶段数值、70 次单位查询、137 页结果，含 38 个暂无阶段数值的档案。141 项相关回归、8 项既有界面合同、前端类型检查、隔离构建和原生插件注册验证通过。Chromium 在 1440 和 390 像素分别验证万家岭 `2.3.5` 的单位入口、切换筛选、统计对象、文书预览和返回位置，并检查 `1.0.0` 空状态。首轮脚本仅预期第66军自身两项统计，复核后补验其另外两项多单位关联记录。浏览器无写入，两份隔离存档字节一致并恢复成功。

该入口使用固定版本已有数值，档案现员字段及已有对局保持原记录。证据位于 `.cache/qa/wanjialing-unit-measurements-20261127/`。

## 2026-11-27 泸定桥与百丈关分队统计

大渡河—泸定桥 `LM05-dadu/1.3.2` 分列《战士》第186期刊本所记先行过桥21人和唐进新回忆所述突击梯队22人。两条分别绑定文书和数字出处，保留5月29日的统计日期与同期报道6月3日刊发日。新版校正旧数字的采访归属。两份材料未核清逐员对应关系。 [文献选编刊本](https://en.marxists.info/chinese/pdf/ccp/3/12.pdf) · [新华社采访](https://www.xinhuanet.com/politics/2019-01/02/c_1123938981.htm)

百丈关 `LM11-baizhang/1.3.2` 依据邓玉平所记秦忠回忆，单列第93师交通队50多人、牺牲17人和负伤20多人。范围限定为所述交通队，确切统计起止日期未载。新版继续保留原百丈关阶段日期复核。 [解放军报报道](https://www.mod.gov.cn/gfbw/gfjy_index/16296109.html)

两档新版 16 条回放、16 次只读预览、4 次磁盘恢复通过。隔离 Chromium 分别在 1440 和 390 像素下验证直接进入统计附录、单位筛选、数量限定词、出处、文书预览及回到保存位置。前端类型检查、隔离构建、长征资料生成一致性和 317 个封存版本及目标绑定校验通过。首轮回归发现一项反例仍修改旧版复核登记，调整夹具读取当前封存版后，247 项相关回归通过。原阶段和单位档案逐项一致，其余 43 档过程审计结果一致。全库现有 9 档登记阶段数值，共 58 条。证据位于 `.cache/qa/dadu-baizhang-statistics-20261127/`。

## 2026-11-27 平型关与乌江伤亡记载

平型关 `1.1.3` 并列中国军网所载八路军伤亡 600 多人与求是网所载第115师伤亡 400 多人，保留各报道的统计对象和出处。乌江 `1.1.5` 分列回龙场一次渡江的 8 人遇难与江界河首批 3 筏抵达中流前无伤亡。乌江两项统计的对象均未列入固定名册，界面按文献所载范围展示。四条数值仅用于史料查阅。 [平型关档案](data/historical_initial/AJ03-pingxingguan/1.1.3.json) · [乌江档案](data/historical_initial/LM02-wujiang/1.1.5.json)

两档新版 25 条回放、25 次只读预览、4 次磁盘恢复及桌面、窄屏浏览器验收通过。266 项相关回归通过。其余 43 档过程审计逐项一致，319 个封存版本及目标资料绑定校验通过。证据位于 `.cache/qa/pingxingguan-wujiang-figures-20261127/`。

## 2026-11-27 按关联事件出处定位原回放

回溯的「查找史料条目」和 DSH 原生 `retrieve_history(kind="events")` 可按同版关联事件的出处编号、题名和定位检索。原生工具同时返回 `sources` 和 `operation_sources`，分别给出原条目出处和关联事件出处。非空事件查询旧续页需从第一页重新检索，原档案版本和存档继续按既有绑定读取。

用万家岭 `2.3.5` 白水街条目的原文定位验证新版命中及 `2.3.4` 无结果。前端 1440 和 390 像素均通过检索、只读预览、关联文书双向跳转和返回保存位置。隔离存档恢复通过，文件字节一致。前端类型检查、隔离构建及 148 项相关回归通过。证据位于 `.cache/qa/operation-citation-search-20261127/`。

全目录最新版共核对 45 档、195 个关联事件、217 条事件出处及 183 次唯一定位查询，命中集合与封存关系一致。

## 2026-11-27 按固定名册身份查找事件与文书

回溯面板新增「关联部队」筛选，可与条目类型、档案阶段和关键词组合使用。DSH 原生 `retrieve_history(kind="events", unit_id=...)` 可按同一名册编号查询。匹配范围为事件明确登记的单位和文书明确绑定的具名单位。仅出现相似名称、只登记上级或只带补充出处的条目保持原范围。续页固定档案与单位编号，清除关键词时保留单位筛选。

核对 45 个最新版档案的 670 个名册身份与 677 页检索结果，283 个身份有匹配，共 514 对单位与事件、14 对单位与文书关联。149 项史料回归及 15 项插件和界面契约检查通过。前端类型检查和隔离构建通过。证据位于 `.cache/qa/archive-unit-filter-20261127/`。

隔离 Chromium 在 1440 和 390 像素宽度下验证了第32军筛选、关联文书筛选、切换单位的空结果、键盘打开预览和返回保存位置。首轮脚本的空结果断言遗漏同一状态栏内的版本文本，改为按状态栏匹配后通过。浏览器无写请求，存档字节一致，恢复后仍位于原条目。

## 2026-11-27 淞沪和武汉撤离记载对读

淞沪 `1.1.5` 增录高斯于11月9日、11日和12日发出的三封电报，并与原11月8日撤离、11日和12日失守异文分别关联。9日电所述撤离限定于其所载区域与时段，11日和12日电分别记录南市当日情况。两条原失守日期仍各按原来的口径查阅。 [9日电](https://history.state.gov/historicaldocuments/frus1937v03/d730) · [11日电](https://history.state.gov/historicaldocuments/frus1937v03/d737) · [12日电](https://history.state.gov/historicaldocuments/frus1937v03/d743)

武汉 `1.6.9` 将10月25日撤离概述接到同日领事电。下午2时为发报时刻，上午为文中所载军事委员会发言人宣布决定的时段。各处实际撤离完成时间继续待核。 [国家档案局会战导言](https://www.saac.gov.cn/zt/2014-09/03/content_65304_2.htm) · [25日电](https://history.state.gov/historicaldocuments/frus1938v03/d330)

不同出处通过明确的对读关系双向跳转，分别验证两端各自的出处。两档新版 63 条回放、63 次只读预览、4 次磁盘恢复通过。原生只读检索与桌面、窄屏浏览器均可打开对读条目，两份浏览器测试存档字节一致。另 43 档过程审计逐项一致，321 个封存版本及目标绑定通过校验。190 项相关回归、前端类型检查与隔离构建通过。证据位于 `.cache/qa/shanghai-wuhan-closing-context-20261127/`。

全目录模板健康门禁通过。武汉北线窗口 `1.8.0` 继续绑定 `1.6.3`，与新回溯版的差异归为只读史料变更。完整历史过程准入仍为 0/135。

## 2026-11-27 万家岭开端与白水街时段关联

万家岭 `2.3.6` 将原9月下旬条目关联到国家档案局专题导言所载的万家岭地域，以及第4军、第66军、第74军等部和日军第106师团主力。采用原条目的时段精度。确日、实到下级、逐单位人数和阵位待核。新附录可与10月初白水街条目双向查阅。 [国家档案局专题导言](https://www.saac.gov.cn/zt/2014-09/05/content_65505_17.htm)

阶段关联校验可从互不重叠的月份确定前后顺序，原文日期精度保持不变。同月且无法排定先后的时段仍明确拒收。原生只读检索及 1440、390 像素浏览器核对了四个具名关联、地点出处、双向跳转和返回保存位置。首轮浏览器断言未包含地点行的精度后缀，调整断言后通过。隔离存档字节一致并恢复成功。

新版 43 条回放、43 次只读预览和 2 次磁盘恢复通过，191 项相关回归与 322 个封存版本和目标绑定通过校验。其余 44 档过程审计逐项一致，两个计算窗口继续读取到原绑定 `2.3.3`，版本差异归为只读资料变更。证据位于 `.cache/qa/wanjialing-september-context-20261127/`。

## 2026-11-27 江西与长衡岳受降文书

受降总览 `1.6.8` 增列五项档案。9 月 14 日南昌照片题录区分江西区受降主官与照片所示降书呈递对象。9 月 15 日长沙典礼按专题导言登记。《宜黄简报》10 月 3 日和 4 日两期各按报头登记刊日，正文所述 9 月典礼保留在关联条目。长衡岳地区受降报告按题录显示为 1945 年 12 月，确切成文日待核。 [南昌照片题录](https://www.saac.gov.cn/zt/2014-08/28/content_64505.htm) · [《宜黄简报》上篇](https://www.saac.gov.cn/zt/2014-08/28/content_64506.htm) · [续篇](https://www.saac.gov.cn/zt/2014-08/28/content_64506_2.htm) · [长衡岳报告](https://www.saac.gov.cn/zt/2014-08/28/content_64508_2.htm)

文书可登记月级日期，禁止在月级日期上登记钟点。排序按所记月份分组，日级比较仍只使用明确日日期。新增五组文书关联，覆盖区划与地方仪式、典礼与后续刊文、报告题录三类查阅路径。后续文书阶段为只读，既有计算阶段与名册逐项一致。

新版 24 条回放、24 次只读预览和两个磁盘恢复点通过。原生文书检索和 1440、390 像素浏览器核对三个后续文书、长沙典礼双向跳转及月级标签。两组浏览器无写请求、无页面异常，隔离存档字节一致。193 项回归和 323 个封存版本与目标绑定通过，其他 44 档审计逐项一致。证据位于 `.cache/qa/jiangxi-changheng-reception-20261127/`。

## 2026-11-27 停战后的遣返和政治会议文书

夏季反击总档案 `1.4.8` 增列六条只读资料。第75号报告所载直接交接开始日为8月5日，8月15日是本期统计截止日。该报告所列交出方向29,630人和获释方向4,376人分别登记，保留报告方和统计范围。 [安理会 S/3148](https://digitallibrary.un.org/record/635091/files/S_3148-EN.pdf)

停战协定第60款的会议建议、8月28日联大决议、1954年4月26日及6月15日日内瓦会议分别登记。联大建议的10月28日和实际开会日期各按来源查阅。会议时刻与电报发报时间分别保留。末次全体会议与后续联大文件对读，后者记录会期及尚未达成最终政治解决。 [停战协定](https://www.archives.gov/milestone-documents/armistice-agreement-restoration-south-korean-state) · [联大第711号决议](https://digitallibrary.un.org/record/666187/files/A_RES_711%28VII%29%5BB%5D-EN.pdf) · [首场会议电报](https://history.state.gov/historicaldocuments/frus1952-54v16/d81) · [末场会议电报](https://history.state.gov/historicaldocuments/frus1952-54v16/d236)

新增两个只读阶段和七组文书关联。原名册及两个既有阶段逐项一致。新版 14 条回放、14 次只读预览、两次磁盘恢复及桌面、窄屏浏览器均通过。原生文书检索验证两项同日不同范围的统计和会议定位，隔离存档字节一致。194 项回归和 324 个封存版本与目标绑定通过，其余 44 档过程审计逐项一致。证据位于 `.cache/qa/korean-armistice-followup-20261127/`。

## 2026-11-27 逐单位补全清单的统计与地域出处

`unit-fact-review.csv` 增加 `measurement_provenance` 列，保存名册明确关联的统计日期、对象、数量限定、完整关联单位及出处。链接到固定文书的统计保留同版文书编号、条目号和所载日期。跨单位合计沿用原统计对象。名册外的统计继续在其史料附录中查阅。

事件出处增加 `event_places` 和阶段的只读标记。地名关联和坐标参考标记描述原事件的地域，逐单位阵位沿用原档案的缺载状态。复核使用对应的初态摘要与来源包摘要。

实际导出核对 45 档、670 个单位及 2,009 个缺失事实字段。35 个单位有统计线索，共 106 组单位与统计关联，其中 62 组引用多单位共同统计，45 组可按清单定位固定文书条目。五个单位有统计线索而暂无结构化事件。另核对 954 组单位、事件与地域出处。证据位于 `.cache/qa/unit-fact-measurement-evidence-20261127/`。

92 项资料补全与历史过程审计回归通过。测试分别覆盖无文书链接的湘江统计和已有固定链接的万家岭统计。

## 2026-11-27 湘江五军团与两纵队报列人数

湘江 `1.7.3` 核对公开重排表图 3 的 19 条单位人员分项，连同既有 3 条合计，均可从数值进入同版文书。五个军团分列“现有”“最后拟补充”和“小计”。军委纵队和罗迈纵队的拟补充栏空白，表列现有人数分别为 4,693 和 9,853。日期为 1934 年 10 月 8 日，适用于该表所列对象。11 月湘江阶段的人员事实仍按缺载处理。 [公开重排表图 3](https://www.ccphistory.org.cn/shds/dsxx/content/064b44dc-971a-4c00-a790-895b669edfbc.html)

新增数字沿用既有文书关联校验，同时核对数量、限定词、统计期间和同版出处。固定文书检索按每页最多 8 条读取。新版 31 条回放、31 次预览和两次磁盘恢复通过。原生只读检索核对两纵队，隔离 Chromium 在 1440 和 390 像素下分别验证筛选、数值、文书跳转和返回保存位置。四组浏览器无页面异常、无写入请求，隔离存档字节一致。其余 44 档过程审计逐项一致，324 个既有封存登记保持，现有 325 个封存版本。证据位于 `.cache/qa/xiangjiang-oct8-source-table-20261127/`。

244 项相关回归及 325 个目标版本绑定校验通过。全目录重新导出 670 项单位缺口，五军团和两纵队共 19 条已有统计增加同版文书定位，原统计值、日期、对象和 2,009 个事实字段的缺载状态保持一致。

## 2026-11-27 铁原、同心城与石鼓三项统计的出处

铁原 `2.3.5` 将第561团第3营当面敌方毙伤1300余人的出处订为周治龙的《解放军报》回顾。统计覆盖报道所述四天三夜，按报道方的概数查阅。会师 `1.5.5` 分列同心城会聚日、三军合计3万余人的未载确日统计和转载署日。红二六军团渡金沙江 `1.5.2` 将约1.8万人绑定到石鼓一带各渡口的阶段累计文书，补充同刊桌面链接，保持总指挥部自身人数缺载。 [铁原报道](https://dangshi.people.com.cn/n1/2021/1031/c436975-32269426.html) · [同心城报道](https://www.cac.gov.cn/2016-08/22/c_1119432029.htm?from=timeline) · [石鼓报道](https://www.wenlvnews.com/p/527691.html)

封存校验识别原表限定词“人左右”为约数，继续校验数量和同一可定位出处。三个新版通过 46 条固定回放、46 次只读预览及每档中途和末帧各一次恢复。原生只读查询与桌面、窄屏共六组浏览器验证通过，隔离存档字节一致。328 个封存版本和目标绑定通过校验，原 325 个登记和其余 42 档过程审计逐项一致。证据在 `.cache/qa/scoped-number-documents-20261127/`。

全目录模板健康检查通过。会师总参考阶段的引文修订触发三个既有窗口的阶段复核提示。已逐项核对三窗口使用的阶段和编制，并通过原版读取以及错版拒收检查。甘孜、会宁、将台堡窗口继续使用登记的 `1.5.0` 初态。

252 项史料相关回归和 4 项版本差异专项通过。全目录重新导出 670 个单位的资料补全清单。五个已有统计但暂无结构化事件关联的身份均可直达对应文书。2,009 个事实字段仍按原状态缺载。

## 2026-11-27 武汉中山舰沉没及文物保存记载

武汉会战 `1.6.10` 将原10月24日中山舰叙述关联到《武汉文史资料》2025年第12期第48页。金口江面按文书所记沉没水域登记，舰长萨师俊及当场殉难25人的记载可查逐项出处。1997年1月出水及后续武昌修复、金口陈列另列文书和地点。保持原名册和非附录阶段，未知钟点、全舰在册和负伤统计继续缺载。 [《武汉文史资料》第48页](https://www.whzx.gov.cn/zxzl/wsl/whwszl/202601/P020260112624978666065.pdf) · [武汉市文旅局](https://wlj.wuhan.gov.cn/zfxxgk/fdzdgknr/jgjj/zsdw/202008/t20200827_1437237.shtml)

49 条固定回放、49 次只读预览和中途与末帧恢复通过。原生只读查询及 1440、390 像素浏览器核对原条目、历史地点、统计及后续文物记录的跳转，隔离存档字节一致。234 项史料相关回归及 15 项全目录模板和绑定专项通过，后者与前者有 4 项重叠。保留已有 328 个封存登记，329 个封存版本和目标绑定均通过校验，另 44 档过程审计逐项一致。证据在 `.cache/qa/wuhan-zhongshan-evidence-20261127/`。

## 2026-11-27 台儿庄与徐州会战的日期和范围

台儿庄 `1.1.3` 为七条原叙述增列固定文书出处。3月31日电报题录限定第31师的报告范围，专题导言另述台儿庄及周边态势。4月3日反攻开始、6日晚行动与7日凌晨局部战斗收束按各自出处保留。4月12日电稿作为后续件单列。 [国家档案局专题及4月12日电稿](https://www.saac.gov.cn/zt/2014-09/03/content_65287.htm) · [3月31日电报题录](https://www.saac.gov.cn/zt/2014-09/03/content_65285.htm) · [北京文明网转载](https://www.bjwmb.gov.cn/kz2025/jdzy/10104689.html)

徐州 `1.3.4` 为五条原叙述关联分期文书。4月7日为新华社回顾所列台儿庄告捷日。马仲廉文第179页分列5月15日决定、16日命令与19日徐州被占，第180页另列作者提出的6月6日会战终期。原总览阶段及旧版配置继续按原档案读取。 [新华社原文](https://www.news.cn/20250725/9b781853fb63446ba8d16083bc6a64a5/c.html) · [马仲廉论文](https://www.krzzjn.com/uploadfile/2020/0426/20200426074722859.pdf)

两档共补入十条只读文书。28 条固定回放、28 次预览和 4 次磁盘恢复通过。全目录逐条审计核对 12 条新增上下文，待复核叙述由 158 条降为 146 条，其余 43 档审计逐项一致。331 个封存版本和目标绑定通过校验。

223 项史料和模板相关回归通过。原生只读查询及四组桌面、窄屏浏览器检查通过，确认两档各自的叙述到文书、同版文书互跳与返回保存位置，隔离存档字节一致。证据在 `.cache/qa/xuzhou-taierzhuang-date-review-20261127/`。

## 2026-11-27 台儿庄两封电报的公开影像

台儿庄 `1.1.4` 补录3月27日电报两页影像的核读范围。分别登记第一页的收报抬头和所述地区、第二页的临沂续段和落款。正文保留“廿七日廿四時”的写法，归档日期继续按题录记3月27日。 [第1页](https://www.saac.gov.cn/zt/2015-03/27/content_90122.htm) · [第2页](https://www.saac.gov.cn/zt/2015-03/27/content_90122_2.htm)

台儿庄 `1.1.4` 和徐州 `1.3.5` 补录3月31日电报第一页的来处及4月1日到件栏，第二页另列军令部来电纸及核读范围。3月31日为题录的电报日期，来处铜山与第31师所涉台儿庄分别查阅。正文难辨处、人员数字和各分项钟点仍待校读。 [第1页](https://www.saac.gov.cn/zt/2014-09/03/content_65285.htm) · [第2页](https://www.saac.gov.cn/zt/2014-09/03/content_65285_2.htm)

两档的单位、阶段和原有回放条数逐项一致。209 项史料相关回归、28 条固定回放、28 次只读预览与 4 次磁盘恢复通过。原生只读查询及六组桌面、窄屏浏览器验证逐页来源链接与返回保存位置，隔离存档字节一致。原 331 个封存版本保持，333 个版本及目标绑定通过校验。其余 43 档过程审计逐项一致。证据在 `.cache/qa/taierzhuang-telegram-facsimiles-20261127/`。

## 2026-11-27 三次长沙会战的日期与文书

- 第一次 `1.2.3` 并列经过要图覆盖至 10 月 6 日、湖南文史前言所述 10 月 8 日恢复战前态势，以及国家档案局专题导言所述 10 月中旬。10 月 6 日平江电报单列为题录日，正文和所报行动时刻仍待核。 [经过要图及专题导言](https://www.saac.gov.cn/zt/2014-09/09/content_65796.htm) · [平江电报题录](https://www.saac.gov.cn/zt/2014-09/09/content_65793.htm)
- 第二次 `1.2.2` 保留中方档案前言的会战分期和日方展项对 1941 年秋行动的编号。日方展项的 9 月 27 日入城记载仅对读长沙市区，前言所述株洲仍按其原时间范围查阅。 [湖南文史前言](https://css.hunan.gov.cn/css/tslm/hxws/wssy/201204/sxrj_52819_13/201609/t20160905_3253626.html) · [日本亚洲历史资料中心展项](https://www.jacar.go.jp/exhibition/nichibei/popup/19410918b.html)
- 第三次 `1.1.2` 分列新墙河与长沙市区的时段和具名部队，保留 1 月 4 日转入反击、16 日退过新墙河的原引文。2 月 16 日霍恩贝克备忘录放入战后评价文书。 [湖南文史前言](https://css.hunan.gov.cn/css/tslm/hxws/wssy/201204/sxrj_52819_13/201609/t20160905_3253626.html) · [新华社回顾](https://www.news.cn/politics/20250813/2ffbf218584248c781e58991e48ec465/c.html) · [美国外交文件](https://history.state.gov/historicaldocuments/frus1942China/d23)

三档共新增 8 条文书，为 12 条既有叙述补齐 15 组关联。225 项专项回归、26 条固定回放、26 次只读预览和 6 次中点与末帧恢复通过。原生只读检索与六组桌面、窄屏浏览器查阅通过，查找和返回期间没有写请求，隔离存档字节一致。新增附录只读，原有回放条目、单位和阶段定义保持一致。原 333 个封存登记逐项一致，全库 336 个版本的封存和目标绑定通过校验，其余 42 档过程审计逐项一致。证据在 `.cache/qa/changsha-periods-20261127/`。

## 2026-11-27 万家岭军级文书覆盖期与同日对读

万家岭 `2.3.7` 新增第74军经过要图、第66军战斗详报及薛岳10月9日电报。题录所列要图覆盖10月3日至6日，详报覆盖10月7日至12日，成文日均待核。第66军详报的可辨封面题签支持具名部队和地域，论文的伤亡统计出处仍按论文脚注登记。10月9日电报首张影像可辨德安与白水街两个方向，题录日与正文所涉行动日分别保留。 [第74军要图](https://www.saac.gov.cn/zt/2014-09/05/content_65507.htm) · [第66军详报](https://www.saac.gov.cn/zt/2014-09/05/content_65511.htm) · [10月9日电报](https://www.saac.gov.cn/zt/2014-09/05/content_65502.htm)

已有阶段编号的旧格式回放条目，允许按完整冻结条目的摘要登记只读对读。已有原摘录摘要的条目仍使用原摘要。日期被改写后的旧格式条目无法匹配关联。本版新增 5 组原条目与文书对读、3 组文书关联和一个只读附录。三份新文书分别登记公开题录和影像的核读范围，图面细标、详报正文和逐日投入仍待核。

227 项相关回归、46 条回放、46 次只读预览、2 次磁盘恢复、原生只读查询及 6 组桌面与窄屏双向跳转通过。浏览器查阅和返回没有写请求，隔离存档字节一致。原 336 条封存与目标绑定逐项一致，全库 337 个版本通过校验，其余 44 档过程审计逐项一致。万家岭现有窗口与新版的差异仍归为只读史料变更。证据在 `.cache/qa/wanjialing-army-source-dates-20261127/`。

## 2026-11-27 逐事件文书对读覆盖审计

`tools/qa/history_process_audit.py` 在各场报告和全库汇总输出 `event_document_context_by_binding`。已绑定阶段的原回放保留在 `phase_event_coverage[].frames`，未绑定叙述仍在 `event_binding_gaps`。两类原条目各统计有文书、无文书和关联总数。`archive_documents[].related_context` 可回查相应原条目，链接给出目标游标、日期、出处与对读说明。只按封存版本统计。文书预览或版本校验失败时，关联不计入覆盖，完整性问题照常报告。

45 档的 196 条阶段绑定事件中，7 条有可直接打开的对读文书，均为万家岭。223 条未绑定叙述中，44 条共有 48 组文书关联。其余 179 条中有 45 条已复核并保留为独立叙述，134 条待复核。已有引文而没有独立对读文书时，仍沿用原有引文。185 项审计、文书和回放回归通过。除新增审计字段外，45 档的结果逐项相同。全库输出位于 `.cache/qa/history-context-coverage-20261127/history-process.json`。

## 2026-11-27 长平之战的传世纪年与结局异文

长平 `1.2.2` 增加 6 条只读文书与 19 组原条目对读关联，覆盖原有 11 条相对顺序叙述。卷七十三所记古历九月与四十六日、卷八十一所记四十余日各按原文范围查阅。卷四十三的点校电子本以“七（年）［月］”呈现异文，识典古籍录文保留“七年”。卷四十三所述降事与两篇列传的赵括结局不同，档案并列呈现。张广志论文的纪年考辨列为现代研究意见。 [卷七十三](https://zh.wikisource.org/wiki/史記/卷073#白起) · [卷八十一](https://zh.wikisource.org/wiki/史記/卷081#附_趙奢) · [卷四十三点校本](https://zh.wikisource.org/w/index.php?title=史記_(維基文庫點校本)/卷043&oldid=13509102#趙孝成王) · [卷四十三另一录文](https://www.shidianguji.com/ens/book/CADAL01027342/chapter/1lb92j0zh9bn6) · [纪年研究](https://dept.hdc.edu.cn/u/cms/xb/201801/06102146vorl.pdf)

原有回放条目次序、数字、部队与既有阶段逐项一致。230 项专项回归、18 条固定回放、18 次只读预览、2 次存档恢复、原生检索和 6 组桌面与窄屏双向跳转通过。浏览器查阅无写请求，隔离存档字节一致。原 337 条封存与目标绑定逐项一致，全库 338 个版本通过校验，另 44 档过程审计逐项相同。证据在 `.cache/qa/changping-text-variants-20261127/`。

## 2026-11-27 乌蒙山与盘县的到达和会议日期

乌蒙山 `1.3.1` 新增 6 条只读文书与 14 组出处关联，覆盖 8 条既有叙述。《六盘水市大事记》印刷第49页分列 3 月 27 日红二军团先头部队进入盘县境、28 日红二军团主力到达和 29 日红六军团进入盘县。文旅专题把 29 日的红六军团到达地点记为亦资孔。大事记另列 30 日九间楼会议与 4 月 1 日后续转移。新华社回顾的 2 月 27 日离开毕节与专题图注所采用的 3 月 2 日至 29 日分期分别查阅。 [地方大事记第49页](https://dag.gzlps.gov.cn/ztzl/cqjd/202106/P020210624541937450441.pdf#page=51) · [文旅专题](https://zhuanti.mct.gov.cn/history_detail/773.html) · [新华社回顾](https://www.xinhuanet.com/politics/2016-10/07/c_1119669243.htm) · [党史和文献研究院图注](https://www.dswxyjy.org.cn/GB/427277/462086/index.html)

旧版回放、事实、目标绑定和阶段日期复核保留。231 项专项回归、长征资料生成一致性、15 条固定回放、15 次只读预览、2 次恢复、原生检索和 6 组桌面与窄屏双向跳转通过。隔离查阅无写请求，存档字节一致。原 338 个封存登记与目标绑定逐项一致，全库 339 个版本通过校验，另 44 档过程审计逐项相同。证据在 `.cache/qa/wumeng-panxian-chronology-20261127/`。

## 2026-11-27 百团大战文书日期与统计分期

百团大战 `1.1.3` 新增 10 条只读文书与 14 组原条目关联，覆盖 7 条既有叙述。7 月 22 日为预备命令署日，8 月 8 日为行动命令日期，文献另记 8 月 20 日夜实际开始。8 月 22 日电报稿和 26 日宣传指示均采用“百团大战”名称，首次公开使用时间待考。 [预备命令题录](https://www.saac.gov.cn/zt/2015-07/22/content_105501.htm) · [行动命令题录](https://www.saac.gov.cn/zt/2015-08/08/content_109862.htm) · [8 月 22 日电报稿引述](https://cpc.people.com.cn/n1/2025/1104/c443712-40596163.html) · [8 月 26 日指示引述](https://www.12371.cn/2025/06/27/ARTI1750985581228926.shtml)

第二阶段命令题录日为 9 月 16 日，党史综述从 20 日起算。10 月 19 日电报列于综述所记 10 月 6 日阶段起点之后。综述第三阶段止于 12 月 5 日，馆方战役图说止于次年 1 月 24 日。晋察冀军区的总结题录列于 1 月 26 日。11 月 15 日晋中支前与损失表按题录单列，各县数字待核。 [第二阶段命令](https://www.saac.gov.cn/zt/2015-09/16/content_115028.htm) · [10 月 19 日电报](https://www.saac.gov.cn/zt/2015-10/19/content_119045.htm) · [党史综述](https://www.dswxyjy.org.cn/n/2014/0530/c244520-25086486.html) · [纪念馆展页](https://www.1937china.com/kzgdata/clzl/ztzl/qqzt2024/) · [军区总结题录](https://www.saac.gov.cn/zt/2014-09/15/content_66829_5.htm) · [晋中统计表题录](https://www.saac.gov.cn/zt/2014-09/15/content_66826_5.htm)

7 月 22 日与 8 月 8 日文书登记公开首页的核读范围，原有条目、统计、名册和既有阶段逐项一致。232 项专项回归、抗战资料生成一致性、18 条固定回放、18 次预览、2 次恢复、原生检索及 6 组桌面和窄屏双向跳转通过。隔离浏览器无写请求，存档字节一致。原 339 个封存与目标绑定逐项一致，全库 340 个版本通过校验。另 44 档过程审计逐项相同。证据在 `.cache/qa/hundred-regiments-source-dates-20261127/`。

## 2026-11-27 乌江同日记述与报刊日期

乌江 `1.1.6` 新增 6 条只读文书和 12 组出处关联，覆盖 7 条既有叙述。1 月 1 日的猴场决定与回龙场个案各自查阅。决定日期核自《建党以来重要文献选编》第十二册印刷第1至2页，跨日会期按原档保留。 [文献选编刊本](https://www.openstax.marxists.info/chinese/pdf/ccp/3/12.pdf)

1 月 2 日夜间，新华社回顾写毛振华与组织的 18 人，刘亚楼回忆写毛正华与 5 名到达者。分别保留称谓和统计对象。1 月 4 日的回龙场局部完成和 6 日多处渡江的整体收束各按原出处查阅。新华社将 1 月 6 日另记作《红星》通讯写作日，1 月 15 日为刊载日。后世报道所记头版与第3版仍待影印核对。 [新华社回顾](https://www.xinhuanet.com/politics/2019-07/10/c_1124736075.htm) · [刘亚楼回忆录文](https://zh.wikisource.org/zh-hans/渡烏江) · [回龙场及全程综述](https://www.mem.gov.cn/xw/ztzl/2021/dsxxjy/xxfd/202103/t20210329_382216.shtml) · [第3版记载](https://cpc.people.com.cn/BIG5/n1/2026/0829/c443712-40788503.html) · [头版记载](https://www.dangjian.cn/jdcd/2026/05/08/detail_202605087832357.html)

233 项专项回归、长征资料生成一致性、20 条固定回放、20 次只读预览、2 次存档恢复、原生检索及 6 组桌面和窄屏跳转通过。隔离浏览器无写请求，存档字节一致。原有条目、数字、单位和既有阶段逐项一致。原 340 个封存及目标绑定保持，全库 341 个版本通过校验，另 44 档过程审计逐项相同。证据在 `.cache/qa/wujiang-source-witnesses-20261127/`。

## 2026-11-27 太原会战日期与同期文书

太原会战 `1.1.4` 增补七条只读文书，为六条既有叙述新增七组出处关联。平型关电报题录采用 9 月 25 日发报日。雁门关题录分列 10 月 18 日所涉事由与 20 日发报日。忻口专题导语所记 10 月 13 日保留日级精度。 [平型关题录](https://www.saac.gov.cn/zt/2014-08/25/content_63867.htm) · [雁门关题录](https://www.saac.gov.cn/zt/2015-10/20/content_119046.htm) · [忻口专题](https://www.saac.gov.cn/zt/2014-08/29/content_64747.htm)

教学资料将 10 月 26 日娘子关失守与 11 月 2 日忻口撤退命令分列。新华社回顾分列 11 月 7 日外围态势和 8 日夜间失守。洛克哈特 11 月 8 日电报转述日方发言人当日中午的消息，称城内部分地区失守、战斗仍在继续。11 月 14 日的中央档案馆题录以太原已经失守作为背景。全城失守的确切钟点待核。 [忻口教学资料](https://daj.wuxi.gov.cn/doc/2015/06/29/2426994.shtml) · [新华社回顾](https://www.news.cn/politics/20250723/127634db575747b6bcfc943a435706ad/c.html) · [美国外交文件第726件](https://history.state.gov/historicaldocuments/frus1937v03/d726) · [11月14日电报题录](https://www.saac.gov.cn/zt/2015-11/14/content_121509.htm)

234 项专项回归、15 条固定回放、15 次只读预览、两类存档恢复、原生资料工具查询和 6 组桌面与窄屏跳转通过。浏览器写请求为零。原有条目、单位、统计和既有阶段逐项一致。旧电报回归按各版事件标识分别定位，并核对最新版审计序号。全库 342 个封存版本与目标绑定校验、抗日战争资料生成一致性检查通过，其余 44 档过程审计逐项一致。证据在 `.cache/qa/taiyuan-date-witnesses-20261127/`。

## 包座战役日期差异与战后文书

包座战役 `1.3.2` 增补八条只读文书，覆盖六条既有叙述。县遗址说明分列 8 月 24 日获报、25 日及 30 日所载命令。传记所记 30 日夜先头人员到达，无法核定是否执行当天所载命令。军博编著摘载采用 8 月 29 日日级记述。 [若尔盖县遗址说明](https://www.ruoergai.gov.cn/regxrmzf/c105376/202303/f66ee6ab86f044019bfbc9170a6fe707.shtml) · [徐向前传记](https://cpc.people.com.cn/GB/67481/71472/4844495.html) · [《读懂长征》摘载](https://wenhui.whb.cn/third/jinri/202105/19/405372.html)

8 月 31 日的时刻保留军网回顾的 15 时与地方材料的 15 时 10 分。31 日晚达金寺事项、9 月 1 日凌晨后山余部事项、年表所用 8 月 29 日至 31 日范围按各自出处查阅。《徐向前军事文选》PDF 第 13 页编者注列 9 月 1 日 14 时为发报时刻，俄若塘遗址说明另载 9 月 7 日庆功活动。原始命令、计时记录及捷报原件仍待核。 [军网回顾](https://www.81.cn/yw_208727/16491657.html) · [徐向前年表](https://cpc.people.com.cn/GB/67481/71472/4844772.html) · [《徐向前军事文选》刊本第13页](https://www.marxists.org/chinese/pdf/ccp/112558.pdf#page=13)

新版按来源日期分组展示。原条目文本、单位、统计和既有阶段逐项核对，旧版使用原封存序号。249 项专项回归通过。新版 15 条回放、15 次只读预览、两类存档恢复、原生资料工具查询和 6 组浏览器跳转通过，浏览器写请求为零。旧版 `1.3.1` 按原序号完成 7 条回放、7 次预览及两类恢复。全库 343 个封存版本与目标绑定校验、长征资料生成一致性检查通过。其余 44 档的过程审计逐项一致，待复核叙述降至 90 条。证据在 `.cache/qa/baozuo-stage-dates-20261127/`。

## 全目录相邻版本回放与恢复

运行以下命令可在隔离目录验收每档最新版和上一个封存版。每版在中点和末帧从磁盘恢复，并尝试用相邻版本的会话摘要预览条目。错配请求须返回 409，存档字节须保持一致。

```bash
.packaging-venv/bin/python tools/qa/history_source_replay_audit.py --with-previous
```

45 档共 90 个相邻版本通过。最新版 585 条和上一版 493 条，共完成 1,078 条固定回放、1,078 次只读预览、180 次磁盘恢复和 90 次跨版本拒收。结果与各版封存摘要、独立过程审计逐项相符。DSH、AFSIM、可编辑语料和当前地点目录调用均为零。默认单版模式专项复测通过，另有 126 项回放、前端合同和史料工具回归通过。

包座和太原的相同事件在新旧版有不同的回放序号。两档的四个隔离存档都从磁盘加载，在 1440 和 390 像素下验证查找、预览和返回保存位置，浏览器写请求和页面异常均为零。

武汉 `1.6.10` 的整档 API 验收耗时约 204 秒，末帧检查点约 31.9 MB。万家岭 `2.3.7` 分别约 93 秒和 15.7 MB。耗时包含档案逐条提交、预览和磁盘恢复。证据在 `.cache/qa/archive-adjacent-editions-20261127/`。

## 2026-11-28 纯史料检查点逐帧校验

每次校验纯史料检查点时，固定来源包、引用索引和名册只核对或生成一次。逐帧与固定档案完整比对，同时核对相邻轨迹、阅读正文和保存位置。未开始阅读时只验证固定档案和引用，等打开首条再生成名册。公开回放和已有检查点格式沿用原契约。172 项定向回归通过，覆盖被同步改写的早期帧以及当前、上一条中夹带的额外状态。

使用未修改的检查点交错测量修改前后各 5 次。武汉 `1.6.10` 后段推进中位数 6.413 → 6.221 秒、提交后恢复 5.235 → 5.061 秒。万家岭 `2.3.2` 后段推进 2.872 → 2.564 秒、提交后恢复 1.969 → 1.881 秒。武汉首次冷读 4.482 → 4.316 秒，万家岭首次冷读 1.933 → 2.109 秒。两档产出的前后帧、预览、轨迹内容及检查点大小逐组一致。武汉第 44 条原检查点约 28.8 MB，其中轨迹约 27.2 MB。

隔离浏览器从武汉旧检查点副本恢复第 44 条。390 像素布局查找和返回保存位置均为只读。1440 像素布局推进一条、刷新后恢复到第 45 条，只有用户主动推进发出写请求，输入存档副本的原始文件字节一致。证据在 `.cache/qa/archive-checkpoint-validation-20261127/`。

45 档的 90 个相邻版本全量复测通过。1,078 条回放与等量预览、180 次磁盘恢复、90 次跨版本拒收及每版末帧检查点大小均与基线逐项一致。

## 2026-11-28 纯史料大存档无损压缩

纯史料回放写入本机时，对达到 1 MiB 且可显著缩小的 JSON 快照使用 `gentactix-session-v3`。压缩内容包含完整会话，单档可恢复。读取时校验展开大小、压缩流完整性和原始内容摘要，再做原有逐帧校验。小档和跨版本便携导出继续使用 V1/V2。支持 V1/V2 的旧版程序可读取便携导出。V3 本机检查点需要支持该格式的程序读取。

修改前后各交错测量 5 次。武汉 `1.6.10` 后段写入的检查点 29.45 → 8.32 MB，推进中位耗时 6.42 → 3.56 秒，提交后从磁盘恢复 4.63 → 3.52 秒。万家岭 `2.3.2` 检查点 12.59 → 5.36 MB，推进 2.56 → 1.69 秒，恢复 1.98 → 1.53 秒。前后帧、阅读正文、只读预览和轨迹内容对应一致。轨迹独立文件大小沿用原格式。

旧检查点保持原字节直至存档有实际变动。写入失败保留旧文件，重试验证单次提交。174 项专项回归通过。全目录 45 档的 90 个版本通过 1,078 条回放、等量只读预览、180 次磁盘恢复和 90 次跨版本请求拒收。48 份末帧存档采用 V3，42 份沿用 V2，总大小 205.05 → 85.24 MB。武汉旧档副本通过桌面推进和刷新恢复，窄屏预览只读，压缩后的会话导出 V2 并通过导入预览。证据位于 `.cache/qa/archive-compression-20261128/`。

## 2026-11-28 衡阳保卫战来源日期与伤亡口径

衡阳保卫战 `1.1.3` 新增八条只读文书、九组原条目与文书关联、六组文书对读关系。专题导语从 6 月 21 日起算，文史文章从 22 日起算，战史研究采用 23 日至 8 月 8 日的 47 日分期。地方报道所载 6 月 23 日上午 10 时是 2024 年试鸣活动。 [国家档案局专题](https://www.saac.gov.cn/zt/2014-09/15/content_67060.htm) · [湖南省文史研究馆](https://css.hunan.gov.cn/css/tslm/hxws/wssy/201404/sxrj_5/201609/t20160905_3253312.html) · [战史研究第53页](https://www.mnd.gov.tw/NewUpload/202304/P45-66%E6%B0%91%E5%9C%8B33%E5%B9%B4_151786.pdf#page=9) · [衡阳纪念报道](https://www.hengyang.gov.cn/xxgk/dtxx/bmdt/20240625/i3398500.html)

航空委员会转送文书的题录日期为 7 月 20 日。公开影像第 1 幅正文称所涉接济事项在 7 月 15 日。第十军要报封面和末页核读确认题名、方先觉与孙鸣玉署名以及 1944 年 11 月署记，日号空白。城防结束按 8 月 8 日的日级节点查阅。 [转送文书](https://www.saac.gov.cn/zt/2014-09/15/content_67062.htm) · [要报封面](https://www.saac.gov.cn/zt/2014-09/15/content_67064.htm) · [要报末页](https://www.saac.gov.cn/zt/2014-09/15/content_67064_17.htm) · [美国陆军战史第十一章](https://www.ibiblio.org/hyperwar/USA/USA-CBI-Command/USA-CBI-Command-11.html)

六项新数字仅为带出处的史料记录。综述中的中方伤亡与其中阵亡保留包含关系。美军战史第 401 页转引的死亡、负伤和患病截于 7 月 20 日，逐单位范围及原底册待查。原有的准确伤亡缺载字段继续保留。 [专题综述](https://www.saac.gov.cn/zt/2014-09/15/content_67060.htm) · [美军战史及注8](https://www.ibiblio.org/hyperwar/USA/USA-CBI-Command/USA-CBI-Command-11.html)

250 项专项回归通过。新旧两版共通过 18 条固定回放、18 次只读预览、4 次存档恢复和 2 次跨版本拒收。8 组浏览器检查覆盖资料跳转、统计卡和保存位置恢复，写请求和页面异常均为零。既有条目、单位、数字与阶段比对一致。全库 344 个封存版本与目标绑定校验通过，其余 44 档审计一致，待复核叙述降至 86 条。证据在 `.cache/qa/hengyang-date-witnesses-20261128/`。

## 2026-11-28 冀中日期范围与北疃文书

冀中五一反“扫荡” `1.1.3` 增补八条只读文书、九组原条目与文书关联、五组文书对读。专项研究采用 5 月 1 日至 6 月 20 日，官方大事记以 5—6 月汇总，吕正操家属回忆写至 7 月 1 日。日军出动约数、冀中军区主力约数、日伪军合计及大事记所列歼敌概数按各自的时间和人群范围展示。 [《党的文献》转载](https://handandangshi.gov.cn/yaolun/2463.html) · [党史大事记](https://www.qhrd.gov.cn/gzdt/ztzl/zxzt/srdxxjy/xxzl_343/202106/t20210629_16605.html) · [家属回忆](https://www.xinhuanet.com/world/2015-07/23/c_128051427_2.htm)

《人民政协报》回顾分列 5 月 29 日与 6 月 1 日夜，并为 6 月 12 日掌史村记述提供一处清晨时刻。《人民日报》整理独立提供掌史村日级节点。北疃档案分别登记 5 月 27 日惨案、6 月 26 日通电的转述与后世亲历者采访。遇难约数所涉为村民及受伤军人，通电原件、逐人名录及碑文原件均待核。 [《人民政协报》转载](https://www.zjzzgz.gov.cn/art/2019/4/4/art_1413013_32410255.html) · [《人民日报》整理](https://www.xinhuanet.com/politics/2015-07/19/c_128034160.htm) · [北疃采访](https://www.chinanews.com/gn/2014/09-03/6560011.shtml) · [党史知识问答第291问](https://www.dswxyjy.org.cn/n1/2020/0825/c433628-31836390.html)

251 项专项回归通过。新旧版共通过 20 条固定回放、20 次只读预览、4 次存档恢复和 2 次跨版本拒收。8 组浏览器检查覆盖史料跳转、死难人数统计卡和保存位置恢复，写请求和页面异常均为零。老资料、已有数字、阶段和单位逐项核对一致。全库 345 个封存版本及目标绑定校验通过，另 44 档过程审计一致。证据在 `.cache/qa/jizhong-period-witnesses-20261128/`。

## 2026-11-28 嘉陵江战役起讫与红星报影像

嘉陵江 `LM10-jialing/1.3.3` 新增六条只读文书、八组原条目与文书关联、五组文书对读。核读院方公开的《红星》报局部影像，分别登记正文所记3月28日渡江、题名所列三县和题录所载4月10日刊载。报头、全版及原件待核。徐向前年表的网页日期、1986年9月回顾的署月及全役结束日分别显示。 [院方展项](https://www.dswxyjy.org.cn/GB/427277/462086/index.html) · [展项局部影像](https://www.dswxyjy.org.cn/NMediaFile/2026/1020/MAIN17925045792114SILL9PGQI.jpg) · [徐向前大事年表](https://cpc.people.com.cn/GB/67481/71472/4844772.html) · [《徐向前军事文选》第235至237页](https://www.marxists.org/chinese/pdf/ccp/112558.pdf#page=235)

五项只读数字分别保留同期题名所列县数、4月14至15日江油以南局部被俘人数，以及徐向前所记全役历时、城镇数和歼敌概数。具体钟点只随有对应记载的原条目查阅。 [江油日期和局部统计出处](https://jtt.hunan.gov.cn/jtt/jjzdgz/wqzl/xxds/dszs/202303/t20230320_29278145.html)

252 项专项回归通过。新旧版合计 30 条回放、30 次只读预览、4 次磁盘恢复及 2 次跨版本拒收通过。隔离 Chromium 的桌面和窄屏共 8 组检查通过，浏览器写请求和页面异常均为零。既有条目、单位、阶段和统计逐项一致，另 44 档的审计记录无差异。全库 346 个封存版本与目标绑定通过检查。嘉陵江六条原叙述可打开同版对读，全库待复核原叙述从 81 条降至 76 条。证据在 `.cache/qa/jialing-date-witnesses-20261128/`。

## 2026-11-28 豫湘桂分期与独山日期

豫湘桂总览 `AJ12-ichigo/1.1.2` 校订11月条目，保留桂林、柳州、南宁记载。地方公开材料分别将进入独山县境记在11月30日，将独山县城失陷记在12月2日。11月及12月原条目可双向跳转到地方纪事。同版并列4月至11月的大事记汇总、豫中会战和长衡会战的分期，以及包括12月黔桂路疏散的较长范围。 [1944年大事记](https://cpc.people.com.cn/GB/64162/64164/4415998.html) · [豫中会战及城市日期](https://chiculture.org.hk/sc/photo-story/3308) · [湖南战场史料前言](https://css.hunan.gov.cn/css/tslm/hxws/wssy/201204/sxrj_52819_13/201609/t20160905_3253626.html) · [独山县政府公开材料](https://www.dushan.gov.cn/xwdt/tzgg/202402/P020240403560070336777.pdf)

新增六条只读文书、九组原条目与文书关联及五组文书对读。6月28日已绑定事件可查《抗日战争湖南战场史料》前言所载第10军与衡阳守城范围。黔桂路口述整理导言和12月9日外交电报分别保留所述民众范围。外交电报约60人仅指当时报称已到昆明等待转运的英国侨民。 [黔桂路口述整理页](https://sdaj.hunan.gov.cn/sdaj/xhyqk/dask/daskzz/zz2015_78993/54394_1/54398_1/201601/t20160128_2912661.html) · [12月9日电报](https://history.state.gov/historicaldocuments/frus1944v06/d186)

253项专项回归通过。新旧版合计24条固定回放、24次只读预览、4次恢复及2次跨版本拒收通过。隔离浏览器的桌面和窄屏共8组检查通过，浏览器写请求和页面异常均为零。全库347个封存版本与目标绑定通过校验，抗日战争资料生成一致性通过。原有封存登记保持一致，另44个档案的过程审计无变化。全库待复核原叙述由76条降至71条。证据在 `.cache/qa/ichigo-region-dates-20261128/`。

## 2026-11-28 第四次战役分期与砥平里嘉奖令

第四次战役 `KW04-fourth/1.2.4` 新增七条只读史料、十一组原条目与文书关联及四组文书对读。中美战史分别保存1月25日至4月21日的范围与阶段名称。横城的2月11日发起约时、13日凌晨结束记述和美方年表2月11至12日的范围分别显示。首尔展览年表的3月14日纪事与美方年表3月14至15日的进入时段并列。 [中方起讫](https://www.81.mil.cn/js_208592/16299557.html) · [美方战史年表](https://history.army.mil/portals/143/Images/Publications/catalog/19-4.pdf) · [横城资料](https://www.mva.gov.cn/sy/zt/kmyc70zn/zygs/202009/t20200929_42462.html) · [首尔展览年表](https://museum.seoul.go.kr/www/board/NR_boardView.do?bbsCd=1002&seq=00000000000000083&sso=ok)

美国陆军部第49号总令署于1951年7月11日。嘉奖所载2月13至15日与2月14日晚局部窗口分别登记。第23步兵团、法国营、第37野战炮兵营可在砥平里文书按同版名册查阅。编制复核中的该出处由旧版的档案外参考改为新版同版文书，仍按嘉奖所载范围使用。原有首尔4月8日人口卡关联同版展项条目，数字和统计范围保持一致。 [第49号总令](https://mcoecbamcoepwprd01.blob.core.usgovcloudapi.net/library/GeneralOrders/GO%201948-1952-C.pdf)

254项专项回归通过。新旧版合计21条固定回放、21次只读预览、4次恢复及2次跨版本拒收通过。桌面与窄屏的8组回放查阅和4组编制出处检查通过，浏览器写请求和页面异常均为零。全库348个封存版本及目标绑定通过校验。核对了此前版本登记以及其他44档审计数据，逐项一致。全库待复核原叙述由71条降至65条。证据在 `.cache/qa/kw-fourth-period-witnesses-20261128/`。

## 2026-11-28 昆仑关要图与同期电报

桂南会战与昆仑关 `AJ11-kunlun/1.1.3` 新增七条只读史料、十组原条目与文书关联及五组文书对读。荣誉第1师要图的图题覆盖12月17至26日，图下注记为12月27日。12月15日行营命令题录、12月19日集团军来电所述18日及原档17日晚的记载并列查阅。师级图件可由12月18日既有阶段条目打开。 [桂林行营命令](https://www.saac.gov.cn/zt/2014-09/09/content_65801.htm) · [荣誉第1师要图](https://www.saac.gov.cn/zt/2014-09/09/content_65811.htm) · [12月19日来电](https://www.saac.gov.cn/zt/2014-09/09/content_65802.htm)

杜聿明12月31日电报第二幅记当日11时30分完全占领昆仑关。第一幅追溯12月3日的早期情形，档案专题导言另以12月4日记失守。白崇禧12月29日密电及1940年1月24日南宁战役概要按各自文书和地理范围查阅。已核所列公开影像，全部收发记录、原件及1月24日电报中幅仍待核。 [12月31日电报第一幅](https://www.saac.gov.cn/zt/2014-09/09/content_65805.htm) · [电报第二幅](https://www.saac.gov.cn/zt/2014-09/09/content_65805_2.htm) · [12月29日密电转录](https://m.krzzjn.com/show-346-146084.html) · [1月24日代电](https://www.saac.gov.cn/zt/2014-09/09/content_65809.htm)

255项专项回归通过。新旧版合计21条固定回放、21次只读预览、4次恢复及2次跨版本拒收通过，桌面与窄屏8组只读查阅检查通过。全库349个封存版本和目标绑定、抗日战争资料生成一致性通过。原有事件、单位、数值及阶段逐项一致，另外44档审计无变化。全库待复核原叙述由65条降至60条。证据在 `.cache/qa/kunlun-document-dates-20261128/`。

## 2026-11-28 敌后局部反攻分区与城市工作文书

1944年敌后局部反攻总览 `AJ16-counter1944/1.1.3` 新增八条只读文书、九组原条目与文书关联及六组文书对读。4月12日条目改为毛泽东在延安高级干部会议的报告。公开刊本保留该题署及编者所注的两次讲话，同时将6月5日、9月4日两份城市工作文件登记为各自文书。核查了《建党以来重要文献选编》第二十一册印页190、197、299、486。 [刊本](https://www.marxists.org/chinese/pdf/ccp/3/21.pdf#page=206) · [党史综述](https://www.dswxyjy.org.cn/n/2014/0714/c244520-25279236.html)

四项新增数字按苏中一二月、苏南全年及高沟和杨口的战役范围查阅。原有6500多次和歼灭日伪军5万余人留在1944年华中新四军年度统计口径。高杨文书分别显示4月19日至5月4日的战役、4月19日局部回放及5月16日祝捷，苏浙军区组织事项归于1945年。原始统计底册与文书原件待核。 [江苏地方回顾](https://www.zgjssw.gov.cn/yaowen/202507/t20250707_8502060.shtml) · [高杨战役回顾](https://cpc.people.com.cn/n1/2024/0805/c443712-40292422.html)

256项专项回归通过。新旧版合计20条固定回放、20次只读预览、4次恢复及2次跨版本拒收通过。桌面和窄屏8组检查验证文书、统计、返回已保存位置，并确认无浏览器写请求。350个封存版本、目标绑定和抗日战争资料生成一致性通过。其他44档过程审计无变化。全库待复核叙述由60条降至55条。证据在 `.cache/qa/behind-lines-1944-documents-20261128/`。

## 2026-11-28 四渡赤水电报署日与渡河范围

四渡赤水 `LM03-chishui/1.4.8` 新增十条只读史料、十四组原条目与文书关联及七组文书对读。《建党以来重要文献选编》第十二册印页29、41、88、112、124、131、133已核。1月20日《渡江的作战计划》与1月29日赤水河电报分列，1月29日3时取自《朱德选集》电报题署。2月26日电报属于2月24至28日的大范围记述。3月4日设前敌司令部命令末署18时，苟坝军事小组另按纪念馆研究所列3月12日查阅。 [刊本](https://www.marxists.org/chinese/pdf/ccp/3/12.pdf#page=49) · [《朱德选集》印页20](https://ebook.theorychina.org.cn/ebook/upload/storage/files/2022/07/28/5b8abcca5875aedc5339244ebc7958ff50461/files/basic-html/page32.html) · [苟坝会议研究](https://www.sdcs1935.com/html/yanjiu/sdcs/202102/6b90f34527d415e2.shtml)

二、三、四渡的多日范围可与电报署日对读。3月22日15时对应国防部所刊回顾里的中央红军主力范围，逐部记录及电报收发原簿待核。五个原阶段绑定事件均可打开同版对读，已有事件、阶段、单位和数字逐项一致。 [多日范围回顾](https://m.ccdi.gov.cn/content/99/2d/12373.html) · [3月22日记载](https://www.mod.gov.cn/gfbw/gfjy_index/js_214151/4849498.html)

257项专项回归通过。新旧版42条固定回放、42次只读预览、4次恢复及2次跨版本拒收通过。桌面和窄屏8组查阅通过，未出现浏览器写请求或页面异常。全库351个封存版本、目标绑定和长征资料生成一致性通过，另外44档审计无变化。待复核原叙述由55条降至50条。证据在 `.cache/qa/chishui-document-calendar-20261128/`。

## 2026-11-28 百丈关分期、撤出与伤亡口径

百丈关 `LM11-baizhang/1.3.3` 新增六条只读史料、十组原条目与文书关联、五组文书对读。徐向前的回顾分列10月24日开始的较大阶段和11月中旬的百丈关交战，原过程条目可查11月13日、16日、19日与21日各自出处。徐向前回顾记载19日起交战七天七夜，地方党史文章记21日撤出百丈。11月19至25日的原档口径继续可查，各部撤离日时暂缺。 [徐向前刊本](https://www.marxists.org/chinese/pdf/ccp/112558.pdf#page=241) · [红网转载的战役经过](https://news.rednet.cn/c/2014/12/02/4066470.htm) · [人物专题](https://cpc.people.com.cn/GB/67481/71472/4844496.html) · [雅安地方党史回顾](https://www.yasskl.org.cn/news/yaskl_0604/2025122/2512293445367033049.html)

刊本所记红军伤亡万余人与对方毙伤15000人按原统计范围保存。地方回顾的发布日期按网页所示2025年12月1日登记，列出九个原有编制身份与其参战地区，逐部到场名册及伤亡原表待核。

258项专项回归通过。新旧版20条固定回放、20次只读预览、4次恢复及2次跨版本拒收通过。桌面和窄屏8组查阅通过，浏览器写请求和页面异常均为零。352个封存版本、目标绑定和长征资料生成一致性通过。此前登记、该档原有事件与单位、其他44档过程审计逐项一致。全库待复核原叙述由50条降至45条，完整历史过程准入仍为0/135。证据在 `.cache/qa/baizhang-regional-period-20261128/`。

## 2026-11-28 按单位查阅固定文书与关联事件

DSH 原生 `retrieve_history(kind="documents")` 可传 `unit_id`，按冻结文书中明确关联的本版名册身份筛选。单位可与阶段、关键词同时限定。续页沿用 `next_args`，换单位、换阶段、换版本时旧续页失效。浏览另一帧后仍可继续同一查询。两次万家岭检索分别按第66军与第74军查阅，浏览器和原生工具返回相同的文书条目。

补全队列的 `unit-fact-review.csv` 在 `document_provenance` 中列出文书地域、地域范围、条目号及出处。与文书有已登记关联的事件，须双方都明确关联该单位才进入 `linked_events`。其中保留阶段、回放条目号、该事件所载日期、投入范围和关联引文。百丈关逐项核对了地方回顾发布日和历史事件日期，万家岭复验了同一篇文书关联多个事件时各单位的适用范围。关联供史料查证，单位到场和历史部署仍按原事实字段判定。

275项专项回归通过，插件语法检查通过。45档670行CSV及JSON核对一致，37个单位有47条具名地域文书记录，22条可关联到同单位的固定事件。原生应用分发核对90页，含44个无匹配样本。万家岭四组桌面与窄屏浏览器检查通过，预览后可返回保存位置，页面异常和写请求均为零。封存版本及目标绑定352项校验通过。证据在 `.cache/qa/archive-unit-context-20261128/`。

## 2026-11-28 文书日期与归档阶段的同版查阅

历史回放的保存帧和只读预览可分别显示文书日期、归档阶段日期、归档范围及阶段日期出处。DSH 原生的文书和事件检索返回同样的 `document_phase_dates`。日期关系采用离线过程审计的同一判定。统计期间继续按对应统计的日期和对象查阅。

全库逐项核对了45档、232条文书、54页检索和198组文书与归档阶段的直接关联。73组的文书日期在阶段范围内，12组不重叠，113组因日期精度或阶段范围无法比较。全目录过程审计与改动前逐字节一致，352个封存版本与目标绑定通过校验。台儿庄2025年回顾和百丈关1986年回忆通过真实本地API、原生应用分发及桌面和窄屏四组浏览器测试，均可查阅出处并返回保存位置，页面异常、横向溢出和写请求均为零。证据和两种宽度截图在 `.cache/qa/document-phase-dates-20261128/`。

扩展回归发现导入时的通用阅读帧检查先于来源包检查，遮盖了12个断言所要求的具体拒收原因。关闭新增日期投影后仍可复现。调整校验顺序后，缺少末阶段事件、统计期间与封存文书不符及跨版本文书包均在旧版V1/V2导入和预览入口给出具体原因，拒收后无会话写入。最终276项史料专项及34项旧版兼容回归通过，前端类型检查、隔离生产构建和8项界面合同检查通过。第二次长沙会战相邻两版14条固定回放、14次预览、4次恢复及2次跨版本拒收通过。

## 2026-11-28 田家镇馆藏线索与编制复核

武汉会战 `AJ06-wuhan/1.6.11` 增加六条只读史料、五组原事件与文书关联及五组文书对读。第9师田家镇材料的档号是787/8188，论文标示1938年7至9月。第11军团详报的档号是787/8187，标示同年9月。8月8日配属表卷件、10月3日李延年呈报与地方文章所述6月和7月的过程各自登记。馆藏原件的行政转隶手续和生效日期还待核读。 [黄博文论文所引档号](https://www.rdfybk.com/qw/DownPdf?id=876703) · [8月8日题录](https://tcmb.culture.tw/zh-tw/detail?id=008-010701-00047-047&indexCode=drnh) · [10月3日题录](https://tcmb.culture.tw/zh-tw/detail?id=002-020300-00011-095&indexCode=drnh) · [地方回顾](https://news.hubeidaily.net/pc/c_4469386.html)

第2军和第11军团的名单复核增补了五条同版出处。编制面板仅在当前封存版本中能定位对应文书时提供预览按钮，外部出处仍可以单独打开。DSH 读编制的提示明确使用 `get_afsim_observation(ids=[历史单位编号], detail=true)`，与工具实际参数一致。旧版编制名单、现有阶段及单位事实逐项一致。武汉北线计算窗口仍按原封存来源版本读取。

311项史料和兼容回归、9项界面合同、前端类型检查及隔离生产构建通过。两版104条固定回放、104次预览、4次恢复及2次跨版本拒收通过。桌面与窄屏共六组浏览器检查核对两条编制出处到同版文书，以及旧版保留；页面异常、写请求和横向溢出均为零。353个封存版本、目标绑定及抗战资料生成检查通过，另外44档过程审计逐项一致。证据在 `.cache/qa/wuhan-tianjiazhen-finding-aids-20261128/`。

## 2026-11-28 按单位跨阶段核对编制关系

历史编制面板为单位列出名册登记上级，以及各阶段文书所载的建制、临时指挥或支援关系。每条阶段关系保留日期、范围和出处。DSH 原生 `retrieve_history(kind="relations", across_phases=true, unit_id=...)` 支持分页，列出所查单位在每条关系中的角色，并保留下级单位的名册上级。换单位或换档案版本须开始新查询。编制补全 CSV 的阶段关系也提供相同的上级对照字段。

45档逐项核对，6档共有83条阶段关系。63条与名册上级编号相同，6条编号不同，14条的下级在名册中未登记上级。原生工具核对116页。202项编制复核中有74条阶段关系附该对照，其余逐单位初态事实、覆盖结论及队列各字段仍与上一轮一致。338项回归及9项界面合同通过。宽窄屏六组浏览器检查覆盖万家岭、会师和早期封存版，页面异常、横向溢出及写请求均为零。353份封存版本与目标绑定、前端类型与隔离构建通过。证据在 `.cache/qa/archive-roster-phase-relations-20261128/`。

## 2026-11-28 甘孜会师改编命令与编制变化

会师档案 `LM15-reunion/1.5.6` 新增三条只读文书，分列 6 月 27 日会师电的题录日期、7 月 1 日贺电和 7 月 5 日组织命令。文书日期与原条目中的 7 月 1 日会合、7 月 2 日庆祝分别展示。7 月 5 日回放可直接打开命令转录，并列红 2、红 6 军团及红 32 军与红二方面军的编制变化。命令原件、各部报到与人员、装备和库存交接仍待核读。 [《红色湘西》转录](https://m.thepaper.cn/baijiahao_12844029) · [《红军长征过甘肃》公开目录](https://shizhiku.com/p/detail/wpa659fcdcb8/)

DSH 原生 `retrieve_history(kind="events", query="LM15-Jul5-organization")` 提供同版变更、关联单位和可定位出处，可与只读 API 预览对照。两版共 39 条固定回放、39 次预览、4 次恢复与 2 次错版拒收通过。浏览器在 1440 和 390 像素验证新旧版差异、新版命令跳转和返回已保存位置，检查点字节保持一致。206 项史料和版本回归、18 项原生工具回归、前端类型检查及隔离生产构建通过。

全目录共有 660 条最新回放、4 条可定位到固定事件的结构化变更。354 个封存版本和目标绑定通过校验。编制和投入范围保持原登记，甘孜、会宁、将台堡三个局部窗口继续读取各自锁定的 1.5.0 版。证据在 `.cache/qa/reunion-organization-transition-20261128/`。

## 2026-11-28 按变更记录和出处搜索固定史料

回放的「查找史料条目」和 DSH 原生 `retrieve_history(kind="events")` 可以查接替、任务分派、撤收和编制改编，并按变更编号、范围以及出处定位同版原条目。搜索结果列出已登记的变更类别，点开可查变更范围和引用。前端继续支持与关联部队和阶段筛选组合。变更关键词搜索的分页签名已更新，使用旧签名的续页须从第一页重查。

全目录查询四个分类共核对 181 页，四条登记记录均位于原事件序号。万家岭、第五次战役、湘江、甘孜和甘孜前一版在 1440、390 像素各通过一组浏览器检查。验证变更分类、编号和引用定位词可找到同一条目，旧版缺载时显示空结果，键盘可返回保存位置并将焦点还给原按钮。五份隔离检查点字节一致，浏览器异常和写请求均为零。136 项回归、前端类型检查和隔离生产构建通过。354 个封存版本校验通过。证据在 `.cache/qa/archive-transition-search-20261128/`。

## 2026-11-28 汉口难民区移交报道与民生后续

武汉 `AJ06-wuhan/1.6.12` 从10月25日上午的拟接管领事电，可对读10月26日刊出的移交报道和11月26日刊出的回顾。26日刊载的电讯标记伦敦25日，27日上午的领事电转述26日夜间情况。另列《伦敦新闻画报》原刊第989页的饶家驹接洽记载及第988页的临时供水报道。报道所载的行政范围、交接时刻、入住总数及供水启供日各按出处登记，未载字段保持缺载。 [25日领事电](https://history.state.gov/historicaldocuments/frus1938v03/d326) · [26日刊载电讯](https://paperspast.natlib.govt.nz/newspapers/PBH19381026.2.32) · [27日领事电](https://history.state.gov/historicaldocuments/frus1938v03/d341) · [画报公开影印集](https://www.edb.gov.hk/attachment/tc/curriculum-development/kla/pshe/references-and-resources/chinese-history/70th_victory_album_20161013_part_3.pdf)

223项史料和接口回归通过。新旧两版114条固定回放、114次预览、4次恢复及2次错版拒收通过。两种宽度共4组浏览器测试核对10月25日报告与11月刊文跳转、归档阶段日期和返回保存位置。原生只读工具与 API 日期投影一致，两份隔离检查点字节一致。355个封存版本、目标绑定及资料生成检查通过，其余44档审计逐项一致。武汉北线窗口继续绑定档案 `1.6.3`。证据在 `.cache/qa/wuhan-civil-followup-20261128/`。

## 2026-11-28 文书所述事项日期

武汉 `AJ06-wuhan/1.6.13` 为五份汉口文书登记六条所述事项日期。10月25日领事电的拟接管事项登记为计划，27日领事电所述前一晚登记为10月26日，11月26日画报所述接洽也登记为10月26日。完成移交、公告或正式交接以及临时启供日期分别保留缺载。 [25日领事电](https://history.state.gov/historicaldocuments/frus1938v03/d326) · [26日刊载电讯](https://paperspast.natlib.govt.nz/newspapers/PBH19381026.2.32) · [27日领事电](https://history.state.gov/historicaldocuments/frus1938v03/d341) · [画报公开影印集](https://www.edb.gov.hk/attachment/tc/curriculum-development/kla/pshe/references-and-resources/chinese-history/70th_victory_album_20161013_part_3.pdf)

前端和 DSH 只读检索可按所述日期或出处查找文书。预览、当前帧观察和文书、事件检索按同一条目返回 `document_reported_dates`。原有文书条目日期、阶段日期及回放顺序沿用封存记录。所述日期须引用该文书的固定出处，越版文书、日期倒序及同档其他文书的出处均有拒收检查。

243 项回归、前端类型检查及隔离构建通过。四组浏览器验收共核对 16 次预览，覆盖日期搜索、出处链接和键盘返回，各组未产生写请求。合并回放任务在新版完成后终止，旧版用同一校验函数单独复验。两版合计 118 条回放与 118 次预览、4 次恢复及 2 次错版拒收均通过。356 个封存版本和目标绑定校验通过，两版共享原来源包，现有窗口继续使用其原绑定。其余 44 档审计一致。证据在 `.cache/qa/wuhan-document-reported-dates-20261128/`。

## 2026-11-28 按文书所述日期范围查找史料

淞沪 `1.1.6`、嘉陵江 `1.3.4`、受降总览 `1.6.9` 为九份固定文书登记所述日期。淞沪并列南市难民区声明记载的开放日和领事电所述跨日情况。嘉陵江年表所述起止与《红星》报刊载日分别登记。受降总览把同一场南昌典礼与《宜黄简报》两期刊日分列，上海市党政接收委员会首次会议的具体日期仍缺载。 [红十字国际委员会通报](https://library.icrc.org/library/docs/DOC/CIRC_1932_1941.pdf#page=295) · [上海领事电](https://history.state.gov/historicaldocuments/frus1937v03/d743) · [徐向前年表](https://cpc.people.com.cn/GB/67481/71472/4844772.html) · [《宜黄简报》续篇](https://www.saac.gov.cn/zt/2014-08/28/content_64506_2.htm)

按 `YYYY-MM-DD` 查询可命中已登记日期范围的首日、末日和中间日期。前端显示「所述日期范围包含检索日」，DSH 文书和事件检索返回 `reported_date_match`。结果仍按档案条目顺序展示。范围命中只表示来源的覆盖时段。精确日期查询的旧续页签名须通过重新查询第一页更新。

244项回归、前端类型检查和隔离构建通过。12组桌面及窄屏浏览器核对了三档新旧版的日期搜索、命中提示、出处显示和返回位置，六份隔离检查点字节一致。六版共116条回放、同数预览、12次恢复及6次跨版拒收通过。三档新旧版沿用相同固定来源包，另42档审计一致。359个封存版本、目标绑定和资料生成检查通过。证据在 `.cache/qa/archive-reported-date-ranges-20261128/`。

## 2026-11-28 全目录文书日期复核清单

过程审计可导出逐文书日期清单。每行含固定档案版本、来源包摘要、回放序号、文书条目日期、所述事项日期范围、归档时段及出处。日期状态分为未标注、明确缺载、已有日期及两者并存。未标注且存在不重叠的直接归档日期比较时，记为优先复核线索。统计期间比较单列，日期差异由复核者按原文判断。

```bash
.packaging-venv/bin/python tools/qa/history_process_audit.py \
  --output .cache/qa/document-date-review-inventory-20261128/history-process.json \
  --document-date-csv .cache/qa/document-date-review-inventory-20261128/document-date-review.csv
```

45档共245份固定文书。228份未标注，其中12份符合优先复核条件。已标注的17份中，11份为已知日期、5份明确缺载、1份混合。逐项核对245个固定档案地址，复导出的CSV字节一致。会师 `1.5.7` 为6月27日题录、7月1日贺电和7月5日改编命令登记所述日期范围。前两项的实际会合日期仍须核读，7月5日仅登记转录明确所载的组织决定。 [题录](https://shizhiku.com/p/detail/wpa659fcdcb8/) · [公开转录](https://m.thepaper.cn/baijiahao_12844029)

92项专项回归通过。甘孜新旧版42条回放、同数预览、4次恢复、2次错版拒收及桌面与窄屏共12次浏览器预览均通过，原生只读工具与 API 结果一致。360个封存版本、对应目标绑定和长征资料生成校验通过，其余44档审计逐项一致。证据在 `.cache/qa/document-date-review-inventory-20261128/`。

## 2026-11-28 优先复核的文书日期补全

复核八档的11份文书，新增31条所述事项日期记录。台儿庄3月23日、24日、27日是分列日期，百团大战综述的前两段之间不补日期，武汉中山舰的两条日期属于战后文保，不替换1938年的归档日期。泸定桥《战士》第186期刊日异说待核原报，暂不改动。八个新增版本复用原固定来源包，另外37档及原有登记保持不变。

96项定向回归通过。八档15个版本通过231条固定回放、231次只读预览和30次恢复，另验证16次错版预览拒收。桌面与窄屏核对台儿庄、百团大战、第三次长沙与武汉的新旧版检索。证据在 `.cache/qa/document-date-priority-review-20261128/`。

## 2026-12-06 逐阶段史料出处清单

新增 `history_process_audit.py --phase-evidence-csv`。每行记录固定版本、来源包摘要、阶段编号、阶段引文、已绑定事件序号与文书序号。阶段直连文书与统计所依文书分列，错号或未解析的地址另列。文书关联只供史料查阅，不会补写事件、部署或可执行状态。

45档共183个阶段。81个未登记结构化事件的阶段中，47个已有同版文书可查，其中43个是只读附录，两个是统计参考，两个是累计参战参考。其余34个为只有阶段引文的累计参战参考。全部211处阶段直连文书和42处统计文书关联均能定位到对应版本，原过程审计 JSON 和文书日期 CSV 字节不变。

`verify_history_process_audit` 69项通过，覆盖错文书序号、不把文书当事件，以及全目录同版来源包与回放序号的核对。过程审计拒绝与任一 CSV 共用输出路径。证据在 `.cache/qa/phase-evidence-review-20261206/`。

## 2026-12-06 累计阶段对读文书

万家岭 `2.3.8`、台儿庄 `1.1.6`、湘西 `1.1.7`、桂南与昆仑关 `1.1.5` 新增9组同版文书关联。文书分别注明档案题录、战后概述或可辨影像的范围。台儿庄3月31日电的到件日期、湘西6月7日嘉奖稿的署日和会战终日继续分开。在固定文书预览与 DSH 原生文书检索中，此类关系单列为 `document_reference_phases`，不参加文书归档日期比较。 [万家岭专题](https://www.saac.gov.cn/zt/2014-09/05/content_65502.htm) · [台儿庄专题](https://www.saac.gov.cn/zt/2014-09/03/content_65289.htm) · [湘西专题](https://www.saac.gov.cn/zt/2014-09/15/content_67076.htm) · [昆仑关专题](https://www.saac.gov.cn/zt/2014-09/09/content_65801_2.htm)

逐阶段清单的34项仅引文累计参考中，4项已有可对读文书，剩余30项。4个新版同各自上一版共享封存来源包，单位、阶段、计算规则及目标内容不变，旧版没有新增对读结果。全目录372个封存版本及目标绑定通过检查；84项专项回归、前端类型检查和隔离构建通过。八个新旧版本通过162条回放与同数预览、16次恢复及8次错版拒收。桌面和窄屏共16组浏览器检查，通过预览、范围说明、返回位置、旧版兼容及存档字节核对。证据在 `.cache/qa/cumulative-stage-witnesses-20261206/`。

## 2026-12-06 长征档案累计参考与阶段检索

乌江 `1.1.7`、嘉陵江 `1.3.5`、四渡赤水 `1.4.9` 和乌蒙山 `1.3.2` 新增9组同版文书关联。乌江并列两个起始日口径以及全程、局部渡毕的不同范围。嘉陵江区分计划形成、局部片段与年表所载结束日。四渡赤水分列电报署日和后出回顾，乌蒙山区分毕节出发、野马川会议和两军团先后到达。 [乌江新华社回顾](https://www.xinhuanet.com/politics/2019-07/10/c_1124736075.htm) · [乌江《学习时报》转载](https://www.mem.gov.cn/xw/ztzl/2021/dsxxjy/xxfd/202103/t20210329_382216.shtml) · [嘉陵江年表](https://cpc.people.com.cn/GB/67481/71472/4844772.html) · [四渡赤水图文](https://m.ccdi.gov.cn/content/99/2d/12373.html) · [乌蒙山到达记述](https://zhuanti.mct.gov.cn/history_detail/773.html)

回溯前端的阶段筛选能列出累计对读文书。前端与原生事件、文书检索均支持累计阶段名称、编号和文书适用范围。累计阶段日期不作为文书所述日期范围加入搜索。旧版不继承新版关联；已增加新字段检索的档案须重取非空关键词查询的旧续页签名。仅引文累计参考从30项降至26项。

85项专项回归、前端类型检查及隔离构建通过。八个新旧版本完成158条固定回放与同数预览、16次存档恢复和8次错版预览拒收。四个长征档案和台儿庄新旧版通过20组宽窄屏检查，覆盖阶段筛选、名称与适用范围检索、预览及返回原保存位置。376个封存版本及目标绑定通过检查，四档单位、阶段和固定来源包保持不变。证据在 `.cache/qa/long-march-reference-search-20261206/`。

## 2026-12-06 长沙、衡阳等八档累计阶段对读

三次长沙会战、衡阳、豫湘桂、百团大战、1944年敌后局部反攻总览及长平共补21组同版文书关联。第一次长沙分列要图范围与专题的恢复日期。第二次长沙保留中国史料集的会战分期与日方档案展项的作战分期、编号。第三次长沙将战后备忘录与战时段落分列。衡阳并列地方文章和馆方导言的不同起日，战后第十军要报的署月不改战事终日。长平按古历月和纪年异文查阅，不倒推出公历日。 [湖南史料集前言](https://css.hunan.gov.cn/css/tslm/hxws/wssy/201204/sxrj_52819_13/201609/t20160905_3253626.html) · [日方档案展项](https://www.jacar.go.jp/exhibition/nichibei/popup/19410918b.html) · [美国外交文书](https://history.state.gov/historicaldocuments/frus1942China/d23) · [衡阳档案专题](https://www.saac.gov.cn/zt/2014-09/15/content_67060.htm) · [长平分期研究](https://dept.hdc.edu.cn/u/cms/xb/201801/06102146vorl.pdf#page=2)

仅有阶段引文的累计参考从26项降至18项。此项统计只表示已登记对读文书，不表示新增可执行阶段。8个增量版本与各自上一版共享来源包，原编制、阶段、目标和既有版本登记不变，另37档审计逐项相同。85项专项回归、384个封存版本及目标绑定检查通过。16个新旧版本通过208条固定回放与同数预览、32次恢复、16次错版拒收及32组宽窄屏验证。证据在 `.cache/qa/campaign-reference-reconciliation-20261206/`。

## 2026-12-06 抗美援朝和长征十档累计阶段对读

第四、第五次战役、秋季战术反击、1953年夏季反击，以及金沙江、大渡河—泸定桥、包座、湘江、百丈关、红二十五军长征共补19组同版关联。第四次战役保留起讫相同而对象不同的中美分期。秋季反击的谈判休会只作同期背景。夏季反击分列协定签署和生效。湘江把战前统计、战役期间的部分减员和长征起步以来的累计减员分列，不据其中一项倒推出全役阵亡数。 [中方战史](https://www.81.cn/zt/2020nzt/zgrmzyjkmyccgzz70zn/yxzg_196573/9916026.html) · [美方分期](https://history.army.mil/portals/143/Images/Publications/catalog/19-4.pdf#page=1) · [板门店文书](https://history.state.gov/historicaldocuments/frus1952-54v15p1/d286) · [停战协定](https://www.archives.gov/milestone-documents/armistice-agreement-restoration-south-korean-state) · [湘江研究报道转载](https://www.crt.com.cn/news2007/News/shmw/2026/3/263241759398IE9GE1385A74H6KEHA0_2.html)

此前只有阶段引文的18项中，10项已有可对读文书，余8项没有独立封存文书条目。增量版本沿用各自前版的来源包及编制、阶段和目标，另外35档审计逐项相同。85项专项回归、394个封存版本与目标绑定、长征资料生成校验通过。20个新旧版本完成292条回放与同数预览、40次恢复、20次错版拒收和40组宽窄屏检查。证据在 `.cache/qa/campaign-reference-original-records-20261206/`。

## 2026-12-06 最后八档独立文书与累计参考验收

缅北滇西、车桥、上甘岭、夏秋季防御、抗美援朝第一至第三次战役及腊子口新增14份封存文书。缅北滇西要图的题录期按月查阅。车桥分列3月5至6日核心过程、3月8日电报及专题记述到3月13日的后续。第二次战役的两线日期分别登记，第三次战役分列撤离、入城、发报及整段收束。8个新版本仍按原有阶段和编制，原回放内容未改写。上甘岭和夏秋季防御新版按已声明日期分组，部分条目在新版的浏览顺序改变。旧版顺序与存档不迁移。 [缅北滇西要图题录](https://www.saac.gov.cn/zt/2014-09/15/content_67040.htm) · [车桥电报题录](https://www.saac.gov.cn/zt/2014-09/15/content_67054.htm) · [第二次战役评析](https://www.81.cn/zt/2020nzt/zgrmzyjkmyccgzz70zn/zjls/9916016.html) · [第三次战役同期领事资料](https://history.state.gov/historicaldocuments/frus1951v07p1/d23)

逐阶段审计中，原来仅有阶段引文的34项累计参考均已可查同版对读文书。另2项累计参考已有统计文书。审计复用已验证的文书索引，避免一个事件的绑定错误被重复记成各条文书的错误。复导出的过程 JSON 和两个 CSV 与使用逐文书预览时的正常输出字节一致。86项专项回归、402个封存版本及对应目标绑定均通过校验。16个新旧版本完成100条固定回放及同数预览、32次恢复、16次错版拒收和32组宽窄屏检查。证据在 `.cache/qa/campaign-reference-first-documents-20261206/`。

## 2026-12-06 逐事件文书对读复核清单

史料过程审计新增 `--event-document-csv`。逐条导出 45 档的 196 个已绑定事件，保留封存版本、来源包摘要、事件序号、原出处和已登记对读文书。只有同一文书出处下的同名地点与明确关联的名册单位才列为具名线索。文书所述事项日期须同时与操作、回放的日级范围重叠，且与具名线索使用同一出处；题录日期、计划及其他文书出处不补齐这一条件。匹配仅供人工复核，不证明具体到场或部署。

173 条未关联对读文书，19 条有关联但无上述具名线索，万家岭 3 条有同地名和具名单位、未达同源事项日期条件，甘孜 7 月 5 日改编条目同时有同源日级重叠，仍列为编制参考。90 项史料审计与版本专项回归通过。证据在 `.cache/qa/event-document-review-20261206/`。本轮不改变原史料、阶段、部署、推演参数或任何存档。

## 2026-12-06 达维、永坪、将台堡及兴隆镇文书对读

懋功 `1.4.3`、红二十五军长征 `1.6.5`、三大主力会师 `1.5.8` 新增七份只读文书，为五个已绑定事件提供对读。达维并列红二师6月12日电报刊本的“八十团”和后来回顾所列第74团，刊本中午的记载不回填为整段会师钟点。永坪分列15日先抵、16日会合、17日联席决定和18日布告记载，同时保留另一篇档案馆回顾所列15日会师的异文。将台堡与兴隆镇分别对照22日和23日，新华社原文未点名接应一方的具体师，保留原报道粒度。 [达维电报刊本，第42页](https://ivantsoi.myds.me/web/schoolebook/pdf/051027.pdf#page=42) · [达维回顾](https://www3.xinhuanet.com/politics/20261001/565eea43978344a9bd7abf0eb6071402/c.html) · [永坪日期分记](https://fgw.pds.gov.cn/contents/22248/754352.html) · [湖北省档案馆文章转载](https://da.xzdw.gov.cn/dawh/hsdags/202608/t20260828_693122.html) · [新华社会师回顾](https://www.cac.gov.cn/2016-08/22/c_1119432029.htm)

六个新旧版本经隔离 HTTP 完成121帧、等量只读预览、12次磁盘恢复、六次错版拒收和七次原生工具分发查询。91项专项回归、405个封存版本及目标绑定校验通过。旧版条目在新版中的相对顺序与内容保持不变，其他42档的审计逐项相同。证据在 `.cache/qa/reunion-event-witnesses-20261206/`。本轮未调用模型或执行引擎，不改动阶段、编制、初态参数或既有存档。

## 2026-12-06 回放关联文书的事项日期对读

固定史料回放的关联文书卡可直接展开文书所述事项日期，显示与本帧的日期关系、计划或资料记述、范围及逐项出处。卡片默认折叠，日期不重合时摘要标出数量。对读只认链接文书一侧声明的出处，不以题录日期替代所述日期。日期重合不表示同一事件，未登记事项日期时显示缺载提示。DSH 原生 `retrieve_history(kind="events")` 与 HTTP 只读预览使用同一比较逻辑，结果不写入存档，不变更续页或来源包摘要。

113 项历史专项与 10 项界面合同通过，前端类型检查和隔离生产构建通过。四份新旧版本分别在 1440 和 390 像素宽度下验证展开、日期不重合标记、旧版无关联回退、缺载提示、进入文书与返回已保存位置。浏览器未发送写入请求，四份隔离存档字节保持一致。全库复核候选数不变，甘孜两条的对读日期出处收窄至实际链接的来源，文书原始出处不变。证据在 `.cache/qa/replay-related-document-dates-20261206/`。

## 2026-12-06 最新45档固定回放全量复验

改进 `tools/qa/history_source_replay_audit.py`。逐帧对照已提交、只读预览与恢复后的日期说明。`--guard-previous` 在仅验最新版时逐档检查旧版本摘要不能预览新版。`--verify-document-dates` 对已有文书关联的事件调用原生只读分发，对照事件定位、日期关系、原注及出处，检查存档未被写入。独立对照从已封存出处审计导出，不将日期重合判为同一事件。

45 个最新版全部通过，合计 685 帧、685 次只读预览、90 次磁盘恢复、45 次旧版摘要拒收，以及 28 个事件的原生日期查询对照。逐档确认版本、源包摘要、帧数与独立过程审计一致。永坪另经独立进程在禁用封存索引、编辑资料和当前地名目录的条件下，从第 12 帧恢复，继续读完余下 4 帧，读档时检查点字节与日期说明不变。证据见 `.cache/qa/latest-archive-full-20261206/`。

隔离串行验收约 313 秒，包含提交、预览、原生分发与恢复。武汉约 148 秒，万家岭约 50 秒，湘江约 30 秒。这是整套 QA 的运行耗时，不是单次界面响应时间。未调用真实 DSH 模型、AFSIM、编辑语料或当前地名目录，不代替完整历史过程、部署或历史效能验收。

## 2026-12-06 固定史料检查点提交与恢复性能

武汉 `1.6.14` 第38帧存档的推进、预览和恢复分开计时。剖析显示推进成本集中在保存前的 JSON 树检查和编码。固定史料提交保留完整的来源链与结构校验，复用一次严格 JSON 编码和该编码的摘要。以标准只读状态恢复时，同一次签名编码也检查所有数值有限；旧标志或旧运行字段仍走原完整校验路径。压缩 V3 和便携 V1/V2 格式不变。

从同一检查点交错比较原路径和新路径各 5 次。推进中位数 2.681 → 1.800 秒，磁盘恢复 2.485 → 2.026 秒，只读预览均约 0.028 秒。排除新记录时间和性能计时元数据后，完整恢复内容、原文、预览与记录指纹一致。175 项回归覆盖落盘失败与重试、旧格式、压缩摘要及拒收 NaN 和溢出指数。红二十五军长征新旧版本另通过 29 帧与预览、四次磁盘恢复和两次错版拒收。永坪独立进程仍能在禁用外部目录后按原存档接续至末帧。证据在 `.cache/qa/archive-read-path-profile-20261206/`。本轮测的是固定史料阅读，未调用 DSH 模型或 AFSIM。

## 2026-12-06 永坪联席决定与改编番号

红二十五军长征 `1.6.6` 将既有 9 月 18 日原帧绑定到只读改编附录。保留 17 日的联席决定和 18 日的联欢、改编记载的区别。附录以出处登记红二十五、二十六、二十七军顺次对应第75、第78、第81师，并新增红十五军团及三师的四个参考节点。直属覆盖仅部分，单位交割、人数、装备、库存与在场状态不据沿革反推。 [陈鹤桥回忆](https://www.dswxyjy.org.cn/BIG5/n/2014/0121/c244516-24182609.html) · [国防部会师综述](https://www.mod.gov.cn/gfbw/gfjy_index/16418522.html)

初次结构复核发现附录新番号未登记早期时段的范围，会触发原有三个局部窗口的缺载准入。修订未发布候选后，四个新番号在原窗口明确为后续参与或超出档案时段，三个窗口的候选集合和目标内容与旧版逐项相同，累计候选同样保持。附录无计算入口。原稿绑定后仅当事件、阶段和原文摘要精确匹配时才保留原复核意见，改写正文或换阶段均不能沿用。

最终 239 项专项回归通过，两个版本通过32帧固定回放、同数预览、四次恢复、两次跨版拒收及四组宽窄屏验证。原生只读检索与预览均保留原复核意见，屏幕标注不展示实时部署或战损。406个封存版本及对应目标绑定校验通过，既有版本摘要保持不变。证据在 `.cache/qa/yongping-archival-organization-20261206/`。

## 2026-12-06 从历史编制查阅单位沿革

历史部队编制面板沿用封存阶段和事件资料，逐单位列出其直接参与的编制与任务沿革，显示关系两侧、日期、记载范围和本版出处。只有当前回放存在与阶段编号和事件编号一致的封存帧时，才提供只读预览入口。单位被同一事件提及，但不在某条关系的两侧时，不显示为该单位的沿革。

固定史料查询 `retrieve_history(kind="events", unit_id=...)` 保留整条事件的 `transitions`，另用 `unit_transitions` 列出该单位直接涉及的关系及出处。空列表表示该事件虽带有沿革，但所查单位不在其中。红二十五军和第75师分别核对关系来源侧和对应侧，红十五军团不继承三条军至师的直接沿革。旧版不返回尚未登记的单位或关系。

后端回归 226 项、前端合同 11 项、插件语法检查、前端类型检查与隔离生产构建通过。隔离浏览器完成新版及旧版各两组桌面与390px窄屏检查，验证键盘直达第14条、保留该条原复核意见，并可返回已保存位置。浏览器无横向溢出、页面异常或写入请求，隔离存档字节保持不变。未调用真实模型或 AFSIM。证据在 `.cache/qa/archival-unit-transitions-20261206/`。

## 2026-12-06 全目录单位沿革与版本隔离

新增可独立运行的全目录核验。读取 45 个档案的 406 份封存定义，按定义摘要核对各版沿革登记，再通过隔离的前端 API 和后端原生工具核验实际查阅路径。打开 38 个版本，覆盖全部 33 个登记了沿革的版本和 5 个新增记录之前的相邻版本。

35 条按版本计数的沿革均可定位到同版事件帧，关系字段、出处题名、定位和链接与登记相符。89 次关联单位查询中，有 13 次正确返回空的直接关系清单。33 次未关联单位查询未误返回对应事件，38 次错版摘要预览被拒收。新增记录未出现在相邻旧版。试验内存战局与磁盘检查点均未被查询改变，未调用模型、AFSIM 或编辑语料。

最新版范围仍是 5 个档案的 7 条记录。其中编制改编 4 条、接替 2 条、任务分派 1 条。其余 40 档尚无这种结构化登记，此测试不证明其没有发生相关变化，也不证明已登记记录具有人数、装备或库存交接证据。明细在 `.cache/qa/archive-lineage-all-editions-20261206/verified.json`。

```bash
PYTHONDONTWRITEBYTECODE=1 .packaging-venv/bin/python tools/qa/history_archive_lineage_audit.py --output .cache/qa/archive-lineage/results.json
```

## 2026-12-06 万家岭番号异文与编制时序

万家岭 `2.3.9` 新增三条只读文书。四川省情网分篇 PDF 第135页（印刷第237页）将新编第13师、第15师分别列于第72军、第78军。武汉会战序列表采用相同对应，郭代习论文印刷第118页却在万家岭的参战列举中采用相反对应。两篇后出军史将对调系于1939年初，登记为较晚时段的对读线索，不回填1938年10月名册，也不将相关网页视为两份独立原令。 [四川省情网刊本](https://www.scsqw.cn/upload/main/contentmanage/article/file/201702232013105697.pdf#page=135) · [武汉会战序列](https://m.krzzjn.com/show-354-77249.html) · [郭代习论文](https://www.krzzjn.com/uploadfile/2018/0604/20180604092232868.pdf#page=8) · [第72军军史](https://m.krzzjn.com/show-1726-79009.html) · [第78军军史](https://www.krzzjn.com/show-1726-79022.html)

第66军相关的第160师与第161师继续分列。郭代习论文第119页的后一师号末字在所核电子刊本缺显。张莘回顾记第161师一部，档案局题录及已核读封面不足以证实该师号。三个上级的名单复核均直达同版文书，仍保留待核标记。没有新增当日到场、行政改隶或人员装备交割结论。 [第66军详报题录](https://www.saac.gov.cn/zt/2014-09/05/content_65511.htm) · [张莘回顾](https://cpc.people.com.cn/n1/2023/1221/c443712-40143730.html)

后续查档线索为中国第二历史档案馆所藏《第三十集团军战斗详报》（1938 年 12 月）。本轮只核读了何林锋论文印刷第49页的题录和转引，未见原件，不以该转引确定10月实配。 [《重庆地方志》2022年总第22期](https://dfz.cq.gov.cn/fzyd/qk/202311/P020221214584817250499.pdf#page=51)

既有单位、阶段和数字逐项相同，原46条档案内容与相对顺序不变。两版通过95帧及相同数量的只读预览、4次磁盘恢复、2次错版拒收，另通过6次原生查阅、4组宽窄屏检查和258项相关回归。既有跨夜日期复核重新绑定至不变的原记载，全库阶段日期复核无新增缺项。全库407个封存版本和目标绑定均通过，目标登记沿用旧版内容，既有窗口不改绑定。与前次全库审计比较，仅万家岭发生档案差异。证据在 `.cache/qa/wjl-lineage-sources-20261206/`。

## 2026-12-06 武汉与万家岭序列表交叉核证

核读黄国峯、田家绮文章印刷第72页表三（PDF第11页）及图注。第72军与新编第13师、第78军与新编第15师的对应与四川方志的编成段一致。图中第66军下列第159师、第160师，这不能解决10月7日部分投入记录的师号异文。表头概括1938年6月至10月27日，未载首日。图注注明转引2011年书稿，不视为1938年原始名册或交接清册。 [表三原页](https://www.mnd.gov.tw/en/File/25961#page=11) · [四川方志编成段](https://www.scsqw.cn/upload/main/contentmanage/article/file/201702232013105697.pdf#page=135)

武汉 `1.6.15` 与万家岭 `2.3.10` 各追加一个同版只读条目，分别从第66、72、78军的编制复核打开。万家岭另保留图表与既有两条异文说明的对读关系。两档旧帧内容与相对顺序、编制、阶段、数字、历史窗口均不改动。未取得第三十集团军详报原件，后续调档线索见 [万家岭档案核读说明](docs/history_evidence/wanjialing_october/README.md)。

两个最新版的110帧回放及等量预览、4次存档恢复、2次错版拒收通过。新旧版两档各在1440px及390px核验界面，共8组。只读浏览无写入，隔离存档字节不变。259项相关回归、409个封存版本及目标绑定通过。较前次全目录审计，只有这两个档案改变，未增加结构化历史事件或可执行初态。证据在 `.cache/qa/wjl-original-record-finding-20261206/`。

## 2026-12-06 前端区分窗口绑定版本与回溯档案

会战窗口配置页显示窗口原绑定和最新可读回溯档案。只读接口与离线审计共用版本对照规则，区分同版、仅回溯资料差异、资料待复核。比较前分别核对封存定义和来源包。若有更新但不可读的版本，明确报告，不把该版本当作已通过比较。比较失败可重试，不替换窗口或阻塞原有流程。切换范围会撤销对照请求。

通过实际接口复核全部7个已登记窗口的最新版。4个仅有回溯资料差异，3个因阶段资料差异标为待复核。每个窗口仍读取自己的初态和开局阶段，把更新版强行作为窗口初态的7次请求均被拒收。比较没有提交、迁移或创建战局。

163项相关回归、前端类型检查和隔离构建通过。万家岭与会宁共4组宽窄屏验证，覆盖两类提示、单次故障后键盘重试、切换范围后迟到响应不覆盖现有界面，以及无写入请求。未调用真实模型或 AFSIM。证据在 `.cache/qa/archival-window-version-comparison-20261206/`。

## 2026-12-06 区分窗口登记阶段与其他档案差异

版本对照可按已登记的窗口编号和版本比较阶段条目。后端先核对窗口与所选战役、封存初态版本和摘要的一致性，再比较登记阶段内容与顺序。档案其他非附录阶段的新增、改变和缺失单列。该对照不判断跨阶段继承、其他依赖或历史效能，也不替换任何绑定。

通过真实只读接口核对全部7个窗口的15项登记阶段（按窗口计数）。阶段条目与顺序均未变。甘孜、会宁、将台堡的全档阶段差异来自“甘孜至三大主力会师参考”和“红二方面军整编集结”，两条均不在三个窗口各自的阶段清单内。反例验证登记阶段被改写、缺失、重排、窗口版本参数缺失和与所选档案版本不符。前端拒绝显示同一史料版本但不同窗口的返回结果。

153项相关回归、前端类型检查和隔离生产构建通过。万家岭与会宁共4组宽窄屏验证，覆盖键盘展开差异、错窗口返回后重试、切换范围后迟到响应不覆盖当前界面。未写入任何对局，未调用模型或 AFSIM。证据在 `.cache/qa/archival-window-phase-comparison-20261206/`。

## 2026-12-06 回溯版本列表读取性能与封存复核

一次版本列表请求只解析一次战役目录。每个档案定义仍完整检查结构，摘要编码同时检查非有限数值。共享来源包只在当前请求内复用已通过完整性检查的对象，仅用一次的包不缓存。每个版本与定义摘要、事件日期排序及事件和文书的关联仍独立核验。测试覆盖请求之间的文件损坏、未封存版本、正确与无效版本共用来源包，以及排序规则不符。

同一档案、同一进程交错执行原路径和新路径各9次，45档完整列表逐项一致。读取函数中位数（毫秒）为武汉486.19→373.99，万家岭296.23→203.32，第五次战役105.84→55.45，第二次长沙21.22→7.26。此计时不含网络、前端渲染、模型生成或AFSIM，不作为整轮运行时延。

隔离浏览器在1440px与390px均验证最新封存版、旧版显式选择、旧版重载保留和不可读版本不进入下拉列表。285项相关回归、409个封存版本及目标绑定通过。车桥在旧源码也返回新续编目录，因此原有固定五版本断言改为核对全部档案定义文件及其数字版本顺序，保留兼容默认版和旧版使用要求。证据在 `.cache/qa/archive-inventory-read-20261206/`。

## 2026-12-06 三档长征时间线的出处对读

中央红军巧渡金沙江 `1.3.5` 并列 4 月 29 日指示、4 月 30 日柯渡安排及当日政治工作训令。传达材料不作具体安排的签发或实施时间证据。三大主力会师 `1.5.9` 增列地区综述所记 8 月 5 日至 9 月 7 日起讫，与期间的哈达铺日记分开。红二十五军长征 `1.6.7` 分记 7 月 15 日晚沣峪口会议、次日出发和 8 月 21 日吴焕先牺牲，未补无来源的钟点。四份新增文书均为后出资料，网页刊日与所述日分列。 [云南党史网](https://www.ynds.yn.gov.cn/html/zhongyanghongjunqiaodujinshajiang/2024/9/3/dc49a7d7-4a88-44bf-a17a-79f1dfaf780b.html) · [甘肃长征专题](https://media.people.com.cn/n1/2016/0921/c401997-28729577.html) · [《百年潮》回顾](https://www.dswxyjy.org.cn/n1/2026/0903/c244516-40791810.html) · [平凉市政府纪念馆介绍](https://www.pingliang.gov.cn/api-gateway/jpaas-publish-server/front/page/build/info?alias=defaultSet&infoId=a1a7249ee2f745afa9b5e059ea5a522d&url=%2Fzjjc%2Fmswh%2Fhswh%2Fart%2F2022%2Fart_a1a7249ee2f745afa9b5e059ea5a522d.html&xxgkFlg=xxgk)

四处原叙述新增五组可双向查阅的同版关联。新增回归先在缺版本时失败，补齐后验证原帧与相对顺序、日期范围、错版不可见、源文双向查阅及原生只读工具不写战局。247 项相关回归通过，扩展后的原生只读核对单独重跑通过。六个新旧档案版本共通过 102 帧、同数预览、12 次恢复及 6 次错版拒收。412 个封存版本与目标绑定通过。另 42 档的过程审计记录未变，待复核原叙述从 45 降至 41，结构化事件仍为 197 条。未改部署、编制、正式窗口、目标规则和历史过程准入，未运行真实 DSH 模型或 AFSIM。证据在 `.cache/qa/long-march-chronology-witnesses-20261206/`。

隔离 HTTP 复验全部 7 个登记窗口。15 项登记阶段和顺序仍与前次一致，7 次使用最新回溯版代替原初态版本的请求均返回 409。三大主力会师相关窗口仅更新可读档案版本显示，原绑定及已记录差异保持不变。请求未读取用户存档或写入战局。证据为同目录的 `window-comparison.json`。

## 2026-12-06 登记窗口的相邻阶段证据

新增只读审计 `tools/qa/history_window_boundary_audit.py`。以各登记窗口的初态版本及封存来源包为准，分别列出相邻阶段、两侧原帧编号、已登记的直接阶段对读与单事件组织变化。不同窗口共用的同一版阶段对另作去重。相同日期、登记顺序和同一事件内的组织变化都不会被标成跨阶段交接。封存版不可读时不改用较新或较早的档案。

45 档中 41 档无登记窗口。7 个登记窗口均可读取原绑定，5 个只有一个阶段。万家岭两个窗口共 8 个交界，实际对应同一封存档案的 4 对相邻阶段。两侧均可定位到原帧，未登记这 4 对阶段的直接对读，交接仍未从现有史料证实。107 项相关回归全部通过，含 5 项本轮新增专项。只读审计的 JSON 和 CSV 位于 `.cache/qa/history-window-boundary-audit-20261206/`。本轮没有修改历史初态、历史执行窗口、在途状态或真实引擎配置。

## 2026-12-06 万家岭跨日文书与报纸原影像

按两个原绑定窗口的四处去重阶段交界核查馆方题录和各材料的日期范围。`AJ07-wanjialing/2.3.11` 追加三条可独立查阅的文书。《新华日报》1938年10月11日第1版社论引用10日中央社电，第3版报道武汉三镇的庆祝，两条使用同一报纸来源编号。何智霖、蘇聖雄刊本印刷第204页、注139以10日概括战事收束，保留与12日电报及第66军详报题录的范围区别。没有据此判定统一停战钟点、资源交割或新编制。 [四处交界对读](docs/history_evidence/wanjialing_october/四处跨日交界史料对读-2026-12-06.md)

新旧版共通过 103 帧、等量只读预览、4 次存档恢复和 2 次错版拒收。238 项相关回归通过。万家岭关联数量测试原先写死为 7，现逐帧用封存预览对照独立审计输出，并保留对整包重复预览的反例。结构化事件、编制和原帧保持不变，新增与旧版同版关联按各自档案读取，另 44 档过程审计逐项相同。413 个封存版本和目标绑定通过。7 个原绑定窗口的只读交界报告逐字节一致，未把新版资料迁入旧窗口。证据在 `.cache/qa/wjl-boundary-chronology-20261206/`。

## 2026-12-06 在窗口对读界面查阅绑定阶段史料

会战窗口配置沿用既有只读版本对照请求。返回的 `window_archive_evidence` 只读原绑定包，给出相邻阶段、各侧史料帧序号和阶段出处。前端区分只有一个阶段、未登记直接史料关联和已登记前后关联，均不将此项标为人员、装备、库存或任务群交接已证实。新版回溯档案可读状态继续与原绑定分开。拒收来自其他档案版本的附加证据，旧后端没有该字段时提示未提供，不影响当前绑定。

共用 `gentactix/historical_boundaries.py` 投影，全部 7 个窗口、8 个窗口级交界与离线审计逐项一致。253 项相关回归、隔离生产构建、类型检查及 1440px、390px 下万家岭与会宁四组浏览器验证通过。检查键盘展开、原帧序号与出处链接、滚动至末阶段、单阶段提示、错版重试、切换范围后丢弃迟到响应，不写存档、不调用模型或 AFSIM。证据位于 `.cache/qa/window-boundary-evidence-ui-20261206/`。

## 2026-12-06 武汉汉口民事交接范围对读

武汉 `AJ06-wuhan/1.6.16` 增收三封外交电文和一条后续新闻，新增只读附录。8 月 4 日电文规定美方协助范围，10 月 26 日晚电文记录领事所报情况，29 日电文区分原英租界 11 时治安交接和另迁困难，11 月 7 日新闻不补写新难民区的成立或迁移日期。10 月 25 日的委员会计划仍读作计划。 [教学对读页](docs/history_evidence/武汉汉口难民区治安与救济后续-2026-12-06.md)

254 项相关回归通过。新旧版完成 124 帧、等量只读预览、4 次恢复和 2 次错版拒收。8 项原生文书检索及 4 组宽窄屏浏览器检查验证新版可查、旧版不可见、两项所述范围分列，并保留原存档位置。414 个封存版本及目标绑定通过。武汉北线原窗口输入仍为 `1.6.3`，新版差异只归于回溯资料。另 44 档过程审计逐项相同。没有改变计算阶段或既存用户对局。证据在 `.cache/qa/wuhan-civil-administration-20261206/`。

## 2026-12-06 从窗口配置核对单条史料帧出处

现有窗口版本对照的只读响应增加各帧日期与出处投影，沿用原绑定来源包，不返回推演状态或额外的史料正文。单阶段窗口现在也可展开本阶段的史料，不伪造相邻交界。界面默认折叠原帧资料，使用键盘可展开某条的出处和页段。没有本帧出处的旧响应仍可显示条号和日期，并给出说明。需要全文时，可在历史战役回溯分析选择原绑定版并按条号查阅。

逐项对照全部 7 个窗口的封存包，按窗口计共核对 51 条帧地址及 55 条出处。254 项相关回归、类型检查、隔离生产构建及万家岭与会宁在 1440px、390px 的 4 组浏览器核对均通过。验证折叠、展开、单阶段入口、滚动至末阶段、版本错配重试、范围切换，不写战局或调用模型和 AFSIM。证据在 `.cache/qa/window-frame-citations-20261206/`。

## 2026-12-06 历史档案版本对照的目标资料校验

旧对照仅比目标记录的结构与内容是否相同。两个版本若引用相同但已失效的来源摘要，会漏报目标资料问题。版本对照现在复用 `objective_guidance` 逐版校验已登记阶段、不可用勘误、来源编号、摘要和出处，从而区分史料可读与目标资料待复核。同一档案版本有损坏，也不因左右相同而判为通过。第二次长沙 `1.0.0` 的显式勘误仍是有效归档，目标内容仍不可用。没有在登记缺失时回退到其他版本。

414 个封存初态的 514 项已登记阶段关联通过，其中 1 项是显式缺载勘误。`pin_historical_objectives.py --check`、235 项相关回归、前端类型检查与隔离生产构建通过。专项用隔离副本复现两版相同坏摘要，并验证同版坏登记不影响读取已封存的第一帧。该回放反例添加后单独复验通过。在桌面与窄屏注入临时登记故障，万家岭显示目标资料待复核、原窗口不迁移；会宁没有误报。4 组浏览器检查未写对局。证据在 `.cache/qa/archive-objective-binding-validation-20261206/`。

## 2026-12-06 淞沪三个历史日期的同版对读

淞沪 `AJ01-shanghai/1.1.7` 增列四份文书。1937 年刊本第 45 页可核 8 月 14 日声明的日期，不据声明推断部队实际到场。新华社回顾和上海方志转刊均分记 10 月 26 日夜与 27 日，分别保留有关命令、进入和汇齐的不同事项及日期精度。11 月 5 日纪念园介绍用于核对地域及日期，不引入展陈数字或现代地点坐标。 [声明影像](https://upload.wikimedia.org/wikipedia/commons/3/33/SSID-11242258_%E6%8A%97%E6%88%B0%E5%88%B0%E5%BA%95.pdf#page=49) · [新华社回顾](https://www.xinhuanet.com/politics/20250405/5b057649e5df4a1180f8b21f927b10d0/c.html) · [上海方志转刊](https://m.krzzjn.com/show-909-105472.html) · [金山卫展陈介绍](https://www.shanghai.gov.cn/jinshan/index.html)

保留原帧内容、顺序、编制与阶段。236 项相关回归、36 帧新旧版 API 回放及等量预览、4 次恢复和 2 次错版拒收通过。4 组宽窄屏检查验证新版能查对读文书，旧版不混入新增资料，预览后回到原存档位置。415 个封存版本与目标绑定通过，另 44 档审计不变。全库待复核原叙述从 41 降至 38，未增加可执行过程。证据位于 `.cache/qa/shanghai-three-date-witnesses-20261206/`。

## 2026-12-06 中印公路通车与抵昆日期对读

缅北滇西总览 `AJ19-burma/1.1.4` 新增四份对读文书。光明日报回顾正文区分1月27日芒友会合、28日芒友会师与畹町通车两场典礼。美国驻昆明总领事2月12日报告记车队1月11日启程、2月4日抵昆。美国空军工程史记启程为1月12日。美国陆军运输史将2月1日常例发运与2月4日抵昆分列，脚注另记早先小队1月22日抵昆。保留各来源原有对象和日期，不把3月总览的收束期视为道路最初通车日。未改原叙述、阶段、编制或目标，也未登记现代道路、输运能力和位置参数。 [光明日报转刊](https://news.sina.com.cn/o/2005-07-12/03436408923s.shtml) · [领事报告](https://history.state.gov/historicaldocuments/frus1945v07/d24) · [工程史第75页](https://media.defense.gov/2015/Apr/02/2001329844/-1/-1/0/AFD-150402-022.pdf#page=103) · [运输史第585页](https://history.army.mil/portals/143/Images/Publications/catalog/10-21.pdf#page=622)

237 项相关回归通过，并补测四份文书的原生只读检索和日期一致性。两个版本共 18 帧固定回放与等量预览、4 次恢复、2 次错版拒收、4 组桌面/窄屏查阅通过。浏览器未写入战局，两条回放原叙述可查新增对读文书，旧版未混入新版记录。416 个封存版本及目标绑定通过，另外 44 档审计不变。全库两条已复核独立叙述转为有同版文书，待复核项仍是 38，未增加可执行过程。证据位于 `.cache/qa/burma-road-date-scopes-20261206/`。

## 2026-12-06 《战士》第186期印字与刊期对读

大渡河—泸定桥 `LM05-dadu/1.3.4` 增列三份同版对读文书。马小鹤、王系文章图5的公开报头影像可辨出 `1935.5.3`，正文提示或应为6月3日；2006年《解放军报》报道标5月30日并说明原报日期有误；《建党以来重要文献选编》第十二册第179页题下及第180页文末刊印说明均标6月3日。三者分别是报头印字、后出报道与编者定年，尚无独立发行凭据。原条保留选编所列6月3日，并明确第（3）节没有单独记载所述事项日期。原统计、阶段、编制与回放叙述不变。 [公开报头影像及考释](https://www.thepaper.cn/newsDetail_forward_27371204) · [解放军报转刊](https://mil.news.sina.com.cn/2006-04-16/0644364122.html) · [文献选编](https://en.marxists.info/chinese/pdf/ccp/3/12.pdf)

239 项相关回归通过，三份对读文书的原生检索与回放日期一致。新旧版共 21 帧固定回放和等量预览、4 次恢复、2 次错版拒收，桌面及窄屏 4 组查阅通过。从旧版原条看不到新版考释；新版可直接按关联进入报头考释，再返回保存位置。全库 417 个封存版本及目标绑定校验通过，另外 44 档审计不变。未注释且日期与阶段不交叠的优先清单由 1 降为 0，只表示已标注歧义，刊期仍未定。证据位于 `.cache/qa/luding-186-imprint-20261206/`。

## 2026-12-06 在窗口版本对照中区分目标出处缺载与登记损坏

会战窗口的只读对照响应按阶段分别指明绑定版与最新可读版的目标资料状态。已登记、未登记、明示缺载、登记待核对和新版不含该阶段是不同状态。原有整版校验仍独立保留，整版目录有效不表示其每个阶段有目标出处。接口不返回目标内容，不更换窗口或源档案，不以此判断目标能否执行。前端通过可折叠列表显示开局和各阶段，两版标签分别显示。

逐项对照全部 7 个窗口的最新版与原绑定档案。按窗口计 15 条阶段登记中，两版均有 4 条登记了目标出处，11 条均未登记。同一档案阶段可能计入两个窗口。254 项相关回归通过，另复验新版缺少阶段的异常分类。Vue 类型检查和隔离生产构建通过。万家岭和会宁在 1440px 与 390px 下的 4 组浏览器检查通过，覆盖键盘展开、有效登记、正常缺载、隔离注入的损坏登记、错版重试与晚到响应取消。没有战局写入、模型或 AFSIM 调用。证据位于 `.cache/qa/window-objective-records-20261206/`。

## 2026-12-06 在窗口配置中只读查看绑定版原条目

从窗口对照展开一条绑定阶段的出处后，可直接查看该档案原条目。读取检查窗口编号与版本、档案版本、来源包摘要、条号及所属阶段，返回封存文本与条目标识，不返回态势或目标参数。配置页不需要新建历史回溯对局；收起、切换范围或切换窗口会丢弃在途响应。外部出处仍可单独打开。

241 项相关回归、前端类型检查及隔离生产构建通过。使用全部 7 个窗口的绑定封存包逐条对照，51 条响应与原帧文本和日期一致，7 条窗口外记录被拒绝；另验证错版、错误摘要及条号越界。万家岭和会宁在 1440px 与 390px 下的 4 组浏览器检查通过，覆盖键盘操作、焦点保持、错版不展示与重试、收起后丢弃在途读取。无战局写入、模型或 AFSIM 调用。证据位于 `.cache/qa/window-entry-reading-20261206/`。

## 2026-12-06 全目录相邻阶段与所有窗口版本核对

对 45 档最新封存版核对 90 组非附录目录相邻条目，并区分累计或统计参考、两侧有原帧但缺直接引用、以及已有直接前后引用。日期范围的先后、重叠或不可比较独立记录，不用于推导交接。另按各自绑定版检查 43 个窗口版本的 68 处登记交界，按档案定义和阶段对去重为 36 组。两类审计均未发现档案不可读，不把这些结果作为状态接续的验收。

249 项相关回归通过。全部 45 档的阶段顺序和封存摘要对照已有独立档案审计，两个新 CSV 行数与 JSON 统计一致。兼容模式下最新 7 个窗口的绑定、条号、阶段对与既有证据一致。隔离反例验证最新封存不可读时不降级到旧版，也不把累计参考或日期重叠当作连续阶段。未调用模型、引擎或写入战局。证据在 `.cache/qa/archive-stage-neighbors-20261206/`。 [分组与复核顺序](docs/全目录阶段交界证据与补核顺序-2026-12-06.md)

## 2026-12-06 会师三组阶段前后出处

会师 `LM15-reunion/1.5.10` 新增三组双向史料关联。湘西大事记把 7 月 2 日甘孜庆祝与 7 月 5 日发出组织命令分列。新华社回顾分别记述 10 月 10 日会宁庆祝、22 日将台堡会合和 23 日兴隆镇会合。新增出处仅用于说明先后与所述对象，不以庆祝、通电或发令推断全员到场或物资交接。两版固定来源包、原叙述、单位、阶段顺序及目标定义保持。 [湘西大事记](https://www.thepaper.cn/newsDetail_forward_14312607) · [新华社回顾](https://www.cac.gov.cn/2016-08/22/c_1119432029.htm)

250 项相关回归、新旧版共 48 帧回放及等量预览、4 次恢复、2 次错版拒收通过。六个方向的回放关联与原生只读检索结果一致。回溯及窗口版本对照各有 4 组桌面和窄屏浏览器检查，覆盖链接跳转、旧版隔离、原窗口绑定及无战局写入。418 个封存版本及目标绑定通过，其他 44 档审计不变；全部 43 个窗口版本的固定证据审计逐项一致。全目录两侧已有原帧但缺直接引用的条目从 41 降到 38，其中可明确比较先后者从 32 降到 29。证据在 `.cache/qa/reunion-stage-cross-references-20261206/`。

## 2026-12-06 武汉与第二次战役的战区范围对读

武汉 `AJ06-wuhan/1.6.17` 为北线潢川方向和江南局部各一条原帧关联同一份专题文书。第二次战役 `KW02-second/1.2.6` 为三所里与新兴里各一条原帧关联东西两线的大事记，分别保留 25 日与 27 日的两线发起日。原有局部记录的日期不被替换。两档的编制、阶段、条件及旧版资料原文均不变。 [国家档案局武汉专题](https://www.saac.gov.cn/zt/2014-09/03/content_65304_2.htm) · [抗美援朝大事记](https://news.12371.cn/2014/10/23/ARTI1414065228514997.shtml)

目录阶段审计新增共享同版文书地址，覆盖 4 组相邻条目，其中 2 组是本次补录。共享文书不计入直接前后引用，不为状态接续提供结论。252 项相关回归、146 帧固定回放与等量只读预览、8 次恢复、4 次错版拒收、8 组桌面与窄屏浏览器查阅通过。420 个封存版本及目标登记通过，另 43 档的史料审计和全部 43 个窗口版本的绑定审计不变。未调用模型或引擎。证据位于 `.cache/qa/cross-region-archival-context-20261206/`。

## 2026-12-06 直属名单出处复核筛选

编制面板分别提供下级覆盖声明和本版出处复核筛选。出处复核区分已有范围意见、出处仍待核和未登记意见。索引按固定档案及初态摘要绑定。旧接口无状态字段时仍可读原意见，登记不可读或摘要不符时不显示误导计数，保留原档案并允许原位重试。原生只读详细观察使用同一分类，紧凑观察不增字段。

永坪 `LM09-red25/1.6.7` 补红十五军团一条范围意见。陈鹤桥的回忆分列联席决定、庆祝和改编记载，可核三个改编师的隶属，不能据此认定其他直属机构或单位交接齐全。旧版 `1.6.6` 不沿用意见。全目录最新封存版的 203 个候选中，186 项已有范围意见，17 项出处仍待核，分布在 11 档，无未登记意见。按档号、版本、定义摘要及上级编号逐行比对，分类结果与全目录补全清单的 CSV 一致。所有原覆盖声明保持。 [陈鹤桥回忆](https://www.dswxyjy.org.cn/BIG5/n/2014/0121/c244516-24182609.html)

最终 274 项历史专项回归、前端类型检查与隔离生产构建通过。首轮发现一条旧断言要求两版复核意见始终相同，调整为只允许永坪新版新增这条经版本绑定的编辑意见，继续逐项比较原帧、编制、阶段和旧意见。1440 与 390 像素下实测万家岭筛出 4 个出处待核条目，永坪新旧版意见隔离、拒收错或缺摘要、重试、旧接口兼容以及切换存档后丢弃旧响应。三份隔离存档字节和存档位置均保持不变，未调用模型或引擎。420 个封存版本、297 份去重来源包及 420 个目标版本登记通过校验。证据位于 `.cache/qa/parent-review-facet-20261206/`。

## 2026-12-06 湘江与1936年金沙江的组织口径对读

湘江 `LM01-xiangjiang/1.7.4` 在军委名册复核中增列《百年潮》与《中国档案报》两项出处。1934年10月出发材料把主力军团与机关、直属部队所编两个纵队分列，不能当作同年11月湘江阶段的军委行政直属名册。报刊出处按正文与图注定位，未宣称核读命令原件。 [《百年潮》](https://cpc.people.com.cn/n1/2024/0627/c443712-40265314.html) · [《中国档案报》转载](https://www.krzzjn.com/show-2294-105291.html)

金沙江 `LM13-jinsha1936/1.5.2` 增列三项对读出处。湖南省档案局全宗介绍使用红二军团总指挥部的表述，《长征记》把木黄会师后的共同领导与正式设立统一机关分开。1936年大事记在4月仍分称两个军团，7月5日另载组成红二方面军的命令。并列记述，不把后来的组织命令回填4月。 [湖南省档案局](https://sdaj.hunan.gov.cn/sdaj/ggfw/kfda/qzjsn/201512/t20151228_2792049.html) · [《长征记》第三章](https://dangshi.people.com.cn/n1/2016/0805/c406330-28615254.html) · [《红二方面军大事记》](https://www.thepaper.cn/newsDetail_forward_14312607)

两条仍为出处待核，不改变冻结初态、原回放、覆盖声明或计算参数。全目录逐项比较 45 档、203 条复核项，仅两条最新版本的意见改变。185 项相关回归、420 个封存及目标版本校验、前端类型检查和隔离生产构建通过。两档新旧版各在 1440 和 390 像素查阅，共 8 组浏览器验证。原生详细检索与 HTTP 只读结果相同，旧版不显示新增材料，四份隔离存档字节不变且可恢复。证据位于 `.cache/qa/long-march-command-sources-20261206/`。

## 2026-12-06 嘉陵江与包座的红三十军番号对读

嘉陵江 `LM10-jialing/1.3.5` 增列央广刊载的姜廷玉回顾及《中共党史人物传》第54卷的后期名册记述。前者记录1935年3月28日第263团部分人员，国防部网站所载南充地方回顾写第268团。后者分别列第263团与第268团，所述范围是1936年10月，不能当作1935年首批单位或完整名册的凭证。 [央广回顾](https://wcm1.cnr.cn/pub/en_US/js2014/ycdj/20160918/t20160918_523142442.html) · [《中共党史人物传》刊本](https://mdw.marx.gq/maoxuan/wenxian/%E5%85%9A%E5%8F%B2%E4%BA%BA%E7%89%A9/%E4%B8%AD%E5%85%B1%E5%85%9A%E5%8F%B2%E4%BA%BA%E7%89%A9%E4%BC%A0%20%E7%AC%AC54%E5%8D%B7.pdf#page=30)

包座 `LM07-baozuo/1.3.3` 增列《贵州红色记忆》词条及程世才回忆的刊本页。词条与已有《长征记》都将第264团列在第89师。程世才提到战前调出一个师部和一个团，所引段未载番号及逐项交接，只支持不能把较早编成照搬到包座。中央档案馆的专题开放公告可作为进一步查档线索，不计为已核读同期名册。 [贵州红色记忆](https://www.gzhongsejiyi.com/item/4164?dir=0) · [程世才回忆](https://ivantsoi.myds.me/web/schoolebook/pdf/051027.pdf#page=193) · [国家档案局公告](https://www.saac.gov.cn/daj/yaow/202610/47471a679e6f4019ab4a0c7d2a1e02c8.shtml)

185 项历史回归、420 个封存及目标版本校验通过。两档新旧版在1440与390像素下共 8 组浏览器核对，保存位置和四份隔离存档字节保持。全目录按 45 档、203 条复核项复查摘要及覆盖，仍为 186 项已有范围意见、17 项出处待核。两档现有历史初态、原回放及覆盖结论不变，未调用模型或引擎。证据位于 `.cache/qa/army30-archive-crosschecks-20261206/`。

## 2026-12-06 万家岭番号的跨时段编制对读

万家岭 `2.3.12` 增列两份只读对读材料。四川省志印刷第237页在1938年3月的第二十九集团军编成段下，将第161师列于第67军。该段不证明第161师一部在1938年10月7日有无临时配属，不能用于补字，也不能把第160师和第161师合为一项。 [四川省志刊本](https://www.scsqw.cn/upload/main/contentmanage/article/file/201702232013105697.pdf#page=135)

龚建国论文印刷第42页图二的图题明确为1941年12月中旬。实看公开刊本图线，第78军下接新编第13、16师，新编第15师另列，第72军下接第34师。图注说明为后出战史基础上的绘图，与1938年武汉会战表属于不同时间及口径，不证明中间任何改隶令的生效日期。两条从第66军、第161师、第72军及第78军的复核意见直达。 [第三次长沙会战指挥系统图二](https://www.mnd.gov.tw/en/File/16376#page=10)

246 项相关回归通过。万家岭新旧版共108帧回放及等量预览、4次磁盘恢复和2次错版拒收通过。两版各以1440与390像素访问，在4组浏览器测试中逐项检查4条复核意见、原位返回及无写入。首两次浏览器脚本分别误把已打开标签再次切换，以及把列表摘要和正文当作唯一同名元素，已收窄选择器后复跑。421 个封存、298 份去重来源包及 421 个目标版本登记通过。全目录另外44档及全部43个窗口版本的绑定审计逐项相同，原编制、阶段、统计、回放内容与相对顺序不变。证据位于 `.cache/qa/wjl-affiliation-witnesses-20261206/`。

## 2026-12-06 编制出处待核清单导出

`tools/qa/historical_completion_queue.py --output <目录>/completion.json` 为编制复核明细增加 `source_review_state`，直接使用历史编制界面与原生只读接口所用的分类。既有的 `review_status` 和 `coverage_status` 原样保留。即使范围复核意见齐全，直属名单、余部和其他缺载也不会被改为完整。

每档汇总将已有范围意见、出处仍待核、未登记意见分别计数。导出 `parent-coverage-review.csv` 包含完整覆盖复核队列，`parent-source-followup.csv` 只含出处待核或无复核意见的记录。两份表使用相同字段，保留档案版本、定义及来源包摘要、关注范围和出处；适用于指定版本的史料追查，不用于更改历史初态或推演范围。

257 项相关回归通过。全库最新封存版的 203 条编制复核明细逐项对应只读接口；永坪旧新版的覆盖同为部分，复核状态分别为未登记与已有范围意见。独立导出复核确认汇总、全表和待核表逐项一致，17 条待核分布在 11 档。证据位于 `.cache/qa/parent-source-followup-20261206/`。

## 2026-12-06 冀中坂本支队的计划与职员表对读

冀中 `AJ15-jizhong/1.1.4` 将三条只读材料挂到第26师团的编制复核。实看《华北治安战》（下）中译影印本印刷第148页，计划列第二十六师团，检索转写的第二十八不采。第154页第一期白泷部队段另存对读，不凭中译括注认定临时配属的方向、起讫或正式改隶。 [计划影印页](https://www.marxists.org/chinese/pdf/history_of_international/china/112535.pdf#page=156) · [第一期影印页](https://www.marxists.org/chinese/pdf/history_of_international/china/112535.pdf#page=162)

日本亚洲历史资料中心 `C13032136100` 的馆藏题录与内容栏支持支队身份、支队长及第三期职员表所述日期。上级簿册 `C13032134100` 的题名标 5 月 1 日至 6 月 10 日，附表表首为 5 月 16 日至 6 月 10 日。未核到原影像或生效命令，不能用这两个日期范围推定配属期限，保留出处待核及下级覆盖未知。 [馆藏职员表题录](https://www.jacar.archives.go.jp/das/meta-en/C13032136100) · [所属簿册](https://www.jacar.archives.go.jp/das/meta/C13032134100)

247 项相关回归通过。新旧版 31 帧回放、31 次预览、4 次存档恢复和 2 次错版拒收通过。两版各在 1440 和 390 像素宽度核对出处、日期及原位返回，旧版没有新版文书，隔离存档字节未变。首次浏览器脚本的“计划”定位匹配到多个节点，限定日期标题后通过。422 个版本、299 份去重来源包及 422 个目标版本登记通过。45 档过程审计只改变冀中的来源关联，既有单位、阶段、统计及回放条目不变。43 个登记窗口的交界审计与上次字节一致，待核清单仍是 11 档 17 项，仅冀中第26师团一项更新出处。未调用模型或引擎。证据位于 `.cache/qa/jizhong-sakamoto-archive-20261206/`。

## 2026-12-06 平型关兵站与联队记录的不同口径

平型关 `AJ03-pingxingguan/1.1.4` 从华北方面军的编制复核可打开三份只读材料。姜克实所刊新庄报告考证将第六兵站汽车本部和两个具名中队分列，并区分兵站组织与临时协助关系。报告所述9月25日与作者推定的成文时间分开，未核到完整原件或配属原令。 [报告考证刊本](https://ousar.lib.okayama-u.ac.jp/files/public/5/55573/20171219154103796641/jfl_068_019_031.pdf#page=4)

日本亚洲历史资料中心 `C11111445200` 的题录转写在兵站监直辖部队一项列第二和第八十七汽车中队。表头为1937年10月10日，不能倒填9月25日的行政或到场清册。另一篇研究区分第21联队的报刊代称、10月17日的刊期和报道所述9月25日，保留10月20日追加报道未载日期的边界。不把联队与兵站汽车队归入同一个统计或编制名册。 [在津部队附图题录](https://www.jacar.archives.go.jp/das/meta/C11111445200) · [报刊称谓与日期考证](https://ousar.lib.okayama-u.ac.jp/files/public/5/54957/20170519094024186711/scs_016_061_085.pdf#page=12)

248 项相关回归通过。新旧版共25帧回放、25次预览、4次存档恢复、2次错版拒收通过。两版各经1440和390像素浏览器查阅，隔离存档字节不变。全库423个封存及目标版本、300份去重来源包通过核验。45档过程审计只改变平型关来源关联，43个登记窗口的审计与上一轮字节相同。全目录重算203项编制复核覆盖，仍为186项已有范围意见和11档17项出处待核，只更新平型关这一项的待核内容。未调用模型或引擎。证据位于 `.cache/qa/pingxingguan-roster-witnesses-20261206/`。

## 2026-12-06 编制出处专项审计

`historical_completion_queue.py --parent-source-only` 只核各档当前最新版的编制出处。以磁盘和封存登记共同识别最新版，用回放现有校验核对定义摘要、封存包、关联出处和复核记录。最新文件缺失、不可读、未封存，或错用了旧版复核摘要，都不会降级读取旧版或输出成功清单。完整审计入口保持原样，旧版和其他维度不在专项模式范围内。

同一工作区串行运行完整模式和专项模式，两个 CSV 按档案及上级编号比对，203 条全量记录和17条待核记录逐字段相同。一次本机测量中，完整模式 145.90 秒，专项模式 0.25 秒。36 项清单回归通过，其中单独复跑的4个专项用例覆盖误引复核版本、未封存或不可读的最新版、缺失或损坏的来源包，以及默认不调用完整审计或编辑语料。全库出处状态保持186项范围已核、17项待核、0项无意见。证据位于 `.cache/qa/parent-source-only-20261206/`。

## 2026-12-06 万家岭电子刊本缺字与前引书线索

万家岭 `2.3.13` 从第66军及第161师的复核意见可打开两份新增只读材料。核对公开电子本的480 dpi渲染和文字位置，确认印刷第119页所述10月7日条目的第二个师号末位确实留白，不是复制文本时才丢字。印刷第119页第8注与第116页前引连查，书目定位张秉均1978年版第320页。未核到纸本第119页或张书第320页，旧有第160师与第161师保留分列，不用其他来源倒补缺字。 [电子本第119页](https://www.krzzjn.com/uploadfile/2018/0604/20180604092232868.pdf#page=9) · [前引书目](https://www.krzzjn.com/uploadfile/2018/0604/20180604092232868.pdf#page=6) · [1978年版书目](https://books.google.com/books?id=lwQbzQEACAAJ)

249 项相关回归通过。两版共112帧回放、112次预览、4次存档恢复和2次错版拒收通过。四组宽窄屏检查覆盖两条复核意见、两个附录的日期显示、原位返回和零写入。424个封存及目标版本、301份来源包通过校验。45档过程审计仅万家岭来源关联发生变化，43个登记窗口的审计与上一轮字节相同。11档17项待核不变，本轮仅第66军和第161师的复核正文增加校读和查档线索。未调用模型或引擎。证据位于 `.cache/qa/wjl-guo-glyph-20261206/`。

## 2026-12-06 目标出处门禁核对初态文件与来源封存

`tools/pin_historical_objectives.py --check` 改按磁盘的实际版本文件核验，同一版初态摘要、目标出处及回放来源包必须可读并相合。不再用会隐藏不可读版本的界面选择清单充当完整版本目录。复现并拒收了未登记的坏初态、缺失的封存登记、误指另版的封存摘要及目标登记多余字段。离线验收使用与回放相同的来源包校验，不改变档案回放独立于目标出处登记的读取行为，也不改变草稿登记流程。

第二次长沙 `1.1.0` 的隔离错挂目标来源被门禁拒收，版本对照只把绑定版的目标资料标为待核，首条封存回放预览与原样一致。`1.0.0` 仍保留明示勘误。266 项相关回归通过。实库两条只读门禁通过45档、424个版本、301份去重来源包，以及522条有引文的阶段登记和1条明示缺载。初态索引、两份目标资料登记和封存索引在核验前后的摘要相同。证据位于 `.cache/qa/objective-source-seal-check-20261206/registry-check.json`。

## 2026-12-06 武汉富金山与北线后续的史料关联

武汉 `1.6.18` 将富金山结尾与北线17至18日的原帧建立双向史料关联，两端均可打开宋希濂自述第150页。自述记9月11日撤出，分述第36师一部分留用、其余另行整补。原帧仍分别显示11日夜至12日、17至18日，不把回忆录日期改写为统一交接日，也不从同一方向推定全师接续。阶段关联仅针对上述两帧，不连接潢川或江南阶段。 [宋希濂自述印刷第150页](https://www.krzzjn.com/uploadfile/2019/0326/20190326124402597.pdf#page=35) · [武汉市政协研究刊本](https://www.whzx.gov.cn/zxzl/wsl/whwszl/202508/P020250801384624511936.pdf#page=33)

阶段关联的只读校验可识别同月简写闭合区间，日期补充文字不同时仍按不可比较处理，倒序或重叠的日期不得建立先后箭头。260项相关回归通过，新旧版共131帧回放、131次预览、4次恢复及2次错版拒收通过。四组新旧版宽窄屏浏览器查阅通过，新版可从较早事件打开后续事件、查看反向链接及自述，再返回保存位置，存档字节未变。425个封存及目标版本、302份去重来源包通过校验。45档过程审计只有武汉来源关联改变。90组目录相邻对、43个已登记窗口及68个窗口交界的结论不变。本轮未运行模型或仿真引擎。证据位于 `.cache/qa/wuhan-fujin-chronology-20261206/`。

## 2026-12-06 阶段史料先后清单与窗口原绑对照

全目录导出 13 条有出处的原帧先后引用。8 条对应既有 6 组相邻阶段，另有 2 条跨非相邻阶段、3 条涉及附录。逐项核验封存摘要、原帧编号、日期和出处，双向导航不重复计数。原有 90 组相邻条目的记录逐项一致。

`--latest-comparison` 单独核对同一窗口阶段对在最新封存档案中的出处，不给窗口换版。43 个窗口版本的原报告字节一致。独立按最新封存原帧与引用核验 68 处窗口级交界，去重后是万家岭 4 处跨日交界。四对皆保留两侧原帧，仍无同对的直接前后引用或双方原帧共同登记的文书。未据此改写原绑定、状态继承或发布结论。

118 项回放、史料和边界审计回归通过。证据分别位于 `.cache/qa/catalog-chronology-export-20261206/` 和 `.cache/qa/window-latest-comparison-20261206/`。未调用模型或仿真引擎。

## 2026-12-06 万家岭后方电讯与刊日对读

万家岭 `2.3.14` 增列国家图书馆公开报纸影像的两则中央社电。南昌条所述活动是 10 日晚，长沙条是 11 日晚。两电均署 11 日，刊载均为 12 日。纸本版次、PDF 页码及原新闻范围可独立核对。报刊条目只证可查阅的当时记述，不确定前线日期或交接。 [第 2 版](https://upload.wikimedia.org/wikipedia/commons/9/98/NLC1080-00N000846-5229_%E6%96%B0%E8%8F%AF%E6%97%A5%E5%A0%B1_1938%E5%B9%B410%E6%9C%8812%E6%97%A5.pdf#page=2) · [第 3 版](https://upload.wikimedia.org/wikipedia/commons/9/98/NLC1080-00N000846-5229_%E6%96%B0%E8%8F%AF%E6%97%A5%E5%A0%B1_1938%E5%B9%B410%E6%9C%8812%E6%97%A5.pdf#page=3)

初测发现新版未登记原阶段日期的复核意见。核对原阶段、事件、编制和所引文书无变更后，只为新摘要补登 1 条原日期复核和 15 条原编制出处复核，旧版记录保持。118 项相关回归复跑通过，新增同刊不同活动日专项另通过。旧版固定回放和预览不出现新文书，新的只读文书查询逐项匹配活动日期和地点。

两个版本分别通过 57、59 帧回放及等量只读预览，4 次恢复和 2 次错版拒收。426 个初态及目标版本、303 份去重来源包通过校验。43 个窗口版本的冻结绑定报告字节相同，万家岭四处交界仍无直接先后引用。未调用模型或仿真引擎。证据见 `.cache/qa/wanjialing-press-20261206/`。

## 2026-12-06 封存版本复核意见连续性

新增 `tools/qa/history_review_continuity.py --check-latest`，检查旧版已有、依然适用的阶段日期意见及直属名单出处意见有没有在最新版漏登。按固定阶段与事件编号或上级单位编号定位，比较日期、原文和引用范围，不用回放条号、总档案摘要或相邻版本号判断是否相同。能区分依据缺载、证据改变和旧意见漏登。没有既有意见的条目不在核验范围内。

在隔离夹具中从万家岭 `2.3.14` 去掉登记，原档案仍能通过封存读取，新门禁明确报告 1 条日期和 15 条编制出处意见漏登。另测原文、日期或引用改变，以及原帧消失，不沿用旧意见。在实库核验 6 档的 23 次日期复核跨版比较，以及 36 档的 1,225 次编制出处复核跨版比较，无适用意见漏登。重复导出字节相同。证据见 `.cache/qa/history-review-continuity-20261206/`。

141 项版本、回放、史料及阶段审计相关回归通过。426 个封存版本及目标出处版本只读检查通过。未启动模型或仿真引擎。

## 2026-12-06 铁原受命日期对读

第五次战役 `KW05-fifth/2.3.7` 将 27 日接令、28 日 17 时发电和两日分列的后出回顾挂到原 28 日条目。三份文书的刊载日与所述日期分别登记。周治龙《解放军报》纸本版面和网络转载为同文，原电关系待核。未增列执行事件、编制、单位事实或交接。 [史料和口径说明](docs/铁原受命日期文献对读-2026-12-06.md)

新旧版 47 帧回放与 47 次预览均通过，含 4 次磁盘恢复和 2 次错版摘要拒收。当前前端隔离构建在 1440 和 390 像素验证两版共四组。新版可查 27 日范围不重合、28 日落在本帧日期内，并在文书预览中打开纸本版面定位。旧版无新版文书，两个试验存档字节一致，两版均无页面异常或接口写请求。141 项相关回归通过。

427 个版本及目标出处、304 份去重来源包校验通过，既有封存登记逐项一致。43 个窗口绑定审计字节相同。本轮未执行模型或仿真引擎。证据位于 `.cache/qa/iron-orders-20261206/`。

## 2026-12-06 关联文书日期的只读展示

原界面把条目日期放在按钮中，所述事项日期只有展开后可见。铁原 390 像素基线用例复现三个条目均无独立日期标签。新版把两种日期并排标明，区分计划、记载、明确未载日期和未登记事项日期。展开仍按原证据比较日期范围，不据同日合并事项。前后阶段引用继续标原事件日期，不当作文书刊载日。

铁原新旧封存版各在 390 和 1440 像素通过隔离浏览器验收，覆盖详情未展开、键盘导航、缺载提示及返回已保存位置。面板没有横向溢出、页面异常或写请求，两个试验存档字节未变。前端类型检查和生产构建通过，12 项 UI 合同检查及 125 项史料、版本和审计回归通过。证据见 `.cache/qa/replay-related-dates-20261206/`。未替换本机安装版或部署环境。

## 2026-12-06 最新档案回放与原生文书全量复验

`tools/qa/history_source_replay_audit.py --verify-documents` 逐档分页查询原生只读文书接口，将每条已登记文书与其固定回放预览逐项对照。核对档案版本、帧地址、原文、精度、出处、所述日期、地点及文书关联。翻页前后检查已保存内容未变。126 项相关回归通过，新增反例验证错误的日期、页段和关联会被检出。

45 档最新版全部通过，合计 730 帧回放、730 次只读预览、90 次存档恢复、45 次旧版摘要拒收。原生文书查询 60 页、311 份文书全部对照通过，另有 37 个事件的关联文书日期对照通过。独立目录报告逐档确认版本、来源摘要、回放数、文书编号和日期对照。串行验收总计约 307 秒，未调用模型、仿真引擎、编辑语料或当前锚点目录。

铁原 `2.3.7` 另从独立进程的第 9 帧恢复，禁用当前封存索引、编辑语料和锚点目录后，恢复的日期说明和原生检索一致，继续读完剩余 16 帧。证据位于 `.cache/qa/latest-archive-replay-native-20261206/`，含逐档 CSV、执行汇总和独立冷恢复记录。只读验收不证明完整历史过程或历史效能。

## 2026-12-06 目标出处有效性与登记覆盖

新增只读目标覆盖审计。保留出处完整性门禁，再单列明确缺载、完全未登记、既有阶段范围已变，以及阶段记录和已引用来源未变而新版无登记。未把任何旧版目标自动移入新版。

45 档、427 版的已登记引用通过校验。共检查 1,798 个版本内阶段，发现 16 处阶段及引文未变而无登记，15 处属第五次战役较早版本。最新版仅铁原 `2.3.7/iron_blockade` 触发此项，报告指向 `2.3.6` 的既有出处。此项需要编辑复核，不能据目标登记是否存在判断史料回放或推演有效性。 [登记覆盖复核](docs/历史目标登记覆盖复核-2026-12-06.md)

隔离执行第二次长沙会战全部 7 个版本，46 帧回放及等量预览、14 次磁盘恢复和 7 次错版拒收通过。只有 `1.0.0` 目标登记返回明确勘误，仍可独立读完史料，其余六版目标出处与自身版本一致。131 项相关回归通过。未运行模型或仿真引擎，未修改封存资料。证据位于 `.cache/qa/objective-coverage-20261206/`。

## 2026-12-06 同范围目标出处漏登的档案发布检查

覆盖审核可指定一批候选封存版或全目录最新版，遇到阶段与既有引文未变却漏登的情况保留完整报告并返回非零。全目录实际运行只拦出铁原 `KW05-fifth/2.3.7/iron_blockade`，指定第二次长沙 `AJ09-changsha2/1.0.0` 的明确勘误对照通过。同一目录的两份审核报告与原报告字节相同。71 项资料版本、回放及界面合同相关回归通过。证据在 `.cache/qa/archive-coverage-gate-20261206/`，未更改资料或存档，也未调用模型或仿真器。

## 2026-12-06 铁原结局文书对读与缺载登记

铁原 `2.3.8` 新增联合国文件 S/2196 和 S/2246，原 25 条固定回放逐项不变。新文书从原 6 月 11、12 日条目可查，明确区分入城、地区截至日与中国战史回顾所记休整令。新版将目标判定出处明确登记为缺载，没有把新文书转为可执行目标或覆盖 `2.3.7`。 [史料对读页](docs/铁原结局日期与联合国文件对读-2026-12-06.md)

新旧版通过 52 帧回放、52 次预览、4 次磁盘恢复、2 次跨版本摘要拒收和 18 次文书核对。390 和 1440 像素各查阅两版，核对日期与来源跳转并返回原保存位置，无接口写请求和页面异常，试验存档字节不变。53 项相关回归通过。全库 428 版、305 份来源包及最新版同范围漏登检查通过，既有 427 个封存登记与全部 43 个窗口绑定保留。未调用模型或仿真引擎。证据见 `.cache/qa/iron-conclusion-20261206/`。

## 2026-12-06 单位阵位与区域参考分列

档案统计此前把唯一非空的位置字段计作已知阵位，但平型关第 686 团的记录是乔沟阶段的区域参考，而且原装载器没有用它生成单位坐标。历史编制页现明确标为“区域参考，非单位阵位”，切换阶段时提示不适用，位置记录详情展示本版出处。审计和 CSV 同时保留真实阵位数、区域参考数、以及每条位置证据的类型和阶段。

45 档、429 版的结构性审核与资料补全队列均成功输出。最新 674 个单位中，0 条单位阵位、1 条区域参考，全部 674 项阵位仍待核。对实际导出做了 4 项专项断言，另 9 项资料审计及 14 项 UI 合同检查通过。前端类型检查与隔离生产构建通过。390 和 1440 像素核对平型关两个版本的来源、阶段切换及位置仍为空，试验存档字节不变。另一次组合回归提前收到终止信号，不计为通过。本次未改档案版本、执行规则或用户存档。证据见 `.cache/qa/position-evidence-20261206/`。

## 2026-12-06 车桥北侧友邻与第七旅团号对读

车桥 `1.4.5` 将 1941 年第七旅详报扫描件、地方文史的 1944 年协作范围及周年回顾所记未具名两团分开。第三师资料卡可直达前两份文书，并从文书继续对读。名单状态仍为待核，未改编制、到场关系、原 9 条史料记录或既有目标出处。 [史料范围与复核](docs/车桥北侧友邻与第七旅团号复核-2026-12-06.md)

新旧版通过 21 帧回放及同数只读预览、4 次磁盘恢复、2 次错版拒收和 7 次文书核对。390 和 1440 像素对比两版，检查了待核筛选、两份同版文书跳转和返回保存位置，无页面异常或接口写请求，试验存档字节不变。48 项专项回归通过。429 个封存版本及目标出处有效，43 个窗口绑定报告与上一轮字节相同。全目录仍有 17 项编制出处待核，未执行 DSH 或 AFSIM。证据见 `.cache/qa/cheqiao-roster-sources-20261206/`。

## 2026-12-06 百团大战阳泉驻军与年末职员表对读

百团大战 `1.1.6` 加入第 15 大队《大队历史》、1940 年年末职员表和《爱媛县史》三个只读条目。编制复核分开登记大队本部驻地、第三中队的阳泉附近记事、年末职员表与狮脑山现场到场，未扩展后者的名单。 [史料与扫描页定位](docs/百团大战阳泉驻军与狮脑山到场口径复核-2026-12-06.md)

新旧版 39 帧回放、同数预览、4 次磁盘恢复、2 次错版拒收和 23 项文书逐条核对通过。390 和 1440 像素下可从新版编制的「出处待核」打开三份文书，旧版不混入新内容，试验存档保持字节一致。48 项相关回归通过，430 个封存版与目标登记校验通过。429 个旧登记及 43 个窗口绑定不变，17 项编制出处继续待核。未运行模型或引擎。证据见 `.cache/qa/hundred-15-roster-20261206/`。

## 2026-12-06 砥平里两项编制的审讯报告对读

第四次战役 `1.2.6` 增加韩国国史编纂委员会数据库的三份英文转录，分别登记第115师编制口述、第376团所述2月12日和人员被俘记录、第377团所述2月16日。编制记述、被俘或投降日期、野战报告和汇编报告署日分别保留，不把任一口述或不同日期的记载倒填为2月14日晚的到场清册。第39、42军保留出处待核，原14条回放文字、动作绑定、名册、阶段和目标口径未改。 [逐份资料及定位](docs/砥平里编制与审讯报告口径复核-2026-12-06.md)

49 项定向回归通过。新旧版共 31 帧回放、31 次只读预览、4 次磁盘恢复、2 次错版拒收和 17 份文书的原生检索对照。隔离 Chromium 在 390 和 1440 像素下对照两个版本，从新版的两张单位卡打开三份文书并返回保存位置；记录无页面异常、无 API 写请求，测试存档摘要未变。431 个版本的封存和目标出处校验通过。原 430 个登记、既有复核和全部 43 个窗口版本保持不变。跨版阶段日期意见 23 项、编制意见 1,243 项均保留。待核编制仍为 17 项。未调用真实模型或仿真引擎。证据见 `.cache/qa/chipyong-roster-20261206/`。

## 2026-12-06 直属名单复核的文书链接防漏

旧门禁只检查有无复核意见。隔离反例保留第四次战役 `1.2.6` 的封存和第2步兵师原意见，仅移除它的一条同版文书链接，旧检查仍返回成功。新门禁按上级、文书编号和出处逐条跟踪，报告丢失链接的上一版、当前版和原出处定位。连续两版未挂回时，仍以最后有链接的版次作比较。文书内容、对应来源或编制范围改变另列，不自动复用旧证据。

38 项定向回归通过。全库 431 个封存版本校验通过。已登记的 107 次文书链接跨版对照、23 次阶段日期意见对照和 1,243 次编制意见对照均保留，没有适用的链接漏登。两次全库报告逐字节相同。此门禁只核查既有出处是否可追踪，不验证新编制或到场情况。证据见 `.cache/qa/parent-document-link-continuity-20261206/`。

## 2026-12-06 芷江洽降与台北受降文书

受降总览 `1.6.10` 增加四份文书。两份备忘录的单件署日据影像分别登记为8月21日及9月3日，不套用整组题录的日期范围。台北市公会堂照片题录记10月25日典礼，陈仪电稿按馆方说明登记10月26日，旁列所述的典礼日和重庆时间。新版新增一个只读附录和六组双向对读，只有档案导航，没有增加可执行阶段或目标。 [影像和题录定位](docs/芷江洽降与台北受降文书对读-2026-12-06.md)

34 项相关回归通过。新旧版共 52 帧、52 次只读预览、4 次磁盘恢复、2 次错版拒收，原生只读接口对照文书 48 次。隔离 Chromium 在 390 和 1440 像素下核对新版的通知、典礼、呈报跳转及返回保存位置，旧版不出现新附录，零页面异常及 API 写请求，测试存档字节不变。全库 432 个封存版本通过目标出处校验，原 431 个登记及 43 个窗口版本不变。全目录非附录阶段仍为 135 个，史料附录增至 51 个。没有调用模型或仿真引擎。证据见 `.cache/qa/reception-chiho-20261206/`。

## 2026-12-06 史料查找区分文书条目日期和所述日期

输入有效的 `YYYY-MM-DD` 后可按两种日期口径筛选。条目日期只按固定文书已登记的单日匹配，不用标题、简介、阶段或引用中的日期替代。所述日期使用本版已登记的闭区间，在结果中区分计划和资料记述。默认选项保留原关键词搜索，新档案或切回非日期查询时复位，旧版不借用新文书。

14 项界面合同、27 项回放与受降史料回归、TypeScript 和隔离生产构建通过。Chromium 在 390 和 1440 像素对照受降新旧版。10月25日的条目日期只定位典礼照片，所述日期只定位次日呈报；10月26日仅按条目日期定位呈报。另验证同日不同文书、全角输入、无效日期、预览返回焦点、页面无异常与零 API 写入。隔离存档字节不变，未替换本机安装版。证据见 `.cache/qa/history-date-roles-20261206/`。

## 2026-12-06 DSH 只读文书按日期口径检索

`retrieve_history(kind="documents")` 在历史回溯分析中接受 `date_role=entry` 或 `date_role=reported`。显式口径须配合法 `YYYY-MM-DD`，仅匹配固定文书中登记到日的条目日期或所述日期范围。所述日期结果另返回命中的计划或资料记述类型。分页令牌绑定日期口径、档案、阶段和关键词，切换任一条件重新读第一页。省略日期口径时，既有关键词匹配和分页签名不变；其他工具类别或非历史回溯不得借该参数回落到普通查询。

153 项相关回归通过。使用项目原生工具分发在 45 档最新版选取每种有证据的日期各一例，共 42 次条目日期查询、29 次所述日期查询、72 页及 87 条命中，均与各版冻结数据一致且未写入会话。受降两版另通过 52 条回放、52 次预览和 4 次存档恢复。插件注册用隔离宿主夹具检查参数枚举，未调用真实 DSH 模型或任何仿真引擎。证据见 `.cache/qa/native-archive-date-roles-20261206/`。

## 2026-12-06 高阳垈西山接防与编制出处

《秋季战术反击作战》`1.2.6` 新增两部美方军史和一份失踪人员个案的同版查阅入口。个案所记B连行政建制为第1营，军史所记的第2营是接防后的临时指挥上级。美方材料提到的中方第2、第3营不能补出第8连的营级隶属。两条名单待核标记保留。三份文书所述的1952年日期与著作或网页成文日期分列。 [史料出处与范围](docs/高阳垈西山接防与编制口径复核-2026-12-06.md)

37 项定向回归通过，新旧版共 13 帧回放、13 次预览、4 次磁盘恢复、2 次错版拒收及 5 份文书的原生检索对照。按所述日期可查到新版三份文书，按条目日期不会误查入。隔离 Chromium 在 390 和 1440 像素核对两版编制卡跳转及返回保存位置，零页面异常、零 API 写请求，试验存档字节不变。433 个封存版及目标登记通过校验。原 432 个封存版、已有目标及 43 个窗口版本不变，17 项待核仍保留。未调用真实模型或引擎。证据见 `.cache/qa/koyangdae-roster-20261206/`。

## 2026-12-06 新建回溯区分最新登记与最新可读档案

固定档案目录另返回 `latest_registered_version`，即封存索引中按版本号排序的最新登记，不受该文件能否读取影响。新建回溯仍默认选择最后一个可读版本，但不会把回退版本标为“最新收录”。界面显示不可读的最新版本号，没有可读版本时不允许开始。重新读取会保留仍可读的手动选择；旧后端只提供不可读数量时，有不可读项便按“最新可读”标示。存档固定来源、兼容默认和计算窗口不变。

60 项相关回归通过，包含封存损坏、未封存版、混合资料排序及所有版本均不可读的 API 反例。45 档的 433 个当前封存版本逐项可读。TypeScript 和隔离生产构建通过。旧构建复现误标，新构建在 Chromium 的 1440 和 390 像素宽度下复验正常新建、明确选择兼容旧版及刷新恢复、1.11.0 故障时正确回退 1.10.0、重新读取保留手选 1.9.0、无可读版本禁止开始、恢复后选择最新和兼容旧后端。没有调用真实模型或仿真引擎。证据见 `.cache/qa/archive-latest-unavailable-20261206/`。

## 2026-12-06 万家岭三处跨日原帧对读

万家岭 `2.3.15` 对读郭代习刊本第119、120页，给 6 日至 7 日、7 日至 8 日、9 日至 10 日各补一条明确的双向史料链接。8 日至 9 日没有登记直接引用。记载日期、文献范围和实际交接分开，两个万家岭窗口继续使用原封存版 `2.3.3`。 [逐处文献定位](docs/history_evidence/wanjialing_october/四处跨日交界史料对读-2026-12-06.md)

35 项定向回归通过，原生只读事件检索与页面返回同一组链接。新旧版各 59 帧，加总 118 次只读回放、118 次预览、4 次存档恢复、2 次错版拒收和 44 次文书检索逐项对照。隔离 Chromium 在 390 和 1440 像素核对两版三组链接及返回保存位置，没有页面异常、API 写入或试验存档变更。434 个档案版本和目标登记校验通过，310 份原有去重来源包未增加，原 433 个封存版本和 43 个窗口的绑定不变。最新回溯比对中，68 处记录里有 51 处对应这三组对读，17 处仍无直接对读。文献先后不计为状态接续，未调用真实模型或仿真引擎。证据见 `.cache/qa/wjl-source-sequence-20261206/`。

## 2026-12-06 窗口对照单列新版交界史料

窗口配置可展开「查看新版交界史料」，仅对照原窗口登记的阶段对。万家岭绑定版 `2.3.3` 仍显示四组只有登记顺序的交界。新版 `2.3.15` 另列三组直接对读及 10 月 8 日至 9 日的缺口，标明两侧条号与出处，不改变绑定或认定状态接续。新版响应错配时只拒收新版部分，可继续读原绑定版并单独重试。旧后端缺少新版字段和单阶段窗口仍保持原入口。

78 项相关回归、前端类型检查及隔离生产构建通过。43 个窗口版本的原绑定审计与新版对照报告均和基准逐字节一致。隔离 Chromium 验证 1440、390 像素的万家岭窗口，含键盘展开、最后一条出处可点击、错版重试、无新版字段，以及会宁单阶段入口，共 4 组。无页面异常、横向溢出、写请求、模型或仿真调用。证据见 `.cache/qa/window-latest-source-ui-20261206/`。

## 2026-12-06 回溯页独立的目标出处对照

无窗口的档案比较接口增加逐阶段登记状态和已登记的勘误说明，不返回目标正文。现有窗口返回保持不变。铁原可并列看到 `2.3.6` 已登记、`2.3.7` 未登记。第二次长沙可并列看到 `1.0.0` 明示缺载和新版登记。另区分阶段未列与目标登记损坏。

回溯页收起详情时不查询，打开时仅以当前固定档案版本发出 GET。当前源码在隔离构建中通过 390、1440 像素四组浏览器验收，涵盖键盘操作、查询失败重试和旧后端未返回字段。两个试验存档字节一致，零页面异常、零写请求和零模型、仿真器调用。现有窗口接口回归、前端类型检查、生产构建和 13 项史料回溯 UI 合同检查通过。证据见 `.cache/qa/replay-objective-coverage-20261206/`。

## 2026-12-06 阶段续接保留已终止任务的原结论

隔离用例复现三项问题。部分成员退出时已完成任务变为阻塞，整个分组退出时已失败任务变为取消，原窗口过期时原取消原因被替换。修复后，源阶段已终止的任务仅作交接档案，原状态、原因和时间范围不变，不重新加入命令队列。仍在新阶段的成员可按新身份查阅，退出成员保留在原交接事件中。

三组用例检查原结论、历史事件和读档后的状态逐项一致，原存档和模拟时间不变。82 项阶段、分组、任务与存档相关回归通过。未对以前已保存的分支批量更改或补判。新用例屏蔽原生装载，未执行仿真或动作。证据见 `.cache/qa/terminal-phase-history-20261206/`。

## 2026-12-06 读档后查阅任务交接记录

阶段续接虽然已经保存源阶段的结论和原事件，但“持续任务”面板此前只显示当前任务摘要，旧事件没有查阅入口。现可按任务只读展开交接记录，清楚区分来源阶段回合、接收阶段回合与原状态。新查询按同一观察版本分页，拒绝过期页签。原当期事件查询和 DSH 工具接口不变。没有旧记录的存档不显示该入口，不补造历史事件。

82 项阶段、分组、任务与存档回归通过。隔离的真实 HTTP 用例覆盖三种终态读档、当前事件仍为空、历史分页及过期版本拒收。前端类型检查及隔离生产构建通过。使用隔离应用和实际 API 在 390、1440 像素验证三种历史终态、键盘打开及回合展示，查阅前后试验存档字节不变。没有调用模型或仿真引擎。证据见 `.cache/qa/task-handoff-ui-20261206/`。

## 2026-12-06 阶段交接报告与旧检查点复核

已终止的持续任务若仍有一条待命命令留在源阶段，旧报告会先登记“续接”，随后又登记“终止”，但子局实际不包含该命令。现在只在命令真正进入子队列时登记续接或阻塞，跳过的命令只记最终结果。隔离 API 复现后确认预览、提交和冷恢复一致，原终态与原文件保持。人员、分类装备、单位库存、补给节点、仓库和时钟逐项对账通过。阶段、任务、编组和存档共 92 项相关回归通过。未执行仿真，未批量改写旧报告。

另用万家岭 11 月 13 日隔离试验的原冻结读取器，对一对源局与续接初始检查点重新只读对账，23 个计算身份的人员、装备、单位库存及全场仓库一致，来源摘要与时钟相接。该对存档没有持续任务，不能为任务组合或历史实际交接提供证据。当前源码直接读取这两个旧 gzip 检查点均失败：旧 V3 使用 `session_gzip`，与当前同名纯史料 V3 的 `session_zlib` 不同，旧 V4 在当前读取路径未识别。原冻结读取器仍可读，两份样本字节不变。此项列入旧对局保全与升级兼容验收，未对现有用户存档作任何迁移。证据见 `.cache/qa/phase-handoff-report-20261206/`。

## 2026-12-06 早期 gzip 检查点离线核验

`python -m tools.qa.legacy_checkpoint_audit 已有存档.json` 只读核验早期 gzip V3/V4，区分封装能否无损展开和当前版本能否验证会话。检查声明大小、压缩流结束、摘要及轨迹封装与原帧身份，不用旧索引代替原帧。当前结构校验通过时，可用 `--out 新副本.json` 写便携 V1/V2 副本。目标文件已存在或校验不通过时不覆盖、不生成导出。不改变应用启动加载逻辑。

万家岭两份早期 QA 原文件经新工具解包，与各自原冻结读取器展开所得的完整 JSON 摘要一致。V4 的两条原始轨迹均完整。两份输入在当前业务校验仍不兼容，分别停在旧阶段续接 `historical-phase-continuity-4` 中的 `campaign_goal_policy`，以及初态 `1.18.0` 中的 `scope_overlaps`。试传 `--out` 均没有生成文件，未删字段或重算摘要以绕过校验。合成兼容样本可写便携副本并由当前编解码器逐项读回。40 项存档、封装和保护范围回归通过。证据见 `.cache/qa/legacy-checkpoint-conversion-20261206/`。

## 2026-12-06 旧对局只读回看

`python -m tools.qa.legacy_checkpoint_audit 已有存档.json --review 新的回看页.md` 从已通过封装核验的原轨迹生成只读 Markdown。回合按原次序排列，纪元、回合、前后态时点与登记档案分列，账目只列字段覆盖和对象计数。没有原轨迹的检查点明确标注，不从会话回合号推造记录。旧推演输出不作为原始史料，回看页不可导入或续跑；`--review` 与便携 `--out` 互斥。

万家岭 V4 源局显示两条原回合，分别为 6 小时。两个后态均有 23 条单位记录，三类账目字段各登记 23 条。V3 续接检查点只显示保存时点和来源回合，未补造本分支轨迹。两样本仍不能通过当前业务结构校验，源文件逐字节未改。另复验缺载字段、轨迹原顺序、坏摘要拒收以及目标不覆盖。没有调用模型、仿真器或启动应用服务。证据见 `.cache/qa/legacy-checkpoint-review-20261206/`。

## 2026-12-06 旧存档的交接账目独立复核

`python -m tools.qa.legacy_checkpoint_audit parent.json --handoff-to child.json` 只读取并比较旧 gzip V3/V4 的已结算父局和未推进子局。核对父局摘要和子局冻结前态、阶段编号、时钟以及双方独立登记的单位范围。按身份比较人员、装备、单位库存和退出记录，按节点核对补给和仓库。子局新出现的身份单独列出，不认作已继承。明确区分记录一致、账目差异和不可比较。无原始账目的对象不以零填补。

当前源码独立重验万家岭旧样本，23 个身份的三类账目、两处补给节点和仓库记录一致，反向传入两档被拒收，原文件摘要不变。两档实际登记的是**同一史料阶段**，结果只证明旧样本这一处交接，不能证明四处历史跨日交接、任务群连续或当前版可导入续跑。新增 5 项专项覆盖错误父局、跳时、阶段错配、同号异身份、字段缺载、账目变化和新进／退出范围。没有调用模型或仿真器，也未启动应用。证据在 `.cache/qa/archived-handoff-audit-20261206/`。

首轮 98 项阶段、存档和编组相关回归通过；补齐同阶段标记后，5 项专项及原样本再次通过，不累加两批用例数量。

## 2026-12-06 不同阶段编号的交接与冷恢复

新增隔离 HTTP 回归。在仅内存和测试目录使用的档案副本中登记两个不同的阶段编号，源检查点预置一条尚未完成、已记一次执行的等待任务。使用正常预览和保存接口，移除子局的内存对象后从磁盘重新读取。独立对账确认三个身份的人员、装备和库存一致，补给节点和仓库一致。任务组成员重新绑定到子局身份，原执行次数与原事件保留，任务期限换算并继续登记为未完成，子局没有新增事件或推进。源文件字节不变。原生装载被替换为测试空操作，模型禁止调用，本用例不验证真实执行或史实接替。

另只读复核 11 月 12 日旧万家岭验收，原始子局开局保留 23 个身份和一个任务群，没有持续任务计划，且两局登记同一史料阶段。另一份子局仍为第零回合，但已经合并成 21 个单位，不能替代原始交接检查点。工具正确拒绝用它核对原来的 23 个身份。旧证据未改。本轮证据在 `.cache/qa/distinct-archive-handoff-20261206/`。

阶段接口、账目核对、编组接续与旧存档合计 57 项相关回归通过，包含新增用例。

## 2026-12-06 全目录会战范围与直属分支审计

结构审计新增逐档对照，分别列出局部参数模板、累计名单候选、已登记窗口及其版本数。对累计候选中未选入的上级，逐一标明直接选中的直属条目、仅选中更下级的分支、完全未选中的已登记分支。完整直属声明与选入完整直属名单单独核对，任何一项都不代表开局同日到场或历史效能。窗口按自身绑定版计算相同口径摘要，未改绑定。

45 档、434 版通过结构检查门槛，无意外模板异常。默认版的 57 个局部模板中 49 个为 1–4 个计算身份。新版为 44 档、65 个局部模板，其中 51 个仍为 1–4 个，43 档可生成累计候选，只有 4 档合计登记 7 个窗口、43 个窗口版本。冀中 `1.1.4` 没有可生成的局部模板，开局阶段的拒收原因为其航空资源所对应的阶段参战尚未核定，后续阶段为只读附录。此缺口不计为意外异常，也未补填参数来放行。

最新累计候选涉及 68 条未选入上级记录，均没有完整直属声明。5 条至少一支仅选中更下级，湘江有 1 条同时存在未选中的已登记分支。7 个最新登记窗口以各自绑定版累计核对 26 条上级记录，同样无完整直属声明。万家岭与武汉的累计名单覆盖缺口分别为 13、33 条上级记录；不可将它们视作完整部署。全库仍有 0 个阶段被认证为可执行的完整历史过程。

17 项回归通过，含已声明完整但实际漏选直属分支的反例。45 行 CSV 和 JSON 对照字段逐项一致，492 项资料文件摘要保持。报告在 `.cache/qa/campaign-parent-scope-20261206/`。未修改史料、模板规则、计算窗口、配置或存档，没有调用模型或仿真器。

## 2026-12-06 新配置的直属分支覆盖门槛

此前只要父级档案标记完整，配置就能声明余部已由下级覆盖，即使当前实际选入的名单缺少直属分支。新建历史局部、累计和登记窗口配置现逐支核对。同一直属条目可直接选入，也可用其本版有完整声明、全部被覆盖的更下级替代。缺少逐项名单、漏选分支或下级声明余部未知时，不能宣称整个父级已覆盖。用户仍可明确登记余部未知且不纳入。通过仅证明所选名册范围与本版声明一致，不证明阶段到场或实际兵额。

隔离反例在三类入口复现六次误放行。修复后验证完整的直接选取、多层完整选取、明确排除未知余部均仍被接受。另验证当前支持的旧冻结定义可原样读取，不将旧式标签转换成新的完整覆盖声明。107 项相关回归通过，492 项已登记资料输入摘要与上轮审计一致。未改变历史数据、用户存档、窗口绑定或引擎。证据见 `.cache/qa/covered-remainder-contract-20261206/`。

## 2026-12-06 旧草稿的新阶段续接覆盖校验

旧的已验证草稿原来仅按冻结合同重建，不会执行新配置的直属覆盖检查。隔离反例使用完整摘要的旧草稿，复现了漏选分支仍获预览通过。现在预览和确认共用新分支入口，先校验原草稿摘要，再复核其明确声称完整的分支，不重估任何推演参数。登记窗口继续读取草稿绑定的窗口版本，不替换为新版。没有完整覆盖声明的旧草稿不增加额外证明要求。

隔离 API 验证不实声明在预览和确认均被拒收，不调用原生装载、不产生新分支。原存档、已有冻结分支和原草稿逐字节不变，当前支持的旧分支可冷恢复。将测试草稿改为余部未知且不纳入后，预览通过。104 项相关回归通过，492 项登记资料文件摘要不变。未启动应用服务或引擎。证据见 `.cache/qa/frozen-draft-remainder-20261206/`。

## 2026-12-06 事件地域证据的复核分级

事件对读清单保留原来的文书匹配结果，新增独立的地域证据复核分类。只有事件明确记载全建制或部分部队时，具名地域才进入参战范围候选。文书中的事项日期与具名地域分处同一材料的不同页段，只算同源线索，不算同页段。仅作参考的单位即使地名、日期、出处相同，也不升级为参战或阵位。所有条目仍未验证实际部署。

45 档的 197 条绑定事件中，158 条未关联对读文书，31 条仅有文书上下文，6 条属单位参考，2 条具参战范围记述但仍缺能同源重叠的日期。原宽松的 5 条同源单位、地名和事项日期候选均属参考。CSV 同时保留两个口径，方便逐条修改复核顺序，不改写原文、来源或帧。

102 项相关回归通过。受降档旧测试曾用 `1.6.8` 的条号核对最新版，已分别按两版自己的固定条号严格比对，并保持对旧版九条及十条范围的断言。492 项资料输入摘要未变。不涉及部署、效能或完整历史过程验证。复核清单在 `.cache/qa/history-position-evidence-20261206/`。

## 2026-12-06 逐单位补全清单的文书地域关联

单位补全清单保留原有的文书和事件互查入口，另逐条标明该链接是否具备同一地点名及同侧出处。查不到地点对应时只记为同单位的上下文链接；文字相同但未能核到同一适用出处，也不认作地域匹配。只有匹配的文书引文列为地点依据，复用事件审计的日期与范围分级。所有关联都不验证到场或阵位。

45 档、674 个单位的清单中有 65 条具名地域记录、36 条文书与事件的互查链接。18 条有同地点名及同源依据，另 18 条仅为上下文。前一组中，12 条仅作单位参考，6 条有参战范围记载但事项日期未能同源对上。与逐事件地域审计的 36 条链接逐项一致。百丈关文书的「周边」与事件的「外围」仍各按原文保留。123 项相关回归通过，674 行 CSV 复验与独立统计一致，492 项资料输入摘要不变。证据见 `.cache/qa/unit-document-place-review-20261206/`。

## 2026-12-06 历史问答地域证据与引用回执

历史事件只读检索现在可返回同版地域复核线索，复用清单和审计的同一套比较函数。按单位筛选时只返回该单位的文书记载，参考和上下文不等同到场，同源或同页段也不等同阵位。新增资料仅存在于查询结果，不写入冻结帧。旧版不沿用新版补录文书。

附带文书的引用回执须在当前封存版重新得出完全一致的结果，才给出跳转入口。伪造文书帧号只会保留已核验的事件入口，不会附带错误文书。45 档的 197 条绑定事件逐条经历史只读工具处理器交叉核对，与事件审计分类一致，核验 10 条文书跳转，原状态摘要不变。294 项相关回归通过，492 项资料输入摘要不变。未调用真实 DSH 模型、未启动仿真或写存档。证据见 `.cache/qa/native-history-place-review-20261206/`。

## 2026-12-06 回溯页面查阅地域证据

关联文书卡片可展开「具名地域与出处」，分别显示仅作参考、参战范围有记载但日期待核、以及仅有文书上下文。地点线索、文书条目日期和所述事项日期分开。同版文书编号与条号均匹配才展示明细，并继续使用原有的只读跳转。不新增请求。已保存视图、只读预览和历史问答的同一档案使用相同证据分级，冻结帧不新增字段。

甘孜新旧版、百丈关和万家岭在 1440、390 像素共 8 组 Chromium 验收通过。检查了键盘展开、出处可达、错配文书拒收、跳转、返回原保存位置及焦点，零页面异常或写请求。293 项相关回归、16 项 UI 合同、类型检查及隔离生产构建通过。492 项资料输入和测试存档字节保持，未调用模型或仿真引擎。证据见 `.cache/qa/replay-place-evidence-ui-20261206/`，没有替换安装版。

## 2026-12-06 万家岭专题导言日期原词

万家岭 `2.3.16` 为同一篇专题导言登记两条所述事项日期原词。「9月下旬」对应万家岭地区，「10月初」对应白水街。原文未载具体日界，因此两条均不登记起止日期，不借用下段 10 月 7 日的日期。回溯和原生只读检索保留各自的原词与出处，复核清单将其与完全缺载的日期分列。两条原有事件仍不具备可按日核对的同源证据，不增加到场或阵位结论。 [国家档案局专题导言](https://www.saac.gov.cn/zt/2014-09/05/content_65505_17.htm)

283 项相关回归通过，强化后的专项用例另核对两条原词的分页检索结果。两个档案版本在 1440、390 像素完成 4 组浏览器验收，覆盖原词查找、单日排除、键盘展开、返回保存位置和零浏览器写请求，试验存档字节未变。前端类型检查、隔离生产构建及全库 435 个版本的目标登记核验通过。

新旧版本共用原来的 59 帧封存包，旧版不显示新版增补。逐版核对合计 118 帧回放、118 次只读预览、44 项文书投影及 4 次中途或末帧恢复，两次错版预览均被拒收。43 个窗口版本的原绑定审计结果逐字节一致。未调用模型或仿真器，未改变窗口、部署或历史准入。证据在 `.cache/qa/wanjialing-opening-report-dates-20261206/`。

## 2026-12-06 万家岭俞济时来电的登记日与事项日期

`2.3.17` 新增一条只读文书，分列 10 月 9 日来电纸日期与正文首行的「七日晚」。按文书登记日检索能在 9 日找到，按正文事项日期只在 7 日命中本条已登记事项，不在 8 日或 9 日误命中。8 日的原回放条目只增加一个不同出处对读入口，不添加 8 日至 9 日的阶段先后链接。另可从同日薛岳电查阅。 [国史馆题录](https://tcmb.culture.tw/zh-tw/detail?id=002-090200-00044-079&indexCode=drnh) · [公开首页](https://ahonline.drnh.gov.tw/thumb.php?identifier=002-090200-00044-079)

143 项相关回归通过，436 个初态版本的目标登记核验通过。新版 60 帧回放、60 次只读预览、23 份文书、9 组原生日期对照、中途和末帧恢复及错版预览拒收均通过。435 个旧封存版本的登记与 43 个旧窗口绑定保持。阶段记录、部队、资源及跨日交接准入均未改变。未调用模型或仿真器。证据在 `.cache/qa/wjl-oct8-9-20261206/`。 [史料对读说明](docs/history_evidence/wanjialing_october/四处跨日交界史料对读-2026-12-06.md)

## 2026-12-06 全目录回放回执与当前封存资料核对

`python -m tools.qa.history_reader_receipts results.json` 将完整的仅最新版回放回执与当前封存档案、独立史料审计逐档核对。核对版本和摘要、帧数、恢复、错版拒收、原生文书身份与分日出处。未完成、重复、旧版或藏在界面筛选后的未封存版本不能冒充当前全目录通过。上一份 730 帧的已通过回执对当前目录被正确判定过期，原结果仍保留原版范围。

当前全目录回执通过独立核对，45 档合计 749 帧回放、749 次只读预览、90 次恢复、45 次错版拒收、330 份文书、40 组事件日期对照。10 项相关回归通过。工具也实际拒绝了一份在途回执。全程没有模型、仿真器、编辑语料或当前地图锚点调用，数据与用户存档未改。汇总证据在 `.cache/qa/whole-archive-acceptance-20261206/crosscheck.json`。

并行复核目前 45 档、436 版的 1,868 个版本内阶段。单列最新 186 个阶段时，52 项已登记目标出处，1 项明示缺载，129 项未登记，4 项在范围或出处变化后尚未登记。同范围漏登为 0，只表示登记连续性检查通过。43 个窗口版本的原绑定结果与上一轮逐字节相同，68 个窗口级交界仍缺原绑定版的状态接续证据。目标出处有效、文书可读、完整历史推演准入分别验收。

## 2026-12-06 四处改版阶段的目标出处结论

万家岭 `2.3.18`、武汉 `1.6.19`、会师 `1.5.11` 明示四处旧目标不能沿用的原因。三个版本逐档共用此前的封存来源包，不改原阶段、名册或回放记录。全目录 439 个版本的目标登记核验通过。最新版 186 个阶段含 52 项已登记出处、5 项明示缺载、129 项未登记，其中 51 项是只读附录。旧版的缺口及原目标记录均保留，不将缺载算作目标完成。 [四阶段来源及结论](docs/四处改版阶段的目标出处核定-2026-12-06.md)

四处登记在 390、1440 像素通过 8 组隔离浏览器核对。当前版未登记和最新版明示缺载并列，原因可查阅。原测试存档字节、43 个窗口版本绑定和 436 个旧封存版本保持。窗口对照显示目标登记变化，原窗口阶段和引用未改变。未调用模型及仿真器。证据在 `.cache/qa/changed-objective-dispositions-20261206/`。

最终 179 项相关回归通过。三份更新档案重新完成 150 帧回放、150 次只读预览、64 份文书对照及 6 次恢复。另 42 档沿用上批回执并逐项核对原版、摘要和覆盖范围。两批证据共同覆盖当前 45 档；这不等于重新运行了全部 45 档，更不等于完整历史会战验收。

## 2026-12-06 窗口配置显示缺载原因

窗口配置页展开「查看各阶段的目标资料登记」，可分别看到绑定版和最新可读回溯版的缺载说明。后端只在该版登记已校验且明确缺载时返回原因，不返回目标内容。两版相同时只显示一份说明。旧后端未返回原因时，页面仍只显示状态；非缺载状态即使附带原因也不展示。窗口阶段、执行参数和原绑定均未改动。

158 项相关回归、16 项只读回溯 UI 合同、前端类型检查及隔离构建通过。43 个窗口版本的只读对照中，34 条窗口内阶段记录附有新版缺载说明，原窗口文件摘要不变。7 组隔离浏览器验收覆盖万家岭和会宁宽窄屏、键盘展开、双版本说明、旧后端缺字段及状态与原因不匹配，均无页面异常或写请求。未调用模型或仿真器。证据在 `.cache/qa/window-objective-reasons-20261206/`。

## 2026-12-06 湘江军委纵队称谓与临时编组对读

湘江 `LM01-xiangjiang/1.7.5` 增列 1934 年 11 月 25 日和 12 月 1 日两件同期文电的公开刊本。前件区分军委原有两个纵队与临时编号编组，红三军团与军委第二纵队在同组并列。后件将临时直接指挥与军委两纵队分列。两件来自同一部 1996 年文选，并非两套独立来源，未核文电原件。各自署时作为文书日期说明，不作为实际行动时刻。两件可在军委条目的出处意见中分别打开，10 月的两条对读仍保留。编制未变，军委炮兵营的行政归属和当时完整直属清册仍待核。 [11 月 25 日刊本](https://www.marxists.org/chinese/pdf/ccp/112507.pdf#page=109) · [12 月 1 日刊本](https://www.marxists.org/chinese/pdf/ccp/112507.pdf#page=111)

113 项专项回归通过。湘江两版分别复跑 33 和 31 帧，各完成同数只读预览、中途与末帧恢复、错版拒收及原生文书检索。两条新增文书没有行动绑定，原帧、数字和配置未改。账面 440 版、312 份去重来源包通过封存校验，原 439 项封存及既有目标、复核登记逐项一致，43 个窗口版本的审计结果字节一致。全库 203 条编制意见中 17 条出处仍待核。用新湘江回执替换旧回执，另 44 档沿用并按当前摘要复核后，全目录证据覆盖 751 帧、90 次恢复和 332 份文书。未启动模型或仿真器，不计作会战过程验收。证据位于 `.cache/qa/xiangjiang-cmc-period-orders-20261206/`。

## 2026-12-06 全目录回放回执分批复核

验收逻辑不变、仅增量更新档案时，只需对改版档案生成专项回执。未变档案的回执仍须逐项对照当前的封存版、对照版、双摘要、帧数、恢复、错版拒收和文书范围，不能手工替换后直接计入全目录。若回放、恢复或验收逻辑变更，旧回执不能代替受影响路径的重新运行。单批全目录核对的原命令保持不变。

```bash
python -m tools.qa.history_source_replay_audit \
  --battle 湘江 --guard-previous --verify-documents --verify-document-dates \
  --output .cache/qa/xiangjiang-reader
python -m tools.qa.history_reader_receipts --reuse-unchanged \
  "$BASELINE_RECEIPTS" "$PREVIOUS_DELTA_RECEIPTS" .cache/qa/xiangjiang-reader/results.json
```

每批必须完成自身声明的全部档案，只接受同一批内每档一条的最新版运行回执。全目录结果标记每档取用的批次；已被新版替代的行不计入，同一当前版在多批重复通过也只计一次。当前版回执校验失败不能被同批或其他批的通过结果掩盖。

97 项回执及史料过程回归通过。用三份未经拼接的原始回执复核通过。原全目录批次取用 41 档，下一批取用 3 档，湘江专项取用 1 档，排除 4 条旧版回执。45 档共 751 帧、90 次恢复和 332 份文书，与此前逐项核对的结果一致。移除最后一批后，命令退出并准确报告缺少湘江 `1.7.5`，不产出通过回执。三份原始输入未改，未调用模型或仿真器。证据位于 `.cache/qa/reader-batch-reuse-20261206/`。

## 2026-12-06 万家岭现员表呈报与调查日期分列

万家岭 `AJ07-wanjialing/2.3.19` 新增两份只读文书。第 106 师团卷件 `C04120750500` 的 10 月 31 日呈报与三张原表的 9 月 30 日、10 月 10 日、10 月 20 日调查分别登记为文书日期和所述日期。原表的现员、定员差、配属等栏目不直接转换成伤亡、到场兵力或初态。薛岳回忆中的 10 月 9 日德星一侧记述与 10 月 10 日万家岭收束分开，可从第 66 军的出处意见查阅，但不核定转用日期或直属名单。 [原表及回忆的核查位置](docs/history_evidence/wanjialing_october/四处跨日交界史料对读-2026-12-06.md#回溯版-2319-补录原表与事后回忆)

121 项史料检索及回放回执回归通过。新版 62 帧回放、同数只读预览、25 份文书、中途与末帧恢复及旧版摘要拒收均通过。另 44 档沿用回执按现版复核，合计 45 档、753 帧、90 次恢复和 334 份文书。原 440 个封存登记、既有复核与目标登记逐项一致，43 个窗口版本的边界审计结果字节一致。四处万家岭跨日交界仍缺可证实际交接的资料。全目录已登记 441 版、313 份去重来源包。证据位于 `.cache/qa/wanjialing-xue-memoir-20261206/`。

## 2026-12-06 万家岭文书日期与多条预览键盘验收

万家岭 `2.3.19` 在前端以条目日期检索命中 10 月 31 日呈报，以所述日期检索分别命中 9 月 30 日、10 月 10 日、10 月 20 日调查。所述日期不会误命中 10 月 31 日，旧版 `2.3.18` 不显示新文书。预览可查三个日期的原文标签与出处链接。

修复键盘从查找结果打开预览、再跳到关联文书后，返回保存位置时焦点丢回查找框的问题。连续查阅保留最初的入口，直接选另一条查找结果会更新入口。查找区已经收起时，焦点返回保存位置标题。旧包在真实浏览器复现问题，新包在 1440 和 390 像素宽度对两版完成四组验证。17 项前端合同、定向日期回归、类型检查和隔离生产构建通过。浏览器无页面异常或 API 写请求，服务未调用存档保存，隔离存档字节一致。未调用 DSH 或 AFSIM，未替换安装版。证据及截图在 `.cache/qa/wanjialing-reader-browser-20261206/`。

## 2026-12-06 万家岭日方现员表六项原格数字

`AJ07-wanjialing/2.3.20` 在原第106师团呈报文书下增加六个档案数字。三份调查各记录「合計」栏内「戦員」的将校与下士官兵现员。分列调查日期及原件页码，不混作整师团总人数、现场人数或伤亡。原帧、阶段、初态及窗口绑定不变。 [原格与统计口径](docs/history_evidence/wanjialing_october/四处跨日交界史料对读-2026-12-06.md#回溯版-2320-收录原表六个现员数字)

122 项史料检索与回执回归通过，另核对原生只读工具返回同样的六项数字及出处。隔离 Chromium 在 390 和 1440 像素下分别核对 `2.3.19` 和 `2.3.20` 的「关联统计」和全档切换，四组检查无页面异常、API 写请求或存档变更。新版 62 帧回放、62 次只读预览、中途与末帧恢复、25 份文书和旧版摘要拒收通过。全目录 442 版、314 份来源包校验通过，另 44 档回执按现版复核继续沿用。未调用模型或仿真引擎。证据在 `.cache/qa/wanjialing-xue-memoir-20261206/count-verified/`。

## 2026-12-06 全库档案数字与文书统计口径验收

```bash
python -m tools.qa.history_figure_projection_audit --page-size 4
```

逐档对照封存数字表、原生只读检索和关联文书预览。核对原值、限定词、统计对象、出处定位、分页、文书反链及阶段统计期间，确保源表的缺载不会被变成零、文书数字不会写入当前人员或损失。输出列出各档版本、摘要和合计。未登记出处的原始情形单独计数，不用猜测值补齐。

45 个最新版档案的 206 项数字全部通过。34 项保持缺载，1 项为来源明确的零值。172 项有数记录均有出处定位。83 项关联至 37 份文书，其中 42 项有单列的统计期间。每页 4 项和每页 8 项复核得到一致内容。127 项相关回归通过，包含拒绝错版、数值篡改、文书错链、截断分页和只读会话被改变。未调用语言模型或仿真器。该项证明系统传递了封存数字及适用范围，不代表每项史实已复核原件或可作推演参数。证据见 `.cache/qa/full-catalog-figure-projections-20261206/`。

## 2026-12-06 第五次战役与铁原同期电讯的统计口径

`KW05-fifth/2.3.9` 在文书层增列 5 月 26 日、6 月 22 日《人民日报》第 1 版两份同期电讯转录及七项数字。先区分刊日、发电日和所载统计范围，再区分全线数字、其中美军分项和涟川—铁原三日局部数字。6 月 10 日电讯所载撤离记述和 6 月 11 日美方公报所载入城可对读，不合并成单一结束日或实际交接。 [史料与范围](docs/铁原结局日期与联合国文件对读-2026-12-06.md#第五次战役-239-的同期电讯对读)

128 项相关回归通过。新版 29 帧回放、29 次只读预览、12 份文书、中途及末帧恢复和错版拒收通过。另 44 档复核既有回执后继续沿用，全目录覆盖 755 帧及 336 份文书。45 档数字复核更新至 213 项，链接、数值和出处均通过。原 442 个封存登记和 43 个窗口版本绑定不变，新版目标仍登记为缺载，未增改任何阶段行动、编制或推演参数。未调用语言模型或仿真器。证据在 `.cache/qa/iron-1951-newspaper-20261206/`。

## 2026-12-06 铁原相关美陆军军医统计的独立口径

`KW05-fifth/2.3.10` 在固定回溯中增列 Reister 第 22 表的一份只读文书和四项原表数字。表列 6 月 3 日至 12 日纳入统计的四个美陆军师，保留阵亡、门诊留档、医疗机构收治三类及合计。挂接原有中方同期电讯和联合国行动报告供查阅，不同时间和范围的统计不相减、不合并。没有增加计算战损、阶段数值或目标。 [出处与统计口径](docs/铁原结局日期与联合国文件对读-2026-12-06.md#第五次战役-2310-的美陆军军医统计对读)

129 项相关回归通过。新版 30 帧回放、同数只读预览、13 份文书、中途及末帧恢复和旧版摘要拒收通过。另 44 档复核后沿用既有回执，全目录覆盖 756 帧和 337 份文书。档案数字复核为 217 项，原 443 个封存登记及 43 个窗口版本绑定不变，最新版共 444 个封存版本、316 份去重来源包。没有调用模型或仿真器。证据在 `.cache/qa/iron-us-medical-table-20261206/`。

## 2026-12-06 万家岭 8 日至 9 日的两段编述

万家岭 `2.3.21` 增列同一 1940 年编述本的第 159 师、第 74 军小节。两个小节各自区分 8 日和 9 日所述事项，无 1938 年文书署日。三条既有原帧可对读新文书，但不新增原帧先后关系，不作为下级名单完整、命令落实或实际状态承接证据。 [出处与口径](docs/history_evidence/wanjialing_october/四处跨日交界史料对读-2026-12-06.md#回溯版-2321-补录-8-日至-9-日的两段编述)

117 项回归通过。隔离 API 复验新版 64 帧、64 次只读预览、27 份文书、中途与末帧恢复及错版摘要拒收。另 44 档既有回执按当前封存摘要复核，合计 758 帧、339 份文书、90 次恢复。旧 444 个封存版本和既有复核、目标登记逐项相同，43 个窗口版本的审计结果字节一致。全库现为 445 个版本、317 份去重来源包。未调用语言模型或仿真器。证据在 `.cache/qa/wanjialing-wu-1940-20261206/`。

## 2026-12-06 只读目标出处对照的阶段错误隔离

在隔离 API 测试中给万家岭一个阶段注入错误的来源摘要，复现旧版对照把同一档案所有阶段都标记待核的缺陷。修复后，档案对照与窗口对照只把出错阶段标为待核，其他阶段分别显示已登记、明确缺载或未登记。同版自对照仍保留总待核提示，缺载说明格式损坏不会返回其内容。整版初态摘要错误继续拦截该版所有登记，不借用其他版本。

180 项相关回归通过。对 45 档的首版和最新版完成 90 次只读对照，另核对全部 43 个窗口版本，合计 729 次逐阶段、逐版本状态核对。445 个版本的来源封存与目标登记检查通过。万家岭 8 日至 9 日版次新增资料只被标作共享文书，不被标作直接先后或状态承接。证据在 `.cache/qa/archive-objective-phase-isolation-20261206/`。

## 2026-12-06 窗口配置查阅共引文书

窗口配置的「查看新版交界史料」可展开查看共引文书的回溯版条号、两侧原帧条号与刊本页码。与直接先后引用分开显示，不增加状态交接判断。旧接口只返回共引计数或条号非法时，保留原状态并显示明细不可核对。万家岭 8 日至 9 日的共同出处仍单列，不更新已绑定的窗口版本。

173 项回归、前端类型检查与隔离构建通过。逐项核对 43 个窗口版本、68 个新版对照交界与其中 17 条共引文书投影。5 组隔离 Chromium 测试覆盖 1440 与 390 像素、键盘展开、版本错配重试、旧接口、非法条号及单阶段窗口。无页面异常、横向溢出或写请求，未调用模型或仿真器。证据和截图位于 `.cache/qa/window-shared-document-20261206/`。

## 2026-12-06 金沙江组织文书与日期口径

红二、六军团渡金沙江档案 `1.5.3` 增列三份电子排本文书，分开查阅任弼时报告的题下注月、7 月 5 日组织决定，以及 7 月 6 日电报所述的 7 月 1 日甘孜会合。用 7 月组织决定反推 4 月机构仍无依据，2026 年 12 月复核的 203 项编制意见中仍有 17 项出处待核。 [史料对读与页码](docs/1936年金沙江与红二方面军组织文书对读-2026-12-06.md)

118 项定向回归通过。隔离 API 通过新版 9 帧、等量只读预览、4 份文书检索、中途和末帧恢复及错版摘要拒收。原生只读检索额外验证了四组条目日期与所述日期的匹配及排除结果。另 44 档沿用并复验既有回执后，全库覆盖 761 帧、342 份文书和 90 次恢复。445 个旧封存登记、既有复核和目标登记保持逐项相同，43 个窗口版本的绑定报告字节一致。全库封存 446 版、318 份去重来源包。未调用模型或仿真器。证据在 `.cache/qa/jinsha1936-compiled-docs-20261206/`。

## 2026-12-06 编制复核的外部出处防漏

用隔离登记复现旧审计漏报。只删一条档案外对读链接、保留直属名单意见和封存内容时，旧门禁仍通过。现在逐条比较外部书目，未登记的新版不会刷新对照基线。只有同一上级的同版文书明确引用相同网址，才记为已转入档案出处。不同网址不自动视作同一来源。

新审计在高阳垈 `1.2.6` 查出两处官方 PDF 入口漏留，`1.2.7` 补回。电子章和官方 PDF 仍标作同一著作。检查覆盖 87 项外部出处跨版比较，保留两处历史缺口记录，最新版缺口为 0。最终 10 项复核审计和 118 项回放专项回归通过。隔离 API 核对新版 8 帧、8 次预览、4 份文书、中途与末帧恢复和错版拒收。全库 447 个封存版沿用 318 份去重来源包，43 个窗口版本的绑定报告不变。未调用模型或仿真器。 [恢复出处](docs/高阳垈西山接防与编制口径复核-2026-12-06.md) · 证据在 `.cache/qa/external-roster-links-20261206/`。

## 2026-12-06 新档案封存前的复核防漏

新版本在写入来源包和索引前复用只读防漏检查，覆盖阶段日期意见、直属名单意见、同版文书链接和外部书目。失败会指出候选版、前版和具体条目。只阻止本次待封存且范围未变的遗漏，不要求重写旧版，不自动补造或搬用复核内容。

红二、六军团渡金沙江隔离批次复现旧流程仍发布漏项版本的缺陷。修复后，前一候选遗漏外部出处，即使后一候选已恢复，该批也不写入索引或来源包。恢复出处后可登记。高阳垈隔离批次保留已有的历史漏项版，并成功追加修订版，原有两份来源包字节不变。185 项回归通过，生产目录仅执行只读检查，447 个封存版本和 318 份来源包均通过校验。未调用模型或仿真器。证据在 `.cache/qa/archive-publication-review-gate-20261206/`。

## 2026-12-06 历史编制复核分页绑定

复现当前回放帧、档案和筛选都不变时，旧编制续页会混入刚更新的复核意见。现在一次只读调用只获取一份本版复核快照，续页和详情入口都绑定到它。只改其他版本的复核不影响本版续页。当前版变更或不可读时拒绝旧续页，允许从第一页读取仍可用的封存名单。未改变紧凑响应的字段范围或开放模式。

215 项相关回归通过。用本地原生工具分发核对 45 档最新版、186 页、674 个单位条目和 203 条编制复核意见，原会话均不变。447 个封存版本只读校验通过。差异注入覆盖同版和异版修改、复核读取失败、重新查询、切换原帧和重复读取。未发出 DSH 或 AFSIM 运行调用。证据在 `.cache/qa/archive-roster-review-page-20261206/`。

## 2026-12-06 平型关前两份兵站区分附表

平型关 `1.1.5` 在华北方面军的出处复核中增列 JACAR `C11111443300` 的 8 月 29 日、9 月 21 日附表。表头日期按公开原影像分列，不作全卷成文日或 9 月 25 日出勤。与已有 10 月在津附图和新庄报告考证保持分别查阅。 [版面定位与口径](docs/平型关前两份兵站区分附表复核-2026-12-06.md)

131 项定向回归通过。新版 16 帧、16 次预览、7 份文书、中途及末帧恢复、错版摘要拒收均通过。全库回执覆盖 763 帧、344 份文书和 90 次恢复，另外 44 档按对应摘要复核后沿用既有回执。全目录仍有 17 项编制出处待核，43 个窗口版本绑定报告字节一致，原 447 个封存版及既有目标和复核记录不变。现封存 448 个版本、319 份去重来源包。未调用模型或仿真器。证据在 `.cache/qa/pingxingguan-september-logistics-20261206/`。

## 2026-12-06 平型关跨日概见表与新庄条

`AJ03-pingxingguan/1.1.6` 对读两册馆方公开影像。9 月 22 日至 28 日概见表中的第八十二、第八十七与 9 月 21 日区分附表分别显示，不把差异改成同队或笔误。9 月 27 日栏所记新庄大佐战死与论文所考察的另一报告分别保留，栏目日期不作战死日期。两个新文书只供查阅，未改部署、单位、阶段、数字或目标。 [影像定位与出处](docs/平型关前两份兵站区分附表复核-2026-12-06.md#116-核对跨日概见表与新庄条)

132 项定向回归通过。新版 18 帧与同数预览、9 份文书、中途与末帧恢复及错版拒收通过。全库按摘要复核并合并回执，覆盖 45 档、765 帧、346 份文书和 90 次恢复。现存 449 个封存版、320 份去重来源包。最新版的复核连续性与目标出处门禁通过，43 个窗口版本的信息逐字节不变。证据位于 `.cache/qa/pingxingguan-number-variants-20261206/`，未调用模型或仿真。

## 2026-12-06 万家岭两支新编师的配属口径

`AJ07-wanjialing/2.3.22` 新增吴逸志编述本第 31 至 32 页的计划分项。10 月 5 日作为文献所述计划日期，一旅的计划附属与两师的军级常设编制分别记载。第 72、78 军复核可跳到同版文书，仍保留待核，不以此校定当日名册或实际交接。 [纸本页码、影像与适用范围](docs/history_evidence/wanjialing_october/新编第十三师与第十五师的计划配属口径-2026-12-06.md)

133 项定向回归通过。新版的 65 条回放、65 次只读预览、28 份文书、中途与末帧恢复及错版拒收通过。最新回执覆盖 45 档、766 帧、347 份文书及 90 次恢复。全库 450 个封存版、321 份去重来源包。原 449 个封存登记及 43 个窗口版本绑定不变，最新编制待核仍为 17 项。未调用模型或仿真，证据位于 `.cache/qa/wanjialing-new-division-20261206/`。

## 2026-12-06 万家岭第66军详报正文

`AJ07-wanjialing/2.3.23` 核读公开影像第 2 张的 10 月 7 日至 12 日范围及第 3 张本方概况里的第 159、160 师号。两张影像重新从国家档案局以 HTTPS 取得，内容与先前归档逐字节一致。与第 161 师一部相关的单日异说继续分列，不替缺字刊本补号，不写入初态、阶段、战损或程序目标。 [正文图页与取用范围](docs/history_evidence/wanjialing_october/README.md#第-66-军详报正文可读的两个师号)

134 项回归通过。新版 66 帧及同数预览、29 份文书、中途与末帧恢复及错版拒收通过。按当前源包摘要汇总，45 档覆盖 767 帧、348 份文书及 90 次恢复。451 个封存版、322 份去重来源包，原 450 个封存登记及 43 个窗口版本绑定不变。最新版目标出处与复核连续性检查通过，逐档编制复核仍有 17 项出处待核。没有调用模型或仿真。记录位于 `.cache/qa/wjl-army66-colophon-20261206/`。

## 2026-12-06 高阳垈第54号报告与24日个案

`KW07-counter1952/1.2.8` 新增两份只读文书。S/2897 将 17 日与次日分述，文件页首、照会署日、覆盖期分别保留。DPAA 后出的人员个案回述为 19 日，另记 24 日失踪及其所属第 3 营 K 连。18 日首夜原帧保持，以不同出处对读日级先后，未裁定失守钟点或填入单位名册、初态、位置或算法。 [资料与日期口径](docs/高阳垈西山接防与编制口径复核-2026-12-06.md#128-转递报告与后段人员个案)

135 项定向回归通过。新版 10 帧及同数预览、6 份文书、中途与末帧恢复、错版拒收及原帧的日级对读通过。45 个最新档案的回执覆盖 769 帧、350 份文书、90 次恢复。452 个封存版、323 份去重来源包，原 451 个封存登记、43 个窗口版本绑定及旧复核登记未改。最新版目标与复核连续性门禁通过，17 项编制出处仍待核。模型和仿真调用均为零。记录位于 `.cache/qa/kw7-un-s2897-20261206/`。

## 2026-12-06 阶段交界的同源文书线索

全目录相邻阶段审计新增同源不同文书列。两侧分别链接同一 PDF 的不同页时，按同一资源列示，原页码和文书条号保留。普通网页段落和不同查询参数不自动合并，同一份文书继续用原共引列，直接先后引用与交接结论不变。回归覆盖这几种区别，以及 90 行新 CSV 与 JSON 逐行对照。 [审计口径与例子](docs/全目录阶段交界证据与补核顺序-2026-12-06.md#同一刊本的不同条目)

104 项定向回归通过。45 档 90 组交界实际发现 6 组同源不同文书线索，4 组尚无直接先后引用。其中万家岭 8 日至 9 日的不同小节是 PDF 页定位匹配。剔除新字段后，旧 JSON 和 CSV 数据逐项一致。16 条显式先后引用的 CSV 与全部 43 个窗口版本的主审计报告逐字节一致。不修改任何档案或存档，未调用 DSH 或 AFSIM。报告见 `.cache/qa/catalog-common-sources-20261206/`。

## 2026-12-06 四渡赤水三处先后与2月16日电报

`LM03-chishui/1.4.10` 新增一渡到二渡、二渡到三渡、三渡到四渡的先后检索，并补录 2 月 16 日通报计划变更的刊本。`1.4.11` 在封存新版本时补入刊本末署 12:00，前版保留。此钟点只属于电报，不用于给渡河原帧定时。回放双向链接、文书引文和回述日期分别核对，原阶段、编制、目标、事件正文不改。 [出处与核读范围](docs/四渡赤水阶段先后与2月16日电报复核-2026-12-06.md)

150 项定向回归通过。新版 27 帧及同数只读预览、15 份文书、中点和末帧恢复与错版拒收通过。最新全库 45 档覆盖 770 条回放、351 份文书及 90 次恢复。454 个封存版、325 份去重来源包。仅本档全目录数据变更，19 条直接先后引用覆盖 12 组相邻配对，43 个窗口版本的主报告仍逐字节相同。目标出处与复核连续性门禁通过，未调用 DSH 或 AFSIM。证据位于 `.cache/qa/chishui-boundary-primary-20261206/`。

## 2026-12-06 万家岭 8 日至 9 日刊本先后对读

`AJ07-wanjialing/2.3.24` 依据郭代习论文印刷第 119 至 120 页，增加 8 日形势报告与 9 日命令的原帧双向查阅。旧版没有该引用，新旧版共享完全相同的来源包。按原来的单位、阶段、日期和目标登记读取。不将印本前后次序用作实际接替的证据。 [印本页段及公开电报影像日期复核](docs/history_evidence/wanjialing_october/四处跨日交界史料对读-2026-12-06.md#回溯版-2324-补上-8-日至-9-日的原帧先后引用)

151 项定向回归通过。万家岭单独重验 66 帧、同数预览、29 份文书、中途与末帧恢复及错版拒收。按对应初态和来源包摘要复用其余 44 档的既有回执，覆盖 45 档、770 帧、351 份文书和 90 次恢复。全库 455 个封存版本、325 份去重来源包，20 条直接先后引用覆盖 13 组相邻配对。43 个窗口版本的原绑定报表逐字节相同，68 处交界均可在新版对照中找到史料引用，但 0 处由此证成实际状态交接。目标和复核连续性校验通过。未调用真实 DSH 或 AFSIM，未提交运行中状态。证据位于 `.cache/qa/wjl-oct8-9-evidence-20261206/`。

## 2026-12-06 逐阶段文书日期取用范围

`history_process_audit --phase-evidence-csv` 分列文书归档日期、各项所述日期及其与阶段范围的关系。拟定日期不进入所述事项重合统计，错版文书地址不参与比较。186 个阶段逐项核对通过。其中 103 个有固定原帧，另 83 个只有文书关联。后者有 26 个能对读日期有交集的所述事项、2 个日期无交集且属于预期的回顾或后续文书、55 个只有背景或日期不可比较。 [用途分布和两处差异](docs/历史阶段日期证据复核-2026-12-06.md)

过程审计及窗口交界回归共 104 项通过，包含合成反例及 45 档实际封存条目逐项对照。本轮只改离线审核导出，不改过程审计 JSON 合同、初态、原帧或状态继承规则。输出位于 `.cache/qa/phase-source-scope-inventory-20261206/`。

## 2026-12-06 武汉中山舰沉没与后续文物日期

`AJ06-wuhan/1.6.20` 补列中山舰沉没的日级记载、开始修复的月级记载及博物馆正式对外开放日。原打捞与迁入陈列的口径保持，条目归档日期不变。现可按文书所述日期筛选，不会把战后记载归入 1938 年的事项。 [日期出处与全目录复核](docs/历史阶段日期证据复核-2026-12-06.md#武汉会战-1620-补录三项文书日期)

242 项相关回归通过。武汉新版 66 帧回放、66 次只读预览、28 份文书、中途和末帧恢复及错版拒收均通过。43 个窗口版本的绑定审计逐字节相同，另 44 档的过程报告逐项相同。全库 456 个封存版本，仍为 325 份来源包。最新版目标出处和复核连续性校验通过。本轮没有使用真实模型或运行仿真。结果在 `.cache/qa/wuhan-zhongshan-date-scope-20261206/`。

## 2026-12-06 汉口难民区计划与临时管理对读

`AJ06-wuhan/1.6.21` 以两份只读资料分别补录后出的临时管理叙述与 26 日汉口电讯。原 25 日领事电仍为拟接管。正式交接的完成时间未载，报章 27 日刊载、收报与 26 日所述日期分开。原有非附录阶段、事件、编制与目标不变。 [出处、范围及查档线索](docs/history_evidence/武汉汉口难民区治安与救济后续-2026-12-06.md#1621-补入同期报道与后出研究)

243 项专项回归通过。武汉新版 68 帧回放及同数只读预览、30 份文书、中途和末帧恢复及错版拒收通过。43 个窗口版本的绑定报告逐字节相同，另外 44 档的过程审计逐项相同。按摘要复用另外 44 档的回执后，全目录覆盖 772 帧、353 份文书、90 次恢复。全库封存 457 版、326 份去重来源包，最新目标登记与复核意见连续性校验通过。模型和仿真未调用。结果位于 `.cache/qa/wuhan-hankou-civil-evidence-20261206/`。

## 2026-12-06 回放回执核对检查点与错版摘要

全目录回执汇总现在核对检查点格式和非零文件大小。新版回执还记录错版预览实际使用的前版摘要，汇总会用前版封存文件独立重算。仅有版本号的旧回执仍可汇总，但明确列作 `legacy_version_only`。同一档案既有精确摘要回执又有通过的旧回执时，保留证据更完整的一份。两个版本共用来源包时，仍以档案定义与来源包合成的摘要区分，不能拿来源包摘要冒充前版档案摘要。

36 项相关回归通过。第二次长沙会战两个版本共用来源包，腊子口两个版本使用不同来源包，二者均通过 14 帧回放与同数预览、4 份文书、4 次恢复及 2 次错版拒收。由实际回执构造的零字节检查点和错误前版摘要均按对应原因被拒。合并旧回执后仍覆盖 45 档、772 帧、353 份文书和 90 次恢复，其中 2 档有精确前版摘要，43 档沿用版本号证据，没有重跑 45 档。未使用真实模型或仿真，未改档案、窗口或用户存档。证据位于 `.cache/qa/archive-reader-receipt-proof-20261206/`。

## 2026-12-06 全目录首帧错版隔离复验

新增两步验收。第一步在临时回放会话中，以前版摘要访问首帧应收到明确的错版提示，再用最新版摘要应能读到原文。两次预览各自前后核对存档内容。第二步按当前全目录独立重算前后版的档案摘要和来源包摘要，核对报告没有漏档、错版或混用旧证据。

```bash
python -B -m tools.qa.history_source_replay_audit --peer-only \
  --output .cache/qa/catalog-peer-preview
python -B -m tools.qa.history_reader_receipts --peer-preview-only \
  .cache/qa/catalog-peer-preview/peer-results.json
```

45 档均通过，其中 20 档前后版共用来源包但档案摘要不同，25 档前后版来源包不同。41 项相关回归通过，覆盖因其他原因返回 409、正确摘要也失败、等尺寸文件被修改和回执缺项的反例。用完整回放命令读这份首帧报告会明确拒绝。第二次长沙会战另重跑 8 帧完整只读回放，恢复和文书核对仍通过。累计 772 帧和 90 次恢复的全目录回执来自此前各次验收，不计作本轮重跑。没有调用真实模型、仿真器、编辑语料或当前坐标目录，未改封存数据、用户配置和存档。结果在 `.cache/qa/catalog-peer-preview-20261206/`。

## 2026-12-06 全目录完整只读回放新验收

在当前源码的临时会话目录逐档重跑，未复用旧回执。45 档通过，核对 772 帧完整只读回放、772 次预览、353 份文书、65 页原生文书检索和 42 组事件日期对照。中点和末帧从磁盘读回复验合计 90 次。45 次错版拒收均以独立重算的前版档案摘要核对。这里的读回是同一测试进程清除内存会话后的从盘恢复，不计作桌面程序重启验收。

131 项史料、回执和交界审计回归通过。前端类型检查和隔离生产构建通过。武汉新旧两版分别在 1440、390 像素浏览器中复验拟接管标识、26 日所述日期、27 日刊日、旧版隔离和键盘返回原位。4 组均无页面错误或 API 写请求，临时存档字节不变。没有使用真实模型、仿真器、编辑语料或当前坐标目录，834 个历史定义、封存和窗口输入的摘要保持。未改已有对局或安装版。

独立汇总为 `.cache/qa/catalog-fresh-archive-acceptance-20261206/verified.json`，原回执、前端报告和两种尺寸的截图同目录。此成绩只适用于固定史料只读回溯，不代表历史会战计算、跨阶段继承或发布验收。

## 2026-12-06 固定档案在独立后端进程冷恢复

只读回放验收新增 `--cold-process`。中点和末帧各复制一份临时检查点，在全新 Python 进程走正常后端启动和关闭流程。独立进程启动前没有内存会话。核对恢复后保存位置、档案摘要、阅读和预览内容，另用对照版摘要请求同一条目并确认拒绝。原测试检查点及临时副本的摘要和修改时间均保持。

第二次长沙两版、武汉最新版和万家岭最新版共 3 档 4 版，150 帧完整只读回放通过。中点和末帧共 8 次独立进程读回，全部通过。43 项相关回归通过，包含复用父进程、游标或版本不同、文件改写和意外调用的反例。初次测试的临时目录映射有误，修正验收工具后重跑，原失败回执保留。834 个档案和窗口输入摘要保持，没有调用模型或仿真。汇总见 `.cache/qa/archive-cold-process-20261206/verified.json`。此项不覆盖其余档案的独立进程读回、已安装桌面程序重启或跨阶段推演状态继承。

从项目根目录可复验第二次长沙的两个版本。

```bash
python -B -m tools.qa.history_source_replay_audit --battle 第二次长沙会战 \
  --with-previous --verify-document-dates --verify-documents --cold-process \
  --output .cache/qa/archive-cold-process
```

## 2026-12-06 全目录独立后端进程冷恢复

45 档的最新版均实跑完整只读回放。每档从中点、末帧各取一份临时存档，用不同的全新后端进程正常启动和退出。共 90 次独立进程恢复，全部核对保存位置、当前档案及预览内容、错版摘要拒收、检查点内容和修改时间。38 档的末帧使用 v3 检查点格式，7 档使用 v2。没有复用先前的进程内读回，也没有调用真实模型或仿真器。

独立汇总增加 `--cold-process`，按固定目录逐档校验两处读取位置、不同进程标识、前版摘要和检查点不变证明。上轮成功的进程内读回回执按实际范围被拒，不能替代独立进程结果。44 项相关回归通过。772 帧、353 份文书的全量回放计数保持，834 个历史定义、封存及窗口输入摘要保持，43 个窗口绑定报告逐字节相同。原始和汇总回执在 `.cache/qa/catalog-cold-process-20261206/`。

从项目根目录可复验。

```bash
python -B -m tools.qa.history_source_replay_audit \
  --guard-previous --verify-document-dates --verify-documents --cold-process \
  --output .cache/qa/catalog-cold-process/replay
python -B -m tools.qa.history_reader_receipts --cold-process \
  .cache/qa/catalog-cold-process/replay/results.json
```

此验收使用源码后端和隔离存档，不替代桌面安装版重启、开放推演恢复或会战级跨阶段状态继承。

## 2026-12-06 源码桌面壳重启与档案隔离

以项目当前 Electron 主进程和预载脚本、已通过隔离构建的前端及源码后端进行桌面验收。测试使用独立桌面配置、环回端口及虚拟显示。保持渲染进程沙箱、上下文隔离和禁用 Node 集成。测试前后均未替换系统安装版或发布包。

在同一测试配置内创建武汉 `1.6.20` 与 `1.6.21` 的固定史料阅读会话，分别保存在第 1、2 条。正常关闭桌面应用后，旧后端退出。重开后由桌面应用启动不同进程，两版均回到原阅读位置。以旧版摘要预览新版条目返回 409 并显示错版原因。新版可按所述日期打开 26 日电讯，界面另显示 27 日刊日，键盘返回保存位置后焦点正常。

两份测试存档的内容摘要、修改时间不变。两次启动关闭均未调用模型、仿真器、编辑语料和当前地图锚点，渲染进程无异常，测试后端均退出。Electron 隔离与启动边界探针通过。初轮退出后未从进程退出钩子收到验收凭证，改用后端关闭阶段记录凭证后通过，产品代码未因此修改。逐项结果、守卫记录、启动日志和截图位于 `.cache/qa/desktop-archive-restart-20261206/`。

该结果只证明 Linux 源码桌面链路能重启恢复固定档案。已安装版、打包后端、Windows 交付及开放推演状态恢复不在本轮验收范围。

## 2026-12-06 源码桌面固定档案跨配置导入导出

在 Linux 源码桌面环境，将武汉 `1.6.21` 的固定档案阅读进度保存到第 2 条。通过界面的两个导出按钮得到紧凑 v2 和展开 v1 两种文件，分别导入到不同的全新桌面配置和存档目录。导入前目标目录为空，浏览器无会话标识。预览显示原档案版本、当前条目和总条数，不创建检查点。点击确认后，两种格式均恢复到同一条目。

原存档、两个导出文件及两个导入存档解码后的完整会话逐项相同。测试文件大小分别约 2.6 MiB 与 18.9 MiB。重复导入返回 409 且不覆盖，改写来源摘要的文件不能通过预览或写入。原测试存档和导入后的检查点在只读操作、关闭后内容及修改时间均不变。21 项相关回归通过，没有调用模型、仿真、编辑语料或当前地图锚点。首次使用浏览器下载事件未捕获 Electron 下载，改从原生下载事件观察并将保存目标限定到临时目录后复验通过。应用源码未改，封存与窗口输入摘要保持。

证据位于 `.cache/qa/desktop-archive-portability-20261206/`，包括 `independent-check.json` 和预览截图。只验证同一台 Linux 主机上的固定档案和本次阅读位置，不覆盖全部 45 档最大文件、跨系统迁移、安装版或开放推演。

## 2026-12-06 固定史料末帧迁移与导入上限提示

武汉 `1.6.21` 第 68 条和万家岭 `2.3.24` 第 66 条的真实导出分别测得紧凑版 44.4、27.1 MiB，展开版 552.8、320.1 MiB。两份紧凑版均在隔离目录经正常预览和确认导入，解码后会话与原档精确一致。展开版可供外部工具使用，但这两个文件超过界面 64 MiB 的文件上限。固定史料工作台现区分「导出紧凑史料存档」和「展开 JSON（外部工具）」，文件超过限制时提示原因；导入上限、导出格式和后端协议未改。

以隔离 Linux 源码 Electron 实测万家岭末帧。原生下载的 28,467,798 字节紧凑版导入另一份干净桌面配置，保留第 66 条及原版本摘要。预览不写入文件、源检查点不变。另以实际测得的展开文件大小构造渲染器响应，确认提示可通过键盘触发，下一次紧凑导出清除旧提示。上传超限 1 字节的测试文件时，界面拒收且未发送导入请求。18 项回溯界面合同、6 项大小边界检查、前端类型检查及隔离构建通过。证据见 `.cache/qa/archive-terminal-portability-20261206/`。未替换安装版，不扩展到开放推演或全部档案的文件大小验收。

## 2026-12-06 红二方面军成立与会宁会师的阶段对读

会师 `LM15-reunion/1.5.12` 新增 7 月 5 日红二方面军成立与 10 月 9 日红一、红四方面军在会宁会师的双向出处。大事记另列 10 月 22 日红一、红二方面军在将台堡会师。新增关联只证明文献记述先后及所述对象，不能推导同地到场或跨阶段交接。两版继续共用原封存来源包。全目录 90 组相邻条目中，有原帧但缺直接引用的条目由 31 减为 30；43 个窗口版本的原绑定审计逐字节不变。 [出处与覆盖口径](docs/全目录阶段交界证据与补核顺序-2026-12-06.md)

105 项史料过程及交界相关回归通过。两版共 48 帧、48 次只读预览、4 次独立后端进程恢复和 2 次错版拒收通过。旧版没有新增链接，新版可双向导航并打开大事记出处；1440 和 390 像素的四组浏览器检查无页面错误或写请求。458 个封存版本、来源绑定及目标登记检查通过，原 457 版的登记保留，其他 44 档审计一致。没有启动真实模型或仿真、修改旧存档或替换安装版。证据在 `.cache/qa/archive-chronology-followup-20261206/`。

## 2026-12-06 全目录史料先后待核清单

新增只读 `--review-csv`。在 45 档的 90 组编辑相邻条目中，精确列出两侧都有固定原帧、两方向都未登记直接先后引用的 30 项。14 项可先查两侧共引资源、7 项需另找直接出处、9 项应先核日期和范围。匹配同一 PDF 的不同页码时保留原定位和查询参数。共引和日期排序不算直接先后证据，已有反向引用也不列入缺口。

107 项史料过程和交界回归通过。独立回查每行的档案摘要、条号、事件和日期；45 档现有目录与先后引用报告、43 个窗口原绑定报告均与上一验收逐字节一致。未写档案、调用模型或执行仿真。清单及核对回执在 `.cache/qa/chronology-review-queue-20261206/`。

## 2026-12-06 湘江 11 月 25 日至 29 日逐日出处

湘江 `LM01-xiangjiang/1.7.6` 为 25 日发令及 26 至 29 日逐日记事补四组双向关联。雨花台转载与既收来源属同篇报道，只作可查入口，不计为独立印证。各日记事不作为全体到齐、两纵队分别到场或跨阶段人员装备与库存承接的证据。新旧两版共用来源包，均为 33 条，原编制、阶段、数字、计算配置和默认指针不变。

108 项相关回归、66 帧回放、66 次只读预览、4 次独立进程恢复、2 次错版拒收通过。两版在 390 与 1440 像素共四组浏览器验收通过，新版可键盘逐条导航，旧版无新增链接，查阅没有写请求。全库 459 版封存和目标登记校验通过，43 个窗口原绑定报告逐字节相同。26 个史料先后待核条目继续保留，未启动模型或仿真。证据在 `.cache/qa/xiangjiang-column-chronology-20261206/`。 [当前待核说明](docs/全目录阶段交界证据与补核顺序-2026-12-06.md)

## 2026-12-06 阶段先后引用的跨版本防漏

封存门禁现逐个出处比较已登记的阶段先后引用。两端原帧、日期范围和出处网址不变时，新版漏带引用会被拒绝，即使该关联还有其他出处。新增无关附录、条号移动或连续漏带不会绕过比较。原帧、日期、适用范围或出处变化单列，不自动继承旧证据。

隔离目录实测湘江候选省略一条引用时，封存拒绝并指出两端事件和来源标识，旧索引和来源包字节未变。补回同一引用后，候选成功封存并仍读到同一来源包。另测只删一个出处和独立 `--check-latest` 失败分支。123 项相关回归、459 个现有版本封存和目标绑定检查通过。全目录 111 次先后引用跨版比较全部保留，未修改现有档案、存档、引擎或窗口绑定。证据见 `.cache/qa/phase-link-continuity-20261206/`。

## 2026-12-06 万家岭三处分日回溯出处

万家岭 `AJ07-wanjialing/2.3.25` 补登记 10 月 3 日至 4 日、4 日至 6 日、10 日至 12 日三组双向出处。吴逸志编述本第 39 页在 4 日与 6 日之间另记 5 日。郭代习论文第 120 至 121 页分别记述 10 日晨晚、次日及 12 日转引电文，不把 10 日的局部结局或 12 日呈报定为全役的统一终点。只核刊本日期及范围，未据此确认跨阶段交接。 [史料定位与限制](docs/history_evidence/wanjialing_october/四处跨日交界史料对读-2026-12-06.md#回溯版-2325-三处分日对读)

124 项相关回归通过。两版共完成 132 帧回放、132 次只读预览、4 次独立后端进程恢复和 2 次错版拒收。四组宽窄屏浏览器查阅验证新版双向跳转、旧版不见新增链接，零写请求。460 个版本封存与目标登记通过，118 次跨版引用核对无漏带。43 个窗口的原绑定报告与上版逐字节一致，历史资料待核项剩 23 个。没有调用模型或仿真、修改旧存档或替换安装版。证据在 `.cache/qa/wanjialing-date-links-20261206/`。

## 2026-12-06 分批核对 45 档最新版独立进程恢复

回执核对现可组合 `--reuse-unchanged --cold-process`。每一条当前版回执都必须通过完整回放及独立进程读回校验，连同错版对照摘要、读回位置、检查点未改和外部调用为零的记录。旧版回执只标为失效，重复批次不会重复计入，也不能掩盖同版坏回执。最终采用的进程编号不能重复；只有进程内读回的报告不能用于冷恢复验收。

本轮重新运行万家岭 `2.3.25`、湘江 `1.7.6`、会师 `1.5.12` 三档最新版，共 123 帧与 6 次新进程恢复。其余 42 档经当前封存版、对照版、两种摘要、文书和日期范围独立复核后，沿用上批独立进程回执。合计覆盖 45 档、772 帧、353 份文书、中点和末帧共 90 次恢复、45 次精确错版拒收。本轮没有声称重跑其余 42 档。

38 项回执和目录相关回归通过。另用真实旧基线确认会报告三档缺最新版回执，用真实进程内回执确认冷恢复模式拒收。834 份史料定义、封存、窗口及登记输入摘要保持。未改用户存档或运行模型和仿真。合并结果及各批次回执见 `.cache/qa/catalog-cold-refresh-20261206/`。

## 2026-12-06 湘江 11 月 29 日至 12 月 1 日对象分列

湘江 `LM01-xiangjiang/1.7.7` 新增两处双向出处。《红军长征过广西》分别记述 29 日脚山铺相关事项和 30 日凌晨第一师主力抵达，也分列 30 日军委第二野战纵队与 12 月 1 日红九军团过江。新版只连这些既有原帧，不把不同单位或时段合并成同一到场或渡江记录。同篇论文的不同战场段不能单凭共引登记先后，新圩与光华铺局部窗口保持分列。 [原文](https://www.dswxyjy.org.cn/n1/2026/0702/c244516-40752274.html)

139 项相关回归、461 个封存和目标版本检查、122 次阶段引用跨版检查通过。湘江最新版实跑 33 帧、33 次只读预览、2 次独立进程冷恢复及精确错版拒收。两版各在宽窄屏查阅新版链接和旧版隔离，零写请求。当前 45 档合并复核再次覆盖 772 帧、353 份文书、90 次独立进程恢复，其余 44 档沿用并重新核对先前回执。43 个窗口原绑定报告不变，史料待核项降至 21。未运行模型或仿真、未改旧存档。证据在 `.cache/qa/xiangjiang-late-chronology-20261206/`。

## 2026-12-06 红二十五军独树镇与永坪跨年出处

红二十五军 `LM09-red25/1.6.8` 为 1934 年 11 月独树镇与 1935 年 9 月永坪会师两端补一条双向出处。河南博物院大事记与《学习时报》回顾均可查阅。永坪分列 15 日先抵、16 日会合、17 日联席决定及 18 日庆祝和相关合编记载。两端之间约十个月不被解释成连续状态，独树镇同日两条记录不新增小时级先后关系。新增版本只补史料来源与跨年链接，18 条原帧正文、日期、顺序及旧版封存不变。

140 项相关回归通过，462 个封存版及目标登记、124 次阶段引用跨版比较通过。新版本完成 18 帧回放、18 次只读预览、两次独立进程恢复及精确错版拒收，两版在 390 和 1440 像素四组只读浏览器复验无写请求。合并核对后，45 档最新版仍覆盖 772 帧、353 份文书及 90 次独立进程恢复，其余 44 档沿用经核对的既有回执。43 个窗口的原绑定不变，全目录待核项降至 20。未运行模型或仿真，未改旧存档。证据在 `.cache/qa/red25-cross-year-chronology-20261206/`。

## 2026-12-06 对照页按封存版保留各自阶段名称

旧版档案对照曾把最新可读版的阶段名称当作该行的标题。更正后有旧阶段时使用旧名称，改名时另列新版名称，两版均未登记目标资料也不隐藏改名。窗口阶段差异与目标登记使用同一规则，仍按原窗口绑定读取。

隔离 HTTP 和浏览器验收覆盖懋功、万家岭、徐州两个旧版的四处真实改名，以及第二次长沙旧版的勘误与新版出处登记。五组数据在 390 和 1440 像素各查阅一次，共十组通过，无页面异常或存档写入。16 项相关版本与接口回归、18 项回溯界面合同、前端类型检查及隔离构建通过。会宁原绑定不变，测试按新版新增出处如实断言该档案阶段条目有变化。未替换安装版、未调用模型或仿真。证据见 `.cache/qa/archive-version-label-isolation-20261206/`。

## 2026-12-06 历史编制逐条对照名册上级

历史编制页在下级的跨阶段条目和上级的所选阶段条目内，分别显示同版名册登记上级。区分上级编号相同、编号不同、名册未登记三个情况。对照不改变建制、临时指挥或支援的类别，也不把阶段关系加入直属名单或当作完整余部。只读附录的阶段入口仍只展示固定史料，可以从下级的跨阶段关系查阅其中已登记的关系。

从 45 档最新版逐条清点，6 档共有 83 条阶段关系，63 条上级编号相同、6 条不同、14 条名册未登记上级。万家岭、会师、武汉、湘江及万家岭旧版在 390 和 1440 像素完成 10 组隔离浏览器复验。新界面与原生只读结果一致，包含键盘展开、出处、旧版不显示新版条目、直属与余部分列和附录边界。浏览器零写请求，隔离存档字节和修改时间不变。

19 项界面合同、173 项史料及目标登记回归、前端类型检查和隔离构建通过。同步校正一条已落后于封存数据的万家岭回归，分别验证旧版 2.3.23 只有共引文书、最新版另有直接先后引用，而窗口仍使用原绑定且不取得状态接续凭据。快照和回执位于 `.cache/qa/archive-roster-parent-context-20261206/`。未改封存档案、既有存档或安装版，未调用模型和仿真器。

## 2026-12-06 史料附录直接查阅所载编制关系

「历史部队编制」选到只读附录时，已有的固定条目导航保持。仅当所选附录在该版登记关系时，显示独立的「本附录所载编制关系」折叠区，可见所载上级、所涉单位、关系类别、同版名册、范围和出处。不显示普通编制筛选、人数和到场状态，也不计入直属名单或余部。

核对 45 档、462 版，只在武汉 `1.6.7` 至 `1.6.21` 的 15 个封存版发现附录关系，每版均为田家镇一条。宽窄屏 6 组浏览器验证覆盖旧版 `1.6.6` 不显示、首个登记版和最新版各显示一条，另验证无关系附录、普通阶段切换、键盘展开、出处链接和固定条目预览返回。新界面与原生只读关系回执一致。浏览器无异常、无写请求，隔离存档字节和修改时间、462 个定义和封存索引摘要不变。

20 项界面合同、173 项史料及目标登记回归、类型检查及隔离生产构建通过。证据见 `.cache/qa/archive-appendix-roster-20261206/`。未改档案、现有对局、安装版，未调用模型或仿真器。

## 2026-12-06 四渡赤水土城至一渡的日级出处

四渡赤水 `1.4.12` 增补土城 1 月 28 日与一渡赤水 1 月 29 日的双向查阅。两篇事后回顾只支持日级先后，计划电报不作为实际执行回报。27 条原帧正文、日期及顺序未改，新旧版共用原封存来源包。 [文献对读](docs/四渡赤水阶段先后与2月16日电报复核-2026-12-06.md#回溯版-1412-补登记土城与一渡的先后)

195 项史料与审计回归通过。两版共 54 帧回放、54 次只读预览、4 次独立进程冷恢复及 2 次错版拒收。宽窄屏 4 组通过，旧版没有新增引用，零写请求。463 版封存及目标绑定检查通过，原版本、43 个窗口绑定及其他 44 档阶段审计保持。全目录复核使用本档最新版新回执和其他 44 档既有回执，覆盖 772 帧、353 份文书、90 次独立进程恢复。阶段先后待核从 20 降至 19 项，实际状态接续结论不变。证据在 `.cache/qa/chishui-january-order-20261206/`。未改用户存档、未调用模型或仿真器。

## 2026-12-06 万家岭 10 月 2 日局部记述与兵团命令分列

万家岭 `2.3.26` 补录吴逸志编述本印本第 38 页所述第 90 师 10 月 2 日局部事项。文书所述日期与刊日分开。从 1、3 日局部原帧、2 日两条兵团命令原帧均可查阅所载范围。原 66 帧不改，1 日与 3 日新增非相邻的先后引用，2 日兵团命令仍不和局部事项合并。全目录 19 项阶段先后待核中，两处从「另找出处」转为「已有同版对读线索」，未计为已证明的直接先后或交接。 [所据页段](docs/history_evidence/wanjialing_october/四处跨日交界史料对读-2026-12-06.md#回溯版-2326-区分-10-月-2-日的两类记载)

196 项回归通过。两版共 133 帧回放、等量只读预览、4 次独立进程恢复、2 次错版拒收，宽窄屏 4 组浏览器查阅无写请求。跨版本回归按各自封存条号回查同一文书与事件，不要求新文书插入后的行号相同。464 版封存和目标登记、137 次阶段引用连续性检查通过。43 个窗口绑定不变，其他 44 档续用独立核对过的回执，合计 773 帧、354 份文书、90 次独立进程恢复。未改用户存档或安装版，未运行模型和仿真。证据在 `.cache/qa/wanjialing-oct2-scope-20261206/`。

## 2026-12-06 会战窗口只读预览新版共引文书

会战窗口的「新版交界史料」支持直接打开已列共引文书的封存正文。请求核对窗口编号及版本、当前对照的史料版本及来源包摘要、文书编号及条号。非列表文书、旧对照或条号不符不返回正文。旧的绑定版条目预览继续使用独立入口。

43 个窗口版本逐项核对，17 处可读文书地址与各自封存包逐条一致，17 次错误文书编号均拒收。万家岭隔离浏览器在宽窄屏完成 3 组验收，含错号响应拒收与重试。新版 `2.3.26` 第 19 条可读，关上后仍可读绑定版 `2.3.3` 的原条目，版本选择始终不变。零写请求、未建立对局。197 项回归、20 项界面合同、前端类型检查和隔离生产构建通过。证据在 `.cache/qa/window-shared-edition-preview-20261206/`，未改档案、存档或安装版，未调用模型或仿真器。

## 2026-12-06 嘉陵江阆中至剑门关的日级出处

嘉陵江 `1.3.6` 补登记 3 月 31 日阆中与 4 月 2 日剑门关的两端查询。同日的阆中与剑阁不混用，前期渡江的两个时间重叠对仍留待核。新版仅增档案先后引用，共用原封存来源包，原帧、编制、战役设定、目标登记内容和窗口绑定不变。 [史料与范围](docs/嘉陵江阆中与剑门关日级先后复核-2026-12-06.md)

198 项回归通过。新旧两版共 36 帧回放和预览、4 次独立进程冷恢复、2 次错版拒收，宽窄屏 4 组浏览器验证无写请求。465 个版本封存与目标登记、138 次阶段引用连续性检查通过。43 个窗口原绑定和其他 44 档阶段审计不变。全目录复核覆盖 773 帧、354 份文书和 90 次独立进程恢复，其他档案沿用已重新核对的回执。阶段先后待核从 19 降至 18 项，未新增状态交接结论。证据见 `.cache/qa/jialing-langzhong-jianmen-20261206/`。未改已有对局和安装版，未调用模型或仿真器。

## 2026-12-06 阶段审计单列相互引用的日期异说

目录审计将相邻且日期范围重叠的两条原帧逐项核对。两条原帧须各为本阶段唯一一条，事件类别、具名单位和地点相同，且双方的日期异说按原词及精度互相引用，才从先后待核清单移到目录的并列日期栏。单向异说、地点或单位不符、已有反向先后引用等均不触发。该分类不裁定真实日期，也不作为交接证据。

45 档中仅车桥 `1.4.5` 的 3 月 6 日晨与 7 日撤离两条满足。先后待核 17 项，另有 1 项并列日期待辨，原有 18 项历史疑问没有销项。其他目录行、直接先后引用 CSV 和 43 个窗口绑定报告内容不变。199 项定向回归通过，反向引用拒绝另跑通过。报告与独立逐项核对见 `.cache/qa/cheqiao-reciprocal-dates-20261206/`。未改封存档案、用户存档或安装版，未调用模型或仿真器。

## 2026-12-06 徐州会战城内前段与兰陵的日级出处

徐州 `1.3.7` 为 3 月 24 至 28 日台儿庄城内与 4 月 1 日兰陵原帧补登记纪念馆综述的日期关联。同日兰陵和夜间城内是分列的两处记载，先后引用不证明接替。徐州会战初期至台儿庄前期仍待核。 [史料与范围](docs/徐州台儿庄城内与兰陵日级先后复核-2026-12-06.md)

200 项回归通过。新旧版共 28 帧回放和预览、4 次独立进程冷恢复、2 次错版拒收及宽窄屏 4 组浏览器复验，零写请求。466 个封存版和目标登记通过。其他 44 档和 43 个窗口绑定报告不变。全目录复核仍为 773 帧、354 份文书、90 次独立进程恢复。先后待核由 17 降至 16 项，另有 1 项并列日期待辨。摘要、原回执和截图位于 `.cache/qa/xuzhou-taierzhuang-lanling-20261206/`。未改已有对局或安装版，未启动模型或仿真器。

## 2026-12-06 第一次战役两水洞至云山及起时异说

第一次战役 `1.2.6` 依据大事记补登记 10 月 25 日两水洞和 11 月 1 日云山的日级先后。云山 16 时起的公开说法另列，原帧仍保留 17 时起的原有窗口。只补历史出处及另一说法，无新增状态接续证据。 [史料及口径](docs/第一次战役两水洞与云山时间口径复核-2026-12-06.md)

201 项回归通过。新旧两版共 16 帧回放及只读预览、4 次独立进程冷恢复、2 次错版拒收和 4 组宽窄屏验证通过。旧版无新链接或起时异说，浏览器零写请求。467 版封存和目标登记校验通过，43 个窗口绑定不变。其余 44 档沿用并核验既有回执，合计覆盖 773 帧、354 份文书、90 次独立进程恢复。还剩 15 项先后待核和 1 项并列日期待辨。证据见 `.cache/qa/kw01-liangshuidong-unsan-20261206/`。未改已有对局或安装版，未调用模型或仿真器。

## 2026-12-06 第五次战役雪马里与铁原原帧先后

`KW05-fifth/2.3.11` 为 4 月 25 日雪马里和 5 月 30 日铁原添加有出处的先后对读。5 月 28 日受命保留独立原帧。新出处不校定雪马里的具体时刻，不证明实际交接。 [史料与口径](docs/第五次战役雪马里与铁原阶段先后复核-2026-12-06.md)

新旧版共 60 帧、同数预览、4 次独立进程冷恢复、2 次错版拒收及宽窄屏 4 组浏览器复验通过。旧版不出现新版关联，浏览器零写请求。当前封存 468 版、331 份去重来源包，43 个窗口版本绑定不变。仅第五次战役重跑，另 44 档复核原回执后沿用，合计 773 帧、354 份文书、90 次独立进程恢复。证据见 `.cache/qa/fifth-snow-iron-archives-20261206/`。

## 2026-12-06 阶段先后审计识别原帧循环

全目录审计按同版的固定原帧条号核对明确登记的先后引用。如果原帧被一条或数条引用排在自己之前，报告列出互相矛盾的原帧和各边出处，写出 JSON 与所请求的 CSV 后返回非零。不合并同一阶段的不同原帧，也不把文书日期异说或窗口登记顺序用作先后引用。该规则不改变回放阅读或计算准入。

204 项相关回归通过，覆盖两节点互相指向、三节点成环、同阶段不同原帧不误报，以及存在矛盾时仍出具报告。45 档的 37 条明确先后引用中未发现循环。原先后待核清单仍为 14 项，另有 1 项并列日期待辨。90 组目录相邻条目仍未由档案先后证实状态交接。既有 CSV 和窗口报告逐字节不变，模型、仿真和既有存档未动。

## 2026-12-06 全部封存版本的目标资料接口验收

运行 `.packaging-venv/bin/python -B -m tools.qa.historical_objective_projection_audit --output <报告路径>`。它从档案定义和版本登记独立组装预期结果，然后请求真实本地应用的只读对照接口。只核对公开登记状态、版次、阶段名称与缺载说明，不读取目标正文。测试不启动监听端口或应用生命周期，不加载及保存用户会话。

45 档全部 468 个封存版本和 43 个窗口版本通过，共核对 4,104 次阶段状态。43 个替换绑定档案版次的窗口请求均被拒绝。第二次长沙大云山 `1.0.0` 仍显示明示缺载，`1.2.4` 独立显示已登记，旧版没有借用新版。另行运行目标覆盖审核，最新版同范围漏登为 0，铁原的 16 条旧版候选差异仍在全表中。206 项相关回归通过。这里只验证版次和资料显示，不改变计算准入。回执和复验日志见 `.cache/qa/objective-projection-all-editions-20261206/`。

## 2026-12-06 旧存档跨阶段核验门槛

旧存档交接审计核对两侧内嵌的档案编号、版次、定义摘要和阶段编号，不再仅凭阶段字符串判断两份记录的关系。使用 `--handoff-to <子局> --require-different-archive-phase` 时，必须是同一个封存定义内的两个不同阶段，且已保存的账目对照无误。报告仍写入标准输出，任何一项不通过时返回非零。同号不同版、不同档和内嵌档案缺载都有独立结果。这不证明历史上实际发生了接替。

两边同样缺失的账目不再算作已核实。空白装备条目、无有效数值的库存和缺少有效人数的记录列为不可核对，显式空装备列表与数值零仍区分。万家岭旧样本的 23 个身份、两处节点和仓库对照仍匹配，但两档登记同一阶段，严格模式正确拒绝。15 项旧存档及交接专项通过，原样本摘要保持。未重写存档、校验续跑或调用引擎。证据见 `.cache/qa/archive-handoff-evidence-20261206/`。

## 2026-12-06 直属名单复核的损坏版本隔离

在隔离副本中把旧版复核条目换成空值或列表，复现了全局格式检查导致同档新版意见也不可见的问题。只读查阅现在只校验登记总格式和当前所选档案及版本。所选版本损坏时保留封存名单、明确标记复核不可用，当前版分页令牌失效并提示重查。其他档案或版本损坏不会清空当前意见或作废其续页。严格发布检查仍核对全部条目，报出可定位的损坏版次。

隔离 HTTP 和原生只读查询已复验。全库 45 档、468 个封存版本逐版核对 1,914 条已登记意见及 3,440 条上级状态。最新各档 203 条上级记录中，85 条直属范围未知、118 条仅部分，0 条完整。186 条已有范围复核意见、17 条仍有出处待核，两套统计不互相替代。未改原资料、配置或对局，未调用模型或仿真器。证据见 `.cache/qa/parent-review-edition-isolation-20261206/`。

扩大回归的首轮 246 项中，唯一失败是铁原数字清单仍写死为原先 3 条。已将该断言改为按本版封存包逐项核对文书身份、指标、数值及统计范围，继续检查三条原始记录，不把后续补录误报为数据漂移。原失败用例及文书数字关联用例均已单独复跑通过，铁原 14 条数字的出处定位完整。最新损坏隔离相关 3 项也均单独通过，未把分批结果计为整套重跑。

## 2026-12-06 地域证据必须共享同一日期

只读回溯的地域对照现在要求原帧日期、所绑事件日期与文书所述日期至少共有一天，才会显示同源日期重叠。同一份跨日文书即使分别与两段相交，也不能把彼此不相交的原帧与事件记载判成同日。原有两项日期比较和文书出处仍可查阅，且无论日期是否一致，地点记载都不升级为实际阵位。

反例在修复前可复现。修复后不相交的合成样本保留地域关联，但不升级日期候选，真实有交集的对照仍可升级。13 项地域专项与另外 207 项历史回归通过。全库 45 档、468 个封存版本复核 414 项文书对照与 189 条具名地域线索，未发现本批既有记录因该规则而变化。回执见 `.cache/qa/history-place-shared-date-20261206/`。未改封存档案、配置或已有对局，未调用模型或仿真。

## 2026-12-06 第二次战役东西两线日期对读

`KW02-second/1.2.7` 在 11 月 29 日三所里和 30 日新兴里两个既有原帧之间补登记分段出处。引文只支持所选原帧的日级先后，不校定原帧具体钟点，也不表示两线停止、先后展开或发生实际接替。既有原帧、来源包、目标登记范围与 43 个窗口版本不变。 [史料复核](docs/第二次战役三所里与新兴里日期对读-2026-12-06.md)

208 项相关回归通过，两版共 18 帧回放、同数预览、4 次独立进程冷恢复、2 次错版拒收及 4 组宽窄屏查阅通过。只读浏览零写请求。469 个封存版本和目标登记校验通过，仍使用 331 份去重来源包。另 44 档沿用并复核原回执，合计 773 帧、354 份文书和 90 次独立进程恢复。全库阶段先后待核降为 13 项，另有 1 项并列日期待辨。复验回执在 `.cache/qa/kw02-cross-front-dates-20261206/`。

## 2026-12-06 湘江新圩与光华铺及时间线文案

`LM01-xiangjiang/1.7.8` 为 28 日新圩和 28 日光华铺前期两条原帧分别增加到 30 日上午光华铺的出处入口。30 日傍晚新圩接令保留独立，不写为上午已完成接替。条目名称改用「较早记载／较晚记载」，窄屏将日期按钮和阶段出处分行显示。 [史料复核](docs/湘江新圩与光华铺日期对读-2026-12-06.md)

209 项相关回归及前端类型检查、隔离构建通过。两版共 66 帧回放和同数预览、4 次独立进程冷恢复、2 次错版拒收通过。浏览器在 390 和 1440 像素核对新旧版、双向跳转与原位返回，零写请求。470 个封存版本与目标登记核对通过，来源包仍为 331 份。43 个窗口绑定原样，其余 44 档沿用并核验既有回执，合计覆盖 773 帧、354 份文书及 90 次独立进程恢复。全库先后待核 12 项，另有 1 项日期异说待辨。证据见 `.cache/qa/xiangjiang-xinxu-guanghuapu-20261206/`。

## 2026-12-06 封存目录完整性校验

来源封存与目标出处检查都拒绝目录外的档案编号，包括只有空版本表的索引项。来源封存还会拒绝目录已有编号、但没有初态定义文件的档案。这些情况不再被略过并生成一个看似通过的校验总数。错误指出具体档案，既有来源包和旧版读档逻辑不改。

隔离反例覆盖空的目录外索引、带版本的目录外索引、整档缺少定义，以及原有的缺封存或错版。失败时不生成新来源包、不覆盖索引。29 项版本与目标出处回归通过。实仓复核 45 档、470 个封存版本、331 份去重来源包，470 个目标出处版本通过。证据见 `.cache/qa/archive-catalogue-integrity-20261206/`。

## 2026-12-06 待核清单逐条核对封存原帧日期

先后待核 CSV 现在同时报告阶段范围和固定原帧日期组合。每个正向日期候选保留两端条号，日期解析与正式史料关联校验一致。阶段整体日期可顺排但原帧反向、同日或不可比时，工具不会把前者当成已经可对读的原帧。候选本身仍不代表已找到直接出处。

210 项相关回归通过。全目录 12 项待核共检查 83 个原帧组合，得到 36 个正向、2 个反向、3 个同日或重叠和 42 个不可比。8 项至少有一个日期正向的组合，另 4 项没有。目录报告、正式先后 CSV 和 43 个窗口绑定报告均逐字节不变，1 项日期异说仍单列。未修改封存档案或对局。证据见 `.cache/qa/archive-frame-date-queue-20261206/`。

## 2026-12-06 平型关前期原帧的日级出处

`AJ03-pingxingguan/1.1.7` 把 23 日两条记事、24 日勘察分别与 25 日乔沟原帧对读。24 日午夜至次日拂晓前仍为独立的跨日记录，原复核意见按新版摘要登记，未被改为纯 24 日。三组链接只证明回顾所述的日级先后，不表示部队状态接替。 [史料复核](docs/平型关23至25日原帧日期复核-2026-12-06.md)

211 项回归通过。新旧版合计 36 帧回放和预览、4 次独立进程恢复、2 次错版拒收及宽窄屏 4 组核对通过，跨日复核在两版均可查阅，浏览器零写请求。471 个封存版本和目标资料通过，331 份去重来源包、43 个窗口绑定原样。另 44 档沿用并核验旧回执，合计 773 帧、354 份文书及 90 次独立进程恢复。还有 11 项先后待核和 1 项日期异说待辨。证据见 `.cache/qa/pingxingguan-preparation-dates-20261206/`。

## 2026-12-06 待核清单区分异源对读和同源出处

阶段交界的离线清单保留文书对应的原帧条号、关联性质及同源地址。同源对读要求同一组日期可顺排的原帧真正共享可定位出处。异源对照、未参与该日期组合的其他原帧，以及同一文书内没有共同地址的链接，不会给待核项提高对读优先级。未变更回溯或窗口的展示接口。

212 项组合回归及 1 项独立封存样本回归通过。45 档复核后，万家岭两组和武汉一组改列「另查直接出处」，其余 8 组仍先核日期或范围，1 项日期异说继续单列。正式 43 条先后记录和 43 个窗口绑定报告与前批逐字节相同。没有新增阶段先后或状态交接证据。复验见 `.cache/qa/archive-context-role-queue-20261206/`。 [待核清单口径](docs/全目录阶段交界证据与补核顺序-2026-12-06.md#共同文书不一定是共同出处)

## 2026-12-06 嘉陵江鸳溪口与阆中的日级出处

`LM10-jialing/1.3.7` 只追加 3 月 29 日鸳溪口与 31 日阆中两条原帧的双向出处。阶段日期仍重叠，未把阆中记事代作涧溪口渡江时刻，也未登记塔子山与鸳溪口的整体先后。原帧、来源包和旧版登记内容保持不变。 [史料复核](docs/嘉陵江阆中与剑门关日级先后复核-2026-12-06.md#137-鸳溪口与阆中的两条日期记载)

214 项相关回归通过。新旧两版共 36 帧回放与同数只读预览、4 次独立进程恢复、2 次错版拒收及宽窄屏 4 组查阅通过，浏览器零写请求。472 个封存版本和目标出处绑定通过，来源包仍为 331 份。此前登记和其余 44 档的交界审计不变，43 个窗口报告逐字节相同。全库有 44 条先后引用，剩 10 项待核及 1 项日期异说。以上不证明状态交接，未调用模型或仿真。证据见 `.cache/qa/jialing-yuankou-langzhong-20261206/`。

## 2026-12-06 独树镇午后与夜间的史料精度

红二十五军长征 `LM09-red25/1.6.9` 新增两份只读文书，分别保留刊载日与原文所述的钟点及时段。从两条既有原帧均可打开同文与异源对照。13 时与 14 点对应不同事项，夜间两条记述保留相对原词，不补起止钟点。没有改写原帧或增加小时级先后引用。 [两篇回顾与范围](docs/独树镇午后与夜间记述对读-2026-12-06.md)

215 项相关回归通过。两版共 38 帧回放及同数预览、4 次独立进程恢复、2 次错版拒收和 4 组宽窄屏对读通过，浏览器零写请求。全库 473 个封存版本、332 份去重来源包，473 个目标出处绑定校验通过。另 44 档的交界审计未变，43 个窗口报告逐字节相同，仍有 10 项先后待核及 1 项日期异说。测试未调用模型或仿真，回执见 `.cache/qa/dushu-source-times-20261206/`。

## 2026-12-06 回溯日期旁的史料时间原词

史料阅读页明确标记「档案条目精度」。有关联文书的所述时间原词、且对应记录没有可登记日界时，本帧日期下显示不能用该记述校定起止钟点的提示。展开可核原词、关系说明和同版文书。只使用当前帧返回且按文书编号与条号匹配的日期对照。缺失、错配、计划和已有日期范围的条目不会生成该提示。未修改档案或接口。

前端类型检查、隔离构建和 21 项界面契约通过。独树镇两版在 390、1440 像素各查阅一遍。新版可区分两篇文书、从键盘进入文书后返回原搜索结果。旧版和日期摘要错配的反例均不误显示。浏览器无写请求、页面错误或横向溢出，隔离检查点逐字节未变。证据见 `.cache/qa/archive-time-precision-panel-20261206/`。未替换安装版。

## 2026-12-06 徐州年初命令与会战分期对读

徐州 `AJ04-xuzhou/1.3.8` 增加两份只读文书。2 月 10 日关于孙桐萱所部的指令与 2 月 6 日面向三部的命令区分。论文采用的不同会战分期可独立查阅，不替换 3 月 24 日至 28 日的台儿庄城内原帧。新增文书会改变新版后续条号，关联按各自封存版的原帧定位，既有史料内容和顺序保留。年初与城内段仍列待核，不增加先后或交接记录。 [史料与范围](docs/徐州台儿庄城内与兰陵日级先后复核-2026-12-06.md)

216 项相关回归通过。两版共 30 帧回放与同数预览、4 次独立进程恢复、2 次错版拒收和 4 组宽窄屏查阅通过，浏览器零写请求。474 个封存版本、333 份去重来源包，474 个目标出处绑定通过。其他 44 档交界结论保持，43 个窗口绑定报告逐字节相同。未调用模型或仿真，未动旧对局。证据见 `.cache/qa/xuzhou-opening-dates-20261206/`。

## 2026-12-06 新增旁证不豁免原先后引用

在隔离副本中给原帧增加无关引用，同时移除一条原先后出处，旧门禁会把整个原帧判成证据变化并接受候选。现按该关联实际使用的出处比较。新增无关引用不使原依据失效，真实修改原引用页段或原帧内容仍单列。隔离复验在补回被删出处前拒收，旧索引和来源包内容保持。补回后能封存仍含新增旁证的候选版本。

232 项组合回归及单独复跑的最终封存反例通过。45 档、474 个封存版验证通过，151 次先后出处跨版对比均保留，其中 55 次两端条号至少一端发生移动。徐州 `1.3.7` 至 `1.3.8` 原帧由第 9、11 条移至第 11、13 条，原出处和关系仍各按本版准确定位。目录和两份先后 CSV 与上次逐字节相同。回执见 `.cache/qa/phase-link-citation-isolation-20261206/`。未改封存档案或窗口，也未调用引擎。

## 2026-12-06 全封存版本的史料先后引用读回

`python -B -m tools.qa.history_chronology_projection_audit --output <报告路径>` 从每个封存版的关系登记独立构建双向引用，分别核对封存索引、只读预览及事件检索。逐帧扫描非预期引用，另外查阅在其他版本中成为引用端点的原帧，验证本版未登记时不会借用后来版本。同一来源包复用时仍按各自的合成摘要和登记处理。

45 档 474 版全部通过。扫描 7,701 帧索引，核对 194 条版本内先后登记的 388 个方向。两种读回入口覆盖 318 个有引用端点和 844 个该版无引用端点，快照及游标不变。53 项组合回归、最终 6 项专项通过，覆盖错条号、错方向、缺出处、误挂非端点及旧版误读新版。另有固定史料检索包装层拒绝在开放模式读这些关系的样例。全量两次结果逐字节相同，见 `.cache/qa/archive-chronology-projections-20261206/final-receipt.json`。仅验证史料查阅，不认证状态交接或执行。

## 2026-12-06 嘉陵江红88师出处与日期精度

`LM10-jialing/1.3.8` 可从编制复核打开两条同版文书。两条的成文日期均为 1945 年 2 月 1 日，但未载钟点。测试分开校验归档日期、显示精度和正文所述日期，确认“后来”“第二天”不自动换算为确定日期。三月记述只到师级，不能据后段团号补写首批名单。 [史料与范围](docs/嘉陵江红88师编成与首批番号复核-2026-12-06.md)

修正日期断言后，34 项阶段边界回归及 3 项长沙档案和目标出处隔离专项通过。新旧两版共 38 帧完整只读回放和同数预览、4 次独立进程冷恢复、双向错版隔离及 4 组宽窄屏查阅通过。独立核对两版均有 3 条原先后登记，在封存索引、预览及事件检索中保留 6 个方向。全库 475 个封存版本、334 份去重来源包，475 个版本的目标出处绑定校验通过。此前 474 个版本的绑定不变，43 个窗口的审计报告逐字节相同，17 项编制出处待核不变。该验收不涉及实际阶段接续，未运行模型或仿真。回执见 `.cache/qa/jialing-roster-li-tianhuan-20261206/` 及 `.cache/qa/jialing-roster-date-contract-20261206/`。

## 2026-12-06 待核先后线索的原帧与页段导出

目录待核 CSV 新增 `forward_source_leads`，逐条输出命中的原帧、关联文书编号、原始网址和页段。测试覆盖原帧直接共引、共引同一文书、不同文书出自同一 PDF、日期范围重叠，以及同一 PDF 上未被相应原帧引用的其他页段。异源比较仍可查，但不计作命中。旧测试先复现导出列缺失，再以修复后的 34 项边界回归验证。[待核清单字段说明](docs/全目录阶段交界证据与补核顺序-2026-12-06.md#按原帧和页段定位同源线索)

实仓复跑 45 档。10 条待核中，3 条另查直接出处，7 条先核日期或范围，另有 1 条并列日期异说。5 条可查上下文，但没有一条达到严格同源线索的条件。与前次独立对照，44 条已登记先后关系的内容及 10 个待核范围不变，43 个窗口版本的 JSON 报告逐字节相同。此修改不写源档案、不执行推演。证据见 `.cache/qa/archive-forward-source-leads-20261206/`。

## 2026-12-06 徐州史稿目录与卷件日期分列

`AJ04-xuzhou/1.3.9` 补入五战区五卷史稿目录、2 月 3 日的后出综述及 3 月 28 日来电题录。目录按封面年月暂编的起迄及卷件日期均不登记为事项日期。全文检索及日期角色检索核对原帧只接受同版对照，卷件的相关地点不被当作正文事项的发生地。三条均以异源对读登记，不替代 2 月 6 日和 3 月 24 日至 28 日的原帧。 [新增出处与范围](docs/徐州台儿庄城内与兰陵日级先后复核-2026-12-06.md#139-目录日期命令记述和卷件范围)

35 项阶段边界回归及最终日期角色专项通过。两版共 35 帧回放和同数预览、4 次独立进程冷恢复、2 次错版预览拒收。45 档现有 476 个封存版本、335 份去重来源包，476 个版本的目标出处绑定通过。另 44 档报告不变，43 个窗口版本逐字节相同，44 条先后登记与 10 项待核保留。未运行模型或仿真，未改旧对局。回执见 `.cache/qa/xuzhou-archival-finding-aids-20261206/`。

## 2026-12-06 车桥同期文书区分双方撤离范围

`AJ17-cheqiao/1.4.6` 补入 3 月 8 日电报影像、师团两级同期详报刊本及 1976 年转寄信与整理稿对读。电报所述 6 日拂晓前为新四军转移，师级详报另合记 7 日晚多个据点的日伪军撤退。证据仍不支持把其中任一条当作车桥日军余部的精确撤出时刻。两个互引异文保留，同版附加文书只作对读。 [原页与口径](docs/车桥撤离日期与同期文书复核-2026-12-06.md)

36 项阶段边界回归通过。两版共 28 帧只读回放与同数预览、4 次独立进程冷恢复、两次错版预览拒收。另 44 档不变，43 个窗口、44 条直接先后关系及 10 项待核表的报告逐字节相同。车桥仍为单列的日期异说，编制与阶段均未改。全库 477 个封存版本、336 个去重来源包，477 个版本的目标出处绑定通过。未运行模型或仿真，未修改旧对局。证据见 `.cache/qa/cheqiao-telegram-witness-20261206/`。

## 2026-12-07 车桥友邻计划团号与第20团后出线索

`AJ17-cheqiao/1.4.7` 新核到同期详报「作战计划」段具名第三师第七旅第 19、20 团，另收两篇不同作者对第三师、第七旅的回忆。`1.4.8` 再补两份后出材料，明确区分第 20 团参与朱圩子的具名线索与 2 月 7 日的大顺集记述。朱圩子在不同材料中的日级记述及未载日期分别保留，不填第 19 团实际到场或完整直属名单。 [资料及范围](docs/车桥北侧友邻与第七旅团号复核-2026-12-06.md#147-核得同期计划的两个团号)

39 项阶段边界及只读编制接口回归通过。`1.4.8` 与 `1.4.7` 共 40 帧固定回放与等量预览、4 次独立进程冷恢复及双向错版拒收。浏览器在 390 和 1440 像素分别核对 `1.4.6` 与 `1.4.8` 的编制复核按钮、三份文书的日期口径及返回已保存位置，零 API 写请求，临时存档不变。此前绑定原样，43 个窗口、44 条先后关系和 10 项待核的报告逐字节相同，编制出处待核仍为 17 项。全库现有 479 个封存版本、338 份去重来源包，479 个版本的目标出处绑定通过。未运行模型或仿真。证据见 `.cache/qa/cheqiao-twentieth-regiment-evidence-20261207/`。

## 2026-12-07 全版本编制复核与文书入口验收

全库 45 档、479 个封存版本全部通过。逐版从原始复核登记核对前端所用接口的数据和只读编制详情，累计有 1,961 条按版登记的复核意见、1,526 次无复核意见的上级条目核对、474 条附带文书引用及 316 次去重后的文书预览。没有孤立版次登记。引用须进入同版唯一条号，文书编号、题名、链接及页段定位均与登记一致。上述数值按档案版次计数，不是现行名单或不同文书总数。

新增 6 个用例。其中旧版混入后补文书、同编号但错页、封存缺文书、编制观察漏意见均会被检出。乌江 1.1.3 与 1.1.4 共用同一来源包，仍按各自版次显示复核。29 项相关回归通过。报告见 `.cache/qa/archive-parent-projections-20261207/all-editions.json`，复验入口见 [QA 指南](tools/qa/README.md#full-catalogue-archival-acceptance)。不计作全目录浏览器实测、完整编制定案或阶段状态续接。没有调用模型或仿真，没有改写封存档案和既有对局。

## 2026-12-07 武汉潢川电稿影像与周刊刊期

武汉 `1.6.22` 补两份只读文书。9 月 22 日电稿的拟稿日期、正文所述 16 日和待核的任务截止分列。9 月 28 日周刊的 17 日潢川及 19 日沙窝记事可按各自日期检索，不把刊日当记事日期。原帧、编制、目标、44 条先后引用和 43 个窗口版本绑定保持。10 项先后待核及单列日期异说未关闭。 [影像和资料范围](docs/武汉会战潢川电稿与同期刊物对读-2026-12-07.md)

48 项相关回归及 480 个档案版本的目标出处绑定校验通过。两版分别为 70 和 68 帧，合计 138 次同版预览与四次独立进程冷恢复，双向错版拒收。两版未调用模型或仿真，运行记录见 `.cache/qa/wuhan-huangchuan-telegram-20261207/replay/`。

## 2026-12-07 全目录文书日期独立核验

从封存文书和已登记日期生成独立预期，不把两个展示路径返回相同当作覆盖正确。45 个当前档案全部通过，核对 374 份文书、223 条所述日期、33 条缺载日期及 1,184 次日期检索。23 项相关回归通过，覆盖新版日期误入旧版、两个路径共同掉项、刊日与所述日期混用、日期范围边界及月级精度。结果在 `.cache/qa/archive-document-date-audit-20261207/latest.json`。 [复验方法](tools/qa/README.md#full-catalogue-archival-acceptance)

## 2026-12-07 AppImage 固定史料交付阻断

使用现有 `3.7.6-beta.1` AppImage 原载荷启动，隔离配置下两次桌面启动与后端退出均通过。回溯配置的武汉只列到 `1.4.0`，纯史料入口、对应后端契约和封存档案索引均缺失。固定史料的保存、恢复和末帧流程不能从该包验证。没有替换本机安装、没有启动模型或仿真。 [产物验收明细](docs/Linux安装产物固定史料验收-2026-12-07.md)

## 历史基线（2026-11-19）

当前源码全量离线门禁为 **233组、2630个 unittest cases、0失败/跳过**。前端独立依赖的 `npm run typecheck` 与 `npm run build`、根目录 Worker `npm run typecheck` 与 Wrangler dry-run、周期性前端探针均通过。铁原阻击战 `KW05-fifth/1.3.0` 已完成9实体 Native 单回合、48小时连续 Native 回合和一回合真实 DSH→AFSIM 规划。上述证据验证代码链路、版本关系、回执和账本连续性，不代表45场历史档案已经完成逐单位兵力、装备、阵位、道路、工事或历史战损标定；发布状态仍为 `teaching_internal_only`。最新证据见[自动交接快照](docs/交接记录/自动交接-2026-11-19-024620.md)和[智能体前后端上线审计](docs/智能体前后端上线审计-2026-11-18.md)。

## 2026-11-06/07 分时联络恢复候选（E48，未发布）

源码`268b93d743de4132`：新25项、既有150项；全量227/227组、2647项unittest、0失败/跳过，1688输入与21保护项保持。主机重启前151组、后续同源码76组分批完成，不代表无中断长稳。58次实际Native覆盖一小时多粒度、350秒等待、取消改令、射击延迟、封顶、受损失能、24小时和22单位静态控制；浮点依原1e-6容差逐字段核对，原误用精确比较失败保留。58份公开输出完整重读，39程序重建字节一致，均不增加执行数。

另4次实际Native确认持续射击缺口：15分钟交付并发射5次，三轮5分钟重新下令均未交付。新合同尚未替换根运行/安装/发布版；前端长载荷、统一C2与移动交战组合、纯DSH、阶段及270格继续未通过。详见[E48](docs/分时联络恢复与持续指挥原生核验-E48-2026-11-06.md)及[E49](docs/持续作战命令与统一指挥等待改造-E49-2026-11-07.md)。

## 2026-11-06 正式工程状态与改令停工（E44/E46，隔离分支）

最终源码`f8c97248ea0ab5ba`全量225/225组、2622项unittest、0失败/跳过；1679个冻结输入、21个原用户保护项内容及元数据保持。新增工程状态/绑定/观察36项及控制生命周期6项均已计入总数。原默认程序字节相同，新版本劳动保障兼容3份旧真实回执，12例篡改拒收。见[E44](docs/共享工程正式状态与跨轮继承候选核验-E44-2026-11-06.md)及[E46](docs/工程改令停工与时间切分原生核验-E46-2026-11-06.md)。

E46另29次真实Native通过，覆盖取消/改令/停止重启/转射击10次、同一小时60/15/5分钟17次、最后人员失能及续轮2次。固定地点单根、3实体的软件专项不能替代22/79实体、成对混根分合兵、阶段和完整历史验收；前端持续施工菜单尚未验收，候选未安装或上传。

另3次真实Native发现[E47联络恢复时间差异](docs/联络恢复连续时间合同与真实反例-E47-2026-11-06.md)：同一小时单轮20→45、两轮20→70。E44两次真实模型解释仍有事实反例。以上失败保留，R02及45×3×2全270格继续未通过。


## 2026-11-06 劳动疲劳、口粮与共享仓储（E43，完整效果仍关闭）

新10项及工程事件11项合入后通过；9次真实Native覆盖劳动/停工/封顶、人数口粮、饥饿和实际交战，15922项公开回执核对及正常共享仓储63项通过。默认程序字节相同，旧19帧4917项兼容重读通过。均为显式QA估计，不是完整历史或跨阶段验收；全量须另看本轮冻结记录。E42先前终态219组2570项、0失败/跳过、25798输入保持已关闭，不能套用到新快照。见[程序、反例、来源及剩余要求](docs/共享施工劳动消耗与原生保障核验-E43-2026-11-06.md)。


## 2026-11-06 共享施工接入事件时钟（E42，未开放完整提交）

新11项回归通过，先行16组169项相关检查通过；新旧批次有重叠。最终19次真实Native验证整段60分钟/4×15分钟/12×5分钟的工程状态及材料一致，实际交战导致6000→5802可用人员并降低后续施工。第180秒QA材料事件只支持后420秒工作，不冒称自动仓储供料；独立公开程序/原始回执重读4917项通过，不增加实际执行次数。当前仍拒绝完整效果提交、战役成对工事和多根施工；非零劳动疲劳、额外粮耗及分合兵/阶段/DSH尚待整合。本轮全量成绩须另看冻结门禁结果，不能借用E40。原安装包、7存档及配置不变。详见[修改、真实验证与剩余工作](docs/共享施工事件时钟接入与原生核验-E42-2026-11-06.md)。


## 2026-11-06 共享施工合同与Native区间组件（E41，未接公开流程）

新合同10项、原生边界6项及旧组件24项定向检查通过；新16项也通过Python 3.10标准库运行，不重复计数。隔离候选24次Native/172项核对，源码接口另2次成功、1次错误材料绑定拒收。60/15/5分钟仅证明本组件工作和物料账，疲劳粮耗、事件时序、分合兵/阶段、DSH及整场仍待接入。未开放新配置，也未把下面E40的216/2543套用为本新增源码的全量成绩。见[范围、反例及后续检测](docs/共享施工预付合同与原生区间绑定-E41-2026-11-06.md)。

## 2026-11-06 万家岭开局指挥与自然语言读取（E40）

冻结源码`b9dc25fdbc98285a`最终216组2543项通过，0失败/跳过；25791份输入保持。新来源1.7.0与15时开局窗口已注册，真实DSH新生成22单位，5单位地图指挥、抽调4+1、12模拟小时及冷恢复通过；两次实际Native只读对照和两次原生只读DSH查询另有证据。全局自然语言改为既有Native读取，身份/菜单段减少95.09%；实际前端全局12项、单单位地图11项通过，确认前不修改世界。两次中止门禁及QA错误保留，不冒称首次全绿。详见[本轮实测与边界](docs/万家岭15时开局指挥与整链核验-E40-2026-11-06.md)。本轮未替换安装版或上传；完整历史、R02及270格仍未接纳。后续共享施工候选单独验证，不借此成绩声明完整接入。

## 2026-11-06 本机3.7.5与范围/地图修复（E39）

最终同源码215组2530项通过，0失败/跳过，25785份冻结输入未变。56项范围/异步重试、46项SVG焦点样式、真实DSH新建22单位、4轮24模拟小时局部目标终局及1032项核账、冷恢复/原生会话绑定、两次实际Native只读对照、独立安装候选待命及正常用户目录界面/菜单/图标分别有证据。本机已更新，原7存档和加密配置保持；旧服务保留，不上传。完整历史、历史效能及270格仍未接纳。详见[实测、失败记录与范围](docs/会战范围选择与本机更新-E39-2026-11-06.md)。各专项不重复计入全量成绩。

## 2026-11-06 会战窗口开局指挥专项（E38）

新窗口显式绑定起始来源阶段的指挥关系；旧窗口与已保存对局保持原契约。冻结源码全量214组、2527项通过，0失败/跳过、25780份输入保持；另有2次真实DSH只读核验和8单位真实AFSIM待命/集团军移动对照，包含冷恢复与临时抽调。尚未据此更新安装版或宣称完整历史会战通过，详见[本轮范围与异常记录](docs/会战窗口开局指挥与真实引擎核验-E38-2026-11-06.md)。

## 2026-11-06 本机3.7.4验收

冻结核心全量212组、2518项通过；随后独立启动器修复的相关71项通过。真实万家岭22单位候选完成24模拟小时；正式安装版完成含冷恢复及兵团下令的12模拟小时。79单位QA仅验规模与时钟。完整历史会战和270格仍未接纳，详见[范围与实际失败记录](docs/本地3.7.4更新与会战验收-E37-2026-11-06.md)。

## 定时微升燃油与原生唤醒基础（E26，2026-11-05）

[本轮记录](docs/定时微升燃油收支与原生唤醒验收-E26-2026-11-05.md)，源码`f09baa36554e948a`。新增显式`timed-microfuel-1`时序收支：先扣此前机动/运输消耗，再入到货，逐事件保留微升余量并与累计账交叉核对。Native刷新速度与安排下一回调分开，支持55秒到货唤醒而不重复60秒反馈。默认编译输出保持。

9项新增TDD及73项相关检查通过；5次最终真实AFSIM（各3实体）、203项独立核对通过。低油50秒停步、55秒恢复，等待75秒／已到达／在途失能不被错误唤醒；300秒到货不支付此前路程。另56份E25默认实际程序与当前编译逐字节一致，13,985项旧回执核对通过，不计为新增运行。

本轮新源码全量门禁200/200组、2370项、0失败/跳过，分组耗时合计1270.16秒；25465份冻结输入保持，新增9项已计入总数。上述试验由显式100升Native测试油池供给，是组件验证；现有定时配送器、粮秣结算、DSH声明、正常队列与前端尚未接通。公共新版本门控保持关闭，R02及全270格未通过，原配置/对局保持，未安装上传。

## 连续机动分时耗粮与疲劳下限（E25，2026-11-05）

[本轮记录](docs/连续机动分时耗粮与疲劳下限验收-E25-2026-11-05.md)，源码`4ab13605b93b6d0d`。实际运动/休整时段复用原有耗粮与非战斗减员规则，共享Native微升燃油精度账和疲劳下限；人员口粮按当时可用人数计算。修复零时间重复终点采样仍增加路程的问题，不放宽阈值。新增6项TDD、73项相关检查通过。

最终56次真实AFSIM：5类专项及22单位3类控制/60-15-5分钟同小时51帧；56份程序与当前编译逐字节一致，13,986项独立核账通过。132组单位末态比较通过，终点最大差0.0122米；分类人员装备、粮弹、缺粮债、微升库存保持对应范围一致，疲劳按实际路径与舍入界限核对。

本轮新源码全量门禁199/199组、2361项、0失败/跳过，分组耗时合计1271.34秒；25463份冻结输入保持，新增6项已计入总数。22单位试验明确清空仓库以隔离旧按回合补给，不是定时配送/完整世界通过，也未标定史实效能。正常持续队列、DSH效果、到场渡运、分合跨阶段和前端仍待整链；公共新版本门控保持关闭，R02及全270格未通过。原配置/对局保持，未安装上传。

## 连续机动主动补给与燃油总账（E24，2026-11-05）

[本轮记录](docs/连续机动主动补给与燃油总账验收-E24-2026-11-05.md)，源码`702cab94fde2aff0`。接通原有主动补给入账及仓库支付车队耗油，分别记录到货/行军/单位运输/仓库运输，核对两阵营单位与仓库燃油总账。新增5项TDD及99项相关检查通过；4次真实Native和147项独立核对通过，旧共享实际回执3份仍可解码。

本轮新源码全量门禁198/198组、2355项、0失败/跳过，分组耗时合计1270.76秒；25461份冻结输入保持，新增5项已计入总数。当前仍是按回合、轮末补给；定时保障、实际时段耗粮及完整DSH/队列/生命周期/前端未验，公共新版本门控保持关闭，R02及全270格仍未通过。原配置/对局保持，未安装上传。

## 连续机动聚合绑定（E23，2026-11-05）

[本轮记录](docs/连续机动整局绑定与车队燃油验收-E23-2026-11-05.md)，源码`63eaa49257a9c74b`。共享Native运动接入聚合编译、回执与隔离候选，车队耗油另计但共用微升库存。9项新增TDD通过；37项连续机动与57项旧版专项通过。3次真实Native、106项原始证据核对通过，持续两轮等待30秒→0，人员及库存连续。

本轮新源码全量门禁197/197组、2350项、0失败/跳过，分组耗时合计1269.1秒；25460份冻结输入保持，新增9项已计入总数。公共新版本执行门控仍关闭；定时保障/耗粮、渡运/到场、活动分合跨阶段、DSH效果和正常前端仍待整链验收。全45场270格与R02保持未通过，旧默认、配置和对局保持，未安装上传。

## 原生连续机动组件与地速继承（E22，2026-11-05）

[本轮记录](docs/原生连续机动组件与地速继承验收-E22-2026-11-05.md)，源码`7b727cab28f990cc`。最终离线196/196组、2341项、0失败/跳过，分组耗时合计1265.28秒；25,459份输入冻结一致，新增12项包含于总数。

最终68次真实Native、每次3实体、4种控制的60/15/5分钟同小时对照完成，740项独立核对通过；68份实际程序与当前编译逐字节一致。保留实际地速后终点最大差约3毫米；微升库存、一次等待、提前到达和原地目标通过组件检查。

本轮无交战、压制初值0，参数是QA估计；不是22实体完整世界或历史效能验证。Native/DSH整局新版本执行门控仍关闭，补给、战损、在途/分合兵、模型声明效果与前端链路尚须接入，R02及全45场270格未签结。原配置与对局保持，未安装上传。

## 连续机动精度与继承准备（E21，2026-11-05）

[本轮记录](docs/连续机动精度与继承合同-E21-2026-11-05.md)，源码`c262ee2f8a958dc6`；最终离线195/195组、2329项、0失败/跳过，分组耗时合计1262.33秒。25,457份输入冻结核对一致，新增16项已包含于总数。

显式`movement-feedback-2`目前仅准备疲劳/燃油精度状态，分合兵守恒、JSON往返与阶段继承通过对应测试；Native与DSH执行入口明确拒绝准备版本，前端不提供选项，旧局和默认规则不迁移。5次真实Native接口试验保留2种失败调用方式，3种调用方式通过；试验中的定时暂停加重复恢复异常不是现有普通机动缺陷的证明。

R02完整世界收敛仍阻断；持续等待、微升物资收支、实际机动/休整耗粮、真实冷恢复、双路径和前端整链尚须接通与验收。全45场270格未完成，原7个在线对局及保护文件保持，未安装上传。

## 前次实测：完整世界步长诊断（E20，2026-11-05）

[实际对照](docs/完整世界步长与保障模式实测-E20-2026-11-05.md)：102次真实AFSIM、每次22实体，60/15/5分钟推进同一小时；2688项独立核账，不加入单元测试总数。旧窗口按时耗粮不等于定时配送；复用已有定时保障后，两类待命末态一致，机动仍有74个投影路径差异。机动段命令按同目标重建，完整持续队列与完整世界收敛仍未通过。

没有修改业务规则、默认配置或已有局；同源码最后离线回归仍为下方E19的194组/2313项。本轮SDK和测试进程已结束，262保护元数据保持，未安装上传。后续先按TDD明确连续机动时钟与状态继承，不另建Python物理内核；史料标定与270格验收保持开放。

## 当前增量：部分投入、日期回放与真实DSH核验（E19，2026-11-05）

[本轮记录](docs/部分部队史料关联与日期回放验收-E19-2026-11-05.md)，运行时源码`adc09aa11bbf67cb`。最终194/194组、2313项、0失败、0跳过；分组耗时合计1258.82秒。25,455份冻结输入的内容、大小及mtime在门禁期间保持。18项新增TDD已计入总数；相关13组171项不另累计。

万家岭1.6／武汉1.3新增10条第90师局部行动，`unit_scopes`区分全建制、部分部队与关联参考；窗口绑定新版本，旧演员、估计参数与默认保持。新版本显式按已记日期分组，修正跨方向资料倒序；不补造钟点、人数或阵位，旧冻结包不迁移。当前45场65份来源版本，134个最新阶段，不代表全部可计算。

正常前端从零走完37帧、36次真实DSH推进，39参考身份和未知状态保持；14项独立核对、宽窄屏及新PID恢复6项通过。公开进度显示DSH自行compact后续接。另一次真实AFSIM装载22实体、一小时待命、16项身份／时钟／粮弹核账通过，数值仍为显式估计。真实问答核心范围解释正确，但将前一轮检索称本轮检索，调用归因仍未通过。

本轮原19478后端及SDK异常退出，原因未明，未重启；2份原检查点保全。仍在线的原19458为7局，19489页面保持；不能称原两个后端一直在线。262保护元数据、19旧局及原22终局保持，测试专用服务已关闭，未安装上传。完整会战、历史标定、全世界收敛、长稳及270格仍未验收。

## 前次增量：连续压制、首轮字段与真实双路径验收（E18，2026-11-05）

[验收记录](docs/AFSIM连续压制与双路径验收-E18-2026-11-05.md)，运行时源码`34aa85eed240e02d`。最终**193/193组、2295项、0失败、0跳过**，分组耗时合计1254.77秒；607份冻结输入内容、大小及mtime保持，离线无真实模型调用。20项TDD已计入总门禁。

显式`live-footprint-density-2`选择聚合2.6/rev5，固定时间压制余量跨轮继承；新初态补零，目标/机动及分合兵读取完整值，旧局与默认不自动迁移。38次实际Native时间对照、2888项独立核账，以及4次最终初态复验通过；当前95份WSF与实际执行脚本逐字节一致，其中含51份保留旧物理反例。

正常前端经现有DSH技能生成207.589秒并装载；实际取消暴露首轮白名单漏登，TDD修复后新PID冷恢复原QA局，三轮真实DSH完成5/10/15分钟，压制78⅓→76⅔→75，各单位累计耗粮1；129项独立核对通过。模型自行修正食物及情报候选，宿主不代填。三个人工待命命令不证明单位角色自主会战。新构建与1440/390实际浏览器检查通过。

另清理3个闲置静态页；原两后端及9局、262保护元数据、19关闭旧局、原22单位终局、AGENTS保持。本轮原19489静态前端曾离线、原因未明，已恢复同一缓存目录与端口；记录首次保护检查失败，不认证无中断稳定性。测试专用API/UI/SDK均已关闭；原后端未重启，未安装上传。

R02完整世界收敛、R03同日历史标定、完整会战/阶段/地形/48小时/故障/解释/交付仍未验收，270格0完整通过。[新增第90师核读](docs/万家岭第90师分时史料核读-2026-11-05.md)仅来源候选，不把10月下旬部署补入10月6日初态。

## 前次增量：128单位原生结算修复、整链复验与内存清理（E17）

[本轮验收](docs/AFSIM大规模结算与内存清理验收-E17-2026-11-04.md)、[只读性能审计](docs/DSH与AFSIM计算瓶颈只读分析-E17-2026-11-04.md)。候选运行时源码`17195bb8ddd34933`。最终**192/192组、2275项、0失败、0跳过**，分组耗时合计1246.6秒；604份冻结输入内容、大小和mtime保持，无真实模型调用。本轮开始于11月4日，全量门禁于11月5日结束；运行时标识不含前端，前端文件在冻结清单中。

大型结束回调按单位分段，物理公式、顺序与时刻保持，小场景WSF金本不变。10项TDD已含于总门禁。11份实际Native成功，其中8份主矩阵16952项独立核账、6份既有领域结构一致、8份实际WSF与当前编译逐字节一致。特定128完整多兵种全员运动失败已修复，R08整体仍需超时／取消／故障和容量验收。

正常生产UI128单位初始化9项、双方人工移动13项、新PID冷恢复、双方人工炮击11项及另5646项独立核账通过。两轮HTTP9257／13010毫秒，Native回执2572／3711毫秒。人工全覆盖跳过模型规划，不认证128个模型Agent自主会战或历史效能。前端无E17实现变更，60份源码与E16冻结一致，复用已验构建。

真实只读DSH问答150.155秒，3步，最大usage.totalTokens115624，world／turn不变；总回复17464字符中固定程序前缀16470、模型段984、分隔10。模型仅读首页与抽样，红方本轮和128逐条核验未完成，完整解释不通过。下一步复用现有聚合做问题相关团队／本轮覆盖并收敛默认前缀，保持medium可调、上下文／输出预算和DSH原生compact。

用户授权关闭9个闲置QA API及子进程，19局导出备份且原档bytes／mtime／SHA保持；另关闭8个旧静态页及已结束的本轮专用前后端。可用内存一次观测2743→15380.1MiB，运行中会波动。262项保护元数据、原22单位终局、AGENTS和Git HEAD／分支保持。保留19458／19478后台及19489界面、9份在线局；原加载版本不变，9旧进程按用户授权已退出，不再声称全部原进程仍在。

R02完整世界时间细分、R03同日资料与历史效能、完整会战／阶段／地形／48小时／交付仍未验收，270格0完整通过。未安装或上传。


## 前次增量：单位参数面板、采样隔离与规模边界（2026-11-04）

[单位界面与交互](docs/单位参数面板与交互验收-2026-11-04.md)、[Native规模与采样隔离](docs/AFSIM规模边界与采样隔离验证-2026-11-04.md)。运行时源码`71be3cd0844f355c`，最终**191/191组、2265项、0失败/跳过**，1239.45秒分组耗时；602冻结输入内容一致，离线无真实模型调用。运行时标识不含前端，前端文件已包含于冻结清单。

单位面板复用当前快照及既有军标、权限和命令编辑器；8类带图标参数、全部原值查询、历史只读和未知值不填0。6项参数回归、7项容量回归、4项DSH原生字段隔离构成17项针对性用例，已含于总门禁。完整编译UI通过5项启动、36项参数与命令、13项只读、3项首次延迟检查；1440/900/390宽度。修复用途切换使父配置失效，以及首次指挥数据在途时漏选单位。`UnitInspector.vue`与`unitParameters.ts`是显示与原值投影入口，不建立第二套状态或战果计算。

79单位历史派生保留完整名单，读取共享256每方配置上限，兼容代表模板仍为12；容量不等于运行验收。真实DSH对操作员QA输入的只读终检18.973秒及AFSIM装载通过，不是模型生成数字或历史标定。6份64/128 Native成功过程通过11306项独立核对；128完整多兵种全员运动同输入两次非零退出，适配器拒收，R08新增P0。纯运动成功不能替代此组合。

12个原进程及加载版本、13局摘要/进度、262项保护元数据、原22单位存档与AGENTS保持；测试专用服务及运行时已关闭。未替换安装版或上传。R02/R03及完整45/270、阶段/地形/历史标定/48小时/Windows等门槛保留；本轮界面通过不签结整套软件。


## 前次增量：显式动态密度与分合兵专项（2026-11-04）

[证据](docs/AFSIM动态密度与分合兵专项验收-2026-11-04.md)；[13批计划](docs/AFSIM上线前完整测试与验收计划-2026-11-04.md)及45×3×2的270格不缩减。源码95fa94b8cc969545最终189/189组、2248项、0失败/跳过、1227.22秒分组耗时；596项冻结输入一致，无真实模型调用。29份唯一实际Native过程、2958项独立核账；前26/2624和后3/334已含于总数。早期24份浮点草案与观察器失败另列，未计作最终通过。

新建配置显式选择`live-footprint-density-1`，冻结1e-6毁伤精度；旧2.3/2.4参照与WSF字节相同，不迁移旧局。DSH仍为估计，不能伪称原生回执。常规分合兵按整数微量守恒并保留身份、资源和时钟；达到整数的合并毁伤债尚未实现。新规则固定条件的时间对照通过，不能认证全世界收敛、完整会战或历史效能。

真实DSH使用既有skill/分片工具生成134.31秒并实际装载；最终源码API的前端配置18项检查通过，宽1440/900可操作；未创建或推进完整战局。首次浏览器文案匹配及分队观察器错误保留，不能据恢复后通过认证无中断稳定性。R02/R03仍P0；R04完整试点、R05整链、R06地形、R07两类48小时、R08规模120秒边界、R09完整角色、R10干净安装/Windows、R11/R12仍待验收，270格0完整通过。现有服务、配置和对局保留，未更新安装版或GitHub。

## 前次增量：R02真实时间细分与版本归因（2026-11-04）

[报告](docs/AFSIM时间细分与上线验收进展-2026-11-04.md)。[计划](docs/AFSIM上线前完整测试与验收计划-2026-11-04.md)已按13批次登记45×3×2的270格。源码9b56e7902dab65d9最终187/187组、2214项、0失败/跳过、1194.96秒分组耗时；594冻结输入内容一致，无真实模型调用。10项TDD与165项相关回归重叠；69份实际AFSIM、7728项独立核账、两种现有时间保障的恒定射击方粮耗对照通过。同30分钟炮击减员746/612是未解决的P0物理反例；旧式按回合耗粮不代表按时计量。R02仍未通过，270格0完整验收。

反事实补核火力/情报/保障版本，版本缺载或变化拒绝归因；观察、提示与前端改称截于轮末的新周期覆盖，不冒称持续接敌。类型与隔离构建、1440/390组件显示复验通过；首轮QA监听超限/浏览器超时保留，不认证无中断稳定性。新增同期史料核读尚未提升数据。依赖rc2/rc5偏差、完整多兵团、组合、48小时和Windows实机仍未验收；旧局/配置/服务保留，未更新安装包或GitHub。

## 前次增量：反事实决策前可见性（2026-11-04）

[报告](docs/反事实决策前可见性修复与22单位验证-2026-11-04.md)与[完整测试计划](docs/AFSIM上线前完整测试与验收计划-2026-11-04.md)。E13源码f476ef48c76b5a2e修复DSH命令反事实携带未来战报/轨迹及终局组织策略的问题；9项TDD、89项相关回归通过（重叠），实际22单位T3全部待命对照130.069秒及1038项独立算术核对通过。原T6蓝胜世界/前态/历史/命令保持，Native只绑定T0—T2，原私有记忆不续接。不是匹配随机因果实验或历史效能认证。

最终门禁exec92850已结束0：185/185组、2204项、0失败/跳过、1219.06秒分组耗时，592冻结输入内容一致，无真实模型调用。E11的184/2195保留为前一源码基线。无前端实现改动，不重装/上传；13批次已登记，270格完整验收仍0通过，R02及资料/组合/48小时/交付继续未验收。

## 最新：分类炮弹计量与双路径验收（2026-11-04，未发布源码）

[报告](docs/分类炮弹计量双路径与配置链路验收-2026-11-04.md)，证据`.cache/qa/classified-fire-accounting-2026-11-04/`。源码`03fd9392de7e3674`，最终184/184组、2195项、0失败/跳过，591冻结输入内容一致，1191.79秒分组耗时；离线不调用真实模型。25专项与相关160项有重叠。实际Native 7合法执行、真实DSH 3单位2轮、145.368秒Native主/子角色分片生成、实际UI25项均通过；旧四项金本和7份实际原生输入与最终编译一致。第一全量183/184因旧提示措辞失败保留，恢复措辞后第二全量通过，没有放宽物理规则。

显式`fire_accounting=classified-indirect-1`选择聚合2.4/rev3，炮击/压制不额外扣直射工作量，实际分类炮弹仍扣账；旧2.3/rev2和旧局不迁移。配置生成/重新验证/合成派生共享选择及冻结合同。资源周期对照通过，但有效火力1794秒对1728秒、按帧疲劳/工事仍待研究；不称完整时间细分不变。战报首轮5次提交后通过，不认证全部文字/归因。Native分片会话树不是Superagent全能力验收。

重要更正：原22单位纯DSH`068b77ba9990`持久T6已局部蓝胜，不能照旧便签继续T7。六轮3552项独立账目和记录目标汇总核对通过，不含地理谓词/历史效能证明；正常前端导入及37项只读恢复、8项终局HTTP保护已通过，未推进新回合；见[终局复核](docs/万家岭22单位纯DSH终局与连续账复核-2026-11-04.md)。完整45场/270格、会战资料/效能/继承组合/48小时/长稳仍未通过。E11临时API/UI已关闭，旧服务与安装版不动，未上传；见[交接](docs/项目交接说明-2026-11-04-15时只读快照.md)。

## 火力资源预算与库存时点（2026-11-04，未发布源码）

[报告](docs/火力资源预算与库存时点复核-2026-11-04.md)，证据`.cache/qa/fire-budget-review-2026-11-04/`。复用`resource_readiness.fire_budget()`和既有Native单位详情；紧凑观察不增加整批预算。当前已提交余额含已结算到货，供后续命令使用，不是上一轮期初；工作量与炮弹分列，不预测战果。修复炮兵预算遗漏装填参数，旧局物理规则不改。

15项TDD、7组相关82项、32项火力效果复测、类型检查及隔离构建通过，存在重叠。最终同源码183/183组、2170项unittest、0失败／0跳过，1169.91秒分组耗时，589冻结输入内容一致。新构建真实前端保留22单位、19项检查／0写入／0页面异常，1440／900截图；Native实际读取16＋6身份页及两单位详情，67.087秒，预算语义专项通过，世界／命令／组织／原文件不变。快照不含完整既往轨迹、不续接原私有记忆，不是新物理回合。

首答混淆结算余额、浏览器导航崩溃（0写）、初次门禁180秒超时、QA模块名及导入观察错误均保留；第一门禁主动中止，不能视为完整结果。最终测试串行并关闭仅本轮临时API／SDK，不动旧服务。整体因果、历史效能、长稳和270格仍未通过。

## 阶段计量规则与大兵团接续（2026-11-04）

[报告](docs/阶段物理与保障规则连续性修复-2026-11-04.md)，E9最终同源码182/182组、2155项、0失败／0跳过、1188.41秒，588冻结一致。新v2拒绝物理／保障及真实回合时长变更，旧v1冻结局兼容；原生3单位续接携带238人减员和35秒装填余量。原22单位AFSIM T6经正式分支至T8局部红胜，新两轮1280项独立算术核对，不涵盖全部单位燃油／备件／材料支出及运力，未重验旧六轮。新角色不等于原私有记忆续接；原纯DSH22单位仍T6待续。


## 定时补给约束分页与连续推演（2026-11-04，未发布源码）

[报告](docs/定时补给约束分页与连续推演验收-2026-11-04.md)，证据`.cache/qa/timed-supply-feedback-2026-11-04/`。既有失败候选最多附16条约束，`get_turn_preview(kind=constraints)`按`candidate_ref`从公开轨迹重建分页；不替模型分配或修补效果。专项覆盖22单位×6周期、引用混用、非法／未知位置及同轮疲劳关系。首次全量180/181组、2143项，有生命周期测试旧契约断言失败；修正并增加实际插件证据转发验证后，**新同源码181/181组、2144项unittest、0失败／0跳过，1202.14秒分组耗时，587冻结输入一致**。两份结果均保留，不累加重叠专项。

8身份、2小时步长、全人工补给命令／主DSH生成效果，经实际前端两路径各完成T4累计8小时，各1100项独立收支／容量核对；两者均按防御保持目标判红胜。DSH四轮同一主会话，T3实际观察原生压缩后结算、T4继续；T1真实读取22条约束的第二页6条，自行修订。DSH每轮373.807／106.213／163.946／117.282秒，不是与人工AFSIM的等价性能对照。最终UI各26项、共52项只读检查，0写，原始完整导出不变，8标记／2重叠组，各42/42瓦片解码；未重新冷恢复或打包安装。

真实只读问答纠正当前疲劳影响等待的方向，但累计里程导致疲劳封顶的归因仍缺证据，全文语义未通过。首次打开存档超时原因也未定，后续成功不抵消失败。缺完整会战编制／效能、48小时保障、全部跨阶段组合及长稳；45场／270格完整历史验收仍未通过。

## 武汉防御目标与有限保障（2026-11-04，未发布源码）

[报告](docs/武汉防御目标与有限保障实测-2026-11-04.md)，证据`.cache/qa/defensive-goals-2026-11-04/`。显式`defend`区分部署接敌与核心突破，复用既有目标／保持计时；定时保障冻结输入补`current_time`。最终专项21项与保障16项通过；**同源码178／178组、2120项unittest、0失败／0跳过**，1278.20秒分组耗时，584冻结文件一致。v2的2116项是较早快照；更早167项通过后中断不计完整门禁，各项数字有重叠。

实际前端53固定参数／74配置检查，8身份、5目标、1小时步长。AFSIM与DSH主线各T7程序结算；首两轮各2Native单位，T3起8人工命令，DSH继续生成效果，非全单位自主。两路径成功T1→T2 SDK绑定保持；DSH同一主执行角色完成7步并有3次公开Native压缩事件，medium／65536，未读私有正文。各路径另有1798项毛收支、分类、时序和容量算术核对；两路径分配不同，不作数值等价或速度比较。

同T0 AF分支仅蓝方连续前进／原位补给不同，分别蓝胜／红胜，共14步；首次核心突破T6立即中断红方，此时蓝方保持仍0，T7才完成1小时。另一个迟至T3的对照两支均红胜，保留不筛选。首次AF保障日期错误、旧操作ID误读、独立审计错投影及错用球面距离均保留原失败，未放宽容差或改写旧局。

最终7局完整数值类型、键顺序、历史／命令／SDK绑定及82原始文件冷恢复一致；逐局QA快照／核对峰值RSS785784／786112KB，应用存档格式不变。冷后双路径各24项只读UI检查、0写，1440／900截图已核看，均42／42瓦片解码、8标记与3重叠提示。原系统存在全局OOM记录、19398此前在线现已离线但原因未定；其两旧T5档案仍与原指纹一致，不重启旧服务。

真实只读问答已修正部署区11000／核心0以及立即中断含义，但仍有“等待导致疲劳”的错误归因，全文未通过。7小时不是48小时压力或全武汉历史过程；初态装备预算、地形兵种与历史损失、完整跨阶段、全部场景和商业长稳仍未验收，45场／270格保持未通过，未安装上传。以下旧章节是此前快照。

## 历史回溯Native观察与编号衔接（2026-11-04，未发布源码）

最新[验收报告](docs/历史回溯原生观察与单位编号衔接验收-2026-11-04.md)，证据`.cache/qa/history-native-tools-2026-11-04/`。最终专项14项通过；完整同源码门禁**177／177组、2096项、0失败／0跳过**，1178.60秒分组耗时，581项冻结文件一致。此前94项PASS的门禁因新增实际编号问题主动中断，不是完整通过。相关90项与专项／门禁重叠，不相加。

正常前端工具接线首版完成27来源帧／230项检查和一次真实方位问答；27帧均有当前事件检索，26帧有正常态势回执，游标21缺该回执，不宣称逐帧全部读取通过。最终编号版另验原局冷恢复问答16项、新建DSH初始化／下一事件／问答／复盘21项及AFSIM来源问答／复盘；AFSIM无物理交战实体。来源角色、准确帧号及两种ID定点读取有实际公开回执，未知人数位置不填0。

自有19448冷重载升级最终代码后，原两记录完整类型化导出、SDK身份、31个实际宿主文件、1个缺省索引状态及1个SDK历史文件保持；比较早于后续合法聊天。4次原生压缩按SDK序号核对，仅查事件类型；请求头medium／65536，未人工压缩或降低强度。

AF观察脚本误用快照字段`review_text`，原实际复盘HTTP200，修正观察使用`review.text`，只读核对复用同一次模型输出；原失败保留。只读重拍最终15项／0写，与早前13／15项重叠；瓦片类名出现但尚未解码的灰底截图保留，后续解码截图已核看，不认证外网地图全量稳定。前端实现复用既有构建，本轮未打包安装。

原13份在线对局、可读旧PID／加载版本及114保护文件保持；19378此前已离线，两旧T6只核存档，不重启。指定光华铺方位案例改善不等于全文史实通过。45场／270格仍未验收；下一步依据[武汉保障与目标语义复核](docs/武汉北线保障与目标语义复核-2026-11-04.md)，用新参数／分支核对目标、长期补给和真实双边终局，不推进或补满原T6。

## 湘江逐日关联与真实回溯（2026-11-04，未发布源码）

- [报告](docs/湘江逐日编制关联与真实回溯验收-2026-11-04.md)，证据`.cache/qa/xiangjiang-campaign-2026-11-04/`。1.2版39参考身份、27绑定事件；原局部4执行单位不变，新逐日阶段不假装完整可执行会战。先到团／后到主力、分时纵队、军团部／全军团和部分／总体减员分别保存。
- 真实RED、时序RED和军团部RED保留，最终14项／相关113项通过但重叠。**同源码完整177／177组、2085项unittest、0失败／0跳过，1173.71秒分组耗时合计**；581项冻结源文件一致。11份QA辅助另在实际运行后冻结，不声称全部参加门禁起点。
- 显式上下文Native只读探针17.748秒／8工具调用／7事件3统计通过，medium／65536及世界不变。正常前端两路径各27事件／225项流程检查／0应用异常；AF为原生来源令牌与地名参考回执、0战斗实体，DSH为真实讲解。不是全会战物理仿真或历史效能通过。
- **讲解忠实性未通过**：第8帧有当前出处未载的具体方位／机动表述，原文与空位置保留。**正常回溯工具接线未通过**：恢复后真实聊天未提供检索工具，虽然记忆回答正确。独立探针可调用不等于正常前端接通；下一项先接入既有目标帧只读上下文、保留历史提示词与角色会话，再实际验证工具和解释边界。
- 自有19438冷恢复：两完整导出／进度／SDK运行ID及58实际文件＋1缺省索引状态一致，发生在后续一次问答之前。已保存战局正常只读打开14项、0写请求；真实问答11项流程通过、无失忆通知，原世界／轨迹不变，但没有按要求执行工具，不记为工具验收。首次观察脚本错误保留，后续正常UI路径才通过。
- 62旧初态／13旧窗口／默认／全部旧目标绑定／整个派生演习对象保持，15场概览事件正文、日期、精度及异文保持。114保护项及11在线可读旧局一致；19378早已离线，两旧T6仅存档保护，不宣称全部在线复验。
- 无前端实现修改，复用E4已构建UI并核看1440／900来源面板；英文精度与重复说明仍可优化。无安装／上传，武汉T6未推进。最新目录45／63／662／130／35；所有270格历史验收不提升，其他会战算法与标定继续保留原范围。

## 日期兵额与来源准入（2026-11-04，未发布源码）

- [验收报告](docs/长征日期兵额与参考身份准入验收-2026-11-04.md)，证据`.cache/qa/dated-strengths-2026-11-04/`。新增日期限定的实有／拟补／含计划人员统计及候选／参考标签，没有把10月表变成11月开局。
- Genuine RED后最终12项通过；相关63项与专项及全量重叠。**同源码完整176／176组、2071项unittest、0失败／0跳过，分组耗时合计1145.27秒。** 门禁578项SHA／大小／mtime一致；5份QA辅助另在实际运行后冻结，不冒称参加门禁起点。首轮交付计数脚本空值失败已保留，修正后复核通过。
- 实际Native只读查询22.491秒，7次工具调用、6页22统计，medium／65536及世界不变；不是新生成或战斗回合。旧UI RED、新UI18项／0写请求／0应用异常，1440／900截图核看；类型检查及独立构建通过3.06秒，大产物提示仍有。
- 61旧初态、13旧窗口、默认指针及旧目标绑定保持；仅LM01规范对象变化，15场事件及整个派生演习对象一致。最新审计45场／62版本／649参考身份／122阶段／32范围统计，65局部模板中51个不超过4单位；不代表完整会战通过。
- 114保护项及11份可读旧局完整导出／会话／进度一致；可读旧API PID和加载版本未变。19378已在交接起点离线，两份旧T6仅保存文件指纹一致，本次不能在线复验，未重启。不能写成全部旧API／对局在线健康。
- 当前自有API19428／UI19459为空局来源测试入口，裸静态页需正确后端注入。没有推进原局、修改原配置、安装或上传。武汉T6后补核账已通过，但五目标／48小时仍未完成；45场270格仍未通过。下一项继续全役资料、事件单位地域关联、多军过程及标定，见[湘江补核](docs/湘江全役编制与损失资料补核-2026-11-04.md)。

## 失败历史配置显式修订与T6复核（2026-11-04，未发布源码）

最新完整离线门禁：**175／175组，2059项unittest，0失败／0跳过**，分组耗时合计1141.64秒，无真实模型调用；575项冻结实现／数据／根测试及选定检查脚本指纹一致。新增专项7项、相关86项有重叠，不与全量累加。前端类型检查和独立生产构建通过，3.33秒，原大产物提示仍在。

真实浏览器在原失败草稿的隔离副本上完成22项：读取5个超载单位、原输入422、人工修订、完整校验、新草稿及T0初始化；原22500名估计人员、人工初粮6750kg、5个具名红方单位，无虚构蓝方。独立只读v2核对全部5个地图按钮、数值可编辑及1440／900布局，10项、0写请求。原22项中一条可选名称断言偏弱，后续独立补验，未覆盖原记录。

同参数AFSIM变体真实经DSH Native MCP装载5实体、0.001秒、退出0；原脚本把运行时启动误当模型调用而判失败，保留原失败。独立只读终态及实时插件事件计数复核通过，没有重复已成功装载。它不是独立模型生成、另一失败AFSIM源恢复或战斗回合。新DSH T0完整导出／进度／6原文件冷恢复一致；原六API、12局及114旧文件保持。

武汉原两局T6的双边连续账、时钟、原SDK及有效提交／正常收尾本轮复核通过，没有推进T7。完整45场／270格、目标终局与历史标定仍未验；未安装或上传。报告：[显式修订与恢复](docs/失败历史配置显式修订与恢复验收-2026-11-04.md)，证据`.cache/qa/sealed-draft-revision-2026-11-04/`。下方历次记录按其原时点保留。

```bash
env -u PYTHONPATH PYTHONDONTWRITEBYTECODE=1 \
  .cache/qa/release-v3.2.0/venv/bin/python verify_failed_configuration_revision.py
```

## 武汉双方向、配置传输与原生单位收尾（2026-11-04，未发布源码）

[完整结果与边界](docs/武汉北线双方向与原生单位收尾验收-2026-11-04.md)、[45场结构复核表](docs/会战资料结构复核-2026-11-04.csv)。最终同源码`stable-gate-v6` **174／174组、2052项unittest、0失败／0跳过，分组耗时合计1173.13秒**；573项选定实现／资料／根回归及运行时测试指纹一致，不调用真实模型。v5完整173／174、2050项唯一派生目录失败保留；固定20份既有合成时钟后仅同步武汉来源编号，原计算参数和存档不改。不把v5当中止或通过。

北线／万家岭版本化资料、事件顺序与检索分组、目标方向、前端目标图准入、浏览器数值摘要与旧配置发现、显式运输输入均有专项证据。新4项实际Vue模板SSR、单位非法字段、Native工具收尾与合成时钟均先红后绿。前端类型检查、隔离ui-v3构建3.14秒及3个生成一致性检查通过；辅助审计改用生产版本化目标读取并对全部61版本重验，另作交付验证。

正常前端真实8单位／双方向从零生成442.594秒、13项通过，只固定运输距离0，其余为明确估计。同参数AFSIM与纯DSH分别连续5轮／18000秒，各轮22／17／18／18／21项界面检查；地图落点、双方Native决策、4条炮击记录、人员分类装备粮弹账、公开凭证与原SDK会话连续。T5界面保存全局自然语言偏好，蓝方继续向自身目标机动；两路径各记录2次DSH原生压缩开始／结束，未手工裁剪。AFSIM变体不是第二次独立模型生成。

原生单位收尾复用既有工具可见性／final_response，T4／T5两路径各两个原SDK会话均为一份有效候选＋一次实际无工具确认，medium／65536保持；不增调度、状态或执行器。原T1蓝方14次提交含9次正确拒收留证；修复不能直接宣称受控提速，T4 AFSIM约151秒，T5两路径约235／348秒。AFSIM同前态全部待命反事实减员0，对比主分支红7／蓝18，主世界／轨迹／命令／回合不改；不解释成真实历史因果贡献。

最终完整冷恢复3局、57份原文件、类型／轨迹／命令／SDK／操作终态／字节mtime一致；只读界面两路径各23项、0写请求／异常，1440／900和决策区截图复核。原9局、5个旧后端和保护配置保持，仅重载自有测试服务；未替换安装或上传。45场61版本、643参考身份、121阶段、6类13版本窗口的结构健康，不是完整历史通过：5个本例目标仍活动，历史初态／48小时过程／效能地形标定／270格／长期稳定与扩展解释仍待验。以下保留此前时点，重叠用例不累加。

## 会师窗口与初态粮秣校验（2026-11-03，未发布源码）

[完整结果与限制](docs/会师窗口分离与初态粮秣校验验收-2026-11-03.md)。LM15新增1.1.0及甘孜／会宁／将台堡独立窗口，14参考身份分期使用，不把总部或先前下级双计。旧19388实际生成HTTP502，经只读复核为五单位初粮超冻结携行容量；现复用既有质量方程在可编辑分片提前拒收、返回具体负荷和换算，最终错误保留原因。不截断库存，不开放final写入；旧已锁定不合法草稿的显式修订仍待办。

七项TDD、相关九组通过，重复不累加。来源包完整171／2015为改动前成绩；本次最终同源码 **172／172组、2022项、0失败／0跳过，分组耗时合计1152.61秒**，560选定文件冻结一致。五项QA辅助程序在实跑／语法检查后单独冻结。前端复用上一包已类型检查及隔离构建产物，未改Vue实现或安装。

相同原需求正常前端从零Native生成13项通过／305.806秒；24500人和7350kg初粮均为明确估计。新DSH局与同参数AFSIM变体（非第二次模型生成）各5轮／9000秒，7程序目标完成，期末24500人、战斗与非战斗减员0、粮食3803.125kg。每局首轮地图／Agent／刷新24项、续推38项；T1完整冷恢复后T2实际复用原SDK绑定。逐轮人数、设备、粮弹、运动、时钟、来源、目标和完整检查点审计通过。零装备与无交战不代表兵种战损标定。

最终完整JSON类型、轨迹、绑定、操作终态与3原文件字节mtime冷恢复一致；只读前端各30项、1440／900、0写请求／异常通过。107保护文件及原7局保持；证据`.cache/qa/reunion-validation-2026-11-03/`。QA初次审计路径导入失败后用`python -m`通过，无重复物理推进。T5曾误把补给指数变化当耗粮，复核食物10.675→8.925、消耗1.75正确，原误诊已明确撤回；疲劳文字先错后更正仍需改善。完整45／270、另两新窗口真实过程、历史部署／地形／长窗口效能仍未验，未安装上传；以下保留先前时点。

## 重编保障余量与真实双路径（2026-11-03，未发布源码）

[实现、原始失败与验收边界](docs/重编保障余量结转与真实双路径验收-2026-11-03.md)。时间保障非战斗负荷合并可跨整数，沿用现有余量与正式转换元数据，后续新增有效暴露才结算；零时间、满粮／无暴露及0.001秒探针不扣人。战斗、阵亡分类、装备和旧模型整数债仍未接入，不能称任意合并完备。

12项TDD通过；相关十组包含较早10项专项，重叠不累加。最终同源码完整门禁 **170／170组、2004项、0失败／0跳过，分组耗时合计1155.50秒**；547项实现／资料／根测试／前端冻结一致，四项辅助程序后续单独冻结。类型检查及隔离构建通过，3.29秒；原安装版未替换。

实际AFSIM与DSH各6轮、四次正式分合兵：T3两份0.6合为1.2，待结算完整冷恢复后T4减员2／余量0.4；再拆合为1.6，T6累计非战斗减员4／当前9996／约0.8。两局60000投入、59976现有、24非战斗减员、0战斗减员，原任务四次交付及同一Native会话实际续用，第三阶段仍活动；固定加速QA参数不是历史标定。两项原生探针另验0.001秒不结算与1800秒正确结算，不重复计正常回合。

正常DSH前端合并23项、AFSIM只读预览14项、最终冷恢复后两局只读各24项通过；1440／900截图复查、零写请求／异常。首次DSH界面QA严格比较0.7999999999999998与0.8失败，按现有回执容差复测通过，原状态不改。两次完整冷恢复的类型／轨迹／绑定／操作终态及3原文件字节mtime一致；35保护文件与五份原局精确保持。45场270格、其他整数债、历史部署／地形／效能和长期稳定性仍未验，未安装上传；以下保留此前时点。

## 人员粮秣连续会战与定时补给（2026-11-03，未发布源码）

[完整结果与边界](docs/人员粮秣连续会战与定时补给验收-2026-11-03.md)。最终同源码`stable-gate-v3` **169／169组、1992项、0失败／0跳过，分组耗时合计1091.34秒**；544项选定实现／资料／根测试冻结一致，四项交付辅助脚本后续单独冻结。v1旧模拟回调缺参数失败后中止；v2为168／1986的较早记录，不能代替最终门禁。

真实固定QA两执行路径分别T7／T9完成三阶段、三次分合、原四轮持续任务和双方向目标，人员装备粮弹与原SDK单位绑定连续。九项真实AFSIM断供／恢复、失能资格、名单反序与三时长恢复通过，另验65点攻占阈值。实际DSH三轮定时到货0／4／8、压制45／25／5及账目通过，92.238／98.912／91.291秒；该局仍活动，不算完整历史。曾误判DSH压制停滞，完整已提交15项记录证明正常恢复，已明确纠正；原生65→44偏差独立复现并修复，不能混同。

最终三局完整冷恢复及文件字节／mtime一致，恢复后只读UI分别30／30／18项通过，宽窄截图复查、0写请求／异常。31项原文件与19358原两局完整导出保持；只重载自有空闲19368，用户配置、8700、默认初态、安装版和GitHub未变。整数余量合并、历史资料／地形／效能、45场270格与长期稳定性仍待验；以下为此前记录。

## 原生收尾与人员模型从零生成（2026-11-03，未发布源码）

[完整证据与边界](docs/原生收尾阶段与人员粮秣生成验收-2026-11-03.md)：既有公共Agent工具范围按操作进入结束确认阶段，SDK仍须正常完成才能提交。扩展生命周期TDD先红后绿，相关4组77项；完整离线**166／166组、1967项、0失败／0跳过，分组耗时合计1042.81秒**。109项实现／回归冻结一致，后改浏览器辅助脚本以9项交付冻结及实跑另验，不冒称全部同快照。

原失败T1的隔离副本，无额外结束提示，真实T2 **141.852秒**通过；完整冷恢复后，原两份SDK单位会话实际复用，T3 **129.447秒／21项UI**通过。每轮只有一次有效战报，其后实际请求为空工具集，中等思考及64K保留；原540.924秒失败不回写。五个修改后真实AFSIM案例通过。

新人员粮秣从零原生生成三阶段**371.201秒／13项UI**通过，9次参数拒收后模型修正，2次更新实际保存；`ok`不等于`updated`或`valid`。36000人、10375kg和口粮率均为QA估计，七日需求189000kg，缺口可见。正常前端首轮**101.416秒／21项UI**，六小时消耗6750kg，剩3625kg。三次实际回合均重新核对公开结束请求及核心账。

最终两局全类型／完整轨迹／SDK绑定／操作终态／字节mtime冷恢复一致；只读界面12项通过，零写请求。保护清单中28项原配置／证据保持，3份活动任务／矩阵文档按授权更新。旧浏览器操作识别、定位、隔离启动与元数据全对象比较的QA失败全部保留；不称原失败脚本通过。45场／270格历史、战损分合／跨阶段组合、环境与扩展解释仍未验，未安装上传。下方是此前记录。

## 按人员耗粮与运输质量（2026-11-03，未发布源码）

[实现与实测边界](docs/按人员耗粮与运输质量一致性验收-2026-11-03.md)：新增显式可选personnel-rations-1，复用既有单一库存、运输换算、DSH原生工具和AFSIM。按当前人数耗粮，携行容量按投入人数登记；旧模型与默认不变。16项新回归、相关8组118项通过（重叠不相加）；最终同源码 **166／166组、1967项、0失败／0跳过，1100.84秒**，类型／隔离构建通过。前两次门禁因发现缺陷中止，原日志保留。

五个实际AFSIM案例通过：含周期迟到物资和四军连续两轮耗尽。前端编辑／进入18项、纯DSH首轮21项通过；原T2多次有效预览／战报后仍循环至540.924秒步骤预算耗尽，拒收且世界保留T1。同初态独立分支加明确收尾说明后T2通过21项，181.134秒，两名原生单位Agent及粮食／七项回执与原生相符；**不是原循环永久修复或受控提速结论**。完整冷恢复、实际只读问答及12项零写UI通过；问答指定数字正确，扩展解释有来源泛化问题，不全文验收。

33500人、1160份工兵资源及口粮／携行率均为QA估计；7750kg→1468.75kg→0的连续账不等于历史配给标定。证据`.cache/qa/personnel-rations-2026-11-03/`，106份实现／资料／测试指纹。仅归档并关闭4个确认空闲的旧QA服务以缓解内存压力，原存档字节／mtime、用户8700及配置不变，未安装上传。45场270格仍未验；下一项优先DSH成功战报后的原生收尾控制，再做有战损／分合／跨阶段及历史标定。以下为此前时点。

## 原生从零配置与独立DSH过程（2026-11-03，未发布源码）

[修复、实测与边界](docs/长征原生配置生成与纯DSH过程验收-2026-11-03.md)：全局目标在锁定前检查，前端按只读来源放行合法非接敌转移，新增6项TDD通过。**最终同源码165／165组、1951项、0失败／0跳过，1036.01秒**；类型检查和隔离前端构建通过。实际Native三阶段从零生成约230.184秒，3运行／0恢复；正常前端生成稿进入9项、显式6小时独立变体10项通过。

纯DSH半小时局两轮、独立六小时局两轮，各轮21项前端检查通过。后者第1军按命令移动14.5138公里、其余待命，12小时时钟、33500人及1160份估计工兵资源连续；非历史全军实力。完整冷恢复后半小时局实际复用原两个SDK会话再推一轮，累计1小时。两局分别计算，不相加作历史行程；AFSIM3717个旧任务ID集合未变。90份源码／资料／测试指纹及本轮前既有配置／旧局保持，未上传或安装。

仍发现按编组而非人数耗粮、解释中的恢复倍率／位移措辞误差；详见[粮秣改造要求](docs/会战粮秣质量与人员耗粮改造要求-2026-11-03.md)。新质量库存模型尚未实施，地形／历史效能及45场270格仍未验。证据`.cache/qa/transfer-generation-2026-11-03/`；以下为此前时点记录。

## 长征四军转移窗口（2026-11-03，未发布源码）

[实现与证据](docs/长征多军转移窗口与原生会话续推验收-2026-11-03.md)：来源限定的单方目标图和窗口复用原生工具／AFSIM，不因无敌军自动获胜。新增19项通过；完整164／164组、1945项、0失败／跳过，1031.86秒。随后仅修新增目标说明和对应断言，7组120项复测通过；与1945项不相加，完整门禁并非勘误后同快照重跑。

实际AFSIM同初态对照5次通过；正常前端入口14项、地图与真实DSH24项、冷恢复续推32项、完成后只读界面16项通过。四轮2小时后6个估计目标结算，非七天历史行程；4军每军3000人是QA载荷，分类装备零投入，无历史效能标定。T1／T2各2个实际原生单位决策，恢复后SDK会话ID保持，命令5次提交中1次协议拒收后修正。

证据 `.cache/qa/transfer-window-2026-11-03/`。末轮87份源码／资料／回归指纹，旧73保护中72项未变，仅追加新目标绑定、原条目可重建精确摘要；旧22单位T9冷校验通过。默认、配置、旧局、安装版和GitHub保持。完整45场／270格仍未验；新窗口真实模型从零配置、纯DSH过程和草地环境／非战斗减员仍待验。以下为前次记录。

## 保障回执与装填批量反馈（2026-11-03，未发布源码）

[实现与验收](docs/保障回执与装填批量反馈验收-2026-11-03.md)：时间保障7项回执与对应状态复用已有expected，装填提取共享参考函数，保留未射击精度／地面射击整数秒截断，不猜测缺失依赖、不修补世界。新增14项最终通过，相关182项通过（含扩展前12项，不相加）。**最终同源码163／163组、1926项、0失败／0跳过，1306.49秒**。原T8的5份可重放候选与最终摘要不变；原6调用有一次字符串未形成候选。

真实22单位T9及21项前端、账目／运动／来源复核通过；24项反馈与下一模型候选全部吻合，一次修订通过，9任务20成员及1小时时钟连续。439.019秒，不是受控提速结论；有据库存单句误报独立留复现，原整稿另有真实内部标签问题，未放宽筛查。V2整局冷恢复／10项只读前端通过，70源码11辅助73保护和旧对局检查不变，前端代码未变、复用既有构建，未安装上传。

另复核45场57来源版本：默认49／57、最新48／59局部模板仍仅1—4单位；会战窗口注册只有万家岭6版本；LM06／LM15会师转移不能虚构对手。目录审计只计来源结构，不含独立估计窗口包，不等于全部战局为空。下一项优先原目标的非交战转移／会师模型及其他会战窗口资料，270历史窗口仍未验收；以下为此前时点。

## 候选精确计算批量反馈（2026-11-03，未发布源码）

[实现与验收](docs/候选精确计算批量反馈验收-2026-11-03.md)：失败的原生预览／显式修订附带候选、世界、操作绑定的批量路径与期望值，复用原命令、粮耗、库存与疲劳函数；不生成补丁、不修复或执行世界。新增14项最终通过，相关158项通过（含扩展前12项新增，不相加计数）。**最终同源码162／162组、1912项、0失败／0跳过，1263.34秒**。原真实T7的13份可重放候选和最终完整摘要一致，首份反馈31项；原14调用有一次越界未形成候选，辅助计数失败保留。

真实22单位T8、21项界面及账目／运动／来源复核通过，9任务20成员与1小时时钟连续；13项反馈全部与下一份模型候选字段吻合。T8耗时462.365秒、修订4次（前次12），有一次无正文恢复，**未证明提速**；两次时间保障demand、一次装填倒计时仍缺批量提示，列下一项。V2整局冷恢复／10项只读前端通过；67源码、10辅助、73保护与原7局／T6／源T7／V1源检查一致，前端源码未变、复用既有构建，未安装上传。270完整历史窗口仍未验收；下方为此前时点。

## 完整单文件存档与恢复（2026-11-03，未发布源码）

[实现、实测与边界](docs/单文件定义复用与完整存档恢复验收-2026-11-03.md)：重复定义仅在单文件内复用，完整轨迹、类型和精度保留；前端默认紧凑下载，兼容展开导出及V1旧档保留。真实T6完整会话31.7→12.5MB（少60.62%），不是模型提速结论。新增18项及相关89项通过，类型检查／隔离构建通过。**全量初跑160／161组、1898项、0跳过，1242.07秒**；唯一失败为阶段续接旧测试绕过V2恢复入口，两项改走正式加载，随后6+18共24项通过（11.782秒）。原失败保留，未宣称最终快照一次全绿全量。

实际下载／导入20项、真实22单位T7推进21项及账目／来源／运动复核通过，9任务20成员保留、场内1小时。T7耗时401.151秒，12次修订中11次拒收后模型更正，下一项优先减少精确计算往返，不能放宽规则。源V1／目标V2整局冷恢复及只读前端10项通过，原7局及原T6／73保护文件未变，原63实现和9辅助未变、修订后测试纳入64文件最终冻结。运行时完整对象、旧一次性工具的V2读取及270完整历史窗口仍有边界；未安装上传，下方为之前时点。

## 原生过程来源按需读取与输入减负（2026-11-03，未发布源码）

[实现与验收](docs/原生过程来源按需读取与输入减负验收-2026-11-03.md)：原生来源V2复用现有单位详情查询，绑定世界与正文指纹；全部数值、身份、到场、库存保持原路径／类型，JSON模式仍自含全文。10项新增、5组65项相关回归通过；最终 **160／160组、1880项、0失败／0跳过，1495.08秒**。真实两队来源查询24.856秒通过，旧T5完整凭证重放通过。

真实22单位T6提交，21项前端及账目／运动／来源复核通过，9任务20成员保留；实际基础提示107663字符，比同状态旧格式少13.02%，不是SDK请求大小。耗时512.705秒，**未证明提速**；7次修订中前6次拒收后模型自行更正。T6完整冷恢复、只读前端10项通过，原始启动／短超时QA失败留存。60源码／4辅助／73保护不变，未安装上传。当前战局31.7MB、轨迹约25MB，下一项处理重复冻结定义并保留完整导出／哈希／取数，再继续补给和长窗口；270完整历史窗口不变。下方为此前时点。

## 战报跨分句库存核验（2026-11-03，未发布源码）

[修复与验收](docs/战报跨分句库存核验-2026-11-03.md)：真实T5“第90师弹药工作量由28降至5，随队炮弹归零”（分类炮弹92→0）误拒收已修。仅沿具名单位的核实数值事实延续主语，工作量与炮弹独立，矛盾／未知库存、目标或自由叙事仍拒收。9项新回归先红后绿，21项库存及7组141项相关检查通过；最终同源码 **160／160组、1870项、0失败／0跳过，1292.44秒**。真实T5原第一份完整战报在当前原生宿主路径重放通过，错误库存与伪造指纹仍拒收，原事件／战局／最终正文未改写；不是新模型推演。

4份隔离记录精确冷恢复、只读前端29项通过（1440／900、22标记、0写请求／错误）。58源码／1辅助／73保护核对不变，用户8700、配置、历史与原战局未变，未上传或安装。约7分31秒生成耗时与270完整历史窗口仍未验；下一项为保留身份／约束／来源的主过程输入减负。下方为此前时点。

## 操作计时与失败恢复（2026-11-03，未发布源码）

[实现与验收](docs/操作计时与失败恢复验收-2026-11-03.md)：服务端单调耗时跨刷新延续、终态冻结；已记录失败／取消立即落盘，恢复后显示对应操作与错误。14项新回归、182项相关检查通过；最终同一源码完整门禁 **160／160组、1861项unittest、0失败／0跳过**，分组耗时合计1172.79秒，前端类型与独立构建通过。中间只读对照合同的两项失败保留，相关元数据改动已撤回；强制中止前未落盘操作及严格只读对照的跨刷新终态仍不宣称已解决。

受控界面32项、真实DSH问答21项、实际HTTP422拒收落盘通过。新22单位分支T4→T5真实推演451.488秒，21项界面及账目／运动／原生凭证复核通过，9任务20成员保留，场内精确前进1小时。原7局未推进，8份原API记录／4份隔离API记录分别完整冷恢复，恢复后只读界面29项通过；共享种子ID不重复计战役。58源码／73保护文件未变，未上传或安装。仍有约7分31秒耗时；真实“第90师弹药工作量由28降至5，随队炮弹归零”（炮弹92→0）误拒收已留复现，下一步TDD。270完整历史窗口保持未验；以下为之前时点。

## 原生候选结构与显式修订（2026-11-03，未发布源码）

[验收报告](docs/原生候选结构与显式修订验收-2026-11-03.md)：共享原生参数合同、字段路径反馈及公开轨迹显式修订已实现。正常22单位T4提交（HTTP441.485秒），4次局部修订后完整校验，人员装备库存／来源／命令／1小时时钟与凭证复核、7份完整存档冷恢复通过。首次真实协议75.999秒通过；两次复测因12项浮点表示未满足严格复制断言，原QA失败保留，公开修订链及完整内核独立复核通过，非全项模型验收。

18项新回归。完整门禁 **159组／1847项／0跳过** 的原始结果为 **158组通过、1组诊断文案兼容性失败**，1131.14秒；最终只补齐“指纹”说明，6组90项相关复测通过（含原失败组28项），86.674秒。未将原门禁改记为一次全绿运行，复测不重复累加。48份最终源码、3份辅助文件及73份受保护文件核对不变；19项初步相关检查另列。仍约7分26秒，刷新计时重置、库存表述筛查和逐场历史标定未完成；270完整历史窗口不变，未安装或上传。以下为之前时点。

## 原生单位输入减负与真实T4失败复核（2026-11-03，未发布源码）

**观察分项通过，完整回合和性能仍未通过。** 原生单位决策现保留全部登记身份索引、自身完整约束及原生按ID详情，补齐旧版会战到场信息。最终名单161309→12150字符（减少92.47%）；两份同状态JSON输入包减少约80%，不是主过程提速证明。9项新回归、72项初版相关和44项到场相关检查通过；**最终完整157／157组、1829项unittest、0失败／0跳过，1289.90秒**。实际SDK在79身份索引下核对一项延后到场并提交合法待命候选，22.219秒；不是79单位物理推演。

正常前端T4测试总计2707.514秒后失败，24次效果预览全部拒收、10次Native压缩，未取得有效预览或战报。前9次数值／交战约束错误，后15次结构／字段错误；累计重发479619字符。步骤预算32耗尽，工具上限128／输出64K／上下文256K／中等思考保持。当前原生工具仅声明candidate对象，结构合同和精确字段反馈列最高优先级，随后验证公开候选的受限字段修订；不放宽校验或代填效果。

两份Native单位候选有效，整轮失败后世界／命令／任务／历史／轨迹仍精确T3，新绑定未被采用。最终源码下6份完整存档精确冷恢复，1440／900界面22标记、0写请求／错误；40源码和73保护文件不变。初版只读SDK测试的QA过滤错误与附加查询指令不服从均保留，不能因后续79身份查询通过而覆盖。见[验收、失败证据和下一项](docs/原生单位态势索引与上下文减负验收-2026-11-03.md)。270完整历史窗口不变，未安装或上传；下方为前期时点。

## 库存否定句、Native候选分页与待命原因（2026-11-03，未发布源码）

已修复真实正库存“均未耗尽”误判，加入当前操作／完整候选指纹绑定的 `get_turn_preview`，不新增缓存或世界执行器。12项库存、10项22单位分页、3项运行时及232项相关检查通过；具体待命原因保留修复先红后绿、49项相关检查通过。**最终完整离线v2：156／156组、1820项unittest、0失败／0跳过，分组耗时合计1108.63秒**，包含上下文退化和干跑探针；此前门禁1262.25秒单列，不累加用例数。

正常前端22单位T2→T3成功：HTTP1004.787秒，尾部6单位实际Native分页与前16条合计22，战报首次通过；8次效果拒收由模型修正。账目／来源／时钟及1440／900界面通过，9任务20成员完整继承，14次实际交付、6次合法射程外待命。具体原因被泛化的问题已修，但不回写原T3。5份完整存档精确冷恢复及恢复后1440／900界面通过，73保护文件与38最终源码核对不变。真实SDK只读工具已工作，但原QA逐字复制说明文字的断言失败，独立实际候选核验通过，不能称原脚本通过。

公开事件993.766秒、工具往返合计9.709秒，主提示123808字符、拒收候选参数141340字符，时延仍未改善；不归因于单纯前端卡顿。完整历史270窗口、被动补给策略、长窗口标定、地形接触和刷新计时仍未通过。见[真实证据、原失败与范围](docs/库存否定句与Native候选分页验收-2026-11-03.md)。未安装或上传；中等思考、64K输出、256K上下文、DSH压缩及原配置／旧局不变。以下保留前期时点。

## 人员投影、JS摘要凭证与完整22单位复测终态（2026-11-03，未发布源码）

修复本次新增比例100.0经JavaScript变100导致预览摘要哈希失配的P0：真实Node往返先红，生成摘要前复用既有number()统一整数表示，旧错误凭证仍拒收；不规范化世界或代填效果。最终完整离线 **154／154组、1798项unittest、0失败／0跳过**，含上下文退化和干跑探针，分组耗时合计1371.32秒；76项相关检查通过。

完整22单位正常分支经真实前端T1→T2提交，HTTP200／967.720秒，含终态UI验证970.714秒；两份Native单位候选、v3预览／战报、人员装备账、来源及3600秒推进均核对通过。前四次效果和前五次正文拒收后由模型修正，宿主不代填。最终1440／900只读界面22标记、0错误／写请求，106师团7903／8000显示98.79%。四份完整记录精确冷恢复、Native保存身份保留；未再做冷恢复后的物理回合。73保护文件与29最终源码冻结核对通过。

首次一小时失败、Native取消和QA过早读取／首页路径失败全部保留，见[完整验收与限制](docs/人员保有率与战报疲劳一致性验收-2026-11-02.md)。另查明“均未耗尽”被库存筛查误判，四份原文及正库存留证，下一项TDD修复；16／22预览分页、19单位补给策略、16分钟等待、刷新计时／取消提示仍开。战役仍active，270完整历史窗口不据此通过，未安装或上传。以下为前期时点。

## 人员摘要真实传输 P0（2026-11-03，修复复测中）

上一节的154／1796门禁没有覆盖JS工具传输：真实完整22单位T2等待一小时未提交，公开记录中3次有效预览之后8次战报候选全部拒收。新增人员投影100.0经JS变100，导致摘要哈希不同，是本次引入的P0。已用真实Node JSON往返测试先复现，一行复用既有number()在摘要生成指纹前统一整数表示；旧错误凭证不修补。76项相关检查通过，修复后的完整门禁及新正常分支T2正在运行，尚未验收。

正常Native取消已确认，原世界／命令／历史／轨迹不变；首次QA过早读取终态审计失败留档，独立终态复查通过。修复版三份完整记录精确冷恢复通过。详情见[报告最新一节](docs/人员保有率与战报疲劳一致性验收-2026-11-02.md)。下方是修复前时点，不代表最终源码通过。

## 人员保有率与战报疲劳一致性（2026-11-02，未发布源码）

已知人员账优先于旧HP：7935／8000显示人员保有率99.19%，明确不是编制满员率；原存档和HP不回写。现代地图／指挥面板、标图、Native和主模型观察、程序事实表口径一致。指定当前单位及疲劳括号列表能拒收已重现的35写36错误，原文留审计；不是全文语义证明。可选几何版本geo-6，九份参数卡数值前置区不变；新结算摘要v3含疲劳／人员投影，旧v2凭证按原摘要继续核验。

最终完整离线 **154／154组、1796项unittest、0失败／0跳过**，包含上下文退化及干跑探针，分组耗时合计1779.25秒。相关115项及追加兼容74项通过；前端类型检查／独立构建通过，真实22单位1440／900界面与问答通过，另一次16.060秒实际SDK工具调用明确核对状态且未改世界。原真实v2预览摘要哈希保持，旧错误战报新筛查正确拒收；首批版本文档失败留档。

真实分支T2尚在运行，不提前记通过；只读忙碌界面复查确认22标记、缩放、禁重复推进及无意外写请求，刷新计时从零的问题重现。19单位补给策略、16条预览截断、等待时延、解释及完整历史验收仍开。详见[完整证据与限制](docs/人员保有率与战报疲劳一致性验收-2026-11-02.md)。73保护文件与两份原对局未变，未安装或上传；270完整历史窗口保持未验。下方为前次时点。

## 版本化运动反馈与渡运一致性（2026-11-02，未发布源码）

新增可选`movement-feedback-1`和万家岭窗口1.5.0（绑定原史料1.4.0），统一有效陆地机动、实际路程疲劳及舟艇地面段校验，保留原生名义速度和旧默认／存档。先失败再修复舍入、零燃油乘艇、轮末同步与已在岸边排队的边界。相关69项通过；最终完整离线**153组／1783项unittest、0失败／0跳过**，分组耗时合计972.68秒。真实AFSIM13帧及零地面燃油舟艇3帧通过。

正常前端经DSH生成全部22单位，真实DSH首轮713.764秒、一次原生压缩；五个候选先被拒收，模型修正后提交。相同初态／22命令的AFSIM对照全部疲劳一致、最大位置差约1.55厘米，两局完整冷恢复一致。首轮QA会话假设错误已留档，另用只读复核，没有重复推进。**完整后端等价仍未通过**：发现被动补给策略不同、DSH有损部队HP未同步及战报疲劳35写36；刷新计时和270完整历史窗口仍未验。详见[实现、真实证据与剩余问题](docs/版本化运动反馈与渡运一致性验收-2026-11-02.md)。未上传或替换安装版，下方保留前次时点。

## Native单位结构化候选及运动反馈核查（2026-11-02，未发布源码）

新增原生`submit_unit_order`，复用原命令、轨迹与原子提交，并统一JS整数值表示。最终完整离线**152组／1763项unittest、0失败／0跳过**，分组耗时合计1041.44秒；首版152／1761、15项新增及40项相关回归另存。原DSH第6轮失败保留，从第5轮原会话经真实前端重试成功，22单位、205项来源标签、一小时时钟及人员装备账连续，两个Native单位均有成功工具凭证；最终代码冷恢复与两局前端复测通过。73份保护文件不变。

本轮耗时1743.723秒，4次Native压缩；主过程先因字符串／对象形状、漏编组和仓库收支4次拒收，模型修正后提交。程序判蓝方目标完成，但原前5轮DSH位移／疲劳P0尚未修复，不能作为公平后端对照或完整历史通过。公开解释与刷新耗时重计P1也未关闭；270完整历史窗口不变。[实现、原失败和验收边界](docs/Native单位结构化候选与运动反馈核查-2026-11-02.md)。未上传或替换安装版，下方保留前次时点。

## 22单位连续会战与任务回执（2026-11-02，未发布源码）

修复连续阶段配置入口／原生schema、攻坚接近误报受阻及已到地域的零距离循环。最终完整离线**150组／1739项unittest、0失败／0跳过**，含退化与干跑探针；分组耗时合计1003.40秒。真实前端经DSH生成并载入万家岭1.4.0全部22单位，截止核查时AFSIM／DSH均已提交3轮，原Native会话、任务和资源账连续。主线仍在继续，整场目标尚未结算。

另有同初态22单位、双方各8小时的实际受控分支，位置及资源差异成立，但两支均未达整场目标，原未完成结果保留；不能称完整会战或历史归因通过。新发现DSH单位公开说明中的5.4／1.9公里矛盾，解释准确性仍未通过。两份初态及四份中间完整存档冷恢复、真实在途刷新与1440／900像素前端检查有证据。[阶段报告与未完成项](docs/万家岭22单位连续会战与决策差异验收-2026-11-02.md)，证据`.cache/qa/wjl22-continuous-2026-11-02/`；270完整历史窗口不变，未上传或替换安装版。以下保留各前次时点记录。

## 阶段数值资料与万家岭1.4.0（2026-11-02，未发布源码）

新增有明确对象、日期、计量单位及统计口径的阶段数值资料，复用原生`retrieve_history(kind=measurements)`分页。万家岭1.4.0登记6条资料，新窗口与目标来源同步绑定；旧默认版、旧版本和旧绑定保留，未知初态不因数字出现而被填满。

9项新增回归通过；最终真实DSH以5次问答／6次工具读取覆盖全部6条，区分补充基数、每师选拔、接敌群体与退却人员／马匹，完整宿主世界未改。完整离线**150／150组、1734项unittest、0失败／0跳过**，含上下文退化与干跑探针，分组耗时合计912.67秒。新生成文件及插件语法检查通过。

已取回27张官方档案原图并检查清晰度，尚未完成逐字转录、数字入库或配准；全目录45场／57版本结构复核仍见默认57个局部模板中49个只有1—4单位，开局人数／装备事实仍缺载。不能以本项替代完整会战验收。见[实现、来源和验收限制](docs/万家岭阶段数值口径与全目录资料复核-2026-11-02.md)及[逐场复核CSV](docs/会战级资料逐场复核-2026-11-02.csv)。未上传或替换安装版，270完整历史窗口不变；下方保留前次时点。

## 实体分合兵前端与原生单位恢复（2026-11-02，未发布源码）

“兵团”侧栏接入正式实体预览／提交，与临时任务群区分；原请求重试、当前身份选择、旧草稿清理与资源／任务交接已有浏览器证据。真实推进发现Native单位最终JSON缺值，新增6项TDD回归，以同一绑定、同一操作共享一次格式恢复额度；不修补候选或降低思考强度。修复后两后端各从T1推进至T3，中间新进程冷恢复且沿原单位会话继续，原任务交付1→2→3；不是全历史或任务完成验收。

追加32分队边界先红后绿：修复默认重名，22项检查通过，实际32分队保存／合并25项通过；历史模式改用已载下级及余部，27项通过。最终构建主流程50项、后续重试／响应式18项通过。完整离线149／149组、1725项unittest、0失败／0跳过，含上下文退化与干跑探针，分组耗时合计920.04秒。最终前端类型检查／构建及33项桌面后端回归通过，14个完整QA存档经新进程冷恢复一致；原失败留档。完整结果和限制见[实体分合兵前端与原生单位恢复验收](docs/实体分合兵前端与原生单位恢复验收-2026-11-02.md)，证据`.cache/qa/formation-ui-2026-11-02/`。全目录45场／56版本结构盘点不等于史实核验；270完整历史窗口保持`not_run`。未上传、安装或替换用户程序。下方保留前次时点。

## 装填倒计时、Native纠错与界面口径（2026-11-02，未发布源码）

已修复DSH待机装填不流逝，以及射击账目未核对末发时刻的缺口；错误候选通过既有Native预览明确拒收，不由宿主修补。新增6项回归，`verify_fire_process.py`共23项通过。最终完整门禁 **148／148组、1719项unittest、0失败／0跳过**，含上下文退化与干跑探针，分组耗时合计965.92秒。

先后两个真实DSH隔离分支各完成3轮计时／射击；最终源码复测同时保持持续任务交付2／3／4并完成，完整分支和来源均冷恢复一致。旧分支脚本误下人工hold导致原任务失败的审计保留；不能用它证明任务完成，也未修改人工接管规则。原16帧中8处旧计时错误保持原样。

前端现在优先显示权威秒数；类型检查、生产构建及1440／900像素构建产物的22项只读浏览器检查通过。见[完整证据与限制](docs/装填倒计时与Native纠错验收-2026-11-02.md)，证据`.cache/qa/passive-cooldown-2026-11-02/`。实体分合兵的正式前端尚未接入，历史标定和270完整历史窗口仍未通过；未上传或替换安装版。下方保留前次时点。

## 分合兵跨阶段、当前映射与新增冷却缺口（2026-11-02，未发布源码）

新增7项组合回归通过。正式重试返回原始与当前身份映射；Native单位使用共享任务／阶段观察，mission字段从176263字符缩至8476，完整定义留在宿主。AFSIM7轮、DSH9轮完成三阶段、三次分合兵、原持续任务4轮及双方向目标，两个完整最终存档冷恢复一致。16次Native单位决策沿原会话继续。

离线**148／148组、1713项unittest、0失败／0跳过**，含上下文退化和干跑探针，分组耗时合计973.82秒，148组完整日志已归档。但追加真实16帧审计发现DSH有8处待命冷却未递减，**全功能仍未通过**；原数据保留，不能用离线成绩覆盖这项失败。史实标定及270完整历史窗口仍未验。

[实现、真实证据和修复优先级](docs/分合兵跨阶段与当前身份映射验收-2026-11-02.md)，证据`.cache/qa/converted-phases-2026-11-02/`。未上传、打包、替换安装版或重启用户服务；下方保留前次时点。

## 分合兵后的开放分支与独立Native会话（2026-11-02，未发布源码）

新增10项身份、批次隔离、保存／重开局与上下文回归通过；此前45项相关定向检查通过。正常分支保留实态、任务、队列、转换账与公开轨迹，独立生成Native会话，来源已完成批次不能当作子分支成功。AFSIM／DSH分别真实机动T7／T4，最终源码新进程完整恢复后沿原分支SDK会话待命T8／T5；来源世界和检查点保留。嵌套分支实际T9中持续任务取得1次交付，独立Agent再次新建会话，未复制来源记忆。最终源码完整冷恢复AFSIM T8／T9及DSH T5通过，最终完整门禁**147／147组、1706项unittest、0失败／0跳过**，含上下文退化与干跑探针，分组耗时合计938.47秒。147组日志及探针已归档，10份源码／探针、68项保护文件和3份原始／2份本轮来源检查点不变；45场／56版本结构盘点重现一致。

证据`.cache/qa/branch-identity-2026-11-02/`；[实现、原失败与后续要求](docs/分合兵开放分支与Native身份继承验收-2026-11-02.md)。转换后跨阶段、正式分合兵前端及270个完整历史窗口仍未验。未上传、打包或替换安装版；下方保留各前次时点。

## 正式编组提交与Native会话恢复（2026-11-02，未发布源码）

新增16项事务、上下文与异常恢复回归通过。正式API先重新计算并验证候选、写入检查点再更新内存，精确重试不重复写盘；只有完整提交、归属和命令交接记录才能恢复，裸候选仍拒收。旧构建记录缺ID、缺省代次投影、非零代次和实际分配绑定均有红绿回归。

有损合成副本两后端正常HTTP分兵、真实T2、合并和真实T3通过，最终源码完整恢复分别至AFSIM T6／DSH T3；两次DSH预览与报告均一次通过且世界指纹绑定。父级1次、两个新子单位首次各1次、冷恢复后各1次共5次Native单位决策通过，三个会话ID独立、父绑定保留。首次恢复复制错ID被拒收，世界／历史／队列未消费；宿主按会话绑定自己的单位，显式错ID继续拒收，没有修改失败响应。

最终完整门禁**146／146组、1696项unittest、0失败／0跳过**，含上下文退化与干跑探针，分组耗时合计857.03秒，146组日志与探针已归档。15份冻结源码／探针、68项保护文件、3份原始检查点均不变；45场／56版本盘点重现一致。原失败、中止与SDK最终字段审查单独保留，推理块不导出。证据`.cache/qa/formation-commit-2026-11-02/`，[完整验收及未完成项](docs/正式编组事务与双后端恢复验收-2026-11-02.md)。前端正式入口、转换后跨阶段与开放分支仍待验，270完整历史窗口均为`not_run`。未上传、打包或替换安装版；下方为各前次时点。

## 旧保障减员、实际提示与航空反馈（2026-11-02，未发布源码）

新增17项回归，修复前相关86项及提示修复后51项通过。粮食充足时不能以非战斗分类新增239人减员；旧饥饿每回合预算按编组份额检查，不强制扣人。分队余量须显式提交，实际DSH提示已加载版本与字段。航空当前池和任务费用可读，差错返回具体字段、提交／期初／应有值；成功AFSIM帧不再携带过期DSH当前标识。

真实整编／初始分队两帧、既有损失后拆分并交替DSH与AFSIM五轮、同地合并后原生第六轮共8个执行帧通过，原6000投入保持、累计非战斗减员12、时间10800秒。固定合成航空4／被俘10／地面0的预览及战报一次通过，独立Native只读查询与世界绑定通过。旧失败、中止和审查器问题均保留；不宣称通用提速、全文语义或历史标定。

最终完整离线检查**145／145组、1680项unittest、0失败／0跳过**，含上下文退化与干跑探针，分组耗时合计892.82秒；完整145组日志、结果及探针已归档`final-offline-gate/`。13份最终源码／探针／审查清单逐项相符，其中审查器更正单列，11份原冻结文件未改。证据`.cache/qa/sustainment-feedback-2026-11-02/`，[完整验收与后续要求](docs/旧保障减员与航空资源反馈验收-2026-11-02.md)。普通注册世界准入仍关闭，270完整历史窗口未验；未上传、打包或替换安装版。下方数字为各前次时点。

## DSH必要效能上界与混合损失（2026-11-02，未发布源码）

新增12项回归通过；最终离线**143／143组、1663项unittest、0失败／0跳过**，含上下文退化和干跑探针，分组耗时合计1148.82秒。10份冻结源码、68项保护及3份原始检查点不变；45场／56版本盘点一致。公开Native调用保留，完整组日志已归档。

原24发／239人候选现在被必要上界50人拒收，输入不改写。真实WSF整编／拆分均360发、50人；真实DSH四对四含原有待命共12单位，360发、44人，账连续并推进1800秒。固定合成航空4人／受降10人分账、两次只读解释通过，模型区分实际11与上界190，未声称历史标定。通过必要条件不代表确切伤亡或历史过程正确。

另有两项独立失败回归：旧模型可在粮食充足时新增大量非战斗减员（P0）；航空资源差错反馈缺少具体字段，真实组合曾29次拒收后才修正（P1）。它们尚未修复，不纳入上述全绿统计。正式转换、跨阶段、新单位Native会话和前端仍未准入，270完整历史窗口未验。见[约束、真实结果和下一步](docs/DSH火力效能上界与混合损失验收-2026-11-02.md)，证据`.cache/qa/fire-effect-admission-2026-11-02/`。未上传、打包或替换安装版。

## 编组实态执行与火力粒度（2026-11-02，未发布源码）

已将运行中身份候选接入隔离的真实AFSIM及Native DSH执行，复用现有MCP、预览与提交，保留原损耗及根资源账。新增13项回归、相关47项回归通过；最终完整离线门禁**142／142组、1651项unittest、0失败／0跳过**，含上下文退化及干跑探针，分组耗时合计1091.76秒。20份冻结源码、68项保护和3份原始检查点不变，45场／56版本结构盘点重现一致。全部组日志已归档。原生实测修复了拆分重复齐射额度、同足迹面积密度及旧执行回执误读；1／2／4／16份的炮击预算均为360发，含小数余量的目标损伤约49.98—50.83，尚不能代表历史标定或全部粒度通过。连续T3／T4帧通过。

真实DSH待命113.81秒后通过；炮击210.34秒后虽通过过程账和战报提交，却以24发炮弹给出239人减员，超出现有共同模型的保守上界，**效果验收失败，列P0继续修复**。离线全绿不能覆盖这一缺口。正式原子提交、跨阶段、新单位Native会话及前端仍未准入；270完整历史窗口保持未验。见[实现、真实偏差及后续门禁](docs/编组实态执行与火力粒度对照验收-2026-11-02.md)，证据`.cache/qa/formation-execution-2026-11-02/`。未上传、打包或替换安装版。

## 编组命令、组织与持续任务候选（2026-11-02，未发布源码）

新增21项会话接续和1项预览回归。旧新命令／组织叶子显式映射，人工意图与任务群接续，旧决策回执和原生会话保留，新单位不复制SDK会话。任务原定义／摘要保留，继承轮次不能跨分队相加；冲突命令、指挥、角色、单目标拆分和航空预约复制明确拒绝。重复任务回执整批拒收；活动观察器复用现有检查点过滤，内部只读命令检查复用同一世界证明，范围外仍不准运行。

三份已有真实T1状态经HTTP双页预览、完整候选会话和正常命令检查通过；最终源码独立进程冷恢复后再核对，两个新身份均有合法命令。仅装备QA副本通过正常API设置防御任务，原物理世界／历史不变。Native实际读取了该任务及两页预览；首次断言因装备返回正确的分类对象而非标量失败，原响应未改，随后逐类及总数核对原响应通过，没有重跑模型。所有拒收与夹具问题分开保留。

最终完整门禁**141／141组、1638项unittest、0失败／0跳过**，含上下文退化与干跑探针，分组耗时合计1098.19秒。8份冻结源码、68项保护和3份原始检查点前后相同，45场／56版本结构盘点重现一致。报告：[身份、任务计数与后续门禁](docs/编组命令与持续任务身份接续验收-2026-11-02.md)；证据`.cache/qa/formation-session-2026-11-02/`，全部141组日志及探针已归档。

这是候选接续，本轮没有新物理回合。实际平台重建、原子运行提交、转换后跨阶段及前端操作尚未接通，270个完整历史窗口仍未验；未上传、打包或替换安装版。下文是各前次时点成绩。

## 编组候选的身份与过程接续（2026-11-02，未发布源码）

新增19项过程回归和1项预览回归通过，另103项相关回归通过。三个冻结身份校验点共用经重验的有效身份，候选接续参与／战役记录、原根到场时刻、预置渡口通路及等价目标观察；目标里程碑、保持时间和原投入分母保留，非等价重组与在途请求明确拒绝。普通宿主仍禁止将这种候选接纳为运行会话，内部校验标志不向模型或前端开放。

三份既有真实T1状态经正常HTTP双页预览、完整候选校验和JSON恢复通过；原世界、历史、命令、组织及预览前后存档字节相同。实际Native问答21.77秒，两页公开工具结果一致，正确回答当前8661人、累计战斗减员1339人、装备164件，并明确尚未执行。首次HTTP早于测试服务就绪而连接失败，原记录保留，就绪后复测通过；本轮没有新物理回合。

最终完整门禁**140／140组、1616项unittest、0失败／0跳过**，含上下文退化与干跑探针，分组耗时合计1009.96秒。13份冻结源码、68项保护文件及3份来源检查点前后不变；45场／56版本结构盘点重现一致。见[过程策略、原失败与后续门禁](docs/编组转换的身份与过程接续验收-2026-11-02.md)，证据`.cache/qa/formation-continuity-2026-11-02/`，全量分组日志已归档。

命令／持续任务／平台事务、转换后的跨阶段身份、有代价重组和实际分合界面仍待接通，270个完整历史窗口仍未验。未上传、打包或替换安装版。下文保留各前次时点成绩。

## 唯一归属与身份候选（2026-11-02，未发布源码）

新增25项根账／身份回归及2项转换回归，相关140项通过。冻结初态的人员及分类装备投入以互斥整数份额登记；逐事件重验拒绝复制、重复消费、漏计及重新摘要的伪造归属。修正原宿主接受未登记运行中分配元数据的问题，完整检查点对照有证据。历史正例复用私有会战窗口选择第74军，验证第51、58师及未知余部；所有数量、部署是QA估计，原史料及发布窗口未变。

三份已有真实T1执行检查点复制后经正常HTTP预览核账，主战局、历史、命令、组织及存档字节未改，没有新推进回合。实际Native问答读取两页归属证明，准确区分当前6／候选7实体和未执行状态。完整候选JSON恢复后归属一致，宿主仍因参与登记未迁移而拒绝接纳，未开放实际分合兵。

最终完整门禁**139／139组、1596项unittest、0失败／0跳过**，包括上下文退化和干跑探针，分组耗时合计964.06秒；7份冻结源码、68项保护及3份来源检查点均不变。45默认／56版本结构盘点显示默认仅5场有同阶段父子在场记录、共13组且覆盖未知；计入非默认版本为6场，数量及装备事实缺载，不能据算法可用宣称所有历史分兵可用。

见[实现、实测与后续契约](docs/运行中编组唯一归属与身份候选验收-2026-11-02.md)，证据`.cache/qa/formation-ownership-2026-11-02/`。270项完整历史窗口仍未验，未上传、打包或替换安装版。下文是前次分项成绩。

## 有损实态分合兵预览（2026-11-02，未发布源码）

新增27项回归，接通当前人员／装备／库存守恒计算、历史下级／余部约束及HTTP／Native只读分页。真实AFSIM与DSH各一轮后分别累计减员1339／1106人，两页预览账目一致，主战局／历史／命令／组织不变；另建非零分类装备AFSIM局验证实际143件可用、12件待修、9件毁损与各类余量的分配。全部是合成QA估计，未作历史效能标定。两局完整检查点经新进程冷恢复一致，真实Native问答分别读取两页并明确未执行分兵。

实际修正新模块的回执／装备来源标记兼容，以及原Native快照遗漏`product_mode`／`role_epoch`导致的用途和ID错误。第一次模型问答失败及各次预览拒绝保留；模型在失败预览后给出的总账相等结论没有通过验收。两次中断的旧源码检查不计最终通过。

全量首轮**137／138组通过**，唯一失败是旧工具白名单断言未同步；只更新该断言后，该组25项复测通过。综合有效结果为**138组、1569项unittest、0项未解决失败／0跳过**，含上下文退化和干跑探针。冻结8份源码前后不变，白名单测试的后续修订另留指纹。原全量`final-offline-gate/results.json`仍如实记录1组失败；`acceptance-results.json`明确合并这次定向复测，没有把首次运行改成全绿。三个检查点及全部两页提案经新进程恢复一致。

详见[验收记录与后续准入契约](docs/有损实态分合兵预览与准入契约-2026-11-02.md)，证据`.cache/qa/formation-conversion-2026-11-02/`。`runtime_admitted=false`，没有运行中实际分兵、任务／目标迁移或分合兵UI；完整历史270格不变。未上传、打包或替换安装版。下方各节保留原时点成绩。

## 同世界跨阶段、撤销与返场（2026-11-02，未发布源码）

最终完整门禁**137／137组、1542项unittest、0失败／0跳过**，含上下文退化与干跑探针；逐组耗时合计782.76秒，3份运行时／夹具／回归源码前后指纹一致。新增8项交错回归；修正参与限制提示中的状态名称，没有改变人工命令优先和阶段规则。

真实AFSIM9轮、DSH7轮完成受击、部分撤出、真正撤销命令、跨三阶段、场外等待、新进程冷恢复、部分返场及原任务续行一次。各自637／533减员账和装备保留；同一DSH Native会话跨冷恢复并发生一次原生压缩，模型引擎耗时合计365.15秒。正常前端场外／返场92项及实际运行中进度条检查通过。人工下达待命会接管旧任务，撤销临时命令则可保留原任务；未覆盖的蓝方仍会触发DSH规划，旧QA错误输入及404／409记录保留。

[实现、真实轨迹与边界](docs/同世界跨阶段与撤销返场验收-2026-11-02.md)，证据`.cache/qa/boundary-lifecycle-2026-11-02/`。这是固定实体集合的组合检测；阶段三仍有目标未完成，45场270完整历史窗口未验。跨运输／渡运、退役／场外初始增援、K05物理分合与历史标定仍未完成。未上传、打包或替换安装版；下方为原时点记录。

## 有据战报与原生反馈（2026-11-02，未发布源码）

最终完整门禁**136／136组、1534项unittest、0失败／0跳过**，含上下文退化与干跑探针；逐组耗时合计712.06秒，7份源码／测试／样本指纹前后相同。新增16项库存／射击范围回归及3项Native战报回归。具名零库存、限定后段停火可核对；模糊说法不自动放行，程序摘要保留明确来源的余额与首末发。现有Native `submit_turn_report` 返回已知断言反馈，最终读取器再核对。真实新DSH局两次正文拒收后沿同一个有效预览修正，第三次通过；一轮只提交一次，不由宿主修正文句或数值。

实际原生交战、两次真实DSH、正常前端36项及三局新进程冷恢复有分项证据。第一次DSH仍回退，原失败保留；第二次约145秒、6步、41400聚合token，已知断言筛查通过不等于全文准确。完整门禁最终成绩及边界见[本轮验收](docs/有据战报与原生反馈修复验收-2026-11-02.md)，证据`.cache/qa/report-supported-claims-2026-11-02/`。68项项目保护和45场270未验窗口保持。未发布、打包或替换安装版；下方为原时点记录。

## 作战区边界与场外往返（2026-11-02，未发布源码）

最终完整门禁**136／136组、1515项unittest、0失败／0跳过**，含上下文退化及干跑探针；逐组耗时合计887.61秒。18份源码／契约门禁前后指纹一致，68项项目保护未变。新增15项领域回归，旧参与状态24项保持；Vue类型／构建通过，旧大块JS提示仍在。

可选`operation-boundary-1`明确区分作战区与原物理世界，沿登记通路实际出入后结算`offmap`／返场，旧局不迁移。六个有来源身份的明确QA参数经过两后端各12轮／72小时，含场外6小时和另两天等待、原伤损保留与粮食扣账；AFSIM减员720人后保持9280，DSH减员884后保持9116，返场粮食均63.2。它们是不同教学解算，不是历史标定或同效能通过。DSH曾因QA比较可选0字段停测，从已提交T+2续跑，不能称无中断长稳。4次原生压缩后账仍连续，未自写compact，也未验证满256K容量。

另3轮实际原生验证区外可受击；5轮原生验证原任务暂停／新进程恢复；2轮短缺阈值敏感性验证区外非战斗减员不混入伤亡。正常前端通路下令并实际退出15项、编辑器真实组件宽窄屏23项、两后端冷恢复后正常应用只读26项通过；后者无写API，两局全世界相等。正式问答2例实际全名单／详细通路读取与数值核对通过；3次字符串布尔值错误经工具拒收后纠正，不放宽校验。图形已查看。

证据`.cache/qa/operation-boundary-2026-11-02/`，136组全日志在`final-offline-gate/`。[契约、原失败和范围](docs/作战区边界与场外往返验收-2026-11-02.md)。新X35：有库存／火力账支持的耗尽、时段停火说明仍可能被笼统筛除，已留真实样本，下一步TDD修复；扩展解释不称全文准确。退役、开局场外增援、复杂途中／跨阶段、完整配置向导生成与45场270完整窗口仍未验。未上传、打包或替换安装版；下方为此前时点记录。

```bash
python verify_operation_boundary.py
npm --prefix frontend run typecheck
npm --prefix frontend run build
.cache/qa/release-v3.2.0/venv/bin/python verify_all.py
# 实际Native用例，仅使用隔离QA数据；每次保留原目录，勿覆盖已有结果
PYTHONPATH=. python tools/qa/operation_boundary_attack_native.py --live
PYTHONPATH=. python tools/qa/operation_boundary_tasks_native.py --live
```

## 正式态势问答与多单位标图（2026-11-02，未发布源码）

最终全量**135／135组、1500项unittest、0失败／0跳过**，含上下文退化与干跑探针，逐组耗时合计837.39秒；5份本轮变更源码／回归文件指纹前后一致。新增7项单位身份与重叠几何TDD回归。Vue类型／生产构建通过，既有大块JS提示仍在。

正式`/chat`两局分别实际读取34单位三页，回答匹配各自true／false目标条件，整个世界不变；原裸模型探针失败保留，它绕过了正式`analysis_prompt`。两次耗时77.20／48.34秒，不代表一般解释或速度验收。原生日志按任务ID、过程ID和时刻准确绑定，离线公开证据重核也通过；没有修改后端问答逻辑。

实际MapView加载22／34单位快照、1440／900宽度163项，正常34单位应用逐个打开指挥面板73项，筛选／键盘／选点与窄屏补充17项通过。没有接口写入或坐标挪动，选择和分组不改变物理世界。可控断网降级明确没有道路／高程，不能代替地形验收。另8组真实AFSIM补齐蓝方目标及红蓝初始分队对照，每例独立30分钟，划分不重复累计父编组；不是运行中分兵或历史效能标定。

证据`.cache/qa/state-observation-map-2026-11-01/`，完整135组日志在`final-offline-gate/`。[实现、原失败与范围](docs/态势问答复核与多单位标图验收-2026-11-02.md)。68项项目保护未变，两份QA世界再次核对相同；270完整历史窗口保持未验。K04真实场外、K05物理分合、K07交通／货批／C2及历史标定继续推进。未上传、打包或替换安装版；以下为此前时点记录。

```bash
python verify_map_units.py
npm --prefix frontend run typecheck
npm --prefix frontend run build
.cache/qa/release-v3.2.0/venv/bin/python verify_all.py
# 只复核保留的公开证据，不产生新模型请求
PYTHONPATH=. python tools/qa/state_map_evidence_review.py
```

## 分片续接与会战迟滞入口（2026-11-01，未发布源码）

检查点核心全量133／133组、1484项通过后，真实前端验收发现`campaign+delay`前后端准入和目标结算不一致；已以显式`defensive-delay-1`修复，旧局规则与哈希不迁移。新增18项恢复／完成想定冷读回归及7项目标契约回归通过，目标修复后87项相关回归通过。最终全量**134／134组、1493项unittest、0失败／0跳过**，含上下文退化，逐组耗时合计692.98秒；17份运行源码与回归文件门禁前后未变。逐组日志另存`final-offline-gate/`。

明确QA重验导入旧20单位、实际模型续建14单位及全量校验／AFSIM34实体装载通过；另一次独立从零生成34身份通过：10个Native Agent、11阶段、10次有效写入、无应用层回执补救；全量校验／实际34实体装载通过，生成耗时822.54秒，仍慢。新想定实际前端进入后，红蓝各移动一支部队、其余待命禁火，六小时推进和新进程冷恢复通过。真实前端重新读取想定、明确改规则并重验、建立34单位／34军标战局通过；API双边34条待命禁火＋前端推进六小时，时钟准确21,600秒，独立后端冷恢复整个世界相等。4个独立34实体原生对照验证存续／出口与未来到场。它们不是完整51日反扫荡或历史兵种标定。

实际通用DSH查询未按要求读取态势工具，多个答案为null，事实核对不通过；CLI浏览器会话关闭也保留原记录，不宣称稳定性全验。前端类型／构建通过，68项项目保护未变。报告与全部失败边界见[本轮验收](docs/分片想定检查点与原生会话续接验收-2026-11-01.md)，证据`.cache/qa/scenario-resume-2026-11-01/`。45场270个完整窗口仍未验；未上传、打包或替换安装版。下方为历轮时点记录。

## 会战准入与航空可用时段（2026-11-01，未发布源码）

最终离线**132／132组、1468项unittest、0失败／0跳过**，含上下文退化，逐组耗时合计518.49秒；20份源码门禁前后未变。13项航空时段、7项准入／Native字段反馈回归覆盖严格阶段、显式累计范围、未到／退出禁用、返场时间、原子拒收与有界路径错误。

实际AFSIM局部两轮及冀中34地面身份＋1航空池两轮通过，后者是明确统一步兵数值QA，不是历史兵种效能；正常前端13项选择检查通过。首次34身份真实DSH生成公共条件反复拒收，已保存并原生取消；精确字段反馈后独立重试已保存20／34单位，第6片未调用更新工具就返回参数文本，HTTP502拒收，完整生成未通过；已验证前缀仍缺持久化续接。前端类型／生产构建通过，分块体积提示仍在。

新目录45场／56版本／292组合，212可配置、80未准入，各场跨版本至少一项可配置；默认局部的史实保护不放宽，45场270完整窗口仍未验。证据`.cache/qa/scenario-admission-2026-11-01/`；[实现、原失败与验收边界](docs/会战准入选择与航空可用时段验收-2026-11-01.md)。项目配置／旧局等68项保护未变，未上传、打包或替换安装版。下方为历轮原时点记录。

## 固定输入与Native分片生成（2026-11-01，未发布源码）

最终全量**130／130组、1448项unittest、0失败／0跳过**，含上下文退化，逐组耗时合计536.98秒；新增16项固定输入回归通过；早期116项及类型修复后54项相关检查分别留证。中途保留了极大整数溢出负例和一次129／130门禁：后者暴露旧转移测试的模拟结果与请求结束模式不一致，修正夹具并增加宿主拒收负例后全绿。

生成前可通过表单固定数值，沿原DSH Native工具与分片版本核验，冲突补丁原子拒收。真实三身份生成保持23个固定值、偏差0，故意错误时率不改revision，另两次普通错误经工具拒收后修正。实际编辑／解除／再固定13项、最终生产界面16项、三单位六小时推进及冷恢复通过；最后界面回归复用实际生成响应，不能算新模型调用。类型／生产构建通过，单块体积提示仍在。

证据`.cache/qa/fixed-parameters-2026-11-01/`，完整门禁`final-offline-gate/`；报告[固定输入、失败和范围](docs/固定参数约束与DSH分片生成验收-2026-11-01.md)。68项项目保护文件未变。全局DSH旧设置被迁移为`.imported`，原字节完整且两项模型设置与headless配置语义相同，迁移写入进程未确认；因此不声称11项全局文件全部未变，未覆盖式回滚新配置。历史标定、完整会战与270格仍未验；未上传、打包或替换安装版。下方为历轮原时点记录。

```bash
PYTHONPATH=. .cache/qa/release-v3.2.0/venv/bin/python verify_all.py
PYTHONPATH=. python verify_fixed_scenario_inputs.py
# 以下复核先前保留的真实请求、公开工具回执及AFSIM装载证据，不调用新模型
PYTHONPATH=. python tools/qa/fixed_inputs_review.py
```

万家岭另以正常前端固定22单位人数，真实Native6单位片／共8阶段及22实体装载通过，固定值偏差0；2次补丁JSON错误经拒收后修正。一小时人工双边待命后22账连续、耗粮15.4工作量；最终新进程同时恢复3／22单位检查点通过。源于可选1.3计算先验，不是完整五日历史交战或提速验收。

本轮新增只读目录复核：45场／56版本／292组合，209可配置、83未准入；默认入口43／45可配置，冀中与武汉默认入口列X30。22个军标当前形成8个连通分组（含单独标记），列X31。新一轮22单位120小时待命资源测试20轮／3080事件无失败恢复，范围受限，不关闭完整历史或X24。最终前端筛选索引及前置反馈残留修复后另跑类型、构建与16项UI回放；不是后端全量门禁后的全栈复跑。

## 定时补给与长窗口资源（2026-11-01，未发布源码）

最终完整门禁**129／129组、1432项unittest、0失败／0跳过**，含上下文退化，逐组耗时合计465.50秒。新增可选`scheduled-supply-1`：固定时点到货、逐段耗粮、同仓共享装卸能力与车辆周转上限；旧局和默认配置不迁移，AFSIM执行、DSH候选沿原Native工具校验。

实际AFSIM六小时不同拆步103轮通过；到货后续射击耗弹22，对照旧轮末2；22单位120小时20轮／3080事件**恢复后**账目复核通过，不算无中断或完整五日历史交战。修复原生库存浮点越界、0.001秒初始化装载和相邻阶段补给节拍重置；最后3项实际原生补测验证阶段锚点及共享额度。

真实DSH独立六小时21事件通过，先有2次错误预览被拒后修正；真实前端生成3阶段／2次更新，表单改1800秒后实际装载和推进六小时、39事件通过。最终生产界面15项检查及1440／900截图通过，生成响应复用且校验真实，另于首次真实模型过程留证；类型／生产构建通过，仍有单块体积提示。**自然语言指定参数仍有20处数值偏离，模型自由说明残留旧轮末表述**，不能称数值指令或解释全通过。

报告：[定时补给与长窗口验收](docs/定时补给与会战长窗口资源验收-2026-11-01.md)；证据`.cache/qa/supply-schedule-2026-11-01/`，完整门禁`final-offline-gate/`。具名货批在途、道路／渡运共享容量、分类站点库存、独立C2和历史标定仍未完成；45场270格保持未验。未上传、打包或替换安装版，下方为历轮原时点记录。

```bash
PYTHONPATH=. .cache/qa/release-v3.2.0/venv/bin/python verify_all.py
PYTHONPATH=. python verify_supply_schedule.py
PYTHONPATH=. python tools/qa/supply_schedule_native.py --live   # 实际AFSIM103轮
PYTHONPATH=. python tools/qa/supply_schedule_final_native.py --live
PYTHONPATH=. python tools/qa/supply_schedule_dsh.py --live      # 当前配置真实模型
```

## SDK升级、会战估计与多仓绑定（2026-11-01，未发布源码）

最终完整QA门禁**128／128组、1419项unittest、0失败／0跳过**，含上下文退化，逐组耗时合计489.73秒。使用同时具备桌面与Streamlit依赖、匹配SDK／runtime`0.2.1rc5`的QA环境；桌面环境此前缺依赖的失败记录保留，单独补齐原有pymavlink所需lxml后，两环境依赖检查通过。门禁不调用真实模型。

万家岭新增可选窗口1.1—1.3：显式估计、固定双边目标图、22互斥计算单位，不填充史实未知兵额。真实模型从前端完成1.3生成与装载；人工双方2炮击／20待命再由前端推进一小时，22单位及人员装备账连续、目标仍active。地图目标选点和14条提示遮挡均有浏览器红绿证据；前端类型／生产构建及四份生成一致性通过。完整五日与历史标定不由此通过。

仓库绑定修复新增8项回归：旧结算／AFSIM按声明ID取仓，原生与DSH逐仓对账，观察分页显示绑定和余额，混规则对照拒收。**9项真实AFSIM执行**验证连续出库、空仓和未绑定仓不被借用；**真实模型3页／6单位只读核对**通过，未改世界。其他分类物资仍为阵营池，货批、共享运力、时率及独立C2未完成。

本机DSH源码与主要SDK环境已升级；真实SDK生命周期及rc2→rc5恢复通过。**上游SDK为235通过、2失败、3平台跳过**，缺插件初始化预期失败单独保留；本地运行时wheel超过PyPI100MB门限，不能称正式发行验证通过。Superagent采用适合领域插件的原生会话／事件机制，未加载完整编程bundle。11项DSH与68项项目保护文件均未变。

记录：[SDK／Superagent](docs/DSH-Superagent适配评估与SDK升级-2026-11-01.md)、[会战先验与前端](docs/万家岭数值先验与双边任务准入-2026-11-01.md)、[多仓修复](docs/多仓绑定与逐仓回执修复验收-2026-11-01.md)。最终离线证据`.cache/qa/wanjialing-estimates-2026-11-01/supply-binding-complete-offline-gate/`，汇总`verification-summary.json`在其上级目录。45场270个完整窗口格仍为未验；未上传、打包或替换GenTactix安装版。下方旧成绩保留原时点。

```bash
PYTHONPATH=. .cache/qa/release-v3.2.0/venv/bin/python verify_all.py
PYTHONPATH=. python verify_supply_binding.py
PYTHONPATH=. python tools/qa/supply_binding_native.py --live  # 真实AFSIM，独立QA数据
# --native-run使用上条命令输出目录；本项会调用当前配置的真实模型
PYTHONPATH=. python tools/qa/supply_binding_model.py --live --native-run .cache/qa/supply-binding-2026-11-01/native/1793523731881437926
```

## 万家岭会战窗口准入（2026-11-01，未发布源码）

全量离线门禁 **126／126组、1393项unittest、0失败／0跳过**，含上下文退化，逐组耗时合计1044.32秒。该门禁包含前16项窗口回归；随后空快照与Native skill一致性补成18项窗口专项，99项相关回归通过，最终技能文字更新后36项再次通过。后续检查不与1393累加，也不把早先门禁当成所有后续修改均曾全量复跑。

新增可选万家岭6—10日窗口：绑定史料1.3.0、39参考身份、22计算候选及5方向；未知资源和部署仍待显式估计，默认／旧局部不迁移。正常前端15项、最终两次真实Native只读和22单位AFSIM等待一步通过；新进程无实时史料／窗口注册表恢复通过。已有DSH历史单位skill同步窗口契约，修正两处已过时的持续任务描述，继续复用原Native工具与宿主状态。

生成一致性四项通过；67份保护项不变。完整五日过程、历史标定、运行中物理分合及45场270格验收未由此关闭。见[计划、事实边界与验收](docs/万家岭会战窗口准入与验收-2026-11-01.md)，证据`.cache/qa/campaign-window-2026-11-01/verification-summary.json`。未上传、打包或替换安装版。

```bash
python tools/build_wanjialing_window.py --check
python verify_campaign_windows.py
python tools/qa/campaign_window_native.py --live  # 真实模型与原生一步；非完整五日历史验收
```

## 资料定位传递与首批长征补核（2026-11-01，未发布源码）

运行代码全量 **125／125组、1377项unittest、0失败／0跳过**，含上下文退化，逐组耗时合计704.82秒。新增14项来源传递／过滤／预算回归；首次真实查询的证据缺失失败和后续QA格式不符分别留证。最终两个真实Native只读问询收到完整所问证据并正确区分数量范围，源帧不变。

两系列CSV及Markdown保留定位字段；开放模式的派生时间线／战损段继承原过滤。长征湘江、乌江52行补核，空映射164→138，另5行部分覆盖；其他13卡与45场完整计算资料继续准入。门禁后仅校正单卡3时半／17时显示顺序，事件值与精度不变，51项相关回归及生成检查通过。运行代码及根测试未在门禁中途修改，5项QA／README／资料顺序差异另列，不用旧输入指纹冒充最终文件。

见[核读、失败与验收范围](docs/史料定位传递与长征首批补核验收-2026-11-01.md)，证据`.cache/qa/long-march-source-admission-2026-11-01/`。未改用户原局／配置、45场默认或历史初态版本，未上传、打包或替换安装版。完整会战、分合兵、历史效能、X20／X24和Windows均未由本轮关闭。以下是各轮原时点记录。

## 已知战报误报与九份裁决说明（2026-11-01，未发布源码）

最终全量 **124／124 组、1363 项 unittest、0 失败／0 跳过**，含上下文退化，逐组耗时合计 752.58 秒。新增 21 项断言回归、3 项文档契约；修复否定满编、已登记目标方向及采样／里程碑误报，并保留真正错误断言负例。九份抗美援朝说明按 geo-5 更新，参数头和数值不变。

原三轮实际文本重审、新 Native T+6 正常前端 13 项、AFSIM 非回归一轮及三个 QA 对局冷恢复通过。新正文直接显示；逐项核对 13 组量值，但“未发生接触”缺完整观测账支持，X20 通用解释仍开放。单轮 38.315 秒不作性能或长稳通过；X24、完整会战、运行时分合兵、历史标定及安装／Windows 未关闭。

详见[本轮验收及后续顺序](docs/战报筛查与裁决说明校准验收-2026-11-01.md)，证据 `.cache/qa/report-claim-screening-2026-11-01/`。225 份源码及 134 份保护项门禁前后不变；用户配置、原局、历史默认和 AGENTS.md 未改，未上传／替换安装版。以下数字保持各轮原时点。

## Native完整战报候选与JSON拒收（2026-11-01，未发布源码）

最终全量**122／122组、1339项unittest、0跳过**，含上下文退化，逐组耗时合计722.34秒；新增15项有界JSON恢复及16项Native报告回归。前端类型和生产构建通过。新增`submit_turn_report`复用Cordis注册及当前Agent公开预览事件，与宿主世界／操作／正文指纹绑定，不写第二套状态或提前提交；旧JSON仍严格解析。

真实前端38项、同一T+2检查点继续的三轮Native报告、一次自由文本故障注入、约251毫秒原生取消及重试、AFSIM非回归一轮通过。三轮已提交世界哈希与预览一致；模型仍medium／65536输出／262144上下文。耗时约107—158秒，未获得提速或长稳通过。此前仅有界恢复版121组／1323项及其真实重试失败均保留，不当最终成绩。

三轮自由解释仍触发筛查回退，并确认“而非核定满编”“两个方向的前置目标”“完成采样但条件未达成”的误报；X20解释与X26筛查分开继续。完整会战、场外／重编、历史标定、45场及安装／Windows未验收。详见[报告](docs/Native战报候选与JSON拒收修复验收-2026-11-01.md)，证据`.cache/qa/dsh-output-recovery-2026-11-01/`。未改用户配置、原局或历史默认，未上传或替换安装版。以下均为各轮原时点记录。

## 同世界退出／返场与原任务接入（2026-11-01，未发布源码）

参与方式已接命令、编组、持续任务、两后端、宿主评分、观察、战报和地图。原队列红例及暂停任务漏交等待命令的实际失败均保留并修复。运行时源码全量120／120组、1308项、0跳过；随后修正正装备测试夹具后13项领域回归通过，前端类型和生产构建通过。实际AFSIM／DSH各8轮，另有正装备原生8轮、两成员群控11项、最终单位前端28项、真实自然语言和只读后方受击证据。

长距离三段返场曾有原生进程早退，恢复后完成，不能称无中断通过；DSH正文仍有“未接敌／缺弹”等泛化，通用解释待验。仅同世界后方待命／重新投入通过，真正场外六小时／两天、换装重编、完整会战与45场逐场验收未完成。来源、失效尝试、模型与UI范围见[接入验收](docs/单位参与状态与退出重返接入验收-2026-11-01.md)。未替换安装版或上传。

后续DSH正装备补测首轮无装备损伤，未满足有损前态；第二轮真实调用虽`completed`，最终JSON解析失败，正常API拒收并保留T+1世界。该补测未通过，列X25，不影响此前八轮分项证据，也不能被120组离线通过覆盖。当前[主规划](docs/会战级多层编制与分合兵改造规划-2026-10-31.md)和[任务检测基线](docs/会战级改造执行任务与检测基线-2026-11-01.json)将真实可靠性列为K00准入。新一轮只读目录及四项生成一致性检查通过，不等于重新核读全部历史原件。

规划复核另跑24项参与状态／集成／路由及28项历史资料契约回归，均通过；45行CSV、13包依赖、270状态格、90个待执行干预和本地引用已校验。331项文档一致性检查不计作功能验收。记录见`.cache/qa/campaign-plan-final-review-2026-11-01/`；本轮未改变运行代码或历史数据，没有重新执行全量120组、真实模型或安装版。

## 会战改造修复前快照（2026-11-01，当时新增能力接入未通过）

本轮独立重跑：118组中117通过、1失败，1294项unittest有1项错误、0跳过，逐组耗时合计505.74秒。失败项为`verify_unit_participation`的队列接入测试：`commands.replace_queue`尚不接受新增`participation`字段。其余既有回归通过；领域草案不能当退出／返场业务完成，此前117组／1284项全绿是该草案之前的成绩。

45场、56版本结构及模板健康无非预期异常，抗日战争／长征／万家岭1.3.0生成一致性通过。本次未做真实模型新调用、浏览器、完整历史全流程、前端构建或安装替换。执行计划、逐场资料要求和检测门槛见[深度复核](docs/会战级深度复核执行基线-2026-11-01.md)、[主规划](docs/会战级多层编制与分合兵改造规划-2026-10-31.md)及[检测矩阵](docs/会战级改造验收矩阵-2026-10-31.md)。证据：`.cache/qa/campaign-deep-review-2026-11-01/`。下文历次通过范围按原时点保留。

## 万家岭来源配属与后续过程（2026-11-01，未发布源码）

新增可选1.3.0，39个来源身份、25条事件、5条关系；修复新增事件未进入冻结回放的连接。默认和旧版不变，原数值开局仍为6身份，新增片段不冒充完整会战部署。

最终**117/117组、1284项unittest、0失败／0跳过**，含上下文退化；新增12项、相关57项、45场56版本模板健康及生成一致性通过。实际DSH三组来源查询／4次Native读取通过；正常前端和原生外部回执走完27帧、116项交互检查，冷恢复一致。本组AFSIM是来源帧装载，战斗实体0，不是物理会战或历史战损验收。900宽度完成提示视觉拥挤另记X21，通用解释X20继续开放。

见[完整证据与边界](docs/万家岭会战资料与后续过程增量验收-2026-11-01.md)。命令：`python verify_wanjialing_campaign_sources.py`、`python tools/upgrade_wanjialing_130.py --check`；真实来源探针为`python tools/qa/wanjialing_campaign_sources_live.py model --live`，会使用当前模型配置，不能与离线门禁混称。未改用户配置／原局／默认索引，未上传或替换安装版。下方成绩保留各轮当时范围。

## Native过程预览、结算与取消（2026-11-01，未发布源码）

最终门禁：**116/116组、1272项unittest、0失败／0跳过**，含上下文退化；预览定向28项、前端类型／生产构建通过，现有766.19 kB分块提示保留。新增`turn-settlement-2`区分粮弹毛收支、人员账、派生补给指数、未来目标采样与轮末阶段激活。

真实DSH通过Native工具预览、读取结算、引用同操作候选并提交；正常前端完成12轮／10个QA阶段及原任务连续，另有两引擎双向交火、预览后原生取消（约681毫秒确认）及重试、5局冷恢复和恢复后6项界面检查。较早长链含模型重试与战报回退，不算无中断稳定性；最后修订按独立新轮次范围复验。

**通用文字解释仍未通过**：实际首轮仍把未采样的未来方向泛称未满足，并有耗粮算法解释错误；X20继续开放。六历史身份的人员、部署及阶段为QA估计，不能代替完整万家岭或45场历史效能验收。报告见[真实证据和限制](docs/原生过程预览与战报结算验收-2026-11-01.md)，结果在`.cache/qa/turn-settlement-2026-11-01/`。未上传、打包或替换安装版，未修改用户配置、原局及默认史料。

离线运行`python verify_turn_settlement.py`及`python verify_all.py`。真实探针为`python tools/qa/turn_settlement_model.py --live --rounds 2`，会使用当前模型配置；HTTP隔离工具为`tools/qa/turn_settlement_live.py`，配套`tools/qa/turn_settlement*_browser.js`记录真实前端。既有证据目录不得静默清空重测，先检查端口、存档和冻结输入，完整运行步骤见工具源码。以下数字均保留各轮当时范围，不累加为当前通过率。

## 情报时效、侦察回执与分值精度（2026-11-01，未发布源码）

最新门禁：**115/115组、1244项unittest、0跳过通过**，含上下文退化；联动106项、前端类型/生产构建通过。新增`verify_c2_observation.py`13项：实际180→1830错误、漏老化、命令不等于刷新、真实时长/小数、合法/阻塞/越界回执、收令前刷新、恢复联络、连续置信值及冷JSON。人员、装备和整数物资口径未放宽。

真实AFSIM最终8窗口通过：30秒、15/30分钟、侦察后老化、短回合未收令、旧火力版本、低置信值不抬高；30分钟与两轮15分钟的年龄及原生置信值一致。实际DSH由原T+10冻结世界分别待命和侦察，最终源码得到210分钟与25分钟；侦察分支先因粮账错误拒收，重试后通过，不算无重试长稳。正常API实际三轮、前端10项、两局冷恢复及恢复后10项通过。

详见[修复与真实证据](docs/情报时间计量与刷新回执修复-2026-11-01.md)，证据`.cache/qa/c2-observation-2026-10-31/`。自由战报三类已见错误、独立通信网络/指挥原点、实体退场重入及完整历史过程仍未完成。未上传、未替换安装版，未修改用户配置或对局。下方“最新/当前”数字均是当轮记录。

## 单世界会战阶段与跨阶段原任务（2026-10-31，未发布源码）

最新门禁：**114/114组、1231项unittest、0跳过通过**，含上下文退化；前端类型/生产构建通过，较大JS分块提示保留。新增`verify_campaign_lifecycle.py`14项及过程JSON两项，覆盖10阶段12轮、间隙、未来目标、幂等、冷恢复、原任务连续、来源依赖、非法状态/模型效果、只读分页和合成派生。

实际AFSIM由浏览器推进12轮、10阶段及90分钟间隙，76项通过；最终源码阶段说明7项、DSH结果读取10项通过。真实DSH Native查询8次工具读全阶段/目标；另一个真实DSH局第8轮拒收后，从原T+7检查点恢复至T+12，最终粮56、任务12次。5局正常停启恢复保持世界/战报/任务视图和失败记录一致。**DSH无中断长稳未通过；人工核读仍发现粮弹与目标措辞、`intel_age_min`量纲异常，自由解释/C2未通过。** 未把验收阶段称作完整万家岭史实，未自动迁移45场，尚无增援/退场重入/重编。

详情见[阶段链验收及实际失败](docs/单世界阶段与跨阶段任务验收-2026-10-31.md)；证据`.cache/qa/campaign-lifecycle-2026-10-31/`，含`resumed-results.json`、`manual-quality-findings.json`及`final-cold.json`。源码未上传、未打包、未替换安装版。下列较早“当前”数字及限制均为各轮当时记录，不替代此处最新分项范围。

## 战报回合与宿主目标对齐（2026-10-31，未发布源码）

当前最终门禁：**113/113组、1215项unittest、0跳过通过**，含上下文退化；定向72项通过。`verify_output_consistency.py`新增11项，覆盖实际第二轮被称首轮、首轮被否定、已完成目标待确认、通称未评分、条件/依赖/锁存、历史/条件句反例及零弹药耗用正负例。

真实AFSIM两轮、DSH两轮和最终源码新模型首轮有分项证据；修复中独立首轮自动筛查虽通过，人工发现新语义失败，原件保留后新增TDD及独立实测。实际前端24项通过，重启后4局物理世界/战报/任务视图摘要一致。完整会战、通用解释与历史标定仍未通过；源代码未打包、未上传。

详见[战报对齐验证及限制](docs/战报回合与目标结算对齐验证-2026-10-31.md)，证据在`.cache/qa/campaign-report-alignment-2026-10-31/`。下方数字为各轮当时门禁，不累加为当前成绩。

## 持续兵团任务首版（2026-10-31，未发布源码）

当前最终门禁：**113/113组、1204项unittest、0跳过通过**，含上下文退化；前端类型与生产构建通过，构建仍提示较大分块。新增`verify_force_task_execution.py`20项及HTTP任务事务回归，包含等待/依赖、实际回执、人工优先、撤销、失权、窗口、只读校验与恢复键序无关。

真实AFSIM两轮及最终源码独立两轮、真实DSH独立两轮、Native工具5次分页读取、实际前端17项通过；正常重启后4局物理世界与任务观察摘要一致。未把六身份测试参数称为完整历史会战。DSH两轮仍耗时172.573/267.345秒，第二轮自由文本仍有回合/目标时序矛盾，X13未关闭。新任务跨阶段明确拒绝；十阶段、多仓/C2/地形、历史标定及45场推广继续待验。

详见[持续任务证据与限制](docs/持续兵团任务执行与真实验收-2026-10-31.md)。原失败、实际运行ID及源码清单保存在`.cache/qa/force-task-execution-2026-10-31/`；用户配置、既有存档、默认资料与安装版未修改，未上传GitHub。

## 2026-10-30 历史战局按目标完成

历史战局推演默认目标完成制和30分钟步长；史料窗约束初态，超过窗后明确标记反事实延伸，不按参考轮数自动判负。Python、AFSIM与DSH配置/观测共享结束规则；严格回溯和旧冻结存档保持原语义。新增旧限时局的不可变目标制分支入口，继承当前账目和时间。

全量96/96组、1048项unittest、0跳过，另11次真实AFSIM对照、前端旧局分支与跨窗推进通过。真实模型前端生成并完成2轮DSH独立推演，超过1轮规划参考仍active。最新分支战报的4项路由复核通过；历史效能标定不在本次验收范围。详细规则、证据和边界见[目标完成制报告](docs/历史战局目标完成制与时间约束-2026-10-30.md)。

## 2026-10-30 局域网配置读取与安装版修复

修复旧安装版将新增角色字段不兼容误报为解密失败、随后回退本机默认模型地址的问题。已安装3.7.1，读取原加密配置中的`192.168.2.111:8081/v1`；实际安装版DSH连接测试通过。启动入口增加固定等待/错误提示，分片哈希抄写错误通过已有DSH原生只读回执机制复核，不放宽校验。

最终95/95组、1034项unittest、0跳过；桌面及窄屏交互回归通过。真实前端万家岭局部阶段完成模型生成、AFSIM装载、创建与初始化，约167秒进入主界面。原配置、密钥及6份对局不变，没有上传；这不代表完整历史战役效能通过。证据与范围见[修复报告](docs/局域网模型配置读取与启动修复-2026-10-30.md)。

## 2026-10-30 阶段续接、资源预算与连续操作

新增冻结前态的历史阶段续接与前端预览，继承人员、装备、疲劳、随队物资、仓库及工事状态；时间间隙、换装/重编和补给计量改变须另行登记计算。增加每单位粮秣小时、有效火力分钟及炮击分钟预算；新生成配置默认要求按时间耗粮。显式有限地形线、直线道路和原生逐周期直射遮挡已实现，仍无DEM和传感器迷雾。

修复每次操作重存所有战局、快速连续推进使用旧命令版本的两项缺陷。前端3单位60轮、包座12单位58轮无中断用例通过，均为操作者下令待命、AFSIM实际执行；真实DSH生成候选并通过前端续接后再完成2轮。它们不证明历史过程符合史实，既往偶发浏览器崩溃根因仍未确定。

最终全量95/95组、1031项unittest、0跳过，7次原生AFSIM对照执行通过；前端类型检查/生产构建及119项旧数据保全通过。

范围、失败记录、实际模型解释及最新回归证据见[五项缺口修复报告](docs/五项关键缺口修复与连续性验证-2026-10-30.md)。未安装、未上传。

## 2026-10-30 随机历史条件前端长窗口验收

全量90/90组、1014项unittest、0跳过；前端类型与独立生产构建通过。实际前端随机抽取包座58轮、第二次长沙8轮，两个所选局部窗口均完成并通过逐轮时间、人员装备、物资和原生回传审计；长沙8轮均为真实DSH决策，包座T1模型决策、后续手动界面操控。修复T8炮弹转移取整守恒，增加按时耗粮必需项及局部完成范围提示。

这不代表完整会战符合史实：包座程序判红方目标未达成，长沙累计伤亡4/7且受弹药工作量限制；跨阶段继承、历史标定和完整地形过程仍未完成。曾发生浏览器崩溃，恢复后完成，未声称无中断稳定性通过。119项旧资料/配置保全通过，未安装、未上传。详见[排序、修复和真实验收报告](docs/历史过程功能缺口与随机前端验收-2026-10-29.md)。

## 2026-10-29 剩余9项初态与解释复核

最终全量90/90组、1009项unittest、0跳过，包含提示/状态退化与干跑探针；结果`.cache/qa/remaining-initial-final-gate-2026-10-29-r3/results.json`。45个目录条目均有部分历史档案，新增42项身份及16个局部计算阶段。长平使用相对时钟；有来源的会师、转移阶段不生成虚构敌军。

16阶段完成48次真实AFSIM执行，全部45条目的276个史料帧回放通过；前者是局部软件行为验证，后者是来源帧验证，均不代表全战役历史效能通过。独树镇真实DSH轮次提交三单位决策、蓝方两单位开火；补给问答已正确核对前后预算、分类吨数和缺轮范围，扩展文字仍有歧义，未无条件验收模型解释。

新入口27项浏览器检查、前端类型与隔离生产构建通过；原有708.14 kB产物体积警告仍在。119项旧数据保全通过，未安装、未上传。完整范围、史料及尚未关闭项见[验证报告](docs/剩余历史初态与模型解释验证-2026-10-29.md)。以下为此前验证记录。

## 2026-10-29 粮弹分类配送与DSH观测

最终全量89/89组、1002项unittest、0跳过，含提示/状态退化与干跑探针；结果`.cache/qa/split-supply-final-gate-2026-10-29-r2/results.json`。新历史想定默认分类粮弹库存与配送；旧冻结定义保留旧包规则。原生11次对照验证满弹补粮、满粮补弹、运力优先级、断路、无燃油、连续账及旧版兼容。

真实DSH控制三单位补给，AFSIM提交恰好30分钟：各粮到货8、弹到货0、耗粮2、余额14。修复观察/聚合/战报的质量当量口径，公开模型质量换算。只读问答能核对1.552模型吨，但扩展解释仍有时间点和可推导数值误判，不宣称全分析通过。

前端运行表25项、实际编辑组件12项浏览器检查及类型/生产构建通过；119项旧数据保全通过，未安装或上传。目录仍有9个无档案条目，已有36个档案也仅部分覆盖。完整证据、失败记录和边界见[分类配送报告](docs/粮弹分类配送与DSH观测验证-2026-10-29.md)。下方记录保留此前状态。

## 2026-10-29 可调思考强度与时间保障

最终全量88/88组、993项unittest、0跳过，包含提示/状态退化检查及干跑探针；结果`.cache/qa/support-dynamics-medium-final-gate-2026-10-29/results.json`。此为软件回归，不代表全战役历史合理性通过。

思考强度缺省改为medium，前端增加统一选择及历史想定配置/军事标图角色设置。首次真实调用发现DeepSeek专用适配器拒绝medium，随后改用DSH原生pi-ai插件服务OpenAI兼容端点，官方Messages保留原适配器；不静默换档。原生运行时对本地SSE夹具的5档传输检查、真实API浏览器12项检查、局域网真实medium问答通过。DSH轨迹确认65,536输出上限、3次原生态势读取，世界不变；未验证填满256K后的压缩或普遍提速。

新增显式可选的按时间耗粮/缺粮债务/非战斗失能模型，旧定义无此字段时行为不变；AFSIM执行、DSH-only提交账、宿主校验。12次真实AFSIM执行与分步不变性检查通过（该组LLM调用0），运行面板17项、实际编辑组件10项检查及前端类型/隔离构建通过。原有大JS包警告仍存在。

119项保全核查通过：项目加密模型配置按用户授权更新，其余旧对局/历史版本/密钥/AGENTS不变。未替换安装程序或用户服务，未上传。模型估计未作历史/生理标定，粮弹补给包耦合、缺载初态及全战役历史验收仍未完成。完整证据和边界见[验证报告](docs/思考强度与时间保障验证-2026-10-29.md)。以下保留以前阶段记录。

## 2026-10-29 指挥交付与保障预算

全量87/87组、981项unittest、0跳过，见`.cache/qa/staging-support-full-gate-2026-10-29/results.json`。修复待入场合法保障命令被原生调度拦截，以及未交付补给命令提前取得增量/特殊物资的问题；指挥版本2写入真实证据，跨版本反事实拒绝。

9组实际AFSIM对照及同版本只读反事实通过，DSH观察读取到对应原生回执；该组LLM调用0。只读粮秣预算共享给DSH、创建草稿和运行界面，不自动补库存。类型检查、隔离构建和1440/900浏览器16项检查通过，119项旧数据保全检查通过。

车桥真实DSH+AFSIM已完成57轮、19实体、30分钟步长，目标在截止时由程序判定。完整逐帧复核通过：各1083次位置/人员/装备检查、922行粮弹账，历史合理性仍为false。长测有5代代码及故障恢复，不是同版本无中断验收；T57红方非战斗减员584，旧缺粮损耗规则仍须改进。范围与失败证据见[指挥与保障报告](docs/指挥交付与保障预算验证-2026-10-29.md)。

## 2026-10-29 多渡点联动、原生数值修复与长测恢复

最终全量85/85组、973项unittest、0跳过，包含提示／状态退化和干跑探针；证据`.cache/qa/native-literals-full-gate-2026-10-29/results.json`。新增可选同河线2—8渡点，共用全场部队和库存、独立原生队列与容量。13项网络回归、六组真实原生对照、正常API两轮及1440/900浏览器检查通过；实际编辑组件12项通过。前端类型与隔离生产构建通过，未替换现有前端或安装版。该组使用受控命令，LLM调用0，不等于嘉陵江完整战役或模型自主生成验收。

车桥T44超预算候选拒收后增加可操作反馈；从T43恢复后T44通过。T45发现WSF不接受`3e-12`，先复现失败再修复十进制序列化，保留余量及原精度。原T45命令从T44快照实际AFSIM复跑通过，随后真实DSH长测恢复。记录时T48完成，57轮尚未验收；多代码代际不能称为同版本无中断长测。

另逐帧复核前48轮：912次原生位置／人员／装备、792行粮弹连续账通过。发现红方T4补给库耗尽、T48全部缺粮，以及待入场援军非战斗减员，合理性仍待改进，不用软件守恒替代历史有效性。72份旧QA世界／命令、38份旧来源、8项用户文件和AGENTS摘要不变。详细范围、失败及证据见[验证报告](docs/多渡点原生联动与长测恢复验证-2026-10-29.md)。未上传、打包、安装或重启既有用户服务。以下保留此前记录。

## 2026-10-29 嘉陵江分阶段导入与资源拒绝原因

最终离线83/83组、954项unittest、0跳过，包含提示／状态退化检查；证据`.cache/qa/jialing-final-gate-2026-10-29/results.json`。嘉陵江增加18项来源参考和四个局部阶段，分别绑定渡运或攻坚，不把三路渡江压成一个渡点。当前累计36份部分档案／517项参考，9场仍缺此格式初态。

新增8项嘉陵江回归；炮弹、携行弹药、火炮装备、冷却四种资源拒绝先失败再修正文案，复用原有资源门控，不改变战损公式。真实AFSIM受控检查8组情景、15回合通过：持续渡运、容量差异、保持、炮击及缺弹拒绝、剑门关交战，逐轮核对观察位置、账目守恒、决策数量、幂等与恢复。结果为`.cache/qa/jialing-native-2026-10-29/1793271753392656687/result.json`，本组没有LLM调用。

72份既有QA世界与命令视图、已记录38份旧版本、AGENTS.md及本机配置摘要不变。全目录历史业务审计仍失败；单渡点局部通过不等于多渡点联动或完整历史过程验收。车桥57轮真实模型长测继续，记录时T37完成、T38在途；该进程使用启动时代码，不能当作本轮改动的全程验证。详见[嘉陵江验证报告](docs/嘉陵江历史初态与原生推演验证-2026-10-29.md)。未上传、打包、安装或重启既有服务。以下保留此前记录。


## 包座来源初态与原生控制对照（2026-10-29，未发布）

最终离线82/82组、946项unittest、0跳过，包含提示／状态退化检查；证据`.cache/qa/baozuo-final-gate-2026-10-29/results.json`。包座增加23项来源参考和12个不重复地面实体，三个援军团按来源窗口绑定入场。新增8项离线检查，北侧通路目标先失败再修正，避免把消灭求吉寺守军误设为必达条件。

标准basis／创建／初始化／命令接口经DSH原生插件实际加载AFSIM，5组场景共8回合通过：连续交火、单方保持、双方保持、绕过仍存续守军控制通路、援军延迟入场。核对人员装备账、12份回执、原生观察、累计查询、幂等及存档恢复。本轮是明确QA参数和全人工命令对照，没有包座LLM生成调用；不代表58小时自主推演或历史战损标定已验收。前端代码未改，无新前端构建验收声称。

部分来源初态累计35份／499项参考，10场尚缺；全目录严格历史业务审计仍退出1，不能用82组软件回归代替历史完整性。原72份持久化QA战局／命令、38份旧来源版本、AGENTS.md及已记录的用户加密配置和密钥文件摘要不变。车桥57轮真实DSH长测仍单独进行，结果未封板。详见[包座来源、实际对照与边界](docs/包座历史初态与原生推演验证-2026-10-29.md)。未上传、打包、安装或重启既有服务；以下为此前记录。

## 共享火力过程与DSH只读观测（2026-10-29，未发布）

最终离线77/77组、866项unittest、0跳过，前端类型与生产构建及提示／状态退化检查通过。新增17项射击协议／观察／路由回归，先失败后修复。共享只读表达式不替代AFSIM执行；14例真实原生结果各人数分项、资源、联络和周期与既有结果一致。DSH真实地面射击须提交估计过程账，宿主只校验，不自动扣兵或补结果。

同一正常界面生成的QA初态15分钟：AFSIM减员21／22、DSH22／23，均7周期、耗弹7；DSH连续两轮累计38／36且压制和情报更新。独立1分钟对照中联络未完成，双引擎均零发射、零战斗减员；DSH短回合含一次反馈。实际耗时、旧失败与单例边界见[完整复核](docs/DSH共享火力过程与观测复核-2026-10-29.md)。高思考／65536保持，不能宣称普遍提速或逐场战损标定通过。

真实DSH问答实际调用现有只读工具核对新过程账，世界和命令未改；数字／来源正确但有一处历史轮次范围解读过度，全文未认定准确。真实浏览器双宽度80项核对原生、新估计、旧缺载、等待与实际问答；69份QA世界／命令冷恢复一致，原65份QA文件、用户8项文件、36份旧档案版本及AGENTS不变。完整历史业务门槛仍退出1、0/45；32份部分档案／460项参考、13场缺此格式不变。未打包、替换安装版或上传；以下为此前阶段记录。

## 抗日战争局部初态与生成窗口预检（2026-10-29，未发布）

当前全量76/76组、849项unittest、0跳过，含提示／状态退化检查；前端类型与生产构建通过。新增13个抗日战争条目的65项来源参考，累计32份部分档案／460项参考；13场仍缺此格式，完整历史业务仍0/45。第4军转录和第13师团／支队范围经交叉复核，以AJ08/AJ09的1.1.0版本修订，旧版与旧局不改。

13阶段、35个地面实体真实原生导入与双方交火通过。DSH实际双方规划及原生观察通过；长沙QA局8轮4小时守恒，伤亡102／138，弹药不足使火力周期降至8、2；T1待命对照改变蓝方损失且主局不变。正常前端DSH skill生成张家山两实体配置约130秒，原生／DSH各一轮精确15分钟且同源；伤亡21／22与100／89存在明显差异，**未通过战损数值一致性与历史标定**。所有人数和部署均为独立QA假设，不是史实实力表。

新增回归先失败再修复“1天跨度无法放入4—8小时局部窗口却仍启动生成”的问题；前后端提前提示并拒绝，不自动改用户选择。真实API超窗请求约5—7毫秒422且无DSH会话写入。无接口替身的浏览器目录70项、窗口28项、正常创建13项和双引擎结果43项通过，1440／900截图已查看。65份QA世界及命令冷恢复一致；原47份QA文件、用户8项文件、既有21份档案与AGENTS摘要不变。独立完整历史业务门槛仍退出1、0/45。详见[来源、失败记录及剩余问题](docs/抗日战争局部初态补齐与窗口预检-2026-10-29.md)。未替换安装版、打包或上传；以下是此前阶段记录。

## 舟艇运输、双引擎与资源观察（2026-10-29，未发布）

最新全量75/75组、836项unittest、0跳过，含提示/状态退化检查；前端类型与生产构建通过。可选舟艇使用AFSIM原生水面运动器和回调，记录装卸、跨轮航行、登陆及空返，人员装备不复制；DSH独立提交估计回执，宿主只核验。新协议说明区分岸点/舟艇事件、完成航次和装卸计时；船上待命回执解释随艇位移。配置补丁现在允许嵌套ferry；显式选择生成舟艇时，公共条件锁定前及完整校验均拒绝漏项，仍禁止单位分片修改公共参数。新增出发岸/最近泊岸/阶段连续性及卸载后才登陆的实际失败回归。

原生9类14次执行及正常API双引擎首轮通过。纯DSH曾因层级和事件语义多次拒收，修正后同局T0续试约135秒成功；失败候选未提交。1440/900实际浏览器37项通过。正常API原生分支续至T6并通过界面14项；正常DSH skill生成舟艇、编辑验证与创建续测16项通过，非法0座真实422拒绝，未使用响应替身。DSH真实原生观察/累计查询保持主局不变；首答把归一化粮食与等效工作量直接比较，补共享公式后的针对性复问准确，不能据此宣称自由回答普遍正确。实际策略仍为全部high/65536。

纯DSH T2约154秒通过；首次T3候选提前登陆且改写出发岸，校验漏项补齐前通过原生Agent.cancel取消，T2主局不变。新校验下同局T3约239秒成功：33秒卸载后登陆，空艇返航原岸；双宽度结果14项通过。47份QA世界及命令在新进程冷恢复后逐项相同，原44份QA世界、用户8项文件、10份旧档案与AGENTS未改。

乌江新增公开回忆S32及来源异文、五人轻机枪分队和有边界的时间/损失记录；局部“未到江心无伤亡”不扩展为整场0。无新增历史初态版本；19份部分档案/395项初态参考、26场缺该格式与完整业务0/45不变。QA军委纵队1595+5划分不是史实先遣队，当前整分队登乘尚不支持未预划分整团的多批运输，其保留的两父单位渡运目标不能完成，不计为完整胜负业务通过。见[实现、实测及史实边界](docs/舟艇原生运输与双引擎复核-2026-10-29.md)。未替换安装版、打包或上传。以下为此前阶段记录。

## 历史父单位分队、独立控制与分岸账（2026-10-28，未发布）

最新全量74/74组、816项unittest、0跳过，包含提示/状态退化检查；前端类型与生产构建通过。初态可将一个具名父单位划为互斥计算分队，父单位不另生平台；人数、分类装备与绝对库存守恒，粮弹覆盖和收支按人数占比核算，目标按父单位去重。合成派生默认保留同一分队初态，明确改编不改历史事实。

真实AFSIM7类、11次运行通过，含仅五人分队移动、射击/待命对照、分数补给、四轮非战斗损耗余量及整组渡运目标。真实DSH skill构建、AFSIM和纯DSH各一轮通过；纯DSH本轮一次调用约111秒，仍为high/65536。只读DSH问答实际调用原生观察/累计工具，正确核对1600人父账和77.99375加权粮食值，主局未变；不代表所有自由回答均正确。

浏览器74项（结果49、配置续测16、命令9）及预览辅助9项通过，含1440/900、真实地图配置、重新装载AFSIM、正常创建、分队命令入队/撤销，无API响应替身。早期QA定位/异步等待与浮点显示断言错误的日志保留。44份QA世界与命令冷恢复相同，原41份QA世界、用户8项文件、10份旧史料档案及AGENTS保持原样。

未替换安装版、打包或上传。19份部分档案/395项参考、26场缺此格式及完整历史业务0/45不变；五人军委纵队分队为明确QA假设，不能代替早期乌江史实。舟筏动态登乘、航行登岸、桥头争夺和逐场战损标定仍需继续。详见[实现、实测与史实边界](docs/历史父单位分队与分岸连续账复核-2026-10-28.md)。以下为此前阶段记录。

## 渡运命令、连续账与真实模型缺口（2026-10-28，未发布）

最终全量73/73组、807项unittest、0跳过；相关58项、提示/状态退化检查、前端类型与生产构建通过。AFSIM控制11项及原有渡运13项实际运行通过。新增任务绑定确认命令身份，未改动的持续命令保留进度；撤销不退旧消耗，新命令重新排队；途中改令须先抵岸，未交付撤销不冒称执行。相同命令反事实保留事实身份，旧存档仍可读取。

正常API原生四轮、真实DSH续算/撤销/重发通过。实际DSH第二轮曾用零服务规避入口事件错误，已据此补TDD；旧失败轮保留。第五轮也曾拒收两份候选，补只读任务初始条件、去除重试草稿里的宿主ID后一次调用通过。未降低high思考或65536预算；最终该轮约121秒，不能据此宣称普遍提速。

真实浏览器38项通过，1440/900下展示正确来源、当前任务工作量、撤销记录及排队距离说明，无API替身。41份QA世界和命令最终冷恢复相同，原39份QA世界、用户8项文件和10份旧档案不变。未安装替换、打包或上传。19份部分档案/395项参考、26场缺档案及完整历史业务0/45不变，早期强渡/分岸账和逐场标定仍待继续。详见[实际失败、修复与证据](docs/渡运指挥生命周期与连续账复核-2026-10-28.md)。以下为此前阶段记录。

## 乌江后续渡运与双引擎校验（2026-10-28，未发布）

最终全量72/72组、792项unittest、0跳过；前端类型与生产构建、提示/状态退化检查通过。19份部分档案/395项参考，26场缺此格式，完整历史业务仍0/45。

新增有限河段、两岸通道、共享部队/物资吞吐、跨回合工作量、工程小时/材料约束及可计算渡运目标。真实AFSIM13项通过，含入口外接近时暴露的导航回调/暂停故障修复；保留旧版运动/存档，禁止跨执行版本做命令归因。

乌江仅桥成后局部：真实DSH skill生成5个具名单位并装载AFSIM。原生路径执行人工命令，DSH只读观察得到任务字段；关闭AFSIM后，DSH真实估计回合亦通过，但最终仍用2次调用、约243秒。此前时间/粮食错误均拒收不提交；补入静态可行边界与有长度限制的重试草稿，未降低思考强度、未自动填战果。

真实浏览器45项（结果31、配置编辑14）通过，1440/900截图已检查，无接口替身；新历史初态战报使用阶段载入措辞，旧战报不改写。39份QA世界最终冷恢复逐项相同，原8项用户文件和10份旧档案摘要不变。未替换安装版、打包或上传。舟筏突击、桥头争夺、精细运输、取消同目的地任务策略及逐战役效能标定仍需继续。详见[来源、实现、失败与实测范围](docs/乌江后续阶段与渡运模型验证-2026-10-28.md)。以下为此前阶段记录。

## 历史航空池与双引擎回执（2026-10-28，未发布）

最新源码全量69/69组、770个unittest、0跳过，前端类型与生产构建通过。新增具名航空池、双方/多池资源、历史参战与独立航空参数、合成派生、任务目标及收支守恒。旧v1飞机池和存档摘要不改写。第57师与日第116师团当地投入部分为两个地面实体，第五大队独立记航空账；湘西仅新增部分来源，现有18份/388项参考、27场未建此格式，完整历史业务仍0/45。

真实AFSIM组件3类、正常DSH skill构建和规划、双引擎20项、开放分支连续回合与48项真实浏览器检查通过。航空弹药/燃油与地面弹药分开；地图和回执明确区分AFSIM原生与DSH估计。历史配置4改6、合成派生6改8均重新实际装载，历史事实保持null。两份不一致模型候选未提交，已按真实失败TDD修复类型错误、毁坏/待修含义、交战示例冲突和可纠正的错误反馈。

DSH独立连续回合仍有一次字段反馈，约482秒；AFSIM模式首轮约27秒，仅是两单位QA案例。另发现旧回执污染下一轮输出模板，已移出DSH推演输入但保留在主机：实测该航空输入片段2545减至507字符，离线回归通过，裁剪后的真实生成时延尚未验证。双引擎战损数值不同，不称效能已标定。33份QA世界在最新源码下冷恢复逐项相同，原8项文件及10份旧档案摘要不变。未替换安装版、打包或上传。详见[来源、失败修正与实测限制](docs/历史航空资源绑定与双引擎验证-2026-10-28.md)。以下为此前阶段记录。

## 湘江局部阶段与原生观察（2026-10-28，未发布）

最新全量67/67组、745项unittest、0跳过。新增湘江阶段回归12项，覆盖4/2个具名计算实体、首日与后续到场、父子去重、缺载事实、时空边界、三用途/双引擎事实冻结及同番号伤亡参照。源码资料覆盖17份部分初态、382项部队参考、28场缺此格式，完整历史业务仍0/45。

新圩首日、光华铺上午正常DSH skill创建和AFSIM实际装载，首轮双方真实规划，之后人工接管，两场各8轮30分钟，源事实和人员装备账连续。只读停火对照改变损失，主局不变，真实链路54项通过；另有6次真实AFSIM组件运行。投入、装备和部署均为显式QA估计，不称历史战果标定。

实际问答暴露累计停止代码缺少释义，TDD修复后，原有停止码表同时用于态势与累计观察。真实DSH正确解释代码6/8及待命轮的0码，没有改写战局或降低思考预算；自由文字仍不视为普遍可靠。真实1440/900页面48项通过，无接口替身，4/2个单位地图可见，最终截图已查看。来源、数值及未覆盖机制见[复核记录](docs/湘江局部阶段与原生观察验收-2026-10-28.md)。以下为此前阶段记录。

30份QA世界冷恢复逐项相同，原28份QA世界、用户8项摘要、10份旧档案和AGENTS未改。未替换安装程序、打包或上传。

## 命令效果与运行恢复（2026-10-28，未发布）

最新全量66/66组、732项unittest、0跳过；新增命令效果回归23项、进度接口回归2项，相关103项通过，前端类型与生产构建通过。DSH实际位置、交战及新增战斗减员须对应已校验命令，保护来源和原生内部余量；已有一次反馈重试保留，不自动修复结果或补扣历史伤亡。

真实双引擎20项检查通过：AFSIM双方各14个火力周期，红蓝减员12/26；撤掉蓝方射击的同初态分支，红方战斗减员0。DSH独立三轮准确推进90分钟，单方射击、自主命令与公开决策对应，全部待命分支无新增战斗减员，主局不变。人数、位置和效能是QA估计，历史业务仍0/45。

重开运行中页面的重复推进/缺取消问题已真实复现并修复；原生取消8项通过且战局时钟不变。完整史实初态、逐场损失标定、DSH航空和全部特殊行动效果仍有缺项。证据、运行耗时及边界见[复核记录](docs/DSH命令效果与运行恢复复核-2026-10-28.md)。以下为此前分阶段记录。

双引擎1440/900真实浏览器30项检查通过，人员减员、原生火力及双方决策/执行回执对应实际API，无接口替身、溢出或脚本异常。最终瓦片全部加载，截图已查看。

实际DSH只读问答的数值、执行来源与标定边界核对通过，仍有一处沿用旧部署假设的文字错误，未认定全文准确。问答运行恢复另4项通过。28份QA战局冷恢复逐项相同，用户8份摘要、10份旧档案及AGENTS未变；未替换安装程序、打包或上传。

## 资源收支与累计观察（2026-10-28，未发布）

最新全量65/65组、707项unittest、0跳过；资源回归23项、累计观察21项通过，前端类型与生产构建通过。新DSH候选必须声明毛到货、消耗及分类收支，验证仓库与单位守恒、已知行动预算；不调用Python过程解算，也不追扣旧局。

真实连通枚举错误曾使第三轮两次候选拒收，原第二轮战局和时钟逐项不变；补清允许值后从同局续算。六轮30分钟到07:00，红蓝粮食66/70、蓝方弹药84；两次小批到货与费用抵消时仍保留毛到货，分类仓库对应扣减。程序目标完成后额外推进409且库存不变。真实双引擎链路26项、末轮及终止9项通过。

真实原生两轮每单位粮耗6，蓝方毛到货4，余额78；DSH经实际原生工具正确复述累计数值。初答文字的配额与油耗解释问题保留，补说明后的针对性复核通过，不认定自由文字普遍可靠。浏览器1440/900检查新账、原生账和旧账49项通过，无接口替身。

末轮正到货展示另2项通过，26份QA存档冷恢复逐项相同，原24份QA世界及用户八项摘要、十份旧档案未改。完整历史业务仍0/45，运输吞吐、徒步搬运、燃油分用途回执和命令/全部效果对应关系仍有缺项。未安装替换、打包或上传。详见[失败、实现与真实验证](docs/DSH资源收支与累计观察复核-2026-10-28.md)。以下为此前分阶段记录。

## 局部目标归属与真实双引擎（2026-10-28，未发布）

最新全量64/64组、678项unittest、0跳过；新增19项目标方回归，先失败后修复。蓝方夺控/迟滞/突围、连续控制中断、全灭、旧冻结兼容、合成继承、生成漏字段拒绝和DSH独立目标上下文均已检查。前端类型与生产构建通过，仍有既有大分块提示。

真实AFSIM9个案例22次执行，验证移动与待命导致不同目标结果、争夺不算占领、对方全灭不等于已占领。正常前端DSH生成与双方规划、只读原生待命对照、全人工推进、目标终止及相同参数关闭AFSIM后两轮真实DSH估计，双引擎链路20项通过。不开火不按历史配额扣人。真实复盘目标与时间正确，但有一处粮耗文字表述错误；未认定自由文字全部可靠。

前端编辑/创建19项及反事实12项通过；两种引擎在1440/900显示29项通过，长说明默认折叠。24份QA存档冷恢复逐项相同，原用户八项摘要及十份旧档案不变。DSH独立案例两轮粮食未消耗，行动粮耗与原生规则一致性未验收，不能据目标通过宣布全后勤通过。数值与部署是显式QA估计，完整历史业务仍0/45，未安装替换、打包或上传。详见[实施、证据与局限](docs/战役目标归属与原生裁决实施说明-2026-10-28.md)。以下为此前分阶段记录。

## 抗美援朝阶段与战损口径（2026-10-28，未发布）

最新离线全量63/63组、659项unittest、0跳过。新增八份部分初态档案、84条参考和9个局部阶段；全库现16份/362条，其余29场缺该格式，完整历史业务门槛仍0/45。新增阶段回归13项，覆盖双方身份、父子去重、后续到场、双引擎/三用途冻结与估计参数绑定。

战损回归新增三项：格洛斯特损失包含被俘、马良山负伤包含继续执勤者、高阳垈累计战果涵盖后续反扑。参照随新局冻结，不改旧局或杀伤系数，不提供伪造的逐小时伤亡率。真实链路范围和证据见[阶段初态与战损口径复核](docs/抗美援朝阶段初态与战损口径复核-2026-10-28.md)。以下为此前分阶段记录。

新增9个局部阶段完成18次真实AFSIM组件执行、63条断言；马良山、雪马里、高阳垈正常DSH skill构建、双边规划、原生推进、只读分支和观察共85项通过。浏览器1440/900参照与分类账20项通过。人数、装备及部署均为显式QA假设，不能据此计作全战役历史标定。

累计查询原先因排除首轮低报炮弹240为128，已用TDD修复默认聚合范围、窗口字段与工具说明，明细默认不变。更新后的真实DSH自然问题读取完整240发，6项通过；另7项原生检查确认中文工具错误可见、成功观察与主局不变。事件显示成功读取先于错误，而模型文字反述顺序，故有序自动恢复未通过。HTTP回归独立确认错误后连接继续可用。22份QA存档冷恢复可读，用户八项摘要及AGENTS未变，未安装替换、打包或上传。

## DSH累计账与前端数据表（2026-10-28，未发布）

最新全量62/62组、640项unittest、0跳过，前端类型与生产构建通过。现有原生变化工具新增可选aggregate模式，默认明细不变；13项聚合回归覆盖完整窗口、未知端点、重复拒绝、版本分页、维修与发射／到货分账及载荷边界。Markdown数据表回归验证HTML转义、竖线、围栏与旧格式，不加依赖。

既有四单位16轮原生账经真实DSH自然问答读取，19项通过，原生事件证明自主选择完整窗口聚合，主局未变。同窗口4页72633字符变为1页26327字符，减少约63.8%；不据此宣称端到端提速。19份隔离存档只读归并通过。前端真实1440/900数据表与键盘滚动19项通过，截图已查看，无接口替身。

首答兵种称呼错误已补提示复问；最新自由文字仍有一处数字猜测后自纠，未计作通用数字一致性验收。历史业务0/45及资料缺口不变；用户原数据和配置不改，未安装替换、打包或上传。详见[查询合同、失败记录及实测边界](docs/DSH累计账观察与表格复核-2026-10-28.md)。以下为此前分阶段记录。

## 共同初态派生与资源约束（2026-10-28，未发布）

最新全量60/60组、626项unittest、0跳过；前端类型检查与生产构建通过。新增11项共同基线回归，复用原生DSH skill、编辑器及AFSIM执行；默认复制全部局部单位和数值，改编不改来源事实。合成教学仍可显式选择兼容代表模板，历史模式不自动回退。新增装甲正确绑定摩托化与地图军标。

真实四单位16轮×15分钟通过172项，减员736/310分别含阵亡估计184/77，未被攻击者零损失；火炮弹耗及非零配发装备待修账守恒。此记录为运动版本2、战斗模型2.3。原生燃油干预另发现1升仍全程移动，TDD修复为运动版本3：0/1/2000升分别移动0/80.439/110.569米，12项通过。短目标持续命令7项、新版只读反事实4项、真实DSH观察2项和原生单位Agent4项通过；旧版本记录不标为新版重跑。DSH-only实际待命保留四单位、来源及15分钟时钟。

真实浏览器默认入口与兼容断网重试11项、结果35项通过，1440/900截图已查看，无接口替身。19份独立存档冷校验可读；原用户八项摘要及AGENTS不变。8份部分档案/278项参考、37场缺档案、完整历史业务0/45均未改变，尚无逐战役效能标定。未安装替换、打包或上传。详见[实现、失败复现与证据边界](docs/共同初态派生与资源约束复核-2026-10-28.md)。以下为此前分阶段记录。

## 回合跨度与逐轮火力回执（2026-10-28，未发布）

最新全量59/59组、612项unittest、0跳过；前端类型检查和生产构建通过。启动页选择通过结构化请求约束历史配置的单会话、分片工具和创建；更改使旧验证失效。修复15分钟被显示为0.3小时，现显示精确分钟/秒。分页投影保留本轮火力及分类到货回执和已知伤亡端点，未知不补0。

真实前端DSH skill/AFSIM构建、16轮×15分钟、双边命令、只读停火分支与分析106项通过；页内配置13项、结果10项通过，1440/900截图已查看，无接口替身。相同数值初态另跑8轮×30分钟，均准确到四小时；两种步长减员129/405与134/410，尚不能据此宣称严格时间分割一致或历史标定。32条回执修复后真实DSH准确累计双方各100周期，区分240/15/15分钟、火力时长与每轮明确0到货，主局未变。实际QA请求high/65536，原配置与六份存档不改。完整历史业务门槛仍0/45，未安装或上传。详见[失败复现、结果与边界](docs/回合跨度与持续交战回执验收-2026-10-28.md)。

## 台儿庄、万家岭初态与时间口径（2026-10-28，未发布）

当前全量58/58组、603项unittest、0跳过。新增两个具名局部档案；徐州1.2.0补正前期到场依据，旧1.1.0和冻结局不改。配置入口说明默认选择的可用阶段，显式缺载阶段仍拒绝。磨溪OSM参考与有限地域约束防止把万家岭配置到县城纪念园；旧教学v1输入未重定位。

真实DSH skill及AFSIM装载2/4实体、各八轮四小时执行、双边命令、史料约束检索、只读反事实和观察通过。县城错误配置被422拒绝，原生移动分支约100米且主局不变。真实问答曾误称累计四小时为单轮时长，已补明确时间字段及程序事实；复测正确区分240／30／30分钟。浏览器41项通过，无接口替身。数据与部署为QA估计，未据此宣称逐场历史效能达标。

现8份部分档案/278项引用记录，37场缺档案，完整历史业务门槛仍0/45。用户原数据未改，未安装替换或上传。详见[来源、失败记录与验证范围](docs/台儿庄万家岭初态与时间口径复核-2026-10-28.md)。

## 完整变化分页与直罗镇初态（2026-10-28，未发布）

当前全量57/57组、592项unittest、0跳过。新增版本固定的原生变化分页，DSH沿next_args读取全部记录；保留被俘、失踪及含俘战果指标，不转为阵亡。新增直罗镇8项具名身份与首轮3单位阶段，人数、装备和部署缺载保留未知，计算参数单独说明估计。

真实24实体分页10项、直罗镇DSH skill构建/AFSIM八轮四小时/只读反事实及观察90项通过；资源耗尽后停止射击，后两轮待命不凭空产生损失。史料入口8项、战局前端18项通过，1440/900截图已查看。测试脚本无条件续交开火曾被422拒绝，修正后继续同一局，失败证据保留。QA实际high/65536；本次未启用RAG，不据此声称完整检索已验收。

部分档案现6份/259项参考，39场尚缺具名初态，完整历史业务验收仍0/45。原用户存档与配置不变，未替换安装程序或上传。详见[修复、来源与实测边界](docs/完整变化分页与直罗镇初态复核-2026-10-28.md)。

## 武器射程与原生分类到货观察（2026-10-28，未发布）

当前全量56/56组、580项unittest、0跳过；前端类型与生产构建通过。统一命令/观察的动作射程，未配发装备不列出对应能力；保留旧参数并提示疑点。修复炮击交战示意误用自卫射程及高纬度方位偏转。AFSIM新增版本化分类到货回执，检查单位/仓库收支；有限变化摘要保留关键数字，事件时点与火力时长分开。

真实DSH选择间瞄炮击、AFSIM执行、只读分析及旧QA局导入检查通过14项；新增回执再次原生运行与前次人员/装备/库存相同，另14项通过。当前模型正确读取“120发初存－120发发射＋24发轮末到货＝24发期末”，不再把收到的24发当作未发射余量。实际请求保持high/65536。浏览器射程18项与到货13项通过，1440/900截图已查看，无接口替身。

这些是明确QA参数下的软件/执行验证，未完成45场史实标定；完整历史业务验收仍0/45。原用户存档与配置不变，未替换安装程序或上传。详见[问题、契约、原生证据与限制](docs/武器射程与原生分类补给回执复核-2026-10-28.md)。

## 第一次战役局部初态与持续交战复验（2026-10-28，未发布）

当前全量54/54组、565项unittest、0跳过；前端类型和生产构建通过。新增第一次战役62项身份参考、两水洞2单位/云山9单位局部阶段，校验到场时间与地域。修复DSH-only攻击缺目标反馈、装甲简称前后端不一致、规划JSON解析错误未进入既有一次校验重试。新增历史配置拒绝把火炮间接射程当作自卫直射范围；旧冻结局保留原始参数，不静默改写。

真实两单位前端入口、AFSIM三轮及DSH-only原失败存档重试通过；云山真实DSH原生五阶段构建、AFSIM九实体、双方9项规划、地图移动和只读反事实通过。混合动作八轮走到21时，但复核发现旧候选炮兵自卫范围误填8公里，该结果只证明链路，不作为有效武器效能验收。修正为明确QA估计800米并重新实际装载后，四小时持续直射检查14项通过：红方52减员（12阵亡估计/40负伤），蓝方422（104/318），无强制历史损失配额，人员装备账守恒。

浏览器两单位20项、修正后的九单位47项通过，1440/900截图已查看，无接口替身；补给交通线被切断时显示实际0到货，“命令执行”与“补给成功”分开。六份原存档与密文/密钥8项摘要不变，AGENTS未改，未替换安装版或上传。此处仍是QA参数，不是历史交换比标定；5份部分档案/251项参考，40项缺完整初态，完整历史业务验收仍为0/45。详见[史料、失败尝试、修复与验证边界](docs/第一次战役局部初态与战损复验-2026-10-28.md)。以下是此前各阶段记录。

## 原生角色工具隔离与战损链路复验（2026-10-28，未发布）

最新全量52/52组、545项unittest、0跳过；新增两个DSH角色工具隔离回归。通过公开`agent.ctx.tools.restrict`在首次提示组装前安装角色可见范围，恢复、策略切换和清理各自作用于Agent；保留独立执行权限及AFSIM控制端。实际请求从22项降为4项决策/分析工具，schema文本16618→1181字符；零工具命令解析不再携带领域schema。未据此声称整体提速。

真实高强度/64K的问答、自然语言草稿及双方规划12项通过；六历史单位原生构建4阶段/3会话、实际AFSIM装载通过（约217秒）。三小时持续交火24项复验：双方累计减员85/161人，死伤分类与人员/装备账守恒，待命0减员；1440/900浏览器15项通过。模型正确复述当前账、承受火力时长及历史窗口差别，主局未改变。原问答密文仍含low/8192，验收使用独立加密QA高强度配置，用户原配置不改。

清理8个确认无在途操作的旧QA后端并保存测试对局，解决本机内存不足干扰重启检查；最终全量通过。原6份存档与密文/密钥8项摘要不变，AGENTS未改，未替换安装包或上传。详见[实现与实测边界](docs/DSH角色工具隔离与战损复验-2026-10-28.md)。逐场历史初态与战损效能尚未达标，完整历史业务验收仍为0/45。

## 原生分片历史配置与正常入口复验（2026-10-28，未发布）

最新离线51/51组、543项unittest、0跳过，分片回归20项；前端类型及生产构建通过。大于4个历史单位时，DSH原生总配置/子会话通过有类型schema的草稿工具分批填写，完整参数留在宿主；分片校验不能替代完整校验或AFSIM实际装载。

真实六单位从正常前端入口生成并装载，后续双方规划、蓝方响应、指定单位移动、只读反事实及12轮6小时通过20项检查，终态DSH观察不改主局。实际点击取消调用原生Agent.cancel，无新草稿且主局不变。模型延迟仍高，角色工具可见范围待收窄；4个部分来源档案与41场缺载未改变，完整历史业务验收仍为0/45。详见[实现、失败尝试与验证范围](docs/DSH分片历史想定构建-2026-10-28.md)。用户原数据及配置未变，未替换安装版或上传。

## 战损效能复核与双方三小时交火（2026-10-28，未发布）

最新全量50/50组、523项unittest、0跳过，战损回归19项；前端类型与生产构建通过。新增本轮/累计接敌时长与减员复核，保留缺载和史料冲突，参照不强制转成历史伤亡配额。实际AFSIM双方六轮30分钟互射：第31师减员85（阵亡估计21、负伤64），濑谷支队减员161（40/121）；未受攻击的坂本支队为0。数值为QA假设初态下的模型结果，未完成历史效能标定。

原生24项、真实浏览器15项通过；真实DSH读取新复核账及来源，主战局不变。原存档、密文及密钥未变，未替换安装版或上传。详见[战损复核、史料与实测范围](docs/战损效能复核-2026-10-28.md)。以下各节为此前分阶段记录，完整历史业务验收仍为0/45。

## 到场、混合机动与乔沟直射复测（2026-10-28，未发布）

全量50/50组、516项unittest、0跳过，前端类型与生产构建通过。新增12项历史到场回归，战损回归增至12项。徐州1.1.0把前期/后期分开，旧1.0.0快照可读；平型关增加16项来源参考，6个地面计算单位。区域参考不再投影成已知单位点位，场外/后续资料保留，模型窗口不能越过尚未绑定的航空过程。

实际DSH原生三工具生成6单位配置、AFSIM装载、双方规划和12轮6小时完成；修复零燃油徒步单位共用摩托化限制。实测同时暴露旧步兵直射过度衰减，因此增补2.3射手/距离先验和原生尝试量回执。新旧损失差异明显，不能视为历史伤亡校准；距离、3次弹药预算、双引擎及同模型只读反事实另有真实检查。新版观察区分计算初态与当前位置，实际DSH复述正确，主局未变。

1440/900真实浏览器23项通过。来源档案4场189项参考，另41场未整理该格式，完整历史业务门槛仍为0/45。详见[来源、实现与实测边界](docs/历史到场与乔沟接入-2026-10-28.md)。用户原存档与密文/密钥未变，未替换安装版或上传。

## 持续交战与历史战损参照（2026-10-28，未发布）

全量49/49组、502项unittest、0跳过，前端类型与生产构建通过。新增10项战损回归，覆盖来源范围、冻结参照、旧未知损失、分类守恒、原生持续火力、版本隔离、有限观察、DSH射击几何重试与战报口径。真实AFSIM六轮30分钟累计3小时，双方减员128/38、阵亡估计32/9；这是QA参数结果，不是台儿庄历史战果标定。一小时与两轮半小时分别102/24及101/23，原46%步长偏差已修复；弹药/弹数上限、掩护、停火与反事实均通过，共13项。

真实DSH双边指挥、独立推演、旧版QA导入续算16项通过；最终原生观察能读取分类及来源，主局不变。1440/900真实浏览器23项通过，展示实际战损、周期及史料链接。自由文本仍有统计口径解释错误，未计为完整史学验收。6份用户存档、密文和密钥摘要未变；安装版及GitHub未更新。见[详细修复、史料与边界](docs/持续交战与历史战损参照-2026-10-28.md)，证据在`.cache/qa/combat-effects/`。完整45场历史业务验收仍为0/45。

## 正常历史启动与原生运动修复（2026-10-28，未发布）

最新48/48组、492项unittest、0跳过，前端类型/生产构建通过。新增具名历史配置专用skill、冻结草稿与正常前端入口；新历史战局拒绝CA。真实浏览器未拦截接口，完成阶段选择、DSH生成、地图编辑、双引擎验证、3单位原生初始化和指挥，23项入口检查通过；随后DSH读取原生态势、双边炮击/机动、同源DSH独立推演、自然语言选点命令、账目与时钟通过。

真实选点测试发现短距离航路被摊满回合，已TDD修复为可用速度航路，保留通信/疲劳限制；原生重测到达正确位置。回执记录运动版本2，跨版本反事实明确拒绝，同版本分支不改主局。详见[接入与证据](docs/具名历史单位入口接入-2026-10-28.md)。**只有部分徐州阶段完成此链路，不是全45场验收；共同初态、完整数据及兵种覆盖仍未完成。** 用户数据、安装程序及GitHub未改动。

## 具名历史单位参数化链路与全目录复核（2026-10-27，未发布）

最新全套47/47组、483项unittest、0跳过，前端类型及生产构建通过。新增`verify_historical_operations.py`共13项，涵盖真实ID、父子去重、事实/估计隔离、阶段到场、旬级日期、独立速度、原生场景及冷恢复。详见[全45场复核](docs/全战局单位复核-2026-10-27.md)。

三个具名单位使用明确QA人数/坐标/装备参数，完成真实AFSIM双边交火、人工命令、原生反事实、4回合程序目标与严格时钟、真实DSH规划和观察工具、DSH独立推进及15项浏览器检查。**这不是完整徐州会战或45场历史交战验收；历史前端仍复用CA，42场缺档案、3场部分档案无可核部署。** 独立业务门槛`python tools/qa/historical_initial_audit.py --require-process-ready`当前退出1、0/45达标；离线软件回归通过不能替代它。证据在`.cache/qa/historical-operations/`，6份用户原存档不变，未替换安装包或上传。

## 版本化来源回放与编制接入（2026-10-27，未发布）

全套46/46组、470个unittest、0跳过，前端类型检查和生产构建通过。新增14项回归验证固定来源、单位身份、冷恢复、来源绑定、上下文限制和取消不提交。45场真实AFSIM新帧装载、三场真实DSH初始化及事件推进、既有原生工具实际分页读取、独立进程恢复48份测试局和15项浏览器检查通过。当前仅三场保存173条编制参考，全部仍无本帧部署与兵力基数，AFSIM作战实体为0；其余42场编制未整理。**不是45场历史部队交战验收，历史开放与合成演习共用初态仍未完成。** 原6份存档可读且摘要未变，安装包未替换，GitHub未同步。见[完整进度与证据](docs/历史初态整改进度-2026-10-27.md)。

## 初态档案基础与渲染整改（2026-10-27，未发布）

第一片新增历史初态档案层13项回归；当时全套45/45组、456个unittest、0跳过，前端类型检查及生产构建通过。回溯军标绘制阻断已修复：1440／900像素响应夹具中两个已定位单位均可显示，另一个未定位单位不误放置，空帧不虚构军标。武汉118、徐州10、冀中45条番号登记为部分事实整理，尚缺位置、基数与过程模型。该片尚未接入运行，后续接入结果见上一节；**六种入口与全45场历史初态仍未验收**。未替换安装包、未迁移用户存档、未上传。详见[整改进度](docs/历史初态整改进度-2026-10-27.md)。

## 历史初态业务验收失败（2026-10-27）

已检查本机6份存档及全部45个目录条目。45/45来源帧无单位；45份底表各6个教学编组，派生种子各2个、双方各3000人。45场真实AFSIM回溯全部装载成功，但累计107个实体仅为地名参考，作战单位仍为0。浏览器复核了4份已初始化存档；测试响应加入1个有坐标单位，回溯渲染仍不绘制，证实提前返回阻断。另2份初始化分别因实体身份重复及冻结库文件缺失未提交。所有原存档校验未变。详见[全45场审计](docs/历史初态全场景审计-2026-10-27.md)。

3.7.0引擎解耦的44/44组、443用例、32项最终载荷入口及11项真实界面推进检查仅证明各自机械契约；不能作为历史初态完整性通过。最新用户约束是两种历史用途共用真实历史初态，局部代表编组只限合成教学；这项要求尚未实现。未上传GitHub。

## 3.6.0 军事标图与原生skill（2026-10-27）

全量43/43组、434个unittest、0跳过；新增14项标图TDD回归，前端类型检查与生产构建通过。源码和最终冻结载荷各完成20项浏览器操作及9项真实AFSIM连续性检查；两次DSH实际执行专用skill、图例检索与校验，约18.6秒/14.1秒，只生成待确认草稿。独立冷恢复保留5个标注和单位显示覆盖，权威战局不变。实际安装已更新3.6.0并通过5项只读窗口检查，9份原对局、模型密文与密钥校验一致；原书扫描库未打包。目录取用、使用方式及证据范围见[3.6.0验收](docs/releases/v3.6.0.md)。未上传GitHub。

## 3.5.0 历史条件可控推演实测（2026-10-27）

安装版湘西会战资料派生局`e5dc3577c1a2`真实推进5轮：DSH skill生成、地图/自然语言控制、原生单位Agent、双方火力、航空防空、桥梁、补给及程序目标通过；30条明确决策、人员装备与粮弹账连续。两次AFSIM对照、取消不提交、导入冲突保护、隔离恢复、9个分析标签及5组真实分项对照通过。重跑42/42组、420用例、0跳过，前端类型检查通过。自动转折漏检、解释内容错误、取消提示遮挡、军标命中及航空统计口径仍有问题；地形/射界和完整历史初态尚缺。详见[实测报告](docs/历史条件可控推演实测-2026-10-27.md)。原8份会话和模型密文/密钥未变，未修改产品代码、未上传GitHub。

## 3.5.0 史实基础派生与过程审计（2026-10-27）

42/42组、420个用例、0跳过；45份来源派生种子的真实AFSIM装载/遥测通过。真实DSH skill链、双边炮击、自定义2对4编组、最终载荷18项真实模型UI、原生取消及12对12编组一轮均通过。最后23项界面回归复用真实生成产物，仍执行真实AFSIM重载/创建，增加种子只读及收起恢复保留草稿检查。已替换本机安装，7份原会话、密文与密钥校验一致。完整边界见[3.5.0验收](docs/releases/v3.5.0.md)及[45项历史过程审计](docs/历史过程逐场审计-2026-10-27.md)：完整历史战局推演仍缺初态/阶段机制，种子装载不等于历史过程有效；生成实测约139–307秒，时延仍有波动。未上传GitHub。

## 3.4.1 等待反馈与交互（2026-10-27）

全量40/40组、399个用例、0跳过；等待状态浏览器18项、完整AppImage 21项和四种视口检查通过。地图顶部彩色细线、阶段/计时、断连与取消反馈、重复点击保护、单位DOM保留和射程开关均已验证；成功推进调用真实AFSIM，异常等待分支使用可控响应。实际本机已替换3.4.1，窗口/API及包内后端身份一致；两份原局、模型密文及密钥校验未变。详见[3.4.1验收](docs/releases/v3.4.1.md)。未上传GitHub。

## 3.4.0 地图工作台与本机替换（2026-10-27）

全量40/40组、399个用例、0跳过；新增原始JSON保真恢复回归。顶部、左侧、右侧折叠面板和四种视口通过；真实AppImage完成18项界面及命令/存档检查，冻结后端完成AFSIM、史料回放及真实DSH分析。已替换本机AppImage、菜单和桌面入口，核对8700为包内冻结进程，保留两局、配置和密钥。详见[3.4.0验收](docs/releases/v3.4.0.md)。未上传GitHub。以下历史记录保留当轮范围。

## 团级模型与严格史料回放（2026-10-27）

最新全量40/40组、397个unittest、0跳过；追加的史料守卫9项和上下文6项均通过。45项统一团级模型真实推进与5组敏感性对照共50项通过；严格史料首帧45项及湘江全事件51帧通过。真实DSH开放教学局完成8轮、48条决策并由程序结算，另有只读AFSIM干预、真实DSH态势分析及宽窄前端验证。发现的非法ID已按TDD加入限定反馈重试；真实红方仍有重复过河的规划弱点。旧存档已校验备份后按授权清理，保留本轮两局，配置与密钥未变。完整范围、证据和边界见[验收记录](docs/团级多兵种与严格史料回放验收-2026-10-27.md)。以下较早记录保留当轮范围。

## AFSIM源码接入验收（2026-10-27）

新增项目内AFSIM组件、DSH原生MCP领域插件、有限观察与命令执行。最新全量38/38组、378个unittest、0跳过；45/45目录真实装载/命令往返、7类教学规则28回合原生对照、20兵种运动、持续移动/恢复通过。两份航空局部想定另有目标打击、资源守恒、历史归因、真实模型分析、只读反事实、浏览器及冻结后端实跑。结果与已知边界见[本轮审计](docs/AFSIM功能审计与改进-2026-10-27.md)，初次接入证据保留在[验收记录](docs/AFSIM接入验收-2026-10-27.md)。武器/地形及历史编制未完成标定，25份适配初态仅验证运动。组件及插件包使用说明见[插件文档](plugins/dsh-afsim/README.md)。本机安装版未替换，GitHub未同步。

## 3.3.0 安装与发布验收（2026-10-25）

战棋指挥、原生单位 Agent、命令恢复和 JSON 导入已纳入 Linux 安装包。发布前36/36组、322个用例、0跳过；冻结后端6组（含真实 DSH 解析和原生单位工具）、AppImage界面11项及原生菜单通过。实际菜单已启动3.3.0包内后端，保留本机模型配置、密钥和两个安装版对局。构建与范围详见[3.3.0版本说明](docs/releases/v3.3.0.md)。下面日期较早的“未发布”描述保留当轮状态，本轮发布取代该限制。

## 战棋指挥 TDD 修复（2026-10-25，尚未发布）

七项审计问题已按失败回归→修复→复测处理，详见[修复与证据](docs/战棋指挥TDD修复与复测-2026-10-25.md)。`verify_command_recovery.py` 新增10项后端测试；`command_recovery_browser.js` 覆盖草稿、迟到响应、409恢复、丢失响应幂等、单位对照、控制范围切换和导入。全量36/36组、322个unittest、0跳过；原有浏览器、Electron与8项真实DSH检查通过，保持high/65,536预算。Worker与前端依赖审计为0；原配置及6个对局未变，安装包未替换、未同步GitHub。

## 战棋指挥本地验收（2026-10-24，尚未发布）

当前源码新增地图选点、单位/全局自然语言草稿、队列、持续任务、逐单位记录及按需原生DSH单位Agent。详见[验收记录](docs/战棋指挥验收-2026-10-24.md)和[实施规划](docs/战棋指挥与DSH智能体开发规划.md)。回归、浏览器和真实模型入口为 `verify_commands.py`、`verify_command_backend.py`、`tools/qa/command_browser.js`、`tools/qa/command_live.py --live`。完整离线回归不调用模型；真实测试使用隔离战局及DSH目录，保留原有配置与对局。安装包未重建，未同步GitHub。

## 空正文恢复发布验收（3.1.4，2026-10-22）

修复 `finish_reason=completed` 无正文时的误导提示，增加同会话、每次操作最多一次的自动恢复；保持原推理强度和输出预算，恢复结果仍经过完整提交守卫。全量26/26任务及SDK/后端139项测试通过；故障时会话的隔离副本真实续推第9→10回合通过，未自然复现空正文，自动恢复分支由故障注入验证。细节与限制见[空正文恢复修复](docs/空正文恢复修复-2026-10-22.md)。对应发布版本为3.1.4，包含AppImage、Ubuntu安装包和便携包。

## 已发布修复验收（3.1.3）

修复HP变化未展示、计数被空值覆盖和新退场记录遗漏；新增数据完整性说明。当前战局空项清单、真实数量建账测试和范围限制见[战损记录与空项核查](docs/战损记录与空项核查-2026-10-22.md)。该版本已按后续上传指令发布。

后续修复输出预算与角色配置提示，23单位失败战局副本连续两回合真实模型验证通过，详见[输出预算耗尽修复](docs/输出预算耗尽修复-2026-10-22.md)。按用户随后要求，本机裁决配置已改为65,536 token、高推理强度，预算建议按钮保留所选强度；仍拒收截断输出。此前两回合实测使用的是32,768 token、低强度，不能作为当前高强度配置的性能结果。

## 历史发布验收（3.1.2，2026-10-22）

完整构建依赖审计8个中风险节点已消除，前端及Worker审计为0。上甘岭局部想定完成20次真实模型推进（15分钟/回合，04:00至09:00），含检查点恢复；逐回合审计通过。发现并修复DSH落盘时序、零HP单位几何影响与恢复后控制栏不同步。Ubuntu增加带菜单和图标的`.deb`，同时保留AppImage与便携包。

详见[3.1.2发布验收](docs/发布验收-3.1.2.md)，其中明确记录中途修复、原生领域工具调用为0、可选图层计数缺失以及HP归零提示，不能将这次长时运行解读为所有模型行为与史实均验证通过。

## 历史发布验收（3.1.1，2026-10-22）

完整矩阵、失败原因、修复与限制见[3.1.1发布验收](docs/发布验收-3.1.1.md)。本轮28/28离线、Worker和Docker任务通过；桌面环境131项用例通过，补齐离线环境的100项SDK跳过。新增20回合连续运行与异常输入/并发回归；浏览器验证下载、问答重试、配置恢复、战场图层、离线地图与移动布局。

真实DSH/vLLM完成开局、两个15分钟回合、原生工具、问答、复盘、归因、重启后成对分支与0.851秒原生取消。Linux包实际启动并连接模型，原8700战局完整保留。模型与界面夹具证据分开记录；不宣称所有战役或操作系统均已实测。

## 上轮结果（3.1.0，桌面与加密配置）

本节保留3.1.0当轮汇总，最新结果见页首；各轮记录保留当时范围与历史数量。

| 检查 | 当前结果 |
|---|---|
| `.venv/bin/python verify_all.py --with-worker` | 25/25离线任务通过；含Worker类型检查与本地打包，不调用模型 |
| `verify_battlefield.py` | .venv 16/16；wargame 15通过、1项缺Streamlit跳过 |
| wargame桌面后端 / Harness / 领域工具 | 25/25、27/27、12/12 |
| 九场战役 / 地理锚点 | 9/9；240项断言通过 |
| 因果模块 / wargame插件与分析API | 9/9、13/13 |
| 配置、密文与角色预算 / 程序时钟 / 实际重启恢复 | 15/15、10/10、1/1 |
| 实际模型 | DSH/Qwen原生工具、在途取消、完整战局与成对原生分支实测；详见新架构报告 |

本轮实际DSH/Qwen初始化与推进保留22单位，时间严格04:00→04:15（900秒）；使用加密配置与用户新Key再次连接成功。8700旧进程已保存原战局并重启，态势、历史、回合数、轨迹一致。浏览器固定响应验收覆盖资料库、问答草案、配置保存、推进、因果面板和390像素布局。详细范围见[本轮验收报告](docs/桌面与配置验收-2026-10-22.md)。

最新结论及未通过的语义项见[功能验收报告](docs/功能验收报告-2026-10-21.md)，
地理来源与边界见[锚点说明](docs/抗美援朝地理锚点.md)。这些结果不代表九场战役都完成了真实模型多回合验证。
新增运行时与反事实的最新结果见[因果分析与DSH插件架构](docs/因果分析与DSH插件架构.md)。

## 安装与启动

在仓库根目录执行；Python 依赖安装到 `.venv/`，Node 依赖安装到 `node_modules/`。

如果当前终端加载了 ROS 2 环境，先移除 ROS 的包发现变量，避免 `/opt/ros` 的 `launch-ros` 元数据污染项目虚拟环境：

```bash
env -u PYTHONPATH -u AMENT_PREFIX_PATH -u COLCON_PREFIX_PATH \
  -u ROS_DISTRO -u ROS_VERSION -u ROS_PYTHON_VERSION -u ROS_LOCALHOST_ONLY \
  .venv/bin/python -m pip check
```

`verify_all.py`、Linux 冻结构建和 AFSIM 冻结探针会自动执行同样的隔离。PyYAML 不属于 Gentactix 运行依赖。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt --index-url https://pypi.org/simple
npm ci --no-audit --no-fund
.venv/bin/streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

打开 <http://127.0.0.1:8501>，在侧栏填写自己的 DeepSeek API Key 和场景。
Windows 可使用 `.venv\Scripts\python.exe` 和 `.venv\Scripts\streamlit.exe`。

## 一键验收

```bash
# Python 功能回归，无需密钥
.venv/bin/python verify_all.py

# DSH/AFSIM 桌面与 SDK 全量回归；UI 专项自动使用 .venv
conda run -n wargame python verify_all.py

# 同时检查 Worker 构建和容器内的运行数据；需要 Node.js 22 和已启动的 Docker
.venv/bin/python verify_all.py --with-worker --with-container
```

失败时返回非零退出码。逐项日志在 `.cache/qa/*.log`，汇总在
`.cache/qa/results.json`。脚本不发布应用，不调用真实模型。
运行器会排除继承的 `PYTHONPATH`，避免本机 ROS 等环境污染依赖检查。桌面/DSH
回归可在 `wargame` 环境执行；Streamlit 专项会自动改用仓库 `.venv`，也可用
`GENTACTIX_UI_TEST_PYTHON=/path/to/python` 指定统一的 UI 测试解释器。这样不会把
Streamlit 的应用依赖混入 DSH SDK 环境；若该路径不存在，脚本会回退到当前解释器并在日志中保留导入失败。

纯地理锚点回归不依赖 Streamlit，可直接使用打包环境运行：

```bash
.packaging-venv/bin/python verify_anchors.py
```

真实 DeepSeek 联调需要可用密钥，并产生 API 用量；它不包含在默认离线验收中：

```bash
.venv/bin/python live_workflow_probe.py
```

脚本从 `DEEPSEEK_API_KEY` 或终端隐藏输入读取密钥，不保存密钥；验证鉴权、模型列表、
初始化、推进、复盘、问答和 JSON 导出。结果位于 `.cache/qa/live-workflow-results.json`，
战局快照位于 `.cache/qa/live-battle.json`。

API 客户端按 `HTTPS_PROXY` / `NO_PROXY` 选择本次请求的路由，不再解析无关的
`ALL_PROXY=socks://…`。因此不必删除或全局修改本机代理配置。
如需让 DeepSeek 直连，可在现有 `NO_PROXY` 中追加 `api.deepseek.com` 后启动应用。

## 2026-10-21 验收结果

环境：Linux、Python 3.11.11、Node.js 22.20.0、Streamlit 1.49.1、
OpenAI SDK 3.35.1；Docker 镜像使用 Python 3.13。

**17/17 个验收任务通过**。原有脚本的 302 项检查与新增的 24 个测试用例全部通过。

| 范围 | 验证内容 |
| --- | --- |
| 几何与数据 | 机动、补给、包围、指纹复现、战役参数隔离、坐标锚点、名单及数值守恒 |
| 模型调用层 | JSON 提取、模型回退及后续回合、鉴权错误、坐标纠错上限、复盘和问答 |
| 史料与地图 | BM25 命中及无关查询、缓存更新、来源注入、军标、轨迹、扇区、降级空心环 |
| 应用完整流程 | 初始化→推进→复盘→问答→导出→重新开局；API 失败保留原战局 |
| 会话与导出 | 不同会话的列表隔离、最新回合及复盘/对话即时进入 JSON、渲染自检不修改战局 |
| 构建 | TypeScript 类型检查、Wrangler 本地打包、Docker 构建、镜像内史料和裁决参数加载 |

另外使用浏览器实际检查了输入校验、卫星瓦片和双方军标加载、缩放、底图切换、
全屏、示例交战自检、推进、复盘、问答及文件下载；下载 JSON 包含最新回合、
两条战报、复盘和两条对话。
浏览器流程中的 DeepSeek HTTP 响应使用固定测试数据，应用及 SDK 流程实际执行。
截图和下载文件位于 `.cache/qa/`，属于本地验收产物。
容器启动后的 `/_stcore/health` 返回 `ok`。
实际 SRTM 查询 `(39.9, 116.4)` 返回高程 55 米，海陆判定为陆地。

## 本次修复

- 模型回退后记住可用模型，后续回合继续调用。
- 各会话独立复制默认列表，防止战报与聊天共享引用。
- 所有状态更新完成后生成导出，消除快照滞后一轮的问题。
- Docker 包含 `adjudication/` 的 Markdown 数据；史料和裁决数据修改可触发部署工作流。
- SRTM 无高程数据时保留海陆面具结论，避免将内陆判为水域。
- 按目标地址选择代理，设置连接超时 10 秒、读取超时 180 秒，由 SDK 最多重试 2 次。
- 连接重试耗尽后仅清除该密钥的客户端缓存，下一次操作使用新的连接池。
- 连接、超时、鉴权和限流分别显示对应提示，网络故障不再误报为 AI 生成数据错误。
  断线失败时保持原战局与回合数，再次点击可继续推进；已加入运行时回归测试。

## 真实 DeepSeek 联调结果（2026-10-21）

用户提供密钥后，实际 DeepSeek 联调 **6/6 阶段通过**。密钥仅通过隐藏终端输入
提供给测试进程，没有写入仓库、结果文件或战局快照。

| 阶段 | 实测结果 |
| --- | --- |
| 鉴权与模型列表 | 请求成功，返回 `deepseek-flash`、`deepseek-v4-pro` |
| 初始化 | 生成秦赵双方共 22 个单位，史料检索与几何裁决正常 |
| 首轮推进 | 保留 22 个单位，形成两条战报；位移越界 0、兵力数值异常 0 |
| 战略复盘 | 返回 753 字复盘及推理字段 |
| 上下文问答 | 返回 633 字回答，会话包含用户提问和助手回答 |
| JSON 导出 | 包含最新回合、双方单位、两条战报、复盘和两条对话 |

上述流程通过真实应用回调及 OpenAI SDK 执行，模型 HTTP 响应没有打桩。
这是一次场景与一轮推进的功能联调，生成内容的历史准确性仍需结合史料核对。
详细耗时、模型及用量记录在 `.cache/qa/live-workflow-results.json`。

### 8503 连接异常修复后的复测

使用 8503 相同的预览脚本与真实第 1 回合快照，并直接调用应用自身的客户端工厂，
连续成功推进至第 2、3 回合，分别耗时 20.45 秒、15.21 秒，均保留 22 个单位。
未出现连接错误或兵力数值异常。第 3 回合产生 2 条位移越界提示，几何裁决正常报告，
这是模型内容告警，不属于网络或数据解析失败。
结果记录在 `.cache/qa/connection-recovery-live.json`，
推进后的快照在 `.cache/qa/connection-recovery-battle.json`。

## dsh harness + Vue3/Electron 桌面版（2026-10-21）

环境：conda `wargame`（Python 3.10.19，无 Streamlit）、DeepSeek Harness Python SDK
（`sdk-minimal` profile）、局域网 vLLM `qwen3.8-flash-next-iq3_s`（OpenAI 兼容端点）、
Electron 33 + Vite 6 + Vue 3.5。连接参数在 `.env.wargame`（gitignore），
harness 使用项目内 `.dsh-wargame-home/`，**未读写 `~/.dsh`**。

| 范围 | 验证内容 | 结果 |
| --- | --- | --- |
| 离线回归 | `verify_harness_engine.py`：JSON 抽取（裸/围栏/散文包裹/坏 JSON）、坐标反思重试与强制放行、键名归一化先于坐标校验、`dsh_home` 隔离断言、复盘/问答上下文、提示排空 | 11/11 通过（wargame 环境）；`.venv` 无 SDK 时自动跳过 |
| 全量套件 | `verify_all.py`（`.venv`，含 Streamlit 旧链路）：确认 `geo.py`/`state.py` 的 streamlit-可选重构无回归 | 14/14 通过 |
| 真实联调 | curl 驱动 uvicorn 后端：创建会话→初始化（22 单位、5 处锚点吸附、RAG 注入 7 段、指纹）→推进（第 1 回合，名单 22→22，位移越界 0、数值异常 0）→复盘（1436 字）→问答→JSON 导出 | 全部通过，模型经 dsh harness → 局域网 vLLM，未打桩 |
| 桌面 UI | Electron 生产构建 + CDP 驱动：勾选裁决→点初始化→第 0 回合就位；战报正文渲染、裁决面板指纹、单位表、越界 0 | 通过，截图 `.cache/qa/desktop-adjudication.png` |
| 地图与功能对齐 | 按 `viz.py` 原设计重写前端地图（`frontend/src/tactical.ts` + `MapView.vue`）：北约军标（红菱形/蓝矩形+兵种核心符号+铭牌）、行军轨迹（虚线+➤ 箭头+蚂蚁线动画）、交战半径按攻击方射程推导（×1.2，兵种查表兜底）、定向扇区（±30°）/降级空心环、半径分级配色、底图组含 Esri 海洋/地形（高德因 GCJ-02 保持隐藏）、图层控制台右上展开、全屏按钮左上 | CDP 实测：23 军标、自检扇区+火力蚂蚁线、第 1 回合 6 条轨迹箭头 |
| 分析层对齐 | 补齐旧 Streamlit 的全部分析显示：⚔️ 交战统计 caption（0 处解释/扇区/空心环/丢弃原因）、📚 史料注入 caption 与侧栏注入明细（段数/来源/预览/约束提醒）、🧱 名单守恒与 ☠️ 歼灭/☑️ 可疑/📉 数值异常（按 kind 格式化）、⚖️ 裁决汇总统计行/无接战距离解释/兵种列与最近敌军名/📐 几何尺度明细表/⚖️ 裁决口径说明/越界明细（实走/上限/超出 km）、🔧 渲染自检开关+渲染器版本标记、待机欢迎界面 | 第 0/1 回合实测文案与旧版口径一致，截图 `.cache/qa/desktop-full-v2.png` |

前端另有 `npm run typecheck`（vue-tsc 严格模式）与 `npm run build` 通过。
`gentactix/geo.py`、`gentactix/state.py` 改为 streamlit 缺失时可导入（提示改走
`GEO_NOTICES`，由后端转交前端 toast），旧 Streamlit 链路行为不变。

## 桌面端缺陷排查与补全（2026-10-21 第二轮）

新增 `verify_desktop_backend.py`：只打桩 `harness_engine.complete`（模型出口），
锚点吸附、坐标审计、名单守恒、裁决内核、快照与导出全部真实执行，无需密钥。
12 项覆盖：前置守卫（404/409/422）、初始化快照契约（T+0 裁决指纹、RAG 关闭
可见说明）、名单守恒回填与位移越界「只报告不拉回」、面板补算兜底、复盘/问答、
对话限长 40 条、导出双文件名、会话隔离、坏 JSON 502 且原战局保留、
重新开局白纸保证、模型操作串行化。wargame 环境 **12/12 通过**；
`.venv` 缺 fastapi/SDK 时自动跳过，`verify_all.py` 升至 **15/15**。

比对 app.py 后修复的桌面端缺陷：

| 缺陷 | 修复 |
| --- | --- |
| 裁决面板来源 caption 引用了不存在的 `source_kind==="file"` | 快照透出 `spec.source` 路径，caption 与旧版同口径（实测显示 `adjudication/长平之战.md`） |
| 后端缺 app.py 的「面板补算」兜底（开关开着但无裁决结果时面板空白） | `_snapshot` 按当前战局补算并持久化，回归测试覆盖 |
| harness 单子进程，并发模型调用会 JSON-RPC 串包 | init/next/review/chat 一律经 `_OP_LOCK` 串行 |
| 开局前侧栏不显示史料库索引统计 | 挂载时拉取 `/api/corpus`（实测「已索引 1 个文件 / 7 个片段」） |
| 侧栏缺内核版本 caption | `/api/health` 暴露 `adjudicator_version`，实测显示 `geo-1` |
| 地图下方缺旧版裁决汇总行与位移越界警告 | 数据实况条补齐（实测指纹 `c5d4f2c3fd29` 与上一轮一致，可复现性成立） |
| 问答提问要等回答返回才上屏（旧版即刻上屏） | 前端乐观追加用户消息，快照回来整体替换 |
| RAG 默认值与旧版不一致（旧默认关） | 恢复默认关闭 |
| 战报/复盘/问答里的 Markdown（`**`、`##`）裸露成纯文本 | 新增 `frontend/src/markdown.ts` 最小安全子集（先转义 HTML 再渲染），node 单测通过 |

CDP 实测（真实局域网 vLLM，未打桩）：待机界面→三开关→初始化（23 单位、
RAG 注入 7 段、T+0 裁决指纹）→自检扇区随开关 1→0→裁决面板（来源路径、
无接战距离解释、9 列单位表）→复盘（长文生成）→问答（提问即刻上屏、回答到达）。
截图 `.cache/qa/desktop-final.png`。

已知边界（非缺陷）：Electron 刷新后前端不自动恢复后端会话（旧 Streamlit 的
session_state 会）；行军轨迹按单位名匹配、改名丢轨迹，与 viz.py 同口径；
本轮 vLLM 生成 23 单位初始 JSON 耗时约 10 分钟，属外部推理性能。

## 地形标定与回合节奏（2026-10-21 第三轮）

针对「部队移动是否合理、地形是否被考虑、要不要高程数据」的分析结论落地两项修改，
并全部重测。高程数据**没有**进入裁决内核：内核必须保持纯标准库、可离线复现，
在线 SRTM 会同时破坏这两点（`geo.py` 的海陆复核仍用 SRTM，职责不同）。

| 修改 | 机制 |
| --- | --- |
| 战役标定 `terrain_factor` | `adjudication/<战役>.md` 写下该键的瞬间**覆盖**模型自报的 `current_terrain` 标签（模型把丹河河谷丘陵标成平原 ×1.0 是实测错误）；未写下则维持按标签查表。裁决结果新增 `terrain_source`（模型地形标签 / 战役参数库标定），面板与摘要行明示哪个在生效；指纹包含该来源，标定前后指纹不同但仍可复现 |
| 建议回合跨度 `time_step` | 新增元信息键（不参与几何计算），`/api/battles` 透出 `{name, time_step}`；Vue 端选择战役时自动预填「单回合时间跨度」并显示提醒（30 分钟回合下古代军队每回合只能挪 1–4 km，两军永远接触不上）；Streamlit 端显示同口径 caption |
| 长平之战标定 | `terrain_factor: 1.4`（丹河河谷丘陵）、`time_step: 6小时`；`_template.md` 补注释示例 |

离线回归（全部新增断言可失败）：

| 脚本 | 新增内容 | 结果 |
| --- | --- | --- |
| `verify_adjudicator.py` | terrain_factor 覆盖标签：来源切换、机动距离 ×0.8（2.0/1.6）、指纹变化、摘要行含「战役参数库标定」、`params={}` 仍走标签查表 | 75/0 |
| `verify_adjudication_lib.py` | 长平 explicit 含 1.4；`time_step` 不报未知参数；`time_step_hint=="6小时"`；`list_battle_details` 透出；参数表标「本战役标定」；越界值（0.5）报错且不生效 | 65/0 |
| `verify_desktop_backend.py` | `/api/battles` 带 6小时；init 快照 `terrain_factor==1.4`、`terrain_source=="战役参数库标定"`、`time_step_hint` | 13/13（wargame） |
| `verify_all.py` | 全量套件（自动发现上述新增脚本） | 15/15（.venv） |

前端 `npm run typecheck` + `npm run build` 通过。

CDP 实测（真实局域网 vLLM，未打桩）：选择「长平之战」→ 回合跨度自动预填
「6小时」并出现提醒 caption → 初始化完成（第 0 回合）。地图下方裁决汇总行：
`⚖️ 裁决 geo-1 · 指纹 b33de1ae12ff：单位 22 · 本回合可接触 3 · 粮道被断 0 ·
被围 0（半包围 0）· 退路已断 0 · 士气崩溃 0 / 动摇 0` —— **可接触 0 → 3**，
两军从「永远接触不上」变为可交战。裁决面板显示「已标定 7 项」，机动规则行
`…×1.4，来源：战役参数库标定——战役文件已写下 terrain_factor，模型自报标签被覆盖`；
单位表样例「秦军前军统帅部·王龁 可机动 10.29 km」。截图
`.cache/qa/desktop-terrain-fix.png`。

## DSH 智能体四步整改（2026-10-21 第四轮）

用户提交的 DSH 接入审计确认三个可复现可靠性缺陷（同名单位字段丢失、
`next_turn` 非原子提交、`finish_reason` 不检查）、一个观测缺口（思维链与
事件流被丢弃）且智能体闭环未形成。按批准计划四个提交一次做完，每个提交
各自带可失败的回归断言。

| 提交 | 内容 | 锚定测试 |
| --- | --- | --- |
| 1 状态可靠 + 观测透传 | `integrity._merge_missing_fields`：同名单位只回部分字段时按上一回合快照**只填不覆**补回（补回的是已存在的信息，不是编造状态），报告新增 `merged`；`init`/`next` 全部算成局部候选后**一次性直线写回**，任何异常 502 且会话逐项原样；`_gate` 白名单 `finish_reason=="completed"`，error/max-tokens/None + 非空文本一律拒收（半截 JSON 比可见失败更危险）；`extract_reasoning` 从 `assistant/message` 事件取思维块，复盘/问答返回真实 reasoning（旧硬编码 `""` 必挂），前端问答补「💡 璇玑思维链」折叠块 | `verify_integrity`（补回/不覆盖/幂等/`merged` 文案）、`verify_desktop_backend`（`check_movement` 抛错 → 502 且 war_state/turn_count/history 逐项相等）、`verify_harness_engine`（三种坏结束原因 + 真实 reasoning） |
| 2 持续角色会话 | 每战局每角色一条 DSH 会话 `gentactix-{id}e{epoch}-{engine|strategist|chat}`；进程内复用 → 磁盘 `resume_session` → 失败则新建 + **可见警告** + `decision_log`（每回合摘要，上限 30）重注入，失忆绝不静默；DSH 无清会话 API → 重新初始化只 bump epoch；env `GENTACTIX_PERSIST_ROLES` 默认关，旧单发路径原样 | `verify_harness_engine`（复用只 resume 一次/跨战局隔离/resume 失败回落+notice 只消费一次/热会话只发问题不带全量战报）、`verify_desktop_backend`（epoch 0→1、决策日志清空、失忆前缀注入一次） |
| 3 领域工具协议 | SDK 无自定义工具注册 → 应用层 JSON 协议：模型每步回 `{"tool_calls":[…]}`（≤4 条）或 `{"action":"submit_orders",…}`，后端执行后**同会话回喂**。三工具全只读/dry-run：`get_observation`（白名单字段视图）、`retrieve_history`（RAG 关 → `ok:false` 可见）、`evaluate_action`（deepcopy 后挪单位，走与事后审计**同一** `geo`/`check_movement` 函数）；坐标违规同会话反弹（复用「坐标物理规则冲突」文案）；≤4 步耗尽 → 502 状态不动；开关默认关，label 注明时延。顺带修复历史缺陷：`NAVAL_KEYWORDS` 缺字面「海军/水军」，模型最常写的标签判不出海军 | `verify_agent_tools`（12 项：协议文本/白名单不外泄 speed/干跑全等/反弹文案/耗尽抛错且状态不动/步间取消）、`verify_desktop_backend`（agent 端到端 tool_calls→回喂→提交；耗尽 502 状态全等） |
| 4 观测、预算、取消 | `RunObserver`：`turn/start`→「模型开始思考」、`step/start` 每 5 步节流、`usage.totalTokens` 越过 70% 上下文（262144）→ 一次性「截断」警告；快照透出 `engine_meta`（finish_reason/轮/步/tok/用时），地图下 caption 一行；`request_timeout_seconds=900`（实测大生成 ~10 分钟）；协作式取消 `POST …/cancel`：只在入口与步界消费，**在途调用不可中断**（endpoint 与 notice 写明），原子提交保证取消后状态不动 | `verify_harness_engine`（节流 7 步 2 条/token 警告只一次/meta 形状/900s 断言）、`verify_desktop_backend`（快照含 engine_meta；取消 → 409 状态不动 → 再推演正常） |

离线回归：wargame 环境 `verify_harness_engine` 26/26、`verify_agent_tools` 12/12、
`verify_desktop_backend` 22/22；`.venv` 全量 `verify_all.py` **16/16**（含旧门
`verify_workflow`/`verify_app_integration` 在 NAVAL_KEYWORDS 修复后仍绿）。
前端 `npm run typecheck` + `npm run build` 通过。

## 外部能力边界

命令行裁决探针还可运行 `python live_adjudication_probe.py`，密钥由
`DEEPSEEK_API_KEY` 环境变量读取；该探针记录模型违规情况，需要人工查看结果。

“实时情报搜集”目前仅在提示词中加入模拟突发事件，没有实现联网搜索。
底图与 SRTM 瓦片仍依赖外部网络。本次完成本地构建与容器启动，未执行 Cloudflare 云端部署。

## 抗美援朝战役入库验收（2026-10-21）

新增9份同名配对的史料卡与裁决参数、1份共用统计口径资料及20类近现代兵种。
九份档案约1.84万字，含39条出处链接；日期、统计范围和报告方分别记录。
几何参数、速度和缺字段射程均为工作估计，不作为历史测量值或武器性能表。

| 检查 | 结果 |
| --- | --- |
| `.venv/bin/python verify_all.py` | 17/17任务通过，含退化测量和离线探针；SDK相关测试在此环境跳过，另在wargame实跑 |
| wargame：`python verify_korean_campaigns.py` | 9/9：配对档案、参数、全部简称、跨战役检索隔离、领域工具检索、兵种、地面控制与历史提示词 |
| wargame：Harness / 桌面后端 / 领域工具回归 | 分别26/26、22/22、12/12，无跳过 |
| `frontend/`：`npm run typecheck`、`npm run build` | 均通过 |
| Python / TypeScript共用兵种表 | 20类的分类、符号和缺字段射程一致，显式射程优先、旧骑兵与战车行为保留 |

浏览器使用独立8721后端和8781构建预览，不触碰既有服务与会话。模型出口为
**明确标注的固定响应**，没有调用真实模型。实测九场可选、建议回合预填、所选史料
注入、T+0至T+1、裁决来源与兵种符号；12个军标实际位于地图可视区域。
修复Vue地图始终定位长平的问题：开局与换会话按战局中心定位；新会话中心从
`38.333,127.484`改到`40.55,125.2`仍显示全部军标，同局下一回合与自检保留平移。
页面未出现错误，截图和日志位于忽略目录`.cache/qa/korea-research/`。

本轮不据固定响应声称真实模型推演质量已验证，也没有实现严寒减员、坑道双层控制、
自动停战、口径切换或跨战役继承。各档案明确将这些列为建模约束与后续能力。

## 地形、射界、补给与人员装备展示（2026-10-21）

新增纯标准库`gentactix/battlefield.py`，由Vue快照与Streamlit地图共用：
地形点线面、球面扇形射界与最小射程、火力射程、补给节点/记录路线/几何估计、
人员与装备分别计数。退场单位最后记录跨回合保留，可用人数只计当前编组。

- `.venv/bin/python verify_all.py`：18/18任务通过，含退化测量；SDK测试另在wargame执行。
- `verify_battlefield.py`：最新复验.venv下16/16通过，覆盖未知值、零分母、非法计数、装备分类、加权比例、
  球面射界、坐标拒收、补给优先级、嵌套更新、退场/返回、只读性与Folium实际图层；
  wargame下15项通过，1项Streamlit渲染因该环境未安装Streamlit而跳过。
- wargame桌面后端最新25/25通过，覆盖初始化→部分计数更新→退场→导出、累计投入倒退拒收及显式战役锚点；
  Harness 27/27、领域工具12/12仍通过。
- `frontend/`类型检查与生产构建均通过。

独立固定响应后端8723、生产构建预览8783的Playwright实测：地形3、射程6、
最小射程2、射界3、补给路线8、补给点2；四类图层开关全部在开/关/恢复后计数正确。
地形底图按钮状态与Leaflet事件同步；下一回合人员比例从11.3%更新为14.7%。
1440×1000与390×844均验收，窄屏文档宽度390、表格在自身容器横向滚动，页面无错误。
截图和日志位于`.cache/qa/battlefield/`，全量日志为`.cache/qa/battlefield-full-suite.log`。

上述展示轮的位置与数字均为固定响应验收夹具；后续真实模型复验见下一节。未重启或修改既有运行会话。
本次增加展示与计数保留，没有新增确定性战损、道路寻径或DEM视线遮挡算法。

## 真实模型与有效性复验（2026-10-21）

完整结论见[功能验收报告](docs/功能验收报告-2026-10-21.md)。本轮18/18离线任务通过，
wargame中Harness 27/27、桌面后端25/25、领域工具12/12、战役9/9通过；
战场展示在.venv下16/16通过。新增重复记录、退场状态、累计投入倒退与装备单位遗漏回归，
累计分母倒退的回合被拒收且原战局不变。问答observer透传与能力/公式说明一并修正。

DSH连接实际配置的Qwen模型，短JSON、初始化、下一回合、问答、复盘、导出6个调用阶段成功；
另一次真实智能体执行观察与位移试算后提交，原战局不变。真实初始化202.20秒、
下一回合230.46秒，12个单位均保留，9个单位的人员计数完整。九场只做了离线资料与检索覆盖，
不将上甘岭一个真实样本泛化为全部战役的推理质量。

补入九场28个地理参考点后，再以新源码独立进程真实调用DSH/Qwen：初始化47.77秒、
下一回合67.03秒，两处高地的`node_name`声明均正确落位，12个编组保留且兵种均可识别。
受控近距离部署下，地形系数2.2、15分钟回合可判定接触；明确钟点`04:00→04:15`正确。
这并不构成九场多回合验收，也没有修复模型自由生成模糊时间的能力缺口。

**语义验收仍未通过：** 15分钟回合的模型时间从“拂晓前两小时”变成“拂晓前一刻”，
按字面推进105分钟，内核却仍按15分钟计算。当前没有程序级时钟校验；这项失败独立记录在
`.cache/qa/acceptance-20261021/live-timeline-check.json`，不能被回归脚本全绿掩盖。
地形图形和记录路线受阻标记也尚未进入完整的地形/运输结算。

## DSH原生插件与因果分析验收（2026-10-21）

新启用项目级Cordis插件，保留`sdk-minimal`，使用Native领域工具而非PTC；应用层JSON协议仍可选。
取消进入原生`Agent.cancel`，角色预算进入`agent/request`；轨迹持久化、时钟审计和几何归因经过应用插件钩子。

真实Qwen应用链条：开局68.22秒、原生工具回合83.44秒、归因解读33.22秒、成对原生分支160.83秒。
有6条公开决策声明、5个位移归因、1个状态转折候选；模型分支运行前后主态势、回合和战报完全相同。
独立在途取消测试约0.005秒结束为aborted；另外验证原生分支的实时事件订阅与精确父序号13。
主API真实取消约0.013秒返回200，生成请求409且主战局和消息不变；两臂精确继承父前缀，新增事件分别24/24与30/30落盘。

即时日志核验20/23、刷盘后同一轨迹23/23，partial与verified明确区分。
补充中文时分解析后，同一真实反事实响应的两臂钟点均复核为15分钟；这是离线复核，不是额外模型重复试验。
没有新增确定性时钟、伤亡或胜负因果模型；模糊时间、服务端随机性和历史结局先验仍是限制。
浏览器固定响应验收覆盖新页面、只读试算、归因、分支、失败恢复、取消与390像素窄屏；与真实调用证据分开保存。

命令：`.venv/bin/python verify_causal.py`，`conda run -n wargame python verify_runtime_plugins.py`。
完整协议、安装版本、未启用能力与证据见[新架构报告](docs/因果分析与DSH插件架构.md)。

## 抗美援朝第一次战役实时链路与输出预算复核（2026-10-22）

23单位、6小时回合的完整实时链路（真实局域网Qwen，未打桩）：初始化276.6秒/19671 tok，
`request/header`事件确认5个原生领域工具进入模型请求且运行时默认`reasoningEffort=high`。
第一次「下一轮」在16384输出预算下`finish_reason=max-tokens`被门控拒收：UI可见报错、
`failed-operations`工件落盘、回合与态势不变；重试提交T+1（6条决策带DSH事件引用、名册23→23、
时钟标签不可换算如实标unknown、原生JSONL复核9/9 verified）。

在途取消实测：`native-agent-cancel`送达引擎角色会话，约15秒落定，`turn/end`记为
`aborted(user)`，turn_count与23单位态势逐项不变。单步几何反事实撤销坦克分队推进后
红方切断4→3、被围1→0、退路已断1→0。

成对模型分支在16384下同样max-tokens拒收；上调`.env.wargame`的
`GENTACTIX_ENGINE_MAX_TOKENS`与`GENTACTIX_COUNTERFACTUAL_MAX_TOKENS`至32768后重跑：
初始化151.3秒/19956 tok、推进167.8秒/**25711 tok（超过旧上限，证实临界诊断）**、
成对分支精确继承父前缀（父序号13），两臂均可采纳，补给切断状态在两臂间可区分。
全程`~/.dsh`未触碰（mtime仍为9月19日）。23单位规模下16384不是安全预算，是概率性拒收；
更大兵员表若仍失败，按角色上调预算或压缩冗余上下文，保留用户选择的思考强度，不放宽finish_reason门控。

## 已保存战局删除与50步长测（2026-10-22）

详见[50步推演与输出审计](docs/50步推演与输出审计-2026-10-22.md)，附逐回合人工核查、408条单位账本与趋势图。
删除入口覆盖确认/取消、磁盘失败保留、忙碌拒绝、删除当前与其他战局、刷新不复活和390像素界面。
删除存档后仍保留原生审计历史，确认框明确说明。

真实DSH教学想定8单位，high/65,536输出上限，50个15分钟回合从04:00推进至16:30。
52次推进请求含2次空正文拒收（T24、T47），从原存档重试完成；不能记为无故障通过。
51份快照和原生轨迹、人员装备账本均通过检查；战报时间、满编表述、射界、补给数据源仍有不一致。
成功回合中位69.60秒，12次上下文压缩累计584.19秒。

发现50步归因输入375,088 token超过262,144上下文，本次去除重复分支元数据，
保留51条轨迹、300条决策、398个位移试算。真实复测129,246输入/6,556输出token，
88.93秒成功，high/65,536不变；原战局未变。解读仍有语义错误，见报告，不能把有效引用等同于正确结论。

修复后离线25/25任务通过；SDK环境相关81/81测试通过；审计器7项故障注入测试通过。
最终浏览器验证8单位、51轨迹、末步原生证据verified及窄屏布局。已本地打包，未上传GitHub。
# 补给、射界与战报一致性回归（2026-10-22）

`geo-5`统一显式补给节点/路线与地图通断，增加射击几何拒收及有限纠错，战报/复盘增加程序事实摘要与已知错误筛查。

- `python -m unittest verify_output_consistency verify_harness_engine verify_desktop_backend`：路径优先级、阵营/引用错误、折线截断、小控制圈、备选路线、缓存失效、射界边界/转向声明/重试耗尽、原子回滚、正文时间、人数与库存量纲、复盘审计。
- `python tools/qa/replay_consistency.py --export <导出.json> --out <新目录>`：不写原文件，不调用模型。旧50步得到51快照/408条一致路径，识别全部9次越界及13回合战报回退。
- 新源码真实续推T42–T45及定点复盘通过，维持high/65,536；不是另一轮完整50步。自然语言筛查仍非通用事实证明。

详见[修复与验证记录](docs/补给射界与战报一致性修复-2026-10-22.md)。

## 红军长征资料与目录接入（2026-10-22）

审计补全后为15场景、109条事件（9条小时级）、37项部队说明、48项数量记录与29项来源登记；26处坐标仍为现代地名参考。测试覆盖来源引用、未知数量、证据分级、日期异文、旧包座名称兼容、生成文件同步和1935／1936渡江隔离。
`.venv/bin/python verify_all.py`为27/27任务成功（含该环境SDK用例跳过）；SDK环境联合运行桌面、朝鲜战争、长征、工具、harness、配置、插件与发布边界共144/144用例通过。长征与基础功能联合21/21通过，含450种预算的完整条目摘录检查及15场景初始化必要章节完整保留。前端类型检查及构建通过。
未据此宣称完成史实逐小时复原或真实模型长测。编辑方式、核证差异和运行边界见[长征资料报告](docs/长征资料核查与接入-2026-10-22.md)。

## 抗日战争资料、矩阵与目录接入（2026-10-22）

新增20场景、106条事件（3条公开叙述的小时记载）、42项部队说明、60项数量记录、41项来源及28处现代地名参考。
`verify_anti_japanese_war.py`的11项测试覆盖来源、异文、未知值、父子统计范围、三次长沙隔离、同名地名、初始化必要章节、简称和生成文件同步。

- `.venv/bin/python verify_all.py`：28/28任务成功；该环境合计123个SDK相关用例跳过，不能当作全执行。
- `conda run -n wargame python -m unittest verify_desktop_backend verify_korean_campaigns verify_long_march verify_anti_japanese_war verify_agent_tools verify_harness_engine verify_model_settings verify_runtime_plugins verify_release_boundaries`：155/155通过，无跳过。
- 最后增加目录接口的20项与三次长沙检查、调整数量限定词显示后，桌面API、长征与抗日战争相关54/54复测通过。
- 两系列生成器`--check`通过，长征生成物保持不变；检查23份入口/史料文档的本地链接及报告引用地址，均有效对应。

回归发现百团大战数量行的“同上”会在独立摘录时丢失统计范围，已改为每行写明1940年8月20日至12月5日。
未运行真实模型、浏览器交互、历史地图配准或原始馆藏逐页校验；没有新建敌后裁决算法、重打安装包或替换运行中的战局。
详情见[抗日战争资料报告](docs/抗日战争资料核查与接入-2026-10-22.md)及[编辑入口](data/anti_japanese_war/README.md)。

## 可重放局部教学与真实逐场验收（2026-10-22）

开放推演/历史回放分离；后续检索在44份三系列资料中保留关键规则；前端兼容“日/天”。新增20份抗日战争背景的固定局部教学初态，7类规则、命令结算、库存账、可计算目标和命令反事实。数据为合成教学假设，非历史实际编制。

- 离线总入口30/30任务通过；`.venv`中127个SDK相关用例跳过。SDK环境联合159/159实际执行通过。新增核心13项、API4项；前端typecheck/build通过。
- 20/20局部想定完成真实模型终局，共74个提交回合、76条已核验DSH调用；high思考强度、65,536输出预算保持不变。每轮核对人员装备账、时钟及离线重放；每场检查决策对照、缺粮干预、目标及恢复。
- 6次早期脚本误报、2次真实运行时超时保留在失败档案；续验后通过不代表原始运行从未失败。7场攻坚和2场航空类均未达红方截止目标，尚未完成难度平衡、历史参数校准与策略质量验收。
- 浏览器夹具验证模式选择、日→天、固定跨度、目标及补给显示、只读对照、终局、刷新恢复和宽窄屏；该部分不冒称模型行为验证。

入口：`verify_missions.py`、`verify_mission_backend.py`、`tools/accept_missions.py`、`tools/qa/mission_browser.js`。详细结果与边界见[逐场验收报告](docs/局部推演规则与逐场验收-2026-10-22.md)。没有重启既有8700进程、重新打包或上传。

最后恢复显示修复后，桌面API、运行插件与局部API联合52/52复测通过；修复仅恢复参数来源显示，不改变已验收的教学结算。

## Linux v3.2.0 发布验收（2026-10-23）

隔离Python构建环境执行172/172回归通过，无SDK跳过；前端typecheck/build通过，npm审计0项漏洞。编译后端验证45个资料条目、20个固定演习、无模型初始化、导出导入、恢复和外部Origin拒绝。实际AppImage在Xvfb中检查原生模型菜单、64k预算、图标、固定初态、地图、真实JSON下载、刷新及桌面重启恢复，未关闭沙箱。Debian检查菜单、图标与包内资料；便携归档核对文件及符号链接。打包检查未重新调用真实模型，沿用上一节的20场真实验收证据；详见[版本说明](docs/releases/v3.2.0.md)。


## 万家岭资料勘误与持续会战准入（2026-10-31，未发布源码）

最新门禁：**109组、1144项unittest、0跳过通过**。新增11项资料/查询回归覆盖炮兵勘误、142师欠一团、出击精度、三时点、残敌、冻结版本和跨帧分页不串阶段；17条事件进入新1.2.0，旧版与默认保留。两次真实模型失败均留存；限定分阶段查询真实读完12条，宿主不变。

真实前端选择新版与DSH独立后端，19帧、64项流程检查及正常服务冷恢复通过，无API替身。它是资料帧与模型讲解，不是多日物理会战；讲解冗长/行政与配属措辞、窄屏顶部与重复日期/旧进度提示仍未通过质量验收。本轮没有前端源码改动、打包、替换安装版或上传。详见[本轮报告](docs/万家岭资料勘误与持续会战准入-2026-10-31.md)与[持续任务图执行细则](docs/持续会战任务图执行细则-2026-10-31.md)。

## 指挥观察契约与分层验收（2026-10-31，未发布源码）

最新E02门禁：**108组、1133项unittest、0跳过通过**。`verify_force_observation.py`新增10项，覆盖当前成员与行政参考、具名祖先链、节点统计、等待状态、按页构造、短群引用、旧UUID及fork命令映射。真实DSH读对来源开局、三级临时配属及旧局回退；79单位原生验证12移动/67保持，前端建群与确认10项通过，另做100次分合兵和冷恢复。

原自由提问二维输出、长随机ID漏抄失败未删除；短群引用仅在会话内有效，旧引用不迁移，错误引用继续拒绝。新增可复跑入口`tools/qa/force_observation_live.py --live`、`tools/qa/force_observation_benchmark.py`，完整证据与限制见[指挥观察验收](docs/指挥观察契约与原生分层验收-2026-10-31.md)。不是45场全程或历史效能通过。

## 会战资源指标与讲解一致性（2026-10-31，未发布源码）

X11/X12后续最终**112/112检查组、1183项unittest、0跳过**，类型/生产构建通过。新增`verify_supply_indices.py`6项及`verify_output_consistency.py`5项回归：分类粮弹派生指数、旧局只读/缺载、Python/TS显示一致、部分投入限定、具名目标与物理条件/前置分离，以及真实首轮pending误述。

真实DSH3轮粮食/指数78→76→74、AFSIM1轮78、最终前端21项含两后端/新首轮/900宽通过；人工查出首轮原文漏网后补拒收用例、移除DSH效果输入中目标运行账，并从第0轮做独立真实探针通过。三个世界最终冷恢复摘要一致。QA路径`.cache/qa/campaign-quality-2026-10-31/`；复跑工具`tools/qa/campaign_quality_live.py`、`campaign_quality_first.py`和浏览器脚本，均使用隔离19110与显式`--live`，不覆盖用户存档。

首轮状态漏网和一次测试服务过早关闭造成的浏览器连接失败均保留；未把CLI退出0当成功。情报时效连续性、自由语义、长期任务、完整会战与历史标定仍未通过，详见[资源/讲解复核](docs/会战资源指标与讲解一致性复核-2026-10-31.md)。下列各轮为历史证据，不与新成绩累加。

## 会战多方向目标评分（2026-10-31，未发布源码）

E03-B1最终**111/111检查组、1172项unittest、0跳过通过**，包含`verify_campaign_plan.py`16项、`verify_campaign_plan_backends.py`10项、目标/限时提示及原有根回归与上下文检查；前端类型与生产构建通过。可选`campaign-objectives-1`支持双边多方向AND/OR、依赖、端点保持和宿主评分。目标图不自动下令，V1要求双边目标，旧局不隐式升级。

实际AFSIM红方3轮、蓝方1轮及各自同前态待命干预通过，主局不变；真实DSH经Native工具完整读取4节点/5成员，并独立物理估计连续3轮，超过参考第2轮仍活跃。实际浏览器18项控制、8项只读复查通过；四局最终冷恢复摘要一致，HTTP目标分页缺失/过期`view_version`拒绝。真实脚本均在`tools/qa/campaign_plan_*`，完整证据和复跑范围见[本轮验收](docs/会战多方向目标图与双后端验证-2026-10-31.md)。

万家岭1.2.0六身份是每单位300人的数值QA估计，不是完整历史师级部署。初次真实API摘要误判502与前端选择器失败保留；DSH讲解省略“投入部”、露出内部ID和旧补给百分比滞后仍未修复。长期任务、10阶段生命周期、向导自动生成、45场默认迁移、历史战损标定和安装版未验收。

## 会战合成编组编辑与过程引用（2026-10-31，未发布源码）

该轮E01结果：**107组、1123项unittest、0跳过通过**，包含新增/删除/更名后的会战状态、计算分队分批入场、新旧冻结版本和身份篡改回归。真实DSH通过原生skill分片生成万家岭局部基线，前端实际增删/地图部署/更名/创建并推进；AFSIM五单位独立QA验证等待、移动和双边交火。DSH独立首次燃油账失败拒收，修正提示与诊断后同前态成功，未替代主局账。两种后端均通过第1轮冷恢复。

新增`verify_synthetic_campaign.py`，已由全量入口自动枚举；资源提示回归在`verify_dsh_resources.py`。真实入口`tools/qa/synthetic_campaign_live.py --live`，浏览器与DSH辅助脚本使用19103隔离后端。旧对局不升级，新定义冻结`synthetic-campaign-1`。具体证据、单次耗时和未完成项目见[合成编辑验收](docs/会战合成编组编辑与连续过程验收-2026-10-31.md)。没有完整45场验收、历史战损标定、长期稳定性或安装包更新。

## 会战级编制与分合兵（2026-10-31，未发布源码）

最新万家岭资料试点：104/104检查组、1104项unittest、0跳过，类型、生产构建和资料生成一致性通过。1.1.0含31参考身份、6局部执行身份、7个分时事件关联和4项局部余部声明；真实DSH生成/检索、AFSIM18轮含全员交战、同前态干预及浏览器10帧来源回溯通过。数值为估计，默认1.0.0未晋升；完整会战与历史标定未通过，独立DSH回溯讲解仍有格式失败待处理。见[万家岭分时编制验收](docs/万家岭分时编制与事件关联验收-2026-10-31.md)。下列保留以前各轮记录。

最新兵团分工：103/103检查组、1093项unittest、0跳过，前端类型与生产构建通过。任务预览/确认保留人工优先，4类分工进入原命令与回执；真实DSH两页预览、79单位AFSIM待命/攻击对照、浏览器13项实际推进及2项默认角色显示检查通过。每叶子一项主要动作，长期自动任务图与45场历史标定仍未完成。见[兵团任务真实验收](docs/兵团任务分解与真实验收-2026-10-31.md)。以下保留前几轮结果，不重复累加用例。

上一轮多层临时指挥：102/102组、1085项用例、0跳过，类型与构建通过；真实79单位AFSIM上级12条行军、DSH三条不同层级指挥链、浏览器11项操作通过。当前临时指挥与历史隶属区分，旧v1存档可读；完整会战资料及长期异兵种任务图仍待实施。见[多层临时指挥验收](docs/多层临时指挥实现与验收-2026-10-31.md)。

后续基础契约修复已开始：版本化目标绑定、DSH成员分页、阶段任务群/命令继承、余部范围声明通过。新增全量101/101组、1075项用例、0跳过；末轮13项专项包含1项全量之后新增的轨迹快照用例，其余重叠不累加。真实79单位AFSIM四项、真实DSH两页精确成员读取及浏览器9项阶段续接通过；类型检查和生产构建通过。45场完整会战及历史效能未通过整体认证，见[基础契约修复与验证](docs/会战基础契约修复与验证-2026-10-31.md)。下段保留首轮结果。

100/100离线检查组、1067项unittest、0跳过，前端类型与生产构建通过。新增会战累计序列显式部署入口、来源指挥树、守恒任务群和上级批量命令；96叶子冻结/恢复及旧版本容量通过。真实AFSIM的79单位4项验证与浏览器7单位群行军通过，模型配置和既有对局未改。以上为来源身份加明确数值QA假设，不是完整会战历史标定或79单位真实DSH生成验收。见[首轮验收](docs/会战级编制与分合兵首轮验收-2026-10-31.md)和[改造规划](docs/会战级多层编制与分合兵改造规划-2026-10-31.md)。


## 定时补给共享物理库存（E27，2026-11-05）

[本轮记录](docs/定时补给共享物理库存验收-E27-2026-11-05.md)，源码`8b772cdb1e91ce3a`。原定时配送器接入同一Native粮食与微升燃油；`gentactix/sustainment_intervals.py`为营养分时核验入口，`afsim_motion_nutrition.read_segments`只解码公开行。配置v1保持，物理回执v2独立微升时间账，禁止用整升桶差替代耗油；提交摘要不重新作为完整证据使用。

新增15项TDD、97项相关检查通过；60次新Native/23,341核账，含22单位51帧与132组同小时对照/2,424检查通过。22单位均为步行配置，动力耗油由三单位专项覆盖。旧56程序/13,985重读及旧定时编译24项默认输出保持，均不算新增执行。

本轮新源码全量门禁202/202组、2385项、0失败/跳过，分组耗时合计1308.81秒；25477份冻结输入保持，新增15项已计入总数。 可运行`python verify_sustainment_intervals.py`和`python verify_scheduled_physical.py`检查新合同。

下一步接续一毫秒初始化、正常DSH物理资源回执、持续队列、分合与阶段续接、共享渡运及前端整链。历史同日兵额、库存、道路与效能另行标定；公开连续机动入口仍关闭，R02及270格不签结。现有配置和对局保持，未安装上传。


## 正常连续机动与合兵亚秒保障（E28/E29，2026-11-05）

源码`a7d08f642477b01e`全量回归204/204组、2406项、0失败/跳过，分组耗时合计1293.68秒，25482份冻结输入保持。正常Native编译、实际DSH规划、持续队列、取消、真实单位参数显示及合兵保障已有隔离证据；E29新增25次Native含24份正常程序与1份明确的半秒时序探针，2520项核对及47字段冷恢复通过。57小时为模拟时间，非48小时墙钟稳定性。原E28的15次执行/647项在当前源码下重读保持，未算新增执行。

新增`verify_continuous_runtime.py`、`verify_subsecond_sustainment.py`可独立运行。`GENTACTIX_NATIVE_CONTINUOUS_PREVIEW=1`仅为隔离的地面验证开关，要求按时保障、分类粮弹与定时补给。默认连续机动、DSH直接计算该版本物理效果、共享渡运与航空仍未接纳；不能用验证开关代替发布验收。加载探针仅限1毫秒、零机动，普通亚秒片段按真实时长核验。历史同日兵额、库存、道路与效能，以及跨独立史料初态的完整续接仍需验收，270格与R02状态不变。详见[本轮记录](docs/合并编组亚秒保障与长窗口验证-E29-2026-11-05.md)。


## 检查点保存性能与兼容性（E30，2026-11-05）

源码`8676b4d344ad8c52`全量回归204/204组、2412项、0失败/跳过，分组耗时合计1363.87秒，25483份冻结输入保持。保存时从已捕获JSON建立独立快照，无变化保存提前返回；旧格式、原子替换、来源校验及事务隔离保留。新增6项TDD包括输入在捕获后变化、旧取消字段缺失时缓存签名一致、非法JSON与非字符串键。4模块76项专项通过；4次新增Native/187项核对通过，旧40次执行另计重读。

相同输入的普通运行单组对照：工作线程CPU9.004→7.923秒，HTTP11.530→10.412秒，47项状态字段及实际AFSIM程序保持一致。剖析运行带有显著测量开销，不作提速对照。未修改物理或模型预算，不能据此宣称完整历史会战或48小时墙钟稳定性通过。270格仍未验收、R02仍failed_blocking，默认连续机动与DSH新版物理入口保持关闭。受测隔离环境的SDK/runtime均为0.2.1rc5，requirements-dsh.txt仍声明rc2，干净安装复现性待R10验收。详见[本轮记录](docs/检查点保存性能与兼容性验证-E30-2026-11-05.md)。


## 会战阶段任务与分合兵整链验证（E31，2026-11-05）

后端/插件源码`b60ca752c1e75041`全量离线回归204/204组、2425项、0失败/跳过，分组耗时合计1336.96秒，25484份冻结输入保持。四项实际集成修复：小数归一化粮弹、运动状态登记与重编准入分离、无ID远目标预览、合法施工及版本化工事接续；13项新增回归。万家岭冻结身份的QA世界22→23→22单位，主线19轮至57模拟小时；跨两次阶段边界、持续任务、正常分合兵及真实单位Agent交付已留证。21份成功Native记录逐份重建6294核对，24项逐帧连续性、331项冷恢复对照通过；冷T18仅来源指纹输出不同，其余程序字节一致。真实第19轮工事10→30且材料16→15，旧校验器仍拒而新正常接口提交。

前两阶段完成、第三阶段与整体战局仍活跃；QA估计不是史实数值，不能作为完整历史终局或48小时墙钟长稳。控制器曾漏交持续任务命令，已保留撤销并明确重下达，不把输入错误当产品缺陷。270格全部未接纳、R02仍failed_blocking，独立历史初态接续、异质工事、共享渡运/航空、DSH新版精确物理声明及干净交付仍需验证；默认新版入口保持关闭。详见[本轮记录](docs/会战阶段任务与分合兵整链验证-E31-2026-11-05.md)。


## 配对工事接续与双引擎前端验证（E32，2026-11-05）

后端/插件`49edcbaa487aeddc`全量离线206/206组、2449项、0失败/跳过，分组耗时合计3090.41秒（分组预算600秒，首轮180秒超时已保留）；25487份冻结输入保持。修复异质工事基准与完整度分开取最小值造成的合兵后10→4隐性损失，新v3保留配对状态，旧v1/v2回放和旧标量程序保留。AFSIM实际对照、后续施工/炮击/冷续接通过；34份既有程序/原始回执6109项重建核对，含旧缺陷帧，重建没有新增执行。正常后端注册完整的真实DSH待命和施工各1次通过，模型明确申报两组参数及材料收支；旧失败已定位为QA脚本遗漏工具分发注册，未放宽核心验收。单位面板增加工事明细与战役状态搜索；完整生产App连接隔离真实API，22条UI命令、T7→T8真实AFSIM、三种宽度/键盘/刷新/新后端冷恢复通过。浏览器两项QA断言错误保留并在同一存档续验，没有重复推进。

这些是有出处身份和显式QA数值的局部验证，未完成历史数值标定、独立初态续接或完整会战终局；新版DSH精确物理/共享通路与航空、墙钟48小时、命令保存延迟剖析及干净交付仍待验收。270格全未接纳，R02仍failed_blocking；原用户服务、配置和对局未改，未安装或上传。详见[本轮记录](docs/配对工事接续与双引擎前端验证-E32-2026-11-05.md)。

## E49 统一命令接收与持续射击（2026-11-07）

隔离源码 `837e13628a340d3a`：`verify_command_reception.py` 16项、`verify_command_reception_receipts.py` 7项；相关回归共12组198项通过。16次真实Native及16份公开回执重验不重复计数。350秒C2与跨轮发射次数一致，装备毁伤余量对照仍失败，见E49/E50文档。构建前端经真实API验证截止保存、刷新、取消、旧局菜单及两个视口；完整回归待同源码冻结门禁结论，不等于45场/270格验收。

## 2026-11-20 当前会战级验收快照

当前源码完整门禁为 **253/253 checks passed**，前端 `npm run typecheck` 与 `npm run build` 通过。真实局域网 vLLM/DSH 连接测试返回 `finish_reason=completed`。

真实链路证据包括：铁原2.1.0 DSH＋AFSIM单回合与48小时连续AFSIM，万家岭22身份窗口，武汉79具名身份AFSIM规模、任务群机动和分合编，湘江1.6.0新圩与光华铺两个局部阶段，抗美援朝九个局部阶段组件，以及万家岭22单位8回合受控分支比较。证据目录和限制见[前后端算法可用性独立审计](docs/前后端算法可用性独立审计-2026-11-20.md)。所有真实记录使用显式QA估计参数，不能证明历史兵力、装备、部署、道路地形、武器效能或战损已经标定。

历史发布状态保持 `teaching_internal_only`。45个历史档案仍存在单位级事实缺口、下级覆盖缺口或历史效能未绑定。正式发布前仍需逐战役补齐来源、完成历史参数标定，并通过真实大规模长稳和干净环境交付验收。当前测试未修改用户配置、密钥或已有战局，也未上传安装包、Docker或GitHub版本。

最新只读前端周期探针（2026-11-20 20:32）显示：45个档案、671个最新单位节点、135个阶段、66个模板可用阶段，过程可执行阶段0个；人员事实671项缺失、装备事实671项缺失、部署事实670项缺失；372个来源事件中113个带事件键，113个操作带投入范围，20个操作带位置参考。下级覆盖为411项未声明、47项部分、213项未知，作用域候选27组，其中未解决0组。前端静态包48个文件、无缺失脚本资源，最大JS 477.1 KiB，发布边界仍为 `teaching_internal_only`。证据为 `.cache/qa/periodic-frontend/latest.json`。

## 2026-11-20 铁原2.2.0史实节点与真实链路复验

铁原阻击战新增不可覆盖的 `KW05-fifth/2.2.0`。该版本补充中国军网公开战史中的5月28—30日接触与展开、561团第3营、189师第566团、563团高台山和207高地、564团第5连内外加小孤山及6月11日新防线。父级师在团级事件中保持 `reference`，第561团第3营“毙伤敌1300余人”和第564团“10余辆坦克”分别作为敌方损失／当面装甲群的只读统计，不能进入单位人员账或AFSIM库存。逐单位现员、装备和精确阵位仍为未知。

新增 `verify_iron_tactical_detail.py` 7项。完整离线门禁 `.packaging-venv/bin/python verify_all.py --check-timeout 300` 为 **245/245 checks passed，0失败，0跳过**，日志见 `.cache/qa/full-gate-iron-220-20261120-r2.log`。2.2.0 Native AFSIM 单回合、8轮6小时连续回合、真实 DSH→AFSIM 单回合和显式交战均通过，证据分别为 `.cache/qa/iron-blockade-native-20261120-v22/result.json`、`.cache/qa/iron-blockade-48h-20261120-v22/result.json`、`.cache/qa/iron-dsh-live-20261120-v22/result.json` 和 `.cache/qa/iron-fire-live-20261120-v22/result.json`。

该验收只证明史料版本、事件绑定、父子范围、统计只读性、DSH/AFSIM执行和账目守恒。所有运行使用显式QA估计参数，`historical_fit_verified=false`，铁原仍未达到完整历史会战过程准入，发布状态继续为 `teaching_internal_only`。详细说明见[铁原阻击战史实复核与2.2.0优化](docs/铁原阻击战史实复核与2.2.0优化-2026-11-20.md)。

## 2026-11-20 湘江局部窗口事件绑定

新增不可覆盖的 `LM01-xiangjiang/1.7.0`，为新圩首日和光华铺上午两个可执行窗口绑定来源事件。新圩事件保留29日起桂24、45师增援的后续时序，光华铺事件保留红5师午后或晚间接替的异文，不提前生成部署。新增 `verify_xiangjiang_tactical_detail.py` 4项，湘江历史结构、回放、资料分页和版本绑定回归通过。逐单位人员、装备、阵位、道路与效能仍未知，完整湘江战役过程准入继续保持关闭。详细说明见[湘江局部窗口1.7.0事件绑定与验收](docs/湘江局部窗口1.7.0事件绑定与验收-2026-11-20.md)。

本次增量后的完整门禁日志为 `.cache/qa/full-gate-xiangjiang-170-20261120.log`，共 **246/246 checks passed**；随后四渡赤水增量门禁为 **247/247 checks passed**，大渡河—泸定桥增量门禁为 **248/248 checks passed**，腊子口增量门禁为 **249/249 checks passed**，乌江增量门禁为 **250/250 checks passed**，第一次战役增量门禁为 **251/251 checks passed**，第二次战役增量门禁为 **252/252 checks passed**，第三次战役增量门禁为 **253/253 checks passed**，日志为 `.cache/qa/full-gate-korean-third-110-20261120.log`。

## 2026-11-20 四渡赤水局部窗口事件绑定

新增不可覆盖的 `LM03-chishui/1.1.0`。该版本将土城青杠坡接战、一渡赤水、二渡赤水、三渡赤水和四渡赤水五个已由公开史料支持的窗口绑定到固定阶段操作和回放事件。土城窗口保留红3、红5军团参战部、红1军团第2师参战部与郭勋祺旅的接触身份；四个渡河窗口只装载中央红军渡河集合，按单方非接敌运输处理。太平渡、二郎滩、九溪口等尚未完成战术坐标核验，因此仍保存为无坐标地名，不能把现代聚落中心当作渡口或阵地。

新增 `verify_chishui_tactical_detail.py` 4项通过，覆盖五个操作的来源和范围、土城双边接触、四个单方渡运阶段、回放事件键绑定、旧版本冻结与未知事实保持。`.packaging-venv/bin/python verify_historical_links.py` 11项通过。该增量只改善历史事件与执行窗口的可追溯性，不填充人员、装备、精确阵位或战损，也不宣称四渡赤水完整战役模型已通过。

最新周期探针仍为 `teaching_internal_only`。45个档案、671个最新单位、135个阶段、372个来源事件和113个事件键，父子作用域未解决数为0；人员缺口671、装备缺口671、位置缺口670，完整会战过程准入继续关闭。证据见 `.cache/qa/periodic-frontend/latest.json`、[历史过程逐场审计](docs/历史过程逐场审计.json) 和 [四渡赤水1.1.0复核](docs/四渡赤水局部窗口1.1.0事件绑定与验收-2026-11-20.md)。

## 2026-11-20 大渡河—泸定桥局部窗口事件绑定

新增不可覆盖的 `LM05-dadu/1.1.0`。泸定桥阶段的6时许到桥与16时夺桥两个公开史料窗口已经绑定来源操作和回放事件键。两个事件使用红4团与川军第38团泸定桥守备部的同一历史身份，按时间顺序独立显示。安顺场船渡、两岸纵队、铁索攀爬、桥板状态和全军战损继续保持未标定。

新增 `verify_dadu_tactical_detail.py` 4项，历史链接11项通过。当前周期探针已更新至2026-11-20 20:32，事件键113个，父子作用域未解决数0，发布边界仍为 `teaching_internal_only`。证据见 [大渡河—泸定桥1.1.0复核](docs/大渡河泸定桥局部窗口1.1.0事件绑定与验收-2026-11-20.md) 和 `.cache/qa/periodic-frontend/latest.json`。

前端现在区分 AFSIM“组件已发现”和“运行验证通过”。`afsim.verified` 未为 `true` 时，启动页和工作台均禁用 AFSIM 选项并显示健康检查提示，避免在仅检测到文件时误进入推演。修改后 `npm run typecheck`、`npm run build` 和周期探针通过。

## 2026-11-20 腊子口局部窗口事件绑定

新增不可覆盖的 `LM08-lazikou/1.1.0`，将正面受阻、攀崖迂回、桥头突破和突破后通过四个公开史料时段绑定到固定操作和回放事件键。新增 `verify_lazikou_tactical_detail.py` 3项，历史链接11项通过。当前周期探针（2026-11-20 20:37）显示事件键117个，父子作用域未解决数0。精确阵位、攀崖效能、兵力与战损仍未标定，详见 [腊子口1.1.0复核](docs/腊子口局部窗口1.1.0事件绑定与验收-2026-11-20.md)。

## 2026-11-20 乌江局部窗口事件绑定

新增不可覆盖的 `LM02-wujiang/1.1.0`，将江界河浮桥架成和后续整建制通行两个局部窗口绑定到固定操作。随后新增 `1.1.1`，将江防指挥部标为 `reference`，三个下属单位作为实际计算叶子，消除3个父子重叠候选。操作保留桥头夺取、河线容量、排队和北岸集结边界，前置的猴场会议、回龙场试渡与1月2日试渡不被重置为1月3日部署。`verify_wujiang_tactical_detail.py` 3项和历史链接11项通过。周期探针（2026-11-21 00:39）显示父子作用域未解决数0，详见 [乌江1.1.1作用域修复](docs/乌江1.1.1父子编制作用域修复与验收-2026-11-21.md)。

## 2026-11-20 抗美援朝第一次战役局部窗口事件绑定

新增不可覆盖的 `KW01-first/1.1.0`，为两水洞前期接触和云山11月1日晚地面主攻增加来源操作。两水洞保留后续救援与第353团参战时序，云山保留航空、2日救援和后续突围在窗口外。新增 `verify_korean_first_tactical_detail.py` 3项，历史链接11项通过。周期探针（2026-11-20 22:12）显示事件键121个，父子作用域未解决数0，详见 [第一次战役1.1.0复核](docs/抗美援朝第一次战役1.1.0事件绑定与验收-2026-11-20.md)。

## 2026-11-20 抗美援朝第二次战役局部窗口事件绑定

新增不可覆盖的 `KW02-second/1.1.0`，为三所里道路阻击和长津湖东岸新兴里夜间主攻增加来源操作。版本保留西线退路迟滞与东线分隔作战差异，后续救援、航空、冻伤和兴南撤离继续处于窗口外。新增 `verify_korean_second_tactical_detail.py` 3项，历史链接11项通过。周期探针（2026-11-20 23:05）显示事件键123个，父子作用域未解决数0，详见 [第二次战役1.1.0复核](docs/抗美援朝第二次战役1.1.0事件绑定与验收-2026-11-20.md)。

## 2026-11-20 抗美援朝第三次战役局部窗口事件绑定

新增不可覆盖的 `KW03-third/1.1.0`，为第40军第118、119师除夕17时突破韩军第6师方向阵地增加来源操作。汉城占领、英军局部战斗和三七线停止追击继续处于窗口外。新增 `verify_korean_third_tactical_detail.py` 3项，历史链接11项通过。周期探针（2026-11-20 23:53）显示事件键124个，父子作用域未解决数0，详见 [第三次战役1.1.0复核](docs/抗美援朝第三次战役1.1.0事件绑定与验收-2026-11-20.md)。

## 2026-11-20 父子编制作用域处置口径修复

历史过程审计现在为每个父子同操作候选输出 `reference_declared` 或 `requires_scope_or_exclusion`。周期探针分别统计候选总数和未解决数，只有未解决候选会进入发布阻断理由。当前27组候选均已声明 `reference`，未解决数为0。专项 `verify_history_process_audit.py` 与 `verify_release_readiness.py` 通过，第三次战役增量后的完整门禁为 **253/253 checks passed**。最新证据见 `.cache/qa/periodic-frontend/latest.json` 和 `.cache/qa/full-gate-korean-third-110-20261120.log`。

回放回执的 `reader_source_sha256` 覆盖本地后端及核心库 Python 源码、回放与冷恢复测试脚本和三份运行时复核登记。合并时加 `--require-current-reader` 会拒绝来源未登记或与当前源码不一致的已采用批次。默认保留旧回执的数据覆盖核对，并在 `reader_source_check` 分列所用批次的状态。该字段不覆盖前端、Python 依赖或安装包身份。长平 18 帧实跑回执在 `.cache/qa/source-fingerprint-4FlEEd/results.json`。

### 固定史料浏览器冷启动恢复

在 Linux 项目根目录运行 `python -m tools.qa.history_reader_restart`。需要项目后端及前端构建依赖、Node 可加载的 Playwright 和 Chromium。可用 `PLAYWRIGHT_MODULE` 指定已安装的 Playwright 模块，以 `CHROMIUM_PATH` 指定浏览器。默认核对第二次长沙与长征会师；可重复传入 `--profile` 指定其他档案，例如 `--profile AJ07-wanjialing --profile AJ06-wuhan`。脚本从封存目录读取所选档案的最新登记版本、预期帧数及各条正文，创建隔离后端与前端构建，通过界面逐条读到中途。关闭浏览器与后端后，用新浏览器从已保存战局恢复，逐条核对到末帧并检查下一步按钮已禁用。日志、测试存档和末帧截图保存在脚本输出的临时目录。此项验证覆盖源码浏览器版固定史料阅读。

### 万家岭长档案保存耗时抽样

使用 2.3.26 的第 16、67 条只读检查点，校验原始 JSON 的 SHA-256 后，在同一文件系统的临时文件上分别测三次。表中为本机各步骤耗时中位数（毫秒），同步写盘包含 flush 与 fsync。结构校验另行单次测得 103 和 110 毫秒。此测量未计入 HTTP、页面渲染、并发排队或临时文件替换。

| 史料条目 | 原始 JSON 大小 | JSON 序列化 | 摘要 | JSON 类型遍历 | zlib 压缩 | Base64 | 外层 JSON | 同步写盘 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 16 / 67 | 17.79 MB | 152 | 35 | 77 | 100 | 4 | 24 | 6 |
| 67 / 67 | 71.37 MB | 615 | 142 | 304 | 398 | 20 | 99 | 15 |

两份样本中轨迹的原始 JSON 分别占 16.29 MB、69.84 MB。后半段保存成本随累计轨迹增长，优先测量重复内容的序列化。样本来自隔离运行目录 `.cache/qa/reader-restart-ri6p7egv` 与 `.cache/qa/reader-restart-l30mxek8`。该抽样不足以解释先前第 16 条的一次 30 秒页面等待超时。

### 2026-12-07 全目录浏览器固定史料阅读与重启恢复

在 Linux 源码浏览器版中，45 个场景各选最新封存版本，共 793 条正文。本轮运行 43 场，淞沪与全面反攻及受降两场复用上一轮回执。三批前端构建逐文件相同。每场从选档进入，浏览至中点，关闭浏览器和后端，再从新进程的已保存对局恢复，按顺序比对至末条，并核对结束提示和禁用的继续按钮。覆盖清单逐项复核了封存版本、正文、覆盖提示数据、中点存档和末条截图，见 `.cache/qa/catalog-browser-s09kEZ/coverage.json`。此项验证使用隔离存档和固定资料阅读入口；安装产物、史实考证和交互推演各有独立验收范围。
