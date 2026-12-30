# Learning-skill

[GitHub](https://github.com/QvQovoTwT/Learning-skill) · [中文使用说明](README.zh-CN.md) · [Skill instructions](SKILL.md) · [Validation report](VALIDATION.md)

An independent Agent Skill that turns books, slides, papers and source code into a guided lesson. The learner gets **a precise reading target, a task to try and a way to check the result**. Choose one deliverable per request, a standalone website, a PDF or a portable workbench pack. The examples and interface are in Chinese. The host agent writes lessons in the learner’s language.

## Try a course

Download the [probability website](examples/index.html), open it locally and try the conditional probability lesson. Check an answer, retry a mistake and save a note. The [phone PDF](examples/review-mobile.pdf) and [A4 PDF](examples/review-a4.pdf) come from separate builds of the same [v1 course](examples/probability.json), with two chapters, four topics and nine exercises.

The four v2 examples below are editable course sources. Build one using the commands below.

| Goal | Practice | Source |
| --- | --- | --- |
| Theory and exams | Reconstruct group totals before combining averages | [Weighted means](examples/v2/theory-exam.json) |
| Engineering | Implement a stock threshold check and isolate a boundary bug | [Restock list](examples/v2/engineering-project.json) |
| Research reading | Compare samples, metrics and limitations in two fictional abstracts | [Baseline comparison](examples/v2/literature-research.json) |
| Skills practice | Respond to an ambiguous request and assess the reply against observable criteria | [Task handoff](examples/v2/skill-practice.json) |

## Install and invoke

Use Python 3.10 or later. Run these commands in PowerShell or a Unix shell. Skip the first two lines if you already have the full project.

```sh
git clone https://github.com/QvQovoTwT/Learning-skill.git
cd Learning-skill
python tools/release.py --install "$HOME/.codex/skills"
python "$HOME/.codex/skills/learning-skill/scripts/build_review.py" --doctor
```

Pass the **parent skills directory** to `--install`. It creates a new `learning-skill` directory and stops if that target already exists. Adjust both paths for a custom skills root. Alternatively, extract `learning-skill/` from `Learning-skill.zip` to a fresh location under the skills root.

Start a new session and check that the client discovers exactly one `learning-skill/SKILL.md`. The repository name is `Learning-skill`. Invoke the lowercase `$learning-skill`.

> Use $learning-skill to help me study introductory economics. I only have the course name. Find a public textbook and prepare my first exercises.

> Use $learning-skill with my Python project. Explain Python-specific syntax in line comments and leave a boundary case for me to fix.

> Use $learning-skill to study operating systems and computer architecture together. Link their treatment of interrupts and virtual memory.

For a subject alone, the agent offers systematic study by default, diagnostic review or last-minute revision. Explicit scope comes first. Within scope, annotated question frequency and known marks matter after deduplication. Without past papers, consider prerequisites, practical uses and common mistakes. Prefer representative questions provided by the learner. Label excerpts, adaptations and original exercises. For large courses, start with a map and one small connected set of lessons.

The agent researches, selects, explains and writes lessons. Start with prescribed or public textbooks, syllabi and university notes, followed by public lectures and videos. Record titles, actual links, access dates, editions and sections read. Use publicly accessible pages and open files. Learners supply any licensed or login-only material. Flag original content and gaps in the evidence. The command-line tools process existing material and structured course data locally. They require no model credentials.

## Build and update

Run from the repository root. `--private` skips the global profile. Open `dist/stock/index.html`, download `stock.py` into a practice folder, complete the function and run it locally. Its initial `NotImplementedError` marks the part left to the learner. Submit an explanation and check the three rubric items.

```sh
python scripts/validate_course.py examples/v2/engineering-project.json --strict
python scripts/build_review.py examples/v2/engineering-project.json --private --format web -d dist/stock
```

Choose one output. An explicit format takes precedence.

| Format | Usage |
| --- | --- |
| Website | `--format web` is the usual default. Answers appear after a response. Objective questions are graded automatically. Open questions use a rubric. The learner runs downloaded starter files in their own environment. |
| Single-course PDF | `--mobile` selects phone layout, `--print` selects A4. `--offline` and `--urgent` default to PDF. The latter uses compact spacing. Answers follow each question. Existing PDFs get numbered successors. |
| Workbench pack | `--format workbench-pack -d dist` writes `dist/<course-id>/pack.json`. Copy the course directory into a compatible workbench’s `packs/`, preserve the directory name and reload. Originals and personal progress stay separate. |
| Joint website | Keep independent course projects by default. After explicit consent, run `python scripts/build_review.py a.json b.json --joint --format web -d joint/dist`. Use `graph` within a course and unit-level `related` for cross-course links. |

For real coursework, keep originals, `work/`, `course.json` and `dist/` in a private project outside the skill. Replace `scripts/` in these commands with the absolute path to the skill scripts. Keep the previous source at `work/previous.json`. Run `python scripts/validate_course.py course.json --previous work/previous.json` before rebuilding. Retain old unit and exercise IDs and starter files. Give changed prompts, answers, options or topic assignments new question IDs. Add `--materials-root` with a trusted local directory to enable relative links to originals on the same drive.

- [v2 course contract and variants](references/v2.md) · [v1 courses](references/course-data.md) · [Exercise design](references/exercise-design.md)
- [Material extraction](references/materials.md) · [Public sources](references/material-acquisition.md) · [Paper ranking](references/knowledge-prioritization.md) · [Delivery checks](references/quality-checklist.md)

## Feedback and project review

**Back up progress.** Choose “导出复习进度” to save responses, notes and progress. Export before moving files, changing browsers or clearing local data. Import into the corresponding site. The original browser key `course-review:v1:<courseId>` and local study dates are retained.

**Identify weak spots.** “导出本课诊断日志” exports the current course’s attempts without notes or response text by default. The first command below reports errors, hint use, repeated low ratings and prerequisites with missing records. Ask the agent to add an explanation and two variants for a selected gap. Older snapshots cannot establish attempt counts or durations. The second command optionally builds a separate PDF of mistakes, favorites and selected weak topics.

```sh
python scripts/diagnose_feedback.py feedback-log.json --course course.json -o work/diagnosis.json
python scripts/build_review.py course.json --private --mobile --export-mistakes-pdf feedback-log.json -d dist
```

**Review a project.** Define `review` in the course. Include only selected, redacted evidence. Inspect the package before sharing it with a reviewer of your choice. The reviewer starts with `START_HERE.md`, cites evidence and suggests corrections. `assess` checks the snapshot, file manifest and rubric decisions. Static evidence alone cannot establish that the program ran. This example assumes a completed `my-work/stock.py` and a reviewer’s `result.json`.

```sh
python scripts/project_review.py create examples/v2/engineering-project.json --root my-work --include stock.py -o project-review
python scripts/project_review.py assess project-review result.json
```

## Requirements and privacy

| Capability | Requirements |
| --- | --- |
| Web, pack, DOCX/PPTX, EPUB, text, HTML and source line extraction | Python 3.10+ standard library. Extraction reads source code without running it. |
| Equations and code | Lightweight code highlighting is built in. Node.js enables optional offline KaTeX rendering to MathML at build time. Missing Node.js or invalid formulas leave readable LaTeX source. |
| PDF input and output | Poppler’s pdftotext or pypdf for extraction. Printing needs a recent Chrome, Chromium or Edge with PDF outlines and suitable fonts. Set `COURSE_REVIEW_CHROME` to override detection. |
| Scans and legacy documents | Tesseract with language packs or Windows OCR when Tesseract is absent. Scanned PDFs also need pdftoppm. Trusted DOC/PPT files require `--legacy-convert`, LibreOffice and Python UNO. Verify formulas, tables, diagrams and page order manually. |

The [local profile](references/requirement-interview.md) at `~/.course-review/profile.yaml` holds course metadata, project locations and explicit preferences. Override the directory with `COURSE_REVIEW_HOME`. The repository ships a [blank template](assets/profile.example.yaml). The default uses the JSON subset of YAML 1.2. Handwritten block YAML requires PyYAML. `--private` skips the profile. Browser progress remains local to the browser. Keep personal sources, logs, review packages and private courses out of public releases.

## Upgrade, roll back and maintain

1. Update the source checkout outside all scanned skills directories. Preserve local edits. A clean Git checkout can use `git pull --ff-only`. Install into a fresh temporary parent first, run the installed `--doctor` and build a sample.
2. Inspect the current installation for local changes. Move the entire old `learning-skill` directory to a backup **outside every skills scan root** and verify it is readable. Repeat the clean installation above. Renaming a folder inside a scanned root can leave two discoverable skills.
3. Check discovery in a new session. To roll back, move the replacement out of the scan roots, restore the previous directory to its original location and start a new session. Keep course projects, profile and browser backups separate.
4. Edit example source JSON under `examples/`. Validate and build each requested format into a fresh directory. Check navigation, exercises and answers before replacing the corresponding probability demo. Add new runtime files or tests to the appropriate `RUNTIME` or `PROJECT` allowlist in `tools/release.py`.

```sh
python -B -m unittest discover -s tests -v
python -B tests/browser_check.py
python -B tools/release.py --output ../Learning-skill-release
```

Set `COURSE_REVIEW_TEST_PDF=1` for real PDF tests. The browser suite needs websocket-client, and the optional Windows OCR test needs Pillow. Packaging creates `Learning-skill.zip` for installation and `Learning-skill-project.zip` for development in a fresh output directory. Publishing is a separate manual step.

[book-to-skill](https://github.com/virgiliojr94/book-to-skill) informed chapter selection and provenance checks. The original tooling and documentation use the [MIT license](LICENSE). KaTeX includes its [MIT license](assets/katex/LICENSE). Learners’ textbooks, papers and private work retain their respective rights.
