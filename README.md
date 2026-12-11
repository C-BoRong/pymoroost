# pymoroost

在 NAS 上存放 PyMO 游戏，用浏览器运行。pymoroost 把 CPyMO 编译为 WebAssembly：剧情和画面在浏览器里运行，NAS 提供游戏资源、存档和视频。**不包含任何游戏，也不需要开启 SMB 共享。**

- 按需分段加载游戏资源，支持调节预取页数和空闲预加载。
- 多槽存读档、历史对话、语音和剧情视频；浏览器不能播放原片时，服务端用 FFmpeg 生成兼容副本。
- 游戏库支持独立封面、配色、平台标注；支持 NAS 字体库、深色模式、键鼠和标准映射手柄。
- 部署方式：通用 Docker Compose；飞牛 fnOS 也可以使用手动安装包。面向个人局域网使用，不提供多用户存档隔离。

## Docker Compose 快速部署

准备一台运行 Linux 容器的主机，安装 Docker Engine 和 Compose v2。当前发布验证目标为 **linux/amd64**。以下命令均在仓库根目录执行。

**1. 准备游戏目录。** `GAMES_DIR` 指向各游戏文件夹的**上一级**，目录应事先存在，且容器可读。

```text
/srv/pymo-games/
└── 我的游戏/
    ├── gameconfig.txt
    ├── script/
    └── …
```

**2. 配置并启动。**

```sh
cp .env.example .env
# 编辑 .env，将 GAMES_DIR 改成上面的实际路径
docker compose config --quiet
docker compose up -d --build --wait
```

在同一局域网的浏览器中打开 `http://NAS的IP:8765`，选择游戏卡片，然后开始游戏。新增游戏后刷新游戏库即可，无需重建镜像。**默认从本仓库构建，不依赖已发布的 Docker Hub 或 GHCR 镜像。** 首次构建需要联网下载 Alpine 基础镜像及软件包；WebAssembly 运行时已随仓库提供。

| `.env` 变量 | 用途 | 默认 |
| --- | --- | --- |
| `GAMES_DIR` | NAS 游戏根目录，绑定到 `/games`，只读 | 必填 |
| `PORT` | 宿主机网页端口，容器内始终为 `8765` | `8765` |
| `BIND_IP` | 端口监听地址，仅本机代理使用时可设为 `127.0.0.1` | `0.0.0.0` |

### 已经有镜像：用 `docker run` 部署

```sh
docker build -t pymoroost:0.1.1-stable .
docker volume create pymoroost-data
docker run -d --name pymoroost --restart unless-stopped \
  -p 8765:8765 \
  --mount type=bind,src=/srv/pymo-games,dst=/games,readonly \
  --mount type=volume,src=pymoroost-data,dst=/data \
  pymoroost:0.1.1-stable
```

`docker run` 和 Compose 是两种替代方式，不要让两者同时占用同一端口。示例中的独立卷与 Compose 默认创建的项目卷不是同一个；迁移时务必核对卷名。

## 数据、备份与更新

`/games` 不写入。`/data` 是需要持久化的目录：`saves/` 为游戏存档，`fonts/` 为上传字体，`appearance/` 为封面和配色，设置文件也在这里。`cache/` 中的视频可重新生成。**备份时先停止服务，备份整个 `/data`，并妥善保管其中的访问策略文件。** 游戏身份按文件夹名称生成，重命名游戏目录会改变存档关联。

```sh
docker compose ps
docker compose logs --tail=100 pymoroost
docker compose stop
# 完成备份后：
docker compose start
# 更新源码后重新构建；沿用原目录、Compose 项目名及数据卷：
docker compose up -d --build --wait
```

普通 `docker compose down` 保留命名卷。**不要使用 `docker compose down -v` 清理正式部署，否则会删除存档卷。**

## 飞牛 fnOS

本仓库提供 FPK 构建脚本，**不在 Git 中存放历史安装包**。目标为 x86-64、fnOS 1.2.1200 或更新版本。通过应用中心手动安装 `.fpk`，指定游戏根目录和网页端口，再从飞牛桌面启动。飞牛安装由 `docker-project` 管理，包含运行镜像，不必再手动部署上面的 Compose。

构建者在 Linux amd64 安装 Docker Compose 和飞牛官方 `fnpack` 后运行：

```sh
python3 tools/release.py --fnpack /path/to/fnpack
```

脚本先用临时目录验证 Compose、重建容器后的存档，再输出 `dist/stable/pymoroost-0.1.1-amd64.fpk` 及 SHA-256。另提供手动触发的 GitHub Actions 工作流，产物放在该次运行的 Artifacts。当前脚本生成**未签名的本地安装包**，不是飞牛应用中心上架包。

## 网络与常见问题

- **优先在局域网使用。** 飞牛远程访问建议用飞牛 Connect。不要将 HTTP 端口直接暴露到公网。若配置外网访问，使用有 HTTPS 的反向代理、保留原始 Host，并限制外部直连后端；免密访问意味着任何可连接者均能读写应用数据。
- **忘记密码时**，登录页有恢复说明：在 NAS 的游戏库根目录（`GAMES_DIR` 或飞牛安装时选择的文件夹）创建无扩展名的普通文件 `unlock`，然后通过局域网重新访问。应用会清除旧密码并关闭外网访问。手动删除 `unlock` 后才能重新启用外网访问、设置新密码。请只给受信任的用户授予游戏库根目录的写权限。
- **游戏库为空？** 检查挂载的是游戏的上一级目录，每款游戏下有 `gameconfig.txt`。检查 `docker compose logs`、文件权限及端口冲突，不建议用 `chmod 777`。
- **清除浏览器数据会丢档吗？** 已确认写回的进度在 NAS 上。浏览器本地的最近游玩记录和资源缓存可以丢失；未手动保存的剧情不等于已确认存档。
- **如何换字体、封面？** 在「设置 → 资源与字体」上传、选择字体；在游戏详情「外观」调整封面和主题色。请只上传自己有权使用的内容。

## 开发与引擎源码

| 路径 | 内容 |
| --- | --- |
| `app/` | Python 标准库 HTTP 服务、网页游戏库和播放器 |
| `engine/` | 对 CPyMO 的 WebAssembly 构建适配、异步读取和网页 UI 桥接 |
| `vendor/` | 固定版本的上游源码、浏览器运行时及来源说明 |
| `fnos/`, `tools/` | 飞牛包模板、图标与发布脚本 |
| `tests/` | 无商业游戏依赖的本地 API 测试 |

```sh
python3 -m unittest discover -s tests -v
# 可选：从固定源码重编引擎；需要 BuildKit、网络及较多构建时间
docker build -f Dockerfile.engine --output type=local,dest=build/runtime .
tar -czf vendor/web-runtime.tar.gz -C build/runtime cpymo.js cpymo.wasm
```

镜像提供 `/source.tar.gz`，包含本版本应用、引擎适配、上游源码和构建说明。当前版本可在「设置 → 关于」查看，应用图标由项目维护者提供。

## 许可证与致谢

pymoroost 的项目代码采用 **GNU AGPL v3.0**，见 [LICENSE](LICENSE)。引擎基于 [CPyMO](https://github.com/Strrationalism/CPyMO)，上游组件保留各自的版权和许可证；具体版本与依赖见 [THIRD_PARTY.md](THIRD_PARTY.md)。项目许可不授予商业游戏、字体或用户上传素材的分发权。
