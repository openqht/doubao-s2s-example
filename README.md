# 豆包实时语音 · 对话 / 同传 / 声音复刻

基于火山引擎豆包语音能力的 Web Demo，在同一个页面内集成三个场景：

| 场景 | 说明 | 底层 API |
| --- | --- | --- |
| 实时对话 | 全双工 / 半双工语音对话，支持 O / O2.0 / SC / SC2.0 四个版本 | `wss://openspeech.bytedance.com/api/v3/realtime/dialogue` |
| 同声传译 | 中/英/日/印尼/西/葡/德/法 + 中英互译，支持 s2s 译文语音 / s2t 仅字幕 | `wss://openspeech.bytedance.com/api/v4/ast/v2/translate` (Protobuf) |
| 声音复刻 | 上传参考音频注册自定义音色 `S_xxx`，自动合并到实时对话的音色下拉 | `/api/v1/mega_tts/audio/upload` + `/api/v1/mega_tts/status` |

## 架构

```
浏览器                       FastAPI 后端                      火山引擎
 ├─ /ws         ──────────►  /realtime 代理  ─── WS 二进制 ──►  RealtimeAPI
 ├─ /translate  ──────────►  /translate 代理 ─── Protobuf ───►  AST v2
 └─ /api/voice  ──────────►  /api/voice REST ─── HTTPS ──────►  MegaTTS Upload/Status
                             voices.json (本地持久化)
```

- 浏览器上行音频：AudioWorklet 采集麦克风，重采样到 **16 kHz / Int16 PCM**
- 对话下行 TTS：PCM_S16LE / 24 kHz
- 同传下行 TTS：PCM_S16LE / 16 kHz（通过 `target_audio.format=pcm`, `rate=16000`）
- 同传协议：每个 WebSocket 帧承载一个 `TranslateRequest` / `TranslateResponse` protobuf 消息

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置 API 凭证

```bash
cp .env.example .env
```

