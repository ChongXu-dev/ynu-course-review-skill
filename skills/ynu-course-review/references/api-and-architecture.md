# 云大学堂技术接口、目录规范与 AI Agent 并行处理指南

本文档面向 AI Agent 与开发者，说明云大学堂录播提取的底层接口规范、标准产出目录及大课防遗漏处理 SOP。

---

## 1. 云大学堂（`course.ynu.edu.cn`）底层接口规范

平台录播页 URL 格式：
```text
https://course.ynu.edu.cn/learn/videoreview/<courseId>?id=<id>&schoolYear=<学年>&semester=<学期>[&week=...&weekDay=...&realSection=...]
```

仅需 **2 个同源 `GET` 接口**（复用浏览器登录态 Cookie，无需自定义认证 Header）即可拉取全课字幕：

1. **课程元数据与全学期录播目录**：
   ```http
   GET https://course.ynu.edu.cn/learn/v1/course/recording/video/info?courseId=<courseId>&id=<id>&schoolYear=<schoolYear>&semester=<semester>
   ```
   - 遍历 `data.recordingVideoInfoShows` 中 `ifStart === true` 的周次 → `recordInfoDetailList` 即得全部已开课节次。
   - 每节课的 `videoInfoList` 包含多个机位流（`教师画面`、`导切`、`屏幕画面`、`学生画面`），**按上述优先级顺序尝试拉取**，以 `教师画面` 为首选（学生画面通常无 ASR 字幕）。

2. **单节课 `WEBVTT` 语音转文本**：
   ```http
   GET https://course.ynu.edu.cn/rman/v1/search/webvtt?contentId=<videoId>&voice=true&isSysAuth=true&lang=source
   ```
   - ⚠️ **`isSysAuth=true` 为必填参数**：省略或传 `false` 返回 0 字节；传 `0`/`1` 返回 HTTP 400。
   - 成功返回带毫秒时间戳的标准 `WEBVTT` 文本（`text/vtt; charset=utf-8`）。

3. **可选补充接口（平台关键词）**：
   ```http
   GET https://course.ynu.edu.cn/learn/v1/homepage/course/keywordAndAbstract?videoId=<videoId>
   ```

---

## 2. 标准化课程输出目录结构

运行 `process_course.py` + AI 整理完成后，每门课统一按如下结构归档：

```text
<课程名>/
├── 00_课程信息与提取核查报告.md          # 课程元数据 + 全量节次字数/状态表（防漏课核查）
├── 00_raw_data/                         # 原始数据与辅助索引（切勿提交至公开 GitHub）
│   ├── course_info.json                 # 原始课程目录接口响应
│   ├── <课程名>_raw_export.json          # 原始导出大包
│   ├── parsed_lessons.json              # 结构化分段 JSON
│   ├── exam_signals.json                # 自动初筛考试强信号 JSON
│   ├── exam_signals_report.md           # 自动初筛考试强信号可读报告（精准定位老师划重点）
│   ├── vtt/                             # 原始 .vtt 字幕备份
│   ├── 网页AI分批上传包/                 # 按约 3.8 万字自动合并的 Markdown 分批包（给网页大模型用）
│   └── batch_summaries/                 # AI Agent 并行分批分析阶段性摘要
├── 01_原始逐字稿/                        # 逐节带 [HH:MM:SS] 时间戳的原始逐字稿
│   ├── 01_第01周_周二_第3节_MMDD.md
│   └── ...
├── 02_每节课笔记/                        # 逐节精炼笔记（主线、术语纠偏、考点分级、例题、考试原话）
│   ├── 01_第01周_周二_第3节_MMDD_笔记.md
│   └── ...
├── 03_期末总复习手册.md                  # 全课知识框架 + S/A/B 分级考点 + 大题模板 + 对比表
├── 04_老师划重点原话摘录.md              # 按考务与章节汇总的老师重点原话（附精确时间戳）
└── 05_高频考点自测题与背诵卡片.md         # 闭卷/开卷定制客观题避坑自测 + 主观大题背诵卡片
```

---

## 3. AI Agent 大课并行分析与质控 SOP

当一门课超过 12 节（常见 30–60 节，总字数 20 万–60 万字）时，Agent **严禁**仅凭前几节或关键词索引就草率写复习手册，必须按以下质控流程执行：

1. **先读核查报告与考试信号索引**：
   - 读取 `00_课程信息与提取核查报告.md` 与 `00_raw_data/exam_signals_report.md`，摸清全学期周次、理论课 vs 实验/习题课分布、考务公告与空白节次。
2. **分批全量精读（每批 4–8 节，建议 2–4 批并发以防限流）**：
   - 读取每一节逐字稿时，**必须检查文件是否因单次读取字节/行数上限被截断**，若截断必须用偏移/行号续读至末尾，确保零截断、零跳课。
   - 按课程所属学科语境精准纠偏 ASR 错别字，同时严禁编造课堂未讲内容。
   - 为每一节课（含 `SHORT` 与 `EMPTY` 节次）写入对应的 `02_每节课笔记/<原文件名>_笔记.md`，并汇总阶段性摘要至 `00_raw_data/batch_summaries/batch_<N>.md`。
3. **跨批次综合产出三大核心文档**：
   - 通读全部 `batch_<N>.md` 与 `exam_signals_report.md`，生成：
     - `03_期末总复习手册.md`
     - `04_老师划重点原话摘录.md`
     - `05_高频考点自测题与背诵卡片.md`
4. **最终核查**：
   - 运行 `python process_course.py --verify "<课程名>"`，确认逐字稿数 = 总节次、`02_每节课笔记/` 覆盖全部节次、核心汇总文档齐全。
