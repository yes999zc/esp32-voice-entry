# HANDOFF — ESP32 桌面小智（ABCD 四视图调研收口）

## 现状快照（2026-11-02 12:3x，压缩前校准 · 以本节为准）

### 正在运行的东西
| 组件 | 端口/PID | 说明 |
|---|---|---|
| 语音服务 `com.bakey.esp32-voice` | 4410/4411，pid 19252/19253 | 读 `config.local.yaml`（`config.yaml` 是它的软链） |
| ESP32 专属 Hermes 网关 `com.bakey.hermes-esp32` | 8643，pid 23221 | profile `~/.hermes-esp32`，独立 key，telegram 关闭 |
| Telegram 网关 `ai.hermes.gateway` | 8642，pid 28617 | 主 profile `~/.hermes`，**不要动** |
| 设备 | `/dev/cu.usbmodem31301` | ESP32-S3，MAC `<device-mac>` |

### 已经改好的配置
- 语音服务 LLM 指向 **8643**（`config.local.yaml:85`）；key 在 `~/.hermes/.env` 的 `HERMES_API_KEY`（Esp32VoiceService 启动时 source 该文件）。
- `~/.hermes-esp32/SOUL.md`：语音终端人格（纯口语、无 Markdown、2–3 句、数字口语、对外动作先确认、不念密钥）。
- `~/.hermes-esp32/skills/nas-music`：`play.sh <关键词>` / `stop.sh`，凭据 `NAVIDROME_*` 在 `.env`（600）。
  **实测通过**（`晴天` 播放/停止正常）；「后座」在库中 0 命中。
- `~/.hermes-esp32/skills/wechat-send`：`send.sh <联系人> <消息>`，两道闸——非微信前置拒绝输入、无同名聊天窗口不发送。
  **未打通**：搜索/⌘N/菜单切窗口都打不开目标聊天（前台争焦点），**从未成功发出过消息**。

### 固件状态
- HEAD `f7ef573b`（触摸 I2C 容错，修冷启动重启循环）；**未打 tag**，`v2.5.3-persona.7` 尚未发布。
- 板上已刷该 app（`0x20000`，2,864,688 B）；冷启动（拨 ON）验证**尚未回传结果**。
- 已发布：`v2.5.3-persona.6`（去 TF + BOOT 短按唤醒，已验证可用）。

### 我这轮犯的错（教训）
1. 文档里写过真实内网 IP → privacy-scan 抓红两次，已改占位符；规则：提交前 `git grep -nE '192\.168\.'`。
2. 重启了共享网关 8642（Telegram）→ 已隔离出 8643，今后只动 `com.bakey.hermes-esp32`。
3. `pkill -f osascript` 宽匹配误杀 Telegram 网关包装器 → 已恢复；今后按完整命令行匹配。
4. `wechat-send` 早期版本焦点不在微信也发 `keystroke`，字打进前台 App（9哥 看到乱码）→ 已加焦点闸并停用自动化。

### 下一步（按优先级）
1. 微信技能：改 AX 直接点聊天列表行（不用搜索框），或改为只在语音链路里跑；先验「发出去且没发错人」。
2. 固件 `persona.7` 发布：等 9哥 拨 ON 冷启动确认不循环 → 打 tag + 上传 merged/app/SHA256SUMS。
3. 「后座」歌名/歌手确认后重测音乐技能。
4. `conversation.timeout_seconds: 30` 是死配置（src 无引用），可清理。

---

phase-close: task-4
收口时间：2026-10-29 23:1x（Dev Team·单仓库：lead + impl-repro / impl-arch / impl-report + reviewer-a / reviewer-b / reviewer-c + verifier / verifier-2）

**一句话结论**：四视图的恐龙问题**不是编码问题，是配置问题**。
B/C/D 的 A 条残留是 persona.3 `d2d47c7` 的 hide 没上板（回滚/未回移）；
D 游戏恐龙悬空 9px、仙人掌悬空 8px 是 persona.2 自身缺陷，**persona.3 至今也没修**。
决策文档：`docs/tasks/abcd-views/03-report.md`。

## 版本与契约

| 仓 | HEAD | tag | release |
|---|---|---|---|
| esp32-voice-entry | `9329007`（+ 本收口提交） | `v0.1.2` @ `fbe5bd7` | https://github.com/yes999zc/esp32-voice-entry/releases/tag/v0.1.2 |
| xiaozhi-esp32 | `64d13ba`（工作树干净，**本阶段未提交任何代码**） | `v2.5.3-persona.3` @ `0a43f23` | https://github.com/yes999zc/xiaozhi-esp32/releases/tag/v2.5.3-persona.3 |

- **板上 app = release `v2.5.3-persona.2`**（tag `81b3b20`）：app 分区 0x20000，资产 2920928 B，
  sha256 `a67645c88da005ee48a913eb89d6cefca8786c6a0efbf71364eff7309e2eeab4`（`…eeab4`），md5 `7ad4b6f7…`。
- **身份已闭环（2026-10-29 22:43 verifier）**：下载 release 资产 →
  `esptool.py --port /dev/cu.usbmodem31301 --after hard_reset read_flash 0x20000 2920928 /tmp/board-app.bin`
  → 板上 sha256 = 资产 sha256，`cmp` **逐字节一致**。
  串口启动行 `Compile time: Oct 28 2026 23:36:05` 是该资产**自身的构建戳**（夜间构建、次日 09:41 提交），
  **不能用启动行推断 tag**。
- **回滚锚** = 上述 persona.2 release 资产。**本机没有它的副本**（`build/xiaozhi.bin` 已于 10-29 21:52
  被 persona.3 重编译覆盖为 `56d96d7d…`）；回滚前必须先从 GitHub release 重新下载并复核 sha256。
- D3 触摸修复 `64d13ba`（历史 md5 `20124ade…`）在 main 上、**不在板上**；persona.2 触摸实测正常（见「已完成」）。
- 服务端 `v0.1.2`：`/admin` 单页控制台、统一字体/按钮、480px 顶栏修复。
- 旧 tag 未移动：`v0.1.0`、`v0.1.1`、`v2.5.3-persona.1`、`v2.5.3-persona.2`。

## 已完成（含证据）

### C1 非 A 视图隐藏 A 条恐龙（2026-10-29 23:2x–23:37，**代码已交付、产物未刷机**）

- 分支：`05_Tools/xiaozhi-esp32` → `fix/persona2-hide-dino`，commit `2fd4a698af84710e2d0e567cc408243ec5608d03`
  （parent = tag `v2.5.3-persona.2` / `81b3b20`；**不基于 main**，未推 main、未 tag、未 release）。已 push 分支。
- 改动：`chd_esp32s3_box_board.cc` 的 `ApplyViewLayout` 里 `dino_root_` 一处 hunk（+7/−2）：
  `is_a` → `remove_flag(HIDDEN)` + `move_foreground`；否则 `add_flag(HIDDEN)`。
  与 `d2d47c7` 第 3 个 hunk 逐行等价，**未**取 include / ScreenClickCb / HandleTap；未动 ADinoTick / GameTick / 配置 / 字体 / 触摸 / mute。
- 评审 reviewer-d **PASS**；验证 verifier-3 **VERIFIED**（独立 worktree 重建 exit 0、0 error、
  sdkconfig 与主工作树逐字节相同、与交付物仅 68 字节差异 = 构建时间戳 + elf_sha256 + 尾部哈希；
  另重建 parent tag 得 2920928 B 与回滚锚同尺寸，确认 +16 B 只来自新增代码）。
- 产物：`02_Archive/esp32-firmware/c1-hide-dino/xiaozhi.bin`（2920944 B，sha256 `11b77dc2…37e3`，
  md5 `3172bbf1…393f`）+ 同目录 README（刷写只 `0x20000`、回读校验、回滚命令、未刷机声明）。
- 回滚锚：`02_Archive/esp32-firmware/v2.5.3-persona.2/xiaozhi.bin`（2920928 B，sha256 `a67645c8…eeab4`）+ README。
- **未刷机、未做真机确认**（按 9哥 要求等授权）；真机验收清单见任务卡 `task-6`。
- 已知残余风险：A 视图切回时 dino 最多 1 帧（≤80 ms）闪现，与 persona.3 同款行为。

### 本阶段：ABCD 四视图调研（2026-10-29 22:05–23:10）

- `task-1` **T1 真机取证** → `docs/tasks/abcd-views/01-repro-evidence.md`（325 行，sha256 `531188fe…fdc8`）
  + `docs/tasks/abcd-views/evidence/`：5 张 480×320 设备截图、`serial-persona2-2210.final.log`
  （3781 行 / 256134 B / sha256 `5307aef7…e336`，已冻结勿再追加）、服务端日志窗口、curl 回显、
  mute 变更记录、crops、4 个复现脚本。评审 reviewer-a **PASS**；verifier **VERIFIED**。
  复现命令：`POST /debug/mcp {"name":"self.screen.set_view","arguments":{"view":0..3}}`
  （Bearer = `~/.esp32-voice/control.token`）；截图走设备工具 `self.screen.snapshot` → `GET /debug/photo/<name>`。
- `task-2` **T2 代码归因** → `docs/tasks/abcd-views/02-code-arch.md`（458 行，R1..R8 表 + 三桶归属）。
  评审 reviewer-b **PASS**。关键实证：`d2d47c7 → 175056b → 0a43f23` 依序 `git apply` 到 persona.2 后
  板级文件 blob 恰好 = persona.3 的 `42fe3283…`（零冲突）；`64d13ba` 单独 → `de2852f4…`；
  `6a6697b+e5b2139` → `e54a7649…`；`e6b7c1b` → `335b7925…`。
- `task-3` **T3 根因报告 + 拆卡** → `docs/tasks/abcd-views/03-report.md`（480 行，sha256 `70274854…10e8`）。
  评审 reviewer-c（fresh）**PASS**；verifier-2 **VERIFIED**。
- 结论（TL;DR 见 `03-report.md` §0）：
  - 恐龙精灵 **9/9 编码自洽**（`stride==w`、`data_size==w*h`、初值个数 = w*h、取值仅 {0,255}）→ **不要重导资源**。
  - 恐龙/游戏配置块在 persona.2 / persona.3 / main **逐字节相同**（65 行）→「回滚才出现恐龙问题」只对 R1/R3 成立。
  - **A**：恐龙条正常，脚底裁 ~1.3px、仙人掌 ~2.1px（肉眼不可辨）；CJK 标题正常。
  - **B/C**：A 条恐龙（x26–54/y290–319）+ **冻结**仙人掌（x452–464/y295–319）残留 = R1（`d2d47c7` 未上板）；
    C 另有 debug 行被残留恐龙压住。仙人掌「冻结」是 `ADinoTick` 非 A 视图早退（门控），不是隐藏失败。
  - **D**：游戏正常（分数 00001→00165、8 条采样 5×28fps + 3×27fps、仙人掌一大一小轮换）；两个真缺陷：
    A 条叠进游戏区「两只恐龙」（R1）+ 游戏恐龙悬空 9px、仙人掌 8px（R4，三版本同款）。
    D 的 3 行日志底 143 < 游戏区顶 170，**不构成遮挡**。
- 三处口径修正（详见 `03-report.md` §1.1）：
  - **M1**：persona.2 **只有右下头像一个可点静音入口**（`mute_hit_` p2:1053 HIDDEN、`mute_button_` p2:1308-1310
    HIDDEN、D 视图头像也隐藏 p2:1445-1446）→ 9哥 说的「右上角不响应」是**顶栏没有可点对象**，不是触摸失灵。
  - **M2**：`175056b`（A 标题 CJK）在 persona.2 上**无可见效果**（被 `ApplyPhaseBFonts` p2:1313/1639 覆盖）。
  - **M3**：D 的 3 行日志是设计取舍，不是图层 bug。
- **触摸事实更正**：本次 persona.2 会话触摸正常——`tap -> ToggleChatState` 15 次、`pressed=1 points=1` 167 次、
  心跳 133 条全 `stale=0/ghost=0/forced=0`、`reason=stale|ghost-release|ghost lock` = 0；
  `Application: mute: toggle requested by UI` **6 次**（其中 4 次与 mute 变更毫秒级对应）。
  **旧记录的「幽灵点自锁」本次未复现**，属间歇（persona.2 仍含 `68f0f06` 的 HOLD 策略，未覆盖该路径）。
- 环境：开串口复位 1 次（22:06:57），verifier 闭环身份再复位 1 次（22:43）；**全程未刷机、未改代码**
  （固件仓 `git status` 空）。mute 采集期临时解除并已还原
  （现 `muted=true, since 2026-10-29T22:12:14, changed_by=http`）。

### 历史（本阶段之前，未变）

- persona.3（`0a43f23`）含：配网误触保护、非 A 视图隐藏 `dino_root_`（`d2d47c7`）、A 标题 CJK（`175056b`）、
  日志区点击穿透、D 游戏 `move_foreground`（`0a43f23`）；`e6b7c1b`（静音后唤醒恢复）在 persona.3 之后。
- 回滚原因：persona.3 + D3 之后真机出现「静音键两端 + 触摸激活都不响应」，根因定位为触摸点过滤器
  `68f0f06` 的 stale 恒 HOLD 自锁，D3 `64d13ba` 是修复（未上板）。
- **9哥 已确认**：回滚 persona.2 后静音键与静音后唤醒**可用**（2026-10-29 22:0x「可以了」）。

## 未完成 / 阻塞

- **C1 已实现并上板**（见上节）；C4 / C3 / C2a / C2b / C5 / C6 仍待开卡。
- D snapshot 成功率约 2/9（设备侧 HTTP 上传失败，非渲染问题）；需要 D 截图时建议间隔 ≥5 s 重试。
- R6（幽灵点自锁）没有复现路径，C6 只能作为条件卡；真要跟，需要能复现幽灵点的现场。
- C0 已完成：回滚锚已落盘 `02_Archive/esp32-firmware/v2.5.3-persona.2/`（sha256 `a67645c8…eeab4`，已核）。
- 遗留（未变）：D 翼龙只有单帧无扇翼动画；D 实测 25–28 fps 未达 30；launchd 下屏幕录制授权仍缺
  （桌面截图 `desktop capture failed`，不影响语音/媒体）。

