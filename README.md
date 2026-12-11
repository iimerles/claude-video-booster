# Claude Video 效率增强器

这是更省算力的视频识别方案 skill：Claude Video 效率增强器。

本地从视频里挑出关键画面，拼成少量带时间码的图，交给 Claude、Codex 等能看图、能跑本地命令的工具；原片默认不上传。

20 秒[演示](demo/tutorial.mp4)的输出：8 帧拼成 1 张图；红框是约 0.75 秒的错误码 E417。

![演示拼图与第 003 格 E417 局部](demo/preview.jpg)

## 安装

需要 Python 3.11+。在项目根目录执行。

**Windows**（也可识别 Codex 随附的 Python；第一次 `setup` 会把依赖装到 `.cvb-deps`）：

```powershell
.\cvb.cmd setup
.\cvb.cmd prepare ".\demo\tutorial.mp4"
```

**macOS / Linux：**

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/cvb.py prepare demo/tutorial.mp4
```

## 用法

命令返回的 JSON 里，`pack` 是证据目录。打开 `boards/board_001.jpg` 和 `index.txt`，把本仓库交给 AI，让它先读 [SKILL.md](SKILL.md)，再问：

> 按这个项目的 SKILL.md 看 demo/tutorial.mp4。哪个步骤报了什么错？重试改了哪个参数？请给出格号和时间。

演示视频和同名[字幕](demo/tutorial.srt)在 `demo/`。只关心「说了什么」时，用下面的 `--mode speech`，可以不发图。

## 效果对照

两段样片、14 道题，同一模型。同一批 44 帧两种读法得分相同，视觉输入差很多：

| 输入方式 | 图片 | 视觉 token 估算 | 得分 |
|---|---:|---:|---:|
| 同一批 44 帧，逐张读取 | 44 | 25,688 | 13 / 14 |
| 同一批 44 帧，拼成少量图（默认） | 3 | 2,940 | 13 / 14 |
| 默认首轮后再补 1 张图 | 4 | 3,200 | 14 / 14 |

视觉 token 按 Claude 标准分辨率档估算，不是账单；每组只评了一次。默认首轮漏掉约第 13 秒的一个人物细节，对该小段补看后得到第三行。样片、题目与限制见 [实验报告](BENCHMARK.md)。

## 按问题选命令

表里的子命令前面加上 `python scripts/cvb.py`（Windows 用 `.\cvb.cmd`）。`--start` / `--end` 单位是秒。

| 想知道什么 | 怎么运行 | 得到什么 |
|---|---|---|
| 演讲里说了什么 | `prepare talk.mp4 --mode speech` | 只处理字幕或本地转写，不发图 |
| 整段视频发生了什么 | `prepare clip.mp4` | 自动选帧并拼成少量拼图，默认至多 36 帧、4 张图 |
| 屏幕上的字或代码是什么 | `prepare demo.mp4 --focus text` | 优先捕获局部变化，细节格子更大 |
| 第 13 秒附近一闪而过的是什么 | `prepare clip.mp4 --mode verify --start 12.5 --end 13.75` | 只在这一段加密采样，时间仍对齐原片 |
| 某一格的小字看不清 | `zoom "证据目录" --id 3` | 从源片取出这一格的原始分辨率 PNG |
| 只想发一张图 | `prepare clip.mp4 --max-boards 1 --vision-budget 1200` | 同时遵守图片张数和视觉输入估算上限 |
| 想让能直接看视频的模型连声音一起看 | `cloud clip.mp4 --model MODEL --question "……"` | 先只做本地预览；加上 `--send` 后才上传 |

`--focus text` 在 `--sampler uniform` 时不改变抽帧时刻，只影响拼图布局（格子更大）。

完整参数见 `python scripts/cvb.py prepare --help`（以及 `zoom` / `cloud` / `ask`）。

## 隐私

默认都在本地完成：

- `prepare` 和 `zoom` 不联网上传原片。
- `cloud` 没有 `--send` 时只写本地预览，不会初始化网络客户端。
- `ask` 没有 `--count` / `--send` 时也只做本地预览。`--count` 会把选定的拼图和字幕发给 Anthropic 做计数，`--send` 才会生成回答。
- 云端上传成功后，程序会请求删除 Google 上的远程文件；删除失败时会提示你到 Google AI Studio 手动删除。

密钥只从环境变量读取：`ANTHROPIC_API_KEY`、`GEMINI_API_KEY`。不要把密钥写进仓库。

## 可选依赖

核心流程只需 `requirements.txt`。下面这些按需安装：

| 用途 | 安装 |
|---|---|
| 视频链接下载 | `python -m pip install yt-dlp`（Windows 的 `cvb.cmd setup` 已包含） |
| 读取内嵌字幕 | 系统 PATH 上的 `ffmpeg` |
| 本地语音转写 | `python -m pip install faster-whisper`，再用 `--asr-model` 指向本地模型目录 |
| `cloud --send` | `python -m pip install 'google-genai>=1.0'` |

## 链接和字幕

- 视频链接需要 `yt-dlp`。已跑通公开 MP4 直链；站点要求登录或限制下载时，改用本地文件。
- 本地字幕会自动找同名或带语言后缀的 UTF-8 SRT/VTT，也可用 `--subs` 指定。内嵌字幕需要 `ffmpeg`。需要语音转写时，另装 `faster-whisper`，并用 `--asr-model` 指向已下载的本地模型目录。

## 参考与许可证

镜头代表帧、拼图和按格放大参考 [dsh-video-storyboard](https://github.com/SAOS-3624/dsh-video-storyboard)。录屏去重、局部变化和持久证据参考 [claude-real-video](https://github.com/HUANGCHIHHUNGLeo/claude-real-video)。本地与整片云端两条路线参考 [claude-video](https://github.com/bradautomates/claude-video)。代码在本项目独立实现。

本项目以 [MIT 许可证](LICENSE) 发布。
