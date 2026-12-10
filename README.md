# Claude Video 效率增强器

这是更省算力的视频识别方案 skill：Claude Video 效率增强器。它在本地从视频里挑出有信息的画面，拼成少量带时间码和格号的图，让能看图的 AI 识别视频里发生了什么，以及屏幕上写了什么。某一格的字看不清，可以单独放大。某一段漏了，可以只补看那几秒。原视频默认留在本地。

在视频识别的基础上，它提高了效率，并节省了算力。同一批 44 帧拼成 3 张图交给模型，不必拆成 44 张逐张读取，两边都答对 14 题中的 13 题。按 Claude 标准分辨率档估算，视觉输入从 25,688 降到 2,940，大约少 88.6%。识别同样的内容，交给模型的图片从 44 张降到 3 张，效率因此提高了。

项目附带一段 20 秒的教程。程序从中保留 8 帧，拼成 1 张图。第 003 格是只出现 0.75 秒的错误码 E417，第 004 格显示重试时批量值改成了 12。格号和时间都可以回到原片核对。

![教程拼图：8 格带时间码，第 003 格是只出现 0.75 秒的 E417](demo/preview.jpg)

## 对照结果

两段样片、14 道题，用同一个模型比较。同一批 44 帧，拼成 3 张图和拆成 44 张图，都答对 13 题。按 Claude 标准分辨率档估算，视觉输入从 25,688 降到 2,940，大约少 88.6%。这是估算，不是账单。

默认方案漏掉了大约第 13 秒的一个人物细节。只对那一小段再补 1 张图之后，14 题都答对了。补看后一共 4 张图，视觉输入估算 3,200。

这些数字来自项目自己的对照实验，每组只评了一次。样片、题目和限制见 [实验报告](BENCHMARK.md)。

- 只问“说了什么”时，可以只读字幕，不发图。要看屏幕上的字，会优先抓住局部变化。要核对某一秒，就只在那一段加密采样。
- 抽帧、拼图、放大都在本地完成。上传到云端需要你加上 `--send`。用 `--count` 向 Anthropic 统计用量时，也会发出选定的拼图和字幕。
- 能运行本地命令、读文件、看图的工具都可以用，例如 Claude、Codex。不能看图时，仍可读取字幕。

## 安装和使用

项目附带 [演示视频](demo/tutorial.mp4) 和同名 [字幕](demo/tutorial.srt)。下面的命令都在项目目录里执行。

Windows 需要 Python 3.11 或更高版本。启动器也能识别 Codex 随附的 Python。第一次运行 `setup` 会把依赖下载到项目里的 `.cvb-deps`。

```powershell
.\cvb.cmd setup
.\cvb.cmd prepare ".\demo\tutorial.mp4"
```

macOS 或 Linux：

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/cvb.py prepare demo/tutorial.mp4
```

命令返回的 JSON 里，`pack` 是证据目录。打开其中的 `boards/board_001.jpg` 和 `index.txt`。然后把整个项目交给 AI，让它先读 [SKILL.md](SKILL.md)，再问：

> 按这个项目的 SKILL.md 看 demo/tutorial.mp4。哪个步骤报了什么错？重试改了哪个参数？请给我格号和时间。

## 不同问题怎么用

| 想知道什么 | 怎么运行 | 得到什么 |
|---|---|---|
| 演讲里说了什么 | `prepare talk.mp4 --mode speech` | 只处理字幕或本地转写，不发图 |
| 整段视频发生了什么 | `prepare clip.mp4` | 自动选帧并拼成少量拼图，默认至多 36 帧、4 张图 |
| 屏幕上的字或代码是什么 | `prepare demo.mp4 --focus text` | 优先捕获局部变化，细节格子更大 |
| 第 13 秒附近一闪而过的是什么 | `prepare clip.mp4 --mode verify --start 12.5 --end 13.75` | 只在这一段加密采样，时间仍对齐原片 |
| 某一格的小字看不清 | `zoom "证据目录" --id 3` | 从源片取出这一格的原始分辨率 PNG |
| 只想发一张图 | `prepare clip.mp4 --max-boards 1 --vision-budget 1200` | 同时遵守图片张数和视觉输入估算上限 |
| 想让能直接看视频的模型连声音一起看 | `cloud clip.mp4 --model MODEL --question "……"` | 先只做本地预览；加上 `--send` 后才上传 |

表里的子命令前面加上 `python scripts/cvb.py`，Windows 则用 `.\cvb.cmd`。`--start` 和 `--end` 的单位是秒。

## 隐私

处理视频时，默认在本地完成：

- `prepare` 和 `zoom` 不联网上传原片。
- `cloud` 在没有 `--send` 时只写本地预览，不会初始化网络客户端。
- `ask` 在没有 `--count` 和 `--send` 时也只做本地预览。`--count` 会把选定的拼图和字幕发给 Anthropic 做计数，`--send` 才会生成回答。
- 云端上传成功后，程序会请求删除 Google 上的远程文件。删除失败时，它会提示你到 Google AI Studio 手动删除。

密钥只从环境变量读取：`ANTHROPIC_API_KEY`、`GEMINI_API_KEY`。不要把密钥写进仓库。

## 链接和字幕

- 视频链接需要可选的 `yt-dlp`。已跑通公开 MP4 直链。站点要求登录或限制下载时，改用本地文件。
- 本地字幕会自动找同名或带语言后缀的 UTF-8 SRT/VTT，也可以用 `--subs` 指定。需要语音转写时，另装 `faster-whisper`，并用 `--asr-model` 指向已经下载的本地模型。

## 参考与许可证

镜头代表帧、拼图和按格放大参考 [dsh-video-storyboard](https://github.com/SAOS-3624/dsh-video-storyboard)。录屏去重、局部变化和持久证据参考 [claude-real-video](https://github.com/HUANGCHIHHUNGLeo/claude-real-video)。本地与整片云端两条路线参考 [claude-video](https://github.com/bradautomates/claude-video)。代码在本项目独立实现。

本项目以 [MIT 许可证](LICENSE) 发布。
