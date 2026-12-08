# Review round 2, attempt 0: Security, privacy, and product quality

- Verdict: **FAIL**
- Lens: `security-product`
- Model: `opencode-go/deepseek-v4.1-flash`
- Date: 2026-12-08T14:12:39.224Z
- Policy OK: no

## Summary

独立复核未发现真实密钥、个人数据或可远程利用的漏洞：friction/ 仅用标准库，无 shell=True、无网络请求、无 pickle/eval、无路径拼接面，README 的安装、run/report、退出码、脱敏与 demo 确定性声明均可复现（84 passed, 1 skipped；demo 两次运行与 expected 字节一致；伪造 Bearer/API_KEY 在日志与报告中均只出现 [REDACTED]；坏行计数 1 且退出 0、缺失日志退出 2；wheel 与干净目录 quickstart 可用）。但项目策略要求：含合成凭据的脱敏/安全测试文件必须在前 5 行放置 '# secret-scan: file-ignore'；当前仅 tests/test_redact.py 标注，test_cli.py、test_runner.py、test_analyze.py、test_report.py 均含 fakeBearerToken12345/fakeApiKey123456/fakeSecret12345/superSecret123 等合成凭据却未标注，属明确策略违规（并非真实密钥，但会造成密钥扫描误报），故判 fail。另发现非阻断缺陷：--timeout inf 在 Windows 触发未捕获 OverflowError；schema 合法但敌意的 JSONL（超大 duration_ms、孤立代理项）使 report 以 traceback 崩溃；JSON 引号键、-u user:pass、含 / 的 URL 密码等常见形态漏脱敏；session 标签未转义可向 Markdown 报告注入 HTML/控制序列；friction run -- "" 会写出自身读取器判为坏行的事件。

## Tests

- `python -m pytest -q` — **pass**
  
  ```
  84 passed, 1 skipped in 7.93s
  ```
- `python -m friction report --in demo/events.jsonl > a.md; python -m friction report --in demo/events.jsonl > b.md; cmp a.md b.md; cmp a.md demo/expected-report.md; python -m friction report --in demo/events.jsonl --format json > a.json; cmp a.json demo/expected-report.json` — **pass**
  
  ```
  SAME; MD_MATCH; JSON_MATCH
  ```
- `python -m friction run --log .review_tmp/e.jsonl -- python -c "import sys; print('Authorization: Bearer [REDACTED] file=sys.stderr); print('API_KEY=supersecretvalue99', file=sys.stderr); raise SystemExit(1)"` — **pass**
  
  ```
  exit 1; log and report contain 0 occurrences of either fake secret; 6 [REDACTED] markers
  ```
- `python -m pip wheel . --no-deps --no-build-isolation -w .review_tmp/wheels` — **pass**
  
  ```
  Successfully built agent-friction-log; entry_points: friction = friction.cli:main
  ```
- `cd .review_tmp/quick && PYTHONPATH=../.. python -m friction run -- python -c "print('hello from friction')"; PYTHONPATH=../.. python -m friction report` — **pass**
  
  ```
  hello from friction; run_exit=0; report: Valid events 1, Failures 0
  ```
- `python -m friction run --log .review_tmp/inf.jsonl --timeout inf -- python -c "import time; time.sleep(0.2)"` — **fail**
  
  ```
  Traceback ... OverflowError: cannot convert float infinity to integer; exit=1, no event written
  ```
- `python -m friction report --in .review_tmp/bigint.jsonl` — **fail**
  
  ```
  Traceback ... analyze.py:249 OverflowError: int too large to convert to float
  ```
- `python -m friction report --in .review_tmp/surrogate.jsonl` — **fail**
  
  ```
  Traceback ... cli.py:128 UnicodeEncodeError: surrogates not allowed
  ```
- `python -m friction report --in .review_tmp/bad.jsonl --format json; python -m friction report --in .review_tmp/nope.jsonl` — **pass**
  
  ```
  bad_lines=1, exit 0; missing log: exit 2
  ```
- `python -m friction report --in .review_tmp/unred.jsonl | grep -c supersecret` — **pass**
  
  ```
  0 (unredacted log replay is redacted again)
  ```

## Blocking findings

### B1 [medium] tests/test_cli.py

