# Learning-skill · 从资料到一次可检验的练习

[GitHub](https://github.com/QvQovoTwT/Learning-skill) · [English](README.md) · [技能入口](SKILL.md) · [验证记录](VALIDATION.md)

让 Agent 从教材、试卷、源码或论文中选出一小段值得读的内容，告诉你**读到哪里停、接下来做什么、怎样检查结果**。每次按需要交付独立网页、PDF 或可挂载的课程包。网页和 PDF 可独立使用。

## 先试一课

下载[概率论网页](examples/index.html)，在本机浏览器打开「条件概率」。先做一道题，试试提示、重做和笔记。也可以直接看[手机 PDF](examples/review-mobile.pdf) 或 [A4 PDF](examples/review-a4.pdf)。三份示例由同一份 [v1 课程](examples/probability.json) 分别构建，含 2 章、4 个主题和 9 道题。

v2 提供四种自编示例。以下链接是课程源文件，可按下文命令生成成品。

| 学习目标 | 可以交给 Agent 的任务 | 示例 |
| --- | --- | --- |
| 理论应试 | 按老师的考试范围，从往年卷归纳常错步骤，先让我手算再揭晓答案 | [合并两组平均值](examples/v2/theory-exam.json) |
| 工程项目 | 按源码行号解释筛选逻辑，给我带 TODO 的练习文件，保留核心实现让我写 | [库存阈值检查器](examples/v2/engineering-project.json) |
| 文献精读 | 把两篇摘要的样本、指标和基线放在一起，指出哪些结论证据不足 | [比较两份模拟摘要](examples/v2/literature-research.json) |
| 技能训练 | 给一段含糊的交接请求，让我先回复，再按具体行为逐项自评 | [澄清工作交接](examples/v2/skill-practice.json) |

## 安装与首次调用

使用 Python 3.10 及以上版本。以下命令在 PowerShell 或常见 Unix shell 运行。已有完整项目时跳过前两行。

```sh
git clone https://github.com/QvQovoTwT/Learning-skill.git
cd Learning-skill
python tools/release.py --install "$HOME/.codex/skills"
python "$HOME/.codex/skills/learning-skill/scripts/build_review.py" --doctor
```

`--install` 接收**技能父目录**，自动新建 `learning-skill`。已有同名目标时停止。使用自定义技能根目录时同时修改两条命令的路径。若已有 `Learning-skill.zip`，也可以将其中的 `learning-skill` 文件夹解压到全新的目标位置。两种方式选一种。

打开新会话，确认只发现一份 `learning-skill/SKILL.md`。仓库名为 `Learning-skill`，调用时用小写的 `$learning-skill`。

> 使用 $learning-skill 帮我复习微观经济学。我只有课名，先找公开教材，安排第一组练习。

> 使用 $learning-skill 按我提供的 Python 项目设计练习。我懂基础循环，请在示例代码行内解释 Python 特有的语法，给我一个需要自己修复的边界问题。

> 使用 $learning-skill 把操作系统和计组放在同一网页，关联中断和虚拟内存。

只有课名时，先选系统学习（默认）、诊断补弱或考前速记。优先按用户范围和老师重点取舍，其次看去重后的题频与分值。缺题时看前置、实际用途和常见错误。优先使用用户提供的代表题，标明原题节选、改编或自编。大课先做地图和眼前的一组内容。

Agent 负责公开检索、选材、讲解和出题。先找大纲、指定教材、开放教材和高校讲义，再看公开课与视频资料。只读取公开页面及开放文件，记录标题、实际链接、访问日期、版本和已读范围。登录或付费材料由用户提供。找不到可靠材料时注明自编部分和缺口。命令行脚本处理已有资料和课程 JSON，不调用模型、不自动上传。

## 构建与更新

在项目根目录执行以下示例。`--private` 跳过全局需求表。打开 `dist/stock/index.html`，查看练习文件，将 `stock.py` 下载到自己的练习目录，补齐函数后自行运行。交卷后对照三个评分点自评。初始模板含 `NotImplementedError`，留给你实现筛选逻辑。

```sh
python scripts/validate_course.py examples/v2/engineering-project.json --strict
python scripts/build_review.py examples/v2/engineering-project.json --private --format web -d dist/stock
```

按需要选择一种交付。明确指定的格式优先。

| 目标 | 参数与效果 |
| --- | --- |
| 交互网页 | 常规默认 `--format web`。先答后核对，客观题自动判分，开放题按要点自评。浏览器可另存练习模板，代码由学习者在自己的环境运行。 |
| 单科 PDF | `--mobile` 选手机，`--print` 选 A4。`--offline` 或 `--urgent` 默认选 PDF，后者采用紧凑排版。每题后紧跟答案和解析。重名 PDF 会自动编号。 |
| 工作台课程包 | `--format workbench-pack -d dist` 生成 `dist/<课程ID>/pack.json`。把课程目录放到兼容工作台的 `packs/` 下，保持目录名与 ID 相同，再重载工作台。原件与个人进度另存。 |
| 联合复习 | 每门课默认独立。明确同意后用 `python scripts/build_review.py a.json b.json --joint --format web -d joint/dist`。同课用 `graph` 关联，跨课用单元的 `related`。 |

真实课程另建私有工程，将原件、`work/`、`course.json` 和 `dist/` 分开。此时把示例里的 `scripts/` 换成技能脚本的绝对路径。保留上一版 `work/previous.json`，在增量构建前运行 `python scripts/validate_course.py course.json --previous work/previous.json`。保留旧单元、题目 ID 和练习模板。题干、选项、答案或归属变更时给新题分配新 ID。需要从网页打开本机原件时加 `--materials-root 原件目录`，同盘相对路径最稳妥。

- [v2 课程契约、领域模板与变式](references/v2.md) · [v1 课程](references/course-data.md) · [练习设计](references/exercise-design.md)
- [材料提取](references/materials.md) · [公开资料边界](references/material-acquisition.md) · [试卷排序](references/knowledge-prioritization.md) · [交付检查](references/quality-checklist.md)

## 反馈与项目验收

- **保存学习进度**。点「导出复习进度」得到含笔记与作答的 JSON。换路径、换电脑、换浏览器或清理数据前先导出，之后在相应网页导入。旧版浏览器键 `course-review:v1:<courseId>` 保留。日期取本机当天。
- **诊断薄弱点**。点「导出本课诊断日志」，默认不含笔记或作答原文。用下面的命令统计错误、提示依赖、连续未掌握和缺少记录的前置。把诊断交给 Agent 补前置讲解和两道变式。旧版只有末次状态时不推算历史次数和耗时。需要时单独生成错题、收藏和薄弱单元的速查册。

```sh
python scripts/diagnose_feedback.py feedback-log.json --course course.json -o work/diagnosis.json
python scripts/build_review.py course.json --private --mobile --export-mistakes-pdf feedback-log.json -d dist
```

- **项目验收**。在课程中写好 `review` 规则。仅选取需要交付的脱敏文件。核对目录后自行决定是否交给其他 Agent。验收人从 `START_HERE.md` 开始，按量表给出证据、结论和整改建议。`assess` 校验快照、清单和逐项结果，无法从静态文件证明程序实际运行过。以下示例假设 `my-work/stock.py` 是你完成的作品，`result.json` 是验收人返回的结果。

```sh
python scripts/project_review.py create examples/v2/engineering-project.json --root my-work --include stock.py -o project-review
python scripts/project_review.py assess project-review result.json
```

## 可选工具与隐私

| 功能 | 条件 |
| --- | --- |
| 网页、课程包、DOCX/PPTX、EPUB、文本、HTML 和源码行号提取 | Python 3.10+ 标准库。源码只读，不自动执行。 |
| 公式和代码 | 内置轻量代码高亮。构建时有 Node.js 则用随附的 KaTeX 离线生成 MathML。无 Node.js 或无法解析的公式保留 LaTeX 文本。 |
| PDF 读取与生成 | 读取用 Poppler 的 pdftotext 或 pypdf。生成需支持书签的新版 Chrome、Chromium 或 Edge 和相应字体，`COURSE_REVIEW_CHROME` 可指定浏览器路径。 |
| 扫描件与旧文档 | 识别用 Tesseract 及语言包，Windows 缺 Tesseract 时尝试系统 OCR。扫描 PDF 另需 pdftoppm。可信 DOC/PPT 用 `--legacy-convert`，需 LibreOffice 与 Python UNO。复杂图表、公式和页序须人工核对。 |

[全局需求表](references/requirement-interview.md) 默认在 `~/.course-review/profile.yaml`。可用 `COURSE_REVIEW_HOME` 更改目录。仅登记课程索引、工程位置和明确的偏好，成绩和笔记留在本地学习记录。仓库只带[空白示例](assets/profile.example.yaml)。默认文件用兼容 YAML 1.2 的 JSON 写法，手写缩进式 YAML 需 PyYAML。`--private` 仅跳过需求表，网页仍会在当前浏览器保存记录。请勿公开个人材料、日志、验收包或未经授权的成品。

## 升级、回退与发布

1. 在扫描目录外更新源码，保留本地修改。干净的 Git 工作区可运行 `git pull --ff-only`。先用 `--install` 在临时父目录试装，运行试装版 `--doctor` 和一个示例。
2. 核对旧安装有无个人文件，把整个旧版 `learning-skill` 移到**所有技能扫描目录之外**的备份位置。核对备份可读。原安装位置腾空后再按首次安装步骤安装。直接在扫描目录内改名可能产生重复识别。
3. 新会话确认只有一个入口。若失败，将新目录移出扫描范围，把旧备份放回原位，重开会话。私有课程、需求表与浏览器备份独立保存。
4. 维护示例时修改 `examples/` 下的源 JSON，先校验再向新目录分别构建所需格式。打开成品检查章节、题目、答案和跳转。更新概率论展示文件时仅替换相应已核对的示例。新增运行文件或测试需同步 `tools/release.py` 的 `RUNTIME` 或 `PROJECT` 白名单。

```sh
python -B -m unittest discover -s tests -v
python -B tests/browser_check.py
python -B tools/release.py --output ../Learning-skill-release
```

设置 `COURSE_REVIEW_TEST_PDF=1` 可实测 PDF。在 PowerShell 中用 `$env:COURSE_REVIEW_TEST_PDF="1"` 和 `$env:PYTHONUTF8="1"`。浏览器检查需 websocket-client，Windows OCR 测试需 Pillow。打包生成安装包 `Learning-skill.zip` 和完整项目包 `Learning-skill-project.zip`，请选择新输出目录。发布到 GitHub 由维护者另行决定。

分章读取和来源核验借鉴 [book-to-skill](https://github.com/virgiliojr94/book-to-skill)。工具与文档依 [MIT](LICENSE) 授权。KaTeX 使用[随附的 MIT 许可](assets/katex/LICENSE)。教材、试题及私人学习成果归各自权利人所有。
