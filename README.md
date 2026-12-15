# 🎓 云大学堂录播语音提取与期末复习整理 Skill（`ynu-course-review-skill`）

> 专为**云南大学智慧教育平台「云大学堂」（`course.ynu.edu.cn`）**打造的开源期末复习效率工具 & Agent Skill。  
> **全校任意专业（文 / 理 / 工 / 医 / 法 / 经管 / 艺术）通用，零第三方 Python 依赖，非计算机专业同学也能 3 分钟上手！**

一键提取一门课**整学期全部录播节次**的老师讲课语音转文本，自动规整为带精确 `[HH:MM:SS]` 时间戳的逐字稿、自动初筛老师“划重点”原话，并可交给 **AI Agent（Antigravity / Claude Code / Cursor / Codex）** 或 **任意大模型（DeepSeek / Kimi / 豆包 / ChatGPT / Claude / Gemini）**，整理成全套期末冲刺复习资料。

---

## ✨ 你能得到什么？

整理完成后，每门课都会自动归档为一个清晰规范的本地复习文件夹：

```text
<你的课程名>/
├── 00_课程信息与提取核查报告.md         # 课程元数据 + 全学期每节课字数与状态表（防漏课核查）
├── 01_原始逐字稿/                       # 每一节课带 [HH:MM:SS] 时间戳的完整课堂逐字稿
├── 02_每节课笔记/                       # 逐节精炼笔记（主线、术语纠偏、S/A/B考点分级、课堂例题）
├── 03_期末总复习手册.md                 # 考情速报 + 全课知识骨架 + S级大题模板 + 易混概念对比表
├── 04_老师划重点原话摘录.md             # 老师提过的“必考/常考/题型/避坑”原话，附精确时间戳方便回看视频
├── 05_高频考点自测题与背诵卡片.md       # 闭卷/开卷定制避坑客观题 + 主观大题速记卡片
└── 00_raw_data/
    ├── exam_signals_report.md           # 自动初筛的老师考试信号索引
    └── 网页AI分批上传包/                # 自动按 ~3.8 万字打包好的文件，直接拖进 DeepSeek/Kimi 即可！
```

---

## 🚨 使用前必看：如何正确进入「课程直录播」的具体课程页

**所有方案都必须先完成这一步！** 很多同学停留在“课程列表外层”就执行脚本，会提示找不到课程：

