# 软件缺陷增量审核 · 2026-12-17 12:30:01 北京时间

[上一轮](20261217-120000-063241.md)

本轮检查 1593 个源码及测试路径、29861 份候选回执、72 个登记项。根目录有 324 个验证脚本，含总入口。统一回执列有 280 项，缺当前子脚本 46 项，重复名 0 个，跳过 1 个用例，当前同名脚本失败 0 项。未确认统一回执与当前源码完全一致。
仅比对工作树、登记的专项证据和新增失败信号。本轮未自动运行产品、模型或全套测试。完整推演及商业整体验收仍待独立证明。

## 已修复并验证的问题

C1、H1、H9、H11、L01、L02、L06、L07、N8、N9、O1、O2、O6、O7、O8

## 已修改但尚未验证的问题

C2、H2、H3、H5、H6、H7、H8、H10、H12、H13、H14、H15、H16、H17、H18、H19、H20、H21、H22、L05、L08、L10、M1、M2、M4、M5、M7、M8、M10、M11、M12、N1、N2、N3、N4、N5、N6、N7、N10、N11、N12、N13、N14、N15、N16、N17、O3、O4、O5、R03
包含已有局部证据、整体仍待复测的项目。

## 仍未解决的问题

已知残留 L03、L09、M3、M6

证据不足 H4、L04、M9

## 新增缺陷及回归问题

新增登记 无

新增失败线索 无

优先提示 C2 严重项尚未取得完整验收证据

## 与上次审核相比的变化

状态变化 H20 ✅ → 🟡、L08 ✅ → 🟡、N12 ✅ → 🟡、O5 ✅ → 🟡

涉及条目 H20、L08、L10、M12、N4、N6、N7、N11、N12、N13、N16、N17、O5

项目所在卷可用 54.19 GiB（2.91%），变化 -5166.96 MiB。 可用空间低于 5%，请留意存档与测试输出增长。 默认运行目录共 5223 个作业（+0），直接文件 3013.70 MiB（+0.00 MiB）。其中额外事件日志 5195 份（+0），共 57.46 MiB（+0.00 MiB）。

人工复核记录变更 无

本轮识别到的已核失败复现记录 无

源码或测试变动 frontend/electron/main.cjs、frontend/electron/preload.cjs、frontend/src/App.vue、frontend/src/api.ts、frontend/src/components/DesktopTitleBar.vue、frontend/src/styles.css

回执增删改 无

## 下一轮修复优先级

1. 优先核对 C2 严重项尚未取得完整验收证据。
2. 复核已知残留和数据一致性，涉及 L03、L09、M3、M6。
3. 补齐待验项目的运行回执，核对统一回归与当前版本。保留多路径点与完整流程的独立验收门槛。

## 逐项审核依据

下表的核查说明来自登记时点。以当前状态及证据变化栏为准。

