# Review round 1, attempt 0: Correctness and engineering quality

- Verdict: **PASS**
- Lens: `correctness`
- Model: `opencode-go/deepseek-v4.1-flash`
- Date: 2026-12-08T14:02:18.575Z
- Policy OK: yes

## Summary

实现完整且核心验收项全部通过：在无缓存干净副本中 `python -m pytest` 为 84 passed, 1 skipped（Windows 跳过 POSIX 信号用例），README 快速开始 `python -m friction run -- python -c "print('hello from friction')"` 加 `python -m friction report` 可直接运行；demo 报告两次运行字节一致，Markdown/JSON 均与 `demo/expected-report.*` 逐字节相同；子进程退出码 7/127/124/126 与 Windows 原生 300 在 execute 层均正确透传并写入事件，坏行日志得到 events=3/bad_lines=1 且退出 0，缺失日志/目录退出 2，伪造 Bearer/API_KEY 在日志与报告中均为 [REDACTED]；wheel 构建并安装进干净 venv 后 console script 也可用。本机仅有 CPython 3.14.7，3.10–3.12 兼容性由 CI 工作流配置覆盖但未在本机执行。未发现阻断性缺陷；非阻断问题包括：非有限 `--timeout` 未被拒绝（inf/1e400 在子进程启动后抛 OverflowError 且不写事件，nan 被 CLI 捕获为 2 且不写事件）、直接调用 `execute(session="")` 会写出自身读取器判为坏行的事件、脱敏漏掉空格分隔凭证参数/`-u user:pass`/空用户名 URL/JSON 引号键、`/p:Configuration=...` 这类 Windows 选项被当作 POSIX 绝对路径导致不同命令合并、缺命令诊断打印两次、README 特性列表“无时间戳”与报告包含事件时间不符。

## Tests

- `python -m pytest` — **pass**
  
  ```
  84 passed, 1 skipped in 8.06s (Windows; POSIX signal test skipped)
  ```
- `python -m pytest -p no:cacheprovider  # in a clean temp copy without .git/.littletree/caches` — **pass**
  
  ```
  84 passed, 1 skipped in 7.89s
  ```
- `python -m friction --version` — **pass**
  
  ```
  friction 1.0.0
  ```
- `python -m friction run -- python -c "print('hello from friction')"` — **pass**
  
  ```
  hello from friction; exit 0; .friction/events.jsonl created
  ```
- `python -m friction report` — **pass**
  
  ```
  Markdown report; Valid events: 1; Successes: 1
  ```
- `python -m friction run -- echo hi` — **pass**
  
  ```
  hi; exit 0 (echo resolves to Git-for-Windows executable here)
  ```
- `python -m friction report --in demo/events.jsonl > a.md; python -m friction report --in demo/events.jsonl > b.md; cmp a.md b.md; cmp a.md demo/expected-report.md` — **pass**
  
  ```
  identical; byte-identical to demo/expected-report.md
  ```
- `python -m friction report --in demo/events.jsonl --format json > a.json; cmp a.json demo/expected-report.json` — **pass**
  
  ```
  byte-identical to demo/expected-report.json
  ```
- `python -m friction run --log <tmp>/adv.jsonl -- python -c "raise SystemExit(7)"` — **pass**
  
  ```
  exit 7; one event recorded with exit_code=7
  ```
- `python -m friction run --log <tmp>/adv.jsonl -- no-such-cmd-xyz` — **pass**
  
  ```
  exit 127; event recorded; diagnostic printed twice
  ```
- `python -m friction run --log <tmp>/adv.jsonl --timeout 0.2 -- python -c "import time; time.sleep(30)"` — **pass**
  
  ```
  exit 124; timed_out=true in event
  ```
- `python -m friction run --log <tmp>/perm.jsonl -- "C:\\Windows"` — **pass**
  
  ```
  exit 126; permission-denied event recorded
  ```
- `python -m friction report --in <tmp>/adv.jsonl --format json  # 3 valid events + one 'garbage' line` — **pass**
  
  ```
  events=3, bad_lines=1, exit 0
  ```
- `python -m friction report --in <tmp>/badutf.jsonl` — **pass**
  
  ```
  exit 2; 'event log is not valid UTF-8'
  ```
- `python -m pip wheel . --no-deps --no-build-isolation -w <tmp>/wheels; python -m venv <tmp>/venv; <tmp>/venv/Scripts/python.exe -m pip install --no-index --no-deps <tmp>/wheels/agent_friction_log-1.0.0-py3-none-any.whl; <tmp>/venv/Scripts/friction.exe --version` — **pass**
  
  ```
  friction 1.0.0; installed console script run+report OK
  ```
- `python -m friction run --log <tmp>/inf3.jsonl --timeout 1e400 -- python <tmp>/slowchild.py` — **fail**
  
  ```
  OverflowError traceback (subprocess int(inf)); exit 1; no event written
  ```
