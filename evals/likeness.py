"""Can a judge tell Ricardo's writing from a copy? Calibrate it before trusting its scores.

The voice_adherence judge checks rules, so clean text with no personality can pass it. The likeness judge
instead reads reference passages by Ricardo and answers one of two questions:

- single: did the same author write this passage? (yes/no)
- pair: which of these two passages on the same topic did the author write? Asked in both orders, and
  a pair counts as correct only when both answers are right.

It is tested on passages whose author is known:

- human: Ricardo's published posts (should pass)
- copyedit: the same posts with only spelling and grammar fixed (should pass). Without this control a judge
  can win by spotting typos, and a writer tuned against it would learn to make mistakes.
- null: the same passages rewritten by the writer model as clean, rule-abiding, bland prose (should fail)
- impostor: another author's articles on nearby topics (should fail)
- brown: Brown's drafts against the published version of the same post (pairs only)

Pairs run twice, with the published text as it is and copyedited.

Only the `extended` posts are used. The `test` posts stay sealed for the final baseline.

    uv run --all-packages --env-file .env python -m evals.likeness --out outputs/evals/likeness
"""

import argparse
import difflib
import hashlib
import json
import math
import re
import statistics
import subprocess
import tempfile
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from evals.dataset import REPO_ROOT, Sample, load_dataset
from evals.judges import BrownMetricJudge, CriterionScore, JudgeVerdict, fingerprint

DATASET_DIR = REPO_ROOT / "packages" / "brown" / "inputs" / "evals" / "underdoc_dataset"
IMPOSTOR_DIR = REPO_ROOT / "packages" / "brown" / "inputs" / "evals" / "dataset" / "data"
DEFAULT_JUDGE = "claude-opus-5-5"
DEFAULT_WRITER = "gemini-3.7-flash"
MIN_WORDS, MAX_WORDS = 90, 260
# At or above this ratio a draft passage is still Brown's text in the published post, so there is nothing to tell apart.
SAME_TEXT_RATIO = 0.7
# Below this share of common words, two passages of one post are about different things.
SAME_TOPIC_OVERLAP = 0.15
# Lines that name the author or the writer without being prose: subscribe boxes, sign-offs and Brown's slot markers.
GIVEAWAY = re.compile(
    r"\[[A-Z][A-Z_ ]+(:[^\]]*)?\]|.*\bsubscribe(r|rs)?\b.*|(till|see you)\b.{0,20},|(best|cheers|thanks),|ricardo( heredia)?\.?",
    re.IGNORECASE,
)


class SingleVerdict(BaseModel):
    evidence: str
    same_author: bool


class PairVerdict(BaseModel):
    evidence: str
    author_wrote: Literal["A", "B"]


# (system prompt, user prompt, response schema) -> validated response
Judge = Callable[[str, str, type[BaseModel]], BaseModel]
Writer = Callable[[str], str]


class Item(BaseModel):
    source: str
    kind: Literal["human", "copyedit", "null", "impostor"]
    text: str


class Pair(BaseModel):
    source: str
    kind: Literal["null", "brown", "copyedit vs null", "copyedit vs brown"]
    human: str
    other: str


class Rate(BaseModel):
    hits: int
    total: int

    @property
    def interval(self) -> tuple[float, float]:
        """95% Wilson interval, which stays honest on small samples and at 0% or 100%."""
        if not self.total:
            return (0.0, 1.0)
        z, n, p = 1.96, self.total, self.hits / self.total
        center, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
        return ((center - half) / (1 + z * z / n), (center + half) / (1 + z * z / n))

    def __str__(self) -> str:
        low, high = self.interval
        return f"{self.hits}/{self.total} ({self.hits / self.total:.0%}, 95% {low:.0%}-{high:.0%})" if self.total else "n/a"


SYSTEM = (
    "You compare authorship. Judge how a person writes: what they notice, how they move between ideas, sentence joins, "
    "asides, opinions, word choices. Topic is not evidence. Typos, grammar slips and punctuation are not evidence either: "
    "an editor may have fixed or missed them, so never cite one."
)