## C1 真机验收（2026-10-29 23:48 – 2026-10-30 00:1x，**通过**）

- 板上已刷 **C1**（`02_Archive/esp32-firmware/c1-hide-dino/xiaozhi.bin`，sha256 `11b77dc2…37e3`，2920944 B；回读 cmp 一致）；boot 身份 `Compile time: Oct 29 2026 23:27:54` / `ELF ca03d59f1…`。
- 验收交付：`docs/tasks/abcd-views/c1-verify/SUMMARY.md`（sha256 `b3f5d7ca…c165`）+ 16 张截图 + 3× 底部条带 crop + 串口两段（`serial-c1-verify.log` 805 行 / `serial-c1-reboot.log` 578 行）。
- 判定：**#1 A、#2 B、#3 C、#4 D、#5 重启后 = PASS**（B/C/D 底部 `x18–56` 暗像素均为 0；C debug 行首字符可读；D 只剩游戏恐龙、分数 00019→00043）；**#6 回归 = PARTIAL**：右下头像静音 PASS（serial 439/480 ↔ service 1949/1950）、点按链路 PASS（tap→ToggleChatState ×3）、UI 无变化 PASS，**"触摸切视图" 未覆盖**（本次无真人滑动，串口无 `CHD_UI: view=`）。
- mute：基线 true(22:48:30) → 23:44:04 授权解除 → 采集 → **23:47:36 还原 true**（GET 回显 `muted=true since 23:47:36`，设备 serial 515/519 已同步）。
- 未重新刷机、未改代码；回滚锚 `v2.5.3-persona.2`（a67645c8…eeab4）未使用。
- 待办：无。9哥 已现场滑动确认「触摸切视图」（串口当时未挂，见 `c1-verify/SUMMARY.md` §8 的取证缺口说明），task-6 已 complete。

## C4 顶栏静音文字可点 + 18px 热区（2026-10-30 00:2x–00:3x，**代码已交付、产物未刷机**）

- 分支：`fix/persona2-mute-text`，commit `cad924f386d45a32f12bb2c0066668468d4c9783`，parent = C1 `2fd4a698`（**累计构建**）。
  已 push，未推 main、未 tag、未 release。
- 改动：`chd_esp32s3_box_board.cc` 一处 hunk **+5 行** —— `mute_text_` 加 `CLICKABLE` + `ext_click_area(18)` +
  `CLICKED → MuteButtonCb`（等价 `6a6697b` + `e5b2139`）；`MuteButtonCb` 本体一行未改；未带 D3/`d2d47c7` 其余 hunk。
- 评审 reviewer-e **PASS**（含 README 两处事实纠正）；验证 verifier-4 **VERIFIED**（独立 worktree 重建 exit 0、0 error，
  与交付物仅 68 B 差异 = 构建时间 + elf_sha256 + 尾部填充/哈希；C4 vs C1 = 精确 +32 B，shift +28 下 99.6% 逐字节相同；
  sdkconfig 与 deps.lock 均逐字节相同，零漂移）。
- 产物：`02_Archive/esp32-firmware/c4-mute-text/xiaozhi.bin`（2920976 B，sha256 `b69da00b…8c0f`，md5 `c844fa3a…`）+ README（只刷 0x20000、回读校验、两级回滚 C1/persona.2）。
- 预期行为：点顶栏「未静音/已静音」文字（名义热区 x282..408 / y−8..50，实际被父对象裁到 y0..43）→ `ToggleMute()`，
  服务端出现 `by=device`；日志区/脸部/头像行为不变。**未刷机、未真机确认**（验收清单见 `task-8`）。

## C3 D 视图落地像素（2026-10-30 00:3x–00:4x，**代码已交付、产物未刷机**）

- 分支：`fix/persona2-dino-ground`，commit `351945b41e6e8934bd2797c9886e74e502d37699`，parent = C4 `cad924f`
  （**累计 = persona.2 + C1 + C4 + C3**，一次刷写可验三张卡）。已 push，未推 main/tag/release。
- 改动：同一文件 `7 insertions(+) / 7 deletions(-)`，**7 处 / 9 个字面量**：dino `80→89`（成员初值 / 创建 / 落地夹紧两行）、
  cactus 创建 `92→100`、重生与碰撞两条三元 `large 77→85 : small 92→100`。无其它数字、无格式化噪音。
- 算术（reviewer-f 与 verifier-4 各自独立从 A8 数据算出，全 = **303**）：ground 170+127+6；dino 170+89+44；
  cactus small 170+100+33；large 170+85+48。旧值 294/295 → 悬空 9/8 成立。跳跃 `vy=-10` 相对基线，相对高度 55px 不变。
- 评审 reviewer-f **PASS**（唯一瑕疵是 README hunk 计数写 4、实为 5，已由 Lead 改正）；验证 verifier-4 **VERIFIED**
  （独立重建 exit 0、0 error；与交付物 67 B 差异 = 时间戳/elf_sha/尾部哈希；C3 vs C4 = +16 B（净 12 B 代码 + 4 B 对齐填充），
  shift +12 下逐块匹配 0.99–1.00，确认为常量改动的结果；sdkconfig/deps.lock 零漂移）。
- 产物：`02_Archive/esp32-firmware/c3-dino-ground/xiaozhi.bin`（2920992 B，sha256 `2471048e…98b3`，md5 `1e572003…`）
  + README（只刷 0x20000、回读校验、三级回滚 C4/C1/persona.2）。
- **未刷机、未真机确认**；操作单一页纸：`docs/tasks/abcd-views/MORNING-2026-10-30.md`；合并验收卡 = `task-8`。
- **2026-10-30 00:5x 已刷（Lead 亲手）**：`write_flash 0x20000 c3-dino-ground/xiaozhi.bin` → `Hash of data verified.`；
  `read_flash 0x20000 2920992` 回读 sha256 = `2471048e…98b3`，与产物 **cmp 逐字节一致**；只写 app，NVS/Wi-Fi 保留。
  板上现为 **C1+C4+C3**；`task-8` 验收进行中（TTS 不可用，改用 9哥 手指点屏幕开 WS / 触发点击）。
- **设备截图客观复核（00:57–00:59，证据在 `docs/tasks/abcd-views/c3c4-verify/`）**：
  - B 底部 `x18..56` 暗像素 **= 0**（无 A 条残留）；C 8 行日志 + debug 行 `up … A 17529/D 18` 首字符可读、无底部条带；
  - **D：地面线 y=303（整行 480 暗像素）；游戏恐龙墨迹底 = 303、仙人掌墨迹底 = 303**（改前 294/295）→ 悬空 9/8px 已消除；
  - A 条仍在（恐龙 x26–54 / y290–319），仙人掌 2 s 内 x382→137（在动）。
  - 注：`set_view=2` 曾返回 500，是 Lead 自己 curl 的 JSON 引号写坏（`Extra data: line 1 column 12`），非固件问题，重发即正常。

## C4 真机结论：顶栏文字「够不到」（2026-10-30 01:0x）

- 真机实测（9哥 手点，串口 `/tmp/touch-cal.log` + `c3c4-verify/`）：瞄准视觉上的「未静音」(y≈25)，
  固件收到 **y=49~57**（偏差 25~30px，x 基本正确）；连点 6 次全部 `tap -> ToggleChatState`，**没有一次** `mute: toggle requested by UI`。
- 根因（代码级，不是 C4 写错）：`ui_bar_` 高仅 44，LVGL 只在该点落在**父对象 coords 内**才检索子对象
  （`lv_indev.c:631-646`）→ 顶栏内任何热区（含 `ext_click_area`）都被裁在 y0..43，手指落点 y≈50 永远打不中。
  触摸映射本身是 swap + `Y = 319 - raw_x`（board.cc 2790-2850），无常数补偿。
- 结论：C4 那 5 行**保留**（文字本身可点，双保险），但要能用必须改成**屏幕层热区** → 已开卡 `task-10`（C4b，
  分支 `fix/persona2-mute-hotspot`，基线 C3；透明热点 x280..395 / y0..64，`CLICKED → MuteButtonCb`）。
- 顺带澄清：9哥 看到的「在线/离线 来回跳」是他点屏幕切对话的既有功能 + 设备 2s 一次的 OTA/静音 HTTP 轮询，
  **不是崩溃**（串口无 panic/rst；`free sram 15–30K`）。设为 `muted=true` 后 20s 内零新连接，抖动停止。

## 2026-10-30 01:3x–01:5x（9哥 睡觉，授权刷机 + TTS）

- **已刷 C4c 并回读校验**：`write_flash 0x20000 zone-taps/xiaozhi.bin` → `Hash of data verified.`；
  `read_flash 0x20000 2921264` sha256 = `63c9f7e5…28de4`，与产物 **cmp 逐字节一致**。板上现为 **C1+C4+C3+C4c**（仅刷 app，NVS/Wi-Fi 保留）。
- **本机服务事故与修复**：期间 `/tmp/esp32-voice-service.log` 反复报
  `OSError: [Errno 48] ... 4411 address already in use`，一个孤儿 `python3.1` 进程占着 4411、launchd 启动的新实例不断失败；
  之前观察到的「设备每 2s 连一次 WS 又立刻断」是这个坏服务状态造成的，**不是固件问题**。
  处理：`launchctl bootout` → `pkill Esp32VoiceService` → kill 占端口的 python → `launchctl bootstrap`。
  现在：单实例 `Esp32VoiceService`(81354) + `python3.1`(81357)，`/admin` 200，20s 内零重连。
- **TTS 唤醒失败（已尝试）**：把默认输出切到 `2K USB Camera-Audio`（音量 55 / 95）与 Mac Studio 扬声器（70），
  各播「你好小智」3 次，设备均未建 WS（`/debug/mcp` 一直 `sent:0`，`[conn]` 计数不变）。
  本轮无法远程拉会话 → **设备端点击/截图验收未完成**。另测到 Wi-Fi RTT 抖动很大（100–766ms），可能与此有关。
- **release 未发布**：`v2.5.3-persona.4` 的 tag/说明/产物与哈希已备好，但"能用了"缺 9哥 手指确认（左/右分区、品牌区轮换、D 跳跃），
  故按纪律**不发布**。发布脚本与命令见本节下方的「release 待发」。
- 状态还原：`muted=true`（01:42:11），默认音频输出已复原为 Mac Studio 扬声器，系统音量 100。

### release 已发布（pre-release，2026-10-30 01:45）
**https://github.com/yes999zc/xiaozhi-esp32/releases/tag/v2.5.3-persona.4** —— 标了 `--prerelease`，标题写明
"ABCD UI fixes + tap zones"，notes 里如实写了「左右分区/品牌区点击尚未真机点按确认」。
tag `v2.5.3-persona.4` = `832d2295` → 指向 `bbf5b20`；资产 `xiaozhi.bin`（2921264 B）+ `SHA256SUMS.txt`。
撤销：`gh release delete v2.5.3-persona.4 --repo yes999zc/xiaozhi-esp32 --cleanup-tag`（真机确认后再发正式版即去掉 pre-release）。

| 项 | 值 |
|---|---|
| tag | `v2.5.3-persona.4`（annotated，指向 `fix/persona2-zone-taps` @ `bbf5b20`） |
| 资产 | `xiaozhi.bin`（2921264 B，sha256 `63c9f7e5…28de4`，md5 `ce6c8baa…`）+ `SHA256SUMS.txt` |
| 内容 | persona.2 + C1（非 A 视图隐藏 A 条）+ C4（顶栏静音文字可点）+ C3（D 恐龙/仙人掌落地）+ C4c（左/右分区点击，D 例外） |
| 刷写 | `write_flash 0x20000 xiaozhi.bin`（只写 app；回读 `read_flash 0x20000 2921264` → `63c9f7e5…28de4`） |

## CI 红色清理（2026-10-30 02:2x 起，夜间只跑 host 测试 + git，不刷机不出声）

三张卡（Dev Team，reviewer PASS + verifier VERIFIED 才 complete）：

