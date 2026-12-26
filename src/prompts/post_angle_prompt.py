"""The HITL prompt for a new post (s3-003): Ricardo's own words, then angle and structure, writing only after approval.

The prompt inlines the voice resources it needs (Context-Augmented Generation), because most MCP
clients do not load resources on their own: the skill rules, the structure reference for the
post's bucket and a few corpus posts as voice examples. Each block names its voice:// URI.

The prompt takes one free-text `request` because clients disagree on how to pass arguments. Claude
Code splits the text after the command on whitespace, ignores quotes, maps the words to the
declared arguments in order and drops the rest, so a sentence-long idea never reaches a second
argument intact. Options are therefore `bucket:<slug>` and `examples:<a,b>` words inside the request.
"""

from pathlib import Path

from ..resources import voice
from ..utils.observability import traced

BUCKET_STRUCTURES = {
    "builds": "build-story-structure.md",
    "explainers": "explainer-post-structure.md",
    "bridge": "conceptual-post-structure.md",
    "field-notes": "conceptual-post-structure.md",
}
DEFAULT_BUCKET = "builds"
DEFAULT_EXAMPLES = 2


def parse_request(request: str) -> tuple[str, str, str]:
    """Split a free-text request into (idea, bucket, examples); `bucket:` and `examples:` words are options."""
    options = {"bucket": DEFAULT_BUCKET, "examples": ""}
    words = []
    for word in request.split():
        key, sep, value = word.partition(":")
        if sep and key.lower() in options:
            options[key.lower()] = value
        else:
            words.append(word)
    return " ".join(words), options["bucket"], options["examples"]


def voice_context(root: Path, bucket: str, examples: list[str]) -> list[Path]:
    """The voice files to load for a post: skill rules, the bucket's structure, chosen corpus posts."""
    if bucket not in BUCKET_STRUCTURES:
        raise ValueError(f"unknown bucket {bucket!r}; use one of {', '.join(BUCKET_STRUCTURES)}")
    references = root / "skill" / "references"
    files = [root / "skill" / "SKILL.md", references / "voice-structure.md", references / BUCKET_STRUCTURES[bucket]]
    corpus = sorted((root / "corpus").glob("*.md"))
    if examples:
        by_stem = {post.stem: post for post in corpus}
        missing = [name for name in examples if name.removesuffix(".md") not in by_stem]
        if missing:
            raise ValueError(f"corpus posts not found: {', '.join(missing)} (see {voice.CORPUS_INDEX_URI})")
        files += [by_stem[name.removesuffix(".md")] for name in examples]
    else:
        files += corpus[-DEFAULT_EXAMPLES:]
    return files


@traced("post_angle_and_structure", span_type="general")
def post_angle_and_structure_prompt(request: str) -> str:
    """Walk a post idea through a short interview, angle and structure, with Ricardo's approval before any writing."""
    idea, bucket, examples = parse_request(request)
    root = voice.voice_dir()
    chosen = [name.strip() for name in examples.split(",") if name.strip()]
    blocks = [
        f"## {voice.resource_uri(root, path)}\n\n{path.read_text(encoding='utf-8').strip()}" for path in voice_context(root, bucket, chosen)
    ]
    return f"""You are helping Ricardo turn an approved post idea into a Substack draft for The Underdoc.
The draft must sound like him and invent nothing: every claim comes from the idea, his material or the research.

Post idea: {idea or "(none received)"}
Bucket: {bucket}

Some clients pass only the first word of the request (Claude Code splits it on whitespace). If the idea above looks
cut off or is missing, the post idea is the full text Ricardo typed after the command; use that text, without any
`bucket:` or `examples:` words. The bucket and the voice context below are what the server loaded. If his text asks
for a different bucket or other examples, stop and tell him to put that option first, right after the command.

Follow these steps in order. Do not skip ahead.

1. Interview. Choose one folder for the post, `drafts/<date>-<slug>`, and use it as `draft_dir` in every step. Call the
   `interview_author` tool with the post idea exactly as he typed it in `note`. For the story, the mistake and the
   stance, quote his note where it already says it, and write one question where it does not. Ask about a concrete
   moment in this topic, not a general question. Never fix, summarise or answer for him.
   - `complete`: continue with step 2.
   - `incomplete`, `cancelled` or `unsupported`: do what `next_step` says.
2. Angle. From his words, propose one angle for the post: the thesis in one or two sentences and the takeaway the
   reader leaves with. If his note lists the sections, start from them in step 3.
3. Structure. Propose the section structure that the bucket's structure reference below prescribes, one line per section.
4. Approval. Call the `approve_angle_and_structure` tool with the angle and the structure. Ricardo answers in his
   client; the tool reports his decision.
   - `approved`: continue with step 5, using the approved angle and structure exactly as approved.
   - `revise`: go back to step 2. Apply his feedback, then call the tool again and pass the previous angle and
     structure as `previous_angle` and `previous_structure`, so he reviews the change as a diff.
   - `cancelled` or `unsupported`: stop. Do not write anything and tell Ricardo why.
5. Brief. Call the `write_brief` tool with the approved angle and structure, saying which of his answers each section is
   built on. Give a `number` only if it comes from his note, the repo or the research, with its source. Then write
   `research.md` in the same folder with the facts you checked and where each comes from. Use Nova only if he asked
   for research. If `missing` is not empty, ask him for those parts before writing.
6. Writing. Only after approval: write the draft with the writing tools available (Brown) from that folder, following the
   approved structure and the voice rules below, then create the Substack draft with `create_substack_draft`.
   Never call a writing or draft tool before the approval tool returned `approved`.

# Voice context

{"\n\n".join(blocks)}
"""
