# Review round 3, attempt 0: Independent release gate

- Verdict: **PASS**
- Lens: `release-gate`
- Model: `opencode-go/deepseek-v4.1-flash`
- Date: 2026-12-08T14:37:37.591Z
- Policy OK: yes

## Summary

独立发布门复核通过：README/LICENSE/CONTRIBUTING/SECURITY/CHANGELOG/CI/.gitignore/pyproject 齐备，版本 1.0.0 在 pyproject、__init__、CHANGELOG 与构建出的 wheel 中一致；python -m pytest 为 103 passed, 2 skipped，干净目录快速开始、wheel 构建与离线安装后的 console script 均可用；demo Markdown/JSON 两次运行、跨 PYTHONHASHSEED 与 checked-in expected 逐字节一致；子进程退出码 7/127/124/300 均正确透传并写入事件，坏行计数且退出 0，缺失日志退出 2；伪造 Bearer/API_KEY 在日志与报告中均只出现 [REDACTED]；上一轮 secret-scan 标记阻断项已确认修复，friction/ 无 shell=True、网络、eval/pickle/os.system。仍存在若干非阻断问题：BUILD.md 测试计数过时（84 vs 103）、.littletree/reviews 未加入 .gitignore 且含本机路径与用户名、超深嵌套 JSON 行触发未捕获 RecursionError、session 标签未参与脱敏、pyproject 缺少 project.urls。未发现缺失发布元数据、不可核查的关键声明或真实凭据，故判 pass。

## Tests

- `python -m pytest` — **pass**
  
  ```
  103 passed, 2 skipped in 9.06s
  ```
- `python -m friction report --in demo/events.jsonl; cmp with demo/expected-report.md` — **pass**
  
  ```
  byte-identical across two runs and expected
  ```
- `PYTHONHASHSEED=123/999 python -m friction report --in demo/events.jsonl --format json; cmp with demo/expected-report.json` — **pass**
  
  ```
  byte-identical across hash seeds and expected
  ```
- `python -m friction run --log .review_tmp/e7.jsonl -- python -c "raise SystemExit(7)"` — **pass**
  
  ```
  EXIT7=7
  ```
- `python -m friction run --log .review_tmp/e127.jsonl -- friction-no-such-command-xyz` — **pass**
  
  ```
  EXIT127=127; event recorded
  ```
- `python -m friction run --log .review_tmp/e124.jsonl --timeout 0.2 -- python -c "import time; time.sleep(10)"` — **pass**
  
  ```
  EXIT124=124
  ```
- `python -m friction run --log .review_tmp/e300.jsonl -- python -c "import sys; sys.exit(300)"` — **pass**
  
  ```
  EXIT300=300
  ```
- `cd <clean dir>; PYTHONPATH=<repo> python -m friction run -- python -c "print('hello from friction')"; python -m friction report` — **pass**
  
  ```
  hello from friction; Markdown report with 1 event
  ```
- `python -m friction run --log ... -- python -c "...Bearer fakeBearerTokenXYZ12345..." ; python -m friction report ... --format json` — **pass**
  
  ```
  LOG_REDACTED_OK / REPORT_REDACTED_OK; 1 [REDACTED]
  ```
- `python -m pip wheel . --no-deps --no-build-isolation -w .review_tmp/wheels; venv pip install wheel; friction.exe --version` — **pass**
  
  ```
  friction 1.0.0; wheel quickstart works
  ```
- `python -m friction report --in log-with-3-bad-lines --format json` — **pass**
  
  ```
  bad_lines=3, events=1, exit 0
  ```
- `append 200k-deep nested JSON line; python -m friction report --in deep.jsonl` — **fail**
  
  ```
  RecursionError traceback, exit 1 (non-blocking robustness gap)
  ```
- `grep risky imports/shell=True/eval/exec in friction/` — **pass**
  
  ```
  NONE
  ```
- `grep secret patterns / absolute paths across repo` — **pass**
  
  ```
  only synthetic test values and redaction patterns; .littletree/reviews contain local path/username (non-blocking)
  ```

## Blocking findings

- none

## Non-blocking findings

- BUILD.md: Build log still reports 84 passed, 1 skipped while the current suite is 103 passed, 2 skipped; FIXES.md has the current count.
- .littletree/report.json: Contains the real local path and username C:\Users\paulnew\...; .gitignore does not exclude .littletree/ or reviews/, so a naive git add would publish developer environment details.
- friction/model.py: A schema-valid but extremely deeply nested JSON line raises an uncaught RecursionError in json.loads, making report traceback instead of counting a bad line; contradicts the 'malformed lines are skipped' guarantee for adversarial input.
- friction/analyze.py: Report redaction applies to signatures, argv and output tails but not the session label, so a credential placed in --session would be printed raw.
- pyproject.toml: No [project.urls] metadata (homepage/repository/issue tracker); minor completeness nit for a public release.

## Checked