编辑 `.env`，填入在 [火山引擎控制台](https://console.volcengine.com/speech/app) 获取的凭证。
**实时对话 / 同传 / 声音复刻共用同一对 APP_ID / ACCESS_TOKEN。**

| 环境变量 | 说明 |
| --- | --- |
| `VOLCENGINE_APP_ID` | 应用 App ID |
| `VOLCENGINE_ACCESS_KEY` | Access Key (Access Token) |

> 开通能力参考：
> - [RealtimeAPI](https://www.volcengine.com/docs/6561/1594356)
> - [同声传译 2.0](https://www.volcengine.com/docs/6561/1756902)
> - [声音复刻 API V1](https://www.volcengine.com/docs/6561/1305191)
> - [声音复刻下单及使用指南](https://www.volcengine.com/docs/6561/1167802)

### 3. 启动服务

```bash
uvicorn server:app --host 0.0.0.0 --port 8000
```

打开 `http://localhost:8000`，顶部切换「实时对话 / 同声传译 / 声音复刻」。

> 远程访问需 HTTPS（浏览器才允许用麦克风），建议 Nginx + Let's Encrypt（见文末）。

## 功能说明

### 实时对话

- O / O2.0 / SC / SC2.0 四个模型版本在线切换
- 自动按模型版本显隐：`character_manifest` vs `system_role` + `bot_name` + `speaking_style`；`enable_music`（仅 O2.0）、`speech_rate` / `loudness_rate`（仅 2.0 系列）
- SC / SC2.0 下的音色下拉会自动合并 `/api/voice/list` 中状态为 `Success`/`Active` 的自定义声纹
- 文字输入走 `ChatTextQuery`

### 同声传译

- `s2s`：返回原文字幕 + 译文字幕 + 译文语音（PCM 16k/16bit，直接走播放队列）
- `s2t`：仅返回字幕
- 支持语种：zh / en / ja / id / es / pt / de / fr，中英互译需源与目标都选 `zhen`
- 说话人音色：留空则复刻输入音频说话人的声音；也可选官方精品音色
- 受限于 API：**会话内不能切换语言或模式**，需断开重连

### 声音复刻

- 支持 ICL 1.0（`seed-icl-1.0`）和 ICL 2.0（`seed-icl-2.0`），`model_type` 0/1/2/3/4/5 可选
- 音频上传后后端调 `/api/v1/mega_tts/audio/upload` 注册，返回后把 `{speaker_id, status=Training}` 写入 `voices.json`
- 点击「刷新状态」可轮询 `/api/v1/mega_tts/status`；状态变成 `Success`(2) 或 `Active`(4) 即可用
- 本地 `voices.json` 持久化列表；「移除」只从本地删除（服务端未暴露删除接口）

## 项目结构

```
├── server.py                # FastAPI 入口：/ws、/translate、/api/voice/*
├── protocol.py              # RealtimeAPI 二进制协议
├── ast_protocol.py          # AST 2.0 (同传) Protobuf 封装
├── voice_store.py           # 自定义声纹本地持久化 (voices.json)
├── ast_protos/              # AST 2.0 .proto 源码（构建时使用）
├── ast_pb2/                 # protoc 生成的 pb2 Python 绑定（已 checked-in）
├── static/
│   ├── index.html           # Web UI：顶部三场景 tab 切换
│   ├── style.css            # 暗色主题 + 字幕/声纹卡片
│   ├── app.js               # VoiceApp（实时 / 同传 / 声纹上传 三合一）
│   └── audio-processor.js   # AudioWorklet（16 kHz PCM 采集）
├── test_modes*.py           # 实时对话各模型参数回归
├── test_e2e.py              # 实时对话端到端
├── test_translate.py        # 同传端到端
├── test_clone.py            # 声音复刻端到端
├── requirements.txt
└── .env.example
```

### 如需重新生成 pb2

```bash
pip install grpcio-tools   # 或本机已有 protoc
protoc --proto_path=ast_protos --python_out=ast_pb2 \
  ast_protos/common/events.proto \
  ast_protos/common/rpcmeta.proto \
  ast_protos/products/understanding/base/au_base.proto \
  ast_protos/products/understanding/ast/ast_service.proto
find ast_pb2 -type d -exec touch {}/__init__.py \;
```

## FAQ：服务未开通导致的 403

本 Demo 代码层已打通三条链路，但**是否能成功调用取决于账号在火山控制台上对应服务的开通状态**。常见错误与处置：

| 现象 | 含义 | 处置 |
| --- | --- | --- |
| WS `/translate` handshake `HTTP 403` | 账号未开通「同声传译 2.0」，Resource-Id `volc.service_type.10053` 无授权 | 进入 [语音技术控制台 · 同声传译](https://console.volcengine.com/speech/service/10053) 为当前 App ID 开通并订购套餐 |
| `POST /api/voice/upload` 返回 `parameter license not found fro resourceId volc.seedicl.voiceclone` | 账号未开通「声音复刻 API V1」 | 进入 [语音技术控制台 · 声音复刻](https://console.volcengine.com/speech/service/10007)，完成开通 + 购买套餐包（按 speaker_id 数量计费） |
| `/ws` 可以 `StartSession` 但没有音频返回 | 实时对话套餐次数耗尽 / 音色未授权 | 去 [实时对话](https://console.volcengine.com/speech/service/10011) 查配额，或换到已授权音色 |
| 上传复刻的合成音频时收到 `1001 audio too long` / `1002 invalid audio` | 参考音频不合规 | 3–10 秒、单声道、16 kHz/24 kHz WAV/MP3，信噪比高的真人朗读片段 |

开通后**不需要换 App ID / AccessKey**，直接重跑 `python test_translate.py` 或 `python test_clone.py` 即可验证。

### 验证脚本

| 脚本 | 用途 |
| --- | --- |
| `python test_modes.py` | 实时对话四种模型版本的 `StartSession` 参数回归 |
| `python test_translate.py` | 直连 AST v2，发送一段合成 PCM 跑 s2s zh→en |
| `python test_clone.py` | FastAPI TestClient 拉通 list / upload / refresh / delete 全链路 |

## HTTPS 部署（摘要）

```nginx
server {
    server_name your-domain.com;
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_read_timeout 3600;
        proxy_send_timeout 3600;
    }
}
```

```bash
sudo certbot --nginx -d your-domain.com
```

## 浏览器兼容性

| 浏览器 | 支持 |
| --- | --- |
| Chrome / Edge 90+ | ✓ 推荐 |
| Firefox 90+ | ✓ |
| Safari 15.4+ | ✓（需 HTTPS） |
