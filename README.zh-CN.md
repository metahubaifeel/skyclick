# Skyclick

**开源版 Linux Skydive —— 说一句中文或英文，它看屏、规划，再通过 Orca 的无障碍树真的点下去。**

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Platform: Linux X11](https://img.shields.io/badge/platform-Linux%20X11-2ea44f?logo=linux&logoColor=white)](#已知限制)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![STT: local Whisper](https://img.shields.io/badge/STT-local%20Whisper%20(offline)-orange.svg)](#中文语音与本地-whisper)
[![LLM: OpenAI-compatible](https://img.shields.io/badge/LLM-any%20OpenAI--compatible%20endpoint-6f42c1.svg)](#配置)
[![GitHub stars](https://img.shields.io/github/stars/metahubaifeel/skyclick?style=social)](https://github.com/metahubaifeel/skyclick)

[English README](README.md)

![Skyclick 演示：中文语音指令让计算器算出 12 × 34 = 408](docs/demo.gif)

> 一句中文 —— `用计算器算 12 乘 34` —— 本地录音、本地 Whisper 离线转写、Freefall brain 规划，再以 `orca computer click --element-index N` 无障碍动作执行，计算器最后显示 **408**。

**目录：** [为什么做](#为什么做-skyclick) · [30 秒开始](#30-秒快速开始) · [工作原理](#工作原理) · [中文语音](#中文语音与本地-whisper) · [配置](#配置) · [和 Freefall / Opensky 的区别](#和-freefall--opensky-的区别) · [已知限制](#已知限制) · [许可证](#许可证与致谢)

---

## 为什么做 Skyclick？

OpenAI 的 Skydive 展示了语音操控电脑可以多自然。开源的 [Freefall](https://github.com/walidboulanouar/freefall) 和 [Opensky](https://github.com/saadkamal/opensky) 把这个想法打开了，但 Linux 一直很尴尬：Freefall 的 Python brain 只实现了 macOS / Windows 的抓屏与输入后端，Linux AppImage 客户端只是预览版（只能 dry-run / background，`--mode drive` 会被拒绝）。

Skyclick 是一个小而完整、MIT 协议的桥，把 Ubuntu/Debian X11 上的整条链路真正跑通：

- **本地语音，支持中文**：终端里按键说话，用本机已有的 `whisper` CLI 离线转写，不依赖云端 STT。
- **Freefall 规划，Orca 执行**：上游 Freefall planner 收到截图 + 无障碍元素表（`#N` 索引），输出 `press #N` / `type #N "..."`；每个动作都通过 Orca 的无障碍能力执行（`orca computer click --element-index N`），**不是**裸 XTest 或盲点坐标。
- **任意 OpenAI 兼容模型**：同一个 Freefall brain 可以接 OpenAI、OpenRouter、中转或本地端点。
- **不需要 sudo、不改系统文件**：`./install.sh` 全部装在 `~/.local/share/skyclick`，把 `skyclick` 软链到 `~/.local/bin`。

<p align="center">
  <img src="docs/screenshot-calculator-408.png" alt="Skyclick 跑完后显示 12×34 = 408 的 gnome-calculator" width="560">
</p>

## 30 秒快速开始

前置条件：Ubuntu/Debian + X11、Python 3.11+、`python3-gi` 与 AT-SPI（`gir1.2-atspi-2.0`）、装有 `orca` CLI 的 Orca 桌面、`git`、`curl`，以及（语音需要）`whisper` CLI 和 `~/.cache/whisper/` 下的本地模型。

```bash
git clone https://github.com/metahubaifeel/skyclick.git
cd skyclick
./install.sh                    # uv + venv + Freefall v0.2.0 + AppImage 校验 + 默认配置 + 软链

# 编辑 ~/.config/skyclick/config.toml 里的 [provider] base_url / model
export SKYCLICK_API_KEY="sk-..."   # 不会写进仓库或配置文件
skyclick doctor
```

然后在桌面上打开 `gnome-calculator`：

```bash
skyclick say "用计算器算 12 乘 34"     # 文本入口，中英文都行
skyclick listen                         # 按键说话：空格/回车开始，再按停
```

不跑 `install.sh` 也可以直接开发：系统 Python 3.12 带 `python3-gi` / `websockets` / `Pillow`，仓库里放一份 `freefall/` checkout，`./skyclick` 会自动探测 `freefall/.venv`。

### 一次真实运行

```text
$ ./skyclick say "用计算器算 12 乘 34"
skyclick v0.1.0 — Open-source Skydive for Linux
[skyclick] instruction: 用计算器算 12 乘 34
[skyclick] target app: gnome-calculator
[translate] zh -> en: In Calculator, click C to clear, then click 1, 2, ×, 3, 4, and = in order, and finish once the result appears.
[  31.92] session s_54376a0a83fa4b22a2e18cdc5ea4c2a8 brain=freefall/0.2 provider=openai-compatible:gpt-6.2-sol decider=local
[  31.92] frame #1 336x491 elements=42 (table t1)
[  34.79] CMD c_000000000001 line='press #31' element={'table': 't1', 'n': 31}
[  51.81] OK  'press #31' -> orca computer {'verb': 'click', 'element_index': 31}
...
[ 161.15] OK  'press #35' -> orca computer {'verb': 'click', 'element_index': 35}
[ 165.38] CMD c_000000000008 line='done "12 × 34 = 408."' element=None
[ 166.89] task 3 [done]: ...
[skyclick] session finished (exit 0)
```

<p align="center">
  <img src="docs/screenshot-terminal-say.png" alt="终端运行 ./skyclick say 中文指令的截图" width="720">
</p>

完整原始日志见 [`proof/skyclick-say-zh.log`](proof/skyclick-say-zh.log)（166.9 秒，exit 0）。

## 工作原理

![Skyclick 架构图](docs/architecture.svg)

1. **输入 / 录音**：`skyclick listen` 用 `arecord` 录 16 kHz 单声道 WAV，再按一次停止；`skyclick say` 直接收文本。中文指令先由同一个 OpenAI 兼容 provider 做一次简短的 zh → en 规范化（失败则回退原文）。
2. **本地 STT**：`whisper` CLI（CPU）加载 `~/.cache/whisper/small.pt`，离线转写；`--stt-cmd '... {wav}'` 可接其它本地 STT。
3. **Freefall brain**：按需启动 `python -m freefall serve --decider local --provider openai-compatible:<model>`；base URL 和 key 只通过环境变量传给子进程。
4. **无障碍执行器**：`src/skyclick/client.py` 说 Freefall v1 WebSocket 协议，X11 只读抓屏，并把本进程 AT-SPI 几何对齐到 Orca 的元素索引；`press #N` / `type #N` 被翻成 `orca computer click/type-text --app APP --element-index N`。
5. **结果**：下一帧把变化后的屏幕交给 planner，直到 `done` 或超时。

## 中文语音与本地 Whisper

- **STT 完全本地离线**：`whisper` CLI（CPU）+ `~/.cache/whisper/small.pt`，默认语言 `zh`，英文用 `--language en`，混合口音可用 `--language auto`。
- **实测转写**（测试音频「用计算器算 12 乘 34」）：
  `[stt] heard: 用计算器算12x34。`
- **Planner 提示适配**：Freefall 的 prompt 是英文。实测用一次轻量翻译把中文规范成英文指令最稳：

  ```text
  [translate] zh -> en: In Calculator, click C to clear, then click 1, 2, ×, 3, 4, and = in order, and finish once the result appears.
  ```

  适配器对计算器类任务会显式写出「清空 → 逐个点数字/运算符 → =」，这样 planner 会稳定地输出按钮序列 `press #N`。翻译失败时自动回退为发送原始中文；`--no-translate` 可强制直接发送中文（早期测试也能跑通，但翻译路径更稳，所以设为默认）。
- **按键说话**：`skyclick listen` → 空格/回车开始录音 → 再按停 → Whisper → planner。
- **测试已有音频**：`skyclick listen --wav test.wav`。
- **接别的 STT**：`skyclick listen --stt-cmd 'my-stt {wav}'`（命令把转写文本打到 stdout 即可）。

<p align="center">
  <img src="docs/screenshot-calculator-408.png" alt="干净的 gnome-calculator 显示 408 截图" width="520">
</p>

## 配置

`install.sh` 生成的 `~/.config/skyclick/config.toml` 只有占位符，不含 key：

```toml
[provider]
base_url = "https://api.openai.com/v1"
model = "gpt-4o-mini"
# api_key = ""            # 推荐用环境变量 SKYCLICK_API_KEY

[stt]
engine = "whisper"        # 本地离线 Whisper；也可设为 "cmd" 并写 cmd = "... {wav}"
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

- **API key**：优先读 `SKYCLICK_API_KEY` / `OPENAI_COMPATIBLE_API_KEY` / `OPENAI_API_KEY`，再读 `[provider].api_key`。另外，如果 `~/.pi/agent/models.json` 里有相同 `base_url` 的 provider，会在运行时借用它的 key（不打印、不落盘）。
- **环境变量覆盖**：`SKYCLICK_CONFIG`、`SKYCLICK_BASE_URL`、`SKYCLICK_MODEL`、`SKYCLICK_API_KEY`、`SKYCLICK_PORT`、`SKYCLICK_BRAIN_PYTHON`、`SKYCLICK_FREEFALL_PATH`、`ORCA_CLI`。
- **Freefall AppImage**：`install.sh` 会下载官方 v0.2.0 Linux AppImage 到 `~/.local/share/skyclick/` 并校验 SHA-256 `30abdde7…22f0`（证据见 `proof/appimage-sha256.txt`）。**不提交进 git**；官方下载链接：<https://github.com/walidboulanouar/freefall/releases/download/v0.2.0/Freefall-linux-x86_64.AppImage>。可设 `SKYCLICK_SKIP_APPIMAGE=1` 跳过。

### 命令参考

| 命令 | 作用 |
|---|---|
| `skyclick say "<指令>"` | 翻译（可选）→ 启动/复用 brain → 对 `--app` 跑一次 Freefall 会话；默认按内容推断计算器/文件管理器，也可 `--app` 指定。 |
| `skyclick listen` | 按键说话（空格/回车）→ 本地 Whisper → 同一条链路。`--wav file.wav` 测已有音频，`--stt-cmd '...'` 接自定义 STT。 |
| `skyclick listen --dry-run` | 只规划不执行，适合验证 STT / planner。 |
| `skyclick demo` | 对 `gnome-calculator` 跑「用计算器算 12 乘 34」。 |
| `skyclick doctor` | 检查配置、key、PyGObject/AT-SPI、websockets/Pillow、`orca`、`whisper`、模型、`ffmpeg`、brain Python、端口。 |
| `skyclick stop` | 停掉 Skyclick 启动的 Freefall brain。 |

`say` / `listen` / `demo` 常用参数：`--app APP`、`--seconds N`（默认 400）、`--dry-run`、`--no-translate`、`--brain-url ws://…`。

## 和 Freefall / Opensky 的区别

以下按 Freefall v0.2.0 与发布时各项目的公开说明整理，最新情况以上游为准。

| | **Skyclick** | **Freefall** | **Opensky** |
|---|---|---|---|
| 许可证 | MIT | MIT | MIT |
| 主要平台 | **Linux X11** | macOS / Windows（Python brain）；Linux AppImage 预览 | macOS / Windows / Linux |
| 语音输入 | **本地 Whisper CPU 离线；中文 + 英文一等公民** | 应用内本地 STT（macOS/Windows）；Linux AppImage 预览 | ChatGPT / Gemini Live 云端，或 Ollama + Whisper 本地 |
| 规划模型 | 通过 Freefall brain 接任意 OpenAI 兼容端点 | 多 provider、本地模型、MCP | ChatGPT / Gemini Live / Ollama |
| Linux 桌面动作 | **Orca 无障碍树：`orca computer click --element-index N`** | Linux AppImage 预览只能 dry-run / background，`--mode drive` 拒绝（无 drive consent） | 自带桌面驱动 |
| 中文指令 | **本地中文 STT + 实测 zh → en 提示适配（+ `--no-translate`）** | 非一等测试路径 | 非一等测试路径 |
| 安装 | `install.sh`：无 sudo、用户目录、校验 AppImage、按 pyproject 建 venv | DMG / MSI / AppImage + 安装器 | 应用安装包 |

Skyclick 没有重写 planner 或输入驱动：它把 Freefall 已经能跑的 planner brain 接到 Orca 的 Linux 无障碍控制上，并补上了本地中文语音链路。

## 已知限制

这是 v0.1 的 Linux 集成，不吹：

- **仅支持 Linux X11**。Wayland 未支持/未测试。规划器用的像素抓屏是 X11 `PIL.ImageGrab`（按 Orca 报的窗口矩形）；运行期间窗口要保持可见，不能被遮挡或移动。
- **依赖 Orca**。动作全部走 `orca computer` CLI 与 AT-SPI；没有无障碍树的应用（部分 Electron/游戏/自绘 UI）不可靠。坐标命令会先按元素表做命中测试再转元素索引；命不中时 Orca 背景模式可能返回 `background_unavailable`。
- **AT-SPI 环境不干净时会慢**。如果桌面上有无响应应用卡住 AT-SPI 总线，每次新进程调用 `orca computer` 都可能等它枚举，实测每个动作 ~15–17 秒（7 次点击的计算器流程约 2–3 分钟）；干净桌面会快很多。默认 `--seconds 400` 就是为此留的余量。
- **规划器需要 LLM 端点**。规划不能离线，需要一个 OpenAI 兼容模型（本地端点可以）。中文会额外发一次很短的翻译请求，失败自动回退原文。
- **本地 Whisper 是 CPU 推理**。短句通常几秒；模型必须已存在于 `~/.cache/whisper/small.pt`（install.sh 按要求不下载模型）。默认语言 `zh`，其它语言用 `--language en` / `auto`。
- **动作面有限**。支持 click/press/type/scroll/set-value/hotkey；拖拽、手势、打开应用（`open` 视为 off-target）、画图等不支持或 no-op；`hold`/`release`/`move` 也是 no-op；headless 下的确认请求一律拒绝。
- **没有安全沙箱**。请在计算器这类无害窗口上测试；AT-SPI 遍历会跳过密码框，但在敏感应用上使用前请自己确认指令内容。
- **只有终端按键说话**。`listen` 需要终端，没有全局热键/唤醒词；录音依赖 `arecord`（ALSA/PipeWire）。
- **测试矩阵很窄**。只在 Ubuntu 26.04 / GNOME / X11（`DISPLAY=:1`）+ `gnome-calculator` 上实测；其它发行版/桌面未验证。`install.sh` 优先 Ubuntu/Debian。

## 许可证与致谢

MIT —— 见 [LICENSE](LICENSE)。

- [Freefall](https://github.com/walidboulanouar/freefall)（v0.2.0，MIT）—— planner brain、v1 客户端/brain 协议、命令解析器、官方 Linux AppImage。`src/skyclick/` 里的协议客户端和 Orca 桥有部分改写自 Freefall，其版权声明保留在 `LICENSE` 中。
- Orca —— 作为动作执行层的 Linux 无障碍/电脑操控 CLI（`orca computer`）。
- OpenAI Skydive —— 仅作灵感来源；本项目独立，与 OpenAI 无关联。

仓库结构：`skyclick`（启动器）· `src/skyclick/`（CLI、STT、zh→en 适配、brain 管理、Freefall 客户端、Orca 桥）· `install.sh` · `docs/`（截图、GIF、架构图、[社交文案](docs/launch-post.md)）· `proof/`（原始运行日志与 AppImage 校验证据）。
