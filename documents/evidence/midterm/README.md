# 中期测试证据目录

本目录保存可复核的测试证据，不保存 API key、账号 token、Wi-Fi 密码等敏感信息。

## 2026-11-29 自动化测试

| 文件 | 说明 |
|---|---|
| `automated_tests_2026-11-29.log` | 完整依赖环境：23 个文件、442 个用例全部通过 |
| `automated_tests_nodeps_2026-11-29.log` | 无第三方依赖环境：16 个文件、291 个用例通过，7 个接线文件跳过 |
| `manifest.json` | 本轮日志、会话、截图和照片的大小、SHA-256 |

新增的报告音频回归是 `test_report_without_streamed_tokens_still_emits_audio`。它验证 `next_action=finish` 时即使没有流式 token，也必须发出带音频的 `sentence` 帧。

## 2026-11-29 真机测试

| 文件 | 说明 |
|---|---|
| `serial_boot_1500000_2026-11-29.log` | 1,500,000 波特率启动日志：U-Boot、128 MiB DRAM、NuttX、`Starting ai_interview ...` |
| `board_interview_5rounds_2026-11-29.log` | 真人五轮目标会话串口日志；含 1 次短语音空识别、6 次入会话回答和报告无声现象 |
| `board_interview_5rounds_2026-11-29.metrics.csv` | `tools/summarize_serial.ps1` 自动复算的录音、首句、收尾等待和总时长 |
| `human_5round_2026-11-29.md` | 真人场报告 Markdown |
| `human_5round_2026-11-29.json` | 真人场完整会话 JSON |
| `human_5round_2026-11-29.pdf` | 真人场报告 PDF |
| `human_web_report_2026-11-29.png` | 真人场网页对话、报告评分和表达状态 |
| `history_web_2026-11-29.png` | 网页历史页，含当天两场 6 轮会话 |
| `git_commit_record_2026-11-29.png` | GitHub 分支提交记录：`Solanay` 的 `48ad41c`、`d20b2c0`、`23fab1b` |
| `ai_proxy_5round_2026-11-29.md` | AI 代答压力测试 Markdown |
| `ai_proxy_5round_2026-11-29.json` | AI 代答压力测试完整会话 JSON |
| `ai_proxy_5round_2026-11-29.pdf` | AI 代答压力测试报告 PDF |
| `ai_proxy_web_conversation_2026-11-29.png` | AI 代答网页对话与被截断的半句 |
| `device_front_2026-11-29.jpg` | 设备正面、屏幕、丝印、LED、SPK、按键实拍 |
| `device_back_2026-11-29.jpg` | 设备背面、扩展排针、MIC、CAN、RS485、USB、TF Card、K1/K2/K3 实拍 |

### 会话编号

| 场景 | `session_id` | 用途 |
|---|---|---|
| 真人五轮 | `fcbd5699-8646-4ff8-9ffe-52bae37ec38a` | 主链路、网页报告、评分、导出；报告音频缺失缺陷 |
| AI 代答压力测试 | `d2ea1f6f-a079-4e8d-aac0-59967f7f2d2b` | 验证报告有声；观察长停顿被 2 秒静音阈值截断 |

AI 代答场**不是真人成绩**，不得把 30 分写成真人面试水平。该场的价值是证明报告音频修复生效，以及复现端侧 VAD 对长停顿的截断。

### 串口解释

- 当前镜像控制台为 **1,500,000 8N1**，`COM3`，CH343；115200 只能看到部分启动文本。
- 高波特率下主线程和驱动日志会互相踩行，部分指标为空。CSV 只保留能从成对事件复算的值，缺失项不猜测。
- 日志中的 `[Main] 我听到你说: (空)` 是 `done` 帧未回传 `user_text` 的显示缺陷；会话 JSON 里仍保存了正确 ASR 文本。
- 日志中的 `静音 2.0 秒自动结束` 是 AI 代答“被打断”的直接依据：连续静音 2 秒即结束录音，不是模型主动抢话。

## 历史界面证据

| 文件 | 说明 |
|---|---|
| `device_overview_2026-11-03.jpg` | 历史设备录像第 3 秒取帧 |
| `device_interview_state_2026-11-03.jpg` | 同一录像第 15 秒取帧 |
| `web_conversation_historical.jpg` | 历史网页录屏第 80 秒取帧 |
| `web_report_historical.jpg` | 同一录屏第 330 秒取帧 |

这四张图只作产品界面佐证，不替代 2026-11-29 当前镜像的实测记录。原始视频标识：

- 设备录像 SHA-256：`e25f3cd632195f2d4d656c2cdc5aa9d03fed580fa0041168736a8840729b1375`
- 网页录屏 SHA-256：`d8b8eb5b3ad0b684403e899f84fba9a4c95f3f9bb3a0b55d160ad5f7d4feef45`

## 2026-12-01 断网补送测试

测试使用 Flask 常开、Windows 防火墙临时阻断板端到 TCP 5000 的方式制造“云端不可达”，没有断开手机热点。恢复端口后先触发自动补送，用户随后按 K2；服务端已经处理第一次，板端又补送一次，导致同一回答进入会话两次。

| 文件 | 说明 |
|---|---|
| `network_cut_2026-12-01.log` | 串口完整过程：有效录音、三次上传失败、自动补送、K2 触发、再次补送 |
| `network_resend_server_2026-12-01.log` | Flask 服务端日志：同一会话连续处理两次上传 |
| `network_resend_history_2026-12-01.json` | 补送后的 `/api/history`：6 条消息，`我负责设备测试。` 出现两次 |

SHA-256：

- `network_cut_2026-12-01.log`：`50e4428afea400475baaf9bfc6ca66b00fe9972ecd9a27837127bbe811a8f7b2`
- `network_resend_server_2026-12-01.log`：`02bda69bba9080c91b27a250ee46b4a5b18783b0e6e6527e55c327509228fbdf`
- `network_resend_history_2026-12-01.json`：`2f7544e10308891e5f923f8fc98e552f06fb3bd6855320b6f316c2d987bc8a23`

结论：**去重未通过**。这是 K2 与自动补送竞争产生的重复记录，不能写成通过。演示时应避免在自动补送进行中按 K2。

## 仍待补的证据

| 文件 | 内容 |
|---|---|
| `report_playback_2026-11-30.log` | 报告第一段起播到末段结束的串口时间 |
| `cold_boot_snow_2026-11-30.mp4` | 雪花屏复现及完整断电恢复过程 |

采集串口统一使用：

```powershell
.\tools\capture_serial.ps1 -Port COM3
```

脚本默认 1,500,000 波特率；旧镜像可显式传 `-BaudRate 115200`。大型原始视频不直接提交到 GitHub，仓库只保留压缩后的三分钟成片或外部链接。
