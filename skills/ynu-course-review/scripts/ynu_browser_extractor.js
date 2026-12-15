/**
 * 云南大学智慧教育平台（云大学堂）课程录播语音转文本 - 免 Cookie 浏览器一键提取脚本
 *
 * 【运行前务必确认你在正确的页面！】
 *   1. 登录云大学堂 (https://course.ynu.edu.cn)；
 *   2. 进入「课程直录播」（在线课堂），**点进具体某一门课程的录播播放页面**（不能停留在课程列表外层！）；
 *   3. 确认浏览器地址栏形如：
 *      https://course.ynu.edu.cn/learn/videoreview/<课程ID>?id=...&schoolYear=...&semester=...
 *   4. 按 F12（或页面空白处右键 ->「检查」）打开开发者工具 -> 点顶部「Console（控制台）」；
 *      * 首次粘贴若浏览器提示安全警告，先手动输入 allow pasting 回车，再粘贴代码回车；
 *   5. 等待 5~15 秒，浏览器会自动下载该课程全部节次的导出文件。
 *
 * 【导出模式切换（给零基础 / 非计算机专业同学的贴心开关）】
 *   - "json"     （默认）：下载 `<课程名>_raw_export.json`，交给 `process_course.py` 或 AI Agent 生成全套规范文件夹；
 *   - "markdown" （免装 Python！）：直接在浏览器整理成带时间戳的 `<课程名>_全课逐字稿.md`，可直接发给 DeepSeek / Kimi / 豆包 / ChatGPT / Gemini！
 */
