# 参与开发

纯前置库：只提供机制，不做业务。动手前先看 [docs/design-contracts.md](docs/design-contracts.md)。

## 构建环境

- Visual Studio 2022（MSVC 19.44+）
- xmake 2.9+
- BedrockProtocol 的 `install/` 目录（自行构建，不在本仓库）

```powershell
$env:HOLO_PROTOCOL_DIR = 'D:\deps\BedrockProtocol\install'   # 协议库
$env:HOLO_REPO_DIR     = "$env:LOCALAPPDATA\.xmake\repositories\liteldev-repo"  # 可选
```

```powershell
xmake f -c --holo_werror=y -y
xmake build -y
```

## 提交前

```powershell
xmake f -c --holo_werror=y -y ; xmake build -y      # 零警告
cd tests ; .\check-trade-offers.bat                 # 其余见 tests/README.md
python tools/abi_tool.py check
clang-format -i <改过的文件>
```

## 提交粒度

一次提交只做一件事，能单独 review、单独 revert。

单独成提交：
- 纯格式化、改名、文件搬移（不夹带逻辑）
- 生成产物（abi 基线、schema 快照）与产生它的代码
- 版本号与 changelog（发版提交）

第一行写做了什么，正文写为什么；涉及协议结论时贴证据来源。

## 代码约定

- 异常用标准 C++（`set_exceptions("cxx")`）。不要加 `/EHa`，会和它冲突。
- 只在类尾追加虚函数，中段插入会被 `abi_tool.py check` 挡下。
- `HOLOGLIB_API_VERSION` 只在正式发布新能力时推高。
- 正式产物不带日志；排障时 `xmake f --holo_diag=y`，发布前复位。
- 锁内不调游戏 API（发包、查玩家、取 level）。回环回调会自死锁。
- 修 bug 时先补一条会失败的对拍，再改实现。
- **严禁资源包**：不往库里放 RP/BP，不让库依赖或代发资源包；效果只能用协议包 + 客户端原生资源。

## 发版

1. 同步 `manifest.json`、`tooth.json` 和 `platform/endstone/pyproject.toml` 的发布版本（例如 `26.60.8`）。Lip 按 tag 对应提交里的 `tooth.json` 解析下载地址，只改 `main` 不会修复已发布的 tag。
2. 需要时推高 `HOLOGLIB_API_VERSION`。
3. 在 `docs/versions/changelog.md` 和英文版补条目，在 `docs/versions/api-version-matrix.md` 和英文版补行。
4. 运行 `python tools/check_tooth.py --tag v26.60.8`（替换为待发布 tag），通过后将同步版本的提交打上 `v<版本>` tag。
5. 通过 tag 工作流出包；若手工发布，先运行 `python tools/publish_release.py --check`。手工发布脚本会检查 ZIP 内的插件版本，并要求 GitHub 上的 tag 与本地已校验的 tag 指向同一个提交。
