# Docker 教学内测交付

当前版本：`3.7.6-beta.1`。源码：[gentactix-dsh-afsim](https://github.com/snow-wind-001/gentactix-dsh-afsim)。

Docker 文件请向 [snowwind001@gmail.com](mailto:snowwind001@gmail.com) 发送邮件申请。完整 AFSIM 教学镜像采用申请授权访问；公开仓库/桌面安装包已内置精简原生 Linux 运行包，完整运行数据与离线归档仍按申请提供。收到镜像仓库访问授权后，在 Docker Desktop 或 Docker CLI 中登录获准的 Docker Hub 账号。镜像地址为 `snowwind001/gentactix-dsh-afsim`，不能假定匿名下载可用。

## 教员首次使用

1. 安装并启动 Docker Engine + Compose v2；Windows 10/11 使用支持当前系统的 Docker Desktop、WSL2 和 Linux containers。此交付为 Linux amd64 镜像，Windows 通过容器运行，尚未完成 Windows 实机验收。
2. 下载发布包并解压，保留根目录 `docker-compose.yml` 和 `docker/` 的相对位置。
3. Windows 双击 `Start-GenTactix.cmd`。Ubuntu 在交付目录运行 `bash docker/start.sh`。脚本在镜像缺失时拉取授权镜像，等待服务就绪后打开实际发布的本机网页地址。默认是 `http://localhost:8080`。若交付目录的 `.env` 或启动环境中通过 `GENTACTIX_HTTP_PORT` 设置其他端口，用启动器显示的地址。首次解包和初始化较慢，后续复用。
可选执行 `docker/install-menu.sh` 将带图标的启动入口添加到 Ubuntu 应用菜单；解压目录随后不要移动。

4. 在界面“模型配置”填入自己的模型服务地址、模型 ID 和密钥并测试连接。容器里的 `127.0.0.1` 指容器自身；默认使用宿主机 `http://host.docker.internal:8081/v1`。可在启动前通过 `GENTACTIX_LLM_BASE_URL` 指定其他地址。已有加密配置仍优先，请在界面核对。不附带模型权重或用户 API key。默认中等思考强度、64K 输出预算和 256K 上下文，最终能力以服务支持为准。

默认 `-afsim` 标签包含当前应用需要的 AFSIM 2.9 命令行运行文件和 Wine，无需手工挂载 AFSIM。`-core` 是不含 AFSIM/Wine 的轻量版本，用 `docker compose -f docker-compose.yml -f docker-compose.core.yml up -d` 启动。两者复用代码基础层。AFSIM 的版权和授权条件独立于应用 MIT 许可，原文件内的声明均保留；不包含非运行必需的演示、培训文档和原始书籍扫描素材。

## 申请离线镜像包

若通过邮件申请取得完整离线镜像归档，先将其与启动包放在本机，再导入：

```bash
docker load -i gentactix-dsh-afsim-3.7.6-beta.1-afsim-linux-amd64.tar.gz
docker compose up -d --pull never
```

导入后也可双击 Windows 启动器或使用 `docker/start.sh`；它们复用本地已有镜像，不再下载同一标签。离线归档包括镜像所需基础层，无需登录 Docker Hub；仍需已运行的 Docker 和可访问的本地/局域网模型服务。不包含模型权重。联网影像底图不可用时可使用内置离线海岸线。AFSIM 离线归档按授权申请提供，不放进公开 GitHub Release。

## 启停、更新和数据

```bash
docker compose logs --tail=100
docker compose stop
docker compose start
docker compose pull
docker compose up -d
```

`gentactix-data` 命名卷保存对局、轨迹、加密模型配置、解密密钥、DSH workspace 和 Wine prefix。默认固定 Compose 项目名 `gentactix-dsh-afsim`，解压到新版本目录升级也复用同一数据卷；如自定义项目名则须保持一致。**不要使用 `docker compose down -v`**。配置与密钥要同时备份；Fernet 提供磁盘内容保护，不能防止具有宿主或 Docker 管理权限的人读取解密密钥。请勿把卷备份、对局、密钥上传到公开仓库。

镜像以 UID/GID `10001:10001` 运行；首次命名卷自动取得正确所有权，已有自定义绑定目录需由管理员赋予该 UID/GID 访问权限。不挂载 Docker socket，不需要 privileged。默认仅绑定本机 loopback，校验 Host/Origin，并以只读根文件系统运行；面向公网或多人认证不在此次交付范围。

## 从源码构建

SDK rc5 尚未在官方 PyPI 提供，因此从发布资产获取校验固定的 MIT SDK/runtime wheels，不降级 SDK，也不复制开发者虚拟环境。

```bash
python docker/fetch_sdk.py --directory .cache/docker-sdk
python docker/build_context.py --source . --out .cache/docker-context --sdk-wheels .cache/docker-sdk
# core 不要求 AFSIM。构建完整授权镜像时，在上一命令增加 --afsim-runtime /合法运行包目录
# 输出目录必须不存在，构建器不会遍历整个开发目录或拷贝个人配置。
docker build --target core -f .cache/docker-context/docker/Dockerfile -t gentactix:core .cache/docker-context
```

完整教学镜像由授权分发者将 AFSIM 运行集加入私有 build context 后选择 `--target afsim` 构建。完整 AFSIM 运行集与离线镜像归档不进入公开 Git；SDK wheels 作为 Release 资产提供，wheel SHA、上游 commit、许可和本地打包修补说明见 `sdk-wheels.json` 与 `licenses/dsh/`。

## 验收与适用边界

Docker 网页端经浏览器入口访问静态页面和 API，默认本机入口为 `http://localhost:8080`。容器内 API 端口不是浏览器入口。仅看到页面标志或健康接口返回成功，还不能确认页面实际连接到了反向代理。

更新镜像后，网页入口不沿用旧版缓存校验，带文件指纹的脚本和样式仍可长期缓存。如果浏览器从旧缓存打开页面且没有请求新网关，请在原网址强制刷新一次。保留原端口和数据卷时，不用重新导入档案。

服务端口占用时，启动失败且不会继续打开默认页。改用空闲端口后重新启动。若不能确认端口，在交付目录运行 `docker compose port gentactix 8080` 查看 Compose 发布的端口。工作台先打开、后端后就绪时，按 [操作说明书 U10](../docs/user-guide-zh.md#u10-启动-docker-core-并从未就绪恢复) 核对状态、重新读取目录并打开固定史料。

对已经本地构建的 Core 镜像，可用 `python -m docker.qa.fixed_reader_web --image-id-file <本次构建的镜像ID文件> --native-proof <原生备份测试回执> --out <新目录>` 复验网页入口。脚本只启动临时本机容器和独立数据卷，按交付配置启用只读根目录，关闭模型运行时，测试固定史料、备份导入及更换容器后恢复。原生备份回执使用 `--verify-export-dialog-crash` 的隔离实测结果。此检查不是 Cloudflare 线上验收。

要验证更新时的旧缓存，用 `python -m docker.qa.entry_cache_rollover --image-id-file <旧Core镜像ID文件> --replacement-image-id-file <新Core镜像ID文件> --old-frontend <旧前端构建目录> --new-frontend <新前端构建目录> --out <新目录>`。两套测试入口应引用不同的脚本且文件等长。脚本将入口设为相同时间戳，使用隔离数据卷，在同一端口换容器并核对浏览器仍能找到原档案。要验证两代服务都已使用新版缓存规则，可让两个镜像参数都指向新版镜像并加 `--from-fixed-entry`。

`/api/health` 是服务存活检查，不能代表模型连接、历史效能或 AFSIM 规则全部验收。交付报告分别记录网页/API、配置持久化、DSH 原生 MCP、真实 AFSIM 执行和镜像/数据卷体积。当前候选用于限定场景教学内测；全会战历史效能、长周期组合和所有场景不可据基础链路成功宣称完全通过。
