# 抖音日报维护指南

先读根目录的 [README](README.md)。安装依赖、配置登录、运行日报和离线试跑都从这里开始。[开发笔记](docs/开发笔记.md) 解释 SQLite 增量下载、转写和清理的设计。

## 入口和数据流

- 根目录的 `一键启动.bat` 和 `获取昨日日报.bat` 调用 `_抖音监控工作区/tools/run_daily.py`。主控读取同目录的 `bloggers.yml`，把清单传给上游下载器，并让汇总器用该清单生成日报表格。
- `transcribe.py` 将视频转成文本，`aggregate.py` 用作品 JSON、转写和图片生成 Markdown。按日期和博主名称在 `抖音监控/` 和 `汇总/` 中查找成品。
- 全流程依赖 Windows、Python 3.13、本地虚拟环境和 README 固定版本的上游下载器。先跑 README 的离线示例，可以在没有抖音登录、没有下载器和模型的情况下验证汇总。

## 新增博主

1. 查看本机的 `_抖音监控工作区/tools/bloggers.yml`。首次配置时，从同目录的 `bloggers.example.yml` 复制。
2. 在同一个 `bloggers:` 列表下追加一项，保留已有博主。填写与抖音主页一致的昵称 `name`，以及形如 `https://www.douyin.com/user/<sec_uid>` 的完整主页 `url`。只有昵称或分享短链时，请先确认完整主页。昵称用于归类和创建目录，应在清单里唯一。
3. 按 README 运行 `diagnose.py --check-bloggers`。检查通过后，用户需要更新日报时，可以正常启动主控。首跑用 `--keep-downloads` 保留素材，再检查汇总是否包含新增博主以及作品是否归到了正确的昵称。

## 提交范围

- 提交源码、批处理、相对路径的运行说明、带占位值的配置模板和虚构示例。
- `bloggers.yml`、`downloader_config.yml`、登录 Cookie、运行日志与临时配置、SQLite、下载素材、用户真实日报、模型和虚拟环境属于本机文件。发布前用 `git status --short` 和 `git ls-files` 核对。模板的 `cookies` 保持为空。
- 下载会联网并推进 SQLite 增量状态，普通日报运行可能清理当天素材。想确认代码和配置时，优先用离线示例、`--check-bloggers` 或清理预览。同一天再次生成会覆盖日报。