- README.md, LICENSE, CONTRIBUTING.md, SECURITY.md, CHANGELOG.md, BUILD.md, FIXES.md, pyproject.toml, .gitignore, .github/workflows/ci.yml
- friction/model.py, runner.py, cli.py, analyze.py, report.py, redact.py, __init__.py, __main__.py
- tests/conftest.py, test_cli.py, test_runner.py, test_model.py, test_analyze.py, test_report.py, test_redact.py (secret-scan markers verified)
- demo/events.jsonl, expected-report.md, expected-report.json byte-for-byte comparison
- Full pytest suite; clean-directory quickstart; wheel build, offline venv install, console script and wheel quickstart
- Exit codes 7, 127, 124, 300; bad-line counting; missing log exit 2; empty log; quickstart in clean dir
- End-to-end synthetic Bearer/API_KEY redaction in log and report
- Deep-nested JSON robustness probe; risky import/shell/eval scan; secret and absolute-path scans; version consistency; docs/pages absence

## Raw review output

```text
## Review Summary

I independently reviewed the repository as a first-time maintainer and release gate. The project is complete, coherent, and publishable: `friction/` is stdlib-only, contains no shell/network/eval paths, and the documented workflows reproduce exactly.

**Verified release metadata**
- `README.md`, `LICENSE` (MIT), `CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md`, `.github/workflows/ci.yml`, `.gitignore`, `pyproject.toml` all present and substantive.
- Version `1.0.0` is consistent across `pyproject.toml`, `friction/__init__.py`, `CHANGELOG.md`, and the built wheel.
- CI config covers Linux + Windows on Python 3.10/3.11/3.12; no third-party runtime deps (`dev` extra only).
- No `REPORT.md` exists; no GitHub Pages site is claimed or needed (`docs/` absent).
- Previous round-2 blocking finding (missing `# secret-scan: file-ignore` markers) is resolved: all five test files containing synthetic credentials carry the marker in their first 5 lines; `test_model.py`/`conftest.py` contain none.

**Verified behavior**
- Full suite: `103 passed, 2 skipped` (POSIX-only skips on Windows).
- Demo Markdown and JSON are byte-identical across runs, across `PYTHONHASHSEED` values, and match checked-in expected files.
- Quickstart from an empty directory works; wheel build, offline venv install, console script `friction 1.0.0`, and wheel quickstart all work.
- Exit codes: child 7 → 7, missing executable → 127, timeout → 124, Windows native 300 → 300; child events recorded each time.
- Redaction end-to-end: synthetic Bearer/API key absent from log and report, `[REDACTED]` present; unredacted logs are re-redacted on `report`.
- Bad lines counted (`bad_lines: 3`) with exit 0; missing log exits 2; empty log renders explicit empty sections.

**Non-blocking issues found**
- `BUILD.md` still reports the round-1 suite result (`84 passed, 1 skipped`) while the current suite is `103 passed, 2 skipped`; `FIXES.md` has the correct number.
- `.littletree/report.json` (and prior round-2 review notes) contain the real local path and username `C:\Users\paulnew\...`; `.gitignore` does not exclude `.littletree/` or `reviews/`. These are harness artifacts rather than project sources, but should be excluded before any public repository push.
- A valid-JSON but extremely deeply nested line (200k levels) raises an uncaught `RecursionError` in `report` instead of being counted as a bad line, slightly contradicting the README's "malformed lines are skipped" guarantee. Hostile/adversarial input only.
- Report redaction covers signature/argv/tails but not the `session` label; a credential placed in `--session` would be printed as-is.
- `pyproject.toml` has no `[project.urls]` section (minor metadata completeness).

No real credentials, private keys, cookies, or personal data exist in project source or tests; synthetic values are marker-protected. The project is original, useful beyond the news cycle, and safe to publish.

