# AFSIM 本地启动层（原生 Linux / Windows / Wine 回退）

本目录只负责 **选择运行包、组装环境、启动 `mission`、转发 MCP 入口**；AFSIM MCP 本体仍是
`vendor/afsim/afsim-mcp/` 上游服务器。运行数据（state/workspace）始终在项目私有目录内。

## 1. 引擎选择

`tools/afsim/launch.py` 的 `layout()` / CLI 支持：

| 选择 | 行为 |
| --- | --- |
| `auto`（默认） | Linux 优先原生 `runtime/afsim-2.9.0-linux-x86_64/bin/mission`（存在且可执行），否则回退 `runtime/afsim-2.9.0-win64` + Wine；Windows 选 `win64` 原生 |
| `native` / `linux` | Linux 强制原生（缺 `bin/mission` 时明确报缺失） |
| `windows` / `wine` | Linux 强制 Windows 运行包 + 项目内 Wine；`wine` 在 Windows 上显式报错 |
| `--runtime-root DIR` / `GENTACTIX_AFSIM_RUNTIME_ROOT` | 覆盖运行包目录；`auto` 时按目录内容判断 linux/windows |
| `GENTACTIX_AFSIM_ENGINE` | 与 `--engine` 同义；优先级：显式参数 > 环境变量 > `auto` |
| `GENTACTIX_PROJECT_ROOT` | 数据根（`vendor/afsim/local/afsim/{state,workspace}` 所在项目）；代码资产仍从 `launch.py` 所在安装读取 |
| `GENTACTIX_AFSIM_ROOT` | 兼容旧约定：`<root>/local/afsim`、`<root>/runtime` 或 `<root>` 本身 |

`layout()` 返回键：`project, vendor, local, runtime, mission, compat, wine, prefix, state,
workspace, proxy, mcp, runtime_kind ('linux'|'windows'), mode ('native-linux'|'native-windows'|'wine-cli'), engine`。

`status()` 返回键：`available, verified, missing, errors, mode, runtime, runtime_kind, note`。
原生模式检查 `mission` 存在/可执行/x86-64 ELF 头；Wine 模式检查 `mission.exe`、`wine`、prefix 内
`zlib1.dll`（与原测试行为一致）。`available` 只代表文件/格式就绪，真实执行仍须核对退出码、
`WSF Version: 2.9.`、`Compiler:` 与 `Simulation complete`。

## 2. 原生运行包组装

原生运行包位于：

```
vendor/afsim/local/afsim/runtime/afsim-2.9.0-linux-x86_64/
  bin/mission                  # 从 build 复制并改写 RUNPATH=$ORIGIN/../lib
  bin/mission_plugins/*.so     # 5 个
  bin/wsf_plugins/*.so         # 10 个
  lib/*.so                     # build 根 43 个 + oms_uci 依赖 asb-RHEL7.2_gcc4.8.5.so
  wsf_scenario_analyzer_data/
  demos -> <项目>/afsim-2.9.0-kylin_v10_sp1_x86_64/demos
  documentation -> .../documentation
  resources -> .../resources
  installation.json            # 文件 SHA256、RPATH 前后值、ldd 校验、数据模式
```

复现/校验（只读 build 与源包，只写目标目录）：

```bash
.venv/bin/python tools/afsim/install_native_runtime.py          # 默认 symlink 数据目录 + 相对 RUNPATH
.venv/bin/python tools/afsim/install_native_runtime.py --data-mode copy     # 复制 demos/docs/resources（约 4.2GB）
.venv/bin/python tools/afsim/install_native_runtime.py --force  # 重建已存在目标
.venv/bin/python tools/afsim/install_native_runtime.py --check  # 只校验已有安装
```

- 源：`vendor/afsim/local/afsim/build/linux-2.9.0-ubuntu22`；数据源：`afsim-2.9.0-kylin_v10_sp1_x86_64`。
- 安装脚本把 build 复制件的 `DT_RUNPATH` 原地改为相对 `$ORIGIN`（无 `patchelf` 时要求新串更短，
  当前满足），因此不依赖 build 目录。原 `build/`、Wine runtime、`wineprefix`、源包均不修改。
- `libwsf_oms_uci_ln12m64.so` 需要源包内 `asb-RHEL7.2_gcc4.8.5.so`（256MB），脚本检测到外部依赖后
  一并复制进 runtime/lib；不包含它时原生 launcher 会因 `libwsf_oms_uci` 缺库失败。
- `demos/documentation/resources` 供 MCP 的 `afsim_types`/`afsim_command` 使用；只用 `run_mission`
  时最小运行集也可工作，但工具面会缺类型目录/命令索引。

## 3. 执行环境

