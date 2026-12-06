# iOS Builder

一个用于构建与测试多款 iOS 应用的通用 GitHub Actions 构建器。

本仓库只保存通用构建工作流与使用说明，不保存任何应用源码。工作流从目标私有源仓库读取代码，在 GitHub macOS Runner 上准备工程、按需执行测试、编译未签名 IPA，并将最终产物发布到对应私有源仓库的 Release。

> Public builder · Multi-repo environments · Private source · Private release

## 构建流程

```text
手动触发 Workflow（指定 target 环境）
        ↓
读取对应环境中的私有源仓库与配置
        ↓
按需安装依赖并准备工程（支持 XcodeGen / Flutter / 已有工程）
        ↓
按需执行测试（自定义测试命令 / ci/test.sh / Flutter / xcodebuild test）
        ↓
xcodebuild archive → 打包未签名 IPA
        ↓
发布到目标私有源仓库 Release
```

工作流仅支持 `workflow_dispatch`，不会因公开仓库的 Pull Request 自动执行，也不会把私有源码或 IPA 上传到本仓库。

## 多仓库配置

1. 在 **Settings → Secrets and variables → Actions** 中配置通用的访问令牌（所有环境共用）：

| Secret | 用途 | 最低权限 |
|---|---|---|
| `PRIVATE_REPO_TOKEN` | 读取私有源码、创建 Release 并上传 IPA | 授权目标私有仓库 `Contents: Read and write` |

> 如需严格分离读写权限，也可分别配置 `PRIVATE_REPO_READ_TOKEN`（`Contents: Read-only`）与 `PRIVATE_REPO_WRITE_TOKEN`（`Contents: Read and write`）。

2. 在 **Settings → Environments** 中，为每个目标私有仓库创建一个环境（例如 `default`、`app-2`），并在对应 **Environment secrets** 中配置：

| Secret | 用途 |
|---|---|
| `SOURCE_REPOSITORY` | 私有源仓库的 `owner/repository` |
| `SOURCE_PROJECT` | Xcode 工程或工作区文件名（如 `App.xcodeproj` / `App.xcworkspace`） |
| `SOURCE_SCHEME` | Xcode Scheme 名称，同时用于产物前缀 |

在对应 Environment 的 **Environment variables** 中可按需配置以下可选变量：

| Variable | 默认值 | 说明 |
|---|---|---|
| `APP_NAME` | `SOURCE_SCHEME` | 覆盖输出 IPA 文件名与 Release 前缀（适合 Scheme 为 `Runner` 的工程） |
| `DEFAULT_SOURCE_REF` | `main` | 触发时未填写 `source_ref` 的默认拉取分支 |
| `XCODE_DEVELOPER_DIR` | `/Applications/Xcode_26.3.app/Contents/Developer` | 指定 Xcode 路径；不存在时自动回退 Runner 默认 Xcode |
| `BREW_PACKAGES` | 自动检测 | 额外需要安装的 Homebrew 工具（空格分隔）；已自动检测 `project.yml`（`xcodegen`）与 `CMakeLists.txt`（`cmake`） |
| `CI_TEST_COMMAND` | 自动检测 | 自定义测试命令；未设置时优先执行源仓库 `ci/test.sh`，否则回退标准 `xcodebuild test` |
| `CI_SMOKE_COMMAND` | 无 | 开启 `run_smoke_tests` 时执行的冒烟命令；未设置时尝试执行源仓库 `ci/smoke.sh` |
| `DEFAULT_TEST_SCOPE` | `ui` | 传给自定义测试脚本的默认 `TEST_SCOPE` / `REGRESSION_SCOPE` |
| `DEFAULT_SMOKE_FILTER` | 空 | 未填写 `test_filter` 时传给冒烟脚本的默认过滤参数 |

建议使用 GitHub Fine-grained Personal Access Token，且为每个私有仓库分别签发仅授权单个仓库的 Token。不要把 Token 或私有仓库标识写入 YAML、源码、README 或提交记录。

## 私有源仓库适配约定

