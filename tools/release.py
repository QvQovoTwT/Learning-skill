"""Create portable packages only from reviewed files. Never copy a user's home or data."""
import argparse
from pathlib import Path
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PROJECT_NAME = "Learning-skill"
SKILL_NAME = "learning-skill"
RUNTIME = """SKILL.md LICENSE agents/openai.yaml
assets/katex/LICENSE assets/katex/katex.min.js schemas/v2.schema.json
scripts/diagnose_feedback.py scripts/learning_pack.py scripts/project_review.py scripts/study_markup.py
references/v2.md examples/v2/engineering-project.json examples/v2/literature-research.json
examples/v2/skill-practice.json examples/v2/theory-exam.json
assets/profile.example.yaml assets/web-template/app.js assets/web-template/index.html
assets/web-template/style.css assets/pdf-template/print.css
examples/probability.json examples/papers.json
references/course-data.md references/exercise-design.md references/knowledge-prioritization.md
references/material-acquisition.md references/materials.md references/quality-checklist.md
references/requirement-interview.md references/subject-adapters.md references/teaching-guidelines.md
schemas/course.schema.json schemas/question.schema.json schemas/topic.schema.json
scripts/analyze_questions.py scripts/build_pdf.py scripts/build_review.py scripts/build_web.py
scripts/course_core.py scripts/extract_documents.py scripts/extraction_legacy.py
scripts/extraction_markup.py scripts/inspect_materials.py scripts/manage_profile.py
scripts/record_source.py scripts/validate_course.py scripts/windows_ocr.ps1""".split()
PROJECT = RUNTIME + """.gitignore README.md README.zh-CN.md VALIDATION.md
examples/index.html examples/review-a4.pdf examples/review-mobile.pdf
tests/browser_check.py tests/test_core.py tests/test_extract.py tests/test_pdf.py tests/test_v2.py
tests/web_interaction.js tools/release.py""".split()


def verify(files):
    for item in files:
        path = (ROOT / item).resolve(strict=True)
        if not path.is_relative_to(ROOT) or path != ROOT / item or not path.is_file():
            raise ValueError(f"Unexpected release path {item}")


def pack(directory, name, files, root):
    dest = directory / name
    directory.mkdir(exist_ok=True, parents=True)
    with zipfile.ZipFile(dest, "x", zipfile.ZIP_DEFLATED) as bundle:
        for item in sorted(files):
            bundle.write(ROOT / item, f"{root}/{item}")
    with zipfile.ZipFile(dest) as bundle:
        if bundle.testzip() or len(bundle.namelist()) != len(files):
            raise ValueError("Package verification failed")
        for item in files:
            if bundle.read(f"{root}/{item}") != (ROOT / item).read_bytes():
                raise ValueError(f"Different bytes in archive for {item}")
    print(dest.resolve(), len(files))


def install(parent):
    dest = parent / SKILL_NAME
    dest.mkdir(parents=True, exist_ok=False)
    for item in RUNTIME:
        out = dest / item
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / item, out)
        if out.read_bytes() != (ROOT / item).read_bytes():
            raise ValueError(f"Installed file differs for {item}")
    print(dest.resolve(), len(RUNTIME))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--output", type=Path, help="Fresh release directory")
    group.add_argument("--install", type=Path, help="Skill parent folder, only for a new install")
    args = cli.parse_args()
    if args.install:
        verify(RUNTIME)
        install(args.install.expanduser())
    else:
        verify(PROJECT)
        pack(args.output, f"{PROJECT_NAME}.zip", RUNTIME, SKILL_NAME)
        pack(args.output, f"{PROJECT_NAME}-project.zip", PROJECT, PROJECT_NAME)