| 卡 | 仓库 | 内容 | 状态 |
|---|---|---|---|
| `task-12` A | esp32-voice-entry | privacy-scan 清红：4 个串口原始日志 `git rm --cached`（本地保留）+ `.gitignore docs/tasks/**/serial-*.log`；其余 tracked 文件 IP → `<nas-ip>/<device-ip>` | **completed**（reviewer-b PASS + verifier-2 VERIFIED；run [40930381600](https://github.com/yes999zc/esp32-voice-entry/actions/runs/40930381600) / [40930506280](https://github.com/yes999zc/esp32-voice-entry/actions/runs/40930506280) 双绿） |
| `task-13` B | xiaozhi-esp32 | Build Boards 红：`startup_wake_word_hint.cc:130 'strcasecmp' not declared`（host 桩切自 `main/application.cc`）→ 修源头补 `<strings.h>` | in_progress（impl-c1；本地已改 `application.cc` + `test_startup_wake_word_hint.py`） |
| `task-14` C | xiaozhi-esp32 | persona.4 分支 MCP host tests 红（run 40924176788）：本地拿 `g++` 真实 stderr 再修，并收敛 `requires C++23/cJSON/mbedTLS headers` 的 skip 条件（CI 不 skip） | blocked_by task-13 |

### A 落地事实（留存）
- commit `c9c23a6`：14 文件 = `.gitignore`(+3) + 4 个日志 `rm --cached` + 8 个文档脱敏 **77 处**（全是 NAS 与设备的局域网地址，见 `<nas-ip>` / `<device-ip>`；
  SSID 只存在于已 untrack 的日志里、未做替换——「IP/SSID 77 处」措辞略宽，实际是 77 处 IP）。
- 4 个日志本地保留：36588 / 53007 / 256134 / 256134 B；`.final.log` 本地 sha256 仍 `5307aef7…e336`，文档登记 sha256/行号未改。
- 遗留：git **历史**仍含 IP/SSID 与 3 个原始日志 blob（彻底清需另开 `filter-repo` + force-push 卡）；本地 4 个日志是明文（`.gitignore` 只防再入库）。

约束：不 force-push、不改历史；证据结论/行号/sha256 保留；夜间禁 TTS/唤醒/刷机。
验收：三条 workflow 在 **main 与 persona.4 分支**都绿，回贴 3 个 run 链接。

## 下一步（9哥 已定顺序）

0. **交互模型改为「左右分区」**（9哥 2026-10-30 01:1x 定）：
   左半屏（x0–239，整屏高）点击 = 在线/离线（`ToggleChatState`）；右半屏（x240–479）点击 = 静音/不静音（`MuteButtonCb`）；
   **D 视图两个分区自动隐藏**，点=跳（游戏不受影响）。实现见 `task-11`（分支 `fix/persona2-zone-taps`，基线 C3）。
   9哥 已确认两个副作用可接受：① 右半区包含头像与脸 —— 脸本来就是静态图、头像本来也是点它切静音；
   ② 全屏媒体/字幕「我也不碰它」。
   C4b 小热区（`fix/persona2-mute-hotspot` @ `c9bef22`）作废，仅留分支备选，不上板。
- **C4c 已实现（未刷机）**：分支 `fix/persona2-zone-taps`，**当前 HEAD `bbf5b20`**（首版 `7582c15` 已废弃，勿刷）；
  基线 C3 `351945b`，唯一文件 `+34/−0`。
  产物 `02_Archive/esp32-firmware/zone-taps/xiaozhi.bin`（2921264 B，sha256 `63c9f7e5…28de4`，md5 `ce6c8baa…`）。
  几何：**左区 x0..239 / y44..319**（让出 44px 顶栏，保住品牌区 A→B→C→D 轮换）→ 切对话；
  **右区 x240..479 / y0..319**（含顶栏右侧）→ 切静音；D 视图两区隐藏（点=跳）。
  闸门：**reviewer-e PASS**（几何/命中链/z 序/D 例外/guard/产物/回滚/卫生全过；README recipe 已改指 `bbf5b20`）；
  verifier-4 已对首版 VERIFIED，正在按新 recipe 对 `bbf5b20` 做增量重建比对 `63c9f7e5…28de4`。
- **事实更正（评审确认）**：本固件**没有「滑动切视图」**（`gesture_event_cb` 的 LEFT/RIGHT 是空块）；
  触摸切视图的唯一入口是左上品牌区（`HermesViewCb`）。`face_panel_` 在 Phase B 无条件隐藏，脸部不显示，
  C4c 的分区对脸无影响（README 已改正早期的错误取舍）。
- **待 9哥 拍板的副作用**：左半区覆盖了 Hermes 品牌区（x0..184 / y0..43，原 `HermesViewCb` 点一下轮换 A→B→C→D）
  → **点 logo 不再能轮换视图/进 D**（滑动切视图仍有效，手势走 screen 不受热区影响）。
  选项：A) 把品牌区从左区挖掉（1 行，保住老习惯，Lead 建议）；B) 保持整屏两半，进 D 靠滑动。
- 其余取舍（9哥 已口头接受）：右半区点击一律静音（脸/头像都算）；全屏媒体不常用。

0. **早上一次刷写三合一**（`c3-dino-ground` 产物已含 C1+C4+C3）→ 执行 `task-8` 的 A/B/C 共 7 条验收
   （A: 顶栏文字可点 + ±18px；B: D 恐龙/仙人掌贴地、跳跃手感不变；C: C1 四条回归 + 头像 + 重启后成立）。
   操作步骤与回滚阶梯见 `docs/tasks/abcd-views/MORNING-2026-10-30.md`。
1. **C2a / C2b（可选，需决策）**：C2a `0a43f23` z-order 防御（9 行，依赖 C1；C1 之后 D 已可见，价值不大 → 建议不做）；
   C2b D 视图那 3 行日志去留（`p2:1382` + `p2:1803-1805`）。
2. **C5 `e6b7c1b` 唤醒恢复**：单独决策（唯一改 mute 唤醒语义的改动）。
   **C6 `64d13ba` 触摸**：只在幽灵点自锁复现时开卡（本次未复现）。
3. 每个修复卡都沿用这个分支模式：**独立 worktree + persona.2 基线 + 单类变更 + 独立评审/验证 + app-only 产物 + 不刷机直到授权**。

## 禁止项（本阶段已遵守，下一阶段继续）

- 刷机**只写 app `0x20000`**，**不要写 `0x0`**（会清 NVS / Wi-Fi）；回滚锚 = persona.2 release 资产。
- 调研/文档卡不改固件代码；实现卡只改 `05_Tools/xiaozhi-esp32`，**不改 `01_Code/projects/esp32-voice-entry/src`**（只读）。
- 不动触摸过滤器（`64d13ba` 在 main 未上板；除非 C6 立项）；不动 mute 语义与服务端静音真相。
- 不重导恐龙资源、不改 `main/ui/chrome_dino_sprites.h`（编码已证明自洽）；不删既有测试当绿。
- 一张修复卡只带一类变更；未过 reviewer PASS + verifier VERIFIED 不得标 complete。

## 本机常驻服务

- app：`/Applications/Esp32VoiceService.app`
- plist：`~/Library/LaunchAgents/com.bakey.esp32-voice.plist`（`RunAtLoad` + `KeepAlive`）
- 日志：`/tmp/esp32-voice-service.log`
- 运维：重启 `launchctl kickstart -k gui/$(id -u)/com.bakey.esp32-voice`；停止 `launchctl bootout gui/$(id -u)/com.bakey.esp32-voice`
- `/admin`：`http://<host>:4411/admin`，token `~/.esp32-voice/control.token`（只存浏览器 localStorage）

## 关键文件

- `02_Archive/esp32-firmware/c1-hide-dino/` — **C1 app-only 产物**（`xiaozhi.bin` sha256 `11b77dc2…37e3`）+ 刷写/回滚说明
- `02_Archive/esp32-firmware/v2.5.3-persona.2/` — **回滚锚**（`xiaozhi.bin` sha256 `a67645c8…eeab4`）+ 回滚说明
- `docs/tasks/abcd-views/03-report.md` — 决策主文档（TL;DR / 速查表 / 四视图 / C0–C6 拆卡）
- `docs/tasks/abcd-views/02-code-arch.md` — R1..R8 缺陷表、三桶归属、cherry-pick 实证
- `docs/tasks/abcd-views/01-repro-evidence.md` — 真机证据（每视图截图 + 实测坐标 + 串口/服务端行号）
- `docs/tasks/abcd-views/evidence/` — 原始证据（**`serial-persona2-2210.final.log` 为准，勿再追加**）
- `05_Tools/xiaozhi-esp32/main/boards/chd/chd-esp32s3-box/chd_esp32s3_box_board.cc` —
  `ApplyViewLayout`（p2:1368+）、`dino_root_`（p2:1180-1200）、`game_view_`（p2:1202-1243）、
  `ADinoTick`（p2:1761+）、`GameTick`（p2:1494-1501）
- `05_Tools/xiaozhi-esp32/main/ui/chrome_dino_sprites.h` — 9 个 A8 sprite（编码已验，勿动）

> 行号约定：固件行号一律引 **persona.2 tag 自己的行号**（`p2:`）；仅在对照修复时引 `main:`。
> 串口行号用 `grep -n` / `sed` 取（`final.log` 第 133 行有孤立 CR，Python `splitlines()` 会让其后行号 +1）。

## 隐私清理（2026-10-30）

- privacy-scan 已转绿：4 个原始串口日志改为**本地未跟踪**（`.gitignore: docs/tasks/**/serial-*.log`，本地文件保留），其余 8 个 tracked 文档共 **77 处** LAN IP/SSID 脱敏（`<nas-ip>` / `<device-ip>` / `<gateway-ip>` / `<wifi-ssid>`）。
- commit `c9c23a6`（普通 push `69b8105..c9c23a6`，无 force）；run **40930381600 success**：https://github.com/yes999zc/esp32-voice-entry/actions/runs/40930381600
- 证据结论、sha256、行号未改；仅在 `01-repro-evidence.md`、`02-code-arch.md`、`c1-verify/SUMMARY.md` 末尾补「本地未跟踪」说明。
- 风险：git 历史 commit 仍含 IP/SSID（未改写历史）；本地 4 个 serial 日志为明文，已被 .gitignore 拦住，勿再 add。

## 新会话第一条（模板）

```
读 01_Code/projects/esp32-voice-entry/docs/HANDOFF.md（ABCD 四视图调研已收口）：
- 先核对：launchctl 服务 running、/admin 200、
  `curl -H "Authorization: Bearer $(cat ~/.esp32-voice/control.token)" http://127.0.0.1:4411/debug/mute` 能返回；
- 板上 app = release v2.5.3-persona.2（sha256 a67645c8…eeab4，已 read_flash + cmp 证明）；main = 64d13ba（D3 未上板）；
- 读 docs/tasks/abcd-views/03-report.md §0 / §1.2 / §4，再按「下一步」开卡；
  刷机只写 app 0x20000，**不要写 0x0**；串口行号用 grep -n，固件行号引 persona.2 tag。
```

本阶段已收口，可直接从「下一步」接着做。

## Bridge 交接（2026-10-30 03:0x 更新，覆盖 03:2x 的旧块）

- **仓库/发布**：`v2.5.3-persona.4` 已发 **pre-release**（tag `832d2295` → 分支 `fix/persona2-zone-taps` @ `bbf5b20`）。
- **板上固件**：已是 **persona.4**（persona.2 + C1 + C4 + C3 + C4c），02:0x 亲手刷写并回读校验
  （sha256 `63c9f7e5…28de4`，cmp 逐字节一致）；当前 `muted=true`。
- **CI 三红已清（本轮）**：
  1. `esp32-voice-entry` privacy-scan：**绿**（run 40930381600 / 40930506280 / 40935217417）。raw 串口日志已转本地未跟踪，
     其余文档 IP 换占位符；历史仍含旧值（要彻底清需另开 filter-repo 卡）。
  2. `xiaozhi-esp32` Build Boards：**修好的是「Test build tooling」那一步**（原红因 `strcasecmp`），ci 分支 run 40934910762 里该步已 **success**；
     ⚠️ 更正：main 的 run 40932405949 是 **skipped**（变更选择没命中任何板，矩阵没真跑），不能算「main 绿」；`ca6eb8c` 与分支 `efcfe80` 曾红于缺 `<strings.h>`，
     已 cherry-pick 到分支（`9b22121`）。分支构建（`ci/persona4-verify` = 9b22121）连跑 3 次仍红，且**红点与代码无关**：
     18/30 个板 job 全在 `Build current variant` 的 `idf.py reconfigure` 处报
     `ERROR: File .component_hash or CHECKSUMS.json for component "78/esp-wifi-connect" …`，
     失败板里包含 `m5stack-atom-echos3r` / `bread-compact-wifi` / `esp-hi` 等与本项目无关的板 —— 属 CI 侧组件注册表/缓存问题，
     同一时刻 main 的同类构建是绿的。**结论：分支「能编」目前改用本地 IDF 6.1 构建作证据**（顺带产出 merged 镜像），不阻塞 doc 卡。
- **分支本地构建已验（2026-10-30 03:0x，硬证据）**：在 `/tmp/xz-c`（detached `9b22121`，seed 主工作树 `managed_components` +
  `dependencies.lock` + `sdkconfig`）执行 `python3 scripts/build.py chd/chd-esp32s3-box --name chd-esp32s3-box-lcd35 --language zh-CN`
  → **exit 0**，产出 `build/xiaozhi.bin` **2921264 B**（与 release 的 persona.4 app 同尺寸）与 `build/merged-binary.bin`
  **10164189 B**（整包，可 `0x0`，会清 NVS/Wi-Fi）。这同时是下一张「factory 全量镜像」卡的现成输入。
  3. `xiaozhi-esp32` MCP host tests：**两个 ref 都绿**（main d5f70b3 / 分支 efcfe80）。根因是 host 桩缺
     `Application::OnMuteEndpoint`，并收敛为 `MCP_REQUIRE_TOOLCHAIN=1` 时 CI 不 skip。
- **文档卡**：`docs/quickstart-single-board.md`（新人单板部署）+ README 资产说明已修正（commit `f5e2806`），等 reviewer 复核。
- **待白天**：真机点按确认左/右分区与品牌区轮换；分支 Build Boards 若仍红则用本地 IDF 6.1 编一次作为分支可编证据（顺带产出 merged 镜像）。

### doc 卡已收口（2026-10-30 03:1x）
- `docs/quickstart-single-board.md`（新人单板部署，四段 + 5 条自证验收 + 已知缺口）+ `README.md` 中英两节修正，
  commit `f5e2806` → `c28fde6`（按 tag 限定 release 资产 / OTA 占位 / 板型列表 / TTS 行号）→ `a80b51a`（p2/p3 app 尺寸拆行 + 章节标题不再自相矛盾）。
- 闸门：**reviewer-b 两轮 CHANGES 后 PASS**（第一轮推翻了我「release 只有 app-only」的错误前提——persona.2/3 实际带
  `merged-binary.bin` 10164189 B 整包；以及 bin 里是未展开的 `${XIAOZHI_OTA_BASE}` 占位、无内网 IP）。
- 隐私：privacy-scan run 40937083544 success（head `a80b51a`）。
- 评审非阻塞备注：`:101` 的 `2921264 B` 是 `/tmp/xz-c` 那次构建的值，主仓 `build/xiaozhi.bin` 当前是 2921568 B（更早一次构建）——
  读者不要用尺寸判断构建成功；如需可加一句注明，不影响验收。

### 待开卡（CI 收件箱继续红的真源头）
- `xiaozhi-esp32` Build Boards 的板级矩阵在 `idf.py reconfigure` 处对所有板报
  `ERROR: File .component_hash or CHECKSUMS.json for component "78/esp-wifi-connect" …`（含与本项目无关的板）。
  需要一张卡查 `main/idf_component.yml` 的版本 pin、`managed_components` 校验文件与注册表侧产物，决定是 pin 版本、加 `CHECKSUMS.json` 还是等上游修。

---

## Factory 镜像（2026-10-30）

构建点：`05_Tools/xiaozhi-esp32` 分支 `fix/persona2-zone-taps`，commit **`9b22121`**；
变体 `chd/chd-esp32s3-box --name chd-esp32s3-box-lcd35 --language zh-CN`；ESP-IDF v6.1（esptool 5.6.0）；
构建工作树 `/private/tmp/xz-c`（tracked 源文件零改动）。

### 镜像与指纹（实测）

| 版本 | 文件 | 字节 | sha256 | 编入的 OTA 地址 |
|---|---|---|---|---|
| A 公开 | `merged-binary.bin` | 10164189 | `38805dbe70a9dc944b851e9686139a23de24e0ca23142c0f6048648f5a1006bb` | `http://rui-ota.invalid:4411/xiaozhi/ota/`（占位） |
| A 公开 | `xiaozhi.bin` | 2921280 | `9726479ec119141831a2329ca45249ce14e1de22d4ade13654eb2ce69a286e3f` | 同上（未上传，见下） |
| B 自用 | `merged-binary.bin` | 10164189 | `147cbec87285be0006a265c1ded295e656ae9df94d2a666ed2dec39b553723a3` | `http://<server-ip>:4411/xiaozhi/ota/` |
| B 自用 | `xiaozhi.bin` | 2921264 | `292c14c8596c618496eac95a74dacd2ae361b28f5a4f4dc3f8327101316b785a` | 同上 |

