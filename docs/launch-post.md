# Skyclick launch posts (drafts — not posted)

Repo: https://github.com/metahubaifeel/skyclick

## English — X / Twitter

> OpenAI Skydive got an open-source Linux answer: **Skyclick v0.2.0** 🇨🇳🐧
>
> Speak Chinese or English → local Whisper transcribes offline → Freefall plans → **a click-through orange ring + HUD shows exactly where it will click** → Orca clicks through the Linux accessibility tree (`orca computer click --element-index N`).
>
> ✅ Visible click-through overlay: 64px ring/准星 on the target + HUD (`听到了 → 正在想… → 点击 × 按钮 → 完成`) — never steals focus, input or clicks
> ✅ Pointer untouched: 809/809 `xdotool` samples stayed at (1500, 900) across the full run
> ✅ **`skyclick mcp`**: 4-tool stdio MCP server — copy-paste configs for Claude Code, Codex, pi, Cursor
> ✅ Real demo driven through MCP: 「用计算器算 12 乘 34」→ 408
> ✅ Local offline STT (no cloud audio), any OpenAI-compatible model, MIT, no sudo install, Freefall v0.2.0 powered
>
> https://github.com/metahubaifeel/skyclick
>
> #linux #opensource #computeruse #voiceagent #skydive #mcp

## 中文 — X / 微博 / 朋友圈

> OpenAI Skydive 的开源 Linux 版更新了：**Skyclick v0.2.0** 🐧
>
> 说一句「用计算器算 12 乘 34」→ 本地 Whisper 离线转中文 → Freefall planner 看屏规划 → **屏幕上画出可穿透的橙色光圈/准星，左下角 HUD 实时播报「听到了 → 正在想… → 点击 × 按钮 → 完成」** → 通过 Orca 无障碍树（`orca computer click --element-index N`）真的点下去，计算器显示 408。
>
> 这一版的重点：
> 1. **可视效果**：点击前在目标元素上淡入 64px 橙/白高亮光圈 + 中心点 + 准星（约 750ms），HUD 胶囊全程播报；独立进程、fail-open，overlay 挂了动作照样走。
> 2. **不抢鼠标/不抢焦点**：元素索引点击走 AT-SPI，不移动指针；overlay 用 RGBA 透明窗 + 空 X11 input shape / `set_pass_through`，点击和焦点全部穿透。整次演示 809 次鼠标位置采样全部停在 (1500, 900)，证据在 `proof/mouse-untouched.log`。
> 3. **各种 harness 都能用上**：新增 `skyclick mcp`（stdio MCP server，4 个工具：`skyclick_say` / `skyclick_observe` / `skyclick_status` / `skyclick_stop`），Claude Code、Codex、pi、Cursor 都有可复制配置；本次 408 实测就是经 MCP 驱动完成的。
> 4. 中文语音 + 英文指令都支持，STT 完全本地离线；不是盲点坐标，每个动作可审计；一键 `install.sh` 不用 sudo；MIT 开源，带新 GIF、overlay 截图、MCP 文档和真实日志。
>
> GitHub：https://github.com/metahubaifeel/skyclick
>
> #Linux #开源 #Skydive #ComputerUse #语音助手 #MCP
