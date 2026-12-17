# 抖音日报

一个在 Windows 上运行的 Python 工具。它下载配置中博主的抖音作品，在本机转写视频语音、识别图文中的文字，然后生成每位博主一份 Markdown 日报，以及一份带作品统计和全文的跨博主汇总。

下载作品和首次获取模型需要联网。准备好素材与模型后，转写和 OCR 在本机执行，无需付费转写 API。

[查看虚构的日报示例](examples/summary/2026-01-15.md) · [阅读开发笔记](docs/开发笔记.md)

## 执行流程

| 阶段 | 入口 | 输入和输出 |
| --- | --- | --- |
| 下载 | 第三方 `douyin-downloader` | 读取本机博主清单和登录配置，将素材及作品 JSON 写入 `_当天下载/<日期>/`。SQLite 记录下载进度和已下载作品。 |
| 转写 | `transcribe.py` | 使用 faster-whisper 转写视频，生成 `.transcript.txt`。已有 SQLite 记录且转写文件仍存在时会跳过。 |
| 日报 | `aggregate.py` | 按作品发布日期筛选素材，对图文执行 RapidOCR，将视频转写和图文识别写成博主日报，再生成跨博主汇总。 |
| 清理 | `run_daily.py` | 确认预期 Markdown 已生成且没有待补标记，然后清理该日期的临时素材。 |

根目录的批处理脚本负责启动 `_抖音监控工作区/tools/run_daily.py`。主控依次调用各阶段，遇到阶段错误会停止并保留临时素材。

## 安装与运行

开发环境为 Windows 和 Python 3.13。以下命令在命令提示符（CMD）执行，项目和下载器保留在示例目录结构中。

### 1. 获取代码和依赖

```bat
git clone https://github.com/liu123268/douyin-daily-review.git
cd douyin-daily-review
git clone https://github.com/jiji262/douyin-downloader.git
git -C douyin-downloader checkout e224c81b9f0a1f8ce88c15818cb8b0fc295d2bdc
python -m venv .douyin-venv
.douyin-venv\Scripts\python.exe -m pip install -r requirements.txt -r douyin-downloader\requirements.txt
```

批处理和主控通过相对路径寻找项目根目录下的 `.douyin-venv` 和 `douyin-downloader`。已有 Whisper small 模型时，可以放在 `models/faster-whisper-small/`。没有本地模型时，首次处理视频会下载模型。默认下载镜像由 `HF_ENDPOINT` 控制。

### 2. 创建本地配置

```bat
copy "_抖音监控工作区\tools\bloggers.example.yml" "_抖音监控工作区\tools\bloggers.yml"
copy "_抖音监控工作区\tools\downloader_config.example.yml" "_抖音监控工作区\tools\downloader_config.yml"
```

在 `bloggers.yml` 中填写博主昵称和主页 URL。昵称建议与抖音主页一致，因为汇总脚本会用作品 JSON 中的作者昵称归类。主页 URL 形如 `https://www.douyin.com/user/<sec_uid>`，请从浏览器地址栏复制。

下载器读取 `downloader_config.yml` 中的本地登录配置。要通过浏览器登录，先为上游登录工具安装 Playwright 和 Chromium，然后运行根目录的 `刷新登录Cookie.bat`。

```bat
.douyin-venv\Scripts\python.exe -m pip install playwright
.douyin-venv\Scripts\python.exe -m playwright install chromium
```

已有可用的本地登录配置时可以直接运行日报。真实 Cookie 和博主清单都由 Git 忽略。使用前请确认你有权下载和处理相关作品。

### 3. 生成日报

- 双击 `一键启动.bat` 生成当天日报，并在成功后打开汇总。
- 双击 `获取昨日日报.bat` 处理昨日作品。
- 单人日报保存在 `抖音监控/<博主>/YYYY-MM-DD.md`。汇总保存在 `汇总/YYYY-MM-DD.md`。

```bat
.douyin-venv\Scripts\python.exe "_抖音监控工作区\tools\run_daily.py" --help
.douyin-venv\Scripts\python.exe "_抖音监控工作区\tools\run_daily.py" --keep-downloads
.douyin-venv\Scripts\python.exe "_抖音监控工作区\tools\run_daily.py" --cleanup-only --cleanup-dry-run
.douyin-venv\Scripts\python.exe "_抖音监控工作区\tools\diagnose.py"
```

`--keep-downloads` 保留当次原始素材，适合首跑和检查 OCR。清理预览会先检查日报是否齐全。诊断脚本默认只做本地检查，传入 `--download` 才会联网并更新下载状态。

`--target YYYY-MM-DD` 决定素材目录和日报筛选日期。下载仍依赖上游增量记录。补跑历史日期时，如果已有该日素材，使用 `--skip-download --keep-downloads` 从素材重新生成。素材已清理后，请先准备齐完整的当日素材再重新汇总，因为同一天的 Markdown 会被覆盖。

| 返回码 | 含义 |
| --- | --- |
| `0` | 所请求的操作成功。 |
| `2` | 参数无效，或某阶段缺少配置、素材等输入。 |
| `3` | 清理前发现有缺失的日报。 |
| `4` | 清理前发现有待补的转写或 OCR 内容。 |
| `5` | 下载输出显示访问受限或个别博主下载失败。 |

## 项目文件

- `_抖音监控工作区/tools/` 存放主控、转写、汇总、诊断和配置模板。
- `docs/开发笔记.md` 记录 SQLite 去重、下载失败判断和 Windows 编码问题。
- `examples/` 用虚构作品演示生成结果。
- `reorganize.py` 检查运行后形成的目录结构，不会删除文件。

项目使用 [douyin-downloader](https://github.com/jiji262/douyin-downloader)、[faster-whisper](https://github.com/SYSTRAN/faster-whisper) 和 [RapidOCR](https://github.com/RapidAI/RapidOCR)。自动转写和 OCR 可能出现误识别，请按需对照原始素材。
