# Skyclick

**开源版 Linux Skydive —— 说一句中文或英文，它看屏、规划，在屏幕上画出可穿透的高亮光圈与 HUD，再通过 Orca 的无障碍树真的点下去；所有 harness 都能通过 MCP 接上。**

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Platform: Linux X11](https://img.shields.io/badge/platform-Linux%20X11-2ea44f?logo=linux&logoColor=white)](#已知限制)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![STT: local Whisper](https://img.shields.io/badge/STT-local%20Whisper%20(offline)-orange.svg)](#中文语音与本地-whisper)
[![LLM: OpenAI-compatible](https://img.shields.io/badge/LLM-any%20OpenAI--compatible%20endpoint-6f42c1.svg)](#配置)
[![MCP: stdio](https://img.shields.io/badge/MCP-stdio%20(Claude%20Code%20%2F%20Codex%20%2F%20pi%20%2F%20Cursor)-blueviolet.svg)](docs/mcp-harnesses.md)
[![GitHub stars](https://img.shields.io/github/stars/metahubaifeel/skyclick?style=social)](https://github.com/metahubaifeel/skyclick)

[English README](README.md)

![Skyclick v0.2.0 演示：中文指令驱动计算器算出 408，画面中可见高亮光圈与 HUD](docs/demo.gif)

> 一句中文 —— `用计算器算 12 乘 34` —— 本地录音（或直接输入）、本地 Whisper 离线转写、Freefall brain 规划，再以 `orca computer click --element-index N` 无障碍动作执行；执行前屏幕上的可穿透 overlay 会画出橙/白高亮光圈，左下角 HUD 实时播报：听到了 → 正在想… → 点击 × 按钮 → 完成。计算器最后显示 **408**。

**目录：** [为什么做](#为什么做-skyclick) · [30 秒开始](#30-秒快速开始) · [一次真实运行](#一次真实运行) · [屏幕 overlay](#屏幕-overlay光标伴侣--hud) · [为什么不抢鼠标](#为什么不会抢鼠标) · [各种 harness 通过 MCP 接入](#各种-harness-都能用mcp) · [工作原理](#工作原理) · [中文语音](#中文语音与本地-whisper) · [配置](#配置) · [对比表](#和-freefall--opensky-的区别) · [上游更新](#上游-freefall-在-v010-之后的更新) · [已知限制](#已知限制) · [许可证](#许可证与致谢)

---

## 为什么做 Skyclick？

OpenAI 的 Skydive 展示了语音操控电脑可以多自然。开源的 [Freefall](https://github.com/walidboulanouar/freefall) 和 [Opensky](https://github.com/saadkamal/opensky) 把这个想法打开了，但 Linux 一直很尴尬：Freefall 的 Python brain 只实现了 macOS / Windows 的抓屏与输入后端，Linux AppImage 客户端只是预览版（只能 dry-run / background，`--mode drive` 依然需要 app 授权流程）。

Skyclick 是一个小而完整、MIT 协议的桥，把 Ubuntu/Debian X11 上的整条链路真正跑通：

- **看得见 —— 可穿透 overlay**：每次无障碍点击之前，目标元素上会淡入 64px 橙/白高亮圆环 + 中心点 + 准星（约 750ms），左下角 HUD 胶囊播报 `🎤 听到了：用计算器算 12 乘 34` → `正在想…` → `点击 × 按钮` → `完成 ✓`。overlay 不抢焦点、不接输入、不吃点击（RGBA 透明窗口、`accept_focus(False)`、keep-above、skip-taskbar、空 X11 input shape / `set_pass_through`），跑在独立子进程里且 **fail-open**：overlay 挂了动作照常执行。
- **不抢鼠标**：所有动作依然通过 Orca 无障碍控制 `orca computer click --element-index N`（AT-SPI 动作），不回移指针、不用裸 XTest 或坐标盲点；overlay 本身也是 click-through。整次演示 809 次 `xdotool getmouselocation` 采样（执行前/中/后）全部是 `(1500, 900)` —— 见 [proof/mouse-untouched.log](proof/mouse-untouched.log)。
- **一套 MCP，所有 harness 都能用上**：`skyclick mcp` 是仅用标准库实现的 stdio MCP server，暴露 `skyclick_say`、`skyclick_observe`、`skyclick_status`、`skyclick_stop` 4 个工具。Claude Code / Codex / pi / Cursor / 通用 JSON 的可复制配置都在 [docs/mcp-harnesses.md](docs/mcp-harnesses.md)。v0.2.0 这次 408 实测就是通过 MCP `tools/call skyclick_say` 驱动的（见 [proof/mcp-calculator-run.log](proof/mcp-calculator-run.log)）。
- **本地语音，支持中文**：终端里按键说话，用本机 `whisper` CLI 离线转写，不依赖云端 STT。
- **Freefall 规划，Orca 执行**：上游 Freefall planner 收到截图 + 无障碍元素表（`#N` 索引），输出 `press #N` / `type #N "..."`；每个动作都通过 `orca computer ... --element-index N` 执行，不是盲点坐标。
- **任意 OpenAI 兼容模型**：同一个 Freefall brain 可以接 OpenAI、OpenRouter、中转或本地端点。
- **不需要 sudo、不改系统文件**：`./install.sh` 全部装在 `~/.local/share/skyclick`，把 `skyclick` 软链到 `~/.local/bin`。

<p align="center">
  <img src="docs/screenshot-overlay.png" alt="Skyclick overlay 点击瞬间：橙色光圈准确落在计算器 = 按钮上，左下角 HUD 显示 点击 = 按钮" width="820">
  <br><em>点击瞬间：光圈中心正对 <code>=</code> 按钮，HUD 显示 <code>点击 = 按钮</code>（docs/screenshot-overlay.png）。</em>
</p>

<p align="center">
  <img src="docs/screenshot-calculator-408.png" alt="Skyclick 跑完后显示 12×34 = 408 的 gnome-calculator" width="460">
</p>

## 30 秒快速开始

前置条件：Ubuntu/Debian + X11、Python 3.11+、`python3-gi` 与 AT-SPI（`gir1.2-atspi-2.0`）、装有 `orca` CLI 的 Orca 桌面、`git`、`curl`、GTK3（GNOME 已自带，用于 overlay），以及（语音需要）`whisper` CLI 和 `~/.cache/whisper/` 下的本地模型。

```bash
git clone https://github.com/metahubaifeel/skyclick.git
cd skyclick
./install.sh                    # uv + venv + Freefall + AppImage 校验 + 默认配置 + 软链

# 编辑 ~/.config/skyclick/config.toml 里的 [provider] base_url / model
export SKYCLICK_API_KEY="your-api-key-here"   # 不会写进仓库或配置文件
skyclick doctor
```

然后在桌面上打开 `gnome-calculator`：

```bash
skyclick say "用计算器算 12 乘 34"     # 文本入口，中英文都行；默认带 overlay
skyclick say "..." --no-overlay        # 关闭光圈 + HUD
skyclick listen                         # 按键说话：空格/回车开始，再按停
skyclick mcp                            # stdio MCP server，给任意 harness 接
```

接入 harness（Claude Code / Codex / pi / Cursor）直接复制 [docs/mcp-harnesses.md](docs/mcp-harnesses.md) 里的片段：

```bash
claude mcp add skyclick -- ~/.local/bin/skyclick mcp     # Claude Code
pi mcp add skyclick -- ~/.local/bin/skyclick mcp          # pi
# Codex：~/.codex/config.toml [mcp_servers.skyclick] command = "skyclick", args = ["mcp"]
# Cursor：.cursor/mcp.json {"mcpServers":{"skyclick":{"command":"skyclick","args":["mcp"]}}}
```

不跑 `install.sh` 也可以直接开发：系统 Python 3.12 带 `python3-gi` / `websockets` / `Pillow`，仓库里放一份 `freefall/` checkout，`./skyclick` 会自动探测 `freefall/.venv`。

### 一次真实运行

```text
$ skyclick say "用计算器算 12 乘 34"
skyclick v0.2.0 — Open-source Skydive for Linux
[skyclick] instruction: 用计算器算 12 乘 34
[skyclick] target app: gnome-calculator
[skyclick] overlay: on
[translate] zh -> en: In Calculator, click C to clear, then click 1, 2, ×, 3, 4, and = in order, and finish after seeing the result.
[skyclick] reusing brain on ws://127.0.0.1:8785/v1/session
[overlay] overlay started (pid 778574)
[  31.16] session s_2cc7d7dc... brain=freefall/0.2 provider=openai-compatible:gpt-6.2-sol decider=local
[  31.16] frame #1 360x491 elements=42 (table t1)
[  31.36] task 3 [active]: In Calculator, click C to clear, then click 1, 2, ×, 3, 4, and = in order, and finish after seeing the result.
[  31.36] label: Thinking
[  33.96] CMD c_000000000001 line='press #31' element={'table': 't1', 'n': 31}
[  50.60] OK  'press #31' -> orca computer {'verb': 'click', 'element_index': 31}
...
[ 154.88] OK  'press #35' -> orca computer {'verb': 'click', 'element_index': 35}
[ 157.27] task 3 [done]: In Calculator, click C to clear, then click 1, 2, ×, 3, 4, and = in order, and finish after seeing the result.
[ 157.28] finished: done
[skyclick] session finished (exit 0)
```

v0.2.0 这次验收是通过 **MCP** 发起的（`skyclick_say`, `wait=true`）：state `done`、exit 0、耗时 161.6s，7 次元素点击（`#31 C, #20 1, #21 2, #25 ×, #24 3, #12 4, #35 =`），计算器显示 **408**。原始证据：[proof/skyclick-say-zh-v0.2.0.log](proof/skyclick-say-zh-v0.2.0.log)、[proof/mcp-calculator-run.log](proof/mcp-calculator-run.log)、[proof/calculator-408-tree-v0.2.0.txt](proof/calculator-408-tree-v0.2.0.txt)。

*每次点击约 16s 是本机环境问题（AT-SPI 总线上有一个应用不响应），详见[已知限制](#已知限制)。*

## 屏幕 overlay（光标伴侣 + HUD）

`skyclick say` / `listen` / `demo` 默认启动独立 overlay 进程（`--no-overlay` 可关）：

```bash
python3 -m skyclick.overlay        # GTK3/X11，由客户端自动拉起
```

- **高亮光圈/准星**：64px 橙色圆环（`#ff8b00`）+ 白色内环 + 中心点 + 四向准星，16px 柔光；淡入 90ms / 保持 / 淡出 260ms（合计约 750ms）。位置是被点击元素的屏幕中心，在 `orca computer click --element-index N` 执行**之前**出现。
- **HUD 胶囊**：左下角圆角胶囊 + 状态点，实时显示 `🎤 听到了：<指令>` → `正在想…` → `点击 <按钮> 按钮`（如 `点击 × 按钮`、`点击 = 按钮`）→ `完成 ✓` / `已停止`。
- **从结构上就不吃点击/焦点**：GTK `Gtk.Window` RGBA visual + 透明 CSS，`set_accept_focus(False)`、`set_focus_on_map(False)`、`set_keep_above(True)`、`set_skip_taskbar_hint(True)`、`set_skip_pager_hint(True)`、`Gdk.WindowTypeHint.NOTIFICATION`；X11 input shape 通过 `Gdk.Window.set_pass_through(True)` 和 python-xlib `XShapeCombineRectangles(ShapeInput, 空)` 清空，指针事件全部穿透到下层窗口。
- **不阻塞 + fail-open**：客户端向 overlay 子进程 stdin 写 JSON 行；拉起失败或 GTK 异常时自动关闭 overlay，动作照常走。客户端不等待 overlay，任务结束后保留约 1.4s 让 `完成 ✓` 显示出来再收起。
- **证据截图**：环境变量 `SKYCLICK_OVERLAY_CAPTURE=<path>`（或 `SKYCLICK_OVERLAY_CAPTURE_DIR=<dir>`）会让 overlay 在光圈完全显示的 210ms 后抓取 X11 根窗口。`docs/screenshot-overlay.png` 是本次验收第 7 次点击（`点击 = 按钮`，计算器显示 `12×34`）。

## 为什么不会抢鼠标

两层独立保障：

1. **元素索引点击，不是鼠标点击**：Freefall 输出 `press #N` / `type #N`，`src/skyclick/client.py` 在无障碍元素表里解析 `#N`，调用 `orca computer click --app APP --element-index N`。Orca 走 AT-SPI 元素动作，不发 XTest 鼠标移动、不伪造指针事件、不按坐标盲点。planner 偶尔给坐标命令时，客户端会先在元素表里命中可点击元素并转成 `--element-index`。
2. **click-through overlay**：overlay 是输入透明的 X11 窗口——空 input shape（`XShape` / `set_pass_through`）让所有指针事件穿到下面应用；`accept_focus=False` + `focus_on_map=False` 永不抢键盘焦点；`keep_above` + `skip_taskbar` + `NOTIFICATION` hint 只负责显示，不抢激活、不进任务栏。

**实测证明**（[proof/mouse-untouched.log](proof/mouse-untouched.log)）：

| 检查项 | 结果 |
|---|---|
| 执行前 `xdotool getmouselocation --shell` | `X=1500 Y=900` |
| 整个 161.6s 运行期间每 0.2s 轮询 | **809 / 809 次采样全部 = `(1500, 900)`** |
| 执行后 | `X=1500 Y=900` |
| 实际点击 | 7 次 `orca computer click --element-index N` |

另外用真实的 `xdotool mousemove/click` 在 highlight + HUD 显示时点了一下：活动窗口没有变化，点击穿到桌面，确认 overlay 不吃点击。

## 各种 harness 都能用上（MCP）

`skyclick mcp` 是 **stdio MCP server**（换行分隔 JSON-RPC 2.0，也兼容 Content-Length 分帧；纯标准库，无需额外安装）。工具（4 个）：

| 工具 | 作用 |
|---|---|
| `skyclick_say` | 跑一条文本指令（`text`，可选 `app`、`seconds`、`wait`、`wait_seconds`、`dry_run`、`no_overlay`）。默认 `wait=true`，返回 state、exit code 和日志尾部。 |
| `skyclick_observe` | 看当前状态：最近任务/日志尾部 + 目标应用窗口、元素摘要，可选 JPEG 截图（`app`、`include_screenshot`、`max_elements`）。 |
| `skyclick_status` | 版本、brain 端口/状态、当前/最近任务、provider 模型与 base URL（不含 key）、overlay 状态。 |
| `skyclick_stop` | 停掉当前任务和 Skyclick 拉起的 Freefall brain。 |

各家可复制配置（Claude Code CLI + `.mcp.json` / `~/.claude.json`、Codex `~/.codex/config.toml`、pi `pi mcp add` / `~/.pi/agent/mcp.json`、Cursor `.cursor/mcp.json`、通用 JSON）全部在 **[docs/mcp-harnesses.md](docs/mcp-harnesses.md)**。

v0.2.0 实测：`~/.pi/agent/mcp.json` 已从原来的 `freefall mcp` 换成 `skyclick mcp`（`pi mcp list` 显示 `skyclick: connected, 4 tools`）；并用 MCP 客户端走通 `initialize` → `tools/list` → `tools/call skyclick_say {"text":"用计算器算 12 乘 34","wait":true}` 直到 408。日志：[proof/mcp-tools-list.log](proof/mcp-tools-list.log)、[proof/mcp-calculator-run.log](proof/mcp-calculator-run.log)。

## 工作原理

![Skyclick 架构图](docs/architecture.svg)

1. **采集 / 语音**：`skyclick listen` 用 `arecord` 录 16kHz 单声道 WAV；`skyclick say` 直接收文本。中文先由同一个 OpenAI 兼容 provider 做一次短翻译（失败则回退原中文）。
2. **本地 STT**：`whisper` CLI + `~/.cache/whisper/small.pt`，CPU 离线。`--stt-cmd '... {wav}'` 可接其他本地 STT。
3. **Freefall brain**：按需启动 `python -m freefall serve --decider local --provider openai-compatible:<model>`，key 只通过环境变量传递。
4. **无障碍执行器**：`src/skyclick/client.py` 讲 Freefall v1 WebSocket 协议，X11 只读抓目标窗口，AT-SPI 几何对齐 Orca 元素索引；把 `press #N` / `type #N` 变成 `orca computer click/type-text --app APP --element-index N`。
5. **Overlay**：每次点击前把屏幕坐标和标签发给 `src/skyclick/overlay.py`；HUD 跟随 brain 的 Thinking/Working 标签和任务状态。
6. **MCP 门面**：`src/skyclick/mcp_server.py` 把同一套流程暴露成 4 个工具；`skyclick_say` 在后台进程跑 CLI（日志写到 `~/.local/state/skyclick/mcp-last.log`），默认等它结束。
7. **结果**：下一帧把更新后的画面给 planner，直到 `done` 或超时。

## 中文语音与本地 Whisper

Skyclick 为中文用户优先设计：

- **STT 完全本地离线**：`whisper` CLI（CPU）+ `~/.cache/whisper/small.pt`，默认语言 `zh`，音频不出本机；也支持英文（`--language en` 或 `--language auto`）。
- **实测转写**：固定测试语料 `用计算器算 12 乘 34` → `[stt] heard: 用计算器算12x34。`
- **Planner 提示适配**：Freefall prompt 是英文，实测先把中文归一成明确英文指令最稳：

  ```text
  [translate] zh -> en: In Calculator, click C to clear, then click 1, 2, ×, 3, 4, and = in order, and finish after seeing the result.
  ```

  对计算器任务会明确写清“清空 → 依次点数字/运算符 → =”，对应可靠的无障碍按钮序列。翻译失败则直接发原中文；`--no-translate` 可强制发中文。
- **按键说话**：`skyclick listen` → `SPACE`/`ENTER` 开始录音，再按停止 → Whisper → planner。已有音频文件：`skyclick listen --wav test.wav`。
- **自带 STT**：`skyclick listen --stt-cmd 'my-stt {wav}'`（命令把转写文本打到 stdout）。

<p align="center">
  <img src="docs/screenshot-calculator-408.png" alt="干净截图：gnome-calculator 显示 408" width="460">
</p>

## 配置

`install.sh` 生成的 `~/.config/skyclick/config.toml` 只有占位符：

```toml
[provider]
base_url = "https://api.openai.com/v1"
model = "gpt-4o-mini"
# api_key = ""            # 推荐：export SKYCLICK_API_KEY

[stt]
engine = "whisper"        # 本地离线 Whisper CLI（或 "cmd" + cmd = "... {wav}"）
model = "small"           # ~/.cache/whisper/small.pt
model_dir = "~/.cache/whisper"
language = "zh"           # "zh" | "en" | "auto"
# stt_cmd = "my-stt {wav}"

[brain]
host = "127.0.0.1"
port = 8785
max_turns = 10
max_seconds = 600

[planner]
translate_zh = true
default_app = "gnome-calculator"
seconds = 400
```

- **API key**：从 `SKYCLICK_API_KEY` / `OPENAI_COMPATIBLE_API_KEY` / `OPENAI_API_KEY` 或 `[provider].api_key` 读取；若 `~/.pi/agent/models.json` 有同 `base_url` 的 provider，也会在运行时读取其 key（不打印、不落盘）。
- **环境变量覆盖**：`SKYCLICK_CONFIG`、`SKYCLICK_BASE_URL`、`SKYCLICK_MODEL`、`SKYCLICK_API_KEY`、`SKYCLICK_PORT`、`SKYCLICK_BRAIN_PYTHON`、`SKYCLICK_FREEFALL_PATH`、`ORCA_CLI`。overlay 调试抓屏：`SKYCLICK_OVERLAY_CAPTURE`、`SKYCLICK_OVERLAY_CAPTURE_DIR`。
- **Freefall AppImage**：`install.sh` 下载官方 v0.2.0 `Freefall-linux-x86_64.AppImage` 到 `~/.local/share/skyclick/`，校验 SHA-256 `30abdde7…22f0`（`proof/appimage-sha256.txt`），**不提交进 git**；官方地址：<https://github.com/walidboulanouar/freefall/releases/download/v0.2.0/Freefall-linux-x86_64.AppImage>。可用 `SKYCLICK_SKIP_APPIMAGE=1` 跳过。源码 checkout 固定到上游 commit `4ddb9ab`（v0.2.0 + 发布后修复，见下）。

### 命令参考

| 命令 | 作用 |
|---|---|
| `skyclick say "<text>"` | 可选翻译 → 启动/复用 brain → 对 `--app` 跑一次 Freefall 会话（计算器/文件管理器自动推断）。默认带 overlay。 |
| `skyclick listen` | 按键说话（`SPACE`/`ENTER`）→ 本地 Whisper → 同一流程。`--wav file.wav` 转写已有文件；`--stt-cmd '...'` 换 STT。 |
| `skyclick listen --dry-run` | 只规划不动作（检查 planner / STT 用）。 |
| `skyclick demo` | 对 `gnome-calculator` 跑 `用计算器算 12 乘 34`。 |
| `skyclick mcp` | 启动 stdio MCP server（`skyclick_say`、`skyclick_observe`、`skyclick_status`、`skyclick_stop`）。 |
| `skyclick doctor` | 检查配置、key、PyGObject/AT-SPI、websockets/Pillow、`orca`、`whisper`、模型、`ffmpeg`、brain Python、端口。 |
| `skyclick stop` | 停掉 Skyclick 启动的 Freefall brain。 |

`say` / `listen` / `demo` 常用参数：`--app APP`、`--seconds N`（默认 400）、`--dry-run`、`--no-translate`、`--brain-url ws://…`、`--no-overlay`。

## 和 Freefall / Opensky 的区别

截至 Skyclick v0.2.0 / Freefall v0.2.0 + 发布后修复（commit `4ddb9ab`），上游如有变化请以 upstream 为准。

| | **Skyclick** | **Freefall** | **Opensky** |
|---|---|---|---|
| 协议 | MIT | MIT | MIT |
| 主要目标平台 | **Linux X11** | macOS / Windows（Python brain）；Linux AppImage 预览 | macOS / Windows / Linux |
| 语音输入 | **本地 Whisper CPU 离线；中文 + 英文一等公民** | app 内置本地 STT（macOS/Windows）；Linux AppImage 预览 | ChatGPT / Gemini Live（云）或离线 Ollama + Whisper |
| 规划模型 | 任意 OpenAI 兼容端点，经 Freefall brain | 多 provider、本地模型、MCP | ChatGPT / Gemini Live / Ollama |
| Linux 桌面动作 | **Orca 无障碍树：`orca computer click --element-index N`** | Linux AppImage 客户端预览：dry-run / background；drive 模式仍需 app 授权/停止监控 | 内置桌面驱动 |
| 屏幕反馈 | **可穿透 X11 overlay：64px 高亮光圈 + 中文 HUD 胶囊（fail-open）** | macOS/Windows 伴侣 overlay + 按键说话 overlay | 无内置 |
| Harness 接入 | **`skyclick mcp` stdio server（4 tools），附 Claude Code / Codex / pi / Cursor 配置** | `freefall mcp`（9 个 brain 会话工具） | 无内置 |
| 中文指令处理 | 本地中文 STT + 实测 zh → en 提示适配（+ `--no-translate`） | 非一等测试路径 | 非一等测试路径 |
| 安装 | `install.sh`：无 sudo、用户目录、AppImage 校验下载、pyproject venv | DMG / MSI / AppImage + 安装器 | app 安装器 |

Skyclick 不重写 planner 或输入驱动——它把 Freefall 的规划 brain 接到 Orca 的 Linux 无障碍控制上，再加上本地中文语音、屏幕可见的穿透 overlay 和所有 harness 通用的 MCP 入口。

## 上游 Freefall 在 v0.1.0 之后的更新

上游仍是 **v0.2.0**（没有新 release，Linux AppImage SHA-256 没变），但 `origin/main` 在 release commit `2c67a77` 之后多了 3 个 commit：`4fbea32`（README 赞助商、按 URL 打开/句号处理、Windows PATH 检查、本地语音错误提示）、`9f629e4`（安全：聊天/输入框里按 Return 先询问，确认胶囊不能自批；Windows 启动 brain；Windows/Linux 客户端修复）、`4ddb9ab`（Mac 麦克风/抓屏；Linux 和 Windows 客户端修复；planner 空回复时停止）。针对 Linux / MCP 的核对结论：

- **Linux AppImage `--mode drive` —— 仍未解锁。** drive 仍要求 app 授权同意 + 停止监控；发布后的 Linux 改动都是修复：`--private` 目标上 AT-SPI 注册最多等 5s、portal/停止监控错误上抛而不是只说不可用、AppRun 正确清理/回收子进程、client 名称汇报包版本、portal 首帧超时/零尺寸处理。没有新的 drive 路径，也没有新 release 二进制。
- **MCP 协议 —— 无变化。** `freefall mcp` 仍是同样的 9 个工具；v1 协议 schema 只新增可选字段 `frontmost_bundle` 并明确 `computer.label.updated` 文案，对 Skyclick 的 v1 客户端无破坏性变更。
- **本轮已合入的小升级**：`install.sh` 和本地 brain checkout 固定到 `4ddb9ab`（仅源码；Linux AppImage 仍是 v0.2.0 release 资产）。同时这次更长的 v0.2.0 运行暴露并修复了 Skyclick 自己的一个 bug：客户端只保留 8 张元素表，导致 planner 还引用 `t1` 时被挤掉（`press #12` 报 `no element table this turn`）——现在最多保留 256 张；修复在 `src/skyclick/client.py`，修复后 408 实测通过。

## 已知限制

提前说明——这是 v0.2 的 Linux/X11 集成，不是打磨好的消费级 app：

- **只支持 Linux X11。** 不支持也未测试 Wayland。planner 抓屏用 X11 `PIL.ImageGrab` 抓 Orca 汇报的窗口矩形；运行期间窗口必须可见、不能被遮挡或移动。
- **Overlay 需要 X11 + GTK3 RGBA 合成。** 面向 Ubuntu/GNOME X11（`Gdk` rgba visual + XShape）；没有合成器时透明度/光圈可能不透明或被跳过；Wayland 未测试。overlay 是 fail-open：启动失败或崩溃时规划和动作照常执行（只是没有视觉提示）。抓屏调试钩子 `SKYCLICK_OVERLAY_CAPTURE*` 默认不启用。
- **依赖 Orca。** 动作通过 `orca computer` CLI 和 AT-SPI；没有无障碍树的应用（不少 Electron/游戏/自绘工具）不可靠。坐标命令会先按元素表命中再转元素索引；命中不了时 Orca 的 background 模式可能拒绝（`background_unavailable`）。
- **AT-SPI 环境不干净时很慢。** 总线上若有应用卡死，每次新的 `orca computer` CLI 调用都可能阻塞枚举。本机测试环境因此每次动作约 15–17s（7 次点击的计算器演示约 2.5 分钟）；默认 `--seconds 400` 就是为此留的余量，干净桌面会快很多。
- **Planner 需要 LLM 端点。** 规划不是离线的，需要 OpenAI 兼容模型（本地端点也可以）；中文会多一次小翻译请求，失败则回退原中文。
- **本地 Whisper 吃 CPU。** `small.pt` 短句也要几秒；模型必须已在 `~/.cache/whisper/small.pt`（install.sh 按“不下载大文件”原则不自动下模型）。默认 STT 语言 `zh`；其他语言用 `--language en` / `--language auto`。
- **MCP `skyclick_say` 默认阻塞**（`wait=true`），直到任务结束或 `wait_seconds` 超时；想异步用 `wait=false` + `skyclick_status`。stdio server 每进程单会话，没有 HTTP/OAuth 传输。
- **动作面有限。** 支持点击/按键/输入/滚动/设值/快捷键；拖拽、多指手势、启动应用（`open` 被报 off-target）、批注是 no-op 或被拒；`hold`/`release`/`move` 接受但 no-op；无头 `confirm.request` 一律拒绝。
- **没有自带安全沙箱。** 先在 `gnome-calculator` 这类无害窗口测试。AT-SPI 遍历会跳过密码框，上游也有安全检查/确认逻辑，但敏感应用上仍请自己把关。
- **只能按键说话。** `listen` 需要终端（没有全局热键/唤醒词）；录音用 `arecord`（ALSA/PipeWire）。
- **测试矩阵窄。** 只在 Ubuntu 26.04 / GNOME / X11（`DISPLAY=:1`）+ `gnome-calculator` 测试过；其他发行版/桌面未测试。`install.sh` 优先面向 Ubuntu/Debian。

## 许可证与致谢

MIT —— 见 [LICENSE](LICENSE)。

- [Freefall](https://github.com/walidboulanouar/freefall)（v0.2.0 + 发布后 commit `4ddb9ab`，MIT）—— planner brain、v1 client/brain 协议、命令解析、官方 Linux AppImage；`src/skyclick/` 中部分协议客户端与 Orca bridge 改编自 Freefall，版权声明保留在 `LICENSE`。
- Orca —— Linux 无障碍 / computer-use CLI（`orca computer`），作为动作执行器。
- OpenAI Skydive —— 仅作为灵感来源；本项目独立，与 OpenAI 无关联或背书。

仓库结构：`skyclick`（启动脚本）· `src/skyclick/`（CLI、STT、zh→en 适配、brain 管理、Freefall client、Orca bridge、`overlay.py`、`mcp_server.py`）· `install.sh` · `docs/`（截图、GIF、架构图、[MCP harness 配置](docs/mcp-harnesses.md)、[发布文案](docs/launch-post.md)、release notes）· `proof/`（真实运行日志、MCP 记录、鼠标未移动证据、计算器树、AppImage 校验）。