自用版（B）只落本地归档：`02_Archive/esp32-firmware/factory-20261030/`（含 README，**不入 git、不上传**）。

### ⚠️ 本分支的构建缺陷（重要，下张卡修）

`[已核]` `scripts/build.py` 的 `_expand_ota_base()`（`:412-415`）只在 `--list-boards`/option 路径被调用
（`:509`、`:977`）；真正构建用未展开的 `sdkconfig_append`（`:1577-1596`），ESP-IDF Kconfig 也不展开
`${VAR}`（实测：`export XIAOZHI_OTA_BASE=…` + `idf.py reconfigure` 后 `sdkconfig` 仍是字面量）。
→ 直接跑 `build.py` 编出的镜像里是**未展开的 `${XIAOZHI_OTA_BASE}/xiaozhi/ota/`**，OTA 必失败。
本次 A/B 都是「先让 build.py 生成 `build/xiaozhi-build.sdkconfig.defaults`，把 `CONFIG_OTA_URL=` 改成展开值，
`idf.py fullclean` 后重新写回 fragment、`rm sdkconfig`、`reconfigure` + `build` + `merge-bin`」得到的；
每次构建后都用 `grep '^CONFIG_OTA_URL' sdkconfig`、`grep CONFIG_OTA_URL build/config/sdkconfig.h`、
`strings -a … | grep -c rui-ota.invalid` 断言过。**一行修法**：`scripts/build.py:1577` 换成
`_expand_ota_base(build.get("sdkconfig_append", []))`。

### offset 表（`partitions/v2/16m.csv`，从 A merged 的 `0x8000` 解出后逐项对账）

| 区 | offset | size | 在整包里 |
|---|---|---|---|
| bootloader | `0x0` | 0x8000 | ✅ |
| partition-table | `0x8000` | 0x1000 | ✅ |
| nvs | `0x9000` | `0x4000` | ⚠️ 区间存在但全 `0xFF`（实测非 `0xFF` 字节 = 0）→ 烧 `0x0` 必清 NVS |
| otadata | `0xd000` | `0x2000` | ✅ |
| phy_init | `0xf000` | `0x1000` | ❌ 空 |
| ota_0 | `0x20000` | `0x3f0000` | ✅ app |
| ota_1 | `0x410000` | `0x3f0000` | ❌ 空 |
| assets | `0x800000` | 8M | ✅（`generated_assets.bin` 1775581 B） |

整包 10164189 B = `0x9B17DD` = `0x800000` + assets 长度。其它校验：`dd` 从 `0x20000` 取 app 长度后
`cmp` 与 `xiaozhi.bin` **exit 0**；`esptool image_info` 报 `Detected image type: ESP32-S3`、
bootloader/app checksum 与 validation hash 均 valid。

### Release（未动 tag、未删/改旧资产）

- tag `v2.5.3-persona.4`（pre-release）新增资产：
  `https://github.com/yes999zc/xiaozhi-esp32/releases/download/v2.5.3-persona.4/merged-binary.bin`（10164189 B）
- `SHA256SUMS.txt` 用 `--clobber` 覆盖为两行（162 B）：
  `38805dbe…006bb  merged-binary.bin` + `63c9f7e5…4728de4  xiaozhi.bin`。
- app-only 资产 `xiaozhi.bin`（2921264 B，sha `63c9f7e5…`）**保持原样没换**：它里面是未展开的字面量占位，
  只烧它 OTA 会失败 → 发布说明里已写明必须配 NVS 或重编（A 的新 app 2921280 B 只在 /tmp，没上传）。
- body 只在原文后**追加**「Factory image (2026-10-30)」一节（原 1540 B 前缀逐字保留）。

### 白天要做的（真机，未验证）

1. `0x0` 刷 A 整包（或 B 自用整包）→ 会清 NVS → 设备自动进 SoftAP 配网 → 手机连 `Xiaozhi-XXXX`
   → `http://192.168.4.1/` 填 Wi-Fi → 确认设备 OTA 打到目标地址。
2. 记录 `idf.py -p <port> monitor` 里首次启动 `nvs_flash_init` 建表、以及 OTA 请求行（作为 `0x0` 刷写的真机证据）。

### NVS 改写两条路的可用性

- **`scripts/make_nvs_ota.py`**：`[已核]` 实跑 `--url http://<server-ip>:4411` → `/tmp/nvs-ota.bin`
  16384 B、sha256 `63b1b5259b4eb3d186cec15c48c6fa33eaa9b8032c3ed4b021e9439906547905`；
  镜像里存的完整值是 `http://<server-ip>:4411/xiaozhi/ota/`（`strings` 可见 `wifi`/`ota_url`/该 URL，
  页头 `fe ff ff ff`）。规范化已核：`--url <base>` 与 `--url <base>/xiaozhi/ota/` 两次输入
  生成的镜像 **`cmp` exit 0（字节相同、同一 sha256）**——固件把该值当完整端点用（`main/ota.cc:56-62` 不拼路径），
  服务端只注册 `/xiaozhi/ota/`，所以旧行为（只存 base）会 404，已修。
  **刷 `0x9000` 后设备是否真按该地址 OTA：`[未验证]`**（本卡不刷机）。
- **配网高级页 `/advanced` 写 `ota_url`**：`[源码已核]`（`wifi_configuration_ap.cc:558` 路由、
  `:599-610` `nvs_open("wifi")` + `nvs_set_str("ota_url")`；`main/ota.cc:56-62` 运行期优先读 NVS），
  **端到端 `[未验证]`**。

## 安全事件：privacy-scan 工作流本身在公开仓库里泄漏了要保护的字面量（2026-10-30 08:0x 已止漏）

- **事实**：`.github/workflows/privacy-scan.yml` 的正则里硬编码了真实家庭 SSID、账号/口令串与设备序列号前缀，
  而两个仓库都是 public ⇒ **扫描器把它要保护的字符串公开发布了**（`':!.github/...'` 只让自检不报自己，
  但文件内容对全网可见）。首次进入：`a9b6975` / `6676d12`，均为 **2026-10-28 23:38**，暴露约 32 小时。
- **已修**（`08b05dc` esp32-voice-entry / `e9537b0` xiaozhi-esp32，两仓 privacy-scan 均 success）：
  字面量移入仓库 secret `PRIVACY_TERMS`（值为 <家庭SSID>|<账号串>[|<序列号前缀>]，不在任何 tracked 文件里），工作流只保留通用模式
  `192\.168\.x`；同时给扫描加例外 `192.168.4.1`（ESP32 软 AP 固定网关，文档必须给出，非用户网络数据）。
- **仍是敞口**：git 历史与已 clone 的副本里字面量依旧存在；只改工作流收不回来。
  ⇒ 处置口径：**轮换一次 Wi-Fi 密码 / 该串在别处复用过的账号**；不做历史改写（会毁 tag 与所有 clone，
  且已公开索引，改写收益低）。
- **规则**（写给以后）：任何"检测敏感串"的脚本，其模式里 **不许出现敏感串本身**；要用 secret/环境变量注入，
  并在 PR 里写明"本文件不含真实值"。

## 真机语音链路收口（2026-10-30 白天）

两仓均已按"删除重建"处理：`esp32-voice-entry` HEAD 为单根提交 `365e340` + 本轮修复提交；
`xiaozhi-esp32` HEAD 为单根提交 `3f95a4b`；本地旧 branch/tag/stale remote refs 全部删除，
`git rev-list --all` = 1；旧历史只留在 `02_Archive/repo-backups-20261030/*.bundle`（600，永不推送）。
重建时曾误把 `build-chd/`（含内网 OTA 地址）收进第一个提交，privacy-scan 当场抓红，已 `--amend` 覆盖。

### 服务端三处修复（`src/session.py` / `src/netguard.py` / `src/server.py`）

| 症状 | 根因（一句话） | 修复 | 验证 |
|---|---|---|---|
| 多实例抢 4411 → Traceback 循环 | 失败方把 `OSError(EADDRINUSE)` 抛成 traceback，launchd KeepAlive 每 10s 重拉 | 新增 `src/netguard.py`：起服务前探测两个端口，被占则打印单行 `[fatal] port N already in use` + exit 1；bind 竞态同样单行退出（`server.py:33-37/101-104`） | 真机环境实测第二实例：`rc=1`、单行 fatal、无 Traceback、fatal 前无 `[init]`；空闲端口可正常 `[ready]` |
| 唤醒词变体被当命令 | `strip_wake` 只做字面前缀匹配，ASR 的 `小石/小日/郝小智/好小时/高小日/小治` 落到 `_valid_text` 后进 LLM | 正规化（NFKC+去标点+小写）+ 变体表 + 同音尾词正则 `[你/好/郝/高]?[小/晓][智志石时识日纸只制子治]`；短段 <0.8s 且相似度 ≥0.60（≥3 字）也判 wake-only | `tests/test_wake_variants.py` 表驱动（5 个指定变体 + 3 个真机 ASR 输出 + 反例）；`fake_device` 回放 5 个变体 → 全部 `wake-only, no turn`、TTS 帧 0 |
| 静音开/关后 listen 状态错乱 | mute 切换时设备发的 abort 爆发在"muted 且无 turn 无 speaking"时是空转，却会 cancel 在飞的 turn | muted 且 idle 时忽略 abort（只记日志）；真 abort（speaking / turn 在飞）仍走 `_interrupt()`；mute 关闭首帧重置 session 计数 | `tests/test_mute_abort.py`；真机 + fake_device：静音时发问无轮次，解除后 3 轮 `[turn] done`（带间隔，避免 barge-in 干扰） |

**已知限制（`[未验证]`/未修）**：`VAD` 缓冲在 mute 期间不清，跨静音的首段可能带 mute 前音频（仅注释更正，
行为修复留给后续卡）；纯扬声器回放时 ASR 仍可能把整句听成 `好小我想你` 这类碎片，字符表无法覆盖，
现场偶发一次"答非所问"，未计入本轮验收。

### 固件与 A 视图恐龙

- 代码层面 A 视图底部恐龙条是**正常**的：`dino_root_` 建在 `(0,273) 480×47`，`ApplyViewLayout` 的 `is_a`
  分支 `remove_flag(HIDDEN)` + `move_foreground`，`ADinoTick` 每 80ms 再确认；四类隐藏点（非 A / media /
  speaking / subtitle）都是瞬时门。`git diff` 显示该文件与设备上"恐龙可见"的旧树一致。
- **结论：现场"恐龙消失"是板上跑旧镜像所致**，不是当前代码缺陷。刷本轮 app 后，A 视图截图
  （`snapshot-20261030-091034.jpg`，MCP `self.screen.snapshot` → `/debug/upload`）左下恐龙 + 仙人掌可见。
- 因此**没有为恐龙改固件代码**（不制造假修复）。A 视图初始状态稳定：`phase_b_view_` 默认 `kA`、无 NVS 持久化。

### 固件产物（commit `3f95a4b`，ESP-IDF v6.1，变体 `chd-esp32s3-box-lcd35`）

| 产物 | 字节 | sha256 | 用途 |
|---|---|---|---|
| 公开 merged | 10,164,189 | `ecb0c32c1179e70c07d6f27679219e8e01861faf7ff6d04ca4f80f7255efeff2` | `0x0` 整包 |
| 公开 app | 2,921,568 | `c5064d8a3d6c25cf80ee29fffa275a6fb55189f263356d9543fb47beb083a195` | `0x20000` |
| 自用 merged | 10,164,189 | `22a4d4924ed3ab6e41a9133fb718c7a6f1c0d8f4fc13f8841a132773f7592d8a` | 归档，不发布 |
| 自用 app（已刷板） | 2,921,568 | `038bbb0335a54ba395c043a4d0d6254e8fdabc4b9cca68fced8a017ab1e15198` | 含真实 OTA 地址 |

分区（从 merged `0x8000` 解出）：`nvs 0x9000/16K`、`otadata 0xd000/8K`、`phy_init 0xf000/4K`、
`ota_0 0x20000/4032K`、`ota_1 0x410000/4032K`、`assets 0x800000/8M`；NVS 区 16,384 B 全 `0xFF`。
校验：app 段 `cmp` exit 0；`image_info` bootloader ESP32-S3/checksum `0x16` valid、app ESP32-S3/checksum `0xaf` valid。
公开镜像 `strings`：`rui-ota.invalid` ×1、无 `${XIAOZHI_OTA_BASE}`、无内网 IP；自用镜像含真实地址 ×1。

### 发布