(async function extractYnuCourseTranscripts() {
  const EXPORT_MODE = "json"; // 可改为 "markdown" 实现零 Python 直接导出可读逐字稿
  const CONCURRENCY = 3;
  const DELAY_MS = 120;

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  const pathParts = location.pathname.split("/").filter(Boolean);
  const vrIndex = pathParts.indexOf("videoreview");
  const courseId = vrIndex >= 0 && vrIndex + 1 < pathParts.length ? pathParts[vrIndex + 1] : "";
  const qs = new URLSearchParams(location.search);
  const id = qs.get("id") || "";
  const schoolYear = qs.get("schoolYear") || "";
  const semester = qs.get("semester") || "";

  if (vrIndex < 0) {
    const msg =
      "[YNU提取器] 当前不在「课程直录播」页面！请先进入云大学堂 ->「课程直录播」-> 点进具体某一门课程的播放页再运行本脚本。";
    console.error(msg);
    alert(msg);
    return;
  }

  if (!courseId || !id) {
    const msg =
      "[YNU提取器] 你现在停留在「课程直录播」的课程列表外层，还没有点进具体课程！\n请先点击你要复习的那一门课进入视频播放页（地址栏应包含 /learn/videoreview/课程ID?id=...），再运行本脚本。";
    console.error(msg);
    alert(msg);
    return;
  }

  const infoUrl =
    `/learn/v1/course/recording/video/info?courseId=${encodeURIComponent(courseId)}` +
    `&id=${encodeURIComponent(id)}` +
    `&schoolYear=${encodeURIComponent(schoolYear)}` +
    `&semester=${encodeURIComponent(semester)}`;

  console.log("[YNU提取器] 正在获取课程目录与录播元数据...", infoUrl);
  const infoRes = await fetch(infoUrl, { credentials: "include" });
  if (!infoRes.ok) {
    throw new Error(`获取课程信息失败: HTTP ${infoRes.status}（请确认已登录并有该课程权限）`);
  }
  const infoJson = await infoRes.json();
  if (infoJson.status !== 200 || !infoJson.data) {
    throw new Error(`课程接口返回异常: ${JSON.stringify(infoJson).slice(0, 300)}`);
  }

  const courseData = infoJson.data;
  const courseName = courseData.courseName || `course_${courseId}`;
  const weeks = Array.isArray(courseData.recordingVideoInfoShows)
    ? courseData.recordingVideoInfoShows
    : [];

  const rawLessons = [];
  for (const w of weeks) {
    if (!w.ifStart || !Array.isArray(w.recordInfoDetailList)) continue;
    for (const item of w.recordInfoDetailList) {
      rawLessons.push({
        week: String(w.week ?? ""),
        weekStartDate: w.startTime || "",
        weekEndDate: w.endTime || "",
        weekDate: item.weekDate || "",
        weekDay: item.weekDay || "",
        section: String(item.section ?? ""),
        realSection: String(item.realSection ?? item.section ?? ""),
        replaySectionId: item.replaySectionId || "",
        ifHolidays: Boolean(item.ifHolidays),
        videoInfoList: Array.isArray(item.videoInfoList) ? item.videoInfoList : [],
      });
    }
  }

  console.log(
    `[YNU提取器] 课程：《${courseName}》，共发现 ${rawLessons.length} 节已开课录播，开始批量提取语音文本...`
  );

  function sortVideosByPriority(videoInfoList) {
    const score = (v) => {
      const name = String(v.videoName || "");
      if (name.includes("教师画面")) return 0;
      if (name.includes("导切")) return 1;
      if (name.includes("屏幕画面")) return 2;
      if (name.includes("学生画面")) return 3;
      return 4;
    };
    return [...videoInfoList].sort((a, b) => score(a) - score(b));
  }

  async function fetchOneLesson(lesson, idx) {
    const candidates = sortVideosByPriority(lesson.videoInfoList);
    let selectedVideo = candidates[0] || null;
    let vttText = "";
    let vttStatus = 0;
    let keywordData = null;
    let error = null;

    for (const cand of candidates) {
      if (!cand.videoId) continue;
      const vttUrl =
        `/rman/v1/search/webvtt?contentId=${encodeURIComponent(cand.videoId)}` +
        `&voice=true&isSysAuth=true&lang=source`;
      try {
        const res = await fetch(vttUrl, { credentials: "include" });
        vttStatus = res.status;
        if (res.ok) {
          const txt = await res.text();
          if (txt && txt.trim().length > 20 && txt.slice(0, 64).includes("WEBVTT")) {
            selectedVideo = cand;
            vttText = txt;
            break;
          }
        }
      } catch (e) {
        error = String(e);
      }
      await sleep(DELAY_MS);
    }

    if (selectedVideo && selectedVideo.videoId) {
      try {
        const kwRes = await fetch(
          `/learn/v1/homepage/course/keywordAndAbstract?videoId=${encodeURIComponent(selectedVideo.videoId)}`,
          { credentials: "include" }
        );
        if (kwRes.ok) {
          const kwJson = await kwRes.json();
          keywordData = kwJson?.data || null;
        }
      } catch (_) {
        // 关键词接口非关键字段，忽略错误
      }
    }

    const statusTag = vttText ? `OK (${vttText.length} chars)` : `EMPTY (HTTP ${vttStatus})`;
    console.log(
      `[YNU提取器] [${idx + 1}/${rawLessons.length}] 第${lesson.week}周 ${lesson.weekDay} 第${lesson.realSection}节 (${lesson.weekDate}) -> ${statusTag}`
    );

    return {
      index: idx + 1,
      week: lesson.week,
      weekStartDate: lesson.weekStartDate,
      weekEndDate: lesson.weekEndDate,
      weekDate: lesson.weekDate,
      weekDay: lesson.weekDay,
      section: lesson.section,
      realSection: lesson.realSection,
      replaySectionId: lesson.replaySectionId,
      startTime: selectedVideo?.startTime || "",
      endTime: selectedVideo?.endTime || "",
      selectedVideoId: selectedVideo?.videoId || "",
      selectedVideoName: selectedVideo?.videoName || "",
      allVideos: lesson.videoInfoList.map((v) => ({
        videoId: v.videoId,
        videoName: v.videoName,
        startTime: v.startTime,
        endTime: v.endTime,
      })),
      vttStatus,
      vttLength: vttText.length,
      vtt: vttText,
      keywordAndAbstract: keywordData,
      error,
    };
  }

  function parseVttToParagraphs(vttText) {
    if (!vttText || !vttText.trim()) return [];
    const tsRe = /^\s*(\d{1,2}:\d{2}:\d{2}(?:\.\d{1,3})?|\d{2}:\d{2}(?:\.\d{1,3})?)\s*-->\s*(\d{1,2}:\d{2}:\d{2}(?:\.\d{1,3})?|\d{2}:\d{2}(?:\.\d{1,3})?)/;
    const toSec = (ts) => {
      const p = ts.replace(",", ".").split(":").map(Number);
      return p.length === 3 ? p[0] * 3600 + p[1] * 60 + p[2] : p[0] * 60 + p[1];
    };
    const toHms = (s) => {
      const t = Math.max(0, Math.round(s));
      const pad = (n) => String(n).padStart(2, "0");
      return `${pad(Math.floor(t / 3600))}:${pad(Math.floor((t % 3600) / 60))}:${pad(t % 60)}`;
    };

    const lines = vttText.replace(/\r\n/g, "\n").split("\n");
    const cues = [];
    for (let i = 0; i < lines.length; i++) {
      const m = tsRe.exec(lines[i].trim());
      if (!m) continue;
      const startSec = toSec(m[1]);
      const endSec = toSec(m[2]);
      const buf = [];
      while (i + 1 < lines.length && lines[i + 1].trim() !== "" && !tsRe.test(lines[i + 1].trim())) {
        buf.push(lines[++i].trim());
      }
      const txt = buf.join(" ").replace(/<[^>]+>/g, "").replace(/\s+/g, " ").trim();
      if (txt) cues.push({ startSec, endSec, startTs: toHms(startSec), text: txt });
    }

    const paras = [];
    let buf = [];
    let pStart = 0;
    let pTs = "00:00:00";
    let prevEnd = 0;
    for (const c of cues) {
      if (buf.length === 0) {
        pStart = c.startSec;
        pTs = c.startTs;
        prevEnd = c.endSec;
      } else if (c.startSec - pStart >= 60 || c.startSec - prevEnd >= 12) {
        paras.push({ ts: pTs, text: buf.join("") });
        buf = [];
        pStart = c.startSec;
        pTs = c.startTs;
      }
      if (buf.length > 0 && /[A-Za-z0-9]$/.test(buf[buf.length - 1]) && /^[A-Za-z0-9]/.test(c.text)) {
        buf.push(" " + c.text);
      } else {
        buf.push(c.text);
      }
      prevEnd = Math.max(prevEnd, c.endSec);
    }
    if (buf.length > 0) paras.push({ ts: pTs, text: buf.join("") });
    return paras;
  }

  function triggerDownload(content, filename, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => {
      URL.revokeObjectURL(a.href);
      a.remove();
    }, 5000);
  }

  const results = new Array(rawLessons.length);
  let cursor = 0;

  async function worker() {
    while (cursor < rawLessons.length) {
      const i = cursor++;
      results[i] = await fetchOneLesson(rawLessons[i], i);
      await sleep(DELAY_MS);
    }
  }

  await Promise.all(Array.from({ length: CONCURRENCY }, () => worker()));

  const nonEmptyCount = results.filter((r) => r.vttLength > 20).length;
  const safeName = courseName.replace(/[\\/:*?"<>|]/g, "_").trim() || "ynu_course";

  if (EXPORT_MODE === "markdown") {
    const teachers = (courseData.teacherList || [])
      .map((t) => t?.userName || t?.teacherName || t?.name || "")
      .filter(Boolean)
      .join("、");
    const md = [
      `# 《${courseName}》全课程语音转文本逐字稿`,
      "",
      `- **授课教师**：${teachers || "未知"}`,
      `- **学年学期**：${courseData.schoolYear || schoolYear} ${courseData.semester || semester}`,
      `- **统计**：共 ${results.length} 节录播，成功提取 ${nonEmptyCount} 节，空/未转写 ${results.length - nonEmptyCount} 节`,
      "",
      "---",
      "",
    ];
    for (const r of results) {
      md.push(`## 第${String(r.index).padStart(2, "0")}节：第${r.week}周 ${r.weekDay} 第${r.realSection}节（${r.weekDate}）`);
      md.push("");
      const paras = parseVttToParagraphs(r.vtt);
      if (paras.length === 0) {
        md.push("> 本节未获取到语音转文本（可能无教师画面流或仍在转写中）。");
        md.push("");
      } else {
        for (const p of paras) {
          md.push(`**[${p.ts}]** ${p.text}`);
          md.push("");
        }
      }
    }
    const mdName = `${safeName}_全课逐字稿.md`;
    triggerDownload(md.join("\n"), mdName, "text/markdown;charset=utf-8");
    console.log(
      `[YNU提取器] 全部完成！共 ${results.length} 节（有效 ${nonEmptyCount} 节）。已下载可读逐字稿：${mdName}`
    );
  } else {
    const payload = {
      schemaVersion: "1.1",
      extractedAt: new Date().toISOString(),
      sourceUrl: location.href,
      course: {
        courseId: courseData.courseId || courseId,
        id,
        courseName,
        schoolYear: courseData.schoolYear || schoolYear,
        semester: courseData.semester || semester,
        teacherList: courseData.teacherList || [],
        collegeList: courseData.collegeList || [],
        coursePositionList: courseData.coursePositionList || [],
        courseTimeList: courseData.courseTimeList || [],
        courseTime: courseData.courseTime || "",
      },
      summary: {
        totalLessons: results.length,
        transcribedLessons: nonEmptyCount,
        emptyLessons: results.length - nonEmptyCount,
      },
      lessons: results,
      rawCourseInfo: infoJson,
    };
    const jsonName = `${safeName}_raw_export.json`;
    triggerDownload(JSON.stringify(payload, null, 2), jsonName, "application/json;charset=utf-8");
    console.log(
      `[YNU提取器] 全部完成！共 ${results.length} 节（有效 ${nonEmptyCount} 节）。已触发下载：${jsonName}`
    );
  }

  return {
    courseName,
    totalLessons: results.length,
    transcribedLessons: nonEmptyCount,
    emptyLessons: results.length - nonEmptyCount,
  };
})();
