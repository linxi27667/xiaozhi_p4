# xiaozhi_p4

[![Release](https://img.shields.io/badge/Release-v1.0.0-2E8B57.svg)](#) [![Award](https://img.shields.io/badge/Award-National_2nd_Prize-D97706.svg)](#) [![SoC](https://img.shields.io/badge/ESP--IDF-ESP32--P4_%7C_C6_%7C_S3-E7352C.svg)](#) [![GUI](https://img.shields.io/badge/GUI-LVGL_9_%2B_MCP-0A66C2.svg)](#) [![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

基于 **小智 AI** 框架的 **ESP32-P4** 语音主机工程：大模型语音交互 + MCP 设备控制 + LVGL 智能家居面板，并配套楼层从机（分布式 IoT）。

上游小智通用说明见 `README_zh.md`；本 README 描述**本仓库落地形态**（P4 板级、家居面板、从机）。

## 系统架构图

```mermaid
flowchart TB
  USER[用户语音 / 触控屏]
  USER --> HOST

  subgraph HOST["主机 ESP32-P4 Function-EV-Board"]
    SR[离线唤醒 ESP-SR]
    LLM[流式 ASR + LLM + TTS]
    MCP[MCP Server\n设备/家居工具]
    UI[LVGL Shell\n小智聊天 | 智能家居面板]
    DISP[MIPI LCD 1024x600 + 触摸]
    NET[Wi-Fi Remote / ESP-Hosted]
    SR --> LLM --> MCP
    LLM --> UI --> DISP
    MCP --> UI
    NET --> LLM
  end

  subgraph SLAVES["slave/ 楼层从机"]
    F1[xiaozhi_slave_Firstfloor]
    F2[xiaozhi_slave_Secondfloor]
    F3[xiaozhi_slave_Thirdfloor]
  end

  MCP -->|ESP-NOW / IoT 指令| F1 & F2 & F3
  F1 & F2 & F3 -->|状态/心跳| MCP
```

## 功能框图

```mermaid
flowchart LR
  WAKE[唤醒词] --> CHAT[对话与意图]
  CHAT --> TOOL[MCP 工具调用]
  TOOL --> LIGHT[灯 / 继电器]
  TOOL --> SERVO[舵机 / 晾衣架等]
  TOOL --> SCENE[场景联动]
  PANEL[家居控制面板] --> TOOL
  CHAT --> SCREEN[表情 / 字幕显示]
  OTA[OTA / Assets] --> HOSTFW[主机固件]
```

## 仓库结构

本项目已清理临时构建/编辑器缓存并按毕业设计中期检查标准整理为清晰结构：

| 路径 | 说明 |
|------|------|
| `main/` | 小智主程序：application、音频、显示、mcp_server、smart_home、boards |
| `shared/` | P4 主机与 S3 从机共享的二进制 IoT 线协议头文件（`mqtt_iot_protocol.h`） |
| `slave/` | 一/二/三楼 ESP32-S3 从机工程（独立 ESP-IDF 工程） |
| `partitions/` | v2 分区表（与 v1 OTA 不兼容） |
| `tf_card_assets/` | TF 卡智能家居界面图标、天气卡与静态资源包 |
| `docs/PLAN.md` | P4 + LVGL 智能家居融合架构与 FreeRTOS 分层实施总计划 |
| `READ_DOC.md` | P4 + LVGL 家居面板融合可行性评估与技术路线文档 |
| `docs/` | 协议说明、UI 重构方案与赛题优化文档 |
| `tests/` / `scripts/` / `tools/` | 单元测试、构建脚本与 MQTT 从机模拟调试工具 |
| `PPT/` | 项目答辩讲稿、演示配图与汇报材料 |
| `sdkconfig.defaults.esp32p4` | P4 默认配置 |
| `README_zh.md` | 上游小智功能与硬件列表 |

## 构建提示

- 目标芯片：`esp32p4`
- 构建产物：仓库根 `build/`，镜像 `build/xiaozhi.bin`（见 `AGENTS.md`）

```bat
idf.py set-target esp32p4
idf.py build
```

## 里程碑说明（v1.0.0）

- **主机形态**：ESP32-P4 Function-EV-Board + 1024×600 MIPI 触控屏，融合小智 AI 语音对话、MCP 工具调用与 LVGL 9 智能家居中控面板。
- **分布式从机**：`slave/` 下包含一/二/三楼 ESP32-S3 独立从机工程，与主机共享 `shared/mqtt_iot_protocol.h` 线协议；烧录从机前请先在各楼层 `main/APP/Src/app_wifi.c` 配置现场 Wi-Fi 凭证。
- **开源许可**：[MIT License](LICENSE)。

## 远程

```text
origin → https://github.com/linxi27667/xiaozhi_p4.git
```
