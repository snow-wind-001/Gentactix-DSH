# AFSIM 组件工作区

本目录将 AFSIM 集成所需的参考组件与本机运行依赖放在工程内，便于离线开发、复制与后续打包。

- `afsim-skill/`：`qingzhoupro/afsim-skill` 的固定版本；用于语法检索、模板与错误索引，不作为运行时裁判。
- `afsim-mcp/`：`Yookio-Z/AFSIM_MCP` 的固定版本；用于类型查询、场景执行和结果解析。保留上游代码与 MIT 许可证。
- `dependencies.lock.json`：来源、版本和许可记录。
- `runtime/afsim-2.9.0-linux-x86_64/`：随公开仓库与 Release 分发的精简原生 Linux 运行包（`bin/mission`、插件、`lib/` 与场景分析数据），不含 `demos/`、`documentation/`、`resources/` 与 OMS UCI 插件；应用默认直接使用它。
- `local/afsim/runtime/afsim-2.9.0-linux-x86_64/`：本机原生 Linux 运行包（由 `tools/afsim/install_native_runtime.py` 从 `local/afsim/build/linux-2.9.0-ubuntu22` 与授权源包组装；含 `bin/mission`、`lib/`、插件与数据链接）。
- `local/afsim/build/linux-2.9.0-ubuntu22/`：原有本机原生构建产物（不修改）。
- `local/afsim/runtime/afsim-2.9.0-win64/`：本机 AFSIM Windows 运行文件（Wine 回退/Windows 原生保留）。
- `local/afsim/compat/`：Ubuntu 下的局部 Wine 兼容层与解包工具，没有安装到系统目录。
- `local/afsim/wineprefix/`：Wine 回退验证专用用户目录。
- `local/afsim/afsim-2.9.0-win64.7z`：本机分卷包还原的原始归档，保留后续重新解包能力。

`local/` 被 Git 忽略。AFSIM 本体、其源码与附带内容的使用及分发以原提供方条件为准，MIT 组件的许可不能覆盖 AFSIM 本体。项目发布方声明持有公开分发授权；随仓库/Release 分发的精简运行包保留原声明与第三方许可，不包含示例、培训材料与原始文档；完整数据仍通过受控方式获取。

Linux 默认优先原生 AFSIM；缺少原生包时回退到项目内 Wine（`--engine wine` 可显式选择）。原生 `mission` 的系统依赖仅为 glibc/libstdc++/libgcc 等基础库（`lib/asb-*.so` 已随运行包提供），不依赖 Qt/X11。Python 宿主、操作系统基本库属于运行环境要求，正式发行时应由对应平台的打包流程冻结或提供，不能把 Linux 虚拟环境当成 Windows 解释器。

架构与能力验收见 [实施规划](../../docs/AFSIM与DSH态势分离实施规划.md)。
