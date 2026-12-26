# 0004 - Test the voice judge before trusting its scores

Status: accepted 2026-12-26

## Context

Brown is told the voice rules, its reviewer checks the voice rules and `voice_adherence` scores the voice rules. In the December smoke run that judge gave 1.0 on every criterion, with the same model writing and judging. Nobody had checked whether it can tell Ricardo's writing from a clean text with no personality.

## What was measured

`evals/likeness.py` takes 21 passages from the 12 `extended` posts and compares them with fakes. The `test` posts were not used.

- **null**: the same passage rewritten by Gemini 3.7 Flash as neutral prose that follows the mechanical rules.
- **impostor**: 20 passages by another author, from the course dataset.
- **brown**: 8 passages from three Brown drafts, against the published version of the same post.
- **copyedit**: Ricardo's passage with only spelling and grammar fixed.

`voice_adherence` (Gemini 3.7 Flash) on the 12 posts, rebuilt from the same passages:

| Text | Mean of the six criteria |
| --- | --- |
| Ricardo | 0.82 |
| null | 0.81 |

The likeness judge reads four reference passages by Ricardo first. A pair counts only when the judge is right in both orders:

| Question | Claude Opus 5.5 | Gemini 3.7 Flash |
| --- | --- | --- |
| Pair: Ricardo or null | 21/21 | 20/21 |
| Pair: Ricardo copyedited or null | 21/21 | 20/21 |
| Pair: Ricardo or Brown | 8/8 | 5/8 |
| Pair: Ricardo copyedited or Brown | 8/8 | 5/8 |
| Single: Ricardo accepted | 20/21 | 20/21 |
| Single: null rejected | 9/21 | 10/21 |
| Single: impostor rejected | 20/20 | 18/20 |

In the first run the judge mostly quoted typos and non-native slips. A writer tuned against that would learn to make mistakes, so the prompt now forbids citing them and the copyedit control was added. The table is the second run.

## Decision

- `voice_adherence` is reported but does not decide. Earlier voice scores, including the December writer bake-off, do not rank models by voice.
- Likeness is asked as a pair, never about one passage alone: alone, both judges accept about half of the bland copies.
- Ricardo's blind pick between two drafts decides whether a change helps. The finish line is in section 15 of the capstone plan.

## Limits

- Ricardo has not labelled any of these passages. The judge finds the author; it does not know which draft Ricardo would prefer.
- Brown loses 8 of 8 against Claude, so this score cannot show small progress yet.
- Samples are small. The 95% interval for 8/8 starts at 68%, and for 5/8 it runs from 31% to 86%.
- The prompt was changed once after seeing results on the same passages.
- The Claude judge runs through the Claude Code CLI and a personal login. For CI, `gemini-*` models run with Google credentials only, but Gemini 3.7 Flash misses 3 of 8 Brown drafts. Claude on Vertex AI returned a quota error (HTTP 429).
