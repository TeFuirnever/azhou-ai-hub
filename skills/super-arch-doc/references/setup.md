# Setup（外部依赖）

本 skill 的默认检查全部使用 Python 3 标准库（argparse / re / pathlib / hashlib / subprocess），无第三方依赖、无网络访问。

`new_doc.py` 以独占创建方式写入新文档，已有目标（包括符号链接）会被拒绝，不会替换。若写入中断，命令会报告可能留下部分文件；检查目标后再决定如何处理或重试。

四种 profile 都会在标题中使用指定名称。模板内部指向 Skill 自带文件的相对链接在新文档中改为注明包内位置的文字引用；外部链接保留。`verify_doc.py` 的确定性检查通过不代表文档内容已完成评审。

## 可选依赖

| 依赖 | 用于 | 最低版本 | 缺失时的边界 |
|---|---|---|---|
| `plantuml`（本地 CLI，含 Graphviz） | `verify_doc.py --plantuml-cli` 逐图渲染门 | 任意能跑 `-failfast2 -tpng` 的发行版 | 未检测到时输出 `HINT ... skipped` 并跳过渲染门；配平/链接等其余检查照跑。不在无该依赖的机器上宣称「已验证可渲染」 |

检测命令：`command -v plantuml`。安装由用户自行选择（brew install plantuml / apt install plantuml）；本 skill 不代装、不改系统配置。