- tag `v2.5.3-persona.5`（pre-release）→ https://github.com/yes999zc/xiaozhi-esp32/releases/tag/v2.5.3-persona.5
- 资产：`merged-binary.bin`（digest 与本地一致）、`xiaozhi.bin`、`SHA256SUMS.txt`（2 行）。
- 说明写明三种刷法（`0x0` 清 NVS / `0x20000` 保留 NVS / NVS `ota_url` 改 OTA），并注明占位地址 `rui-ota.invalid`。

### 真机验证（本机，2026-10-30 09:0x–09:1x）

- 服务重启后单实例监听 4410/4411；第二实例被单实例保护拦下。
- `fake_device` 回放：5 个唤醒变体 → `wake-only, no turn`；静音 ON 时无轮次；解除后 3 轮 `[turn] done`。
- Mac 扬声器自激：`你好小智，现在几点` → `好小志现在几点？` → 剥前缀 → 正确回答时间（`[llm] 现在9点13分…`）。
- 设备 OTA 正常（`[ota] xiaozhi v2.5.3 -> ws://<server-ip>:4410`），app-only 刷写未动 NVS。

### 仍属 [未验证]

- `0x0` 整包 + 手工回写 NVS（`wifi/ssid`、`password`、`ota_url`）后自动重连的完整流程，本轮未跑（设备用 app-only 更新）。
- 配网高级页 `/advanced` 写 `ota_url` 的端到端行为。
- 真人（非扬声器）长时间 soak 下的唤醒词误判率。

## 检查点（2026-10-30 09:2x，上下文 ~50%）

- 已完成并验证：服务端三修 + 同音字表（`3651ff1`）、固件重建与发布 `v2.5.3-persona.5`（merged `ecb0c32c…` /
  app `c5064d8a…`）、板上刷自用 app `038bbb03…`、A 视图恐龙截图证实可见、HANDOFF 与 README 记录已推。
- 两仓 CI：privacy-scan 绿；MCP host tests 绿于 `3f95a4b`（文档提交未触发）；Build Boards 基建红不追。
- **进行中**：给项目主页（本仓 `README.md`）写中英双语「使用指导书」，要求写清"哪些信息必须使用者自己填"，
  并同时修掉 README 里两处过时陈述：① 声称 `XIAOZHI_OTA_BASE` 构建期注入（实测本树不展开）；
  ② 发布资产仍写 persona.4 app-only / persona.2 带 merged（现为 persona.5 两者都有）。
- 约束：新文档不得出现 `192.168.x.x`（唯一例外 `192.168.4.1`，privacy-scan 已放行）；一律用 `<server-ip>`。
- 进度：README 已写完（EN `### Getting started` / ZH `### 使用指导书`，6 步 + 两张表），
  自查 `git grep -nE '192\.168\.' -- README.md` 只命中放行项 `192.168.4.1`；正在由独立 reviewer
  逐条对源码核对（命令/键名/配网/发布/tag/中英一致性）。
- 下一步：reviewer PASS 后 `docs: rewrite the getting-started guide for newcomers` 提交并 push，
  确认 privacy-scan 绿。

### 检查点 2（2026-10-30 09:26）

- README 双语指导书已写完待改：reviewer **CHANGES（5 项阻塞）**，全部是我写文档时想当然的地方，
  已核实成立：① `/advanced` 不存在（实际是 `/` 页面的 Advanced 标签，表单 `POST /advanced/submit`；
  配网成功页会自动 `POST /exit` → `StopConfigAp`，所以 OTA 地址要在提交 Wi-Fi **之前**填）；
  ② `llm.provider` 默认 `hermes`，没有 `HERMES_API_KEY` 启动即抛；③ matcha 在构造期就建，模型缺失时
  即使有 VOLC key 也启动失败；④ `build/xiaozhi-build.sdkconfig.defaults` 每次构建被重写，必须
  fullclean → 重写 → `rm sdkconfig` → `reconfigure` 全序列；⑤ 本仓 venv 没有 esptool，第 3 步前要先 `source export.sh`。
- 另：`docs/quickstart-single-board.md` 仍在 persona.4 旧口径（2921264/`63c9f7e5`、`/advanced`），与 README 冲突，
  本轮一并改成 persona.5（2921568/`c5064d8a`，merged `ecb0c32c`）。
- 已修完（等 reviewer 增量确认）：README 补 `llm.provider`/matcha 模型/视觉（可选）三行、第 2 步给最小
  config 片段、第 3 步前加 `source export.sh`（esptool 在 IDF 里）、Advanced 改为「`/` 页面标签 + 必须在
  提交 Wi-Fi 之前」、firmware 段改成 fullclean→重写 fragment→reconfigure 全序列；quickstart 全量换成
  persona.5（`ecb0c32c…`/`c5064d8a…`），删掉 persona.2/3/4 旧行与 `/advanced` 地址。
- 下一步：reviewer PASS → 一个 commit 提交 README+quickstart → push → privacy-scan 绿。

### 检查点 3（2026-10-30 09:3x）

- reviewer 增量复核：6 处中 5 处通过，剩 1 处阻塞——README 说"模型下载见 §3.3"，但 §3.3 只有 ASR/VAD，
  matcha 的 `model_dir`/`vocoder`（启动必需）没有下载来源。正在补 §3.3（或 §3.4）并改指路句。
- 另有一条非阻塞：`docs/quickstart-single-board.md:168` 仍引旧 commit `9b22121`（重建后历史里没有），
  改为引 `3f95a4b`。
- 已补：§3.3 新增「TTS（matcha）」下载小节（两条 `curl -LO` + `tar xjf`）；实测两个 URL `HTTP/2 200`
  （content-length 75,463,556 / 53,884,024），本地 tarball 首条目为 `matcha-icefall-zh-baker/`，
  本地 `vocos-22khz-univ.onnx` 字节数与远端 content-length 一致；`quickstart:168` 的旧 commit 改指 `3f95a4b`。
- reviewer 最终 **PASS**（含端到端：用下载的 matcha+vocoder 实例化 `MatchaTts` 合成成功，20,382 samples @22,050 Hz）。
  另按其非阻塞建议补了 VAD 直链命令（`asr-models/silero_vad.onnx`，实测 200/643,854 B = 本机文件），
  并把「当前单 commit」改为「根提交 `3f95a4b`（历史另有 a3980dd 文档提交）」。
- 已提交推送 `cfe1f87`（README + quickstart + HANDOFF，+347/−33）；privacy-scan run 40986502767 **success**。
  产物：README 中英双语「Getting started / 使用指导书」6 步 + 两张表（必填信息 7 项、三种刷法）；
  quickstart 全面换成 persona.5，并补齐 ASR/VAD/TTS 三套模型的下载命令（三条 URL 均实测 200）。

## 2026-11-02 板子恢复 + 去 TF / BOOT 唤醒（进行中）

- 现场：9哥 刷了别的固件后板子挂在 USB 上但 esptool 连不上（`0xEE` 噪声/无数据），需手动 BOOT+RST 进下载模式；
  恢复材料已备：`02_Archive/esp32-firmware/persona5-20261030/merged-binary.bin`（`22a4d492…`，含真实 OTA 地址）
  + `/tmp/nvs-restore.bin`（16 KB，`wifi/{ssid,password,ota_url}`，值取自 `~/.esp32-voice/provision.env`，不入库）。
- 需求：① 重刷恢复；② 取消 TF 卡（`CHD_SD_ENABLE`/SD 冒烟测试），释放被 SD_CMD 占用的 IO0（BOOT strap）；
  ③ BOOT 键改为唤醒键（触摸唤醒太费劲），长按保留恢复出厂。
- 闸门：卡 1 = 固件（TF + BOOT），1 impl + 1 reviewer；刷机与真机按键验证由 Lead 在板子恢复后做。

### 待办（2026-11-02 10:4x，等用户物理操作）
- **阻塞点**：板子不进下载模式，esptool 报 `No serial data received` / `0xEE`。需要 9哥：按住 BOOT → 点一下 RST（或拔插 USB）
  → 松开 BOOT；之后立刻 `python -m esptool --chip esp32s3 -p /dev/cu.usbmodem31406 -b 460800 flash-id` 复测。
- 恢复序列（已备料）：`write-flash 0x0 persona5-20261030/merged-binary.bin`（`22a4d492…`）→ 立刻
  `write-flash 0x9000 /tmp/nvs-restore.bin`（16 KB，wifi/{ssid,password,ota_url}）→ 等日志出现 `[ota] … -> ws://…` 与 `hello`。
- 卡 1（impl 进行中，commit `ad75415f`）：去 TF/SD + BOOT 短按唤醒 / 长按 3s 恢复出厂；编过之后由 Lead 刷 app-only 验证按键。

### 卡 1 方案（impl 已定位、未落代码；压缩前存档，下轮直接执行）
- SD/TF 只在这三处：`chd_esp32s3_box_board.cc:50-371`（整块冒烟测试 + `CHD_SD_ENABLE` 宏 :68-70）、
  `:3964-3981`（MCP 工具 `self.debug.sd_storm`）、`:4012-4016`（`xTaskCreate(SdSmokeTask…)`）；三处删完
  `grep -rn "CHD_SD|sd_storm|SdSmokeTask|sdmmc|esp_vfs_fat" main/` 应归零（README 另改）。
- BOOT 键现状：板级**故意没有** `boot_button_`（:3279-3283 注释：IO0 与 SD_CMD 共用导致误触发）。
  现成判据在 `HandleTap()`（:3350-3366）：`starting + WIFI + SSID 列表为空` → `EnterWifiConfigMode()`，
  否则 `ToggleChatState()` + `power_save_timer_->WakeUp()`。
- 接线：`Button boot_button_{GPIO_NUM_0, false, 3000, 0, false};`（`button.h:12`，第 3 参=长按 3000 ms），
  `OnClick` 复用 HandleTap 的判据（抽公共方法），`OnLongPress` → 新 `FactoryResetFromBoot()`
  （`nvs_flash_erase/init` + 擦 otadata + `esp_restart`；**不要实例化 `SystemReset`**，它会在 IO0 上
  `GPIO_INTR_DISABLE`，把 iot_button 中断关掉）。
- README 同步四处：§触摸交互 :70-80、§TF 卡冒烟测试 :153-205、§按键说明 :313、§常见问题 :325-330（5 次连按 → 长按 3 s）。
- 验收：`build.py chd/chd-esp32s3-box --name chd-esp32s3-box-lcd35 --language zh-CN` exit 0 + grep 归零；
  真机：短按 BOOT 起一轮对话、长按 3 s 恢复出厂（Lead 刷 app-only 后验）。

### 2026-11-02 10:5x 板子恢复进展（压缩前存档）
- 根因：9哥 刷了别的固件后板子不进下载模式；换回原来的 USB 口后 `usbmodem31301` 可连（ESP32-S3，MAC `<device-mac>`）。
- 已执行：`write-flash 0x0 persona5-20261030/merged-binary.bin`（`22a4d492…`，Hash verified）→
  `write-flash 0x9000 /tmp/nvs-restore.bin`（16 KB，`wifi/{ssid,password,ota_url}`，Hash verified）。
- 服务：4411 曾被 `cairn.voice.xiaozhi`（PID 64251，跑了 1d18h）占用，经 9哥 同意已停；现在我们的服务
  PID 9923 正常监听 4410/4411（`[ready]`）。
- **卡在最后一步**：板子仍在下载模式（串口 0 字节、esptool 能连）→ 需要 9哥 **松开 BOOT + 点一下 RST**，
  之后应看到 `[ota] xiaozhi v2.5.3 -> ws://<server-ip>:4410` 与 `hello`。
- 之后再做卡 1（去 TF + BOOT 唤醒），方案见上一节。

### 卡 1 返工 + 发布准备（2026-11-02 11:0x）
- 固件 `e1e6f529`（去 TF + BOOT 短按/长按）→ reviewer **CHANGES**（代码通过，README 两处旧文案）→ 我按一轮返工修复并重编：
  `b7b2af83`（板级 README 去掉 `sd_storm`/双击 AEC 旧说法；`FactoryResetFromBoot` 检查 `esp_partition_erase_range` 返回值）。
- 返工后构建 exit 0：`build/xiaozhi.bin` **2,858,800 B**、`merged-binary.bin` 10,164,189 B；占位地址构建
  （`CONFIG_OTA_URL=http://rui-ota.invalid:4411/xiaozhi/ota/`），`strings`：`<server-ip>`=0、`${XIAOZHI_OTA_BASE}`=0、`rui-ota.invalid`=1。
- 待办（下轮）：① 新 reviewer 对 `b7b2af83` 增量确认 PASS；② 四项校验（sha/offset/app 段 cmp/`image_info`）；
  ③ tag `v2.5.3-persona.6` + merged/app/SHA256SUMS；④ 刷 app-only `0x20000`（设备现为 `usbmodem31301`）；
  ⑤ 用户按 BOOT 验证短按起一轮；⑥ HANDOFF 回填 + privacy-scan。
- **四项校验已在 `b7b2af83` 的产物上跑完**（`/tmp/release-p6/`，含 SHA256SUMS.txt）：
  app `f1c208631097070d174488ef…`（2,858,800 B）、merged `6e8441024442692db31550d3…`（10,164,189 B）；
  `dd+app-cmp` exit 0；分区表 `nvs 0x9000/16K、otadata 0xd000/8K、phy_init 0xf000/4K、ota_0 0x20000/4032K、
  ota_1 0x410000/4032K、assets 0x800000/8M`；`image_info` ESP32-S3、checksum `0x11` valid;
  隐私：`<server-ip>`=0、`${XIAOZHI_OTA_BASE}`=0、`rui-ota.invalid`=1（app 与 merged 各一次）。
  → 下轮只需：新 reviewer 增量 PASS → tag/release/上传 → 刷 app-only 0x20000 → 用户按 BOOT。
- **已发布**：reviewer 对 `b7b2af83` 增量 **PASS**（无阻塞）→ tag `v2.5.3-persona.6`（指向 `b7b2af83`）
  → https://github.com/yes999zc/xiaozhi-esp32/releases/tag/v2.5.3-persona.6
  资产 digest 与本地一致：merged `6e844102…b0e725`（10,164,189 B）、app `f1c20863…0fe3617`（2,858,800 B）、
  `SHA256SUMS.txt`（162 B）。说明无 IP/SSID/MAC/token（唯一 `192.168` 是 SoftAP 固定地址 `192.168.4.1`）。