- `python -m friction run --log <tmp>/nan2.jsonl --timeout nan -- python <tmp>/slowchild.py` — **fail**
  
  ```
  exit 2; 'cannot convert float NaN to integer'; no event written
  ```
- `GitHub Actions workflow (not executed locally)` — **not_run**
  
  ```
  .github/workflows/ci.yml configures ubuntu/windows x Python 3.10/3.11/3.12 with pip install -e ".[dev]" then pytest
  ```

## Blocking findings

- none

## Non-blocking findings

- friction/cli.py, friction/runner.py: `_positive_float` only rejects values <= 0, so `nan`/`inf` pass. `--timeout 1e400` (float inf) reaches `subprocess.Popen.wait` after the child is spawned and raises an uncaught OverflowError (traceback, exit 1, no event); `--timeout nan` raises ValueError, which the CLI catches as exit 2 after the child is spawned, also without writing an event or calling `_terminate`. Both paths bypass the runner's normal cleanup/recording.
- friction/runner.py: `execute(..., session="")` accepts an empty session and writes an event whose `session` is empty; `Event.from_dict` requires a non-empty session, so a later `friction report` counts that valid-looking event as a bad line and silently drops it. Verified: three events written, `load_events` returned 2 events and 1 bad line. The CLI guards this, but the documented runner API does not.
- friction/redact.py: Common credential shapes are not redacted (verified by direct calls): `deploy --token supersecretvalue` (space-separated flag), `curl -u alice:hunter2 ...`, `redis://:s3cr3t@localhost:6379/0` (empty user), and JSON `{"password": "hunter2"}` (quoted key). The README promises only `=`/`:` forms and calls redaction best-effort, so this is not a spec violation, but the quoted-value alternative in `_KEY_VALUE_RE` suggests quoted JSON keys were intended.
- friction/model.py: `_POSIX_ABSOLUTE_RE` treats every token starting with `/` as a path: `msbuild /p:Configuration=Debug` and `/p:Configuration=Release` both normalize to `msbuild <path>`; `cl /O2 x.c` and `cl /Od x.c` both become `cl <path> x.c`. This merges distinct Windows build commands and can fabricate repeat-failure/flaky findings. Absolute script arguments also merge (`python C:/repo/a.py` and `python C:/repo/b.py` both `python <path>`), verified to produce a false 2-failure cluster.
- friction/runner.py: On spawn failure the diagnostic is emitted twice to stderr: once via `_warn` and once via `_write_chunk(err_sink, message)`. Verified with `friction run -- no-such-cmd-xyz` (two identical 'command not found' lines).
- README.md: The Features bullet says Markdown/JSON reports have 'no timestamps', but both formats deliberately include raw event timestamps (first/last seen, slow-outlier ts). The later Analysis-rules prose clarifies that only the generation time is excluded, so the bullet is inaccurate as written.

## Checked

