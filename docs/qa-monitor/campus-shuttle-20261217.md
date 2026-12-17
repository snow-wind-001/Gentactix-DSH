# 2026-12-17 本地 DSH、Qwen 和 AFSIM 联调

**验收结论为部分通过。** Linux 源码环境中，DSH 通过原生 MCP 启动 AFSIM 2.9.0，单个民用接驳车在一次运行中依次经过三站。此次直接向程序的运行入口提交固定测试场景，没有操作指挥界面。整体验收仍缺少用户界面的多点输入、应用级暂停、从中断处继续和恢复后的防重复执行证据。

[本轮增量报告](20261217-095342-358343.md) · [当前工作列表](WORKLIST.md) · [总验收清单](../../TESTING.md)

## 运行记录

使用独立的 DSH 主目录、工作目录、Wine 前缀、日志和作业目录。测试期间没有读写用户对局。经 CC Switch 确认本地模型为 `qwen3.8-flash-next-iq3_s`，本机服务的模型目录返回 HTTP 200，模型名称匹配。模型只做连接检查和民用采样数据复述。位置和时间均由 AFSIM 输出，脚本独立校验。

| 阶段 | 实测 | 证据 |
| --- | --- | --- |
| 正常完成 | 耗时 5.170 秒。在模拟时刻 5、10、15、20、25、30 秒采样，三个到站点及三个中间点顺序正确。终点、时钟、完成标记各一次 | [六次采样](../../.cache/qa/monitor-20261217-shuttle/lifecycle/normal.json) |
| 短暂停 | 到第一站后暂停引擎进程 1.102 秒。系统确认停止态，暂停前后日志不变。继续后六次采样与正常运行一致 | [短暂停](../../.cache/qa/monitor-20261217-shuttle/lifecycle/pause.json) |
| H17 超过旧时限 | 配置 180 秒。暂停 122.204 秒，整次耗时 126.722 秒，最终退出码 0。验证了 Linux 代理跨越旧的 120 秒上限。未测连续高负载与安装包 | [长暂停](../../.cache/qa/monitor-20261217-shuttle/long/result.json) |
| 主动停止 | 第一站后由产品取消回调停止作业。终态 stopped，只有两次采样，子进程消失，无成功结果文件。停止回执未提供退出码 | [停止](../../.cache/qa/monitor-20261217-shuttle/lifecycle/stop.json) |
| 异常中断 | 仅强制结束这次测试的引擎子进程。终态 failed，代理返回 247。只有两次采样，子进程消失，无成功结果文件 | [中断](../../.cache/qa/monitor-20261217-shuttle/lifecycle/crash.json) |
| 重启 DSH 并新建任务 | 新进程完成同一路线，六次采样一致。使用新的任务编号，从头开始 | [新任务](../../.cache/qa/monitor-20261217-shuttle/lifecycle/fresh_start.json) |
| 冷启动后重查 | 6 个任务各查两次，12 次终态与原回执一致，未新增作业，已完成结果字节不变，停止和失败任务仍无成功结果 | [重查](../../.cache/qa/monitor-20261217-shuttle/readback/result.json) |
| 模型读回 | 新一次原生执行完成，本地 Qwen 正确返回 6 个时刻及总数。未由模型判定引擎是否通过 | [读回](../../.cache/qa/monitor-20261217-shuttle/readback/model.json) |

初次自检将角色名误作会话 ID，插件返回 400。改用应用连接检查所用的临时会话和角色参数后成功。该次调用错误属于测试脚本，未计作产品故障。另有 4 项[回执反例测试](../../.cache/qa/monitor-20261217-evidence/route-validation.log)，覆盖漏采样、重复与乱序、异常数字和不应出现的完成记录。

## 原问题核对

| 编号 | 本次证据和限制 |
| --- | --- |
| O2、O4 | [目录同步](../../.cache/qa/monitor-20261217-evidence/catalog.log)核对 20 项。原先因锁目录报错的[恢复脚本](../../.cache/qa/monitor-20261217-evidence/recovery-final.log)全 14 项通过，模型使用测试替身 |
| C1、H7 | 原经度误用已有修正。新增四个沿海样本和异常输入测试。修正超大整数转换溢出、非法坐标进入搜索、非法步长导致的异常或循环。见[修复前](../../.cache/qa/monitor-20261217-evidence/geo-before.log)、[专项复测](../../.cache/qa/monitor-20261217-evidence/selected-final.log)和[地理与状态检查](../../.cache/qa/monitor-20261217-evidence/state-final.log)。真实模型异常重试仍待验 |
| C2 | [专项测试](../../.cache/qa/monitor-20261217-evidence/selected-final.log)确认有重编记录时拒绝跨阶段复制。仍缺可完成的复杂继承流程，列为当前首要缺口 |
| H1、H8 | 单侧 60 条记录摘要通过。已区分无值和零值，可用性其他分支仍待核 |
| H11、L05 | [复现](../../.cache/qa/monitor-20261217-evidence/aliases-before.log)旧英文键覆盖新中文值、坐标空值阻断回退等问题。修正后[拼法组合与零值](../../.cache/qa/monitor-20261217-evidence/aliases-after.log)、[51 项完整性检查](../../.cache/qa/monitor-20261217-evidence/integrity.log)和[6 项退化检查](../../.cache/qa/monitor-20261217-evidence/degradation.log)通过。部分合并重名仍待核 |
| N2、N9 | [10 项告警与生命周期测试](../../.cache/qa/monitor-20261217-evidence/notices-final.log)通过。审核器曾误收缺少结果、格式异常、超限或失败的回执，统一回执移除提示会消失。[修复前](../../.cache/qa/monitor-20261217-evidence/monitor-before.log)有 18 处失败，[修复后](../../.cache/qa/monitor-20261217-evidence/monitor.log)28 项通过 |

## 后续验收

1. 优先核对 C2 的状态继承与提交失败回滚。保留原档案，分别核对续接成功和拒绝两条路径。
2. R03 和 M04 继续按应用界面验收。已确认点与未确认点分别中断，重开后核对已完成序号、未完成序号、执行次数及唯一终态。查询旧结果不能证明断点续跑。
3. [CommandCenter.vue](../../frontend/src/components/CommandCenter.vue) 仍保存单个目的地。M01–M05 的完整用户操作未通过。R04、武器使用与攻击执行未测试。
4. 继续跟踪 M3、M6、L03、L09。统一离线回执与当前脚本尚有 42 项缺口和 1 个跳过用例。本轮各套测试有重叠，不相加为独立用例总数。

[复测入口](../../tools/qa/README.md#campus-shuttle) · [证据与告警规则](README.md)
