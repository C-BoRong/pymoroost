# 固定构建输入

`cpymo-src.tar.gz` 是裁剪后的 CPyMO SDL2 构建源码：保留 C 源文件、头文件、上游 README 与许可证，移除了其他平台宣传图片以及 stb 的演示、测试图像和工程。提交标识见 `../THIRD_PARTY.md`。

`web-runtime.tar.gz` 仅含 `cpymo.js` 和 `cpymo.wasm`，不包含游戏数据。默认 Docker 构建使用这一运行时；可用根目录的 `Dockerfile.engine` 重新编译。压缩包的哈希见 `SHA256SUMS`。