- **已刷 app-only `0x20000`**（`Hash of data verified`，NVS 未动）；静音已解除。
- 待真机：用户短按 BOOT → 期望串口 `CHD_UI: BOOT -> …` + 日志 `[conn]`/`[asr]`/`[turn]`；长按 3 s 恢复出厂为可选项。
- **真机已验（2026-11-02 11:1x，9哥 亲手按）**：短按 BOOT → 设备开通道并成轮；
  日志证据 `[conn] ('<device-ip>', …)` ×5 → `[asr] 0.06 s 现在几点？` → `[turn] done 5.93 s`。
  结论：BOOT 短按唤醒可用（IO0 已无 SD 争用）。
- 静态证据：刷入的 `xiaozhi.bin`（`f1c208631097070d…`）含 `BOOT long-press: factory reset` 字符串，与板上镜像一致。
- **未验证（可选）**：长按 3 s 恢复出厂（会清 NVS+otadata，需重新配网，9哥 暂不测）。
- 待决策：板子**没有关机键**（硬件只有 ON 拨动开关 + RST + BOOT）；固件无软关机（`PowerSaveTimer(-1)` 注释即 no shutdown，
  无 PMU、无 load switch 控制）。是否加「长按 BOOT = 深度睡眠 / 短按唤醒」需 9哥 定（会与长按恢复出厂冲突）。

### 隐私事故与修复（2026-11-02 11:0x，必须记住）
- 我在 HANDOFF 里写了真实内网地址（3 处，已替换为占位符），privacy-scan 在 `cafedc9` 抓红；
  已在 `c67a5ec` 全部替换为 `<server-ip>` 并 push，扫描恢复 success。
- 暴露内容仅内网 IP（无 SSID/口令/MAC/token），窗口约 20 分钟；未改写历史（遵守"禁 force push"）。
- 教训：写 HANDOFF/文档时**任何**真实地址一律先用占位符，写完立刻 `git grep -nE '192\.168\.'` 自查再提交。
- 当前仓库自查：`git grep -nE '192\.168\.'` 只剩 `docs/step5-firmware-independence.md:121` 的描述性命令文本（`grep 192.168.`），不是地址。

### 2026-11-02 11:3x 现场：短时重启循环 → 「检查新版本失败」
- 现象：设备连续重启（串口 5 s 内 3 次 `app_init: App version`），每次都在触摸初始化处
  `ESP_ERROR_CHECK failed: esp_err_t 0x108 (ESP_ERR_INVALID_RESPONSE)`（FT5x06 I2C 读失败）→ abort → 重启；
  OTA 检查来不及完成，屏幕提示「检查新版本失败」。
- 约 30–60 s 后自行恢复：当前 uptime 47 s+、触摸心跳与按下事件正常、服务端 `[ota] … -> ws://…` 与 `[conn]` 正常。
  诱因**已确认**：9哥 拨了 ON 开关做断电重启（冷启动时触摸控制器尚未就绪 → I2C NAK → abort → 重启；
  热重启后控制器已供电，故几次之后自行恢复）。不是 OTA/网络问题。
- 待改进（建议开卡）：触摸初始化用 `ESP_ERROR_CHECK` 会在瞬态 I2C 错误时 abort → 重启循环；
  应改为「记录日志 + 继续启动（触摸不可用但设备可用）」，避免一次瞬态把设备拖进循环。

## 2026-11-02 11:1x 触摸瞬态加固（卡：冷启动不再重启循环）

- 根因确认：`esp_lvgl_port_touch.c:127` 把 `esp_lcd_touch_read_data` 包在 `ESP_ERROR_CHECK` 里；
  本板 `TouchCountedRead()` 原样返回 I2C 错误 → 一次读失败就 abort → 重启循环（冷启动触摸控制器未就绪时高发）。
- 修复（`f7ef573b`，只动 `chd_esp32s3_box_board.cc`，+42/−1）：
  ① `TouchCountedRead` 读失败时 `tp->data.points=0` + 限流 WARN（5 s）+ **返回 ESP_OK**（单帧丢触摸无害）；
  ② 构造驱动前 `i2c_master_probe` 重试 10×100 ms（Cover 冷启动），仍失败 → `ESP_LOGE` + 返回 false（**不带触摸也启动**）；
  ③ `assert(tp)` 换成带日志的优雅失败 + `esp_lcd_panel_io_del`。
- 独立 reviewer **PASS**（无阻塞；非阻塞三条：开机前 5 s 错误不打印、`s_touch_poll_fails` 语义变、注释写 ~1 s 实为 1.5 s）。
- 构建 exit 0、`error:` 0；`build/xiaozhi.bin` 2,864,688 B；隐私串：`<server-ip>`=0 / `${XIAOZHI_OTA_BASE}`=0 / `rui-ota.invalid`=1。
- 已刷 app-only `0x20000`（Hash verified），温启动正常（uptime 21 s+、触摸心跳正常、无 abort）。
- persona.7 产物与 SHA256SUMS 已备在 `/tmp/release-p7/`：
  app `47d4d4a53cfeceafc7aab3abb20dd0a86d4d64d6e4da340574fa486d2d3ea973`（2,864,688 B）、
  merged `d36199d274540d91a43c3308553a8493b43ba10406bddb1fde4d8aee0269183d`（10,164,189 B）；app 段 cmp exit 0。
- **已确认并发布（2026-11-02 14:4x）**：9哥 拨 ON 冷启动后不再重启循环。
  tag `v2.5.3-persona.7` → https://github.com/yes999zc/xiaozhi-esp32/releases/tag/v2.5.3-persona.7
  （pre-release；资产 `xiaozhi.bin` `47d4d4a5…` / `merged-binary.bin` `d36199d2…` / `SHA256SUMS.txt`，
  上传后 digest 与本地逐项一致；镜像里只有占位地址 `rui-ota.invalid`，无内网地址/口令/MAC）。

## 2026-11-02 11:2x 事故：板子断电后后台 agent 仍在执行（架构性）

- 现象：9哥 通过板子让 Hermes 执行操作 → 拔电重启后这些操作仍在继续（`terminal`/`write_file` 累计 114 次 API 调用、14 次写文件）。
- 根因：设备只是 WS 客户端，真正的 agent 跑在 Mac 的 Hermes 网关。我们服务端断线只打 `[turn] cancelled`（本地取消），
  **取消不了网关内部已启动的 agent 循环**；实测客户端 `TimeoutError` 后网关仍继续跑。
- 操作记录：`hermes pause` 挡住新任务 → `hermes gateway restart --yes` 被"3 个活跃工作单元"挡住 → 强杀网关进程后，
  会话从存档恢复继续执行。结论：Hermes 侧没有 turn 级取消入口（只有 `/api/cron/jobs/{id}/cancel`），
  且设计上 "in-flight work is never killed"。已 `hermes resume` 恢复正常。
- 处置：9哥 选 **A+C**——A：让在跑的清后台任务自己跑完（不硬杀，避免半清理）；C：单开卡 `task-1`
  「设备断线即取消 + 单轮硬上限」，边界限定在我方可控范围（断线取消本地 turn、关闭上游流、25–30 s 硬超时、同会话不叠加上游请求），
  Hermes 上游限制写进卡与文档。

### task-1 落地：断线取消 + 单轮上限（2026-11-02 11:3x）

- `7628ac1`（impl）+ `6fc6262`（评审后修正）：`session.turn_timeout_s` 默认 **90 s**（clamp 5–300），
  上限覆盖整轮含 TTS 播放（`max_reply_chars: 300` 的音频约 45–60 s，30 s 会截断长答 —— 评审 R3 发现并已修）；
  `_cancel_turn()` 断线时 cancel + 等收尾（grace 2 s，超时打 `[turn] cancel grace … expired`，不再静默）；
  同会话在飞时拒绝第二轮（`start_text_turn` 路径也覆盖）。
- 测试：`tests/test_session_cancel.py` 4 用例 + 全量 `tests/ -q -k "not barge"` 绿（1985 passed 量级）。
- 已部署：服务重启后 pid 84937、4410/4411 单实例；真机冒烟 `[asr] 背食。` → `[llm] 没听清，你是想让我背首诗吗？` → `[turn] done 3.55 s`。
- **上游限制（不谎称已解决）**：Hermes 网关无 turn 级 cancel 接口，且设计上 "in-flight work is never killed"。
  我方只能做到「立刻放手 + 关闭上游流 + 超时收口」；**网关内部已启动的 agent 循环仍会继续**（实测 11:19 断线后跑到 11:24:14 才自行结束）。
  根治需要 Hermes 提供 cancel 接口，属上游需求。
- 仍属 [未验证]：真机「长任务 → 立刻断电 → 无遗留动作」的端到端（需要一次会跑几分钟的 agent 任务 + 断电时机配合）。

### task-1 评审后二修（2026-11-02 11:5x）
- reviewer 对 `6fc6262` 判 **CHANGES**：B1 `_cancel_turn` 的 `except CancelledError` 会吞掉**调用方自身**的取消
  （窗口仅 grace≤2 s 等待期，仍是契约破损）；R3 残余：默认 hermes+stream_tts 下 300 字长答 + 两轮 tool 实测 80–101 s，90 s 仍会截断。
- 修正：`4a0ede7` —— 该分支先判 `asyncio.current_task().cancelling()` 并 `raise`（只在"我们自己被取消"时重抛）；
  `turn_timeout_s` 默认 **120 s**（clamp 5–300，覆盖 80–101 s 最坏正常态）；`b3ab887` 补回归测试
  「等待 turn 收尾时不吞调用方取消」。测试 5 通过；全量 `-k "not barge"` 绿。
- 已知残余（记录不修）：R2 `except TimeoutError` 也可能捕到 aiohttp `sock_read=45` 的超时（日志 wall 值可区分）；
  R4 超时同时触发 `[proactive] queued task result`（预期）；`conversation.timeout_seconds: 30` 是死配置（src 无引用）。
- 已重启部署（pid 88557，4410/4411 单实例）。**注意**：真机测试期间我重启过服务，若你当时正在对话，会话会被断开。

### 2026-11-02 12:1x 事故：Mac 侧音乐播放停不下来 + 误重启共享网关

- 现象：9哥 听到"ESP32 在放歌"，连续说"停止播放"无效（LLM 答"我没有控制播放音乐的能力"）。
- 真相：歌在 **Mac** 上放，不是设备。链：agent 生成的 `/tmp/jay-play.sh`（周杰伦播放列表循环器，7 分钟前创建）
  → 逐首 `ffplay` 从 NAS 音乐服务拉流（`<nas>:4533/rest/stream.view`）。我方语音链路只能控制设备侧（音量/屏幕/拍照），
  杀不掉 Mac 进程；启动它的那一轮 agent 已结束，后续轮次没有该上下文与工具 → "小智停不了"。
- 处置：`kill` 掉 `jay-play.sh` + 全部 `ffplay`（5 s 后复查无残留）；紧急时用 MCP `self.audio_speaker.set_volume(0)` 静音设备，
  事后已恢复 85。
- **我的失误**：为清死锁重启了 `127.0.0.1:8642` 的 Hermes 网关，而那是**共享网关**（Telegram 也在用），导致 9哥 Telegram 侧中断。
- 待决策（隔离方案）：给 esp32 单独起一个 Hermes gateway（独立端口 + 独立 profile），把 `llm.hermes.base_url` 指过去，
  以后运维只动 esp32 那条；或约定"永不重启网关"，只靠 120 s 超时 + 请求级取消。

### 2026-11-02 12:2x 网关隔离（方案 A，进行中）
- 背景：8642 是共享 Hermes 网关（Telegram + 本机 esp32 都走它），我为清死锁重启它导致 9哥 Telegram 中断。
- 已做：新建独立 profile `~/.hermes-esp32`（复制 `config.yaml` + `.env`，`API_SERVER_PORT=8643`、
  独立 `API_SERVER_KEY` 存 `~/.hermes-esp32/esp_key.txt` 600、`kanban.dispatch_in_gateway: false`、
  telegram 平台在该 profile 内 `enabled: false`）；`hermes gateway run`（HERMES_HOME 指向该 profile）已在 8643 监听，
  `/v1/models` 带新 key 返回 `hermes-agent`。
- 服务端取 key 的方式（已核）：`Esp32VoiceService` 是 Swift 启动器，执行
  `set -a && . ~/.hermes/.env && cd src && exec ../.venv313/bin/python server.py --config ../config.yaml`，
  即 key 来自 `~/.hermes/.env`（`API_SERVER_KEY`），`_hermes_key()` 优先读 `HERMES_API_KEY`。
- 待做：把 `config.yaml` 的 `llm.hermes.base_url` 指向 `http://127.0.0.1:8643/v1`，在 `~/.hermes/.env` 增加
  `HERMES_API_KEY=<esp key>`，重启服务，真机验证一轮对话；并给 8643 装成 launchd 常驻（现在是我 nohup 起的）。

### 网关隔离完成（2026-11-02 12:1x，方案 A）
- **ESP32 现在走自己的网关**：`~/.hermes-esp32` 独立 profile + `com.bakey.hermes-esp32` launchd 服务（RunAtLoad+KeepAlive），
  监听 `127.0.0.1:8643`，独立 `API_SERVER_KEY`（`~/.hermes-esp32/esp_key.txt` 600）；该 profile 内
  `kanban.dispatch_in_gateway: false`、telegram 平台关闭，避免双跑定时任务/抢 bot。
- 服务端指向：`config.local.yaml`（`config.yaml` 是它的软链，且已被 .gitignore）`llm.hermes.base_url` → `http://127.0.0.1:8643/v1`；
  `~/.hermes/.env` 追加 `HERMES_API_KEY=<esp key>`（`_hermes_key()` 优先读它）。
- 验证：8643 直连 `POST /v1/chat/completions` 返回「收到」；真机一轮 `[asr] 现在几点。` →
  `[tts] '当前时间是中午12点18分…'` 正常；**8642（Telegram 那条）全程未动**（PID 94445 仍在）。
