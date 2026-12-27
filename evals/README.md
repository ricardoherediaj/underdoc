# Evals

## Offline run (s3-007)

Brown writes a draft for each selected post from its brief, and the judges score the draft. Every score goes from 0 to 1, higher is better.

| Judge | What it measures | Model |
| --- | --- | --- |
| `supported_facts` | Share of sentences that the brief, the author's notes and the research support. Only for posts with notes. | Claude, through the Claude CLI |
| `likeness` | Share of passages the judge takes for Ricardo's writing. Calibrated in [calibrations/](calibrations/). | Claude, through the Claude CLI |
| `voice_adherence` | The written voice rules, per section. | `--judge-model` |
| `follows_gt` | Closeness to the published post. Reported, but it does not decide. | `--judge-model` |
| `user_intent` | The brief and the research were followed. Only for posts with real research. | `--judge-model` |

```sh
# noise: the 5 noise posts, 5 drafts each (paid: Brown writes 25 drafts, about $0.21 each at the December 2026 price)
uv run --all-packages --env-file .env python -m evals.run run --name baseline --noise-subset --repeats 5
# a later change, against that baseline and its noise
uv run python -m evals.run compare --new outputs/evals/<new> --baseline outputs/evals/baseline --noise outputs/evals/baseline
```

Drafts and verdicts are cached, so a run that stops can be started again, and a new judge can be added to old drafts for free. To go faster, start one process per post with `--posts <slug>` and the same `--name`, then run the command once without `--posts` to put the results together.

The briefs in Brown's dataset are short on purpose and hold no facts about the author. [notes/](notes/) adds what Ricardo would have said in the interview for the 5 noise posts. The notes come from the published posts, reworded so that they share no 8 words in a row with them (a test checks it).

## Online section survival (s3-008)

What share of a draft's sections survive into the published post. Definition: [capstone plan, section 7](../docs/product/capstone-plan.md#online-metrics-per-real-post).

```sh
uv run python -m evals.section_survival drafts/<slug>/snapshot_brown.md drafts/<slug>/published_rss.md
# or
make survival DRAFT=drafts/<slug>/snapshot_brown.md PUBLISHED=drafts/<slug>/published_rss.md
```

- `snapshot_brown.md`: Brown's draft, saved read-only before any hand edit.
- `published_rss.md`: the published post as markdown, taken from the Substack RSS feed.

Both live in `drafts/<slug>/`, which is gitignored. The script prints one line per draft section (ratio, survived or rewritten, how it was matched) and the rate. No model or API key is needed.

Test: `uv run pytest evals/ -q` (also part of `./init.sh`).