SINGLE_PROMPT = """These passages were all written by one author:

{references}

Did the same author write this passage?

<passage>
{passage}
</passage>

Quote the words that decided it as evidence, then answer."""

PAIR_PROMPT = """These passages were all written by one author:

{references}

One of the two passages below is by the same author. The other covers the same topic but was written by someone else.

<A>
{a}
</A>

<B>
{b}
</B>

Quote the words that decided it as evidence, then say which passage the author wrote."""

NULL_PROMPT = """Rewrite this newsletter passage as clear, competent, neutral prose with no personality.

Keep every fact, name, number and first-person claim. Keep the first person singular. Add nothing.
Keep the length within 10% of {words} words and keep short paragraphs of one to three sentences.
Do not use em dashes, semicolons, hype words, rhetorical questions, jokes, slang or asides.
Return only the rewritten passage.

<passage>
{passage}
</passage>"""


COPYEDIT_PROMPT = """Copyedit this newsletter passage. Fix only spelling, grammar, punctuation and wrong word forms.

Keep the wording, sentence order, sentence length, fragments, slang, jokes and asides exactly as they are.
If a sentence is already correct, return it unchanged. Return only the passage.

<passage>
{passage}
</passage>"""


def clean(markdown: str) -> str:
    """Reduce a post to its prose, so formatting and typography cannot give the author away."""
    text = re.sub(r"\A---\n.*?\n---\n", "", markdown, flags=re.DOTALL)
    text = re.sub(r"^```.*?^```[^\n]*$", "", text, flags=re.DOTALL | re.MULTILINE)
    text = re.sub(r"\[?!\[[^\]]*\]\([^)]*\)(\]\([^)]*\))?", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>\n]+>|https?://\S+", "", text)
    text = re.sub(r"[*`]|(?<!\w)_|_(?!\w)", "", text)
    return text.translate(str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "\u00a0": " "}))


def passages(markdown: str) -> list[str]:
    """Split a post into passages of consecutive prose paragraphs, never crossing a heading."""
    found, current = [], []

    def flush() -> None:
        if len(" ".join(current).split()) >= MIN_WORDS:
            found.append("\n\n".join(current))
        current.clear()

    for block in re.split(r"\n\s*\n", clean(markdown)):
        block = block.strip()
        if not block or GIVEAWAY.fullmatch(" ".join(block.split())) or re.match(r"[-+>|]|\d+\.\s", block):  # lists, quotes, tables
            continue
        if block.startswith("#"):
            flush()
            continue
        if current and len(" ".join([*current, block]).split()) > MAX_WORDS:
            flush()
        current.append(" ".join(block.split()))
    flush()
    return found


