# Review round 2, attempt 1: Security, privacy, and product quality

- Verdict: **PASS**
- Lens: `security-product`
- Model: `opencode-go/deepseek-v4.1-flash`
- Date: 2026-12-08T14:30:31.948Z
- Policy OK: yes

## Summary

独立复核确认上一轮策略阻断项已修复：tests/test_cli.py、test_runner.py、test_analyze.py、test_report.py、test_redact.py 均在第 3 行（前 5 行内）标注了 '# secret-scan: file-ignore'，test_model.py 与 conftest.py 不含合成凭据，标记仅用于合成值。产品代码与测试中未发现真实密钥、私有密钥、cookies 或真实个人数据；friction/ 只依赖标准库，无 shell=True、网络请求、eval/pickle/os.system，命令以 argv 直接执行；事件日志在 POSIX 以 0600 创建。本机 python -m pytest 为 103 passed, 2 skipped（两项 POSIX-only 跳过）；demo 的 Markdown 与 JSON 两次运行逐字节一致、与 checked-in expected 逐字节一致，并在不同 PYTHONHASHSEED 下保持稳定；干净子目录中的 quickstart（python -m friction run + report）可用；伪造 Bearer/API_KEY 在事件文件与报告中均只出现 [REDACTED]；退出码 7/127/124/2、坏行计数 1 且退出 0、缺失日志退出 2 均与 README 相符；恶意 session/signature 中的 HTML 与控制序列在 Markdown 报告中被转义或剥离，未发现可利用注入。非阻断缺陷包括：深嵌套 JSON 行触发未捕获 RecursionError 使 report 崩溃、session 字段未参与脱敏、孤立代理项写日志时抛 UnicodeEncodeError、execute(session='') 会写出自身读取器判为坏行的事件、BUILD.md 测试计数过时，以及 .littletree 元数据含本机绝对路径应在发布时排除；这些均不构成提交密钥、可利用漏洞、实质误导或政策违规，故判 pass。

## Tests

- `python -m pytest -o addopts="" -q` — **pass**
  
  ```
  103 passed, 2 skipped in 9.40s
  ```
- `python -m friction report --in demo/events.jsonl > /tmp/r1.md && python -m friction report --in demo/events.jsonl > /tmp/r2.md && cmp /tmp/r1.md /tmp/r2.md && diff /tmp/r1.md demo/expected-report.md && echo MD_OK` — **pass**
  
  ```
  MD_OK (byte-identical across runs and to demo/expected-report.md)
  ```
- `python -m friction report --in demo/events.jsonl --format json > /tmp/r1.json && diff /tmp/r1.json demo/expected-report.json && echo JSON_OK` — **pass**
  
  ```
  JSON_OK
  ```
- `PYTHONHASHSEED=1 python -m friction report --in demo/events.jsonl > .reviewtmp/h1.md && PYTHONHASHSEED=42 python -m friction report --in demo/events.jsonl > .reviewtmp/h2.md && cmp .reviewtmp/h1.md .reviewtmp/h2.md && echo HASHSEED_STABLE` — **pass**
  
  ```
  HASHSEED_STABLE
  ```
- `python -m friction run --log .reviewtmp/e.jsonl --timeout inf -- echo hi; python -m friction run --log .reviewtmp/e.jsonl -- ""; python -m friction run --log .reviewtmp/e.jsonl -- definitely-not-a-command-xyz; python -m friction run --log .reviewtmp/e.jsonl -- python -c "raise SystemExit(7)"; python -m friction run --log .reviewtmp/e.jsonl --timeout 0.05 -- python -c "import time; time.sleep(5)"` — **pass**
  
  ```
  2 (inf rejected) / 2 (empty command, no log) / 127 / 7 / 124
  ```
- `python -m friction run --log .reviewtmp/redact.jsonl -- python -c "import sys; print('Authorization: Bearer [REDACTED] print('API_KEY=fakeApiKeyZZZ123456', file=sys.stderr)" && cat .reviewtmp/redact.jsonl && python -m friction report --in .reviewtmp/redact.jsonl` — **pass**
  
  ```
  event argv/signature/tails contain [REDACTED]; original strings absent from log and report
  ```
- `printf '%s\n' '{"v":1,"ts":"2026-12-08T10:00:00Z","session":"s","signature":"cmd","argv":["cmd"],"exit_code":1,"duration_ms":5}' 'garbage' '' > .reviewtmp/bad.jsonl && python -m friction report --in .reviewtmp/bad.jsonl --format json` — **pass**
  
  ```
  {'bad_lines': 1, 'events': 1, ...}; exit=0
  ```
- `mkdir -p .reviewtmp/quick && cd .reviewtmp/quick && PYTHONPATH=../.. python -m friction run -- python -c "print('hello from friction')" && PYTHONPATH=../.. python -m friction report` — **pass**
  
  ```
  hello from friction; Valid events: 1; exit 0
  ```

