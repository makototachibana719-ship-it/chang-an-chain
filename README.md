# 长安链训练营课程作业

本仓库整理“做的全队”的长安链训练营课程作业。按课程实验顺序收录九项非比赛作业，包括八次分项实验与一次**积分应用基础大作业**。每项作业按“报告、实验证据、课程资料、笔记、项目文件”归类；原始文件仍保留在本机原目录。

> 本仓库内的实验报告含个人联系信息，仓库应保持私有。`参赛级大作业/`、`交付准备/` 及其校园成长护照项目不在本仓库范围内。

| 序号 | 课程作业 | 内容与完成情况 |
| --- | --- | --- |
| 01 | [区块链浏览器](课程作业/01-区块链浏览器/) | 部署 ChainMaker Explorer v2.3.8，配置图表初始化与浏览器服务，验证页面访问。 |
| 02 | [部署与节点管理](课程作业/02-部署与节点管理/) | 命令行部署四节点长安链；分别使用内置和重签证书完成 Docker 部署，并以 CMC 验证合约调用。 |
| 03 | [智能合约与虚拟机](课程作业/03-智能合约与虚拟机/) | 在四节点链上部署官方 fact 存证合约及 Student 信息管理合约，验证增删改查与状态接口。 |
| 04 | [Go 智能合约开发](课程作业/04-Go智能合约开发/) | 编写按姓名与学号存取年龄的 Go 合约，完成打包、部署、写入和查询。 |
| 05 | [Go SDK 应用](课程作业/05-Go-SDK应用/) | 用 Go SDK 连接四节点证书链、部署年龄合约、订阅区块并验证交易查询。 |
| 06 | [共识与存储](课程作业/06-共识与存储/) | 对照 TBFT、Raft 的运行表现，并测试 LevelDB 与 BadgerDB 的耗时、空间和资源占用。 |
| 07 | [P2P 与安全通信](课程作业/07-P2P与安全通信/) | 验证标准 TLS 组网、节点准入和退出，以及国密证书与 P2P 握手。 |
| 08 | [跨链技术](课程作业/08-跨链技术/) | 部署 ChainBridge-TCIP 中继链、两条业务链与网关，核对跨链资产转移。 |
| 09 | [积分应用基础大作业](课程作业/09-积分应用基础大作业/) | 基于长安链开发校园积分应用：铸造、转账、余额查询、身份与权限验证。此项是课程基础大作业，属于本仓库范围。 |

## 项目如何衔接

这里的编号按课程实验推进，不代表九项作业共用一个账本。**02 建立的四节点证书链 `chain1` 是 03、04、05 和 09 的共同基础**：03 在其上部署 fact 与 Student 合约；04 写入年龄记录；05 先复查该记录，再通过 Go SDK 部署新的年龄合约并订阅区块；09 重新检查原链和年龄记录，然后部署独立的积分合约、连接网页。09 的积分合约与 04/05 的年龄合约不是同一个合约。

```mermaid
flowchart LR
    N02["02 四节点证书链 chain1"] --> N03["03 fact / Student 合约"]
    N03 --> N04["04 年龄合约与记录"]
    N04 --> N05["05 Go SDK：复查、重部署、订阅"]
    N02 --> N09["09 积分合约 + CMC + Flask"]
    N04 -.->|旧记录复查| N09
    N01["01 浏览器：独立配置"]
    N06["06 TBFT / Raft / 存储：另建账本"]
    N07["07 P2P / 国密：另建账本"]
    N08["08 TCIP：中继链 + 两条业务链"]
```

| 作业 | 实验环境和与前序作业的关系 |
| --- | --- |
| 01 | 浏览器与图表服务均为 v2.3.8，配置示例使用 `zuodequandui-chain1`；它不是后续证书链 `chain1` 的账本备份。 |
| 02–05 | 在 `~/zuodequandui-lab/0929-chainmaker/` 一带连续实验，`chain1` 的四个节点、证书与 CMC 配置被后续课时复用。05 的客户端使用应用 Go SDK v2.3.2，而链和合约实验以 v2.3.4 为主。 |
| 06 | 在 `1022-consensus-storage/` 建独立实验轮次，分别比较 TBFT/LevelDB、Raft/LevelDB、TBFT/BadgerDB；虽然链名也可为 `chain1`，不能与 02 的账本数据混用。 |
| 07 | 在 `1027-p2p/` 独立部署四节点 TLS 链，测试第五节点加入和国密配置；配置文件引用该实验自己的证书路径。 |
| 08 | 在 `1029-tcip/` 部署中继链 `chain1` 与业务链 `chain2`、`chain3`，跨链网关负责转发和确认；其 `chain1` 也不等同于 02 的旧账本。 |
| 09 | `final-points/` 沿用 02 的四节点证书链；积分合约、CMC 调用层和 Flask 网页分属三个层次。 |