私有源仓库只需满足任意一种常见 iOS 工程形态即可直接接入：

- **工程生成**：根目录有 `project.yml` 时自动运行 `xcodegen generate`；有 `pubspec.yaml` 时自动配置 Flutter 并执行 `flutter pub get` 与 iOS 工程准备（含 `pod install`）；若存在 `ci/prepare.sh` 则优先执行；若仓库已包含 `.xcodeproj` / `.xcworkspace` 也可直接编译。
- **版本号读取**：优先读取 `project.yml` 中的 `MARKETING_VERSION` 或 `pubspec.yaml` 中的 `version`，未提供时自动通过 `xcodebuild -showBuildSettings` 获取；支持语义化版本及通道后缀（如 `1.2.3`、`1.2.3-A`）。
- **测试接入**：
  - 标准原生项目开启 `run_tests` 后会自动选取最新可用 iPhone 模拟器执行 `xcodebuild test`（支持通过 `test_filter` 传入 `-only-testing` 目标）。
  - Flutter 项目开启 `run_tests` 后会自动执行 `flutter analyze`（存在 `test/` 目录时同步执行 `flutter test`）。
  - 如私有项目有分级测试或特殊测试脚本，只需在私有仓中提供 `ci/test.sh`（或在该仓库对应的 Environment Variables 中设置 `CI_TEST_COMMAND`），并将测试结果写入 `$CI_ARTIFACTS_DIR` 即可。

## 如何构建与测试

1. 打开本仓库的 **Actions → Build**，点击 **Run workflow**。
2. 填写目标配置：
   - `target`：填入对应的 GitHub Environment 名称（默认 `default`）。
   - `source_ref`：留空则使用该环境配置的 `DEFAULT_SOURCE_REF`（否则为 `main`），也可填入分支、Tag 或 commit SHA。
   - `run_tests` / `build_artifact`：可分别独立执行“只测不出包”或“只编译出包”，也可同时勾选。
3. 等待流程完成：出包任务可在对应私有源仓库的 **Releases** 下载未签名 IPA，测试任务可在本次 Actions 运行页下载 `Test-Results-<target>` 诊断产物。

## 产物命名与并发规则

版本号与构建编号按“目标仓库 + 应用版本”独立递增，仅统计目标仓库中同版本、非草稿且包含完整 IPA 的正式 Release（新版本从 `1` 开始，支持 `1.2.3-A` 这类后缀版本）。编译失败、上传失败及纯测试不占号。

```text
Release tag: v<MARKETING_VERSION>-<BUILD_NUMBER>
IPA:         <SOURCE_SCHEME>-v<MARKETING_VERSION>-<BUILD_NUMBER>.ipa
```

- 不同 `target` 之间拥有独立的发布并发锁，互不阻塞；同一个 `target` 的连续出包任务会按顺序排队，避免领取重复编号。
- 正式发布前先创建本次运行专属 `pending-build-*` 草稿，上传并核对 IPA 字节大小后再转为正式标签；可捕获的失败会自动清理草稿。
- 当前工作流关闭代码签名（`CODE_SIGNING_ALLOWED=NO`、`CODE_SIGNING_REQUIRED=NO`），产物为**未签名 IPA**，安装到设备前需按目标签名方案重签。

## Release 说明

如果目标私有源仓库根目录存在 `RELEASE_NOTES_ZH.md`（或 `RELEASE_NOTES.md`），构建时会优先作为本次 Release 的说明正文；未提供时，工作流会根据目标仓库最近的 Git 提交与变更文件自动整理基础摘要。

## 安全约束

- 源码仓库保持 Private；本仓库不保存业务源码，也不上传公开 Artifact 存放 IPA。
- `PRIVATE_REPO_TOKEN` 遵循最小仓库授权范围（或在各 Environment 中按需拆分只读与写入令牌）。
- 建议为本仓库 `main` 启用分支保护，所有工作流修改需经人工审核，防止工作流被篡改后滥用 Token。
- 不要在公开日志中打印 Secret、Token 或私有仓库标识。
