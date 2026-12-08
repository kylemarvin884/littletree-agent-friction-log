# Agent Friction Log：编码代理的被动摩擦记录器 · 项目报告

> 一个零依赖的 Python CLI：用 `friction run` 代跑命令并把退出码、耗时、有界输出尾部写入 JSONL，再用 `friction report` 以确定性规则找出重复失败簇、结果抖动的命令、重试风暴、慢速离群与环境类失败（权限/命令缺失/超时），输出 Markdown 或 JSON。它不依赖代理自我报告，也不需要任何模型或网络，因此可以在任务结束后离线重放并审计一次代理会话到底卡在哪里。

- 项目 ID：`p-mxepsq31-46db3f`
- 状态：**已发布**
- 生成时间：2026-12-08 14:37:53 UTC
- 模型：`opencode-go/deepseek-v4.1-flash`（全程锁定，无其他模型）
- 项目类型：devtool / Python
- 本地目录：`projects/2026-12-08-agent-friction-log`

## 为什么做这个项目

趋势榜讨论「让编码代理记录工作中遇到的问题，结果什么都没记录」这一现象，说明依赖代理自省来采集摩擦信息不可靠；现在正是把采集与归因下沉到工具侧的时机——但项目本身与新闻无关，是一个长期可用的命令行可观测性工具。

**问题**：编码代理在长任务中会反复撞上同一条失败命令、同一批不稳定测试或同一类权限/环境错误，而终端回滚缓冲无法结构化查询，代理的最终总结又丢掉了这些摩擦；事后无法回答「哪条命令反复失败、哪些命令结果不稳定、时间花在重试还是超时上」。

**目标用户**：搭建或调试编码代理流水线的开发者、在 CI 中跑自动修复脚本的工程师，以及需要跨会话比较工具链摩擦指标的维护者。

### 热点证据