def spread(items: list[str], count: int) -> list[str]:
    """Pick `count` items evenly across the list, so a post is not represented only by its intro."""
    if len(items) <= count:
        return items
    return [items[(2 * i + 1) * len(items) // (2 * count)] for i in range(count)]


def posts(split: str) -> dict[str, str]:
    metadata = json.loads((DATASET_DIR / "metadata.json").read_text(encoding="utf-8"))
    return {
        Path(entry["directory"]).name: (DATASET_DIR / entry["directory"] / "article_ground_truth.md").read_text(encoding="utf-8")
        for entry in metadata
        if entry["split"] == split
    }


def references(count: int = 4) -> list[str]:
    """Passages from the few-shot posts, which are never scored."""
    found = [spread(passages(text), count // 2) for text in posts("few_shot").values()]
    return [passage for group in found for passage in group]


def _overlap(a: str, b: str) -> float:
    """Share of distinct longer words two passages have in common: a cheap check that they cover the same thing."""
    left, right = ({word for word in re.findall(r"\w+", text.lower()) if len(word) > 3} for text in (a, b))
    return len(left & right) / len(left | right) if left | right else 0.0


def draft_pairs(source: str, draft: str, published: str) -> list[Pair]:
    """Pair each published passage with the draft passage that covers the same content, best matches first.

    Passages with no counterpart are dropped, and so is text that survived the edit: there is nothing to tell apart.
    """
    drafted, final = passages(draft), passages(published)
    ranked = sorted(((_overlap(h, o), i, j) for i, h in enumerate(final) for j, o in enumerate(drafted)), reverse=True)
    pairs, used_final, used_draft = [], set(), set()
    for overlap, i, j in ranked:
        if overlap < SAME_TOPIC_OVERLAP or i in used_final or j in used_draft:
            continue
        used_final.add(i)
        used_draft.add(j)
        if difflib.SequenceMatcher(None, drafted[j], final[i], autojunk=False).ratio() < SAME_TEXT_RATIO:
            pairs.append(Pair(source=f"{source}#{i}", kind="brown", human=final[i], other=drafted[j]))
    return pairs


def _references_block(refs: list[str]) -> str:
    return "\n\n".join(f"<reference>\n{ref}\n</reference>" for ref in refs)


def judge_single(judge: Judge, refs: list[str], text: str) -> bool:
    prompt = SINGLE_PROMPT.format(references=_references_block(refs), passage=text)
    return judge(SYSTEM, prompt, SingleVerdict).same_author


def judge_pair(judge: Judge, refs: list[str], pair: Pair) -> list[str]:
    """Return who the judge picked in each order: human shown first, then human shown second."""
    block = _references_block(refs)
    first = judge(SYSTEM, PAIR_PROMPT.format(references=block, a=pair.human, b=pair.other), PairVerdict).author_wrote
    second = judge(SYSTEM, PAIR_PROMPT.format(references=block, a=pair.other, b=pair.human), PairVerdict).author_wrote
    return ["human" if first == "A" else "other", "human" if second == "B" else "other"]


def summarize(singles: Iterable[tuple[str, bool]], pairs: Iterable[tuple[str, list[str]]]) -> dict[str, Rate]:
    """Rates where higher is always better: real posts accepted, fakes rejected, pairs right in both orders."""
    singles, pairs = list(singles), list(pairs)
    rates = {}
    for kind in dict.fromkeys(kind for kind, _ in singles):
        answers = [same for k, same in singles if k == kind]
        real = kind in ("human", "copyedit")
        hits = sum(answers) if real else len(answers) - sum(answers)
        rates[f"single/{kind} {'accepted' if real else 'rejected'}"] = Rate(hits=hits, total=len(answers))
    for kind in dict.fromkeys(kind for kind, _ in pairs):
        picks = [p for k, p in pairs if k == kind]
        rates[f"pair/{kind} both orders right"] = Rate(hits=sum(p == ["human", "human"] for p in picks), total=len(picks))
    return rates


def claude_judge(model: str = DEFAULT_JUDGE) -> Judge:
    """Judge through the Claude Code CLI: another model family than the Gemini writer, with no extra API key."""

    def call(system: str, prompt: str, schema: type[BaseModel]) -> BaseModel:
        command = ["claude", "-p", "--safe-mode", "--tools", "", "--no-session-persistence", "--model", model]
        command += ["--system-prompt", system, "--output-format", "json", "--json-schema", json.dumps(schema.model_json_schema())]
        # An empty folder: the judge must not see this repo's voice rules or corpus.
        with tempfile.TemporaryDirectory() as empty:
            done = subprocess.run(command, check=False, input=prompt, capture_output=True, text=True, timeout=300, cwd=empty)
        if done.returncode:
            raise RuntimeError(f"claude exited {done.returncode}: {(done.stderr or done.stdout)[-500:]}")
        response = json.loads(done.stdout)
        if response.get("is_error") or not response.get("structured_output"):
            raise RuntimeError(f"claude returned no verdict: {done.stdout[-500:]}")
        return schema.model_validate(response["structured_output"])

    return call


def gemini_judge(model: str) -> Judge:
    """Judge through the Gemini API or Vertex AI: only environment credentials, so it can run unattended."""
    from google import genai

    client = genai.Client()

    def call(system: str, prompt: str, schema: type[BaseModel]) -> BaseModel:
        config = {"system_instruction": system, "temperature": 0.0, "response_mime_type": "application/json", "response_schema": schema}
        return schema.model_validate_json(client.models.generate_content(model=model, contents=prompt, config=config).text or "")

    return call


def build_judge(model: str) -> Judge:
    return gemini_judge(model) if model.startswith("gemini-") else claude_judge(model)


def gemini_writer(model: str = DEFAULT_WRITER) -> Writer:
    from google import genai  # installed with packages/brown; reads GOOGLE_* from the environment

    client = genai.Client()

    def call(prompt: str) -> str:
        text = client.models.generate_content(model=model, contents=prompt).text
        if not text:
            raise RuntimeError("the writer model returned no text")
        return clean(text).strip()

    return call


def cached_judge(judge: Judge, folder: Path, label: str) -> Judge:
    """Store each verdict by its exact input, so a rerun resumes and a changed prompt is judged again."""

    def call(system: str, prompt: str, schema: type[BaseModel]) -> BaseModel:
        key = hashlib.sha256(f"{label}\0{schema.__name__}\0{system}\0{prompt}".encode()).hexdigest()[:20]
        path = folder / f"{key}.json"
        if path.exists():
            return schema.model_validate_json(path.read_text(encoding="utf-8"))
        verdict = judge(system, prompt, schema)
        folder.mkdir(parents=True, exist_ok=True)
        path.write_text(verdict.model_dump_json(indent=2), encoding="utf-8")
        return verdict

    return call


def rewrite(writer: Writer, template: str, text: str, folder: Path, label: str) -> str:
    prompt = template.format(words=len(text.split()), passage=text)
    path = folder / f"{hashlib.sha256(f'{label}\0{prompt}'.encode()).hexdigest()[:20]}.md"
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        path.write_text(writer(prompt), encoding="utf-8")
    return path.read_text(encoding="utf-8")


class LikenessJudge:
    """Offline eval score: the share of a draft's passages that the judge takes for Ricardo's writing.

    Reported, never used to decide: asked about one passage alone, the judge rejects only 9 of 21 bland copies
    (docs/build-log/0004-voice-judge-calibration.md).
    """

    name = "likeness"

    def __init__(self, ask: Judge) -> None:
        self.ask = ask
        self.references = references()
        self.fingerprint = fingerprint(SYSTEM, SINGLE_PROMPT, json.dumps(SingleVerdict.model_json_schema()), *self.references)

    def applies(self, sample: Sample) -> bool:
        return True

    def __call__(self, sample: Sample, draft: str) -> JudgeVerdict:
        found = passages(draft)
        if not found:
            raise ValueError(f"the draft of {sample.slug} has no passage long enough to judge")
        with ThreadPoolExecutor(4) as pool:
            accepted = list(pool.map(lambda passage: judge_single(self.ask, self.references, passage), found))
        score = CriterionScore(name="passages", score=sum(accepted) / len(found), reason=f"{sum(accepted)} of {len(found)} accepted")
        return JudgeVerdict(metric=self.name, criteria=[score])


def score_rules(items: list[Item], judge_model: str) -> dict[str, dict[str, float]]:
    """Score the same passages with Brown's rule-based voice_adherence judge: mean per criterion for each kind."""
    samples = {sample.slug: sample for sample in load_dataset(include_reserved=True)}
    judge = BrownMetricJudge("voice_adherence", judge_model)
    judge.load()  # it changes the working directory while loading, so it must not happen inside the threads
    means = {}
    for kind in dict.fromkeys(item.kind for item in items):
        articles: dict[str, list[str]] = {}
        for item in items:
            if item.kind == kind:
                articles.setdefault(item.source.split("#")[0], []).append(item.text)
        drafts = {
            slug: "# Post\n\n" + "\n\n".join(f"## Part {n}\n\n{text}" for n, text in enumerate(texts, 1))
            for slug, texts in articles.items()
        }
        with ThreadPoolExecutor(4) as pool:
            verdicts = list(pool.map(lambda pair: judge(samples[pair[0]], pair[1]), drafts.items()))
        scores: dict[str, list[float]] = {}
        for verdict in verdicts:
            for criterion in verdict.criteria:
                scores.setdefault(criterion.name, []).append(criterion.score)
        means[kind] = {name: statistics.fmean(values) for name, values in scores.items()}
    return means


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evals.likeness", description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("outputs/evals/likeness"))
    parser.add_argument("--judge-model", default=DEFAULT_JUDGE, help="gemini-* uses the Google API; any other name uses the Claude CLI.")
    parser.add_argument("--writer-model", default=DEFAULT_WRITER)
    parser.add_argument("--per-post", type=int, default=2, help="Passages taken from each extended post.")
    parser.add_argument("--draft", nargs=2, action="append", default=[], metavar=("DRAFT", "PUBLISHED"), help="A Brown draft pair.")
    parser.add_argument(
        "--rules-judge", metavar="MODEL", help="Also score human and null with voice_adherence, e.g. google_genai:gemini-3.7-flash."
    )
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args(argv)

    refs = references()
    judge = cached_judge(build_judge(args.judge_model), args.out / "verdicts", args.judge_model)
    writer = gemini_writer(args.writer_model)
    human = [
        Item(source=f"{slug}#{i}", kind="human", text=text)
        for slug, post in posts("extended").items()
        for i, text in enumerate(spread(passages(post), args.per_post))
    ]
    impostors = [
        Item(source=f"{path.parent.name}#{i}", kind="impostor", text=text)
        for path in sorted(IMPOSTOR_DIR.glob("*/article_ground_truth.md"))
        for i, text in enumerate(spread(passages(path.read_text(encoding="utf-8")), args.per_post))
    ]
    brown = [
        pair
        for draft, published in args.draft
        for pair in draft_pairs(
            Path(draft).parent.name, Path(draft).read_text(encoding="utf-8"), Path(published).read_text(encoding="utf-8")
        )
    ]

    with ThreadPoolExecutor(args.workers) as pool:

        def rewrite_all(template: str, texts: list[str]) -> list[str]:
            return list(pool.map(lambda text: rewrite(writer, template, text, args.out / "rewrites", args.writer_model), texts))

        nulls = [
            h.model_copy(update={"kind": "null", "text": t})
            for h, t in zip(human, rewrite_all(NULL_PROMPT, [h.text for h in human]), strict=True)
        ]
        copyedits = [
            h.model_copy(update={"kind": "copyedit", "text": t})
            for h, t in zip(human, rewrite_all(COPYEDIT_PROMPT, [h.text for h in human]), strict=True)
        ]
        raw = [Pair(source=h.source, kind="null", human=h.text, other=n.text) for h, n in zip(human, nulls, strict=True)] + brown
        edited = [
            Pair(source=p.source, kind=f"copyedit vs {p.kind}", human=text, other=p.other)
            for p, text in zip(raw, rewrite_all(COPYEDIT_PROMPT, [p.human for p in raw]), strict=True)
        ]
        pairs = raw + edited
        items = human + copyedits + nulls + impostors
        same = list(pool.map(lambda item: judge_single(judge, refs, item.text), items))
        picks = list(pool.map(lambda pair: judge_pair(judge, refs, pair), pairs))

    rates = summarize([(i.kind, s) for i, s in zip(items, same, strict=True)], [(p.kind, x) for p, x in zip(pairs, picks, strict=True)])
    report = {
        "judge": args.judge_model,
        "writer": args.writer_model,
        "references": len(refs),
        "rates": {name: rate.model_dump() for name, rate in rates.items()},
        "singles": [{**i.model_dump(), "same_author": s} for i, s in zip(items, same, strict=True)],
        "pairs": [{**p.model_dump(), "picks": x} for p, x in zip(pairs, picks, strict=True)],
    }
    if args.rules_judge:
        report["voice_adherence"] = score_rules(human + nulls, args.rules_judge)
    # The summary has no passages, so it can be committed; the report quotes unpublished drafts.
    summary = {key: value for key, value in report.items() if key not in ("singles", "pairs")}
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (args.out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n".join(f"{name}: {rate}" for name, rate in rates.items()))
    for kind, means in report.get("voice_adherence", {}).items():
        print(f"voice_adherence/{kind}: {statistics.fmean(means.values()):.2f} {means}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
