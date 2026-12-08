# 第三方组件

- **CPyMO**：Strrationalism/CPyMO，提交 `5a746bc72a4a8c127e0aee7deb20bf415c385ae2`。上游许可证 GNU AGPL v3 位于源码包的 `LICENSE`，根目录也提供相同许可证文本。本项目的适配以 `engine/build.py` 和同目录的 C/JS 源文件提供。
- **stb**：nothings/stb，提交 `af1a5bc352164740c1cc1354942b1c6b72eacb8a`。保留源码头部和 `stb/LICENSE` 中的许可选择。
- **endianness.h**：rofl0r/endianness.h，提交 `7fc56770cb93ed16fee25d3b45e65e49b5e443e8`。保留头文件中的声明及上游 README。
- **WASM 构建工具和运行库**：Emscripten 3.1.64，以及该工具链的 SDL2、SDL2_mixer、MP3 和 Ogg 解码依赖。构建入口为 `Dockerfile.engine`，具体选项见 `engine/build.py`。
- **容器组件**：Alpine Linux、Python 3、FFmpeg、文泉驿正黑，来自 Alpine 包仓库，适用各自许可证；它们不是本项目原创代码。

项目不附带可游玩的游戏包或用户存档。应用图标由项目维护者提供，网页及飞牛图标均由根目录的 `icon.png` 生成。