<<<LITTLETREE_REVIEW>>>
{
  "verdict": "pass",
  "summary": "独立发布门复核通过：README/LICENSE/CONTRIBUTING/SECURITY/CHANGELOG/CI/.gitignore/pyproject 齐备，版本 1.0.0 在 pyproject、__init__、CHANGELOG 与构建出的 wheel 中一致；python -m pytest 为 103 passed, 2 skipped，干净目录快速开始、wheel 构建与离线安装后的 console script 均可用；demo Markdown/JSON 两次运行、跨 PYTHONHASHSEED 与 checked-in expected 逐字节一致；子进程退出码 7/127/124/300 均正确透传并写入事件，坏行计数且退出 0，缺失日志退出 2；伪造 Bearer/API_KEY 在日志与报告中均只出现 [REDACTED]；上一轮 secret-scan 标记阻断项已确认修复，friction/ 无 shell=True、网络、eval/pickle/os.system。仍存在若干非阻断问题：BUILD.md 测试计数过时（84 vs 103）、.littletree/reviews 未加入 .gitignore 且含本机路径与用户名、超深嵌套 JSON 行触发未捕获 RecursionError、session 标签未参与脱敏、pyproject 缺少 project.urls。未发现缺失发布元数据、不可核查的关键声明或真实凭据，故判 pass。",
  "tests": [
    {"command": "python -m pytest", "status": "pass", "output": "103 passed, 2 skipped in 9.06s"},
    {"command": "python -m friction report --in demo/events.jsonl; cmp with demo/expected-report.md", "status": "pass", "output": "byte-identical across two runs and expected"},
    {"command": "PYTHONHASHSEED=123/999 python -m friction report --in demo/events.jsonl --format json; cmp with demo/expected-report.json", "status": "pass", "output": "byte-identical across hash seeds and expected"},
    {"command": "python -m friction run --log .review_tmp/e7.jsonl -- python -c \"raise SystemExit(7)\"", "status": "pass", "output": "EXIT7=7"},
    {"command": "python -m friction run --log .review_tmp/e127.jsonl -- friction-no-such-command-xyz", "status": "pass", "output": "EXIT127=127; event recorded"},
    {"command": "python -m friction run --log .review_tmp/e124.jsonl --timeout 0.2 -- python -c \"import time; time.sleep(10)\"", "status": "pass", "output": "EXIT124=124"},
    {"command": "python -m friction run --log .review_tmp/e300.jsonl -- python -c \"import sys; sys.exit(300)\"", "status": "pass", "output": "EXIT300=300"},
    {"command": "cd <clean dir>; PYTHONPATH=<repo> python -m friction run -- python -c \"print('hello from friction')\"; python -m friction report", "status": "pass", "output": "hello from friction; Markdown report with 1 event"},
    {"command": "python -m friction run --log ... -- python -c \"...Bearer fakeBearerTokenXYZ12345...\" ; python -m friction report ... --format json", "status": "pass", "output": "LOG_REDACTED_OK / REPORT_REDACTED_OK; 1 [REDACTED]"},
    {"command": "python -m pip wheel . --no-deps --no-build-isolation -w .review_tmp/wheels; venv pip install wheel; friction.exe --version", "status": "pass", "output": "friction 1.0.0; wheel quickstart works"},
    {"command": "python -m friction report --in log-with-3-bad-lines --format json", "status": "pass", "output": "bad_lines=3, events=1, exit 0"},
    {"command": "append 200k-deep nested JSON line; python -m friction report --in deep.jsonl", "status": "fail", "output": "RecursionError traceback, exit 1 (non-blocking robustness gap)"},
    {"command": "grep risky imports/shell=True/eval/exec in friction/", "status": "pass", "output": "NONE"},
    {"command": "grep secret patterns / absolute paths across repo", "status": "pass", "output": "only synthetic test values and redaction patterns; .littletree/reviews contain local path/username (non-blocking)"}
  ],
  "blocking": [],
  "non_blocking": [
    {"file": "BUILD.md", "issue": "Build log still reports 84 passed, 1 skipped while the current suite is 103 passed, 2 skipped; FIXES.md has the current count."},
    {"file": ".littletree/report.json", "issue": "Contains the real local path and username C:\\Users\\paulnew\\...; .gitignore does not exclude .littletree/ or reviews/, so a naive git add would publish developer environment details."},
    {"file": "friction/model.py", "issue": "A schema-valid but extremely deeply nested JSON line raises an uncaught RecursionError in json.loads, making report traceback instead of counting a bad line; contradicts the 'malformed lines are skipped' guarantee for adversarial input."},
    {"file": "friction/analyze.py", "issue": "Report redaction applies to signatures, argv and output tails but not the session label, so a credential placed in --session would be printed raw."},
    {"file": "pyproject.toml", "issue": "No [project.urls] metadata (homepage/repository/issue tracker); minor completeness nit for a public release."}
  ],
  "checked": [
    "README.md, LICENSE, CONTRIBUTING.md, SECURITY.md, CHANGELOG.md, BUILD.md, FIXES.md, pyproject.toml, .gitignore, .github/workflows/ci.yml",
    "friction/model.py, runner.py, cli.py, analyze.py, report.py, redact.py, __init__.py, __main__.py",
    "tests/conftest.py, test_cli.py, test_runner.py, test_model.py, test_analyze.py, test_report.py, test_redact.py (secret-scan markers verified)",
    "demo/events.jsonl, expected-report.md, expected-report.json byte-for-byte comparison",
    "Full pytest suite; clean-directory quickstart; wheel build, offline venv install, console script and wheel quickstart",
    "Exit codes 7, 127, 124, 300; bad-line counting; missing log exit 2; empty log; quickstart in clean dir",
    "End-to-end synthetic Bearer/API_KEY redaction in log and report",
    "Deep-nested JSON robustness probe; risky import/shell/eval scan; secret and absolute-path scans; version consistency; docs/pages absence"
  ],
  "policy_ok": true
}
<<<END_LITTLETREE_REVIEW>>>

```
