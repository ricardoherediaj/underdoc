# Evals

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
