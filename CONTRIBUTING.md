# 贡献指南

## 帮忙核实答疑

在「异常答疑 → 本站待核实」里选一道题，展开原问和官方答复，按编号核对[轻流公示](https://qingflow.com/appView/g79clgn1kk02/shareView/g79clh9dkk02)和[官方资料中心](https://bbs.robomaster.com/wiki/20204847)。只提供核实依据也可以提交 PR，无需本地构建或调用模型。

1. 先搜索[已有 PR](https://github.com/starwey604/RM-Hotfix/pulls)，避免重复。点击条目右侧「提交 PR」，在 GitHub 新建核实说明。也可以在自己的分支新建 `contributions/2027/qa-184.md`，把 184 换成对应编号。已有同名文件时请补充原文件。
2. 填写下面四项。只确认了部分问点也可以，写清哪些仍有疑问。
3. 将修改提交到新分支，向 `starwey604/RM-Hotfix` 的 `main` 发起 Pull Request。标题可用「核实答疑 184 · 可见光通信 LED 的照度要求」。维护者会核对引文和适用范围，再决定是否纳入手册。

```md
# 2027 赛季答疑 #184 核实建议

- 赛项与适用条件
- 官方来源、手册版本、印刷页码或条号
- 可核对的原文或图号
- 建议结论与仍需确认的问题
```

请区分提问者假设和官方结论。若新旧答复有出入，请同时列出两处来源和时间。涉及图片时标明提问或答复侧、图号和关键位置。不要上传私有快照、个人信息、带签名的图片链接、密钥或模型日志。

## 改动数据或代码

- 修改正式答疑时，按[复核指南](docs/review.md)核对手册位置、答复引文、收录清单和事件。仅提交核实建议时无需改动正式数据。
- 按 [README](README.md#本地重建) 准备环境。修改数据或 Python 代码后运行 `python -m unittest` 和 `python -m rm_hotfix.publish --check`。持有对应快照时，校验命令可加 `--qa data/qa/latest.json`。
- 修改阅读器时，重建数据后运行 `pnpm --dir apps/web build` 和 `pnpm --dir apps/web test`。在 PR 中附复现步骤和测试结果，界面改动可附截图。