06、07 与 02 的节点曾使用相同的 P2P/RPC 端口。切换实验时应先停用当前实验的节点，再启动另一套环境，避免把同名 `chain1` 误认为同一条链。

## 实验环境

下列版本来自实验报告和本仓库依赖文件，是**当时使用的环境记录**；并非对其他版本的兼容性承诺。新机器应先按对应的 `课程资料/` 指导书准备官方源码、镜像和证书工具，本仓库不提供完整 ChainMaker 发行包。

| 组件 | 课程中使用的版本或方式 | 用途 |
| --- | --- | --- |
| 宿主与系统 | VMware Workstation、Ubuntu 22.04 | 运行链节点、CMC、合约开发与 Python 应用 |
| 基础工具 | Go 1.18.10、GCC 11.4.0、Git 2.34.1、7-Zip | 编译 Go 工程、准备合约包；版本为报告记录 |
| 长安链 | `chainmaker-go` 与 `chainmaker-cryptogen` v2.3.4、CMC、Docker Go 运行时 | 02–07、09 的节点、证书、合约部署与查询；08 另需 TCIP 配套组件 |
| 容器 | Docker、Docker Compose | 四节点 Docker 链和合约运行环境；各课时报告中的 Docker 版本可能不同 |
| 浏览器 | ChainMaker Explorer 与 `dquery-backend` v2.3.8 | 01 浏览器和图表初始化实验 |
| Go 模块 | 合约 SDK v2.3.4；应用 SDK v2.3.2 | 版本以各项目 `go.mod` 为准，`go.sum` 记录模块校验值 |
| Python | Python 3、Flask 3.1.1、Werkzeug 3.1.9；06 报告记录 PyYAML 5.4.1 | 09 积分网页及 06 共识/存储测量脚本 |
| 专项工具 | OpenSSL、TShark、TCIP relayer 与网关 | 07 证书/握手观察及 08 跨链实验 |

### 原虚拟机目录与端口

- 主要工作根目录为 `~/zuodequandui-lab/`。02–05 共用 `0929-chainmaker/`；06、07、08 各有独立目录；09 的应用位于 `final-points/`。本仓库的 `项目文件/` 仅保存各课时挑出的源码和配置，目录结构不等于完整虚拟机工作目录。
- 四节点实验常用 P2P `11301–11304`、RPC `12301–12304`；05 的 Go 客户端按节点编号连接 RPC 端口。08 的中继网关在报告中使用 `127.0.0.1:19999`。09 的 Flask 程序默认监听 `0.0.0.0:5000`，应在隔离的实验网络中运行。
- 私钥、证书、CMC 的真实 SDK 配置、账本数据库、容器数据和网页登录密码文件均不在仓库内。拿到源码后需要从原虚拟机环境恢复这些运行依赖，不能用 07 的配置路径直接连接 02 的链。

### 关键配置与启动入口

| 作业 | 配置和入口 | 需要本地准备的内容 |
| --- | --- | --- |
| 01 | [`config.example.yml`](课程作业/01-区块链浏览器/项目文件/chainmaker-explorer/docker/cm_explorer_server/config.example.yml)、[`init_chat_dquery.example.sh`](课程作业/01-区块链浏览器/项目文件/dquery-backend/scripts/init_chat_dquery.example.sh) | 复制示例到对应官方源码目录，填入本地数据库/后台凭据；脚本运行前设置 `ADMIN_PASSWORD`。示例中的敏感字段已清空。 |
| 02 | `项目文件/chainmaker-go/scripts/docker/` | 官方 `chainmaker-go`、证书生成工具、构建包与 Docker 环境；归档的六个文件只是实验使用的 Compose/启动片段。 |
| 03–04 | `student-contract-1009/`、`age-contract-1013/` | Go 1.18、合约 SDK v2.3.4、Docker Go 合约运行时及 02 的 CMC/证书链；官方 fact 合约未重复收录。 |
| 05 | `go-sdk-1015/main.go`，命令为 `check`、`deploy`、`write`、`sub` | 02 的四节点链、`CRYPTO_DIR`、`CM_RPC_HOST`、`CM_TLS_NAME`；部署时还需 `PACKAGE_PATH`。`check` 还会读取当前 CMC 目录下的 `./testdata/sdk_config.yml`。 |
| 06 | `lab1022.py`，入口为 `up <case>`、`base`、`bench`、`fault`、`down` | `CM_WORK` 指向独立的 1022 工作目录，`OLD` 指向原 0929 工程以读取 CMC 配置；还需 PyYAML 和完整链源码。脚本会启停节点并管理构建目录，使用前要处理与原链的端口冲突。 |
| 07 | `config-examples/*.example.yml` | 仅作标准 TLS、第五节点与组织配置的参考；重新配置实际证书路径和凭据后才可使用。 |
| 08 | `tcip-samples/.../bc4.yml` | 完整 TCIP relayer、业务网关、中继链和两条业务链；单份链配置不能单独完成跨链实验。 |
| 09 | `final-points/contract/`、`chain.py`、`app.py` | 02 的链与 CMC、已部署的积分合约、三套不同账户 SDK 配置，以及本地 `settings.json` 和网页登录密码。 |

