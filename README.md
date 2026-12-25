# Learning-skill

[GitHub](https://github.com/QvQovoTwT/Learning-skill) · [中文使用说明](README.zh-CN.md) · [Skill](SKILL.md) · [Validation report](VALIDATION.md)

An independent Agent Skill for studying theory and preparing for exams. It turns course notes, books, slides and assessment papers into one study artifact per request. It also handles requests that start with just a subject. The instructional templates and example interface are in Chinese. The host agent writes the lesson content in the learner’s language.

Try the original probability course as a [standalone web page](examples/index.html), a [phone PDF](examples/review-mobile.pdf) or an [A4 PDF](examples/review-a4.pdf). Download the HTML and open it locally. Each example was built in a separate invocation.

## Install

Extract `Learning-skill.zip` so the client sees `learning-skill/SKILL.md` under its skills directory. The repository and full project archive use `Learning-skill`. Codex uses the lowercase identifier `$learning-skill`.

To install from GitHub, run the following commands. If you already have the project open, skip the first two lines.

```sh
git clone https://github.com/QvQovoTwT/Learning-skill.git
cd Learning-skill
python tools/release.py --install "~/.codex/skills"
python scripts/build_review.py --doctor
```

Use the actual skills directory for customized clients. Existing installs are left untouched. Start a new session and try one of these requests.

> Use $learning-skill to help me review introductory economics. I don't have the materials yet.

> Use $learning-skill to focus on chapters 2–5 of my slides and papers. Include a short test at the end of each chapter.

> Use $learning-skill for my probability exam tomorrow. I need one offline PDF for my phone.

## How it works

The agent clarifies the goal, reads the material, chooses a scope, writes explanations and designs questions. The scripts inspect documents, aggregate annotated papers, validate references and render one deliverable. Running the scripts alone requires course data prepared in the [documented format](references/course-data.md). No model credentials are required by the scripts.

- Explicit scope and instructor priorities come first. Within scope, use frequency and known points after merging duplicates. With no papers, use prerequisites, practical relevance and common mistakes.
- For a course name alone, offer systematic study (default), diagnostic review or last-minute revision. Use public syllabi and textbooks first, followed by open lecture notes, video resources and other reliable public sources. Log only what was actually read. Private and paid sources must be supplied by the user. Label original material and coverage gaps.
- Default to an interactive website for ongoing study. Grade objective questions after an attempt, offer rubric-based self-assessment, and store notes, dates, mistakes, favorites and progress locally. Export a JSON backup before moving or replacing files, changing browsers or clearing local data.
- Use a PDF when time is short or offline, phone or print reading is requested. Each exercise is immediately followed by its answer and rationale. Explicit format requests take precedence. Each invocation delivers a single format.
- Keep each subject in its own project. Only create a shared site after explicit consent, with `--joint --format web` and a dedicated output directory. Keep IDs stable and check revisions with `validate_course.py --previous`.

## Requirements and local demo

Python 3.10+ covers the web builder, structured checks, TXT, Markdown, HTML, EPUB, PPTX and DOCX. PDF extraction uses Poppler or pypdf. Scanned pages need a rasterizer and OCR. Images use Tesseract with the requested languages, or Windows OCR when Tesseract is absent. Trusted old DOC and PPT files can be converted with LibreOffice and Python UNO via `--legacy-convert`. Check formulas, images, table structure and OCR against the original. See [materials](references/materials.md).

PDF generation requires a recent Chrome, Chromium or Edge with PDF outlines and local fonts for the content. Set `COURSE_REVIEW_CHROME` to override auto-detection. The print process uses isolated temporary markup and a temporary browser profile. The delivered PDF contains its own text, bookmarks and internal links. Math is written with Unicode and plain text.

```sh
python scripts/analyze_questions.py examples/papers.json
python scripts/validate_course.py examples/probability.json --strict
python scripts/build_review.py examples/probability.json --private -d dist --format web
```

Replace `--format web` with `--mobile` or `--print` to select the desired PDF layout. `--urgent` tightens print spacing. The agent chooses the shorter content before rendering. `--materials-root` optionally enables relative links to local originals in a trusted study project.

## Privacy and release

To keep existing preferences and progress available, the renamed skill retains the original profile location, environment variables and browser storage keys. `~/.course-review/profile.yaml` is created on first real use. The default file uses the JSON subset of YAML 1.2. Handwritten block-style YAML requires PyYAML. `COURSE_REVIEW_HOME` overrides the private configuration directory. `--private` skips global profile access. The repository only ships a [blank template](assets/profile.example.yaml). The profile index and browser backup serve different purposes. Keep personal files, progress, sources and generated courses outside the repository.

```sh
python -B -m unittest discover -s tests -v
python -B tests/browser_check.py
python -B tools/release.py --output ../Learning-skill-release
```

Set `COURSE_REVIEW_TEST_PDF=1` to run the real PDF checks. The isolated browser suite needs websocket-client, and the optional Windows OCR integration test needs Pillow. Use `tests/browser_check.py --sample path/to/index.html` for a navigation and note persistence check on a trusted generated course. Packaging creates `Learning-skill.zip` (installable skill) and `Learning-skill-project.zip` (full project) using only explicitly listed files. It never uploads a release.

The approach to reading by chapter, reconciling sources, linking topics, checking provenance and maintaining revisions was informed by [book-to-skill](https://github.com/virgiliojr94/book-to-skill). The original tooling and documentation use the [MIT license](LICENSE). Learners’ textbooks, notes, assessment materials and private outputs retain their respective rights.
