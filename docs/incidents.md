# Incidents

Real bugs from this repo's history, each with a regression test that points at the bad code. These are the
first cases for measuring a review agent: given the bad commit's diff, does it catch the bug?

Each test was run twice in a temporary worktree outside the repo: on the bad code (it must fail) and on the
fix (it must pass). "Bad commit" is the parent of the fix. For incidents 6 and 7 the fix lives in Brown's
pre-import history (git subtree, different paths), so the bad code was rebuilt by reverse-applying the fix on
`origin/main` (e6f86ad) instead of checking out the parent.

Root tests live in `tests/regressions/`, Brown tests in `packages/brown/tests/brown/regressions/`. Both run in
`./init.sh` and in CI (`Tests (underdoc)` and `Tests (brown)`).

## 1. sk- secret pattern flagged "task-decomposition"

- Date: 2026-12-05
- What broke: the certification report's "no secrets in committable files" item failed on main, listing Brown eval files.
- Root cause: `SECRET_PATTERNS` in `scripts/check_certification.py` used `sk-[A-Za-z0-9_-]{16,}` with no token start, so the `sk-` inside `task-decomposition-and-smaller-llms...` in Brown's eval URLs matched.
- Fix: PR #12, `(?<![A-Za-z0-9])sk-...`.
- Bad commit: `aefee9e49a4230d0cc9ef248bb306584ff483e9c`. Fixed commit: `b3d4b934b2a9a84e3e535c0b8e9515a3ebfc81e9`.
- Test: `tests/regressions/test_incident_1_sk_pattern_token_start.py`
- Bad: `1 failed, 1 passed` (`test_incident_1_sk_inside_a_word_is_not_a_secret`: `assert not True`). Fixed: `2 passed`.

## 2. Approval tool always failed closed in Claude Code

- Date: 2026-12-05
- What broke: `approve_angle_and_structure` returned `unsupported` in every Claude Code session, so no post could be approved.
- Root cause: Claude Code 2.1.317 negotiates MCP 2026-07-28, where servers cannot push requests; the tool only used `ctx.elicit`, which raises on that protocol. It needed to return an `InputRequiredResult` and read `ctx.input_responses`.
- Fix: PR #11.
- Bad commit: `a85e52567c52f4b6215273b306ab3400d9bcaf9c`. Fixed commit: `aefee9e49a4230d0cc9ef248bb306584ff483e9c`.
- Test: `tests/regressions/test_incident_2_approval_modern_protocol.py`
- Bad: `1 failed` (`'unsupported' == 'approved'`, "elicitation via server-initiated requests is unavailable on 2026-07-28 connections"). Fixed: `1 passed`.

## 3. Post prompt got "unknown bucket 'use'"

