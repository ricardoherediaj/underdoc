"""The HITL prompt for a new post (s3-003): angle and structure first, writing only after approval.

The prompt inlines the voice resources it needs (Context-Augmented Generation), because most MCP
clients do not load resources on their own: the skill rules, the structure reference for the
post's bucket and a few corpus posts as voice examples. Each block names its voice:// URI.
"""

from pathlib import Path

from ..resources import voice

BUCKET_STRUCTURES = {
    "builds": "build-story-structure.md",
    "explainers": "explainer-post-structure.md",
    "bridge": "conceptual-post-structure.md",
    "field-notes": "conceptual-post-structure.md",
}
DEFAULT_EXAMPLES = 2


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


def post_angle_and_structure_prompt(idea: str, bucket: str = "builds", examples: str = "") -> str:
    """Walk an approved post idea through angle and structure, with Ricardo's approval before any writing."""
    root = voice.voice_dir()
    chosen = [name.strip() for name in examples.split(",") if name.strip()]
    blocks = [
        f"## {voice.resource_uri(root, path)}\n\n{path.read_text(encoding='utf-8').strip()}" for path in voice_context(root, bucket, chosen)
    ]
    return f"""You are helping Ricardo turn an approved post idea into a Substack draft for The Underdoc.
The draft must sound like him and invent nothing: every claim comes from the idea, his material or the research.

Post idea: {idea}
Bucket: {bucket}

Follow these steps in order. Do not skip ahead.

1. Angle. Propose one angle for the post: the thesis in one or two sentences and the takeaway the reader leaves with.
2. Structure. Propose the section structure that the bucket's structure reference below prescribes, one line per section.
3. Approval. Call the `approve_angle_and_structure` tool with the angle and the structure. Ricardo answers in his
   client; the tool reports his decision.
   - `approved`: continue with step 4, using the approved angle and structure exactly as approved.
   - `revise`: go back to step 1. Apply his feedback, then call the tool again and pass the previous angle and
     structure as `previous_angle` and `previous_structure`, so he reviews the change as a diff.
   - `cancelled` or `unsupported`: stop. Do not write anything and tell Ricardo why.
4. Writing. Only after approval: write the draft with the writing tools available (Brown), following the approved
   structure and the voice rules below, then create the Substack draft with `create_substack_draft`.
   Never call a writing or draft tool before the approval tool returned `approved`.

# Voice context

{"\n\n".join(blocks)}
"""
