# 虚拟机工程文件：打包与导入

已从虚拟机导出包审核并导入 32 个工程文件；详情见 [导入记录](IMPORT_AUDIT.md)。课程报告指出实验主要在 VMware Ubuntu 主机 `zuodequandui-vm` 的 `~/zuodequandui-lab/` 下完成。后续若补充文件，请继续避免上传整个虚拟机磁盘或整个 `chainmaker-go`、`chainmaker-explorer` 等第三方源码仓库。

## 工程位置对照

| 仓库作业 | 报告提到的虚拟机位置或内容 | 建议导入目录 |
| --- | --- | --- |
| 01 | `~/zuodequandui-lab/` 下的浏览器初始化、配置修改 | `课程作业/01-区块链浏览器/项目文件/` |
| 02 | `~/zuodequandui-lab/0929-chainmaker/` 下自编脚本与部署配置 | `课程作业/02-部署与节点管理/项目文件/` |
| 03 | `0929-chainmaker/student-contract-1009/` 与 fact 实验的自编文件 | `课程作业/03-智能合约与虚拟机/项目文件/` |
| 04 | `0929-chainmaker/age-contract-1013/` | `课程作业/04-Go智能合约开发/项目文件/` |
| 05 | `0929-chainmaker/` 下 Go SDK 实验工程 | `课程作业/05-Go-SDK应用/项目文件/` |
| 06 | `~/zuodequandui-lab/1022-consensus-storage/` 下自编脚本、配置和测量结果 | `课程作业/06-共识与存储/项目文件/` |
| 07 | `~/zuodequandui-lab/1027-p2p/` 下自编脚本和脱敏配置 | `课程作业/07-P2P与安全通信/项目文件/` |
| 08 | `~/zuodequandui-lab/1029-tcip/` 下自编脚本和脱敏配置 | `课程作业/08-跨链技术/项目文件/` |
| 09 | `~/zuodequandui-lab/final-points/` 的积分合约与网页应用 | `课程作业/09-积分应用基础大作业/项目文件/` |

位置依据报告整理；本次导入的文件已放在表内对应的 `项目文件/` 目录。若后续补充，以虚拟机实际目录为准。

## 你在 VMware Ubuntu 内执行

1. 启动 `zuodequandui-vm`，打开 Ubuntu 终端，先列出项目目录：

   ```bash
   find "$HOME/zuodequandui-lab" -maxdepth 3 -type d -print | sort
   ```

2. 建一个**仅收自编文件**的导出目录。把确实属于每次作业的 `.go`、`.py`、`.sh`、`go.mod`、`go.sum`、示例配置、测试结果等复制到相应编号目录。先导出位置明确的工程：

   ```bash
   set -eu
   lab="$HOME/zuodequandui-lab"
   export_dir="$HOME/chainmaker-coursework-export"
   mkdir -p "$export_dir/03" "$export_dir/04" "$export_dir/09"
   cp -a "$lab/0929-chainmaker/student-contract-1009/." "$export_dir/03/"
   cp -a "$lab/0929-chainmaker/age-contract-1013/." "$export_dir/04/"
   cp -a "$lab/final-points/." "$export_dir/09/"
   ```

   如果某个目录不存在，先跳过该条 `cp` 并根据第 1 步的列表核对名称。01、02、05、06、07、08 的自编文件按上表手工复制到 `01`、`02`、`05`、`06`、`07`、`08`，避免复制第三方完整仓库。

3. **在打包前检查并移除导出副本中的私钥、证书凭据、`.env`、真实账号配置、日志、账本数据库、可执行文件和压缩包。不要删除虚拟机原件。** 可先用下列命令列出需检查的文件：

   ```bash
   find "$export_dir" -type f \( -iname '*.key' -o -iname '*.pem' -o -iname '*.p12' -o -iname '*.pfx' -o -iname '.env*' -o -iname '*secret*' -o -iname '*token*' -o -iname '*password*' \) -print
   du -sh "$export_dir"
   ```

4. 确认导出副本内容后打包：

   ```bash
   tar -C "$HOME" -czf "$HOME/chainmaker-coursework-export.tar.gz" chainmaker-coursework-export
   sha256sum "$HOME/chainmaker-coursework-export.tar.gz"
   ```

5. 在 VMware 菜单启用共享文件夹，或通过拖放/共享盘，将 `chainmaker-coursework-export.tar.gz` 复制到 Windows 本机的 `D:\桌面\长安链\长安链-课程作业\虚拟机项目\待检查导入\`。该目录被 `.gitignore` 排除，不会意外上传。

若后续补充其他工程文件，将压缩包和第 4 步的 SHA-256 值交给我，以便再次审核、归档和更新校验清单。原始压缩包应留在本机，不直接提交 GitHub。