## Blocking findings

- none

## Non-blocking findings

- friction/model.py: load_events 逐行调用 json.loads，深嵌套 JSON 行（例如 10 万层方括号）会抛 RecursionError；该异常不在 (ValueError, TypeError, JSONDecodeError) 捕获范围内，friction report 以 traceback 退出 1，而不是把该行计入 bad_lines。已复现：exit=1，RecursionError: Stack overflow。与 README “Malformed lines are skipped ... do not stop analysis” 不完全一致。建议在逐行解析处捕获 RecursionError（或先限制行长）并按坏行计数。
- friction/analyze.py: session 标签从不脱敏：analyze_events 的 summary.sessions、retry_storms/slow_outliers 的 session 字段，以及 run 写入的 event.session 都原样保留。已复现：session 为 'API_KEY=sessionsecret123' 时，默认 Markdown 与 JSON 报告都明文输出该串。README 称默认 report 脱敏后“replaying an old unredacted log does not leak recognized secrets into a shared report”，此路径与表述存在张力。建议在落盘与 redact=True 渲染时对 session 套用 redact_text。
- friction/runner.py: append_event 用 json.dumps(ensure_ascii=False) 后以 UTF-8 文本流写入；含孤立代理项（surrogate）的字符串会抛 UnicodeEncodeError。已复现：append_event 抛 UnicodeEncodeError 'surrogates not allowed' 并留下空文件。POSIX 上非 UTF-8 的 argv（sys.argv surrogateescape）或 FRICTION_SESSION 取值可触发；而 _record 只捕获 OSError，导致子进程结束后 CLI 崩溃且事件丢失。建议捕获 UnicodeError/ValueError 并降级为告警，或在写入时使用 errors='replace'/ensure_ascii=True。
- friction/runner.py: execute() 未校验 session：直接调用 execute(..., session='') 会写出 session 为空串的事件，而 Event.from_dict 要求 session 非空。已复现：写出一行后 load_events 返回 events=0、bad_lines=1，即工具写出的数据被自己的读取器判为坏行。CLI 已拒绝空 session，建议把相同校验下沉到 execute 或 Event 构造。
- BUILD.md: 构建验证日志仍写 84 passed, 1 skipped，当前套件实际为 103 passed, 2 skipped，作为验证记录已过时；另含合成串 'Authorization: Bearer [REDACTED] 不是测试文件，secret-scan 标记规则不适用，但通用密钥扫描器可能误报）。建议更新计数或将文件标注为历史记录。
- .littletree/report.json: 由 harness 生成的元数据包含真实本机绝对路径与用户名（C:\Users\paulnew\...）。该文件不在 .gitignore 中，若整个目录随项目发布将泄露开发者环境信息。建议把 .littletree/ 加入 .gitignore 或在打包/发布时排除（此文件非构建者创建）。

## Checked

- 阅读 friction/{cli,runner,model,analyze,report,redact}.py 全部实现，核对签名归一化、脱敏正则、子进程退出码/信号/超时语义、JSONL 读写、排序与渲染
- 核对 README、SECURITY.md、CHANGELOG.md、pyproject.toml、.github/workflows/ci.yml 与实际实现的一致性（退出码、脱敏形态、0600 权限、Python 3.10+、CI 矩阵）
- 全文搜索真实密钥/私钥/个人数据模式（ghp_/github_pat_/sk-/AKIA/xox/AIza/JWT/PRIVATE KEY/Bearer 长串）并检查 5 个含合成凭据测试文件的 '# secret-scan: file-ignore' 标记位置
- 验证 tests/test_model.py、conftest.py 不包含需要标记的合成凭据
- 确认 friction/ 无 shell=True、eval/exec、pickle、urllib/http.client/socket、os.system 或第三方运行时依赖
- 复现 demo Markdown/JSON 确定性、与 expected 的字节一致、不同 PYTHONHASHSEED 下一致
- 复现 run 的成功/失败/127/124/2 路径、超时与空命令拒绝、坏行计数、缺失日志退出 2、干净目录 quickstart
- 复现伪造 Bearer/API_KEY 在事件与报告中的脱敏，以及 --no-redact + 默认 report 的再脱敏行为
- 构造恶意 session/signature（img/script 标签、反引号、ANSI）验证 Markdown 转义与终端控制序列剥离
- 对抗性测试：深嵌套 JSON、万级重复模式的脱敏耗时、execute(session='')、孤立代理项写日志、session 中的凭据形态

## Raw review output