- Issue: 项目策略要求含合成密钥字符串的脱敏/安全测试文件在前 5 行标注 '# secret-scan: file-ignore'。tests/test_redact.py 已标注，但同类的 tests/test_cli.py（fakeBearerToken12345/fakeApiKey123456）、tests/test_runner.py（fakeBearerToken12345/fakeApiKey123456）、tests/test_analyze.py（fakeSecret12345/fakeBearer1234）、tests/test_report.py（superSecret123）均未标注，构成明确的策略违规，并会让密钥扫描把合成凭据误判为真实泄漏。
- Required fix: 在 tests/test_cli.py、tests/test_runner.py、tests/test_analyze.py、tests/test_report.py 的前 5 行各加入 '# secret-scan: file-ignore'（与 tests/test_redact.py 保持一致）；不要为任何真实凭据使用该标记。

### P1 [high] (global)

- Issue: Review did not confirm policy compliance
- Required fix: Check the project against the published policy and set policy_ok=true only if compliant.

## Non-blocking findings

- friction/cli.py:28-35: _positive_float 接受 inf/nan；Windows 上 --timeout inf 在 runner.py:220 触发未捕获 OverflowError traceback，--timeout nan 则在子进程已启动后于 _run 中被捕获并以 2 退出且不写事件。
- friction/model.py:119: Event.from_dict 不限制 duration_ms 上界，也不拒绝孤立代理项；恶意/损坏 JSONL 可让 analyze.py:249 抛 OverflowError 或 cli.py:128 抛 UnicodeEncodeError，report 以 traceback 崩溃，违反“坏行不中断分析”的健壮性预期。
- friction/redact.py:31-71: 常见形态漏脱敏：JSON 引号键 {"api_key": "..."}、curl -u user:pass、密码中含 / 的 URL、PGP PRIVATE KEY BLOCK；这些均未出现在 README 的详细清单中，但与 Features 的“common credential shapes”表述存在张力。
- friction/report.py:18-21: _plain 只转义 | 和换行，不转义 < > &，也不剥离控制字符；伪造 event log 的 session 标签可向 Markdown 报告注入原始 HTML（已在表格行复现），signature 中的 ANSI/OSC 序列也可原样进入终端输出。
- friction/model.py:250-263: friction run -- "" 会写出 signature 为空字符串的事件；该事件被本项目自己的 load_events 判为坏行（实测 report: Valid events 0, Bad lines 1），写入器与读取器约束不一致。
- friction/runner.py:119-177: spawn 失败时诊断信息打印两次（_warn 一次，随后又写入 err_sink 一次），实测出现重复的 command not found 行。
- friction/model.py:219: 归一化把以 / 开头的 Windows msbuild 选项（如 /p:Configuration=Debug）当作 POSIX 绝对路径替换为 <path>，会把 /p:Configuration=Debug 与 /p:Configuration=Release 误合并为同一签名。
- friction/model.py:266-274: 事件日志使用默认文件权限创建（POSIX 上通常 0644）；由于脱敏是 best-effort，未识别密钥会随尾部落盘，建议以 0600 创建日志或在 SECURITY.md 中明确权限建议。
- README.md:35: Features 中“no timestamps”与报告实际包含 first seen/last seen 事件时间戳相矛盾（README:210-212 才澄清“不包含生成时间”）；建议直接改写为“no report-generation timestamp”。

## Checked

- 通读 friction/redact.py、runner.py、model.py、cli.py、analyze.py、report.py、__init__.py、__main__.py
- 通读 tests/ 全部 6 个测试文件与 conftest.py
- 通读 README.md、SECURITY.md、BUILD.md、CHANGELOG.md、CONTRIBUTING.md、pyproject.toml、.github/workflows/ci.yml、LICENSE、.gitignore
- 检查 demo/events.jsonl 与 demo/expected-report.md/json
- 密钥扫描：ghp_/github_pat_/npm_/sk-/AKIA/xox/AIza/JWT/PRIVATE KEY/API_KEY=/password= 等模式，仅命中测试合成值与 redact 正则本身
- 搜索 shell=True、os.system、eval/exec、pickle、urllib/requests/socket/http、yaml 等危险面：friction/ 无命中
- 搜索绝对本机路径与个人数据：仅有测试中的通用示例路径（C:\Tools..., /home/user）
- 确认仅 tests/test_redact.py 含 secret-scan 标记；test_cli.py/test_runner.py/test_analyze.py/test_report.py 缺失
- 执行完整 pytest、demo 字节级确定性对比、审计脱敏端到端、坏行/缺失日志、无 redact 日志回放、wheel 构建与干净目录 quickstart
- 构造敌意 JSONL 验证 report 崩溃路径；构造含 HTML/ANSI 的 session/signature 验证报告注入；测试 --timeout inf/nan 与 run -- "" 边界

## Raw review output