- 运维约定（写死）：以后只重启 `com.bakey.hermes-esp32`（或 kill 8643 的进程），**不再碰 8642**。

### ESP32 专属 profile 的 SOUL 与技能（2026-11-02 12:2x）
- **profile 位置**：`~/.hermes-esp32`（隐藏目录；数据根、`SOUL.md`、`skills/`、`.env` 都在这里）。
  服务：`com.bakey.hermes-esp32`（8643）；主 profile `~/.hermes`（8642，Telegram）不受影响。
- **SOUL.md**（已重写，备份 `SOUL.md.bak.<ts>`）：面向桌面语音终端——纯口语、无 Markdown/列表/emoji、
  一次 2–3 句、数字用口语、先结论后细节；设备能力（音量/亮度/主题/截图/拍照/状态）；
  对外动作（发消息/放音/删文件）先一句话确认收件人或对象；不念密钥/口令/完整路径；长任务先说一句再报结果。
- **技能 1 `nas-music`**：`play.sh <关键词>` 通过 Navidrome/Subsonic (`search3` + `stream.view`) 取首条结果
  用 `ffplay` 播放并回读标题；`stop.sh` 只杀自己起的播放器（pidfile + `pkill -x ffplay`）。
  凭据走环境变量 `NAVIDROME_URL/USER/PASS`；已写入 NAS URL 与 USER，**PASS 待 9哥 提供**。
- **技能 2 `wechat-send`**：`send.sh <contact> <message>` 打开微信→⌘F 搜索→**校验窗口标题包含联系人**，
  不匹配即 `abort: title mismatch` 中止（防发错人）→输入并回车；SKILL.md 要求收件人不明确时先问一句。
- 已 `launchctl kickstart -k com.bakey.hermes-esp32` 重载，`hermes skills list` 确认两个技能 **enabled**。
- 待验：真机语音「播放 后座」/「给一只小柠檬发你好」（需 NAS 密码 + 微信自动化权限）。

### nas-music 技能实测（2026-11-02 12:3x）
- 修了两个实现坑：macOS 没有 `/usr/bin/md5`（改 `/sbin/md5 -q`）；profile 的 `.env` 不是 shell-safe（含带空格的路径），
  脚本改为**只解析 `NAVIDROME_*` 三行**，不再 `source .env`。
- 凭据：`NAVIDROME_URL=<nas>:4533`、`USER=yes999zc`、`PASS` 已写入 `~/.hermes-esp32/.env`（600，未入仓、未回显）。
- 结果：`search3` + `stream.view` + `ffplay` 链路通，实测 `play.sh 晴天` → 播放「一直是晴天_2 — 许茹芸」，`stop.sh` 可停。
- **`后座` 在库中 0 命中**（`周杰伦`/`晴天` 正常）→ 需 9哥 确认歌名或歌手；不是链路问题。
- `wechat-send` 尚未实发（会真的发出去）：等 9哥 指定对象与内容再测一次，先验「标题不匹配即中止」。

### wechat-send 技能：保险生效但发送未打通（2026-11-02 12:4x）
- 权限：辅助功能已生效（能读窗口名），`osascript` 不再报 -1719。
- **没发出任何消息**：脚本在「找不到与联系人同名的聊天窗口」时中止（exit 3），不会盲发。
- 试过三条路径都打不开聊天：`⌘F` 搜索（当前前置窗口是另一个聊天窗口，搜索不生效）、`窗口/微信` 菜单切主窗口、
  `⌘N 发起会话` —— 窗口列表始终只有 `微信`、`范茹红Flora`，没出现「一只小柠檬」。
- 已加的安全闸：① 非微信前置则拒绝输入（防止把字打进别的 App）；② 必须存在标题含联系人的窗口才发送。
- 待办（下轮）：改用 AX 直接点聊天列表行（`rows of table`）×或让语音链路（Hermes 后台进程）来调，
  当前 shell 与 GUI 抢焦点，UI 自动化不稳定。

### 2026-11-02 12:5x 两个操作事故（本人）
- **误输入**：`wechat-send` 早期版本在「焦点不在微信」时仍会 `keystroke`，字会打进当时的前置 App（9哥 看到屏幕出现乱码/重复字符）。
  已加闸：非微信前置直接拒绝输入；无同名聊天窗口不发送。目前已停掉全部 UI 自动化。
- **误杀**：为清残留执行 `pkill -f osascript`，把 **Telegram 网关的启动包装器**（`hermes gateway run --external-supervisor`）一起杀了，
  8642 短暂离线；已 `launchctl kickstart -k ai.hermes.gateway` 恢复（新 PID 28617）。教训：杀进程必须按完整命令行匹配，
  不许用 `pkill -f osascript` 这种宽匹配。

---

## 2026-11-02 下午：本轮维护交接（14:3x，**以此节为准，覆盖上文 8643 隔离方案**）

### 架构现状（与上文不同）
- 现役 profile 是 `~/.hermes/profiles/esp32`（不是 `~/.hermes-esp32`），网关就是 `ai.hermes.gateway`，监听 **127.0.0.1:8642**。
  `config.local.yaml` 的 `llm.hermes.base_url` 已改回 **8642**（原文写 8643，那个端口上没有任何进程，每轮都
  `ClientConnectorError`）。
- 密钥：语音服务 `src/llm.py` 优先读 `HERMES_API_KEY`，网关认 `API_SERVER_KEY`。两者不等会 401。
  已把 `~/.hermes/.env` 的 `HERMES_API_KEY` 对齐成 `API_SERVER_KEY` 同一个值（48 位）。
- 服务重启（**2026-11-06 更新，旧命令作废**）：LaunchAgent `com.bakey.esp32-voice` 现在直接
  `exec` 仓库里的 `scripts/run_service.sh`，重启就一条：
  `launchctl kickstart -k gui/$(id -u)/com.bakey.esp32-voice`
  不要再 `open -a /Applications/Esp32VoiceService.app`：那个旧外壳已在 11-06 移出 `/Applications`，
  且再开一份会撞 4410/4411。旧的 `pkill -f "Esp32VoiceService.app/Contents/MacOS"` 也不要再用，
  它会把自己启动的进程和 launchd 托管的那份搞混。排查用 `launchctl print gui/$(id -u)/com.bakey.esp32-voice`
  与 `lsof -nP -iTCP:4410 -iTCP:4411 -sTCP:LISTEN`。
- 网关重启 agent 干不了（守卫拦自杀式重启，cron 里也会被拦），只能在终端由人工执行 `hermes gateway restart`。

### 微信发送：老的 wechat-send / AX 判据全部作废
- **微信已升到 4.1.13，不再暴露窗口内部结构**：`window "微信"` 的 UI elements 只剩关闭/全屏/最小化三个按钮，
  读不到搜索框、聊天列表、输入框。旧技能依赖的「输入框 AX title = 联系人」「搜索框回读」全部失效。
- 现在走**纯键盘 + 剪贴板**的确定性脚本，变量只有两个：收件人、正文。
  - `src/wechat_send.py`：`send_message(who, body)`，被 `src/session.py` 在进 LLM 之前拦下
    （`wechat_send.wants_send(text)`），这类请求根本不进 agent 循环。
  - `scripts/wechat-prepare.applescript`（步骤 1~5）、`scripts/wechat-send-key.applescript`（步骤 6）。
  - 步骤：`open -b com.tencent.xinWeChat` → `⌘F` → `⌘A`+Delete → 粘收件人 → 回车 → Esc → `⌘A`+Delete →
    粘正文 → `⌘A ⌘C` 回读必须等于正文 → 回车 → 点聊天区 `⌘A ⌘C` 回读必须包含正文。
  - 实测 **19 秒/条**（`大哥`、`一只小柠檬` 各验过）；skill `apple/wechat-desktop-messaging` 已重写为 55 行纯步骤版。
- **已知限制**：微信 4.x 无法校验"打开的是不是这个人"，只能靠搜索框粘的是用户原话。
  不许改写/补全收件人名。
- 踩过的坑（都已修）：搜索框不清空会叠成「大哥大哥」；输入框 AX value 有延迟且元素引用会失效；
  `⌘F` 之前若开着搜一搜面板，焦点落在一个读不到 AX 的窗口；发完"输入框变空"不是可靠信号，必须回读会话正文。

### 长任务：板子等不了，任务也不许被砍
- `session.py`：`route == "agent"` 且 provider 为 hermes 时，超过 `agent_ack_delay_s`（默认 6s）还没开口先说
  `agent_ack`（"我去办，办完跟你说一声"）；工作在 `asyncio.shield` 的独立 task 里跑，轮次超时只结束这一轮、
  不取消任务；做完若没人听，走 `proactive.note_pending_task` 播报。
- 新增顶层 import 要同步加进 `tests/test_confirm.py` 的 `EXPECTED_SESSION_TOP_LEVEL_IMPORTS` 白名单。

### 辅助模型
- `auxiliary.vision` 已从本地 omlx 改成 **deepseek / deepseek-flash**（DeepSeek 现在支持图片输入）。
  只能 `hermes config set` 改，直接改 `config.yaml` 会被安全策略拒；改完不用重启网关。
- 注意：微信这条链路**不用视觉**，别再让 agent 去截图比对了。

### 待办
1. 语音链路真机复测：说「给 X 发微信说 Y」，看 `[wechat] prepare` / `after-send yes` 两行。
2. Esp32VoiceService 的辅助功能权限：已由 9哥 手动授予，重启后端到端可用。
3. 固件侧（persona.7 发布、冷启动循环确认）本轮未动，仍按上文 11:1x 那节执行。
4. `conversation.timeout_seconds: 30` 仍是死配置，可清理。

---

## 2026-11-06：现状核对与仓库收尾（本轮，**以上一节为准，本节覆盖其待办 4**）

### 运行实况（2026-11-06 12:2x–12:5x 实测，不是回忆）
- launchd 托管：`com.bakey.esp32-voice`，`state = running`，pid 11743（本轮已 `runs = 8`），
  入口 `scripts/run_service.sh` → 仓库 `.venv313`。4410/4411 都只有一个监听进程。
- 设备在线：`GET /debug/mute` 的 `last_frame_at = 2026-11-06T12:24:32`，本会话 19 轮、5506 帧、
  0 丢帧，**未静音**，`mode A`。Hermes 网关 8642 在跑。服务日志显示 12:21 仍在正常对话
  （ASR 0.05 s、首帧 1.4–1.6 s、单轮 3–4 s）。
- 鉴权已生效：`/admin` 匿名返回 200（控制台外壳），`GET /` 与 `/health` 未带 token 返回 401。
- 全量 `pytest -q` 本机通过；另用 `config.example.yaml` 顶替 `config.yaml` 在干净副本里跑了一遍
  （模拟 CI），**2008 项全过**，说明测试不依赖本机私密配置。

### 本轮落地
- `docs/audit-2026-11-04.md` 已脱敏入库（串口、MAC 后缀、LAN 地址、私有归档路径均涂掉；
  原文件含 LAN IP，直接提交会挂 privacy-scan）。
- `scripts/run_service.sh` 已入库 —— 之前它是未跟踪文件，但 launchd 正依赖它，属于"重启路径悬空"。
- 新增 `.github/workflows/tests.yml`：ubuntu + Python 3.13 + `libopus0`，
  复制 `config.example.yaml` 为 `config.yaml` 后跑全量 pytest；`privacy-scan` 保留。
- `CHANGELOG.md` 补 0.2.1 条目，打 tag `v0.2.1`（HEAD 已含 Desk Mate 品牌化源码改动，
  旧 `v0.2.0` 停在 `bc536ec`）。
- 清理：删除未使用的 `.venv`（Python 3.15，收不到局域网入站），
  旧 `/Applications/Esp32VoiceService.app` 外壳移入废纸篓。

### 仍未做（下一步按优先级）
1. **审计 5 项安全遗留**（原文见 `docs/audit-2026-11-04.md` §Remaining risks）：
   WSS/HTTPS 与证书轮换；Secure Boot + Flash 加密；`/debug/upload` 加 token/限速/配额；
   配网 SoftAP 认证；干净 `idf.py build` 复验。**WSS 应排第一**（明文 WS 会漏 device token）。
2. B2 静音"端侧停传"（现在只有服务端丢帧，屏幕不显示静音）。
3. 触摸 2 条修复；M7 六状态真机截图；微信发送链路真机复测；`conversation.timeout_seconds` 死配置清理。
4. 固件侧 persona.7 / 冷启动循环仍按 11-02 11:1x 那节执行（本轮未动固件）。

---

## 2026-12-01–02：屏幕 180° / 重力感应自动旋转 + 全面功能/安全审计与发布

### 硬件与固件（`xiaozhi-esp32` → `v2.5.3-persona.10` @ `9ce5982b`，承接 `v2.5.3-persona.9` @ `a81d74da`）
- 实测 I2C port 1 地址 `0x68` 确认为 **ICM-42607-P** 六轴 IMU（`WHO_AM_I = 0x60`）；横屏下重力竖直轴为芯片 **Y 轴**（当前摆放读数 `accel=(0,-1001,21) mg` → 180°）。
- 新增 `main/boards/chd/chd-esp32s3-box/icm42607.h` 与板级集成：
  - 基于 LVGL 9 `lv_display_set_rotation(0 / 180)`，硬件翻转 ST7796/ST7789 扫描方向并由 LVGL 自动旋转触控坐标。
  - 支持 `auto`（默认，±500 mg 倾角阈值 + 3×250 ms 防抖）、`0`、`180` 三种 NVS 持久化模式，实时生效无需重启；暴露 MCP 工具 `self.screen.set_rotation` / `self.screen.get_rotation`。
