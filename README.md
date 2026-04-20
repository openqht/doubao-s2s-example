# 豆包实时语音对话 — 端到端实时语音大模型 Web Demo

基于火山引擎**豆包端到端实时语音大模型 (RealtimeAPI)** 构建的 Web 语音交互 Demo。

支持 **全双工**（自由对话、服务端 VAD）和 **半双工**（按住说话 Push-to-Talk）两种交互模式，可部署到云服务器通过浏览器远程访问。

## 功能特性

- 实时语音对话 — 与豆包 AI 进行低延迟的端到端语音交互
- 全双工模式 — 麦克风持续开启，服务端自动检测说话起止，支持打断
- 半双工模式 — 按住按钮录音，松开后等待回复
- 文字输入 — 通过 ChatTextQuery 发送文字消息
- 多模型版本 — 支持 O / O2.0 / SC / SC2.0 四个版本在线切换
- 多音色 — SC2.0 共 21 个克隆音色，O/O2.0 提供 4 个精品音色
- 角色描述 — 自定义 AI 人设（character_manifest / system_role）

## 架构

```
浏览器                    FastAPI 后端                  火山引擎
(Web Audio + JS)  ←WS→  (Python 代理)  ←WS 二进制协议→  RealtimeAPI
   JSON + PCM              编解码转发              wss://openspeech...
```

浏览器通过 WebSocket 连接 FastAPI 后端，后端作为代理将消息转为火山引擎自定义二进制协议进行转发。

- 上行音频：浏览器 AudioWorklet 采集麦克风，重采样到 16 kHz / Int16 PCM，通过 WebSocket 发送到后端
- 下行音频：服务端返回 PCM (24 kHz / Int16 LE) 音频，后端透传到浏览器，浏览器通过 Web Audio API 播放

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置 API 凭证

```bash
cp .env.example .env
```

编辑 `.env` 文件，填入在 [火山引擎控制台](https://console.volcengine.com/speech/app) 获取的凭证：

| 环境变量 | 说明 |
| --- | --- |
| `VOLCENGINE_APP_ID` | 应用 App ID |
| `VOLCENGINE_ACCESS_KEY` | Access Key (Access Token) |

> 获取方式参考 [控制台使用 FAQ - Q1](https://www.volcengine.com/docs/6561/196768)

### 3. 启动服务

```bash
uvicorn server:app --host 0.0.0.0 --port 8000
```

打开浏览器访问 `http://localhost:8000`。

> **注意**：麦克风功能要求安全上下文（localhost 或 HTTPS），本地开发使用 localhost 即可。

## 云服务器部署（HTTPS）

远程访问时浏览器要求 HTTPS 才能使用麦克风，推荐使用 **Nginx 反向代理 + Let's Encrypt** 证书。

### 1. 安装 Nginx 和 Certbot

```bash
# Debian / Ubuntu
sudo apt install nginx certbot python3-certbot-nginx
```

### 2. 配置 Nginx

创建 `/etc/nginx/sites-available/doubao-voice`：

```nginx
server {
    server_name your-domain.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_read_timeout 3600;
        proxy_send_timeout 3600;
    }
}
```

### 3. 启用站点并申请证书

```bash
sudo ln -s /etc/nginx/sites-available/doubao-voice /etc/nginx/sites-enabled/
sudo certbot --nginx -d your-domain.com
sudo systemctl reload nginx
```

### 4. 后台运行应用

```bash
# 使用 nohup
nohup uvicorn server:app --host 127.0.0.1 --port 8000 &

# 或使用 systemd service（推荐生产环境）
```

## 项目结构

```
├── server.py              # FastAPI 后端 — WebSocket 代理、会话管理
├── protocol.py            # 火山引擎二进制协议编解码器
├── static/
│   ├── index.html         # Web UI 页面
│   ├── style.css          # 样式表（暗色主题）
│   ├── app.js             # 前端主逻辑（WebSocket、音频、模式切换）
│   └── audio-processor.js # AudioWorklet 麦克风采集（重采样 + PCM 转换）
├── requirements.txt       # Python 依赖
├── .env.example           # 环境变量模板
└── README.md
```

## 浏览器兼容性

| 浏览器 | 支持 | 说明 |
| --- | --- | --- |
| Chrome / Edge 90+ | 推荐 | 完整支持 |
| Firefox 90+ | 支持 | AudioWorklet 支持良好 |
| Safari 15.4+ | 支持 | 需 HTTPS，AudioWorklet 需 15.4+ |

## 技术要点

- **二进制协议**：实现火山引擎自定义帧格式（4 字节 Header + Event ID + Session ID + Payload）
- **音频采集**：AudioWorklet 捕获麦克风，nearest-neighbour 重采样至 16 kHz，Float32 → Int16 PCM (LE)
- **音频播放**：服务端返回 PCM_S16LE / 24 kHz 音频，浏览器通过 AudioBufferSourceNode 排队播放，支持精确调度无缝衔接
- **打断机制**：收到 ASRInfo 事件时立即清空播放队列，实现自然打断效果