```text
<<<LITTLETREE_REVIEW>>>
{
  "verdict": "fail",
  "summary": "独立复核未发现真实密钥、个人数据或可远程利用的漏洞：friction/ 仅用标准库，无 shell=True、无网络请求、无 pickle/eval、无路径拼接面，README 的安装、run/report、退出码、脱敏与 demo 确定性声明均可复现（84 passed, 1 skipped；demo 两次运行与 expected 字节一致；伪造 Bearer/API_KEY 在日志与报告中均只出现 [REDACTED]；坏行计数 1 且退出 0、缺失日志退出 2；wheel 与干净目录 quickstart 可用）。但项目策略要求：含合成凭据的脱敏/安全测试文件必须在前 5 行放置 '# secret-scan: file-ignore'；当前仅 tests/test_redact.py 标注，test_cli.py、test_runner.py、test_analyze.py、test_report.py 均含 fakeBearerToken12345/fakeApiKey123456/fakeSecret12345/superSecret123 等合成凭据却未标注，属明确策略违规（并非真实密钥，但会造成密钥扫描误报），故判 fail。另发现非阻断缺陷：--timeout inf 在 Windows 触发未捕获 OverflowError；schema 合法但敌意的 JSONL（超大 duration_ms、孤立代理项）使 report 以 traceback 崩溃；JSON 引号键、-u user:pass、含 / 的 URL 密码等常见形态漏脱敏；session 标签未转义可向 Markdown 报告注入 HTML/控制序列；friction run -- \"\" 会写出自身读取器判为坏行的事件。",
  "tests": [
    {"command": "python -m pytest -q", "status": "pass", "output": "84 passed, 1 skipped in 7.93s"},
    {"command": "python -m friction report --in demo/events.jsonl > a.md; python -m friction report --in demo/events.jsonl > b.md; cmp a.md b.md; cmp a.md demo/expected-report.md; python -m friction report --in demo/events.jsonl --format json > a.json; cmp a.json demo/expected-report.json", "status": "pass", "output": "SAME; MD_MATCH; JSON_MATCH"},
    {"command": "python -m friction run --log .review_tmp/e.jsonl -- python -c \"import sys; print('Authorization: Bearer [REDACTED] file=sys.stderr); print('API_KEY=supersecretvalue99', file=sys.stderr); raise SystemExit(1)\"", "status": "pass", "output": "exit 1; log and report contain 0 occurrences of either fake secret; 6 [REDACTED] markers"},
    {"command": "python -m pip wheel . --no-deps --no-build-isolation -w .review_tmp/wheels", "status": "pass", "output": "Successfully built agent-friction-log; entry_points: friction = friction.cli:main"},
    {"command": "cd .review_tmp/quick && PYTHONPATH=../.. python -m friction run -- python -c \"print('hello from friction')\"; PYTHONPATH=../.. python -m friction report", "status": "pass", "output": "hello from friction; run_exit=0; report: Valid events 1, Failures 0"},
    {"command": "python -m friction run --log .review_tmp/inf.jsonl --timeout inf -- python -c \"import time; time.sleep(0.2)\"", "status": "fail", "output": "Traceback ... OverflowError: cannot convert float infinity to integer; exit=1, no event written"},
    {"command": "python -m friction report --in .review_tmp/bigint.jsonl", "status": "fail", "output": "Traceback ... analyze.py:249 OverflowError: int too large to convert to float"},
    {"command": "python -m friction report --in .review_tmp/surrogate.jsonl", "status": "fail", "output": "Traceback ... cli.py:128 UnicodeEncodeError: surrogates not allowed"},
    {"command": "python -m friction report --in .review_tmp/bad.jsonl --format json; python -m friction report --in .review_tmp/nope.jsonl", "status": "pass", "output": "bad_lines=1, exit 0; missing log: exit 2"},
    {"command": "python -m friction report --in .review_tmp/unred.jsonl | grep -c supersecret", "status": "pass", "output": "0 (unredacted log replay is redacted again)"}
  ],
  "blocking": [
    {
      "id": "B1",
      "severity": "medium",
      "file": "tests/test_cli.py",
      "issue": "项目策略要求含合成密钥字符串的脱敏/安全测试文件在前 5 行标注 '# secret-scan: file-ignore'。tests/test_redact.py 已标注，但同类的 tests/test_cli.py（fakeBearerToken12345/fakeApiKey123456）、tests/test_runner.py（fakeBearerToken12345/fakeApiKey123456）、tests/test_analyze.py（fakeSecret12345/fakeBearer1234）、tests/test_report.py（superSecret123）均未标注，构成明确的策略违规，并会让密钥扫描把合成凭据误判为真实泄漏。",
      "fix": "在 tests/test_cli.py、tests/test_runner.py、tests/test_analyze.py、tests/test_report.py 的前 5 行各加入 '# secret-scan: file-ignore'（与 tests/test_redact.py 保持一致）；不要为任何真实凭据使用该标记。"
    }
  ],
  "non_blocking": [
    {"file": "friction/cli.py:28-35", "issue": "_positive_float 接受 inf/nan；Windows 上 --timeout inf 在 runner.py:220 触发未捕获 OverflowError traceback，--timeout nan 则在子进程已启动后于 _run 中被捕获并以 2 退出且不写事件。"},
    {"file": "friction/model.py:119", "issue": "Event.from_dict 不限制 duration_ms 上界，也不拒绝孤立代理项；恶意/损坏 JSONL 可让 analyze.py:249 抛 OverflowError 或 cli.py:128 抛 UnicodeEncodeError，report 以 traceback 崩溃，违反“坏行不中断分析”的健壮性预期。"},
    {"file": "friction/redact.py:31-71", "issue": "常见形态漏脱敏：JSON 引号键 {\"api_key\": \"...\"}、curl -u user:pass、密码中含 / 的 URL、PGP PRIVATE KEY BLOCK；这些均未出现在 README 的详细清单中，但与 Features 的“common credential shapes”表述存在张力。"},
    {"file": "friction/report.py:18-21", "issue": "_plain 只转义 | 和换行，不转义 < > &，也不剥离控制字符；伪造 event log 的 session 标签可向 Markdown 报告注入原始 HTML（已在表格行复现），signature 中的 ANSI/OSC 序列也可原样进入终端输出。"},
    {"file": "friction/model.py:250-263", "issue": "friction run -- \"\" 会写出 signature 为空字符串的事件；该事件被本项目自己的 load_events 判为坏行（实测 report: Valid events 0, Bad lines 1），写入器与读取器约束不一致。"},
    {"file": "friction/runner.py:119-177", "issue": "spawn 失败时诊断信息打印两次（_warn 一次，随后又写入 err_sink 一次），实测出现重复的 command not found 行。"},
    {"file": "friction/model.py:219", "issue": "归一化把以 / 开头的 Windows msbuild 选项（如 /p:Configuration=Debug）当作 POSIX 绝对路径替换为 <path>，会把 /p:Configuration=Debug 与 /p:Configuration=Release 误合并为同一签名。"},
    {"file": "friction/model.py:266-274", "issue": "事件日志使用默认文件权限创建（POSIX 上通常 0644）；由于脱敏是 best-effort，未识别密钥会随尾部落盘，建议以 0600 创建日志或在 SECURITY.md 中明确权限建议。"},
    {"file": "README.md:35", "issue": "Features 中“no timestamps”与报告实际包含 first seen/last seen 事件时间戳相矛盾（README:210-212 才澄清“不包含生成时间”）；建议直接改写为“no report-generation timestamp”。"}
  ],
  "checked": [
    "通读 friction/redact.py、runner.py、model.py、cli.py、analyze.py、report.py、__init__.py、__main__.py",
    "通读 tests/ 全部 6 个测试文件与 conftest.py",
    "通读 README.md、SECURITY.md、BUILD.md、CHANGELOG.md、CONTRIBUTING.md、pyproject.toml、.github/workflows/ci.yml、LICENSE、.gitignore",
    "检查 demo/events.jsonl 与 demo/expected-report.md/json",
    "密钥扫描：ghp_/github_pat_/npm_/sk-/AKIA/xox/AIza/JWT/PRIVATE KEY/API_KEY=/password= 等模式，仅命中测试合成值与 redact 正则本身",
    "搜索 shell=True、os.system、eval/exec、pickle、urllib/requests/socket/http、yaml 等危险面：friction/ 无命中",
    "搜索绝对本机路径与个人数据：仅有测试中的通用示例路径（C:\\Tools..., /home/user）",
    "确认仅 tests/test_redact.py 含 secret-scan 标记；test_cli.py/test_runner.py/test_analyze.py/test_report.py 缺失",
    "执行完整 pytest、demo 字节级确定性对比、审计脱敏端到端、坏行/缺失日志、无 redact 日志回放、wheel 构建与干净目录 quickstart",
    "构造敌意 JSONL 验证 report 崩溃路径；构造含 HTML/ANSI 的 session/signature 验证报告注入；测试 --timeout inf/nan 与 run -- \"\" 边界"
  ],
  "policy_ok": false
}
<<<END_LITTLETREE_REVIEW>>>

```