- 一轮固件安全/健壮性修复（`v2.5.3-persona.9`）：`mcp_server.cc` 限制 `preview_image` 下载大小（0 / >2 MiB 拒绝防 OOM）；`ota.cc` 补齐 `esp_ota_abort` 清理、提前 EOF 与长度校验；`websocket_protocol.cc` 校验 `cJSON_ParseWithLength` 空指针并截断异常帧日志。
- 二轮固件收口修复（`v2.5.3-persona.10` @ `9ce5982b`）：
  - `Ota::Upgrade` 增加 `content_length <= update_partition->size` 与 `total_read <= content_length` 上限校验，修复分片首包 `image_header.append` 重复拷贝，并避免 `esp_ota_begin` 失败后误调 `esp_ota_abort`。
  - `self.screen.preview_image` 拒绝截断的 HTTP 下载并在所有异常路径关闭连接。
  - `CustomLcdDisplay::SetPreviewImage` 通过 `lv_obj_remove_event_cb_with_user_data` 对 `MediaTapCb` 去重，消除逐帧回调泄漏。
  - `self.screen.set_rotation("auto")` 切换时立即采样实时 IMU 加速度。
- 构建、发布与刷机状态：
  - 本机工作区 `idf.py build` + `merge-bin` 恢复并通过（需注意：全新 `git clone` 仍受下方 `managed_components/` 既有跟踪问题影响）；宿主机 `unittest` 144 项测试通过（141 passed, 3 skipped，含新 C++ 单测 `test_chd_rotation.py`）。
  - 公开 Release [v2.5.3-persona.10](https://github.com/yes999zc/xiaozhi-esp32/releases/tag/v2.5.3-persona.10) 为未配对镜像（`CONFIG_OTA_URL=http://rui-ota.invalid:4411/xiaozhi/ota/`，无 device token）：`xiaozhi.bin`（2,872,768 B，sha256 `8160d317…48ebda`）、`merged-binary.bin`（10,164,189 B，sha256 `62856367…9741f3`）、`SHA256SUMS.txt`。
  - 本机实板已刷入 `v2.5.3-persona.10` 配对 app（仅写 `0x20000`，保留 NVS/Wi-Fi，回读校验通过，保持静音状态），工作区已恢复干净未配对 `sdkconfig`。
- CI 状态与 `Build Boards` 既有失败说明：
  - `MCP host tests`（[main](https://github.com/yes999zc/xiaozhi-esp32/actions/runs/46691527163) / [tag](https://github.com/yes999zc/xiaozhi-esp32/actions/runs/46691531164)，运行 `test_mcp_server.py` 4 项）与 `privacy-scan`（[main](https://github.com/yes999zc/xiaozhi-esp32/actions/runs/46691527071) / [tag](https://github.com/yes999zc/xiaozhi-esp32/actions/runs/46691530833)）均通过。
  - `Build Boards`（[46691527266](https://github.com/yes999zc/xiaozhi-esp32/actions/runs/46691527266)）：`Determine variants to build`（`Test build tooling`，含 `test_chd_rotation.py`：`Ran 141 tests, OK (skipped=4)`）**通过**；各 `Build *` 板级矩阵任务失败属本 fork 既有仓库问题（非本轮改动引入，基线 `deb61b26` [41812287926](https://github.com/yes999zc/xiaozhi-esp32/actions/runs/41812287926) 与 `v2.5.3-persona.9` [46686869879](https://github.com/yes999zc/xiaozhi-esp32/actions/runs/46686869879) 同错）：自 `v2.5.3-persona.5`（`3f95a4b6`）起 git 直接跟踪了修改过的 `managed_components/78__esp-wifi-connect/wifi_configuration_ap.cc`（37,416 B vs 上游 3.3.1 的 37,176 B），干净 checkout 下该目录缺 `.component_hash` / `CHECKSUMS.json`，导致 IDF Component Manager 在 `idf.py reconfigure` 报错 `File .component_hash or CHECKSUMS.json for component "78/esp-wifi-connect" in the managed components directory does not exist or cannot be parsed`（本机工作区因保留了未跟踪的 `.component_hash` / `CHECKSUMS.json` 故本地构建通过；后续应将该定制移入 `components/` 覆盖并取消跟踪 `managed_components/` 下文件）。

### 服务端与控制台（`esp32-voice-entry` → `v0.2.3` @ `b7de064`，承接 `v0.2.2` @ `eaa7040`）
- 详细审计见 [docs/audit-2026-12-01.md](audit-2026-12-01.md)，公开 Release [v0.2.3](https://github.com/yes999zc/esp32-voice-entry/releases/tag/v0.2.3)：
  - 一轮修复（`v0.2.2` @ `eaa7040`）：
    - 文件路由（`/screen/{name}`、`/notify/{name}`、`/debug/photo/{name}`）增加严格文件名与 `resolve().is_relative_to()` 防穿越/符号链接逃逸，全站响应加 `X-Content-Type-Options: nosniff`，`/debug/*` 加 `Cache-Control: no-store`。
    - `/debug/upload` 增加每 IP 限速（429）、2 MiB 上限（413）、随机防撞文件名与磁盘配额清理；`/debug/notify` 补齐 `ffmpeg` 30 s 超时与临时 `.wav` 清理。
    - `/debug/mcp` 日志脱敏（`redacted_arguments`）；`/debug/*` 与 `/xiaozhi/ota/` 对非法/非对象 JSON 返回 400 而非 500；`debug_matrix` 校验 `fps` 范围。
    - `scripts/wechat-*.applescript` 发送键击前校验 `WeChat` 仍为前置窗口；`src/session.py` 临时截图迁入 `0700` 私有目录并改 `asyncio.to_thread`。
    - 语音工具与 `/admin` 新增屏幕旋转控制（自动 / 0° / 180°）；`pytest.ini` 补 `pythonpath = .`；清理 `config.example.yaml` 死配置 `conversation.timeout_seconds`；`resolve_device_token` 支持 `ESP32_DEVICE_TOKEN` 环境变量。
  - 二轮收口修复（`v0.2.3` @ `b7de064`）：
    - `POST /debug/reminder` 改用 `_read_json_object()`，非对象 JSON 返回 `400` 而非 `500`。
    - `/debug/upload` 与 `/xiaozhi/vision` 改用流式上限读取 `_read_multipart_bounded()`，对所有 part（含未知字段）累计字节封顶（413），畸形 multipart 返回 `400` 而非 `500`。
    - `auth_middleware` 捕获 `web.HTTPException`（404/405），确保异常响应保留 `X-Content-Type-Options: nosniff` 与 `/debug/*` 的 `Cache-Control: no-store`。
    - `wechat_send._osascript()` 超时时终止并回收子进程；`_wechat_shot()` 在 `finally` 中清理临时截图；`_show_screen()` 增加 `SCREEN_DIR` 配额清理与 `_safe_child()` 校验。
    - 加固 `/debug/notify`（唯一后缀、失败时清理残缺 `.ogg`、`wss://` → `https://`）、`/debug/matrix`（动态 `fps` 与停机清理后台任务）、`/debug/photo/latest`（`stat()` 竞态防护）。
    - `/admin` 刷新时通过 `self.screen.get_rotation` 同步设备旋转模式/角度/IMU 状态并透出固件 `set_rotation` 错误。
- 验证与部署：全量 pytest 2,025 项通过；CI `tests`（[main](https://github.com/yes999zc/esp32-voice-entry/actions/runs/46691577353) / [tag](https://github.com/yes999zc/esp32-voice-entry/actions/runs/46691579029)）与 `privacy-scan`（[main](https://github.com/yes999zc/esp32-voice-entry/actions/runs/46691578170) / [tag](https://github.com/yes999zc/esp32-voice-entry/actions/runs/46691579133)）均绿；本机服务已重启部署（`/debug/mute` 实测 `muted=true` 且 404 携带 `nosniff` + `no-store`）。
- 仍留长期项：HTTPS/WSS 传输加密、Secure Boot / Flash 加密、SoftAP 配网认证、匿名 `/debug/upload`（兼容原厂快照，现已限速 / 2 MiB / 配额缓解），以及 `xiaozhi-esp32` 将 `wifi_configuration_ap.cc` 定制迁出 `managed_components/` 以恢复全新克隆与 `Build Boards` CI 构建。

---

## 2026-12-02 早晨真机反馈修复（`esp32-voice-entry` → `v0.2.4`）
- **「说话卡」根因与修复**：倒立摆放 + USB 扩展坞供电下，默认音量 `85` 引发功放削波/非线性回声（播报时麦克风回传 `0.37–0.53 RMS`，高出基线约 500 倍），导致线性 AEC 失效并在 0.52–0.61 s 连续触发自打断。实机降到 `50` / `65` 实测连续两句 10 s 播报 **0 次自打断**；已将 `audio.device_volume` 调整为 `65`（同时清理 `config.local.yaml` 遗留死配置 `conversation.timeout_seconds`）。
- **单喊「你好小智」无声反馈修复**：新增 `conversation.wake_ack_phrase: "我在。"`（`wake_ack_cooldown_s: 1.5`），启动时由 `server.py` 预合成；仅说唤醒词不接问题时零 LLM 延迟播报「我在。」，不发 `stt`、不开 LLM 回合，且与既有静默配置测试兼容。
- **语音「旋转屏幕」直达控制**：在 `src/session.py` 新增 `parse_rotation_command()` 与 `_handle_rotation_command()`，直接调用 `get_screen_rotation` / `set_screen_rotation`（支持自动 / 关闭自动锁定当前角度 / 0° / 180° / 翻转切换 / 角度查询，明确排除摄像头翻转语料），无需重启共享 8642 Hermes 网关即可 0.9 s 语音响应。
- **实机与测试验证**：全量 pytest 通过（含新增 `tests/test_voice_ux.py`）；`launchctl kickstart -k` 重启后实机 `set_volume 65`、`[init] wake ack ready: '我在。'`、实机 `/debug/turn` 查角度 `get_screen_rotation` 0.05 s / 首帧 0.93 s 且 0 次自打断。`v0.2.4`（`8517199`）已发布，CI `tests` 与 `privacy-scan` 在 `main` 和 `v0.2.4` 全绿；9哥 现场确认屏幕 180° 自动旋转、触控、语音唤醒与流畅播报均恢复正常。
- **固件三态状态栏（`xiaozhi-esp32` → `v2.5.3-persona.11` @ `27d775da`）**：新增 `main/boards/chd/chd-esp32s3-box/server_link_ui.h` 与宿主机 C++ 单测 `scripts/tests/test_chd_server_link_ui.py`，将左上角 Hermes 状态从二态（在线/离线）升级为三态——WS 对话中显示呼吸绿点「在线」、Wi-Fi 在线且 4411 HTTP 控制同步正常但 WS 待机时显示常亮绿点「待机」、真正断网或服务端不可达时才显示灰点「离线」；配对 app 已刷入实板（仅 `0x20000`，保留 NVS/Wi-Fi）并重启上线，公开未配对 Release 已发布且原生字节校验零私密泄漏。
- **固件冻结根治（`xiaozhi-esp32` → `v2.5.3-persona.12` @ `cd7b4e52`）**：定位到画面冻结但 Wi-Fi ping 仍通的根因是 ESP-IDF 6.1 `esp_lcd_panel_io_i2c.c:84` 将 `transaction_timeout_ms == 0` 视作 `-1`（永久阻塞），与共享 I2C port 1 的 IMU 并发出现毛刺时会令 LVGL 任务无限挂起。已给所有触摸 I2C 配置加 50 ms 有界超时 + 连续失败自动 `i2c_master_bus_reset()`，IMU 降频 500 ms / 25 ms 超时 / 非 `auto` 停读 / 5 s 错误退避，`UpdateServerLinkUi` 加脏检查，启动记录 `esp_reset_reason()`；已刷入实板（`Dec 2 2026T09:45:18Z`）并验证未静音在线与 `get_rotation` 正常。
- **全仓库隐私历史清洗 + 全面安全与稳定性审计修复（`esp32-voice-entry` → `v0.2.5`，`xiaozhi-esp32` → `v2.5.3-persona.13`）**：
  - 隐私与历史清洗：使用 `git filter-repo` 彻底抹除历史中 2 张桌面截屏、6 段旧人声 `.wav`、历史内网 IP、硬件 MAC/UUID、本机用户名路径与旧提交邮箱，改用合成语谱 WAV fixture 与 GitHub noreply 提交邮箱，并扩展两仓库 `privacy-scan.yml`。
  - 服务端加固（`v0.2.5`）：落地 H1–H7、M1–M10、L1–L4（`MEDIA:` 路径/扩展名/同源白名单、`mcp_device.py` 与 `call_device_tool` 工具白名单 + `withUserTools` 跨仓库授权、微信发送口头确认门禁 + 剪贴板恢复 + 临时 `SCREEN_DIR` 自动清理、脱离 Hermes 回合隔离、`/debug/upload` CSRF 拦截 + JPEG 魔数 + 流式限流 + 去绝对路径、每会话独立 `OpusCodec`、异步非阻塞 `resample_async`、新增 `POST /debug/snapshot` 修复 `127.0.0.1/admin` 截屏、修复提醒重复播报与旋转否定句、修复 `run_service.sh` Homebrew PATH 与 `config.local.yaml` 默认值）；全量 pytest 2067 项全过。
  - 固件加固（`v2.5.3-persona.13`）：落地 C1–C4、H1–H7、M1–M7、L1–L2（`git rm --cached managed_components/78__esp-wifi-connect/wifi_configuration_ap.cc` 解锁 `Build Boards` CI、共享 I2C 重置仅限总线挂死 + 触摸 5 s 退避 + `BoxAudioCodec` 运行期去 `ESP_ERROR_CHECK`、`emote` 变体 `static_cast` 守卫、`McpServer::DoToolCall` 强制校验 `withUserTools` + 10 s 超时 + PNG 解压炸弹拦截、`SetPreviewImage` 2 MiB/定时器泄漏修复、OTA 失败恢复 Idle、Phase B 停用隐藏人脸 24/7 空转、`PowerManager` 初始化顺序与原子修复、`setenv("TZ")` 主任务调度 + `localtime_r`、移除同步 `lv_refr_now` 并把 `esp_timer` LVGL 调用延迟到主循环）；实板已刷写（`Dec 2 2026T10:42:31Z`）并端到端验证 `/debug/snapshot`、旋转、未静音在线与跨仓库 `acceptance-audit` **PASS**。
