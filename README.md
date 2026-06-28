# Claudio FM — AI 个性化音乐电台

一个由 AI DJ 驱动的个性化音乐电台应用。用户通过自然语言与 DJ 对话，AI 理解你的心情和偏好，自动从网易云音乐搜索并播放匹配的歌曲。

## 功能特点

- 自然语言点歌：告诉 DJ 你想听什么，AI 自动理解并搜索播放
- 时段感知：根据早晨/工作/午休/傍晚/深夜自动调整推荐风格
- 偏好记忆：记住你喜欢和不喜欢的风格、歌手
- TTS 语音播报：DJ 用语音回应你的请求
- WebSocket 实时通信：低延迟的交互体验
- 播放队列管理：自动排队，支持跳过/喜欢/不喜欢

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | Next.js + React + TypeScript + Tailwind CSS |
| 后端 | FastAPI + SQLAlchemy + Pydantic |
| AI 引擎 | DeepSeek API (OpenAI 兼容格式) |
| 语音合成 | Fish Audio TTS API |
| 音乐源 | NeteaseCloudMusicApi (本地部署) |
| 实时通信 | WebSocket |
| 数据库 | SQLite (可迁移 PostgreSQL) |

## 架构概览

```
┌─────────────┐     WebSocket/HTTP     ┌──────────────┐
│  Next.js    │ ◄──────────────────────►│  FastAPI     │
│  Frontend   │                         │  Backend     │
└─────────────┘                         └──────┬───────┘
                                               │
                          ┌────────────────────┼────────────────────┐
                          │                    │                    │
                   ┌──────▼──────┐    ┌───────▼───────┐    ┌──────▼──────┐
                   │ DeepSeek AI │    │ NCM API       │    │ Fish TTS    │
                   │ (DJ 大脑)    │    │ (音乐搜索/播放) │    │ (语音合成)   │
                   └─────────────┘    └───────────────┘    └─────────────┘
```

## 环境要求

- Python 3.10+
- Node.js 18+
- NeteaseCloudMusicApi 实例 (本地或远程)

## API 配置

### 1. DeepSeek API (AI DJ 引擎)

DeepSeek 提供 AI 对话能力，负责理解用户意图并决定播放什么歌曲。

1. 前往 [DeepSeek 开放平台](https://platform.deepseek.com/) 注册账号
2. 创建 API Key
3. 在后端 `.env` 文件中配置：

```env
CLAUDE_API_KEY=sk-your-deepseek-api-key
CLAUDE_MODEL=deepseek-chat
```

> 注意：变量名为 `CLAUDE_API_KEY` 是历史原因，实际调用的是 DeepSeek API。

### 2. Fish Audio TTS (语音合成)

Fish Audio 提供中文 TTS 语音合成，让 DJ 用语音回应用户。

1. 前往 [Fish Audio](https://fish.audio/) 注册账号
2. 获取 API Key
3. 选择或创建一个语音模型，获取 Voice ID
4. 在后端 `.env` 文件中配置：

```env
FISH_TTS_API_KEY=your-fish-audio-api-key
FISH_TTS_VOICE_ID=your-voice-model-id
```

> 如果不配置 TTS，应用仍可正常运行，只是没有语音播报功能。

### 3. NeteaseCloudMusicApi (音乐源)

使用开源的 [NeteaseCloudMusicApi](https://github.com/Binaryify/NeteaseCloudMusicApi) 作为音乐搜索和播放源。

#### 本地部署

```bash
git clone https://github.com/Binaryify/NeteaseCloudMusicApi.git
cd NeteaseCloudMusicApi
npm install
node app.js
```

默认运行在 `http://localhost:3000`。

#### 配置

```env
NCM_API_URL=http://localhost:3000
```

> 如果 NCM API 部署在远程服务器，需要配置 SSH 隧道或直接填写远程地址。

### 4. JWT 密钥

用于用户认证的 JWT 签名密钥：

```env
JWT_SECRET=your-random-secret-key-at-least-32-chars
```

生成随机密钥：

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

## 完整 .env 示例

```env
# AI 引擎 (DeepSeek)
CLAUDE_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxx
CLAUDE_MODEL=deepseek-chat

# TTS 语音合成 (Fish Audio) — 可选
FISH_TTS_API_KEY=xxxxxxxxxxxxxxxxxxxxxxxx
FISH_TTS_VOICE_ID=xxxxxxxxxxxxxxxxxxxxxxxx

# 音乐源 (NeteaseCloudMusicApi)
NCM_API_URL=http://localhost:3000

# 认证
JWT_SECRET=your-random-secret-key

# 服务配置
HOST=0.0.0.0
PORT=8000
```

## 快速开始

### 后端

```bash
cd backend
pip install -r requirements.txt
cp .env.example .env  # 编辑 .env 填入你的 API Key
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### 前端

```bash
cd frontend
npm install
# 编辑 .env.local 设置后端地址
echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > .env.local
npm run dev
```

打开浏览器访问 `http://localhost:3000`。

## 项目结构

```
docs/
├── requirements.md              # 完整产品需求文档
├── orchestrator_new.py          # AI 编排器 (带 Tool Use)
├── orchestrator_deepseek.py     # DeepSeek 编排器 (带工具调用)
├── orchestrator_notool.py       # DeepSeek 编排器 (无工具，纯 JSON 输出)
├── context_builder_new.py       # 上下文构建器
├── ncm_new.py                   # 网易云音乐服务
├── radio_api.py                 # 后端 API 路由
├── tts_service.py               # TTS 语音合成服务
├── scheduler_service.py         # 时段调度器
├── ws.ts                        # 前端 WebSocket 客户端
├── player_store_new.ts          # 前端播放器状态管理
├── page_new.tsx / page.tsx      # 前端主页面
├── chat_store_new.ts            # 前端聊天状态
├── jiagou.png                   # 架构图
└── default.jpg                  # 默认封面图
```

## 使用方式

1. 注册/登录后进入主界面
2. 在输入框中输入你想听的内容，例如：
   - "来点轻松的爵士乐"
   - "适合深夜写代码的电子音乐"
   - "周杰伦的歌"
   - "心情不好，来点治愈的"
3. AI DJ 会理解你的需求，搜索并播放匹配的歌曲
4. 使用播放控件可以跳过、喜欢、不喜欢当前歌曲
5. DJ 会根据你的反馈持续优化推荐

## 注意事项

- NeteaseCloudMusicApi 需要登录网易云账号才能获取高质量音频 URL
- DeepSeek API 有免费额度，适合个人使用
- Fish TTS 为可选功能，不影响核心播放体验
- 本项目仅供学习和个人使用

## Credits

The creative inspiration for Claudio FM came from the Douyin creator mmguo.

Reference: https://github.com/bingyanglu/Claudio-FM

## License

MIT