1. 用电脑浏览器（推荐 **Chrome / Edge**）登录云大学堂：[https://course.ynu.edu.cn](https://course.ynu.edu.cn)
2. 点击顶部导航栏的 **「课堂直录播」**（在线课堂 / 录播回看入口）：

   ![云大学堂首页点击顶部课堂直录播](./docs/images/01-ynu-home.jpg)

3. **关键一步**：点击进入你要复习的**某一门具体课程的视频播放页**（点任意一节课进去即可，脚本会自动拉取整门课第 1 周到最新一周的全部录播，无需逐节点击！）。

### ✅ 核对浏览器地址栏（非常重要！）

| 检查项 | ❌ 错误页面（列表外层，不能运行） | ✅ 正确页面（具体课程播放页，可以运行） |
| :--- | :--- | :--- |
| **地址栏网址** | `https://course.ynu.edu.cn/learn/videoreview?...`（无具体课程 ID） | `https://course.ynu.edu.cn/learn/videoreview/一串ID?id=数字&schoolYear=...&semester=...` |
| **页面画面** | 展示很多门课的卡片列表 | 上方/中间是**课程视频播放器**，左侧有「目录」，右侧有「本节概要 / 笔记 / 智能问答 / **语音文本**」标签 |

<details>
<summary>📸 点击展开：❌ 错误页面 vs ✅ 正确页面 画面对照</summary>

**❌ 错误页面（停留在「课堂直录播」课程列表外层，此时不要运行脚本）：**

![错误页面：课堂直录播课程列表外层](./docs/images/02-videoreview-list.jpg)

**✅ 正确页面（点进具体课程播放页，地址栏含 `/videoreview/<课程ID>?id=...`，此时可以运行脚本）：**

![正确页面：具体课程直录播播放页](./docs/images/03-course-player.jpg)

</details>

---

## 🧭 三种使用路线（按你的背景任选一种）

| 路线 | 适合人群 | 是否需要 Cookie | 是否需要 Python | 效果 |
| :--- | :--- | :---: | :---: | :--- |
| **🟢 路线 A：浏览器免装环境直出** | **非计算机专业 / 零基础同学（最推荐）** | ❌ 不需要 | ❌ 不需要 | 10 秒下载全课文字稿，直接配提示词发给 DeepSeek / Kimi / 豆包 / ChatGPT |
| **🔵 路线 B：AI Agent Skill 全自动** | 使用 **Antigravity / Claude Code / Cursor / Codex** 的同学 | 可选（也可复用路线 A 的 JSON） | ✅ Python 3.8+（零三方包） | 一句话全自动拉取、逐节精读纠偏并生成全套 6 项复习文档 |
| **🟡 路线 C：本地脚本分包 + 网页 AI** | 课程很长（30～60 节）想用网页版大模型稳定分批整理 | 可选 | ✅ Python 3.8+（零三方包） | 自动切分 `网页AI分批上传包/` + 自动初筛考试原话，绝不漏课 |

---

### 🟢 路线 A：零基础免 Cookie、免 Python（3 分钟拿到全课逐字稿）

1. 按上方说明，进入**具体课程的直录播播放页**；
2. 网页空白处 **鼠标右键 →「检查」**（或按 `F12` / `Fn + F12`），点顶部 **「Console（控制台）」**；
3. 打开本仓库中的 [`ynu_browser_extractor.js`](./skills/ynu-course-review/scripts/ynu_browser_extractor.js)，全选复制；
4. 把代码开头这一行的 `"json"` 改成 `"markdown"`：
   ```js
   const EXPORT_MODE = "markdown";
   ```
5. 粘贴到浏览器控制台并回车（⚠️ 若浏览器提示英文防粘贴警告，先手动输入 `allow pasting` 回车，再重新粘贴回车）；
6. 等待 5～15 秒，浏览器自动下载 **`<课程名>_全课逐字稿.md`** 到「下载」文件夹；
7. 打开 [`通用大模型期末复习资料整理提示词工具包`](./skills/ynu-course-review/references/llm-study-prompt.md)，复制里面的提示词，连同逐字稿发给 **DeepSeek / Kimi / 豆包 / ChatGPT / Claude / Gemini** 即可！

> 📖 图文级保姆步骤与排错见：[`references/cookie-guide.md`](./skills/ynu-course-review/references/cookie-guide.md)

---

### 🔵 路线 B：安装为 AI Agent Skill（Antigravity / Claude Code / Cursor / Codex）

#### 1. 安装 Skill

**方式 1（CLI 一键安装，推荐）**：
```bash
npx skills add ChongXu-dev/ynu-course-review-skill
```

**方式 2（手动下载安装）**：
将本仓库的 `skills/ynu-course-review/` 整个文件夹复制到你的工具对应的 Skills 目录：
- **Antigravity（项目级）**：`<你的复习文件夹>/.agents/skills/ynu-course-review/`
- **Antigravity（全局）**：`~/.gemini/config/skills/ynu-course-review/`
- **Claude Code / Cursor / Codex**：`~/.agents/skills/ynu-course-review/` 或 `.claude/skills/ynu-course-review/`

#### 2. 准备课程数据（二选一）
- **免 Cookie**：用路线 A（保持默认的 `EXPORT_MODE = "json"`）导出 `<课程名>_raw_export.json` 放进复习文件夹；
- **或者用 Cookie（连续整理多门课更爽）**：按 [`references/cookie-guide.md`](./skills/ynu-course-review/references/cookie-guide.md) 的 6 步指南复制浏览器 Cookie，保存在复习文件夹的 `.ynu_cookie.txt` 中（不要把 Cookie 直接贴在公开群聊，脚本自动兼容 `.ynu_cookie.txt.txt` 和误复制的 `Cookie:` 前缀）。

#### 3. 向 AI Agent 发送一句话即可全自动完成
> 「请使用 `ynu-course-review` 帮我整理这门课的期末复习资料：`<粘贴具体课程直录播完整URL>`（或我已经把 `<课程名>_raw_export.json` 放在文件夹里了）。期末考核方式是闭卷笔试。」

---

### 🟡 路线 C：本地 Python 命令行一键拉取与自动分包（零第三方依赖）

只需电脑装有 **Python 3.8+**，无需 `pip install` 任何包：

```bash
# 方式 1：使用本地 .ynu_cookie.txt 直接拉取整门课并自动解析归档 + 生成网页AI分批上传包
python skills/ynu-course-review/scripts/ynu_fetch.py \
  --url "https://course.ynu.edu.cn/learn/videoreview/<课程ID>?id=...&schoolYear=...&semester=..." \
  --cookie-file ".ynu_cookie.txt" \
  --process

# 方式 2：若已用浏览器脚本导出了 JSON，直接离线解析归档
python skills/ynu-course-review/scripts/process_course.py \
  --input "<课程名>_raw_export.json"

# 核查课程目录完整性
python skills/ynu-course-review/scripts/process_course.py --verify "<课程名>"
```

运行完成后，大课（例如 40～60 节、总计 30 万字）会自动切分成若干个约 3.8 万字的文件存放在 `<课程名>/00_raw_data/网页AI分批上传包/`，配合 [`references/llm-study-prompt.md`](./skills/ynu-course-review/references/llm-study-prompt.md) 的**【提示词 1 + 提示词 2】**喂给任意网页大模型，彻底解决“长课程一次性丢给 AI 被截断漏课”的痛点！

---

## 📖 核心教程与提示词直达

| 文档 | 内容说明 |
| :--- | :--- |
| 👉 [`references/cookie-guide.md`](./skills/ynu-course-review/references/cookie-guide.md) | **零基础保姆指南**：怎么进「课程直录播」具体课程页、免 Cookie 导出、Chrome/Edge/Safari 6 步获取 Cookie、Windows 隐藏后缀避坑与 1 分钟排错表 |
| 👉 [`references/llm-study-prompt.md`](./skills/ynu-course-review/references/llm-study-prompt.md) | **通用大模型提示词工具包**：4 套即拷即用 Prompt（大课分批精读 / 全课终极汇总 / 小课单次速成 / 考前模拟抽背），适配全校所有专业与任意大模型 |
| 👉 [`references/api-and-architecture.md`](./skills/ynu-course-review/references/api-and-architecture.md) | **技术规范**：云大学堂录播 API 说明、标准输出目录树、AI Agent 大课分批并发质控 SOP |
| 👉 [`skills/ynu-course-review/SKILL.md`](./skills/ynu-course-review/SKILL.md) | **Agent Skill 主说明文件**（符合 Agent Skills 开放标准） |

---

## 🗂️ 仓库结构

```text
ynu-course-review-skill/
├── README.md                                              # 本说明文档
├── LICENSE                                                # MIT 开源协议
├── .gitignore                                             # 默认屏蔽 Cookie、原始导出 JSON 与个人课程资料
└── skills/
    └── ynu-course-review/
        ├── SKILL.md                                       # Agent Skill 核心工作流定义
        ├── scripts/
        │   ├── ynu_fetch.py                               # 零依赖 Python 命令行批量提取器
        │   ├── ynu_browser_extractor.js                   # 免 Cookie 浏览器控制台脚本（支持 JSON / Markdown）
        │   └── process_course.py                          # 解析、归档、全学科考试信号初筛、分包与核查脚本
        └── references/
            ├── cookie-guide.md                            # 非计算机专业进课与 Cookie 获取图文级文字教程
            ├── llm-study-prompt.md                        # 通用大模型期末复习整理提示词工具包（4 套）
            └── api-and-architecture.md                    # 底层接口规范与 AI Agent 并行处理指南
```

---

## 🔒 隐私安全与合规免责声明（请务必阅读）

1. **严禁泄露 Cookie**：Cookie 相当于你的临时登录凭证，**切勿**发送给他人、截图发群或上传到公开 GitHub 仓库。本仓库 `.gitignore` 已默认忽略 `.ynu_cookie.txt` 及课程数据；使用完毕后可在云大学堂点击「退出登录」使旧 Cookie 立即失效。
2. **仅限个人复习学习**：本项目仅通过你在浏览器中已授权登录的合法会话，辅助整理**你本人选修课程**的课堂文字笔记，严禁用于越权访问他人课程或自动化高频压测平台（脚本已内置并发上限与礼貌延迟）。
3. **尊重教师知识产权**：任课教师的课堂讲授内容与录播逐字稿受学校及教师知识产权保护，**请仅限个人离线复习使用，切勿将提取出的课程原始逐字稿或录播内容上传至公开网络、网盘或用于任何商业用途**。

---

## 📄 License

本项目采用 [MIT License](./LICENSE) 开源，欢迎云南大学各学院同学 Star、Fork 或提交 PR 共同完善！祝大家期末全部高分飘过 💯
