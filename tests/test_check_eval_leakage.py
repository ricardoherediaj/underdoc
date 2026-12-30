import json

from check_eval_leakage import REPO_ROOT, main

NOTE_TEXT = "The hidden note says Zaragoza's scouting pipeline needs a backup plan before launch."
GUIDELINE_TEXT = "Write a brief that teaches the reader how to audit transfermarkt scraper retries without drama."
RESEARCH_TEXT = "A study of match event feeds found three unreliable columns in the raw WhoScored export."
FEW_SHOT_TEXT = "A few shot example sentence is allowed in style material and is never a hidden test input."


def make_repo(tmp_path):
    (tmp_path / "evals" / "notes").mkdir(parents=True)
    (tmp_path / "evals" / "dataset.json").write_text(
        json.dumps(
            [
                {"slug": "post-test", "split": "test"},
                {"slug": "post-dev", "split": "validation"},
                {"slug": "post-few", "split": "few_shot"},
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "evals" / "notes" / "post-test.md").write_text(NOTE_TEXT, encoding="utf-8")
    (tmp_path / "evals" / "notes" / "post-few.md").write_text(FEW_SHOT_TEXT, encoding="utf-8")
    for slug, guideline, research in (
        ("post-test", GUIDELINE_TEXT, RESEARCH_TEXT),
        ("post-dev", "A validation brief about building a local dashboard.", "A validation dossier about public football tables."),
    ):
        brief = tmp_path / "packages" / "brown" / "inputs" / "evals" / "underdoc_dataset" / "data" / slug
        brief.mkdir(parents=True)
        (brief / "article_guideline.md").write_text(guideline, encoding="utf-8")
        (brief / "research.md").write_text(research, encoding="utf-8")

    skill = tmp_path / "voice" / "skill"
    (skill / "references").mkdir(parents=True)
    (skill / "SKILL.md").write_text("# Voice skill\n\nWrite clear, concrete prose about tools and numbers.\n", encoding="utf-8")
    (skill / "references" / "voice-mechanics.md").write_text("Keep sentences short.\n", encoding="utf-8")

    profiles = tmp_path / "packages" / "brown" / "inputs" / "profiles" / "underdoc"
    profiles.mkdir(parents=True)
    (profiles / "mechanics_profile.md").write_text(
        f"Existing profile text.\n\n{FEW_SHOT_TEXT}\n",
        encoding="utf-8",
    )

    prompts = tmp_path / "packages" / "brown" / "src" / "brown" / "evals" / "metrics" / "voice_adherence"
    prompts.mkdir(parents=True)
    (prompts / "prompts.py").write_text('SYSTEM_PROMPT = "Judge the voice rules and quote evidence."\n', encoding="utf-8")
    (tmp_path / "evals" / "facts.py").write_text('PROMPT = "Check each sentence against the brief."\n', encoding="utf-8")
    return tmp_path


def test_clean_repo_passes(tmp_path, capsys):
    root = make_repo(tmp_path)
    assert main(["--root", str(root)]) == 0
    out = capsys.readouterr().out
    assert "OK no eval leakage" in out
    assert "5 eval sources" in out


def test_leaked_note_into_profile_fails_with_file_and_snippet(tmp_path, capsys):
    root = make_repo(tmp_path)
    profile = root / "packages" / "brown" / "inputs" / "profiles" / "underdoc" / "mechanics_profile.md"
    profile.write_text(
        "Existing profile text.\n\nTHE HIDDEN NOTE SAYS Zaragoza's scouting pipeline needs a backup plan before launch!\n",
        encoding="utf-8",
    )
    assert main(["--root", str(root)]) == 1
    out = capsys.readouterr().out
    assert "FAIL eval leakage" in out
    assert "packages/brown/inputs/profiles/underdoc/mechanics_profile.md" in out
    assert "eval:test:post-test/notes.md" in out
    assert "zaragoza's scouting pipeline needs a backup plan" in out


def test_leaked_guideline_into_voice_skill_fails(tmp_path, capsys):
    root = make_repo(tmp_path)
    skill = root / "voice" / "skill" / "SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8") + f"\n{GUIDELINE_TEXT}\n", encoding="utf-8")
    assert main(["--root", str(root)]) == 1
    out = capsys.readouterr().out
    assert "voice/skill/SKILL.md" in out
    assert "eval:test:post-test/article_guideline.md" in out
    assert "audit transfermarkt scraper retries without drama" in out


def test_leaked_research_into_judge_prompt_fails(tmp_path, capsys):
    root = make_repo(tmp_path)
    prompt = root / "packages" / "brown" / "src" / "brown" / "evals" / "metrics" / "voice_adherence" / "prompts.py"
    prompt.write_text(prompt.read_text(encoding="utf-8") + f"\n# {RESEARCH_TEXT}\n", encoding="utf-8")
    assert main(["--root", str(root)]) == 1
    out = capsys.readouterr().out
    assert "packages/brown/src/brown/evals/metrics/voice_adherence/prompts.py" in out
    assert "eval:test:post-test/research.md" in out
    assert "unreliable columns in the raw whoscored export" in out


def test_leaked_golden_fixture_fails(tmp_path, capsys):
    root = make_repo(tmp_path)
    fixture = root / "evals" / "fixtures" / "hidden_cases.md"
    fixture.parent.mkdir(parents=True)
    fixture.write_text("A hidden golden fixture phrase that must never appear in the voice profiles.\n", encoding="utf-8")
    profile = root / "packages" / "brown" / "inputs" / "profiles" / "underdoc" / "mechanics_profile.md"
    profile.write_text(
        profile.read_text(encoding="utf-8") + "\nA hidden golden fixture phrase that must never appear in the voice profiles.\n",
        encoding="utf-8",
    )
    assert main(["--root", str(root)]) == 1
    out = capsys.readouterr().out
    assert "fixture:evals/fixtures/hidden_cases.md" in out
    assert "hidden golden fixture phrase" in out


def test_short_overlap_does_not_fail(tmp_path, capsys):
    root = make_repo(tmp_path)
    profile = root / "packages" / "brown" / "inputs" / "profiles" / "underdoc" / "mechanics_profile.md"
    profile.write_text(profile.read_text(encoding="utf-8") + "\nZaragoza's scouting pipeline\n", encoding="utf-8")
    assert main(["--root", str(root)]) == 0
    assert "OK no eval leakage" in capsys.readouterr().out


def test_this_repository_is_clean(capsys):
    assert main(["--root", str(REPO_ROOT)]) == 0
    assert "OK no eval leakage" in capsys.readouterr().out