- Date: 2026-12-05
- What broke: `/mcp__underdoc__post_angle_and_structure "I use AI agents ..."` failed with `unknown bucket 'use'`.
- Root cause: Claude Code splits prompt arguments on whitespace, ignores quotes and drops extra words, so the second word of the idea landed in `bucket`. The prompt declared `idea, bucket, examples`.
- Fix: PR #17, one free-text `request` argument with an optional leading `bucket:<slug>`.
- Bad commit: `95ca7998b4615f8c806d46d62caa432bda46f62d`. Fixed commit: `bae9376b4e0393859b52056d63cd29033ba51826`.
- Test: `tests/regressions/test_incident_3_prompt_whitespace_split.py` (simulates Claude Code's split against the declared arguments).
- Bad: `2 failed` (`unknown bucket 'use'` and `unknown bucket 'How'`). Fixed: `2 passed`.

## 4. CI broke when ubuntu-latest moved to 26.04

- Date: 2026-12-05
- What broke: every CI job failed at Set up Python: "The version 3.14.0 with architecture x64 was not found for Ubuntu 26.04".
- Root cause: `.github/workflows/ci.yml` ran on `ubuntu-latest`, which moved to 26.04, and `actions/setup-python` has no 3.14.0 build there.
- Fix: PR #6, every job pinned to `ubuntu-24.04`.
- Bad commit: `9e5577dbd8ae2215357f412c964f64f3a80967da`. Fixed commit: `48116f3e978cddec02271eef88473265a7708f38`.
- Test: `tests/regressions/test_incident_4_ci_runner_pinned.py` (parses `.github/workflows/*.yml`; fails on `ubuntu-latest` or any runner without a version).
- Bad: `1 failed` (all four jobs listed: `ci.yml:qa runs-on ubuntu-latest`, ...). Fixed: `1 passed`.

## 5. Brown's slop gate could not run and the pipeline went on

- Date: 2026-12-05
- What broke: with the slop gate enabled but no runnable `checks/check.py`, the workflow graph built and the writer ran; the failure only showed later in the run.
- Root cause: nothing validated the gate when the graph was built; `build_slop_gate` was only called inside the review step.
- Fix: PR #15, `resolve_slop_gate_harness_path` called from `build_generate_article_workflow` and `build_edit_article_workflow`.
- Bad commit: `bae9376b4e0393859b52056d63cd29033ba51826`. Fixed commit: `4a57e931167380ff4d2aef7dd91bbbc4bc3ac484`.
- Test: `packages/brown/tests/brown/regressions/test_incident_5_slop_gate_fail_fast.py`
- Bad: `2 failed` (`DID NOT RAISE` for both workflows). Fixed: `2 passed`.

## 6. Writer model returned content_filter with no text

- Date: 2026-10-24 (deepseek-v4.1-flash); recurred 2026-12-05 (deepseek-v4-pro via OpenCode Go).
- What broke: the writer got `finish_reason: content_filter` and empty text. Before the fix, the empty answer would be rendered as an empty article.
- Root cause: `ArticleWriter.ainvoke` did not check for empty model output.
- Fix: d494073 (Brown, before the subtree import) raises `EmptyModelOutputException` with the finish reason. On 2026-12-05 this handling worked: the run stopped and named `content_filter`. The model switch for that recurrence, PR #22, was merged on 2026-12-12 and later superseded by the switch to Gemini ([0007](build-log/0007-brown-gemini-writer.md)). Neither switch is tested here.
- Bad commit: `6c876ae0a19cfb4a1995eade6d0490e8307e3b84`. Fixed commit: `d4940737b5b310dbe553ae9431a9c2968c389df7`.
- Test: `packages/brown/tests/brown/regressions/test_incident_6_content_filter_empty_output.py`
- Bad (d494073 reverse-applied on e6f86ad): `1 failed` (`DID NOT RAISE`). Fixed (e6f86ad): `1 passed`.

## 7. A placeholder media call killed the whole article

- Date: 2026-10-24
- What broke: the media orchestrator emitted a mermaid call with only `"No diagram needed"`; the tool's `ValidationError` failed `generate_media_items`, and the retry policy repeated it three times before the article failed.
- Root cause: `generate_media_items` awaited every tool call with `asyncio.gather` and no handling for invalid arguments.
- Fix: 1b49456 (Brown, before the subtree import), `invoke_media_job` skips a call with invalid arguments.
- Bad commit: `d4940737b5b310dbe553ae9431a9c2968c389df7`. Fixed commit: `1b49456ff3eee9f9baa829da639e87a26ec46520`.
- Test: `packages/brown/tests/brown/regressions/test_incident_7_media_job_invalid_args.py` (runs the real `generate_media_items` task with a fake orchestrator).
- Bad (1b49456 reverse-applied on e6f86ad with `git apply -R -3`): `1 failed` (`ValidationError ... description_of_the_diagram Field required`). Fixed (e6f86ad): `1 passed`.

## Considered, not added

Other `fix` commits in Brown's history (a8c1100 structured output via function calling, d9d6ca1 OpenCode Go session header, 9b3273c reviewer grounding) and the `fix(evals)` commits change model wiring, prompts or eval scoring. They have no offline behavior a focused test can check without a model. No revert commits exist on main.