- friction/*.py: cli, runner, model, analyze, report, redact, __main__, __init__
- tests/*.py: conftest, test_cli, test_runner, test_model, test_analyze, test_report, test_redact
- README.md, pyproject.toml, .github/workflows/ci.yml, .gitignore, CHANGELOG.md, SECURITY.md, CONTRIBUTING.md, BUILD.md, LICENSE
- demo/events.jsonl, demo/expected-report.md, demo/expected-report.json
- ran full pytest in the repo and in a cache-free temp copy of the checkout
- ran README quickstart (run + report) and demo reports from a temp copy; cmp both formats twice and against expected files
- probed CLI exit codes 7/127/124/126/300, bad lines, invalid UTF-8, missing file/directory, and unwritable-log behavior
- probed redaction shapes and signature normalization directly; probed --timeout nan/inf/1e400
- built a wheel with --no-build-isolation, installed it into a fresh venv with --no-index, and exercised the friction console script
- did not modify project files; scratch artifacts were created only in a temp directory (pytest caches are local/ignored)

## Raw review output

```text
<<<LITTLETREE_REVIEW>>>
{
  "verdict": "pass",
  "summary": "实现完整且核心验收项全部通过：在无缓存干净副本中 `python -m pytest` 为 84 passed, 1 skipped（Windows 跳过 POSIX 信号用例），README 快速开始 `python -m friction run -- python -c \"print('hello from friction')\"` 加 `python -m friction report` 可直接运行；demo 报告两次运行字节一致，Markdown/JSON 均与 `demo/expected-report.*` 逐字节相同；子进程退出码 7/127/124/126 与 Windows 原生 300 在 execute 层均正确透传并写入事件，坏行日志得到 events=3/bad_lines=1 且退出 0，缺失日志/目录退出 2，伪造 Bearer/API_KEY 在日志与报告中均为 [REDACTED]；wheel 构建并安装进干净 venv 后 console script 也可用。本机仅有 CPython 3.14.7，3.10–3.12 兼容性由 CI 工作流配置覆盖但未在本机执行。未发现阻断性缺陷；非阻断问题包括：非有限 `--timeout` 未被拒绝（inf/1e400 在子进程启动后抛 OverflowError 且不写事件，nan 被 CLI 捕获为 2 且不写事件）、直接调用 `execute(session=\"\")` 会写出自身读取器判为坏行的事件、脱敏漏掉空格分隔凭证参数/`-u user:pass`/空用户名 URL/JSON 引号键、`/p:Configuration=...` 这类 Windows 选项被当作 POSIX 绝对路径导致不同命令合并、缺命令诊断打印两次、README 特性列表“无时间戳”与报告包含事件时间不符。",
  "tests": [
    {
      "command": "python -m pytest",
      "status": "pass",
      "output": "84 passed, 1 skipped in 8.06s (Windows; POSIX signal test skipped)"
    },
    {
      "command": "python -m pytest -p no:cacheprovider  # in a clean temp copy without .git/.littletree/caches",
      "status": "pass",
      "output": "84 passed, 1 skipped in 7.89s"
    },
    {
      "command": "python -m friction --version",
      "status": "pass",
      "output": "friction 1.0.0"
    },
    {
      "command": "python -m friction run -- python -c \"print('hello from friction')\"",
      "status": "pass",
      "output": "hello from friction; exit 0; .friction/events.jsonl created"
    },
    {
      "command": "python -m friction report",
      "status": "pass",
      "output": "Markdown report; Valid events: 1; Successes: 1"
    },
    {
      "command": "python -m friction run -- echo hi",
      "status": "pass",
      "output": "hi; exit 0 (echo resolves to Git-for-Windows executable here)"
    },
    {
      "command": "python -m friction report --in demo/events.jsonl > a.md; python -m friction report --in demo/events.jsonl > b.md; cmp a.md b.md; cmp a.md demo/expected-report.md",
      "status": "pass",
      "output": "identical; byte-identical to demo/expected-report.md"
    },
    {
      "command": "python -m friction report --in demo/events.jsonl --format json > a.json; cmp a.json demo/expected-report.json",
      "status": "pass",
      "output": "byte-identical to demo/expected-report.json"
    },
    {
      "command": "python -m friction run --log <tmp>/adv.jsonl -- python -c \"raise SystemExit(7)\"",
      "status": "pass",
      "output": "exit 7; one event recorded with exit_code=7"
    },
    {
      "command": "python -m friction run --log <tmp>/adv.jsonl -- no-such-cmd-xyz",
      "status": "pass",
      "output": "exit 127; event recorded; diagnostic printed twice"
    },
    {
      "command": "python -m friction run --log <tmp>/adv.jsonl --timeout 0.2 -- python -c \"import time; time.sleep(30)\"",
      "status": "pass",
      "output": "exit 124; timed_out=true in event"
    },
    {
      "command": "python -m friction run --log <tmp>/perm.jsonl -- \"C:\\\\Windows\"",
      "status": "pass",
      "output": "exit 126; permission-denied event recorded"
    },
    {
      "command": "python -m friction report --in <tmp>/adv.jsonl --format json  # 3 valid events + one 'garbage' line",
      "status": "pass",
      "output": "events=3, bad_lines=1, exit 0"
    },
    {
      "command": "python -m friction report --in <tmp>/badutf.jsonl",
      "status": "pass",
      "output": "exit 2; 'event log is not valid UTF-8'"
    },
    {
      "command": "python -m pip wheel . --no-deps --no-build-isolation -w <tmp>/wheels; python -m venv <tmp>/venv; <tmp>/venv/Scripts/python.exe -m pip install --no-index --no-deps <tmp>/wheels/agent_friction_log-1.0.0-py3-none-any.whl; <tmp>/venv/Scripts/friction.exe --version",
      "status": "pass",
      "output": "friction 1.0.0; installed console script run+report OK"
    },
    {
      "command": "python -m friction run --log <tmp>/inf3.jsonl --timeout 1e400 -- python <tmp>/slowchild.py",
      "status": "fail",
      "output": "OverflowError traceback (subprocess int(inf)); exit 1; no event written"
    },
    {
      "command": "python -m friction run --log <tmp>/nan2.jsonl --timeout nan -- python <tmp>/slowchild.py",
      "status": "fail",
      "output": "exit 2; 'cannot convert float NaN to integer'; no event written"
    },
    {
      "command": "GitHub Actions workflow (not executed locally)",
      "status": "not_run",
      "output": ".github/workflows/ci.yml configures ubuntu/windows x Python 3.10/3.11/3.12 with pip install -e \".[dev]\" then pytest"
    }
  ],
  "blocking": [],
  "non_blocking": [
    {
      "file": "friction/cli.py, friction/runner.py",
      "issue": "`_positive_float` only rejects values <= 0, so `nan`/`inf` pass. `--timeout 1e400` (float inf) reaches `subprocess.Popen.wait` after the child is spawned and raises an uncaught OverflowError (traceback, exit 1, no event); `--timeout nan` raises ValueError, which the CLI catches as exit 2 after the child is spawned, also without writing an event or calling `_terminate`. Both paths bypass the runner's normal cleanup/recording.",
      "fix": "Reject non-finite values with `math.isfinite` in `cli._positive_float` and in `execute` before `Popen` (exit 2 as invalid usage)."
    },
    {
      "file": "friction/runner.py",
      "issue": "`execute(..., session=\"\")` accepts an empty session and writes an event whose `session` is empty; `Event.from_dict` requires a non-empty session, so a later `friction report` counts that valid-looking event as a bad line and silently drops it. Verified: three events written, `load_events` returned 2 events and 1 bad line. The CLI guards this, but the documented runner API does not.",
      "fix": "Validate `session` in `execute` (non-empty after strip) or enforce the same invariant in `Event`/`append_event` so the writer and reader agree."
    },
    {
      "file": "friction/redact.py",
      "issue": "Common credential shapes are not redacted (verified by direct calls): `deploy --token supersecretvalue` (space-separated flag), `curl -u alice:hunter2 ...`, `redis://:s3cr3t@localhost:6379/0` (empty user), and JSON `{\"password\": \"hunter2\"}` (quoted key). The README promises only `=`/`:` forms and calls redaction best-effort, so this is not a spec violation, but the quoted-value alternative in `_KEY_VALUE_RE` suggests quoted JSON keys were intended.",
      "fix": "Support `\"key\"\\s*:` keys and whitespace-separated credential flags (`--token VALUE`, `-u user:pass`), or explicitly document these known gaps."
    },
    {
      "file": "friction/model.py",
      "issue": "`_POSIX_ABSOLUTE_RE` treats every token starting with `/` as a path: `msbuild /p:Configuration=Debug` and `/p:Configuration=Release` both normalize to `msbuild <path>`; `cl /O2 x.c` and `cl /Od x.c` both become `cl <path> x.c`. This merges distinct Windows build commands and can fabricate repeat-failure/flaky findings. Absolute script arguments also merge (`python C:/repo/a.py` and `python C:/repo/b.py` both `python <path>`), verified to produce a false 2-failure cluster.",
      "fix": "Only treat `/...` as a path when it looks path-like (e.g., contains another `/`/`\\` or a path segment), and at minimum add a Windows `/option` regression test; document the absolute-argument trade-off."
    },
    {
      "file": "friction/runner.py",
      "issue": "On spawn failure the diagnostic is emitted twice to stderr: once via `_warn` and once via `_write_chunk(err_sink, message)`. Verified with `friction run -- no-such-cmd-xyz` (two identical 'command not found' lines).",
      "fix": "Emit the message once (keep `_warn` only when the stderr sink is unavailable, or drop the `_write_chunk` duplicate)."
    },
    {
      "file": "README.md",
      "issue": "The Features bullet says Markdown/JSON reports have 'no timestamps', but both formats deliberately include raw event timestamps (first/last seen, slow-outlier ts). The later Analysis-rules prose clarifies that only the generation time is excluded, so the bullet is inaccurate as written.",
      "fix": "Reword the bullet to 'no report-generation timestamps' (or equivalent)."
    }
  ],
  "checked": [
    "friction/*.py: cli, runner, model, analyze, report, redact, __main__, __init__",
    "tests/*.py: conftest, test_cli, test_runner, test_model, test_analyze, test_report, test_redact",
    "README.md, pyproject.toml, .github/workflows/ci.yml, .gitignore, CHANGELOG.md, SECURITY.md, CONTRIBUTING.md, BUILD.md, LICENSE",
    "demo/events.jsonl, demo/expected-report.md, demo/expected-report.json",
    "ran full pytest in the repo and in a cache-free temp copy of the checkout",
    "ran README quickstart (run + report) and demo reports from a temp copy; cmp both formats twice and against expected files",
    "probed CLI exit codes 7/127/124/126/300, bad lines, invalid UTF-8, missing file/directory, and unwritable-log behavior",
    "probed redaction shapes and signature normalization directly; probed --timeout nan/inf/1e400",
    "built a wheel with --no-build-isolation, installed it into a fresh venv with --no-index, and exercised the friction console script",
    "did not modify project files; scratch artifacts were created only in a temp directory (pytest caches are local/ignored)"
  ],
  "policy_ok": true
}
<<<END_LITTLETREE_REVIEW>>>

```
