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
py -3.13 -m venv .douyin-venv
.douyin-venv\Scripts\python.exe -m pip install -r requirements.txt -r douyin-downloader\requirements.txt
```

如果 `py -3.13` 找不到解释器，先用 `python --version` 检查 PATH 中的版本。已是 3.13 时，可以用 `python -m venv .douyin-venv`。也可用已安装的 Python 3.13 可执行文件的完整路径创建环境。

批处理和主控通过相对路径寻找项目根目录下的 `.douyin-venv` 和 `douyin-downloader`。已有 Whisper small 模型时，可以放在 `models/faster-whisper-small/`。没有本地模型时，首次处理视频会下载模型。默认下载镜像由 `HF_ENDPOINT` 控制。

### 2. 创建本地配置

```bat
copy "_抖音监控工作区\tools\bloggers.example.yml" "_抖音监控工作区\tools\bloggers.yml"
copy "_抖音监控工作区\tools\downloader_config.example.yml" "_抖音监控工作区\tools\downloader_config.yml"
```

在 `bloggers.yml` 中填写博主昵称和主页 URL。新增博主时，在原来的 `bloggers:` 列表下追加一组 `name` 和 `url`。第一次配置时，用下面的列表格式替换模板中的 `bloggers: []`。

```yaml
bloggers:
  - name: 第一位博主昵称
    url: https://www.douyin.com/user/REPLACE_WITH_FIRST_SEC_UID
  - name: 新增博主昵称
    url: https://www.douyin.com/user/REPLACE_WITH_SECOND_SEC_UID
```

把示例昵称和 URL 换成实际值。昵称用于匹配作品作者和创建日报目录，填写抖音主页显示的昵称，并在清单中保持唯一。主页 URL 可以从浏览器地址栏复制，其中 `sec_uid` 是 `/user/` 后的账户标识。保存后检查清单格式：

```bat
.douyin-venv\Scripts\python.exe "_抖音监控工作区\tools\diagnose.py" --check-bloggers
```

这一检查只读取博主清单。通过后，在下一次正常运行时查看 `汇总/YYYY-MM-DD.md`，确认统计表中出现新增博主。它可能显示当天没有发现新作品，作品数还取决于发布日期、下载结果和增量状态。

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

## 离线试跑

想先看日报能否生成时，可以直接用仓库中的虚构作品。只需要 Python 3.13 和 PyYAML，无需抖音登录、第三方下载器或模型。还没有虚拟环境时先执行 `py -3.13 -m venv .douyin-venv`。

```bat
.douyin-venv\Scripts\python.exe -m pip install PyYAML==6.0.3
.douyin-venv\Scripts\python.exe "_抖音监控工作区\tools\aggregate.py" --root examples\input --bloggers examples\bloggers.yml --date 2026-01-15 --output-root "_抖音监控工作区\tmp\demo\bloggers" --summary-root "_抖音监控工作区\tmp\demo\summary"
```

打开 `_抖音监控工作区/tmp/demo/summary/2026-01-15.md`，应看到一位博主有一条视频转写，另一位的作品数为零。示例读取已写好的转写文字，验证的是 Markdown 汇总阶段。

## 项目文件

- `_抖音监控工作区/tools/` 存放主控、转写、汇总、诊断和配置模板。
- `docs/开发笔记.md` 记录 SQLite 去重、下载失败判断和 Windows 编码问题。
- `AGENTS.md` 提供给维护此仓库的 AI 和协作者，说明入口、添加博主的步骤和公开文件范围。
- `examples/` 包含可运行的虚构输入和生成结果。
- `reorganize.py` 检查运行后形成的目录结构，不会删除文件。

项目使用 [douyin-downloader](https://github.com/jiji262/douyin-downloader)、[faster-whisper](https://github.com/SYSTRAN/faster-whisper) 和 [RapidOCR](https://github.com/RapidAI/RapidOCR)。自动转写和 OCR 可能出现误识别，请按需对照原始素材。
