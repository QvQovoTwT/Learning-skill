# Learning-skill · 通用课程复习资料生成器

[GitHub](https://github.com/QvQovoTwT/Learning-skill) · [English](README.md) · [技能入口](SKILL.md) · [验证记录](VALIDATION.md)

把一门课的教材、课件、讲义和试卷整理成**能直接开始复习的一份网页或 PDF**。每个重点都说明为什么学、怎么用、哪里容易错、回原件读哪一段，以及怎样验证自己学会了。适用于理论和考试课程，纯工程实训不在范围内。

## 先看成品

| [网页示例](examples/index.html) | [手机 PDF](examples/review-mobile.pdf) | [A4 PDF](examples/review-a4.pdf) |
| --- | --- | --- |
| 下载后在浏览器打开，点击条件概率，尝试答错、重做并写笔记 | 单栏、短段落、大字号 | 可打印，带目录、书签和内部跳转 |

示例均使用自编概率论内容，两章、四个主题、九道题。这里为演示分别执行了三次构建。实际调用每次只交付一个格式。GitHub 仓库中的 HTML 需要先下载到本地。

## 在 Codex 中使用

将 `Learning-skill.zip` 中的 `learning-skill` 文件夹解压到客户端的技能目录。Codex 的默认安装位置为 `~/.codex/skills/learning-skill/SKILL.md`。仓库名称为 `Learning-skill`，调用时使用全小写的 `$learning-skill`。如果配置了其他技能根目录，以实际目录为准。打开新会话，输入下面任意一句。

> 使用 $learning-skill，我要复习微观经济学，暂时没有课件。

> 使用 $learning-skill，老师只考第 2 至 5 章。请从讲义、作业和三份往年卷提炼重点，给我能做题的网页。

> 使用 $learning-skill，明天考试，给我一份手机上能离线看的概率论速记。

> 使用 $learning-skill，把操作系统和计组放在同一个复习网页，关联中断和虚拟内存。

只有课名时会引导选择系统复习（默认）、考试诊断补弱或考前速记。根据已知信息补问范围、资料、考试时间与偏好。单门课程保留独立工程。遇到有关联的历史课程先询问，得到明确同意才联合。

用户指定范围和重点优先，范围内按去重后的题频及分值判断。没有题目就看前置关系与实际应用。优先使用用户提供的代表题，标明原题节选、改编题或自编题。网页需先作答，客观题自动判断，简答逐项自评。PDF 的解析紧跟每道题。

代理负责查证来源、分析知识点、讲解和出题。只有公开页面及开放文件可自动读取，按大纲和指定教材、开放教材与讲义、公开视频和配套材料的顺序检索。记录标题、链接、日期、版本和已读范围。登录或付费内容等用户提供。检索受限时标明假设并自编。命令行使用已整理的数据，不会自行调用模型或上传资料。

## 安装与依赖

也可以从 GitHub 克隆项目后安装。已在项目根目录时，跳过前两行。只复制清单中的运行文件，目标文件夹已存在时停止。迁移个人资料与安装技能是两个独立操作。

```sh
git clone https://github.com/QvQovoTwT/Learning-skill.git
cd Learning-skill
python tools/release.py --install "~/.codex/skills"
python scripts/build_review.py --doctor
```

| 任务 | 工具 |
| --- | --- |
| 基础脚本、网页、DOCX/PPTX、EPUB、文本与 HTML | Python 3.10+ 标准库。部分系统命令为 `python3` |
| PDF 读取 | Poppler 的 pdftotext 或可选 pypdf |
| 图片与扫描页 | Tesseract 及语言包，Windows 无 Tesseract 时尝试系统 OCR。扫描 PDF 还需 pdftoppm |
| 旧 DOC/PPT | 仅可信文件用 `--legacy-convert`，需要 LibreOffice 与可用的 Python UNO，或提供转换后的副本 |
| 生成 PDF | 支持书签输出的新版 Chrome、Chromium 或 Edge，以及相应系统字体。可用 `COURSE_REVIEW_CHROME` 指定程序 |
| 额外测试 | 浏览器测试用 websocket-client，Windows OCR 测试用 Pillow，均不影响基本使用 |

提取按原文页、幻灯片、段落、行或章节定位。扫描、图表和复杂公式须人工核对。公式以 Unicode 及线性文本表达。PDF 构建使用临时排版文件和独立浏览器配置，完成后只保留 PDF。Windows PowerShell 读取中文用 `Get-Content -Encoding UTF8`，设置 `$env:PYTHONUTF8="1"`，中文管道还应设置 `$OutputEncoding=[Text.UTF8Encoding]::new($false)`。

## 在本地验证

以下命令从项目根目录执行。示例使用 `--private` 隔离需求表。首次尝试任选一种构建方式即可。

```sh
python scripts/analyze_questions.py examples/papers.json
python scripts/validate_course.py examples/probability.json --strict
python scripts/build_review.py examples/probability.json -d dist --private --format web
```

将最后的 `--format web` 换成 `--mobile` 或 `--print` 可分别生成手机或打印 PDF。`--urgent` 采用紧凑排版，内容精简由编课阶段完成。`--offline` 默认生成 PDF。已明确指定的 `--format web` 或 `--format pdf` 优先。总入口会给重名 PDF 编号，更新网页时检查课程身份与题目 ID。

- [如何盘点和解析材料](references/materials.md) · [公开资料边界](references/material-acquisition.md) · [试题标注与排序](references/knowledge-prioritization.md)
- [如何填写课程 JSON](references/course-data.md) · [练习设计](references/exercise-design.md) · [交付检查](references/quality-checklist.md)
- 联合示例命令为 `python scripts/build_review.py course-a.json course-b.json --joint --format web -d joint/dist`。只在同意后执行。需要本机点击原件时加 `--materials-root 原件目录`，链接以网页位置为基准，跨盘时将原件与工程放在同一盘，或只显示定位。更新前用 `validate_course.py --previous` 检查增删改。

## 隐私与迁移

为延续旧版偏好和进度，更名后沿用原有配置目录、环境变量和浏览器存储键。默认需求表为 `~/.course-review/profile.yaml`，采用兼容 YAML 1.2 的 JSON 写法。仓库只带[空白示例](assets/profile.example.yaml)。若需手写缩进式 YAML，安装可选 PyYAML。用 `COURSE_REVIEW_HOME` 指定独立私有目录。仅明确的长期偏好才写入 preferences。本次考试日期与复习模式跟随课程，详细命令见[需求表说明](references/requirement-interview.md)。

网页记录保存在本机浏览器，学习日期取本机当日。网页本身含题目、答案和来源，导出文件含笔记与作答。更换路径、电脑、浏览器或清理数据之前先导出 JSON，再从新网页导入。全局需求表不会替代这份备份。不要发布私人材料、记录或未经授权的课程成品。

## 开发与打包

```sh
python -B -m unittest discover -s tests -v
python -B tests/browser_check.py
python -B tools/release.py --output ../Learning-skill-release
```

将 `COURSE_REVIEW_TEST_PDF` 设为 `1` 可包含真实 PDF 构建。`browser_check.py --sample 路径` 可检查可信的其他复习网页的导航和笔记重载。打包按白名单生成技能包 `Learning-skill.zip` 和完整项目包 `Learning-skill-project.zip`，已有同名包时不会覆盖。没有自动发布操作。

借鉴 [book-to-skill](https://github.com/virgiliojr94/book-to-skill) 的分章读取、多来源归纳、主题关联、原文核验与增量更新思路。独立实现的工具和说明按 [MIT](LICENSE) 授权。用户教材、习题、笔记和私人复习成果不在授权范围内。