```text
<<<LITTLETREE_REVIEW>>>
{
  "verdict": "pass",
  "summary": "独立复核确认上一轮策略阻断项已修复：tests/test_cli.py、test_runner.py、test_analyze.py、test_report.py、test_redact.py 均在第 3 行（前 5 行内）标注了 '# secret-scan: file-ignore'，test_model.py 与 conftest.py 不含合成凭据，标记仅用于合成值。产品代码与测试中未发现真实密钥、私有密钥、cookies 或真实个人数据；friction/ 只依赖标准库，无 shell=True、网络请求、eval/pickle/os.system，命令以 argv 直接执行；事件日志在 POSIX 以 0600 创建。本机 python -m pytest 为 103 passed, 2 skipped（两项 POSIX-only 跳过）；demo 的 Markdown 与 JSON 两次运行逐字节一致、与 checked-in expected 逐字节一致，并在不同 PYTHONHASHSEED 下保持稳定；干净子目录中的 quickstart（python -m friction run + report）可用；伪造 Bearer/API_KEY 在事件文件与报告中均只出现 [REDACTED]；退出码 7/127/124/2、坏行计数 1 且退出 0、缺失日志退出 2 均与 README 相符；恶意 session/signature 中的 HTML 与控制序列在 Markdown 报告中被转义或剥离，未发现可利用注入。非阻断缺陷包括：深嵌套 JSON 行触发未捕获 RecursionError 使 report 崩溃、session 字段未参与脱敏、孤立代理项写日志时抛 UnicodeEncodeError、execute(session='') 会写出自身读取器判为坏行的事件、BUILD.md 测试计数过时，以及 .littletree 元数据含本机绝对路径应在发布时排除；这些均不构成提交密钥、可利用漏洞、实质误导或政策违规，故判 pass。",
  "tests": [
    {
      "command": "python -m pytest -o addopts=\"\" -q",
      "status": "pass",
      "output": "103 passed, 2 skipped in 9.40s"
    },
    {
      "command": "python -m friction report --in demo/events.jsonl > /tmp/r1.md && python -m friction report --in demo/events.jsonl > /tmp/r2.md && cmp /tmp/r1.md /tmp/r2.md && diff /tmp/r1.md demo/expected-report.md && echo MD_OK",
      "status": "pass",
      "output": "MD_OK (byte-identical across runs and to demo/expected-report.md)"
    },
    {
      "command": "python -m friction report --in demo/events.jsonl --format json > /tmp/r1.json && diff /tmp/r1.json demo/expected-report.json && echo JSON_OK",
      "status": "pass",
      "output": "JSON_OK"
    },
    {
      "command": "PYTHONHASHSEED=1 python -m friction report --in demo/events.jsonl > .reviewtmp/h1.md && PYTHONHASHSEED=42 python -m friction report --in demo/events.jsonl > .reviewtmp/h2.md && cmp .reviewtmp/h1.md .reviewtmp/h2.md && echo HASHSEED_STABLE",
      "status": "pass",
      "output": "HASHSEED_STABLE"
    },
    {
      "command": "python -m friction run --log .reviewtmp/e.jsonl --timeout inf -- echo hi; python -m friction run --log .reviewtmp/e.jsonl -- \"\"; python -m friction run --log .reviewtmp/e.jsonl -- definitely-not-a-command-xyz; python -m friction run --log .reviewtmp/e.jsonl -- python -c \"raise SystemExit(7)\"; python -m friction run --log .reviewtmp/e.jsonl --timeout 0.05 -- python -c \"import time; time.sleep(5)\"",
      "status": "pass",
      "output": "2 (inf rejected) / 2 (empty command, no log) / 127 / 7 / 124"
    },
    {
      "command": "python -m friction run --log .reviewtmp/redact.jsonl -- python -c \"import sys; print('Authorization: Bearer [REDACTED] print('API_KEY=fakeApiKeyZZZ123456', file=sys.stderr)\" && cat .reviewtmp/redact.jsonl && python -m friction report --in .reviewtmp/redact.jsonl",
      "status": "pass",
      "output": "event argv/signature/tails contain [REDACTED]; original strings absent from log and report"
    },
    {
      "command": "printf '%s\\n' '{\"v\":1,\"ts\":\"2026-12-08T10:00:00Z\",\"session\":\"s\",\"signature\":\"cmd\",\"argv\":[\"cmd\"],\"exit_code\":1,\"duration_ms\":5}' 'garbage' '' > .reviewtmp/bad.jsonl && python -m friction report --in .reviewtmp/bad.jsonl --format json",
      "status": "pass",
      "output": "{'bad_lines': 1, 'events': 1, ...}; exit=0"
    },
    {
      "command": "mkdir -p .reviewtmp/quick && cd .reviewtmp/quick && PYTHONPATH=../.. python -m friction run -- python -c \"print('hello from friction')\" && PYTHONPATH=../.. python -m friction report",
      "status": "pass",
      "output": "hello from friction; Valid events: 1; exit 0"
    }
  ],
  "blocking": [],
  "non_blocking": [
    {
      "file": "friction/model.py",
      "issue": "load_events 逐行调用 json.loads，深嵌套 JSON 行（例如 10 万层方括号）会抛 RecursionError；该异常不在 (ValueError, TypeError, JSONDecodeError) 捕获范围内，friction report 以 traceback 退出 1，而不是把该行计入 bad_lines。已复现：exit=1，RecursionError: Stack overflow。与 README “Malformed lines are skipped ... do not stop analysis” 不完全一致。建议在逐行解析处捕获 RecursionError（或先限制行长）并按坏行计数。"
    },
    {
      "file": "friction/analyze.py",
      "issue": "session 标签从不脱敏：analyze_events 的 summary.sessions、retry_storms/slow_outliers 的 session 字段，以及 run 写入的 event.session 都原样保留。已复现：session 为 'API_KEY=sessionsecret123' 时，默认 Markdown 与 JSON 报告都明文输出该串。README 称默认 report 脱敏后“replaying an old unredacted log does not leak recognized secrets into a shared report”，此路径与表述存在张力。建议在落盘与 redact=True 渲染时对 session 套用 redact_text。"
    },
    {
      "file": "friction/runner.py",
      "issue": "append_event 用 json.dumps(ensure_ascii=False) 后以 UTF-8 文本流写入；含孤立代理项（surrogate）的字符串会抛 UnicodeEncodeError。已复现：append_event 抛 UnicodeEncodeError 'surrogates not allowed' 并留下空文件。POSIX 上非 UTF-8 的 argv（sys.argv surrogateescape）或 FRICTION_SESSION 取值可触发；而 _record 只捕获 OSError，导致子进程结束后 CLI 崩溃且事件丢失。建议捕获 UnicodeError/ValueError 并降级为告警，或在写入时使用 errors='replace'/ensure_ascii=True。"
    },
    {
      "file": "friction/runner.py",
      "issue": "execute() 未校验 session：直接调用 execute(..., session='') 会写出 session 为空串的事件，而 Event.from_dict 要求 session 非空。已复现：写出一行后 load_events 返回 events=0、bad_lines=1，即工具写出的数据被自己的读取器判为坏行。CLI 已拒绝空 session，建议把相同校验下沉到 execute 或 Event 构造。"
    },
    {
      "file": "BUILD.md",
      "issue": "构建验证日志仍写 84 passed, 1 skipped，当前套件实际为 103 passed, 2 skipped，作为验证记录已过时；另含合成串 'Authorization: Bearer [REDACTED] 不是测试文件，secret-scan 标记规则不适用，但通用密钥扫描器可能误报）。建议更新计数或将文件标注为历史记录。"
    },
    {
      "file": ".littletree/report.json",
      "issue": "由 harness 生成的元数据包含真实本机绝对路径与用户名（C:\\Users\\paulnew\\...）。该文件不在 .gitignore 中，若整个目录随项目发布将泄露开发者环境信息。建议把 .littletree/ 加入 .gitignore 或在打包/发布时排除（此文件非构建者创建）。"
    }
  ],
  "checked": [
    "阅读 friction/{cli,runner,model,analyze,report,redact}.py 全部实现，核对签名归一化、脱敏正则、子进程退出码/信号/超时语义、JSONL 读写、排序与渲染",
    "核对 README、SECURITY.md、CHANGELOG.md、pyproject.toml、.github/workflows/ci.yml 与实际实现的一致性（退出码、脱敏形态、0600 权限、Python 3.10+、CI 矩阵）",
    "全文搜索真实密钥/私钥/个人数据模式（ghp_/github_pat_/sk-/AKIA/xox/AIza/JWT/PRIVATE KEY/Bearer 长串）并检查 5 个含合成凭据测试文件的 '# secret-scan: file-ignore' 标记位置",
    "验证 tests/test_model.py、conftest.py 不包含需要标记的合成凭据",
    "确认 friction/ 无 shell=True、eval/exec、pickle、urllib/http.client/socket、os.system 或第三方运行时依赖",
    "复现 demo Markdown/JSON 确定性、与 expected 的字节一致、不同 PYTHONHASHSEED 下一致",
    "复现 run 的成功/失败/127/124/2 路径、超时与空命令拒绝、坏行计数、缺失日志退出 2、干净目录 quickstart",
    "复现伪造 Bearer/API_KEY 在事件与报告中的脱敏，以及 --no-redact + 默认 report 的再脱敏行为",
    "构造恶意 session/signature（img/script 标签、反引号、ANSI）验证 Markdown 转义与终端控制序列剥离",
    "对抗性测试：深嵌套 JSON、万级重复模式的脱敏耗时、execute(session='')、孤立代理项写日志、session 中的凭据形态"
  ],
  "policy_ok": true
}
<<<END_LITTLETREE_REVIEW>>>

```
