#!/usr/bin/env python3
"""
云南大学智慧教育平台（云大学堂）课程录播语音转文本 - 通用解析、归档、核查与分包脚本（零第三方依赖）

适用于全校任意专业课程（文/理/工/医/法/经管/艺术）。

用法：
  1. 解析浏览器脚本或 ynu_fetch.py 导出的原始 JSON：
       python process_course.py --input "<课程名>_raw_export.json" [--output-root .]
  2. 核查已生成的课程复习目录：
       python process_course.py --verify "<课程名>"
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# 全学科通用考试与划重点强信号（避开“计算机”“需求分析”等常见学科泛化词）
TIER1_EXAM_REGEX = re.compile(
    r"(期末|考试|必考|会考|常考|考到|考过|考点|考题|题型|考纲|考试范围|复习|划重点|"
    r"大题|主观题|客观题|简答题|选择题|单选题|多选题|判断题|填空题|名词解释|论述题|计算题|证明题|"
    r"分析题|材料分析|案例分析|病例分析|综合应用题?|公式推导|默写|"
    r"闭卷|开卷|半开卷|考核|平时成绩|平时分|期末成绩|占分|分值|往年|真题|原题|随堂测验|期中测试|思考题|"
    r"背下来|要背|背诵|牢记|一定要记住|重点掌握|重点看|这是重点|重中之重|特别注意|非常关键|核心内容|"
    r"经常让大家|每年.*分析|记住.*缩写|英文.*缩写|考的时候|不要搞混|区分清楚)"
)

VTT_TS_REGEX = re.compile(
    r"^\s*(\d{1,2}:\d{2}:\d{2}(?:\.\d{1,3})?|\d{2}:\d{2}(?:\.\d{1,3})?)\s*-->\s*"
    r"(\d{1,2}:\d{2}:\d{2}(?:\.\d{1,3})?|\d{2}:\d{2}(?:\.\d{1,3})?)"
)


def sanitize_filename(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\r\n]+', "_", str(name)).strip() or "unnamed"


def ts_to_seconds(ts: str) -> float:
    ts = ts.strip().replace(",", ".")
    parts = ts.split(":")
    if len(parts) == 3:
        h, m, s = int(parts[0]), int(parts[1]), float(parts[2])
        return h * 3600 + m * 60 + s
    if len(parts) == 2:
        m, s = int(parts[0]), float(parts[1])
        return m * 60 + s
    return 0.0


def seconds_to_hms(sec: float) -> str:
    total = max(0, int(round(sec)))
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def clean_cue_text(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("\ufeff", "").replace("\u200b", "")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_webvtt(vtt_text: str) -> List[Dict[str, Any]]:
    """解析 WEBVTT 为带起止秒数的 cue 列表。"""
    if not vtt_text or not vtt_text.strip():
        return []

    lines = vtt_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cues: List[Dict[str, Any]] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i].strip()
        m = VTT_TS_REGEX.match(line)
        if not m:
            i += 1
            continue

        start_raw, end_raw = m.group(1), m.group(2)
        start_sec = ts_to_seconds(start_raw)
        end_sec = ts_to_seconds(end_raw)
        i += 1
        text_lines: List[str] = []
        while i < n and lines[i].strip() != "":
            if VTT_TS_REGEX.match(lines[i].strip()):
                break
            text_lines.append(lines[i].strip())
            i += 1

        txt = clean_cue_text(" ".join(text_lines))
        if txt:
            cues.append(
                {
                    "start_sec": round(start_sec, 3),
                    "end_sec": round(end_sec, 3),
                    "start_ts": seconds_to_hms(start_sec),
                    "text": txt,
                }
            )
    return cues


def group_cues_into_paragraphs(
    cues: List[Dict[str, Any]], window_sec: float = 60.0, gap_break_sec: float = 12.0
) -> List[Dict[str, Any]]:
    """按约 60 秒窗口（或明显静默停顿）将零散 cue 合并成易读的时间戳段落。"""
    if not cues:
        return []

    paragraphs: List[Dict[str, Any]] = []
    buf_texts: List[str] = []
    para_start_sec = cues[0]["start_sec"]
    para_start_ts = cues[0]["start_ts"]
    prev_end_sec = cues[0]["end_sec"]

    for cue in cues:
        gap = cue["start_sec"] - prev_end_sec
        elapsed = cue["start_sec"] - para_start_sec
        if buf_texts and (elapsed >= window_sec or gap >= gap_break_sec):
            joined = "".join(buf_texts).strip()
            paragraphs.append(
                {
                    "start_sec": round(para_start_sec, 3),
                    "end_sec": round(prev_end_sec, 3),
                    "start_ts": para_start_ts,
                    "text": joined,
                }
            )
            buf_texts = []
            para_start_sec = cue["start_sec"]
            para_start_ts = cue["start_ts"]

        t = cue["text"]
        if buf_texts and re.search(r"[A-Za-z0-9]$", buf_texts[-1]) and re.match(r"^[A-Za-z0-9]", t):
            buf_texts.append(" " + t)
        else:
            buf_texts.append(t)
        prev_end_sec = max(prev_end_sec, cue["end_sec"])

    if buf_texts:
        paragraphs.append(
            {
                "start_sec": round(para_start_sec, 3),
                "end_sec": round(prev_end_sec, 3),
                "start_ts": para_start_ts,
                "text": "".join(buf_texts).strip(),
            }
        )

    return paragraphs


def detect_stream_type(video_name: str) -> str:
    if not video_name:
        return "未知"
    for tag in ("教师画面", "导切", "屏幕画面", "学生画面"):
        if tag in video_name:
            return tag
    return "其他画面"


def load_from_single_json(
    json_path: Path,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    course = data.get("course", {})
    lessons = data.get("lessons", [])
    raw_info = data.get("rawCourseInfo")
    meta = {
        "extractedAt": data.get("extractedAt", datetime.now().isoformat()),
        "sourceUrl": data.get("sourceUrl", ""),
        **course,
    }
    return meta, lessons, raw_info


def format_date_mmdd(week_date: str) -> str:
    m = re.match(r"^\d{4}-(\d{2})-(\d{2})", str(week_date or ""))
    if m:
        return f"{m.group(1)}{m.group(2)}"
    return "0000"


def format_teacher_names(teacher_list: Any) -> str:
    if not teacher_list:
        return "未知"
    names = []
    for t in teacher_list:
        if isinstance(t, dict):
            names.append(t.get("userName") or t.get("teacherName") or t.get("name") or str(t))
        else:
            names.append(str(t))
    return "、".join([n for n in names if n]) or "未知"


def format_simple_list(items: Any, key_candidates: Tuple[str, ...]) -> str:
    if not items:
        return "未知"
    vals = []
    for x in items:
        if isinstance(x, dict):
            if "xqShowName" in x or "jxlShowName" in x or "jsShowName" in x:
                parts = [x.get("xqShowName"), x.get("jxlShowName"), x.get("jsShowName")]
                loc = " ".join([str(p) for p in parts if p])
                if loc:
                    vals.append(loc)
                    continue
            found = next((x.get(k) for k in key_candidates if x.get(k)), None)
            vals.append(str(found) if found else str(x))
        else:
            vals.append(str(x))
    return "、".join([v for v in vals if v]) or "未知"


def extract_exam_signals(
    lesson_meta: Dict[str, Any], paragraphs: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    signals: List[Dict[str, Any]] = []
    for idx, p in enumerate(paragraphs):
        text = p["text"]
        t1_matches = sorted(set(m.group(0) for m in TIER1_EXAM_REGEX.finditer(text)))
        if t1_matches:
            signals.append(
                {
                    "tier": 1,
                    "lesson_index": lesson_meta["index"],
                    "lesson_label": lesson_meta["label"],
                    "file": lesson_meta["transcript_relpath"],
                    "paragraph_index": idx + 1,
                    "timestamp": p["start_ts"],
                    "keywords": t1_matches,
                    "text": text,
                }
            )
    return signals


def build_transcript_markdown(
    course_meta: Dict[str, Any], lesson_record: Dict[str, Any], paragraphs: List[Dict[str, Any]]
) -> str:
    lines: List[str] = []
    lines.append(f"# {lesson_record['title']}")
    lines.append("")
    lines.append("## 课程元数据")
    lines.append("")
    lines.append(f"- **课程名称**：{course_meta.get('courseName', '未知')}")
    lines.append(f"- **授课教师**：{format_teacher_names(course_meta.get('teacherList'))}")
    lines.append(
        f"- **节次编号**：第 {lesson_record['index']:02d} 节（第 {lesson_record['week']} 周 {lesson_record['weekDay']} 第 {lesson_record['realSection']} 节）"
    )
    lines.append(f"- **上课日期**：{lesson_record['weekDate'] or '未知'}")
    lines.append(
        f"- **提取画面流**：{lesson_record['stream_type']} (`{lesson_record['selectedVideoId'] or '无'}`)"
    )
    lines.append(
        f"- **文本状态**：`{lesson_record['status']}`（有效字数：{lesson_record['char_count']} 字，时间戳段落：{lesson_record['paragraph_count']} 段，原始字幕条数：{lesson_record['cue_count']} 条，末条时间：{lesson_record['last_ts']}）"
    )
    if lesson_record.get("keywords"):
        lines.append(f"- **平台自动关键词**：{'、'.join(lesson_record['keywords'])}")
    if lesson_record.get("status_note"):
        lines.append(f"- **状态说明**：{lesson_record['status_note']}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 原始语音转文本（带时间戳）")
    lines.append("")

    if not paragraphs:
        lines.append(f"> 本节课未获取到有效语音转文本。{lesson_record.get('status_note', '')}")
        lines.append("")
    else:
        for p in paragraphs:
            lines.append(f"**[{p['start_ts']}]** {p['text']}")
            lines.append("")

    return "\n".join(lines)


def build_web_llm_upload_packs(
    course_name: str,
    parsed_lessons: List[Dict[str, Any]],
    pack_dir: Path,
    max_chars_per_pack: int = 38000,
) -> List[Path]:
    """按字数上限自动合并逐字稿，生成方便直接拖拽给 DeepSeek/Kimi/豆包/ChatGPT/Gemini 网页版的分批上传包。"""
    pack_dir.mkdir(parents=True, exist_ok=True)
    # 清理旧包避免重跑残留
    for old in pack_dir.glob("*.md"):
        old.unlink()

    packs: List[List[Dict[str, Any]]] = []
    cur_pack: List[Dict[str, Any]] = []
    cur_chars = 0

    for lesson in parsed_lessons:
        l_chars = max(lesson["char_count"], 200)
        if cur_pack and (cur_chars + l_chars > max_chars_per_pack):
            packs.append(cur_pack)
            cur_pack = []
            cur_chars = 0
        cur_pack.append(lesson)
        cur_chars += l_chars

    if cur_pack:
        packs.append(cur_pack)

    written: List[Path] = []
    total_packs = len(packs)
    for p_idx, group in enumerate(packs, start=1):
        start_no = group[0]["index"]
        end_no = group[-1]["index"]
        p_chars = sum(x["char_count"] for x in group)
        fname = sanitize_filename(
            f"批次{p_idx:02d}_第{start_no:02d}-{end_no:02d}节_{course_name}.md"
        )
        lines = [
            f"# 《{course_name}》语音转文本分批包（第 {p_idx}/{total_packs} 批：第 {start_no:02d}–{end_no:02d} 节）",
            "",
            f"> 本批次共包含 **{len(group)}** 节课，合计约 **{p_chars:,}** 字。适合配合 `references/llm-study-prompt.md` 中的【提示词 1：分批精读】直接上传给任意网页版大模型。",
            "",
            "---",
            "",
        ]
        for lesson in group:
            lines.append(f"## {lesson['title']}（状态：`{lesson['status']}`，{lesson['char_count']} 字）")
            lines.append("")
            if not lesson["paragraphs"]:
                lines.append(f"> 无有效语音转文本：{lesson.get('status_note', '')}")
                lines.append("")
            else:
                for p in lesson["paragraphs"]:
                    lines.append(f"**[{p['start_ts']}]** {p['text']}")
                    lines.append("")
            lines.append("---")
            lines.append("")

        out_file = pack_dir / fname
        out_file.write_text("\n".join(lines), encoding="utf-8")
        written.append(out_file)

    return written


def process_course(
    meta: Dict[str, Any],
    lessons: List[Dict[str, Any]],
    raw_info: Optional[Dict[str, Any]],
    output_root: Path,
    single_json_path: Optional[Path] = None,
    pack_chars: int = 38000,
) -> Path:
    course_name = sanitize_filename(meta.get("courseName") or "未命名课程")
    course_dir = output_root / course_name
    raw_dir = course_dir / "00_raw_data"
    raw_vtt_dir = raw_dir / "vtt"
    pack_dir = raw_dir / "网页AI分批上传包"
    transcript_dir = course_dir / "01_原始逐字稿"
    notes_dir = course_dir / "02_每节课笔记"

    for d in (course_dir, raw_dir, raw_vtt_dir, pack_dir, transcript_dir, notes_dir):
        d.mkdir(parents=True, exist_ok=True)

    if raw_info is not None:
        (raw_dir / "course_info.json").write_text(
            json.dumps(raw_info, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    if single_json_path and single_json_path.exists():
        dst = raw_dir / single_json_path.name
        if single_json_path.resolve() != dst.resolve():
            shutil.copy2(single_json_path, dst)

    parsed_lessons: List[Dict[str, Any]] = []
    all_exam_signals: List[Dict[str, Any]] = []

    for pos, raw in enumerate(lessons, start=1):
        idx = int(raw.get("index") or pos)
        week_str = str(raw.get("week") or "0")
        week_num = int(week_str) if week_str.isdigit() else 0
        week_day = str(raw.get("weekDay") or "")
        real_sec = str(raw.get("realSection") or raw.get("section") or "")
        week_date = str(raw.get("weekDate") or "")
        mmdd = format_date_mmdd(week_date)

        sel_vid = str(raw.get("selectedVideoId") or "")
        sel_vname = str(raw.get("selectedVideoName") or "")
        stream_type = detect_stream_type(sel_vname)
        all_videos = raw.get("allVideos") or []
        has_teacher_stream = any("教师画面" in str(v.get("videoName", "")) for v in all_videos)

        vtt_text = str(raw.get("vtt") or "")
        if vtt_text.strip():
            vtt_archive_name = f"{idx:02d}_w{week_num:02d}_s{real_sec}_{sel_vid or 'novid'}.vtt"
            (raw_vtt_dir / vtt_archive_name).write_text(vtt_text, encoding="utf-8")

        cues = parse_webvtt(vtt_text)
        paragraphs = group_cues_into_paragraphs(cues)
        full_plain_text = "\n".join(p["text"] for p in paragraphs)
        char_count = len(re.sub(r"\s+", "", full_plain_text))
        last_ts = cues[-1]["start_ts"] if cues else "00:00:00"
        duration_sec = round(cues[-1]["end_sec"], 1) if cues else 0.0

        status_note = ""
        if char_count >= 500:
            status = "OK"
        elif char_count > 0:
            status = "SHORT"
            status_note = f"文本较短（仅 {char_count} 字，末条时间 {last_ts}），可能为课间空录、实操演示或短时录播。"
        else:
            status = "EMPTY"
            if not has_teacher_stream and all_videos:
                avail = "、".join(
                    sorted(set(detect_stream_type(str(v.get("videoName", ""))) for v in all_videos))
                )
                status_note = f"无教师画面流（仅有：{avail}），平台未生成语音转文本。"
            else:
                status_note = "平台接口返回空字幕（可能为空教室/未上课、实操无声或当日新录播仍在智能转写处理中）。"

        kw_obj = raw.get("keywordAndAbstract") or {}
        keywords = (
            kw_obj.get("keyword")
            if isinstance(kw_obj, dict) and isinstance(kw_obj.get("keyword"), list)
            else []
        )
        abstract = kw_obj.get("description") if isinstance(kw_obj, dict) else None

        fname = sanitize_filename(f"{idx:02d}_第{week_num:02d}周_{week_day}_第{real_sec}节_{mmdd}.md")
        transcript_relpath = f"01_原始逐字稿/{fname}"
        label = f"第{idx:02d}节（第{week_num}周 {week_day} 第{real_sec}节 {week_date}）"
        title = f"第{idx:02d}节：第{week_num}周 {week_day} 第{real_sec}节（{week_date}）"

        record = {
            "index": idx,
            "week": week_num,
            "weekDay": week_day,
            "realSection": real_sec,
            "weekDate": week_date,
            "mmdd": mmdd,
            "label": label,
            "title": title,
            "selectedVideoId": sel_vid,
            "selectedVideoName": sel_vname,
            "stream_type": stream_type,
            "has_teacher_stream": has_teacher_stream,
            "all_stream_count": len(all_videos),
            "status": status,
            "status_note": status_note,
            "cue_count": len(cues),
            "paragraph_count": len(paragraphs),
            "char_count": char_count,
            "last_ts": last_ts,
            "duration_sec": duration_sec,
            "keywords": keywords,
            "abstract": abstract,
            "transcript_relpath": transcript_relpath,
            "transcript_filename": fname,
            "paragraphs": paragraphs,
        }

        md_content = build_transcript_markdown(meta, record, paragraphs)
        (transcript_dir / fname).write_text(md_content, encoding="utf-8")

        signals = extract_exam_signals(record, paragraphs)
        all_exam_signals.extend(signals)
        parsed_lessons.append(record)

    pack_files = build_web_llm_upload_packs(
        course_name, parsed_lessons, pack_dir, max_chars_per_pack=pack_chars
    )

    summary_stats = {
        "courseName": meta.get("courseName", course_name),
        "courseId": meta.get("courseId", ""),
        "teacher": format_teacher_names(meta.get("teacherList")),
        "college": format_simple_list(meta.get("collegeList"), ("value", "collegeName", "name")),
        "location": format_simple_list(meta.get("coursePositionList"), ("positionName", "name")),
        "schoolYear": meta.get("schoolYear", ""),
        "semester": meta.get("semester", ""),
        "courseTime": meta.get("courseTime")
        or format_simple_list(meta.get("courseTimeList"), ("courseTime", "time", "value", "name")),
        "sourceUrl": meta.get("sourceUrl", ""),
        "extractedAt": meta.get("extractedAt", ""),
        "total_lessons": len(parsed_lessons),
        "ok_lessons": sum(1 for x in parsed_lessons if x["status"] == "OK"),
        "short_lessons": sum(1 for x in parsed_lessons if x["status"] == "SHORT"),
        "empty_lessons": sum(1 for x in parsed_lessons if x["status"] == "EMPTY"),
        "total_chars": sum(x["char_count"] for x in parsed_lessons),
        "total_paragraphs": sum(x["paragraph_count"] for x in parsed_lessons),
        "total_cues": sum(x["cue_count"] for x in parsed_lessons),
        "tier1_exam_signal_count": len(all_exam_signals),
        "web_upload_pack_count": len(pack_files),
    }

    (raw_dir / "parsed_lessons.json").write_text(
        json.dumps({"summary": summary_stats, "lessons": parsed_lessons}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (raw_dir / "exam_signals.json").write_text(
        json.dumps(
            {
                "courseName": summary_stats["courseName"],
                "total_signals": len(all_exam_signals),
                "signals": all_exam_signals,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    sig_lines = [
        f"# 《{summary_stats['courseName']}》课堂考试与重点信号自动初筛索引",
        "",
        f"> 自动匹配包含「期末、考试、必考、会考、题型、闭卷、开卷、简答、选择、计算、论述、案例分析、复习、划重点、背诵」等强信号的原始段落，共命中 **{len(all_exam_signals)}** 条（按节次与时间顺序排列）。",
        "",
    ]
    current_lesson = None
    for s in all_exam_signals:
        if s["lesson_index"] != current_lesson:
            current_lesson = s["lesson_index"]
            sig_lines.append(f"## {s['lesson_label']}")
            sig_lines.append("")
        kws = " / ".join(s["keywords"])
        sig_lines.append(f"- **[{s['timestamp']}]** `命中词：{kws}`")
        sig_lines.append(f"  > {s['text']}")
        sig_lines.append("")
    (raw_dir / "exam_signals_report.md").write_text("\n".join(sig_lines), encoding="utf-8")

    rep_lines = [
        f"# 《{summary_stats['courseName']}》课程信息与语音文本提取核查报告",
        "",
        "## 1. 课程基本信息",
        "",
        f"- **课程名称**：{summary_stats['courseName']}",
        f"- **授课教师**：{summary_stats['teacher']}",
        f"- **开课学院**：{summary_stats['college']}",
        f"- **学年学期**：{summary_stats['schoolYear']} {summary_stats['semester']}",
        f"- **上课时间**：{summary_stats['courseTime']}",
        f"- **上课地点**：{summary_stats['location']}",
        f"- **Course ID**：`{summary_stats['courseId']}`",
        f"- **提取时间**：{summary_stats['extractedAt']}",
        "",
        "## 2. 提取完整性统计",
        "",
        "| 指标 | 数值 |",
        "| :--- | ---: |",
        f"| 平台已开课录播总节数 | **{summary_stats['total_lessons']}** 节 |",
        f"| 成功提取完整逐字稿（`OK`，≥500字） | **{summary_stats['ok_lessons']}** 节 |",
        f"| 短时/少量文本（`SHORT`，1–499字） | **{summary_stats['short_lessons']}** 节 |",
        f"| 无语音转文本（`EMPTY`，0字） | **{summary_stats['empty_lessons']}** 节 |",
        f"| 累计提取有效总字数 | **{summary_stats['total_chars']:,}** 字 |",
        f"| 累计时间戳段落数 | **{summary_stats['total_paragraphs']:,}** 段 |",
        f"| 自动初筛考试强信号段落 | **{summary_stats['tier1_exam_signal_count']}** 条 |",
        f"| 网页大模型分批上传包 | **{summary_stats['web_upload_pack_count']}** 个（位于 `00_raw_data/网页AI分批上传包/`） |",
        "",
        "## 3. 异常 / 空字幕节次核查",
        "",
    ]

    anomalies = [x for x in parsed_lessons if x["status"] != "OK"]
    if not anomalies:
        rep_lines.append("全部节次均已完整提取到有效语音转文本，无空缺或异常。")
    else:
        for a in anomalies:
            rep_lines.append(
                f"- **第 {a['index']:02d} 节**（第{a['week']}周 {a['weekDay']} 第{a['realSection']}节 {a['weekDate']}）：`{a['status']}` — {a['status_note']}"
            )

    rep_lines.extend(
        [
            "",
            "## 4. 全量节次核查明细表",
            "",
            "| 序号 | 周次 | 星期/节次 | 日期 | 画面流 | 字数 | 段落 | 末条时间 | 状态 | 逐字稿文件 |",
            "| ---: | :--- | :--- | :--- | :--- | ---: | ---: | :--- | :--- | :--- |",
        ]
    )
    for x in parsed_lessons:
        rep_lines.append(
            f"| {x['index']:02d} | 第{x['week']:02d}周 | {x['weekDay']} 第{x['realSection']}节 | {x['weekDate']} | "
            f"{x['stream_type']} | {x['char_count']:,} | {x['paragraph_count']} | {x['last_ts']} | "
            f"`{x['status']}` | [{x['transcript_filename']}](./{x['transcript_relpath']}) |"
        )

    rep_lines.append("")
    (course_dir / "00_课程信息与提取核查报告.md").write_text("\n".join(rep_lines), encoding="utf-8")

    return course_dir


def verify_course_dir(course_dir: Path) -> int:
    """核查课程目录结构与产物完整性。"""
    if not course_dir.exists():
        print(f"[ERROR] 课程目录不存在: {course_dir}")
        return 1

    raw_parsed = course_dir / "00_raw_data" / "parsed_lessons.json"
    if not raw_parsed.exists():
        print("[ERROR] 缺少 00_raw_data/parsed_lessons.json")
        return 1

    data = json.loads(raw_parsed.read_text(encoding="utf-8"))
    summary = data["summary"]
    lessons = data["lessons"]

    missing_transcripts = [
        l["transcript_relpath"] for l in lessons if not (course_dir / l["transcript_relpath"]).exists()
    ]
    notes_dir = course_dir / "02_每节课笔记"
    note_files = sorted(notes_dir.glob("*.md")) if notes_dir.exists() else []
    deliverables = [
        "00_课程信息与提取核查报告.md",
        "03_期末总复习手册.md",
        "04_老师划重点原话摘录.md",
        "05_高频考点自测题与背诵卡片.md",
    ]
    missing_deliverables = [f for f in deliverables if not (course_dir / f).exists()]

    print(f"=== 核查报告: {course_dir.name} ===")
    print(
        f"总节次: {summary['total_lessons']} | OK: {summary['ok_lessons']} | SHORT: {summary['short_lessons']} | EMPTY: {summary['empty_lessons']}"
    )
    print(
        f"总字数: {summary['total_chars']:,} | 网页上传分包数: {summary.get('web_upload_pack_count', 0)} | 缺失逐字稿: {len(missing_transcripts)}"
    )
    print(f"02_每节课笔记 Markdown 文件数: {len(note_files)}")
    print(f"尚未生成的汇总复习文件: {missing_deliverables or '全部齐全'}")
    if missing_transcripts:
        print("缺失逐字稿:", missing_transcripts[:10])
        return 2
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="云大学堂课程录播语音转文本解析、归档与核查工具")
    parser.add_argument("--input", type=Path, help="ynu_browser_extractor.js 或 ynu_fetch.py 导出的原始 JSON 路径")
    parser.add_argument("--output-root", type=Path, default=Path.cwd(), help="课程输出根目录（默认当前目录）")
    parser.add_argument("--pack-chars", type=int, default=38000, help="网页AI分批上传包的单包目标字数（默认 38000）")
    parser.add_argument("--verify", type=Path, help="核查已生成的课程目录")
    args = parser.parse_args()

    if args.verify:
        return verify_course_dir(args.verify)

    if not args.input:
        parser.error("请指定 --input <json路径>（或使用 --verify <课程目录>）")

    if not args.input.exists():
        print(f"[ERROR] 找不到输入文件: {args.input}", file=sys.stderr)
        return 1

    meta, lessons, raw_info = load_from_single_json(args.input)
    course_dir = process_course(
        meta,
        lessons,
        raw_info,
        args.output_root,
        single_json_path=args.input,
        pack_chars=max(10000, args.pack_chars),
    )

    print(f"[DONE] 已生成课程目录: {course_dir}")
    return verify_course_dir(course_dir)


if __name__ == "__main__":
    sys.exit(main())
