# RM-Hotfix

将 RoboMaster 中文规则手册解析为可检索、可追溯的 JSON，并将公开规则答疑作为独立注释关联到原文。当前固定版本为 RMUC、RMUL 2027 比赛规则手册和共用的机器人制作规范手册 V1.0.0，共 303 页、299 个目录节点、271 个编号条款。

[服务器到前端的发布流程](docs/workflow.md) · [手册数据格式](docs/book-format.md) · [采集和更新](docs/collection.md) · [手册 Schema](schemas/book-v1.schema.json) · [答疑 Schema](schemas/qa-v1.schema.json)

## 本地重建

需要 Git LFS、Python 3.12 和 Poppler 提供的 `pdftohtml`。在仓库根目录执行以下命令。已下载 LFS 原件并安装依赖后，重建和测试可离线运行，无需 Node.js 或模型服务。

```sh
git lfs install --local
git lfs pull
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m rm_hotfix.build
python -m unittest
```

例如读取 RMUC 的 R31 条文和判罚。

```python
import json
from pathlib import Path

book = json.loads(Path("data/books/RMUC.json").read_bytes())
rule = book["rules"]["R31"]
print(rule["body"], rule["penalty"])
```

## 目录与版本管理

| 路径 | 用途 | 纳入 Git |
| --- | --- | --- |
| `rm_hotfix/` | 轻流答疑、手册下载、PDF 版面提取、结构解析与构建入口 | 是 |
| `schemas/` | 版本化 JSON Schema，供数据生产者和前端共用 | 是 |
| `data/manuals/2027/` | [固定清单](data/manuals/2027/manifest.json)与三份来源 PDF | 清单用 Git，PDF 用 LFS |
| `tests/` | 采集与全书完整性测试，含人工确认的答疑定位摘要 | 是 |
| `docs/` | 数据格式、采集、版本迁移说明 | 是 |
| `data/changes/2027/` | 经过校验的答疑关联，每条答疑一个 JSON | 是 |
| `data/qa/` | 答疑快照、历史版本和反馈图片 | 本地 |
| `data/books/` | 按手册输出的 JSON 和 `layout/` 原始文字片段 | 本地重建 |
| `data/assets/` | 前端静态数据、发布索引与原页 JPEG | 本地重建 |
| `.cache/geometry/` | 书签、表格线和图片坐标缓存 | 本地重建 |

后续前端计划独立放在 `apps/web/`，自行管理 Vite、依赖和构建流程。将 `data/assets/` 作为静态资源根目录，由 `data/index.json` 列出手册地址与有效变更。日常提交只需更新 `data/changes/2027/`，CI 可从 Git 和 LFS 中的输入重建前端数据。当前数据构建不依赖前端。

## 当前边界

- 正文、判罚、插图和复杂表格都保留原页坐标。跨页归属和表格单元格由版面推断，请对照原件核实关键数字与公式。
- 采集器可独立运行。线上 `latest.json` 与入库的 `manifest.json` 分离，避免上游发布新版时改变既有构建结果。
- 本项目为非官方整理。原始手册来自 [RoboMaster 资料中心](https://bbs.robomaster.com/wiki/20204847)，答疑来自[公开面板](https://qingflow.com/appView/g79clgn1kk02/shareView/g79clh9dkk02)。代码尚未指定开源许可证，官方材料与第三方内容的权利归各自权利人。公开发布前请分别确认代码许可和资料再分发范围。
