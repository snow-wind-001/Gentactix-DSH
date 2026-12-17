# GitHub 仓库更新与内置 AFSIM 发布（2026-12-17）

## 结果

- 公开仓库已更新：**[snow-wind-001/Gentactix-DSH](https://github.com/snow-wind-001/Gentactix-DSH)**，`main` 更新为 **3.7.6-beta.1**（含 2026-12-17 原生 AFSIM 接入与桌面标题栏白边修复）。
- 仓库与 Linux 安装包**内置精简 AFSIM 2.9.0 原生 Linux 运行包**，下载 Release 安装包或克隆仓库即可直接运行教学推演，无需另行安装 AFSIM 或 Wine：
  - 仓库路径：`vendor/afsim/runtime/afsim-2.9.0-linux-x86_64/`（81 个文件、约 129 MB）；
  - 安装包内路径：`resources/vendor/afsim/runtime/afsim-2.9.0-linux-x86_64/`；
  - 启动器自动发现：`tools/afsim/launch.py` 与 `frontend/electron/main.cjs` 优先本地完整运行包，其次随仓库/安装包精简运行包，仍支持 `GENTACTIX_AFSIM_ROOT` / `GENTACTIX_AFSIM_RUNTIME_ROOT` 覆盖。
- `README.md` 与 `README.en.md` 的 15 分钟介绍视频链接均已直接指向 **[Bilibili BV1svnU6KEoj](https://www.bilibili.com/video/BV1svnU6KEoj/?spm_id_from=333.1387.upload.video_card.click)**；README 的仓库/Release 链接同步指向 `snow-wind-001/Gentactix-DSH`。
- Release `v3.7.6-beta.1` 发布 Linux 自包含安装包（AppImage/deb/tar.gz）、AFSIM 运行包归档、Docker starter 包、DSH SDK/runtime wheels 与 `SHA256SUMS`。

## 仓库提交

- 目标仓库 `main` 原提交 `b5a38a5`（v3.3.0）；本次以 `b5a38a5` 与 `oldrepo/main`（`d864d28`，原 `gentactix-dsh-afsim` 3.7.6-beta.1 历史）为双父提交，树为当前 3.7.6-beta.1 源码与内置运行包；非强制推送（`b5a38a5..117990c`），保留原 v3.1–v3.3 标签与 Releases。发布提交：`117990cd02d8a8b3a52ab262c94735bdab8fd7ad`（2026-12-17 12:58 +0800）。
- 提交内容：3,579 个文件（含新增原生运行包 81 个文件、3.7.6 新增源码/测试/文档与今日修复）；未包含 `.cache/`、`release/`、`vendor/afsim/local/`、AFSIM 源码/构建目录、本地个人配置/模型密钥/对局、SDK 本地构建目录；未包含 Windows 原生运行包与 AFSIM demos/documentation/resources。
- 最终提交与远端校验见下方“远端验证”。

## 内置 AFSIM 运行包

- 来源：本机已验收的 AFSIM 2.9.0 原生 Linux 运行包（`afsim-2.9.0-linux-x86_64`）。
- 保留：`bin/mission`、`bin/mission_plugins/`、`bin/wsf_plugins/`、`lib/`、`wsf_scenario_analyzer_data/`。
- 为控制公开分发体积并沿用既有 Docker 镜像的“仅命令行运行集”边界，省略：
  - `demos/`、`documentation/`、`resources/`（AFSIM MCP 的 `afsim_types` / `afsim_command` 查询数据；`run_mission`、状态、分析等不依赖）；
  - OMS UCI 插件（`libwsf_oms_uci_*`）及其 256 MB 依赖 `lib/asb-*.so`（教学场景不使用；移除后 `mission` 正常加载其余插件并完成仿真）。
- 声明与许可：保留 AFSIM 版权/传播/出口限制声明、`AFSIM-DISTRIBUTION-NOTICE.txt`、`notices/` 第三方声明。项目发布方声明持有公开分发授权；未收到授权名称、编号或原文，未另造许可。详见 `NOTICE.md`、`docker/AFSIM-DISTRIBUTION-NOTICE.txt`。
- 需要完整 `demos/documentation/resources` 时，可在有授权源包的环境执行 `python tools/afsim/install_native_runtime.py --data-mode copy`，本地 `vendor/afsim/local/afsim/runtime/` 优先于随仓库运行包。
- 验证：
  - `mission` 直接运行 air/rules 探针场景：退出码 0、输出 `Simulation complete`、WSF 2.9.0。
  - `tools/afsim/launch.py --status`（仅随仓库运行包，无本地运行包）：`available=true`、`mode=native-linux`、`runtime_kind=linux`、`runtime=vendor/afsim/runtime/afsim-2.9.0-linux-x86_64`。
  - AFSIM MCP `run_mission`（无 demos）：5 个工具启动，后台运行 `status=completed`、`returncode=0`、`Simulation complete`；`afsim_types` 明确返回 `AFSIM demos directory not found`（README 已说明需完整数据）。
  - 回归：`verify_afsim_runtime_platforms.py` 24 tests OK、`verify_afsim_components.py` 11 tests OK、`verify_build_dependencies.py` 10 tests OK、`verify_linux_build.py` 5 tests OK、`desktop_backend_ownership.cjs` 与 `electron_boundary.cjs` 通过、前端 `npm run typecheck` 通过。

## 安装包与直接可用验证

- 最终构建使用与 12:32 相同的隔离构建环境（`.cache/qa/desktop-native-20261217/build-venv`，Python 3.10.19、rc5、PyInstaller 6.22.3），额外通过 electron-builder `extraResources` 将 `vendor/afsim/runtime` 打入安装包 `resources/vendor/afsim/runtime/`。
- 自包含验证：将 AppImage 复制到仓库外 `/tmp/gentactix-standalone-test/`，不设 `GENTACTIX_PROJECT_ROOT` / `GENTACTIX_AFSIM_ROOT` / `GENTACTIX_AFSIM_RUNTIME_ROOT`，隔离 `GENTACTIX_DESKTOP_DATA` 与端口 19509 启动：
  - `/api/health` 200；`afsim.mode=native-linux`、`runtime_kind=linux`、`runtime=/tmp/appimage_extracted_.../resources/vendor/afsim/runtime/afsim-2.9.0-linux-x86_64`、`build.revision_status=current`。
  - 标题栏/X11 快捷键/菜单探针通过；根窗口截图见 `.cache/qa/github-update-20261217/standalone-test/root.png`。
- 产物（`release-assets/` 同步上传到目标仓库 Release；哈希见 `SHA256SUMS`）：
  - `GenTactix-DSH-3.7.6-beta.1-x86_64.AppImage`（约 356 MB；`f3100db4…`）
  - `GenTactix-DSH-3.7.6-beta.1-amd64.deb`（约 350 MB；`54381085…`）
  - `GenTactix-DSH-3.7.6-beta.1-x64.tar.gz`（约 341 MB；`aacc09b6016db30159f3f9bc9433bbc1802eeedd739f330ecc912849d4b0ee7c`）
  - `GenTactix-DSH-AFSIM-Runtime-2.9.0-linux-x86_64.tar.gz`（约 35 MB；`4eb880c1…`）
  - `GenTactix-DSH-AFSIM-3.7.6-beta.1-starter.zip`（约 1.6 MB；`2ee7aacb…`）
  - `deepseek_harness_runtime_bin-0.2.1rc5-py3-none-manylinux_2_28_x86_64.whl`、`deepseek_harness_sdk-0.2.1rc5-py3-none-any.whl`
  - `SHA256SUMS`

## 远端验证

- 推送后核对：`git ls-remote dsh main` = `117990cd02d8a8b3a52ab262c94735bdab8fd7ad`；GitHub `main` 提交父节点为 `b5a38a5` 与 `d864d28`；`README.md` 含两处 Bilibili 链接与目标仓库/Release 链接；`vendor/afsim/runtime/afsim-2.9.0-linux-x86_64/bin/mission` 已在远端文件树中；`frontend/package.json` 的 `homepage` 与 `repository` 指向新仓库。
- Release `v3.7.6-beta.1`：https://github.com/snow-wind-001/Gentactix-DSH/releases/tag/v3.7.6-beta.1 ；资产清单与哈希上传后核对（见最终交付消息与 `release/2026-12-17-native/SHA256SUMS`）。
- Release 上传结果（13:14 +0800）：8 个资产全部 `uploaded`；7 个资产（AppImage、deb、tar.gz、Runtime、starter、两个 wheels）的 GitHub 摘要与本地 `SHA256SUMS` 逐项一致；`SHA256SUMS` 资产摘要 `sha256:2dce2ff4f1b9b7414844c8716746a9fc965b2429a5fa3debbf0504ab383c82a4`。Release 已设为 Latest（非 prerelease），标签 `v3.7.6-beta.1` 指向 `117990c`；`main` 后续文档提交为 `4212d61`（`117990c..4212d61`）。
- 证据文件：`.cache/qa/github-update-20261217/logs/release-assets.tsv`、`release-upload.log`、`git-push.log`。
- 本机最终证据：`final-standalone/`（AppImage 独立启动）、`final-installed/`（安装版复验）、`logs/build-final.log`、`logs/git-push.log`、`logs/release-upload.log`。

## 边界与回滚

- Linux 原生运行包已内置；**Windows 原生 AFSIM 运行包未随仓库/安装包分发**，Windows 可用既有 Docker 镜像或自行提供授权 Windows 运行包；公开 Docker 镜像仍为先前 Wine 版本，原生 Docker 镜像未重建。
- 随仓库运行包不含 AFSIM demos/documentation/resources，`afsim_types`/`afsim_command` 需完整本地数据；普通教学推演、`/api/health`、`run_mission`、状态与分析可用。
- 本文件与验收不宣称完整历史会战、270 格、历史效能标定或 48 小时长稳已通过。
- 回滚远端 `main`：目标仓库原 `main` 为 `b5a38a5`（v3.3.0 标签），旧仓库 `gentactix-dsh-afsim` 历史为 `d864d28`；本次提交为 `117990cd…`，可按需 `git revert` 该合并提交或重置到 `b5a38a5`；发布标签/Release `v3.7.6-beta.1` 可单独保留或删除。
- 本机旧安装包备份在 `.cache/qa/top-white-edge-20261217/backup/` 与 `.cache/qa/desktop-native-20261217/backup/`。
