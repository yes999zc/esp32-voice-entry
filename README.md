> [!IMPORTANT]
> **本仓库已停止更新并公开存档 / This repository is archived and no longer maintained.**
>
> **Desk Mate（`esp32-voice-entry`）** 的服务端与 ESP32-S3 接入能力已全面升级并整合至新一代开源项目 **Home Mate**。本仓库仅作历史归档保留，不再接收新功能或维护更新，请移步至以下新仓库：
> - **ESP32-S3 设备网关新仓**（ESP-IDF 6.1 一仓三板自适应：3.5" 横屏全双工 S2S / 1.54" 小屏 / 无屏通用）：**[yes999zc/home-mate-gateway-esp32](https://github.com/yes999zc/home-mate-gateway-esp32)**
> - **Home Mate 核心大脑与控制台**（纯 Rust + Vue 3）：**[yes999zc/home-mate](https://github.com/yes999zc/home-mate)**
> - **官方网站与全套部署指引**：**[https://mymate.homes](https://mymate.homes)**
>
> *This repository is archived for historical reference only. Active development has moved to **[yes999zc/home-mate](https://github.com/yes999zc/home-mate)** (Core + Web Console) and **[yes999zc/home-mate-gateway-esp32](https://github.com/yes999zc/home-mate-gateway-esp32)** (clean ESP-IDF 6.1 multi-board ESP32-S3 gateway). Visit **[https://mymate.homes](https://mymate.homes)** for the latest releases and quickstart guides.*

<img src="src/desk-mate-logo.png" alt="Desk Mate logo" width="112">

# Desk Mate / 桌面伙伴

ESP32 Voice Entry

[中文](#中文) · [English](#english)

![设备控制台概览 / Device console overview](docs/images/console.png)

*控制台预览，画面中的设备状态为演示数据。 / Console preview with example device data.*

### 板载屏幕视图 / Device screen views

| A · 状态与日志 / Status & activity | B · 状态卡片 / Status cards |
| :---: | :---: |
| ![A 视图：状态与日志](docs/images/device-view-a.jpg) | ![B 视图：状态卡片](docs/images/device-view-b.jpg) |
| **C · 日志 / Activity log** | **D · 恐龙游戏 / Dino game** |
| ![C 视图：日志](docs/images/device-view-c.jpg) | ![D 视图：恐龙游戏](docs/images/device-view-d.jpg) |

*均为实机截图；D 为 2026 年 10 月 29 日拍摄。 / Captured on the device; view D was captured on October 29, 2026.*

### Desk Mate Cube

<img src="docs/images/desk-mate-cube.jpg" alt="Desk Mate Cube 实机界面 / device screen" width="240">

专为 240 × 240 Cube 屏幕设计的简洁界面。[查看板型与按键说明](https://github.com/yes999zc/xiaozhi-esp32/blob/main/main/boards/nologo/xingzhi-cube-1.54tft-wifi/README-desk-mate.md)。

A streamlined interface designed for the Cube's 240 × 240 display. [Board and button guide](https://github.com/yes999zc/xiaozhi-esp32/blob/main/main/boards/nologo/xingzhi-cube-1.54tft-wifi/README-desk-mate.md).

## 中文

**给桌面添一个能听、能看、会说话的 AI 伙伴。** Desk Mate 将 ESP32-S3 设备、语音服务和网页控制台连接在一起，让你用唤醒词开启对话，也能通过屏幕和摄像头与 AI 互动。

- 语音唤醒（含单喊唤醒词即时应答「我在。」）、识别、流式回答、语音播报和打断。
- 六态表情、A/B/C/D 屏幕视图、板载 ICM-42607 重力感应自动旋转（0° / 180° 显示与触控同步翻转）、音量控制及支持的设备工具。
- 浏览器控制台（`/admin`）：查看设备状态、管理静音、远程唤醒、切换屏幕旋转（自动 / 0° / 180°）和截屏；也支持直接语音说「旋转屏幕」「屏幕现在多少度」。
- 设备令牌配对鉴权、安全加固的本地 HTTP/上传路由，以及可配置的本地或兼容云端模型服务。

### 开始使用

你需要一块兼容的 ESP32-S3 设备、一台运行服务的电脑、同一局域网和语音模型。按照[部署指南](docs/deployment.md)配置服务与设备，然后在浏览器访问 `http://<服务电脑地址>:4411/admin`。控制台提供中英文切换。

本项目的服务端（[最新 Release](https://github.com/yes999zc/esp32-voice-entry/releases/latest)）和[设备固件](https://github.com/yes999zc/xiaozhi-esp32)（[最新固件 Release](https://github.com/yes999zc/xiaozhi-esp32/releases/latest)）分别发布。固件发布包面向 `chd-esp32s3-box-lcd35`（另包含 `Desk Mate Cube` 240 × 240 变体）；使用其他板型时请先确认兼容性。公开固件不包含你的私有设备令牌，部署时需要完成配对。

### 文档与审计

- [部署指南](docs/deployment.md) · [更新日志](CHANGELOG.md) · [设备能力矩阵](docs/device-capabilities.md)
- 安全与功能审计记录：[2026-11-04 审计](docs/audit-2026-11-04.md) · [2026-12-01 审计](docs/audit-2026-12-01.md)

### 让 AI 陪你部署

把下面的提示词复制给有终端访问能力的 AI 助手，按提示提供自己的环境信息即可：

```text
请作为我的部署助手，帮助没有单片机经验的我部署 Desk Mate（ESP32 Voice Entry）。
先阅读本仓库 README、docs/deployment.md、config.example.yaml 和相关脚本，
再检查我的操作系统、Python、ESP32 板型、串口、网络和已有模型。
根据实际情况逐步指导或执行服务安装、模型配置、设备配对、刷机和连接测试。
每一步用简单中文解释目的和结果；缺少信息时问我，不要猜测硬件或路径。
密钥、Wi-Fi 密码和令牌只保存在本地，不要输出或提交到 Git。
在擦除存储、覆盖配置或刷机前说明影响，并先备份及征得我的同意。
最后帮我打开控制台，验证设备连接、静音和唤醒，并给出日常启动方法。
```

### 致谢

感谢 [xiaozhi-esp32](https://github.com/78/xiaozhi-esp32)、[ESP-IDF](https://github.com/espressif/esp-idf)、[ESP-SR](https://github.com/espressif/esp-sr)、[LVGL](https://lvgl.io/)、[sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)、[Opus](https://opus-codec.org/) 及小智社区的维护者和贡献者。本项目站在这些开源工作的基础上。

## English

**An AI companion for your desk that can listen, see and speak.** Desk Mate brings an ESP32-S3 device, a voice service and a browser console together for wake-word conversations and screen or camera interactions.

- Wake-word detection (with instant standalone wake acknowledgement), speech recognition, streaming responses, speech playback and interruption.
- Six expression states, A/B/C/D screen views, ICM-42607 gravity auto-rotation (synchronized 0° / 180° display and touch rotation), volume control and supported device tools.
- A browser console (`/admin`) for device status, mute, remote wake, screen rotation (`Auto (IMU)` / `0°` / `180°`) and screenshots, alongside direct voice rotation commands.
- Paired device authentication, hardened local HTTP/upload routes, and configurable local or compatible cloud model services.

### Get started

You need a compatible ESP32-S3 device, a computer to run the service, a shared local network and speech models. Follow the [deployment guide](docs/deployment.md), then open `http://<server-address>:4411/admin`. The console supports English and Chinese.

The service ([latest release](https://github.com/yes999zc/esp32-voice-entry/releases/latest)) and [device firmware](https://github.com/yes999zc/xiaozhi-esp32) ([latest firmware release](https://github.com/yes999zc/xiaozhi-esp32/releases/latest)) are released separately. Firmware releases target `chd-esp32s3-box-lcd35` (with a `Desk Mate Cube` 240 × 240 variant in the firmware repository); check compatibility before using another board. Public images do not include your private device token, so pair the device during setup.

### Documentation & audits

- [Deployment guide](docs/deployment.md) · [Changelog](CHANGELOG.md) · [Device capabilities](docs/device-capabilities.md)
- Security & functional audits: [2026-11-04 audit](docs/audit-2026-11-04.md) · [2026-12-01 audit](docs/audit-2026-12-01.md)

### Deploy with an AI assistant

Copy this prompt to an AI assistant with terminal access:

```text
Please help me deploy Desk Mate (ESP32 Voice Entry) as a beginner.
First read this repository's README, docs/deployment.md, config.example.yaml,
and relevant scripts. Inspect my OS, Python, ESP32 board, serial port, network,
and available models before proposing steps. Guide me through or perform setup,
model configuration, device pairing, flashing, and connection checks.
Explain each step in plain English and ask when information is missing; do not
guess hardware or paths. Keep keys, Wi-Fi passwords and tokens local: never print
or commit them. Before erasing storage, overwriting configuration or flashing,
explain the impact, make a backup and ask for my approval. Finally, open the
console, verify the device connection, mute and wake, and explain how to start it.
```

### Acknowledgements

Thank you to the maintainers and contributors of [xiaozhi-esp32](https://github.com/78/xiaozhi-esp32), [ESP-IDF](https://github.com/espressif/esp-idf), [ESP-SR](https://github.com/espressif/esp-sr), [LVGL](https://lvgl.io/), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [Opus](https://opus-codec.org/) and the XiaoZhi community.

## License / 许可证

[MIT](LICENSE). Upstream components retain their own licenses and attribution.
