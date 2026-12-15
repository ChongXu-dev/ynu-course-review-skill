---
name: ynu-course-review
description: Extract all recorded lecture speech-to-text transcripts from Yunnan University's YunDa Classroom (云大学堂, course.ynu.edu.cn) 「课程直录播」 and organize them into per-lesson notes, a final exam study guide, timestamped teacher exam-highlight quotes, and self-test flashcards. Use whenever the user asks to extract 云大学堂/云南大学课程录播语音文本, get a YunDa Cookie, archive course transcripts, or generate final exam review materials from recorded lectures.
---

# 云大学堂录播语音提取与期末复习整理 Skill（`ynu-course-review`）

本 Skill 用于帮助云南大学**任意专业、任意课程**的学生，从云大学堂（`course.ynu.edu.cn`）的「课程直录播」中一键提取整门课全部已开课节次的老师语音转文本，自动按文件夹规范归档，并系统提炼出可直接用于期末复习的高质量资料。

## 核心资源导航（按需读取）

- **零基础进课与获取 Cookie 保姆指南**：[`references/cookie-guide.md`](./references/cookie-guide.md)（面向非计算机专业同学，提供「免 Cookie 浏览器一键导出」与「6 步获取 Cookie」双方案及排错表）
- **通用大模型期末复习提示词工具包**：[`references/llm-study-prompt.md`](./references/llm-study-prompt.md)（当用户想把逐字稿发给 DeepSeek / Kimi / 豆包 / ChatGPT / Claude / Gemini 等任意大模型时提供）
- **底层接口、目录结构与并行质控规范**：[`references/api-and-architecture.md`](./references/api-and-architecture.md)
- **可复用脚本（全部零第三方依赖）**：
  - [`scripts/ynu_fetch.py`](./scripts/ynu_fetch.py) — Python 命令行直连拉取全课录播字幕（支持自动清洗 Cookie 与 `--process` 一键归档）
  - [`scripts/ynu_browser_extractor.js`](./scripts/ynu_browser_extractor.js) — 免 Cookie 浏览器控制台脚本（支持 `"json"` 与零 Python `"markdown"` 双导出模式）
  - [`scripts/process_course.py`](./scripts/process_course.py) — 原始 JSON 解析、逐节归档、全学科考试信号初筛、网页 AI 分批上传包生成与目录完整性核查

---

## 执行前必查前提：确认进入「课程直录播 → 具体课程页」

在引导用户操作或执行提取前，**必须首先确认用户已经点进具体某一门课程的直录播播放页面**，而不是停留在「课程直录播」的外层课程列表：

- ❌ **错误网址（列表外层，无法提取）**：`https://course.ynu.edu.cn/learn/videoreview`
- ✅ **正确网址（具体课程播放页）**：`https://course.ynu.edu.cn/learn/videoreview/<courseId>?id=<id>&schoolYear=<学年>&semester=<学期>...`

> 只需进入该课程**任意一节课**的播放页即可，脚本会自动拉取该课全学期从第 1 周到最新一周的全部已开课节次。

---

## 标准端到端工作流

### 第 0 步：确认课程上下文与提取路线

向用户快速确认两件事（若用户已提供则直接进入下一步）：
1. **期末考核形式**：闭卷笔试 / 开卷笔试 / 半开卷 / 考查论文 / 暂不清楚（用于定制自测题与复习重点风格）。
2. **数据获取方式**（二选一）：
   - **路线 A（免 Cookie，推荐零基础同学）**：引导用户按 [`references/cookie-guide.md`](./references/cookie-guide.md) 的「方案一」，在具体课程直录播播放页按 `F12`（或右键「检查」）→ `Console`，运行 [`scripts/ynu_browser_extractor.js`](./scripts/ynu_browser_extractor.js) 下载 `<课程名>_raw_export.json` 并放入工作区。
   - **路线 B（本地 Cookie 命令行直连，适合连续抓多门课）**：引导用户按 [`references/cookie-guide.md`](./references/cookie-guide.md) 的「方案二」将 Cookie 保存到工作区根目录的 `.ynu_cookie.txt`，并提供具体课程播放页完整 URL。

> ⚠️ **隐私与安全红线**：
> - **不要让用户把 Cookie 直接明文发在公开聊天或提交到 Git 仓库**；引导其保存在本地 `.ynu_cookie.txt`（已被 `.gitignore` 忽略），且**绝不在回复或产出文件中回显真实 Cookie 内容**。
> - 若用户明确表示“不需要当前 Agent 整理，只要拿到文本自己发给其他大模型”，直接为其提供提取步骤、自动生成的 `00_raw_data/网页AI分批上传包/` 以及 [`references/llm-study-prompt.md`](./references/llm-study-prompt.md)。

---

### 第 1 步：批量提取、解析归档与完整性核查

根据用户提供的素材运行对应命令（注意使用本 Skill 目录下 `scripts/` 中的绝对或相对路径）：

