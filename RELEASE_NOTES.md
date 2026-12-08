# Agent Friction Log：编码代理的被动摩擦记录器 v1.0.0

一个零依赖的 Python CLI：用 `friction run` 代跑命令并把退出码、耗时、有界输出尾部写入 JSONL，再用 `friction report` 以确定性规则找出重复失败簇、结果抖动的命令、重试风暴、慢速离群与环境类失败（权限/命令缺失/超时），输出 Markdown 或 JSON。它不依赖代理自我报告，也不需要任何模型或网络，因此可以在任务结束后离线重放并审计一次代理会话到底卡在哪里。

## Highlights

- 代跑并记录：friction run -- <cmd> 透传输出与退出码，写入带签名的 JSONL 事件
- 有界捕获与默认脱敏：每条事件只存尾部（默认 4 KiB/流），常见密钥形态在落盘前替换为 [REDACTED]
- 五类确定性摩擦检测：重复失败簇、抖动命令、重试风暴、慢速离群、环境类失败
- 双格式报告：friction report 输出稳定排序的 Markdown 或 JSON，可对历史事件离线重放

## Quality gates

- `python -m pytest -q -p no:cacheprovider`: **pass**
- Round 1 `correctness`: **pass**
- Round 2 `security-product`: **fail**
- Round 2 `security-product`: **pass**
- Round 3 `release-gate`: **pass**

- Full report: [REPORT.md](REPORT.md)


## Notes

This release was planned, built, and reviewed by LittleTree using a single locked model. The project is provided as-is under the repository license. See REPORT.md for sources, limitations, and the review trail.