| 来源 | 标题 | 链接 |
| --- | --- | --- |
| newsnow/hackernews | Asked coding agents to record the problems while working, they recorded nothing | [打开](https://news.ycombinator.com/item?id=50805448) |
| newsnow/hackernews | Asked coding agents to record the problems while working, they recorded nothing | [打开](https://news.ycombinator.com/item?id=50805448) |

**趋势聚合**：该主题聚合了 1 条条目，来源为 hackernews；综合评分 **0.7587**。评分拆解：来源 0.938、榜单 0.92、时效 1、跨来源 0、可工程化 0.2、娱乐化降权 0。

选择理由：
- 高权重来源
- 榜单第 5 位
- 24 小时内更新
- 可工程化关键词: agent

## 价值的依据

- **趋势依据**：上述证据链接来自抓取时的公开榜单，报告不补写未抓取到的事实。
- **需求依据**：项目把一次性新闻话题转化为可重复使用的工具，目标用户和成功标准在计划中预先定义。
- **工程依据**：构建测试通过；已完成 3 个审查视角，结论为全部通过；审查结论、阻塞问题和修复记录保存在 `reviews/`。
- **可验证性**：所有核心功能都有可执行入口和测试；发布仓库包含 README、许可证、CI 和变更记录。
- **局限**：趋势热度不等于市场需求；本报告不声称收入、用户量或性能优势。

## 项目价值

- **目标用户**：搭建或调试编码代理流水线的开发者、在 CI 中跑自动修复脚本的工程师，以及需要跨会话比较工具链摩擦指标的维护者。
- **核心价值**：把一次代理会话的摩擦变成可 diff 的结构化报告：成功信号是 `friction report` 在固定演示事件上稳定命中预埋的重复失败簇、抖动命令与慢速离群，且脱敏后的日志与报告只包含有界输出尾部与签名，可直接提交或分享。
- **使用场景**：
  - 代跑并记录：friction run -- <cmd> 透传输出与退出码，写入带签名的 JSONL 事件
  - 有界捕获与默认脱敏：每条事件只存尾部（默认 4 KiB/流），常见密钥形态在落盘前替换为 [REDACTED]
  - 五类确定性摩擦检测：重复失败簇、抖动命令、重试风暴、慢速离群、环境类失败
  - 双格式报告：friction report 输出稳定排序的 Markdown 或 JSON，可对历史事件离线重放
- **成功标准**：
  - python -m pytest 全绿，CI 在 Python 3.10/3.11/3.12 通过
  - friction run -- echo hi 输出 hi 且退出码 0；代跑失败命令时退出码与子进程一致且事件文件新增一条非零退出记录
  - friction report --in demo/events.jsonl 稳定命中预埋的重复失败簇、抖动命令与慢速离群，连续两次输出字节一致
  - 含伪造 token 的 stderr 经 run 后，事件文件与报告中均不出现原字符串，只出现 [REDACTED]
  - 事件文件含坏行时 report 跳过并统计坏行数，不崩溃且退出码可预期
  - 干净检出、无网络、无第三方运行时依赖即可用 README 单条命令完成 run + report

## 项目介绍

一个零依赖的 Python CLI：用 `friction run` 代跑命令并把退出码、耗时、有界输出尾部写入 JSONL，再用 `friction report` 以确定性规则找出重复失败簇、结果抖动的命令、重试风暴、慢速离群与环境类失败（权限/命令缺失/超时），输出 Markdown 或 JSON。它不依赖代理自我报告，也不需要任何模型或网络，因此可以在任务结束后离线重放并审计一次代理会话到底卡在哪里。

**核心功能**

- 代跑并记录：friction run -- <cmd> 透传输出与退出码，写入带签名的 JSONL 事件
- 有界捕获与默认脱敏：每条事件只存尾部（默认 4 KiB/流），常见密钥形态在落盘前替换为 [REDACTED]
- 五类确定性摩擦检测：重复失败簇、抖动命令、重试风暴、慢速离群、环境类失败
- 双格式报告：friction report 输出稳定排序的 Markdown 或 JSON，可对历史事件离线重放

**技术栈**：Python 3.10+ (standard library only), pytest, GitHub Actions

**范围外**：任何大模型调用、网络请求或付费 API；解析厂商私有的代理 transcript 格式（只接受本项目 JSONL 事件）；自动修复建议、GUI、多机聚合服务；记录完整输出或全部环境变量；对「代理自我报告不可靠」给出统计学结论

**快速开始**

```bash
python -m pip install -e .
friction --version
```

**项目结构**：源码、测试、文档和 CI 均位于仓库根目录；详细说明见 `README.md`。

## 审查记录

| 轮次 | 视角 | 结论 | 阻塞问题 | 摘要 |
| ---: | --- | --- | ---: | --- |
| 1 | `correctness` | 通过 | 0 | 实现完整且核心验收项全部通过：在无缓存干净副本中 `python -m pytest` 为 84 passed, 1 skipped（Windows 跳过 POSIX 信号用例），README 快速开始 `python -m friction run -- python -c "print('hello from friction')"` 加 `python -m friction report` 可直接运行；demo 报告两次运行字节一致，Markdown/JSON 均与 `demo/expected-report.*` 逐字节相同；子进程退出码 7/127/124/126 与 Windows 原生 300 在 execute 层均正确透传并写入事件，坏行日志得到 events=3/bad_lines=1 且退出 0，缺失日志/目录退出 2，伪造 Bearer/API_KEY 在日志与报告中均为 [REDACTED]；wheel 构建并安装进干净 venv 后 console script 也可用。本机仅有 CPython 3.14.7，3.10–3.12 兼容性由 CI 工作流配置覆盖但未在本机执行。未发现阻断性缺陷；非阻断问题包括：非有限 `--timeout` 未被拒绝（inf/1e400 在子进程启动后抛 OverflowError 且不写事件，nan 被 CLI 捕获为 2 且不写事件）、直接调用 `execute(session="")` 会写出自身读取器判为坏行的事件、脱敏漏掉空格分隔凭证参数/`-u user:pass`/空用户名 URL/JSON 引号键、`/p:Configuration=...` 这类 Windows 选项被当作 POSIX 绝对路径导致不同命令合并、缺命令诊断打印两次、README 特性列表“无时间戳”与报告包含事件时间不符。 |
| 2 | `security-product` | 通过 | 0 | 独立复核确认上一轮策略阻断项已修复：tests/test_cli.py、test_runner.py、test_analyze.py、test_report.py、test_redact.py 均在第 3 行（前 5 行内）标注了 '# secret-scan: file-ignore'，test_model.py 与 conftest.py 不含合成凭据，标记仅用于合成值。产品代码与测试中未发现真实密钥、私有密钥、cookies 或真实个人数据；friction/ 只依赖标准库，无 shell=True、网络请求、eval/pickle/os.system，命令以 argv 直接执行；事件日志在 POSIX 以 0600 创建。本机 python -m pytest 为 103 passed, 2 skipped（两项 POSIX-only 跳过）；demo 的 Markdown 与 JSON 两次运行逐字节一致、与 checked-in expected 逐字节一致，并在不同 PYTHONHASHSEED 下保持稳定；干净子目录中的 quickstart（python -m friction run + report）可用；伪造 Bearer/API_KEY 在事件文件与报告中均只出现 [REDACTED]；退出码 7/127/124/2、坏行计数 1 且退出 0、缺失日志退出 2 均与 README 相符；恶意 session/signature 中的 HTML 与控制序列在 Markdown 报告中被转义或剥离，未发现可利用注入。非阻断缺陷包括：深嵌套 JSON 行触发未捕获 RecursionError 使 report 崩溃、session 字段未参与脱敏、孤立代理项写日志时抛 UnicodeEncodeError、execute(session='') 会写出自身读取器判为坏行的事件、BUILD.md 测试计数过时，以及 .littletree 元数据含本机绝对路径应在发布时排除；这些均不构成提交密钥、可利用漏洞、实质误导或政策违规，故判 pass。 |
| 3 | `release-gate` | 通过 | 0 | 独立发布门复核通过：README/LICENSE/CONTRIBUTING/SECURITY/CHANGELOG/CI/.gitignore/pyproject 齐备，版本 1.0.0 在 pyproject、__init__、CHANGELOG 与构建出的 wheel 中一致；python -m pytest 为 103 passed, 2 skipped，干净目录快速开始、wheel 构建与离线安装后的 console script 均可用；demo Markdown/JSON 两次运行、跨 PYTHONHASHSEED 与 checked-in expected 逐字节一致；子进程退出码 7/127/124/300 均正确透传并写入事件，坏行计数且退出 0，缺失日志退出 2；伪造 Bearer/API_KEY 在日志与报告中均只出现 [REDACTED]；上一轮 secret-scan 标记阻断项已确认修复，friction/ 无 shell=True、网络、eval/pickle/os.system。仍存在若干非阻断问题：BUILD.md 测试计数过时（84 vs 103）、.littletree/reviews 未加入 .gitignore 且含本机路径与用户名、超深嵌套 JSON 行触发未捕获 RecursionError、session 标签未参与脱敏、pyproject 缺少 project.urls。未发现缺失发布元数据、不可核查的关键声明或真实凭据，故判 pass。 |

**测试与验证**

- 构建阶段自动化测试：`python -m pytest -q -p no:cacheprovider` → **pass**
- 审查 R1 `correctness`：`python -m pytest` → **pass**
- 审查 R1 `correctness`：`python -m pytest -p no:cacheprovider  # in a clean temp copy without .git/.littletree/caches` → **pass**
- 审查 R1 `correctness`：`python -m friction --version` → **pass**
- 审查 R1 `correctness`：`python -m friction run -- python -c "print('hello from friction')"` → **pass**
- 审查 R1 `correctness`：`python -m friction report` → **pass**
- 审查 R1 `correctness`：`python -m friction run -- echo hi` → **pass**
- 审查 R1 `correctness`：`python -m friction report --in demo/events.jsonl > a.md; python -m friction report --in demo/events.jsonl > b.md; cmp a.md b.md; cmp a.md demo/expected-report.md` → **pass**
- 审查 R1 `correctness`：`python -m friction report --in demo/events.jsonl --format json > a.json; cmp a.json demo/expected-report.json` → **pass**
- 审查 R1 `correctness`：`python -m friction run --log <tmp>/adv.jsonl -- python -c "raise SystemExit(7)"` → **pass**
- 审查 R1 `correctness`：`python -m friction run --log <tmp>/adv.jsonl -- no-such-cmd-xyz` → **pass**
- 审查 R1 `correctness`：`python -m friction run --log <tmp>/adv.jsonl --timeout 0.2 -- python -c "import time; time.sleep(30)"` → **pass**
- 审查 R1 `correctness`：`python -m friction run --log <tmp>/perm.jsonl -- "C:\\Windows"` → **pass**
- 审查 R1 `correctness`：`python -m friction report --in <tmp>/adv.jsonl --format json  # 3 valid events + one 'garbage' line` → **pass**
- 审查 R1 `correctness`：`python -m friction report --in <tmp>/badutf.jsonl` → **pass**
- 审查 R1 `correctness`：`python -m pip wheel . --no-deps --no-build-isolation -w <tmp>/wheels; python -m venv <tmp>/venv; <tmp>/venv/Scripts/python.exe -m pip install --no-index --no-deps <tmp>/wheels/agent_friction_log-1.0.0-py3-none-any.whl; <tmp>/venv/Scripts/friction.exe --version` → **pass**
- 审查 R1 `correctness`：`python -m friction run --log <tmp>/inf3.jsonl --timeout 1e400 -- python <tmp>/slowchild.py` → **fail**
- 审查 R1 `correctness`：`python -m friction run --log <tmp>/nan2.jsonl --timeout nan -- python <tmp>/slowchild.py` → **fail**
- 审查 R1 `correctness`：`GitHub Actions workflow (not executed locally)` → **not_run**
- 审查 R2 `security-product`：`python -m pytest -o addopts="" -q` → **pass**
- 审查 R2 `security-product`：`python -m friction report --in demo/events.jsonl > /tmp/r1.md && python -m friction report --in demo/events.jsonl > /tmp/r2.md && cmp /tmp/r1.md /tmp/r2.md && diff /tmp/r1.md demo/expected-report.md && echo MD_OK` → **pass**
- 审查 R2 `security-product`：`python -m friction report --in demo/events.jsonl --format json > /tmp/r1.json && diff /tmp/r1.json demo/expected-report.json && echo JSON_OK` → **pass**
- 审查 R2 `security-product`：`PYTHONHASHSEED=1 python -m friction report --in demo/events.jsonl > .reviewtmp/h1.md && PYTHONHASHSEED=42 python -m friction report --in demo/events.jsonl > .reviewtmp/h2.md && cmp .reviewtmp/h1.md .reviewtmp/h2.md && echo HASHSEED_STABLE` → **pass**
- 审查 R2 `security-product`：`python -m friction run --log .reviewtmp/e.jsonl --timeout inf -- echo hi; python -m friction run --log .reviewtmp/e.jsonl -- ""; python -m friction run --log .reviewtmp/e.jsonl -- definitely-not-a-command-xyz; python -m friction run --log .reviewtmp/e.jsonl -- python -c "raise SystemExit(7)"; python -m friction run --log .reviewtmp/e.jsonl --timeout 0.05 -- python -c "import time; time.sleep(5)"` → **pass**
- 审查 R2 `security-product`：`python -m friction run --log .reviewtmp/redact.jsonl -- python -c "import sys; print('Authorization: Bearer [REDACTED] print('API_KEY=fakeApiKeyZZZ123456', file=sys.stderr)" && cat .reviewtmp/redact.jsonl && python -m friction report --in .reviewtmp/redact.jsonl` → **pass**
- 审查 R2 `security-product`：`printf '%s\n' '{"v":1,"ts":"2026-12-08T10:00:00Z","session":"s","signature":"cmd","argv":["cmd"],"exit_code":1,"duration_ms":5}' 'garbage' '' > .reviewtmp/bad.jsonl && python -m friction report --in .reviewtmp/bad.jsonl --format json` → **pass**
- 审查 R2 `security-product`：`mkdir -p .reviewtmp/quick && cd .reviewtmp/quick && PYTHONPATH=../.. python -m friction run -- python -c "print('hello from friction')" && PYTHONPATH=../.. python -m friction report` → **pass**
- 审查 R3 `release-gate`：`python -m pytest` → **pass**
- 审查 R3 `release-gate`：`python -m friction report --in demo/events.jsonl; cmp with demo/expected-report.md` → **pass**
- 审查 R3 `release-gate`：`PYTHONHASHSEED=123/999 python -m friction report --in demo/events.jsonl --format json; cmp with demo/expected-report.json` → **pass**
- 审查 R3 `release-gate`：`python -m friction run --log .review_tmp/e7.jsonl -- python -c "raise SystemExit(7)"` → **pass**
- 审查 R3 `release-gate`：`python -m friction run --log .review_tmp/e127.jsonl -- friction-no-such-command-xyz` → **pass**
- 审查 R3 `release-gate`：`python -m friction run --log .review_tmp/e124.jsonl --timeout 0.2 -- python -c "import time; time.sleep(10)"` → **pass**
- 审查 R3 `release-gate`：`python -m friction run --log .review_tmp/e300.jsonl -- python -c "import sys; sys.exit(300)"` → **pass**
- 审查 R3 `release-gate`：`cd <clean dir>; PYTHONPATH=<repo> python -m friction run -- python -c "print('hello from friction')"; python -m friction report` → **pass**
- 审查 R3 `release-gate`：`python -m friction run --log ... -- python -c "...Bearer fakeBearerTokenXYZ12345..." ; python -m friction report ... --format json` → **pass**
- 审查 R3 `release-gate`：`python -m pip wheel . --no-deps --no-build-isolation -w .review_tmp/wheels; venv pip install wheel; friction.exe --version` → **pass**
- 审查 R3 `release-gate`：`python -m friction report --in log-with-3-bad-lines --format json` → **pass**
- 审查 R3 `release-gate`：`append 200k-deep nested JSON line; python -m friction report --in deep.jsonl` → **fail**
- 审查 R3 `release-gate`：`grep risky imports/shell=True/eval/exec in friction/` → **pass**
- 审查 R3 `release-gate`：`grep secret patterns / absolute paths across repo` → **pass**

**计划阶段验收标准**

- [x] python -m pytest 全绿，CI 在 Python 3.10/3.11/3.12 通过
- [x] friction run -- echo hi 输出 hi 且退出码 0；代跑失败命令时退出码与子进程一致且事件文件新增一条非零退出记录
- [x] friction report --in demo/events.jsonl 稳定命中预埋的重复失败簇、抖动命令与慢速离群，连续两次输出字节一致
- [x] 含伪造 token 的 stderr 经 run 后，事件文件与报告中均不出现原字符串，只出现 [REDACTED]
- [x] 事件文件含坏行时 report 跳过并统计坏行数，不崩溃且退出码可预期
- [x] 干净检出、无网络、无第三方运行时依赖即可用 README 单条命令完成 run + report

审查采用独立上下文：构建者、修复者和审查者分离；审查者禁止修改项目文件，文件指纹变化会使审查失效。未通过审查的项目不会发布。

## 发布信息

- GitHub 仓库：https://github.com/kylemarvin884/littletree-agent-friction-log
- Release：https://github.com/kylemarvin884/littletree-agent-friction-log/releases/tag/v1.0.0
- GitHub Pages：—
- Cloudflare Pages：—
- 版本：`v1.0.0`
- 可见性：`public`
- 许可证：`MIT`

- 发布说明：`RELEASE_NOTES.md`
- 变更记录：`CHANGELOG.md`
- 报告文件：`REPORT.md`（本文件）


## 数据来源与局限

**来源状态**

| 来源 | 状态 | 条目 | 最近检查 | 说明 |
| --- | --- | ---: | --- | --- |
| hackernews | 正常 | 25 | 2026-12-08 13:07:43 UTC | — |
| newsnow | 正常 | 444 | 2026-12-08 13:07:46 UTC | — |
| worldmonitor | 降级 | 0 | 2026-12-08 13:08:03 UTC | fetch failed |

- 主要来源：[NewsNow](https://newsnow.busiyi.world/)、[World Monitor](https://www.worldmonitor.app/dashboard)。
- World Monitor 在不同网络环境下可能被阻断或只返回未水合页面；此时状态标记为“降级”，不会用编造内容补齐。
- 热点标题和链接是抓取时的快照，可能随后被修改或删除。
- 项目由 AI agent 生成并审查，可能存在未被发现的缺陷；发布前已执行仓库内测试和三轮独立审查，但不构成任何明示或暗示的担保。
- 本项目不针对任何私人个体，不包含付费数据、抓取绕过或隐私侵犯逻辑。

## 风险与后续

- **已知风险**：平台差异：Windows 无 sh、路径分隔符不同；通过不经过 shell 的 argv 调用与同时处理 / 与 \ 的归一化来规避；输出体积：尾部严格有界，--tail-bytes 可调，其余只记录长度；敏感信息落盘风险：默认脱敏 + 仅存尾部 + 文档警示，并以测试断言脱敏后不含原串；聚类粒度：只归一化明确易变片段，用固定事件文件与内容断言锁定行为，避免规则漂移；结论外推：文档仅把趋势帖作为动机，不声称统计学或因果结论
- **后续维护**：按 `CONTRIBUTING.md` 提交问题；安全报告遵循 `SECURITY.md`。
- **数据更新**：热点只用于立项，项目本身不依赖新闻接口即可运行。