05 的 `main.go` 在 `check` 模式下读取 CMC 工作目录中的相对路径，因此应先在其模块目录编译客户端，再切换到原 CMC 目录运行。环境变量的含义如下；路径请换成当前虚拟机中的实际位置：

```bash
export CRYPTO_DIR="$HOME/zuodequandui-lab/0929-chainmaker/chainmaker-go/build/crypto-config"
export CM_RPC_HOST="127.0.0.1"
export CM_TLS_NAME="chainmaker.org"  # 以实际节点证书的 TLS 主机名为准
# 仅在 deploy 时设置 PACKAGE_PATH，指向本次编译的年龄合约 .7z 包
```

09 的应用按 `浏览器 → Flask app.py → chain.py → CMC → chain1 → 积分合约` 调用。先将 [`settings.example.json`](课程作业/09-积分应用基础大作业/项目文件/final-points/settings.example.json) 复制为本地 `settings.json`，把 `cmc_dir` 改为实际 CMC 路径；`contract` 应与链上部署名 `jifen_zuodequandui_final` 一致。在 `config/` 下分别准备 `admin.yml`、`alice.yml`、`bob.yml`，三者必须对应不同链上身份，且引用真实证书。然后在原虚拟机的应用目录中运行：

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
mkdir -p results
python app.py init   # 交互设置三个网页密码，生成本地 users.json
python app.py        # 启动网页；运行前需确保节点、CMC 和积分合约可用
```

新加的 `requirements.txt` 只列出网页源码直接使用的最小 Python 依赖。原 `requirements-lock.txt` 是虚拟机的完整 `pip freeze` 快照，混有与积分网页无关的系统/ROS 包，不建议直接用它重建网页环境。`settings.json`、`config/`、`users.json` 和 `results/` 只保留在本地，已加入忽略规则。

## 目录说明

```text
课程作业/<序号-课程名称>/
├─ 报告/       提交版 PDF 与可编辑 DOCX
├─ 实验证据/   实验截图、回执和配套记录
├─ 课程资料/   对应实验指导书、课程讲座图片等
├─ 笔记/       课堂时间轴、讲稿或过程记录（有则收录）
└─ 项目文件/   从 VMware 导入的源码、脚本与脱敏配置示例
课程资料/     通用提交教程与实验报告模板
虚拟机项目/   虚拟机打包说明与导入审核记录
MANIFEST.sha256  已归档文件的 SHA-256 清单
```

已从 VMware 导出包导入 32 个工程文件，分别归入九项作业；另补充了 09 的无凭据配置示例和最小 Python 依赖清单。浏览器和 P2P 配置中的密码、密钥字段已清空并改为 `.example.yml`；浏览器初始化脚本改为 `.example.sh`，密码须从环境变量提供。导入范围和审核结果见 [导入记录](虚拟机项目/IMPORT_AUDIT.md)。仓库保留实验材料和核心工程文件，但不含运行所需证书、私钥、账本、容器数据、用户密码文件或第三方完整源码，不能直接在新机器上启动整套实验环境。

## 资料来源与整理原则

- 实验主题与成果以各次实验报告为准，课程顺序对应原本机目录 `0924` 至 `1029`，以及普通 `大作业`。
- 提交教程要求按课时目录提交并在本地留存原稿；本仓库沿用课时顺序，复制归档，不改动原稿。
- 实验指导书为课程提供的参考资料；实际完成内容以报告和实验证据为准。
- 不提交虚拟机证书私钥、账户凭据、链上账本数据、日志、编译产物或第三方源码仓库的大型副本。

## 校验

从 GitHub 新克隆仓库后，在仓库根目录运行 `sha256sum -c MANIFEST.sha256`（Linux/macOS）可核对文件。仓库将文本文件统一以 LF 换行检出；本机留存的原始作业文件可能使用其他换行格式。Windows 可用 PowerShell 对单个文件执行 `Get-FileHash -Algorithm SHA256 <路径>`。
