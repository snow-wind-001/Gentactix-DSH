# 随仓库分发的 AFSIM 2.9.0 原生 Linux 运行包

本目录 `afsim-2.9.0-linux-x86_64/` 是随 GenTactix-DSH 仓库和 Release 分发的精简原生 AFSIM 2.9.0 运行包，供 Linux x86-64 直接运行：

- 保留 `bin/mission`、`bin/mission_plugins/`、`bin/wsf_plugins/`、`lib/` 与 `wsf_scenario_analyzer_data/`；
- 为缩小分发体积并便于公开仓库托管，省略了本应用运行不需要的 `demos/`、`documentation/`、`resources/` 和非教学场景所需的 OMS UCI 插件（`libwsf_oms_uci_*`）及其依赖 `lib/asb-*.so`；
- 保留 AFSIM 第三方声明与分发说明（见运行包内 `AFSIM-DISTRIBUTION-NOTICE.txt` 与 `notices/`）。

应用启动器 `tools/afsim/launch.py` 会在没有显式配置外部运行包时自动发现本目录；`frontend/electron/main.cjs` 会把本目录（开发/源码运行）或安装包内 `resources/vendor/afsim/runtime/`（Release 包）交给后端。`/api/health` 应显示 `afsim.mode=native-linux`、`runtime_kind=linux`。

如果需要 AFSIM MCP 的类型/命令查询数据（`afsim_types`、`afsim_command`），可在有授权源包的环境中执行 `python tools/afsim/install_native_runtime.py --data-mode copy` 将完整运行包组装到 `vendor/afsim/local/afsim/runtime/afsim-2.9.0-linux-x86_64/`；本地运行包优先于随仓库分发的精简包。仅执行 `/api/health`、普通教学推演和 `run_mission` 不需要这些数据。

AFSIM 本体不适用本应用 MIT 许可证；版权、传播与出口限制仍以原提供方条款为准，原始声明已保留。详见仓库根目录 `NOTICE.md` 与 `docker/AFSIM-DISTRIBUTION-NOTICE.txt`。