- **原生**：`execution_env` 清除所有 `WINE*` 变量，`LD_LIBRARY_PATH=<runtime>/bin:<runtime>/lib:<runtime>/lib64`
  并过滤继承的 `<local>/compat` 路径；`PATH` 前置 `<runtime>/bin`。`prepare_runtime` 不创建 Wine prefix。
- **Wine**：保持原行为（`WINEPREFIX` 指向项目私有 `wineprefix`，`WINEDLLPATH`/`LD_LIBRARY_PATH`/
  `PATH` 指向项目内 `compat`，`WINEDEBUG=-all`）。
- **MCP 环境**（`mcp_env`/`prepare_mcp`）：设置 `AFSIM_ROOT`、`AFSIM_BIN`、`AFSIM_DEMOS_DIR`、
  `AFSIM_PROJECT_ROOT`、`AFSIM_MCP_CONFIG_DIR`、`AFSIM_MCP_STATE_DIR`、`AFSIM_MISSION_PATH`，
  并把 `GENTACTIX_PROJECT_ROOT`、`GENTACTIX_AFSIM_RUNTIME_ROOT`、`GENTACTIX_AFSIM_ENGINE`
  传给 MCP 与 `mission_proxy.py` 子进程。原生模式下 MCP 的 Python 进程 **不注入** AFSIM 的
  `LD_LIBRARY_PATH`，库路径只由 `mission_proxy -> run_mission` 设置。
- **超时（H17）**：`GENTACTIX_AFSIM_TIMEOUT_SECONDS`（默认 120s，上限 7 天，非法值报错，不静默改默认）；
  CLI `--timeout`；`run_mission` 超时向进程组发送 SIGTERM/SIGKILL 并返回 124；`mission_proxy.py`
  继续读取该环境变量（非法值退出 2）。前台 MCP `run_mission(timeout_sec=...)` 由上游 MCP 自身控制。

## 4. 命令与 MCP 链路

```bash
python tools/afsim/launch.py --status [--engine auto|native|linux|windows|wine]
python tools/afsim/launch.py --prepare          # 原生空操作；Wine 重建项目私有 prefix
python tools/afsim/launch.py --run /path/scene.afsim [--timeout 120]
python tools/afsim/launch.py --mcp              # 启动 vendored AFSIM MCP（5 工具）
```

`--mcp` 入口须使用 **代码根** 的 `tools/afsim/launch.py`；数据根通过 `GENTACTIX_PROJECT_ROOT`
分离。原生运行链路：

```
DSH MCP client -> launch.py --mcp -> vendor/afsim/afsim-mcp/transport/stdio.py
  -> run_mission -> AFSIM_MISSION_PATH=tools/afsim/mission_proxy.py
  -> mission_proxy.py -> run_mission -> runtime/bin/mission（原生，无 Wine）
```

冻结入口：`tools/desktop_backend.py --afsim-mcp` 调用 `prepare_mcp()`，在 Linux 冻结模式把
`AFSIM_MISSION_PATH` 指向 `--afsim-mission-proxy` 包装脚本；同步支持 `GENTACTIX_*` 选择。

## 5. 后端/DSH 对接要点

- `backend/harness_engine.py` 读取 `layout()/status()` 的 `runtime`、`runtime_kind`、`mode`、
  `missing`/`errors`，在 MCP overlay `env` 注入 `GENTACTIX_PROJECT_ROOT`、
  `GENTACTIX_AFSIM_ENGINE`、`GENTACTIX_AFSIM_RUNTIME_ROOT`，`args` 使用 `ROOT/tools/afsim/launch.py --mcp`。
- 数据根与代码根分离时：`GENTACTIX_PROJECT_ROOT`=数据根，`GENTACTIX_AFSIM_RUNTIME_ROOT`=选定运行包；
  `layout()` 的 `proxy`/`mcp` 仍指向代码根，`state`/`workspace` 指向数据根。
- `backend/afsim_world.py` 的 `run_scene` 用 `layout()` 的 `mode`/`runtime_kind` 记录实际引擎证据。

## 6. 测试与证据

```bash
python -m unittest -v verify_afsim_components verify_afsim_runtime_platforms
python -m unittest -v verify_afsim_timeout verify_afsim_execution_errors
python -m tools.qa.empty_clock_logs --out <dir>              # 默认 auto（原生）
python -m tools.qa.empty_clock_logs --engine wine --out <dir> # Wine 回退
python -m tools.qa.process_limits --out <dir>                 # 假 Wine 入口短测（H17 超时/非法值）
python -m tools.qa.process_limits --long --out <dir>          # 122s 假入口长测
```

2026-12-17 的原生组装、真实场景/MCP 探针、超时与 Wine 回退证据保存在
`.cache/qa/native-runtime-20261217/`。已知限制：仅验证本机 Ubuntu 22.04 x86-64 构建；Kylin/Windows
实机、长稳/48h、R03 生命周期与 `campus_shuttle.py` 的 `mission.exe` 断言由后续任务单独验收/适配。
