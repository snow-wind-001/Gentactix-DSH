# 软件缺陷跟踪工作列表

2026-12-17 收录用户二次审核。共 8 个离线项、2 个 Critical、22 个 High、12 个 Medium、10 个 Low、17 个追加回归项和 1 个独立运行专项。状态仅适用于该行说明的范围。✅ 表示已有人工核对的实测回执，🟡 表示部分验证或变更后待复测，🔴 表示仍有明确残留，⚪ 表示证据不足。下表记录最近一次人工审核的依据及范围。自动审核检查证据指纹，输出当前状态。任何专项结论均不能签署整体验收。

| 编号 | 状态 | 核查内容和剩余工作 | 监测文件 |
| --- | --- | --- | --- |
| O1 | ✅ | Linux 构建依赖导入 10 项及预检。安装包未验收 | tools/build_linux.py tools/appimage_integrity.py verify_build_dependencies.py |
| O2 | ✅ | 20 项生成目录与当前源数据一致，仅验证产物同步 | gentactix/missions.json tools/render_missions.py verify_missions.py data/anti_japanese_war/scenarios.json gentactix/anti_japanese_war_anchors.json |
| O3 | 🟡 | 直罗镇原失败用例与万家岭公开统计用例通过，完整脚本未运行 | gentactix/combat_effects.py verify_combat_effects.py data/long_march/scenarios.json data/long_march/sources.json data/anti_japanese_war/scenarios.json data/anti_japanese_war/sources.json |
| O4 | ✅ | verify_command_recovery 全部 14 项通过。临时存档及模拟模型覆盖导入、冲突、进度、取消和写失败回滚 | verify_command_recovery.py backend/session_store.py verify_command_backend.py verify_mission_backend.py backend/main.py backend/command_routes.py gentactix/state.py gentactix/commands.py |
| O5 | ✅ | 三项前端恢复契约检查 | frontend/src/App.vue frontend/src/components/MapView.vue verify_frontend_restore_contract.py |
| O6 | ✅ | 万家岭两个窗口均需人工复核，专项测试已核 | verify_campaign_readiness_audit.py tools/qa/campaign_readiness_audit.py |
| O7 | ✅ | 发布边界脚本 455.97 秒，仅限内部教学 | verify_release_readiness.py tools/qa/frontend_periodic_probe.py tools/qa/campaign_readiness_audit.py tools/freeze_replay_sources.py |
| O8 | ✅ | 根目录异常文件已隔离，检查是否再现 | - |
| C1 | ✅ | 经度错误专项复测通过。四处沿海样本均在原点附近，二次校验结果稳定。仅限坐标函数 | gentactix/geo.py verify_audit_core_fixes.py gentactix/config.py tools/qa/test_coordinate_inputs.py verify_features.py |
| C2 | 🟡 | 拆合后跨阶段静默重置的保护性拒绝已复测。复杂状态完整继承仍待验 | gentactix/phase_continuity.py verify_audit_core_fixes.py gentactix/formation_runtime.py gentactix/formation_conversion.py |
| H1 | ✅ | 单侧 60 条记录的长摘要及非有限数输入专项通过，仅覆盖原崩溃 | gentactix/adjudicator.py verify_audit_core_fixes.py |
| H2 | 🟡 | 数值类型校验冲突 | gentactix/movement_feedback.py gentactix/combined_arms.py |
| H3 | 🟡 | 渡运状态机 | gentactix/ferries.py |
| H4 | ⚪ | 火力规则，未验收 | gentactix/fire_control.py |
| H5 | 🟡 | 定时资源账本，完整守恒未验证 | gentactix/supply_schedule.py gentactix/resource_accounts.py |
| H6 | 🟡 | 运行时分组缺字段 | gentactix/formation_parts.py |
| H7 | 🟡 | 布尔值、非有限值、超大整数、越界、非法步长已测。尚缺真实模型异常输入重试全流程 | gentactix/geo.py gentactix/config.py tools/qa/test_coordinate_inputs.py verify_audit_core_fixes.py |
| H8 | 🟡 | 缺失、空值与零值区分已复测，其他来源记录待核 | gentactix/commands.py gentactix/state.py verify_audit_core_fixes.py |
| H9 | ✅ | 公开史料的阶段日期校验。480 份档案中 11 条跨年范围逐日及相邻日期验证通过，含同月简写、混合精度和旧档兼容专项。未验证实际推演 | gentactix/historical_operations.py gentactix/history_replay.py tools/qa/test_phase_calendar.py data/historical_initial verify_archive_document_date_roles.py verify_history_window_boundary_audit.py |
| H10 | 🟡 | 组织层级自引用 | gentactix/force_organization.py |
| H11 | ✅ | 稀疏更新时不补回过期地标或冲突的旧别名。五种拼法双向组合、零值及名单回填通过 | gentactix/integrity.py gentactix/state.py tools/qa/test_state_aliases.py verify_integrity.py verify_audit_core_fixes.py |
| H12 | 🟡 | 固定档案分析及标注写保护、讲解标注保存和锁冲突已测。其他操作的写冲突回滚待核 | backend/main.py backend/plotting_routes.py backend/analysis_routes.py backend/session_store.py gentactix/military_symbols.py tools/qa/test_documentary_notes.py |
| H13 | 🟡 | 资源消耗核算 | backend/campaign_model.py |
| H14 | 🟡 | 分支回执及状态污染 | backend/session_branch.py backend/phase_routes.py |
| H15 | 🟡 | 通知与双后端档案测试通过，尚缺全路径并发证据 | backend/main.py backend/harness_engine.py gentactix/notice_buffer.py backend/command_routes.py backend/phase_routes.py |
| H16 | 🟡 | 重试回执隔离，完整链路待证 | backend/turn_preview.py backend/harness_engine.py |
| H17 | 🟡 | Linux 下原生 DSH 调用 AFSIM，180 秒上限、进程暂停 122.204 秒后完成。此前三个入口通过计时子进程测试。打包环境长任务待验 | backend/afsim_world.py tools/afsim/mission_proxy.py tools/desktop_backend.py tools/afsim/launch.py tools/qa/process_limits.py tools/qa/test_job_logging.py verify_afsim_timeout.py verify_afsim_execution_errors.py tools/qa/campus_shuttle.py |
| H18 | 🟡 | 插件契约，原生运行未验收 | plugins/dsh-afsim/scenario-schema.mjs |
| H19 | 🟡 | 额外事件日志默认关闭并已实测。原有记录保留。临时会话清理见 N8，诊断与日志见 N15。长期资源占用与其余代码生成问题未验收 | tools/qa/empty_clock_logs.py backend/afsim_world.py plugins/dsh-gentactix/index.mjs plugins/dsh-gentactix/tool-visibility.mjs tools/qa/plugin_cleanup.mjs |
| H20 | ✅ | Docker 双标签已在最终前端三引擎复测，使用已有 Core 镜像 | frontend/src/App.vue docker/container-config.js docker/qa/browser_resume_storage.mjs |
| H21 | 🟡 | 地图方向已核源码，缺视觉证据 | frontend/src/components/MapView.vue |
| H22 | 🟡 | 三个 Streamlit 版本控件通过，回放流程未验收 | app.py gentactix/prompts.py verify_streamlit_width.py |
| M1 | 🟡 | 几何精度 | gentactix/adjudicator.py |
| M2 | 🟡 | 数量守恒 | gentactix/strength_clock.py |
| M3 | 🔴 | 工程进度重复计量 | gentactix/crossings.py |
| M4 | 🟡 | 分段累计误差 | gentactix/sustainment_intervals.py |
| M5 | 🟡 | 多节点配置一致性 | gentactix/combined_arms.py |
| M6 | 🔴 | 资源和运输规则残留 | gentactix/resource_accounts.py gentactix/crossings.py |
| M7 | 🟡 | 非有限数值和统计口径 | gentactix/adjudicator.py |
| M8 | 🟡 | 空数据、阶段继承、组织状态 | gentactix/missions.py gentactix/phase_continuity.py gentactix/force_organization.py |
| M9 | ⚪ | 双引擎实际对照未验收 | backend/afsim_combined.py backend/afsim_campaign.py backend/afsim_ferries.py backend/afsim_supply_schedule.py |
| M10 | 🟡 | 临时会话清理及原生停止、异常退出后子进程消失已测。规划中断和长时间资源占用待核 | backend/harness_engine.py backend/runtime_bridge.py backend/unit_planning.py verify_harness_engine.py tools/qa/campus_shuttle.py tools/qa/campus_readback.py |
| M11 | 🟡 | 并发开档、失败记录已复测，导入编号与存档目录异常见 N13、N14。其他配置和原子写入待核 | backend/main.py backend/extensions.py backend/llm_settings.py backend/scenario_builder.py |
| M12 | 🟡 | 创建断连、Docker 配置和六面板异步竞态已专项核实。出处文本与链接见 N12。固定史料与讲解导入冲突见 N13。其他格式导入和旧版提交原子性待核 | frontend/src/App.vue frontend/src/api.ts docker-compose.yml backend/llm_settings.py frontend/src/components/CausalPanel.vue frontend/src/components/MilitaryPlottingPanel.vue frontend/src/components/PhaseContinuation.vue frontend/src/components/MissionPanel.vue frontend/src/components/ScenarioComposer.vue frontend/src/components/HistoricalScenarioComposer.vue frontend/src/panelActivity.ts tools/qa/panel_isolation_browser.js frontend/src/historicalSourceLinks.ts frontend/src/components/HistoricalSourceLink.vue gentactix/viz.py gentactix/battlefield_viz.py frontend/electron/main.cjs app.py frontend/src/components/ImportSession.vue |
| L01 | ✅ | 0.07 小时等于 252 秒 | gentactix/sim_clock.py |
| L02 | ✅ | 中午 11 时、夜间 10 时解析正确 | gentactix/sim_clock.py |
| L03 | 🔴 | 定时任务 96 次边界 | gentactix/supply_schedule.py |
| L04 | ⚪ | 引擎其他边界与统计，未独立验收 | gentactix/fire_effect_bounds.py gentactix/fire_process.py gentactix/terrain_process.py backend/afsim_combined.py backend/afsim_comparison.py |
| L05 | 🟡 | 空坐标回退及兵力值别名已修复并实测。部分合并重名仍待核 | gentactix/state.py gentactix/integrity.py gentactix/formation_conversion.py tools/qa/test_state_aliases.py |
| L06 | ✅ | 分页截断文书关联数字及统计时段，6 项通过 | gentactix/history_replay.py verify_history_commentary.py |
| L07 | ✅ | 本机 JSON 双向收发按 UTF-8 字节校验，控制请求 400 万、回调 200 万。已测上限、超 1 字节、中文分块与非法编码 | backend/runtime_bridge.py plugins/dsh-gentactix/index.mjs plugins/dsh-gentactix/bridge-json.mjs tools/qa/bridge_payloads.mjs tools/qa/test_bridge_payloads.py |
| L08 | ✅ | Electron 主进程与预加载脚本端口判定统一。9 组有效输入、12 组无效输入及 Linux 源码桌面两次重连通过 | frontend/electron/preload.cjs frontend/electron/main.cjs tools/qa/desktop_link_boundary.mjs tools/qa/desktop_documentary_backend_reconnect.mjs |
| L09 | 🔴 | 从 IPv4 页面跨端口直连 [::1] 在三种浏览器仍被拦截。同源恢复与重启续读见 N16。代理环境下 Firefox 同源也曾失败，尚未复验 | frontend/index.html frontend/public/startup-reload.js tools/qa/source_link_browser.py tools/qa/source_link_browser.js |
| L10 | 🟡 | 7 条草稿接口在资料读取期按同一编号查询和取消，原请求以 409 结束。其余会话和原生运行时的取消与超时待验 | backend/main.py backend/scenario_builder.py backend/harness_engine.py frontend/src/components/LaunchScreen.vue frontend/src/components/ScenarioComposer.vue frontend/src/components/HistoricalScenarioComposer.vue frontend/src/api.ts tools/qa/test_draft_lifecycle.py tools/qa/draft_cancel_browser.py tools/qa/draft_cancel_browser.js |
| N1 | ✅ | 并发创建讲解档案，内存与磁盘共四种情况 | backend/main.py verify_history_commentary.py |
| N2 | ✅ | 并发读取、失败请求和迟到回调的告警隔离 | backend/main.py backend/harness_engine.py gentactix/notice_buffer.py gentactix/geo.py verify_archive_storage_reconnect.py |
| N3 | ✅ | 保存失败即时警告，写锁冲突保留初始失败原因 | backend/main.py backend/extensions.py verify_archive_storage_reconnect.py verify_operation_progress.py |
| N4 | ✅ | 讲解翻页丢回执、未送达及旧窗口恢复 | frontend/src/App.vue frontend/src/api.ts backend/main.py tools/qa/document_commentary_receipt_browser.js |
| N5 | ✅ | 双后端共享讲解档案并发 6 项 | backend/main.py backend/session_store.py verify_documentary_concurrency.py |
| N6 | ✅ | 普通创建和初始化断连、错档、超时，三个浏览器模拟传输 | frontend/src/App.vue frontend/src/api.ts tools/qa/session_disconnect_browser.js |
| N7 | ✅ | Linux 源码桌面强退讲解后端再重连，两种场景 | frontend/src/App.vue backend/main.py tools/qa/desktop_documentary_backend_reconnect.mjs |
| N8 | ✅ | 插件临时会话释放异常导致重复响应及 Node 退出，初始化失败遗留句柄。本地 HTTP 和模拟注册表 9 组通过，含 50 次连续释放 | plugins/dsh-gentactix/index.mjs plugins/dsh-gentactix/tool-visibility.mjs plugins/dsh-gentactix/bridge-json.mjs tools/qa/plugin_cleanup.mjs |
| N9 | ✅ | 监测器误受理无结果和格式异常的回执，统一回执移除告警曾丢失。28 项隔离测试通过 | tools/qa/defect_monitor.py tools/qa/test_defect_monitor.py |
| N10 | ✅ | 六面板曾串档提交、遗留旧内容、锁死按钮或丢失手稿。三种浏览器各 23 个隔离场景通过，使用受控接口回复 | frontend/src/components/CausalPanel.vue frontend/src/components/MilitaryPlottingPanel.vue frontend/src/components/PhaseContinuation.vue frontend/src/components/MissionPanel.vue frontend/src/components/ScenarioComposer.vue frontend/src/components/HistoricalScenarioComposer.vue frontend/src/panelActivity.ts tools/qa/panel_isolation_browser.js |
| N11 | ✅ | 讲解档案同编号重导后拒绝旧标注、跨进程读取更新、写锁与落盘失败保护。5 组后端专项及三浏览器双标签页通过 | backend/main.py backend/plotting_routes.py backend/session_store.py gentactix/military_symbols.py frontend/src/api.ts frontend/src/components/MilitaryPlottingPanel.vue frontend/src/panelActivity.ts tools/qa/test_documentary_notes.py tools/qa/documentary_notes_browser.py tools/qa/documentary_notes_browser.js tools/qa/document_commentary_receipt.py verify_documentary_concurrency.py |
| N12 | ✅ | 出处误生成链接、旧版弹窗丢字或报错。三种浏览器各 14 组引用和 2 组弹窗通过。桌面外链反馈用系统接口替身验证 | frontend/src/historicalSourceLinks.ts frontend/src/components/HistoricalSourceLink.vue frontend/electron/main.cjs gentactix/viz.py gentactix/battlefield_viz.py tools/qa/desktop_link_boundary.mjs tools/qa/legacy_text_browser.py tools/qa/legacy_text_browser.js tools/qa/source_link_browser.py tools/qa/source_link_browser.js |
| N13 | ✅ | 两进程共用存档库时，删除后误报编号占用、冲突后不能重试、数字编号报 500。两种阅读模式在三种浏览器均完成重新校验、防覆盖及恢复第 2 条 | backend/main.py backend/session_store.py frontend/src/components/ImportSession.vue frontend/src/api.ts tools/qa/test_archive_import_peer.py tools/qa/archive_peer_browser.py tools/qa/archive_peer_browser.js verify_documentary_concurrency.py |
| N14 | ✅ | 原存档目录在预览后断开，曾另建空库报导入成功。临时目录移走时拒绝保存，接回后原请求可重试。断开时退出与重启后阅读位置已验证 | backend/main.py backend/session_store.py tools/qa/test_archive_import_peer.py verify_archive_storage_reconnect.py |
| N15 | ✅ | 默认额外日志、失败日志整文件读取、预先取消残留与命令行忽略超时配置。Linux 空计时场景 3 组、计时替身短测 11 组和 122 秒长测 3 组、30 项专项通过 | backend/afsim_world.py tools/afsim/mission_proxy.py tools/desktop_backend.py tools/afsim/launch.py tools/qa/empty_clock_logs.py tools/qa/process_limits.py tools/qa/test_job_logging.py verify_afsim_timeout.py verify_afsim_execution_errors.py verify_afsim_components.py verify_audit_backend_fixes.py |
| N16 | ✅ | 源码版曾提示改用同源工作台但入口返回 404。新增入口后，无代理 Chrome、Firefox、Linux WebKit 均从拦截页打开指定后端，第 3 条重启后恢复且无重复写入，按 Enter 继续至第 4 条 | backend/main.py frontend/index.html frontend/public/startup-reload.js frontend/src/api.ts frontend/src/App.vue tools/qa/test_web_workbench.py tools/qa/ipv6_workbench_browser.py tools/qa/ipv6_workbench_browser.js |
| N17 | ✅ | 已确认取消仍覆盖旧草稿、重复点击重复请求、迟到的准备成功回执仍触发启动。临时文件提交边界与三浏览器启动页验证通过，未调用模型或实际推演 | backend/scenario_builder.py backend/harness_engine.py frontend/src/components/LaunchScreen.vue frontend/src/components/ScenarioComposer.vue frontend/src/components/HistoricalScenarioComposer.vue frontend/src/api.ts tools/qa/test_draft_lifecycle.py tools/qa/draft_cancel_browser.py tools/qa/draft_cancel_browser.js |
| R03 | 🟡 | 民用接驳车三站路线经原生 DSH 和 AFSIM 实测。完成、进程暂停继续、停止、异常退出、重查和新任务已测。应用界面和断点续跑未验收 | tools/qa/campus_shuttle.py tools/qa/campus_readback.py tools/qa/test_campus_shuttle.py backend/afsim_world.py backend/harness_engine.py backend/runtime_bridge.py plugins/dsh-afsim/protocol.mjs tools/afsim/launch.py tools/afsim/mission_proxy.py |
