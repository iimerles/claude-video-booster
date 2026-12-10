# Claude Video 效率增强器

**让 AI 用更少的图，看懂一段视频。**

一闪而过的错误码、录屏里的小字、只出现一瞬的画面，最容易在抽帧时被漏掉。把几十张截图一张张交给模型，又贵又慢。

这个项目先在你自己的电脑上挑出有信息的画面，拼成少量带时间码和格号的拼图。能看图的 AI 先看拼图；哪个字看不清，就放大那一格；哪个瞬间漏了，就回到那几秒补看。原视频默认留在本地。

下面是随项目提供的 20 秒教程。程序从 7 个界面状态中保留 8 帧，拼成 **1 张图**。第 003 格记录了只出现 0.75 秒的 **E417**，第 004 格显示重试时的批量值改为 12。时间和格号都能回到原片核对。

![教程拼图：8 格带时间码，第 003 格是只出现 0.75 秒的 E417](demo/preview.jpg)

## 它强在哪

- **同样的画面，图更少。** 两段样片、14 道题、同一个模型。同一批 44 帧，拼成 3 张图和拆成 44 张散图，都答对 13 题。视觉输入估算从 25,688 降到 2,940，大约少了 88.6%。这是按 Claude 标准分辨率档估算的，不是账单。
- **漏了就补，而不是从头再看。** 默认方案漏掉了约第 13 秒的一个人物细节。只对那一小段再补 1 张图，14 题全部答对。补看后是 4 张图，视觉输入估算 3,200。
- **按问题决定看多少。** 只问“说了什么”，可以只读字幕，不发图。要看屏幕上的字，就优先抓住局部变化。要核对某一秒，就只加密那一段。
- **默认不上传。** 抽帧、拼图、放大都在本地完成。云端上传要你明确加上 `--send`。向 Anthropic 做用量计数时，`--count` 也会发出选定的拼图和字幕。
- **不绑某一家 Agent。** 能运行本地命令、读文件、看图的宿主都可以用，例如 Claude、Codex。没有视觉能力的宿主仍可读取字幕。

数字来自项目自己的对照实验，每组只评了一次。样片、题目和限制见 [实验报告](BENCHMARK.md)。

## 三步用起来

项目附带 [演示视频](demo/tutorial.mp4) 和同名 [字幕](demo/tutorial.srt)。下面的命令都在项目目录里执行。

**Windows** 需要 Python 3.11+。启动器也能识别 Codex 随附的 Python。第一次运行 `setup` 会把依赖下载到项目里的 `.cvb-deps`，这个目录不会进入公开仓库。

```powershell
.\cvb.cmd setup
.\cvb.cmd prepare ".\demo\tutorial.mp4"
```

**macOS 或 Linux**

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/cvb.py prepare demo/tutorial.mp4
```

命令返回的 JSON 里，`pack` 是证据目录。打开其中的 `boards/board_001.jpg` 和 `index.txt`。然后把整个项目交给 Agent，让它先读 [SKILL.md](SKILL.md)，再问：

> 按这个项目的 SKILL.md 看 demo/tutorial.mp4。哪个步骤报了什么错？重试改了哪个参数？请给我格号和时间。

## 按问题花预算

| 想知道什么 | 怎么运行 | 得到什么 |
|---|---|---|
| 演讲里说了什么 | `prepare talk.mp4 --mode speech` | 只处理字幕或本地转写，不发图 |
| 整段视频发生了什么 | `prepare clip.mp4` | 自动选帧并拼成紧凑拼图，默认至多 36 帧、4 张图 |
| 屏幕上的字或代码是什么 | `prepare demo.mp4 --focus text` | 优先捕获局部变化，细节格子更大 |
| 第 13 秒附近一闪而过的是什么 | `prepare clip.mp4 --mode verify --start 12.5 --end 13.75` | 只在这一段加密采样，时间仍对齐原片 |
| 某一格的小字看不清 | `zoom "证据目录" --id 3` | 从源片取出这一格的原始分辨率 PNG |
| 额度只够发一张图 | `prepare clip.mp4 --max-boards 1 --vision-budget 1200` | 同时遵守图片张数和视觉输入估算上限 |
| 想让原生视频模型连声音一起看 | `cloud clip.mp4 --model MODEL --question "……"` | 先只做本地预览；你加上 `--send` 后才上传 |

表里的子命令前面加上 `python scripts/cvb.py`，Windows 则用 `.\cvb.cmd`。`--start` 和 `--end` 的单位是秒。

## 隐私：公开内容和本地内容分开

公开仓库只放程序、说明、合成教程和实验报告。下面这些留在你自己的电脑上，不随仓库发布：

- 本机项目归档、交流原稿和各轮实验的中间文件
- Windows 依赖目录 `.cvb-deps`
- 你处理过的视频，以及程序生成的证据目录
- API 密钥和 `.env`

处理视频时，默认路径也是本地的：

- `prepare` 和 `zoom` 不联网上传原片。
- `cloud` 在没有 `--send` 时只写本地预览，不会初始化网络客户端。
- `ask` 在没有 `--count` 和 `--send` 时也只做本地预览。`--count` 会把选定的拼图和字幕发给 Anthropic 做计数，`--send` 才会生成回答。
- 云端上传成功后，程序会请求删除 Google 上的远程文件。删除失败时，它会提示你到 Google AI Studio 手动删除。

密钥只从环境变量读取：`ANTHROPIC_API_KEY`、`GEMINI_API_KEY`。不要把密钥写进仓库。

## 链接和字幕

- **视频链接**需要可选的 `yt-dlp`。已跑通公开 MP4 直链。站点要求登录或限制下载时，改用本地文件。
- **本地字幕**会自动找同名或带语言后缀的 UTF-8 SRT/VTT，也可以用 `--subs` 指定。需要语音转写时，另装 `faster-whisper`，并用 `--asr-model` 指向已经下载的本地模型。

## 思路来源与许可证

镜头代表帧、拼图和按格放大参考 [dsh-video-storyboard](https://github.com/SAOS-3624/dsh-video-storyboard)。录屏去重、局部变化和持久证据参考 [claude-real-video](https://github.com/HUANGCHIHHUNGLeo/claude-real-video)。本地与整片云端两条路线参考 [claude-video](https://github.com/bradautomates/claude-video)。代码在本项目独立实现。

本项目以 [MIT 许可证](LICENSE) 发布。