- **若采用路线 B（URL + 本地 `.ynu_cookie.txt`）**：
  ```bash
  python <skill_dir>/scripts/ynu_fetch.py \
    --url "<具体课程直录播完整URL>" \
    --cookie-file ".ynu_cookie.txt" \
    --output-root "<工作区路径>" \
    --process
  ```
- **若采用路线 A（用户已用浏览器脚本导出 `<课程名>_raw_export.json`）**：
  ```bash
  python <skill_dir>/scripts/process_course.py \
    --input "<课程名>_raw_export.json" \
    --output-root "<工作区路径>"
  ```

提取与解析完成后，**立即读取**以下两份文件掌握全局：
1. `<课程名>/00_课程信息与提取核查报告.md`（核对总节数、`OK` / `SHORT` / `EMPTY` 分布与总字数）
2. `<课程名>/00_raw_data/exam_signals_report.md`（查看自动初筛的老师考务与划重点线索）

> 若用户只想用其他网页大模型自行整理，至此即可交付 `<课程名>/01_原始逐字稿/`、`<课程名>/00_raw_data/网页AI分批上传包/` 与 [`references/llm-study-prompt.md`](./references/llm-study-prompt.md)。

---

### 第 2 步：分批全量精读与逐节笔记生成（零跳课、零截断）

**严格遵循 [`references/api-and-architecture.md`](./references/api-and-architecture.md) 第 3 节的质控 SOP**：

1. **按 4–8 节为一批划分全课程**；若课程总节数 > 12 节，可启用只读/分析型子代理分批并行处理，但**每轮并发上限控制在 2–4 个子代理**（避免触发模型 API 限流）。
2. **强制完整阅读**：读取 `01_原始逐字稿/*.md` 时，必须确认文件已读到最后一行；若单次读取触发行数或字节截断，**必须续读至末尾**，绝不可只读前半节课就写笔记。
3. **全学科 ASR 术语纠偏与防幻觉**：
   - 根据课程所属专业（理工/计算机/经管/法学/医学/文史哲等）精准还原语音识别同音错字，不确定处括号注记原音；
   - 严禁脑补课堂未讲授的教材内容；对 `EMPTY` 或 `SHORT` 节次（如纯学生画面、实验巡场、短时录播），如实简记状态，绝不编造内容。
4. **逐节产出文件**：
   - 为**每一节课**生成 `<课程名>/02_每节课笔记/<原逐字稿文件名去后缀>_笔记.md`（包含：本节主线、核心知识点精讲、S/A/B 考点分级与易错点、课堂例题/测验、带精确 `[HH:MM:SS]` 时间戳的老师重点原话）；
   - 每批同步写入一份阶段性汇总到 `<课程名>/00_raw_data/batch_summaries/batch_<N>.md`，供第 3 步跨全课综合使用。

---

### 第 3 步：跨全课综合生成三大期末核心文档

通读全部 `batch_<N>.md` 与 `00_raw_data/exam_signals_report.md`（必要时回查原始逐字稿核对精确原话与公式），生成以下三份核心文档：

1. **`<课程名>/03_期末总复习手册.md`**：
   - 考情速报卡片（考试时间、闭卷/开卷形式、题型分值、平时分/考勤规则、明确不考范围）
   - 全课章节知识框架与权重标注
   - **S 级核心大题与综合分析专题**（含答题模板、解题步骤、采分点）
   - **A 级高频知识点与易混概念横向对比表** + 核心术语/缩写/公式速查表
   - B 级低权重/了解性内容提示
2. **`<课程名>/04_老师划重点原话摘录.md`**：
   - 按「考务与命题总纲」「分章高频重点与避坑提醒」「随堂测验/例题/作业原题」分类汇总；
   - **每条均保留精确 `[第XX节 HH:MM:SS]` 时间戳**，便于考前回看对应录播片段。
3. **`<课程名>/05_高频考点自测题与背诵卡片.md`**：
   - 15–20 道直击老师点名陷阱与随堂测验的客观题（单选/判断/填空，附详解）；
   - 8–12 张适配当前考核方式（闭卷重背诵口诀与踩分点，开卷重速查索引与分析框架）的主观大题背诵卡片。

---

### 第 4 步：终态完整性核查与交付

运行核查命令确认全部产物齐全、零缺漏：

```bash
python <skill_dir>/scripts/process_course.py --verify "<工作区路径>/<课程名>"
```

确认「缺失逐字稿 = 0」「`02_每节课笔记` 数量 = 总节次」「尚未生成的汇总复习文件 = 全部齐全」后，向用户汇报：
- 本次提取与整理统计（总节数、有效/短时/空字幕节次、总字数）；
- 所有核心复习文档的快捷路径与建议复习顺序（例如：先看 `04` 摸清考情 → 精读 `03` 过 S/A 级专题 → 刷 `05` 自测背诵 → 遇疑点查 `02` 与 `01` 时间戳回看视频）；
- 提醒用户保护好个人 Cookie（用完可在云大学堂点击退出登录），且切勿将老师课堂逐字稿公开发布传播。
