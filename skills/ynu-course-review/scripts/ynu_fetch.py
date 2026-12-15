#!/usr/bin/env python3
"""
云南大学智慧教育平台（云大学堂）课程录播语音转文本 - 命令行直连提取脚本（零第三方依赖）

特点：
  - 仅依赖 Python 3.8+ 标准库，无需 pip install 任何第三方包；
  - 内置强容错 Cookie 清洗（自动去除误复制的 "Cookie:" 前缀、引号、换行、BOM，支持解析 Copy as cURL 片段）；
  - 自动兼容 Windows 隐藏后缀导致的 `.ynu_cookie.txt.txt` 文件名；
  - 对非计算机专业同学友好的中文排错提示；
  - 支持 --process 自动调用同目录 process_course.py 完成解析、核查与网页AI分批上传包生成。

用法示例：
  python ynu_fetch.py \
    --url "https://course.ynu.edu.cn/learn/videoreview/<courseId>?id=...&schoolYear=...&semester=..." \
    --cookie-file ".ynu_cookie.txt" \
    --process
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


BASE_ORIGIN = "https://course.ynu.edu.cn"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def sanitize_filename(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\r\n]+', "_", str(name)).strip() or "unnamed"


def normalize_cookie(raw_cookie: str) -> str:
    """清洗用户从浏览器复制的 Cookie，兼容常见误粘贴格式。"""
    text = (raw_cookie or "").replace("\ufeff", "").strip()
    if not text:
        return ""

    # 兼容用户误粘贴整段 Copy as cURL (bash / cmd / PowerShell)
    if text.lower().startswith("curl "):
        m = re.search(r"""(?:-b|--cookie)\s+['"]([^'"]+)['"]""", text)
        if not m:
            m = re.search(r"""-H\s+['"]cookie:\s*([^'"]+)['"]""", text, re.IGNORECASE)
        if m:
            text = m.group(1).strip()

    # 合并多行并去掉首尾误加的 Cookie: 前缀和成对引号
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) > 1:
        # 若粘贴了多行请求头，优先抽取 Cookie: 那一行
        cookie_line = next((ln for ln in lines if re.match(r"^cookie\s*:", ln, re.IGNORECASE)), None)
        text = cookie_line if cookie_line else " ".join(lines)
    else:
        text = lines[0] if lines else ""

    text = re.sub(r"^cookie\s*:\s*", "", text, flags=re.IGNORECASE).strip()
    if len(text) >= 2 and ((text[0] == '"' and text[-1] == '"') or (text[0] == "'" and text[-1] == "'")):
        text = text[1:-1].strip()

    return text


def resolve_cookie_file(cookie_file: Optional[Path]) -> Optional[Path]:
    """查找 Cookie 文件，自动兼容 Windows 隐藏后缀产生的 `.ynu_cookie.txt.txt`。"""
    candidates: List[Path] = []
    if cookie_file:
        candidates.append(cookie_file)
        if not cookie_file.exists():
            candidates.append(Path(str(cookie_file) + ".txt"))
    else:
        candidates.extend([Path(".ynu_cookie.txt"), Path(".ynu_cookie.txt.txt")])

    for c in candidates:
        if c.exists() and c.is_file():
            return c
    return None


def parse_course_url(url: str) -> Dict[str, str]:
    raw_url = (url or "").strip().strip('"').strip("'")
    parsed = urllib.parse.urlparse(raw_url)
    if parsed.netloc and "course.ynu.edu.cn" not in parsed.netloc:
        raise ValueError(
            f"检测到非云大学堂网址：{raw_url}\n"
            "请确认你打开的是云南大学智慧教育平台（https://course.ynu.edu.cn）。"
        )

    parts = [p for p in parsed.path.split("/") if p]
    if "videoreview" not in parts:
        raise ValueError(
            "网址格式不对：未检测到 /learn/videoreview/。\n"
            "请先在云大学堂进入「课程直录播」，再点击进入具体某一门课程的录播播放页面后复制浏览器地址栏完整网址。"
        )

    idx = parts.index("videoreview")
    if idx + 1 >= len(parts) or not parts[idx + 1].strip():
        raise ValueError(
            "你复制的像是「课程直录播」的课程列表外层页（/learn/videoreview），还没有点进具体课程！\n"
            "请先点击你要复习的那一门课程卡片进入播放页面，再复制浏览器地址栏里的完整网址。"
        )

    course_id = parts[idx + 1]
    qs = urllib.parse.parse_qs(parsed.query)
    item_id = (qs.get("id") or [""])[0]
    school_year = (qs.get("schoolYear") or [""])[0]
    semester = (qs.get("semester") or [""])[0]

    if not item_id:
        raise ValueError(
            "网址中缺少 `?id=...` 参数！\n"
            "请从云大学堂「课程直录播」点进具体课程的某一节课播放页，并复制地址栏中“完整”的网址（包含 ?id=...&schoolYear=...&semester=...）。"
        )

    return {
        "courseId": course_id,
        "id": item_id,
        "schoolYear": school_year,
        "semester": semester,
    }


def http_get_text(
    url: str, cookie: str, referer: str, timeout: int = 30, retries: int = 2
) -> Tuple[int, str]:
    last_exc: Optional[Exception] = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(
            url,
            headers={
                "Cookie": cookie,
                "Referer": referer,
                "User-Agent": USER_AGENT,
                "Accept": "*/*",
                "X-Requested-With": "XMLHttpRequest",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                return resp.status, raw.decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace") if e.fp else ""
            if e.code >= 500 and attempt < retries:
                time.sleep(0.5 * (attempt + 1))
                continue
            return e.code, body
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(0.5 * (attempt + 1))
                continue
            raise last_exc
    return 0, ""


def sort_videos_by_priority(video_list: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    def score(v: Dict[str, Any]) -> int:
        name = str(v.get("videoName") or "")
        if "教师画面" in name:
            return 0
        if "导切" in name:
            return 1
        if "屏幕画面" in name:
            return 2
        if "学生画面" in name:
            return 3
        return 4

    return sorted(video_list, key=score)


def fetch_one_lesson(
    idx: int,
    total: int,
    lesson: Dict[str, Any],
    cookie: str,
    referer: str,
    delay_sec: float = 0.1,
) -> Dict[str, Any]:
    candidates = sort_videos_by_priority(lesson.get("videoInfoList") or [])
    selected = candidates[0] if candidates else None
    vtt_text = ""
    vtt_status = 0
    kw_data = None
    error: Optional[str] = None

    for cand in candidates:
        vid = cand.get("videoId")
        if not vid:
            continue
        vtt_url = (
            f"{BASE_ORIGIN}/rman/v1/search/webvtt?"
            + urllib.parse.urlencode(
                {
                    "contentId": vid,
                    "voice": "true",
                    "isSysAuth": "true",
                    "lang": "source",
                }
            )
        )
        try:
            status, body = http_get_text(vtt_url, cookie, referer)
            vtt_status = status
            if status == 200 and len(body.strip()) > 20 and "WEBVTT" in body[:64]:
                selected = cand
                vtt_text = body
                break
        except Exception as exc:
            error = str(exc)
        time.sleep(delay_sec)

    if selected and selected.get("videoId"):
        kw_url = (
            f"{BASE_ORIGIN}/learn/v1/homepage/course/keywordAndAbstract?videoId="
            + urllib.parse.quote(selected["videoId"])
        )
        try:
            st, body = http_get_text(kw_url, cookie, referer)
            if st == 200:
                kw_json = json.loads(body)
                kw_data = kw_json.get("data")
        except Exception:
            pass

    tag = f"OK ({len(vtt_text)} chars)" if vtt_text else f"EMPTY (HTTP {vtt_status})"
    print(
        f"[{idx:02d}/{total}] 第{lesson['week']}周 {lesson['weekDay']} 第{lesson['realSection']}节 ({lesson['weekDate']}) -> {tag}",
        flush=True,
    )

    return {
        "index": idx,
        "week": lesson["week"],
        "weekStartDate": lesson["weekStartDate"],
        "weekEndDate": lesson["weekEndDate"],
        "weekDate": lesson["weekDate"],
        "weekDay": lesson["weekDay"],
        "section": lesson["section"],
        "realSection": lesson["realSection"],
        "replaySectionId": lesson["replaySectionId"],
        "startTime": (selected or {}).get("startTime", ""),
        "endTime": (selected or {}).get("endTime", ""),
        "selectedVideoId": (selected or {}).get("videoId", ""),
        "selectedVideoName": (selected or {}).get("videoName", ""),
        "allVideos": [
            {
                "videoId": v.get("videoId", ""),
                "videoName": v.get("videoName", ""),
                "startTime": v.get("startTime", ""),
                "endTime": v.get("endTime", ""),
            }
            for v in (lesson.get("videoInfoList") or [])
        ],
        "vttStatus": vtt_status,
        "vttLength": len(vtt_text),
        "vtt": vtt_text,
        "keywordAndAbstract": kw_data,
        "error": error,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="云南大学「云大学堂」课程录播语音转文本命令行提取器（零第三方依赖）"
    )
    parser.add_argument(
        "--url",
        required=True,
        help="课程直录播具体课程播放页完整 URL（须包含 /learn/videoreview/<courseId>?id=...）",
    )
    parser.add_argument("--cookie", help="浏览器 Cookie 字符串（可选，建议优先使用 --cookie-file）")
    parser.add_argument(
        "--cookie-file",
        type=Path,
        help="存放 Cookie 的本地文本文件路径（默认自动查找当前目录 .ynu_cookie.txt 或 .ynu_cookie.txt.txt）",
    )
    parser.add_argument("--output-json", type=Path, help="原始导出 JSON 保存路径")
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path.cwd(),
        help="配合 --process 使用，指定课程目录输出根目录（默认当前工作目录）",
    )
    parser.add_argument("--workers", type=int, default=3, help="并发拉取数（1–6，默认 3）")
    parser.add_argument(
        "--process",
        action="store_true",
        help="提取完成后自动调用 process_course.py 解析、核查并生成标准课程复习目录",
    )
    args = parser.parse_args()

    raw_cookie = args.cookie or ""
    if not raw_cookie:
        cf = resolve_cookie_file(args.cookie_file)
        if cf:
            print(f"[INFO] 正在读取本地 Cookie 文件: {cf}")
            raw_cookie = cf.read_text(encoding="utf-8", errors="replace")
        else:
            print(
                "[ERROR] 未找到 Cookie！请按以下任一方式提供登录凭证：\n"
                "  1. 在当前目录新建 `.ynu_cookie.txt` 并粘贴从浏览器复制的 Cookie；\n"
                "  2. 通过 `--cookie-file <路径>` 指定 Cookie 文件；\n"
                "  3. 或直接使用免 Cookie 的浏览器控制台脚本 `ynu_browser_extractor.js`。",
                file=sys.stderr,
            )
            return 1

    cookie = normalize_cookie(raw_cookie)
    if not cookie or "=" not in cookie:
        print(
            "[ERROR] 读取到的 Cookie 格式无效（缺少键值对 `key=value`）。\n"
            "请参考 cookie-guide.md，从浏览器 F12 -> Network -> Request Headers 中复制完整的 Cookie 值。",
            file=sys.stderr,
        )
        return 1

    try:
        params = parse_course_url(args.url)
    except ValueError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 1

    info_url = f"{BASE_ORIGIN}/learn/v1/course/recording/video/info?" + urllib.parse.urlencode(params)
    print(f"[INFO] 正在获取课程目录与录播元数据...")
    try:
        status, body = http_get_text(info_url, cookie, args.url)
    except Exception as exc:
        print(f"[ERROR] 网络请求失败，请检查网络连接（校外可能需要连接校园 VPN）: {exc}", file=sys.stderr)
        return 2

    if status != 200:
        print(
            f"[ERROR] 获取课程信息失败 (HTTP {status})。常见原因：Cookie 已过期或无该课程访问权限。\n"
            f"响应片段: {body[:260]}",
            file=sys.stderr,
        )
        return 2

    try:
        info_json = json.loads(body)
    except json.JSONDecodeError:
        print(
            "[ERROR] 接口返回了非 JSON 内容（通常是登录已过期，页面被重定向到了统一身份认证登录页）。\n"
            "请回到浏览器刷新云大学堂页面，确认处于登录状态后重新复制最新的 Cookie。",
            file=sys.stderr,
        )
        return 3

    if info_json.get("status") != 200 or not info_json.get("data"):
        print(
            f"[ERROR] 课程接口返回异常，请确认链接中的 id / schoolYear / semester 参数完整：{body[:300]}",
            file=sys.stderr,
        )
        return 4

    course_data = info_json["data"]
    course_name = course_data.get("courseName") or f"course_{params['courseId']}"
    weeks = course_data.get("recordingVideoInfoShows") or []

    raw_lessons: List[Dict[str, Any]] = []
    for w in weeks:
        if not w.get("ifStart") or not isinstance(w.get("recordInfoDetailList"), list):
            continue
        for item in w["recordInfoDetailList"]:
            raw_lessons.append(
                {
                    "week": str(w.get("week") or ""),
                    "weekStartDate": w.get("startTime") or "",
                    "weekEndDate": w.get("endTime") or "",
                    "weekDate": item.get("weekDate") or "",
                    "weekDay": item.get("weekDay") or "",
                    "section": str(item.get("section") or ""),
                    "realSection": str(item.get("realSection") or item.get("section") or ""),
                    "replaySectionId": item.get("replaySectionId") or "",
                    "videoInfoList": item.get("videoInfoList") or [],
                }
            )

    if not raw_lessons:
        print(
            f"[WARN] 课程《{course_name}》当前没有已开课的录播节次（total=0），可能该课程未开启智慧教室录播。",
            file=sys.stderr,
        )

    print(f"[INFO] 课程：《{course_name}》，共 {len(raw_lessons)} 节已开课录播，开始拉取语音转文本...")

    results: List[Optional[Dict[str, Any]]] = [None] * len(raw_lessons)
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(args.workers, 6))) as pool:
        future_map = {
            pool.submit(fetch_one_lesson, i + 1, len(raw_lessons), lesson, cookie, args.url): i
            for i, lesson in enumerate(raw_lessons)
        }
        for fut in concurrent.futures.as_completed(future_map):
            i = future_map[fut]
            results[i] = fut.result()

    final_lessons = [r for r in results if r is not None]
    transcribed = sum(1 for r in final_lessons if r["vttLength"] > 20)

    payload = {
        "schemaVersion": "1.1",
        "extractedAt": datetime.now().isoformat(),
        "sourceUrl": args.url,
        "course": {
            "courseId": course_data.get("courseId") or params["courseId"],
            "id": params["id"],
            "courseName": course_name,
            "schoolYear": course_data.get("schoolYear") or params["schoolYear"],
            "semester": course_data.get("semester") or params["semester"],
            "teacherList": course_data.get("teacherList") or [],
            "collegeList": course_data.get("collegeList") or [],
            "coursePositionList": course_data.get("coursePositionList") or [],
            "courseTimeList": course_data.get("courseTimeList") or [],
            "courseTime": course_data.get("courseTime") or "",
        },
        "summary": {
            "totalLessons": len(final_lessons),
            "transcribedLessons": transcribed,
            "emptyLessons": len(final_lessons) - transcribed,
        },
        "lessons": final_lessons,
        "rawCourseInfo": info_json,
    }

    out_path = args.output_json or (args.output_root / f"{sanitize_filename(course_name)}_raw_export.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] 已导出原始数据: {out_path}（成功获取语音文本 {transcribed}/{len(final_lessons)} 节）")

    if args.process:
        proc_script = Path(__file__).parent / "process_course.py"
        cmd = [
            sys.executable,
            str(proc_script),
            "--input",
            str(out_path),
            "--output-root",
            str(args.output_root),
        ]
        print(f"[INFO] 正在调用解析归档脚本...")
        rc = subprocess.call(cmd)
        # 若原始 JSON 放在输出根目录且已在 00_raw_data/ 备份成功，清理根目录冗余副本
        if rc == 0 and args.output_json is None:
            backup = args.output_root / sanitize_filename(course_name) / "00_raw_data" / out_path.name
            if backup.exists() and out_path.exists() and backup.resolve() != out_path.resolve():
                out_path.unlink()
        return rc

    return 0


if __name__ == "__main__":
    sys.exit(main())
