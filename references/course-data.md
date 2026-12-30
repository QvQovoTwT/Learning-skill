# v1 课程数据契约

新课程及工程、文献、实践学习见 [v2 课程与反馈](v2.md)。

v1 的三个 JSON Schema 在 `schemas/`。可复制 `examples/probability.json` 的结构，替换全部内容。新版构建器支持受限 Markdown 和离线数学公式。原始 HTML 会转义。结构图可用分行箭头和分步描述。字段不接受额外属性。所有 ID 使用小写英文字母开头、含数字或连字符，最多 80 字符，勿按排序重编号。

| 对象 | 必填内容与语义 |
| --- | --- |
| 课程 | `id, title, subject, mode, scope, overview, sources, topics, questions, quick, coverage`。模式为 `system/exam/quick`。`quick` 是速查句数组。 |
| 来源 | `id, title, kind`。`local` 必有 `path`（原件目录内相对路径，用 /）。`web` 必有 `url, accessed`（YYYY-MM-DD）。`original` 为自编。可写 `edition` 区分版本。 |
| 知识点 | `id, chapter, title, aliases[], priority, reason, intro, why, explanation, steps[], example, pitfalls[], related[], refs[]`。`priority` 为 `core/normal/extra`。`example` 必有 `prompt, steps[], answer`。 |
| 关联和出处 | `related` 每项为 `{"topic":"bayes","label":"反向推断"}`，跨课加 `course` 目标 ID。`refs` 至少一项，每项 `source, location, note`。题目的 `ref` 用同一结构。 |
| 题 | `id, topic, stage, type, origin, prompt, answer, hints[], explanation`。`stage` 为 `topic/chapter`，章节题指向该章主考点。`origin` 为 `excerpt/adapted/original`，前两种必有真实 `ref`。`single/multiple` 要 `options[]`，答案为从 0 开始的下标数组。`short` 要字符串答案和 `rubric[]`。 |
| 覆盖 | 每行 `label, status, note`。本地文件用完整相对路径作 label 的一部分。章节和知识点也要写明去向。 |

## 精确定位

PDF 用「第 12–14 页 · 例 2」，PPT 用「第 6 张」，Word 用「第 3 段」，文本用「第 4–8 行」。按提取位置而非印刷页核查，可在 note 补印刷页。标注读什么、为何读、在何处停。网页记录真实栏目或视频时间，不知道就写明。无法对应物理编号的命名小节需人工核验。验证命令检查编号是否在已提取区间，不能证明引文与结论相符。

## 增量

先保存旧版结构数据和导出的进度，按材料内容 ID 比较变化。保留既有 course/topic/question ID 和网页路径。相同题目改解释可沿用 ID，修改题干、选项、答案或主考点必须分配新 ID。检查 `--previous` 输出中所有 retired 项，避免误删。多课相同主题 ID 依靠课程 ID 区分。不同课程不要复用课程 ID。网页本地存储取决于浏览器及路径，换路径、换设备或从单科转联合时用导出与导入。