| 编号 | 当前 | 记录范围 | 证据变化及原始记录 |
| --- | --- | --- | --- |
| O1 | ✅ | Linux 构建依赖导入 10 项及预检。安装包未验收 |  [回执1](../../.cache/qa/commercial-2026-12-17/followup-audit/build-verified.log) [回执2](../../.cache/qa/commercial-2026-12-17/followup-audit/package-preflight-clean.log) [回执3](../../.cache/qa/commercial-2026-12-17/followup-audit/package-preflight-module.log) |
| O2 | ✅ | 20 项生成目录与当前源数据一致，仅验证产物同步 |  [回执1](../../.cache/qa/monitor-20261217-evidence/catalog.log) [回执2](../../.cache/qa/monitor-20261217-evidence/selected-final.log) |
| O3 | 🟡 | 直罗镇原失败用例与万家岭公开统计用例通过，完整脚本未运行 |  [回执1](../../.cache/qa/monitor-20261217-dates/references.log) |
| O4 | 🟡 | verify_command_recovery 全部 14 项通过。临时存档及模拟模型覆盖导入、冲突、进度、取消和写失败回滚 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-ipv6/command-preview.log) [回执2](../../.cache/qa/monitor-20261217-evidence/recovery-final.log) |
| O5 | 🟡 | 三项前端恢复契约检查 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/commercial-2026-12-17/session-followup/frontend-contract.log) |
| O6 | ✅ | 万家岭两个窗口均需人工复核，专项测试已核 |  [回执1](../../.cache/qa/commercial-2026-12-17/followup-audit/archival-binding-review.log) [回执2](../../.cache/qa/audit-20261217-offline/logs/verify_campaign_readiness_audit.log) |
| O7 | ✅ | 发布边界脚本 455.97 秒，仅限内部教学 |  [回执1](../../.cache/qa/commercial-2026-12-17/session-followup/release-readiness.log) [回执2](../../.cache/qa/audit-20261217-offline/o7-solo/logs/verify_release_readiness.log) [回执3](../../.cache/qa/audit-20261217-offline/results-o7-solo.json) |
| O8 | ✅ | 根目录异常文件已隔离，检查是否再现 |  [回执1](../../.cache/qa/commercial-2026-12-17/followup-audit/workspace-cleanup.json) [回执2](../../.cache/qa/commercial-2026-12-17/followup-audit/recovered-appimage-file-list.txt) |
| C1 | ✅ | 经度错误专项复测通过。四处沿海样本均在原点附近，二次校验结果稳定。仅限坐标函数 |  [回执1](../../.cache/qa/monitor-20261217-evidence/selected-final.log) [回执2](../../.cache/qa/monitor-20261217-evidence/state-final.log) |
| C2 | 🟡 | 拆合后跨阶段静默重置的保护性拒绝已复测。复杂状态完整继承仍待验 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-evidence/selected-final.log) |
| H1 | ✅ | 单侧 60 条记录的长摘要及非有限数输入专项通过，仅覆盖原崩溃 |  [回执1](../../.cache/qa/monitor-20261217-evidence/selected-final.log) |
| H2 | 🟡 | 数值类型校验冲突 |   |
| H3 | 🟡 | 渡运状态机 |   |
| H4 | ⚪ | 火力规则，未验收 |   |
| H5 | 🟡 | 定时资源账本，完整守恒未验证 |   |
| H6 | 🟡 | 运行时分组缺字段 |   |
| H7 | 🟡 | 布尔值、非有限值、超大整数、越界、非法步长已测。尚缺真实模型异常输入重试全流程 |  [回执1](../../.cache/qa/monitor-20261217-evidence/selected-final.log) [回执2](../../.cache/qa/monitor-20261217-evidence/state-final.log) [复现](../../.cache/qa/monitor-20261217-evidence/geo-before.log) |
| H8 | 🟡 | 缺失、空值与零值区分已复测，其他来源记录待核 |  [回执1](../../.cache/qa/monitor-20261217-evidence/selected-final.log) |
| H9 | ✅ | 公开史料的阶段日期校验。480 份档案中 11 条跨年范围逐日及相邻日期验证通过，含同月简写、混合精度和旧档兼容专项。未验证实际推演 |  [回执1](../../.cache/qa/monitor-20261217-dates/calendar-final.log) [回执2](../../.cache/qa/monitor-20261217-dates/public-date-final.log) [复现](../../.cache/qa/monitor-20261217-dates/calendar-before.log) [复现](../../.cache/qa/monitor-20261217-dates/calendar-baseline.log) |
| H10 | 🟡 | 组织层级自引用 |   |
| H11 | ✅ | 稀疏更新时不补回过期地标或冲突的旧别名。五种拼法双向组合、零值及名单回填通过 |  [回执1](../../.cache/qa/monitor-20261217-evidence/selected-final.log) [回执2](../../.cache/qa/monitor-20261217-evidence/integrity.log) [回执3](../../.cache/qa/monitor-20261217-evidence/degradation.log) [回执4](../../.cache/qa/monitor-20261217-evidence/aliases-after.log) [复现](../../.cache/qa/monitor-20261217-evidence/aliases-before.log) |
| H12 | 🟡 | 固定档案分析及标注写保护、讲解标注保存和锁冲突已测。其他操作的写冲突回滚待核 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-ipv6/notes/chrome/result.json) [回执2](../../.cache/qa/monitor-20261217-ipv6/notes/firefox/result.json) [回执3](../../.cache/qa/monitor-20261217-ipv6/notes/webkit/result.json) [回执4](../../.cache/qa/monitor-20261217-ipv6/notes-full.log) [回执5](../../.cache/qa/monitor-20261217-ipv6/launch-and-storage-final.log) [回执6](../../.cache/qa/monitor-20261217-ipv6/notices-after.log) |
| H13 | 🟡 | 资源消耗核算 |   |
| H14 | 🟡 | 分支回执及状态污染 |   |
| H15 | 🟡 | 通知与双后端档案测试通过，尚缺全路径并发证据 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-ipv6/lifecycle-after.log) [回执2](../../.cache/qa/monitor-20261217-ipv6/notices-after.log) [回执3](../../.cache/qa/monitor-20261217-ipv6/concurrency-final.log) |
| H16 | 🟡 | 重试回执隔离，完整链路待证 |   |
| H17 | 🟡 | Linux 下原生 DSH 调用 AFSIM，180 秒上限、进程暂停 122.204 秒后完成。此前三个入口通过计时子进程测试。打包环境长任务待验 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-storage/diagnostics-final.log) [回执2](../../.cache/qa/monitor-20261217-storage/proxy-after/result.json) [回执3](../../.cache/qa/monitor-20261217-storage/proxy-long/result.json) [回执4](../../.cache/qa/monitor-20261217-shuttle/long/result.json) |
| H18 | 🟡 | 插件契约，原生运行未验收 |   |
| H19 | 🟡 | 额外事件日志默认关闭并已实测。原有记录保留。临时会话清理见 N8，诊断与日志见 N15。长期资源占用与其余代码生成问题未验收 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-storage/plugin.log) [回执2](../../.cache/qa/monitor-20261217-storage/clock-final/result.json) [回执3](../../.cache/qa/monitor-20261217-storage/diagnostics-final.log) |
| H20 | 🟡 | Docker 双标签已在最终前端三引擎复测，使用已有 Core 镜像 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/commercial-2026-12-17/session-followup/docker-final/result.json) |
| H21 | 🟡 | 地图方向已核源码，缺视觉证据 |   |
| H22 | 🟡 | 三个 Streamlit 版本控件通过，回放流程未验收 |  [回执1](../../.cache/qa/commercial-2026-12-17/followup-audit/streamlit140-verified.log) [回执2](../../.cache/qa/commercial-2026-12-17/followup-audit/streamlit148-verified.log) [回执3](../../.cache/qa/commercial-2026-12-17/followup-audit/streamlit149-verified.log) |
| M1 | 🟡 | 几何精度 |   |
| M2 | 🟡 | 数量守恒 |   |
| M3 | 🔴 | 工程进度重复计量 |   |
| M4 | 🟡 | 分段累计误差 |   |
| M5 | 🟡 | 多节点配置一致性 |   |
| M6 | 🔴 | 资源和运输规则残留 |   |
| M7 | 🟡 | 非有限数值和统计口径 |   |
| M8 | 🟡 | 空数据、阶段继承、组织状态 |   |
| M9 | ⚪ | 双引擎实际对照未验收 |   |
| M10 | 🟡 | 临时会话清理及原生停止、异常退出后子进程消失已测。规划中断和长时间资源占用待核 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-0800/lifecycle-after.log) [回执2](../../.cache/qa/monitor-20261217-shuttle/lifecycle/result.json) [回执3](../../.cache/qa/monitor-20261217-shuttle/readback/result.json) [复现](../../.cache/qa/commercial-2026-12-17/session-followup/lifecycle-before.log) |
| M11 | 🟡 | 并发开档、失败记录已复测，导入编号与存档目录异常见 N13、N14。其他配置和原子写入待核 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-cancel/launch-and-storage-final.log) [回执2](../../.cache/qa/monitor-20261217-cancel/progress-after.log) [回执3](../../.cache/qa/monitor-20261217-cancel/peer-final.log) [回执4](../../.cache/qa/monitor-20261217-cancel/lifecycle-final.log) |
| M12 | 🟡 | 创建断连、Docker 配置和六面板异步竞态已专项核实。出处文本与链接见 N12。固定史料与讲解导入冲突见 N13。其他格式导入和旧版提交原子性待核 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/commercial-2026-12-17/session-followup/docker-default-after.log) [回执2](../../.cache/qa/commercial-2026-12-17/session-followup/settings-after.log) [回执3](../../.cache/qa/monitor-20261217-links/legacy-after/chrome/result.json) [回执4](../../.cache/qa/monitor-20261217-links/legacy-after/firefox/result.json) [回执5](../../.cache/qa/monitor-20261217-links/legacy-after/webkit/result.json) [回执6](../../.cache/qa/monitor-20261217-ipv6/links/chrome/result.json) [回执7](../../.cache/qa/monitor-20261217-ipv6/links/firefox/result.json) [回执8](../../.cache/qa/monitor-20261217-ipv6/links/webkit/result.json) [回执9](../../.cache/qa/monitor-20261217-ipv6/create-chrome.json) [回执10](../../.cache/qa/monitor-20261217-ipv6/create-firefox.json) [回执11](../../.cache/qa/monitor-20261217-ipv6/create-webkit.json) [回执12](../../.cache/qa/monitor-20261217-ipv6/browser-v3/chrome/fixed/result.json) [回执13](../../.cache/qa/monitor-20261217-ipv6/browser-v3/chrome/commentary/result.json) [回执14](../../.cache/qa/monitor-20261217-ipv6/browser-v3/firefox/fixed/result.json) [回执15](../../.cache/qa/monitor-20261217-ipv6/browser-v3/firefox/commentary/result.json) [回执16](../../.cache/qa/monitor-20261217-ipv6/browser-v3/webkit/fixed/result.json) [回执17](../../.cache/qa/monitor-20261217-ipv6/browser-v3/webkit/commentary/result.json) [回执18](../../.cache/qa/monitor-20261217-cancel/panels/chrome/result.json) [回执19](../../.cache/qa/monitor-20261217-cancel/panels/firefox/result.json) [回执20](../../.cache/qa/monitor-20261217-cancel/panels/webkit/result.json) [回执21](../../.cache/qa/monitor-20261217-cancel/ui-final/chrome/result.json) [回执22](../../.cache/qa/monitor-20261217-cancel/ui-final/firefox/result.json) [回执23](../../.cache/qa/monitor-20261217-cancel/ui-final/webkit/result.json) [回执24](../../.cache/qa/monitor-20261217-cancel/types-final.log) [回执25](../../.cache/qa/monitor-20261217-cancel/build.log) [复现](../../.cache/qa/commercial-2026-12-17/session-followup/docker-default-before.log) |
| L01 | ✅ | 0.07 小时等于 252 秒 |  [回执1](../../.cache/qa/commercial-2026-12-17/session-followup/clock.log) |
| L02 | ✅ | 中午 11 时、夜间 10 时解析正确 |  [回执1](../../.cache/qa/commercial-2026-12-17/session-followup/clock.log) |
| L03 | 🔴 | 定时任务 96 次边界 |   |
| L04 | ⚪ | 引擎其他边界与统计，未独立验收 |   |
| L05 | 🟡 | 空坐标回退及兵力值别名已修复并实测。部分合并重名仍待核 |  [回执1](../../.cache/qa/monitor-20261217-evidence/selected-final.log) [回执2](../../.cache/qa/monitor-20261217-evidence/state-final.log) |
| L06 | ✅ | 分页截断文书关联数字及统计时段，6 项通过 |  [回执1](../../.cache/qa/commercial-2026-12-17/session-followup/document-after.log) [复现](../../.cache/qa/commercial-2026-12-17/session-followup/document-before.log) |
| L07 | ✅ | 本机 JSON 双向收发按 UTF-8 字节校验，控制请求 400 万、回调 200 万。已测上限、超 1 字节、中文分块与非法编码 |  [回执1](../../.cache/qa/monitor-20261217-0800/bridge-after.log) [复现](../../.cache/qa/monitor-20261217-0800/bridge-before.log) |
| L08 | 🟡 | Electron 主进程与预加载脚本端口判定统一。9 组有效输入、12 组无效输入及 Linux 源码桌面两次重连通过 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-links/desktop-after.log) [回执2](../../.cache/qa/monitor-20261217-links/host-contracts.log) [回执3](../../.cache/qa/monitor-20261217-links/desktop-reconnect-v2/result.json) [回执4](../../.cache/qa/monitor-20261217-links/desktop-identity-v2/result.json) [复现](../../.cache/qa/monitor-20261217-links/desktop-before.log) |
| L09 | 🔴 | 从 IPv4 页面跨端口直连 [::1] 在三种浏览器仍被拦截。同源恢复与重启续读见 N16。代理环境下 Firefox 同源也曾失败，尚未复验 |  [回执1](../../.cache/qa/monitor-20261217-ipv6/links/chrome/result.json) [回执2](../../.cache/qa/monitor-20261217-ipv6/links/firefox/result.json) [回执3](../../.cache/qa/monitor-20261217-ipv6/links/webkit/result.json) [复现](../../.cache/qa/monitor-20261217-links/warning-before/chrome/result.json) [复现](../../.cache/qa/monitor-20261217-links/warning-before/firefox/result.json) [复现](../../.cache/qa/monitor-20261217-links/warning-before/webkit/result.json) [复现](../../.cache/qa/monitor-20261217-links/real/firefox/result.json) |
| L10 | 🟡 | 7 条草稿接口在资料读取期按同一编号查询和取消，原请求以 409 结束。其余会话和原生运行时的取消与超时待验 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-cancel/lifecycle-final.log) [回执2](../../.cache/qa/monitor-20261217-cancel/repeat.log) [回执3](../../.cache/qa/monitor-20261217-cancel/ui-final/chrome/result.json) [回执4](../../.cache/qa/monitor-20261217-cancel/ui-final/firefox/result.json) [回执5](../../.cache/qa/monitor-20261217-cancel/ui-final/webkit/result.json) |
| N1 | 🟡 | 并发创建讲解档案，内存与磁盘共四种情况 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-ipv6/launch-and-storage-final.log) [复现](../../.cache/qa/commercial-2026-12-17/session-followup/launch-before.log) |
| N2 | 🟡 | 并发读取、失败请求和迟到回调的告警隔离 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-evidence/notices-final.log) [复现](../../.cache/qa/commercial-2026-12-17/session-followup/notices-before.log) |
| N3 | 🟡 | 保存失败即时警告，写锁冲突保留初始失败原因 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-ipv6/progress-after.log) [回执2](../../.cache/qa/monitor-20261217-ipv6/notices-after.log) [复现](../../.cache/qa/commercial-2026-12-17/session-followup/failure-checkpoint-before.log) |
| N4 | 🟡 | 讲解翻页丢回执、未送达及旧窗口恢复 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-ipv6/receipt-v3/result.json) |
| N5 | 🟡 | 双后端共享讲解档案并发 6 项 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-ipv6/concurrency-final.log) |
| N6 | 🟡 | 普通创建和初始化断连、错档、超时，三个浏览器模拟传输 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-ipv6/create-chrome.json) [回执2](../../.cache/qa/monitor-20261217-ipv6/create-firefox.json) [回执3](../../.cache/qa/monitor-20261217-ipv6/create-webkit.json) [复现](../../.cache/qa/commercial-2026-12-17/session-followup/create-before.json) |
| N7 | 🟡 | Linux 源码桌面强退讲解后端再重连，两种场景 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-ipv6/desktop-reconnect-v3/result.json) [回执2](../../.cache/qa/monitor-20261217-ipv6/desktop-identity-v3/result.json) |
| N8 | ✅ | 插件临时会话释放异常导致重复响应及 Node 退出，初始化失败遗留句柄。本地 HTTP 和模拟注册表 9 组通过，含 50 次连续释放 |  [回执1](../../.cache/qa/monitor-20261217-storage/plugin.log) [复现](../../.cache/qa/monitor-20261217-0800/plugin-before.log) [复现](../../.cache/qa/monitor-20261217-0800/plugin-retry-before.log) |
| N9 | ✅ | 监测器误受理无结果和格式异常的回执，统一回执移除告警曾丢失。28 项隔离测试通过 |  [回执1](../../.cache/qa/monitor-20261217-evidence/monitor.log) [复现](../../.cache/qa/monitor-20261217-0800/monitor-before.log) [复现](../../.cache/qa/monitor-20261217-links/monitor-before.log) [复现](../../.cache/qa/monitor-20261217-import/monitor-before.log) [复现](../../.cache/qa/monitor-20261217-import/typecheck-initial.log) [复现](../../.cache/qa/monitor-20261217-import/browser-before/chrome/fixed/browser.log) [复现](../../.cache/qa/monitor-20261217-dates/monitor-before.log) [复现](../../.cache/qa/monitor-20261217-evidence/monitor-before.log) |
| N10 | 🟡 | 六面板曾串档提交、遗留旧内容、锁死按钮或丢失手稿。三种浏览器各 23 个隔离场景通过，使用受控接口回复 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-cancel/panels/chrome/result.json) [回执2](../../.cache/qa/monitor-20261217-cancel/panels/firefox/result.json) [回执3](../../.cache/qa/monitor-20261217-cancel/panels/webkit/result.json) [回执4](../../.cache/qa/monitor-20261217-cancel/types-final.log) [回执5](../../.cache/qa/monitor-20261217-cancel/build.log) [复现](../../.cache/qa/monitor-20261217-panels/before/result.json) [复现](../../.cache/qa/monitor-20261217-panels/composer-before/result.json) [复现](../../.cache/qa/monitor-20261217-panels/refresh-before/result.json) [复现](../../.cache/qa/monitor-20261217-panels/select-before/result.json) |
| N11 | 🟡 | 讲解档案同编号重导后拒绝旧标注、跨进程读取更新、写锁与落盘失败保护。5 组后端专项及三浏览器双标签页通过 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-ipv6/notes/chrome/result.json) [回执2](../../.cache/qa/monitor-20261217-ipv6/notes/firefox/result.json) [回执3](../../.cache/qa/monitor-20261217-ipv6/notes/webkit/result.json) [回执4](../../.cache/qa/monitor-20261217-ipv6/notes-full.log) [复现](../../.cache/qa/monitor-20261217-panels/notes-before.log) [复现](../../.cache/qa/monitor-20261217-panels/paired-notes-2/chrome/result.json) [复现](../../.cache/qa/monitor-20261217-panels/paired-notes-3/chrome/result.json) |
| N12 | 🟡 | 出处误生成链接、旧版弹窗丢字或报错。三种浏览器各 14 组引用和 2 组弹窗通过。桌面外链反馈用系统接口替身验证 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-links/warning-after/chrome/result.json) [回执2](../../.cache/qa/monitor-20261217-links/warning-after/firefox/result.json) [回执3](../../.cache/qa/monitor-20261217-links/warning-after/webkit/result.json) [回执4](../../.cache/qa/monitor-20261217-links/legacy-after/chrome/result.json) [回执5](../../.cache/qa/monitor-20261217-links/legacy-after/firefox/result.json) [回执6](../../.cache/qa/monitor-20261217-links/legacy-after/webkit/result.json) [回执7](../../.cache/qa/monitor-20261217-links/desktop-after.log) [回执8](../../.cache/qa/monitor-20261217-links/legacy-ui.log) [回执9](../../.cache/qa/monitor-20261217-links/host-contracts.log) [复现](../../.cache/qa/monitor-20261217-links/before/chrome/result.json) [复现](../../.cache/qa/monitor-20261217-links/before/firefox/result.json) [复现](../../.cache/qa/monitor-20261217-links/before/webkit/result.json) [复现](../../.cache/qa/monitor-20261217-links/legacy-before/chrome/result.json) [复现](../../.cache/qa/monitor-20261217-links/legacy-before/firefox/result.json) [复现](../../.cache/qa/monitor-20261217-links/legacy-before/webkit/result.json) [复现](../../.cache/qa/monitor-20261217-links/legacy-literal-before/chrome/result.json) [复现](../../.cache/qa/monitor-20261217-links/legacy-literal-before/firefox/result.json) [复现](../../.cache/qa/monitor-20261217-links/legacy-literal-before/webkit/result.json) [复现](../../.cache/qa/monitor-20261217-links/desktop-before.log) |
| N13 | 🟡 | 两进程共用存档库时，删除后误报编号占用、冲突后不能重试、数字编号报 500。两种阅读模式在三种浏览器均完成重新校验、防覆盖及恢复第 2 条 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-ipv6/browser-v3/chrome/fixed/result.json) [回执2](../../.cache/qa/monitor-20261217-ipv6/browser-v3/chrome/commentary/result.json) [回执3](../../.cache/qa/monitor-20261217-ipv6/browser-v3/firefox/fixed/result.json) [回执4](../../.cache/qa/monitor-20261217-ipv6/browser-v3/firefox/commentary/result.json) [回执5](../../.cache/qa/monitor-20261217-ipv6/browser-v3/webkit/fixed/result.json) [回执6](../../.cache/qa/monitor-20261217-ipv6/browser-v3/webkit/commentary/result.json) [回执7](../../.cache/qa/monitor-20261217-ipv6/peer-final.log) [回执8](../../.cache/qa/monitor-20261217-ipv6/reader-imports.log) [回执9](../../.cache/qa/monitor-20261217-ipv6/typecheck.log) [回执10](../../.cache/qa/monitor-20261217-ipv6/build.log) [复现](../../.cache/qa/monitor-20261217-import/api-before.log) [复现](../../.cache/qa/monitor-20261217-import/browser-before2/chrome/fixed/result.json) [复现](../../.cache/qa/monitor-20261217-import/browser-before2/chrome/commentary/result.json) [复现](../../.cache/qa/monitor-20261217-import/browser-before2/firefox/fixed/result.json) [复现](../../.cache/qa/monitor-20261217-import/browser-before2/firefox/commentary/result.json) [复现](../../.cache/qa/monitor-20261217-import/browser-before2/webkit/fixed/result.json) [复现](../../.cache/qa/monitor-20261217-import/browser-before2/webkit/commentary/result.json) |
| N14 | 🟡 | 原存档目录在预览后断开，曾另建空库报导入成功。临时目录移走时拒绝保存，接回后原请求可重试。断开时退出与重启后阅读位置已验证 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-ipv6/peer-final.log) [回执2](../../.cache/qa/monitor-20261217-ipv6/launch-and-storage-final.log) [回执3](../../.cache/qa/monitor-20261217-ipv6/concurrency-final.log) [复现](../../.cache/qa/monitor-20261217-import/detached-before.log) [复现](../../.cache/qa/monitor-20261217-import/shutdown-before.log) |
| N15 | 🟡 | 默认额外日志、失败日志整文件读取、预先取消残留与命令行忽略超时配置。Linux 空计时场景 3 组、计时替身短测 11 组和 122 秒长测 3 组、30 项专项通过 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-storage/diagnostics-final.log) [回执2](../../.cache/qa/monitor-20261217-storage/proxy-after/result.json) [回执3](../../.cache/qa/monitor-20261217-storage/proxy-long/result.json) [回执4](../../.cache/qa/monitor-20261217-storage/clock-final/result.json) [复现](../../.cache/qa/monitor-20261217-storage/cancel-before.log) [复现](../../.cache/qa/monitor-20261217-storage/diagnostics-before.log) [复现](../../.cache/qa/monitor-20261217-storage/clock-before/result.json) [复现](../../.cache/qa/monitor-20261217-storage/proxy-before/result.json) |
| N16 | 🟡 | 源码版曾提示改用同源工作台但入口返回 404。新增入口后，无代理 Chrome、Firefox、Linux WebKit 均从拦截页打开指定后端，第 3 条重启后恢复且无重复写入，按 Enter 继续至第 4 条 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-ipv6/web-api-final.log) [回执2](../../.cache/qa/monitor-20261217-ipv6/build.log) [回执3](../../.cache/qa/monitor-20261217-ipv6/dist-build.log) [回执4](../../.cache/qa/monitor-20261217-ipv6/typecheck.log) [回执5](../../.cache/qa/monitor-20261217-ipv6/recovery/chrome/result.json) [回执6](../../.cache/qa/monitor-20261217-ipv6/recovery/firefox/result.json) [回执7](../../.cache/qa/monitor-20261217-ipv6/recovery/webkit/result.json) [复现](../../.cache/qa/monitor-20261217-ipv6/workbench-before.log) [复现](../../.cache/qa/monitor-20261217-ipv6/web-api.log) [复现](../../.cache/qa/monitor-20261217-ipv6/live/chrome/initial.log) [复现](../../.cache/qa/monitor-20261217-ipv6/live.log) [复现](../../.cache/qa/monitor-20261217-ipv6/live2.log) [复现](../../.cache/qa/monitor-20261217-ipv6/live3.log) [复现](../../.cache/qa/monitor-20261217-ipv6/live2/chrome/result.json) [复现](../../.cache/qa/monitor-20261217-ipv6/live3/chrome/result.json) |
| N17 | 🟡 | 已确认取消仍覆盖旧草稿、重复点击重复请求、迟到的准备成功回执仍触发启动。临时文件提交边界与三浏览器启动页验证通过，未调用模型或实际推演 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-cancel/lifecycle-final.log) [回执2](../../.cache/qa/monitor-20261217-cancel/repeat.log) [回执3](../../.cache/qa/monitor-20261217-cancel/types-final.log) [回执4](../../.cache/qa/monitor-20261217-cancel/build.log) [回执5](../../.cache/qa/monitor-20261217-cancel/ui-final/chrome/result.json) [回执6](../../.cache/qa/monitor-20261217-cancel/ui-final/firefox/result.json) [回执7](../../.cache/qa/monitor-20261217-cancel/ui-final/webkit/result.json) [复现](../../.cache/qa/monitor-20261217-cancel/before.log) [复现](../../.cache/qa/monitor-20261217-cancel/ui-before.log) [复现](../../.cache/qa/monitor-20261217-cancel/ui-before/chrome/result.json) |
| R03 | 🟡 | 民用接驳车三站路线经原生 DSH 和 AFSIM 实测。完成、进程暂停继续、停止、异常退出、重查和新任务已测。应用界面和断点续跑未验收 | 关联源码已变，旧证据待复测 [回执1](../../.cache/qa/monitor-20261217-shuttle/lifecycle/result.json) [回执2](../../.cache/qa/monitor-20261217-shuttle/long/result.json) [回执3](../../.cache/qa/monitor-20261217-shuttle/readback/result.json) [回执4](../../.cache/qa/monitor-20261217-shuttle/readback/model.json) [回执5](../../.cache/qa/monitor-20261217-shuttle/afsim/state/mcp/processes/668b2306-844c-4e40-9c58-b1af463be562.stdout.txt) [回执6](../../.cache/qa/monitor-20261217-shuttle/afsim/workspace/jobs/7f230f26133e432496668fea778394e6/scene.afsim) [回执7](../../.cache/qa/monitor-20261217-shuttle/afsim/state/mcp/processes/714c25d7-dbc8-4562-a643-1e6956579cc5.stdout.txt) [回执8](../../.cache/qa/monitor-20261217-shuttle/afsim/workspace/jobs/865ba0783e6a4501b44e59137d463cdb/scene.afsim) [回执9](../../.cache/qa/monitor-20261217-shuttle/afsim/state/mcp/processes/7d0aba32-344e-4791-8326-149e2208f93b.stdout.txt) [回执10](../../.cache/qa/monitor-20261217-shuttle/afsim/workspace/jobs/5b7d7c93440d4bc9b1ee0e7d88711965/scene.afsim) [回执11](../../.cache/qa/monitor-20261217-shuttle/afsim/state/mcp/processes/1d187121-41c9-4399-ace9-fa25b24734c3.stdout.txt) [回执12](../../.cache/qa/monitor-20261217-shuttle/afsim/workspace/jobs/a0d84601e944476fb24cc3adedd59448/scene.afsim) [回执13](../../.cache/qa/monitor-20261217-shuttle/afsim/state/mcp/processes/0790e1a2-b5e2-4b52-9fdb-2b50d7c1e78e.stdout.txt) [回执14](../../.cache/qa/monitor-20261217-shuttle/afsim/workspace/jobs/408545b4bed9456bbbf6e74b89577acd/scene.afsim) [回执15](../../.cache/qa/monitor-20261217-shuttle/afsim/state/mcp/processes/3afc1c03-4baa-4c05-be79-c1ba0d7b0939.stdout.txt) [回执16](../../.cache/qa/monitor-20261217-shuttle/afsim/workspace/jobs/be12ab23482f466599e64fde40327037/scene.afsim) [回执17](../../.cache/qa/monitor-20261217-shuttle/afsim/state/mcp/processes/d511d0ad-d594-4e2a-a7f9-186aa6bd6018.stdout.txt) [回执18](../../.cache/qa/monitor-20261217-shuttle/afsim/workspace/jobs/a86cfb741817480abcff938e55e822fc/scene.afsim) [回执19](../../.cache/qa/monitor-20261217-evidence/route-validation.log) |
