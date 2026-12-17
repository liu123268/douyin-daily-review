# -*- coding: utf-8 -*-
"""每日执行下载、离线转写、日报生成，并在成功后清理当天原始素材。"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import yaml

# 目录分工：用户只看 抖音监控 下的博主日报 + 根目录的汇总；脚本、数据库放在内部工作区；视频只进当天临时目录。
HERE = Path(__file__).parent.resolve()                         # _抖音监控工作区/tools
WORK_ROOT = HERE.parent                                       # _抖音监控工作区
PROJECT_ROOT = WORK_ROOT.parent                               # D:/DailyReview
BLOGGER_VISIBLE_ROOT = PROJECT_ROOT / "抖音监控"            # 博主日报（保留旧路径）
SUMMARY_VISIBLE_ROOT = PROJECT_ROOT / "汇总"                # 汇总日报（上提到根）
TEMP_ROOT = PROJECT_ROOT / "_当天下载"                      # 下载/转写临时素材
STATE_ROOT = WORK_ROOT / "state"                             # SQLite 状态库
TMP_ROOT = WORK_ROOT / "tmp"                                 # 临时 yml
VENV_PYTHON = PROJECT_ROOT / ".douyin-venv" / "Scripts" / "python.exe"
DOWNLOADER_DIR = PROJECT_ROOT / "douyin-downloader"
MODEL_DIR = PROJECT_ROOT / "models" / "faster-whisper-small"
TRANSCRIBE_SCRIPT = HERE / "transcribe.py"
AGGREGATE_SCRIPT = HERE / "aggregate.py"
DOWNLOADER_CONFIG = HERE / "downloader_config.yml"
BLOGGERS_CONFIG = HERE / "bloggers.yml"


def run(cmd: list[str], cwd: Path | None = None) -> int:
    print("\n[run]", " ".join(cmd))
    result = subprocess.run(cmd, cwd=cwd)
    print(f"[exit] {result.returncode}")
    return result.returncode


# 下载器对单个博主失败只打印一行、整体退出码仍是 0，必须扫描输出才能发现风控。
RISK_PATTERNS = (
    "Download failed for",   # cli/main.py 对单个 URL 失败的固定输出
    "反爬限制",
    "API翻页受限",
    "验证码",
    "登录态已失效",
    "Fatal error",
)
DOWNLOAD_BLOCKED_RC = 5  # 下载阶段检出风控时的退出码


def run_streaming(cmd: list[str], cwd: Path | None = None) -> tuple[int, str]:
    """边跑边把子进程输出实时打到控制台，同时全量收集，便于事后扫描风控信号。

    必须强制子进程用 UTF-8：stdout 被 PIPE 后 Python 不再读 chcp 65001，
    会回退到系统区域设置（GBK），rich 打印 ✓/✗ 时直接 UnicodeEncodeError，
    且 GBK 字节流按 UTF-8 解码会全程乱码。PYTHONUTF8=1 让子进程无视区域设置。
    """
    print("\n[run]", " ".join(cmd))
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.Popen(
        cmd,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    captured: list[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        print(line, end="")
        captured.append(line)
    rc = proc.wait()
    print(f"[exit] {rc}")
    return rc, "".join(captured)


def report_risk_control(output: str, bloggers: list[dict[str, str]]) -> None:
    """检出风控时，把'哪些博主被拦、接下来怎么办'一次性说清楚。"""
    # rich 会把超长行折行（URL 被切成几段），先把换行抹平再提取；
    # 输出形如 "Download failed for {url}: {原因}"，贪婪匹配回溯到最后一个"冒号+空白"，避免被 https: 截断
    flat = output.replace("\r", "").replace("\n", "")
    failed_urls = re.findall(r"Download failed for (\S+):\s", flat)
    url_to_name = {item["url"]: item["name"] for item in bloggers}
    print("\n" + "=" * 60, file=sys.stderr)
    print("[风控] 检测到抖音反爬拦截，本次下载不完整！", file=sys.stderr)
    if failed_urls:
        print("[风控] 受影响的博主：", file=sys.stderr)
        for url in failed_urls:
            name = url_to_name.get(url, "（未在博主列表中匹配到）")
            print(f"  - {name}: {url}", file=sys.stderr)
    print("[风控] 当天素材已保留，未做任何清理。", file=sys.stderr)
    print("[风控] 请检查平台提示和登录状态，恢复正常访问后再重试。", file=sys.stderr)
    print("[风控] 不必担心重复：已下载的作品有 SQLite 增量记录，重跑会自动跳过；", file=sys.stderr)
    print("[风控] 日报 MD 每次全量重新生成，重跑几次都不会重复。", file=sys.stderr)
    print("[风控] 若反复被拦，说明 Cookie 可能失效，需重新登录抖音刷新 Cookie。", file=sys.stderr)
    print("=" * 60, file=sys.stderr)


def load_bloggers() -> list[dict[str, str]]:
    if not BLOGGERS_CONFIG.is_file():
        return []
    data = yaml.safe_load(BLOGGERS_CONFIG.read_text(encoding="utf-8")) or {}
    bloggers = data.get("bloggers", [])
    return [item for item in bloggers if item.get("name") and item.get("url")]


def day_download_root(target_date: str) -> Path:
    return TEMP_ROOT / target_date


def step_download(target_date: str) -> int:
    """把当天下载限定在 _当天下载/YYYY-MM-DD，避免污染用户目录。"""
    bloggers = load_bloggers()
    if not bloggers:
        print(f"[ERROR] 没有配置博主：{BLOGGERS_CONFIG}", file=sys.stderr)
        return 2

    STATE_ROOT.mkdir(parents=True, exist_ok=True)
    day_root = day_download_root(target_date)
    day_root.mkdir(parents=True, exist_ok=True)

    base = yaml.safe_load(DOWNLOADER_CONFIG.read_text(encoding="utf-8")) or {}
    base["link"] = [item["url"] for item in bloggers]
    # 不设 start_time/end_time，让 increase: true + 数据库自行增量
    base["path"] = f"{day_root.as_posix()}/"
    base["database"] = True
    base["database_path"] = (STATE_ROOT / "dy_downloader.db").as_posix()
    # 转写需要音轨；lowest 画质的视频可能没有音频，用 360p 保底
    base["video_quality"] = "360p"
    base["music"] = False
    base["cover"] = True
    base["avatar"] = False
    base["json"] = True
    # 直接赋值覆盖，避免 config.yml 里的旧值生效
    base["number"] = {"post": 20, "like": 0, "mix": 0, "music": 0}
    base["increase"] = {"post": True}
    # 关掉浏览器兜底（弹窗等手动操作会卡住自动流程）
    base["browser_fallback"] = {"enabled": False}
    # 降低并发避免被限流
    base["thread"] = 2
    base["retry_times"] = 3

    TMP_ROOT.mkdir(parents=True, exist_ok=True)
    tmp_yml = TMP_ROOT / f"downloader_{target_date}.yml"
    tmp_yml.write_text(
        yaml.safe_dump(base, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    try:
        # --show-warnings：让"API翻页受限"等 WARNING 也打到控制台，风控扫描才有信号
        rc, output = run_streaming(
            [str(VENV_PYTHON), str(DOWNLOADER_DIR / "run.py"), "-c", str(tmp_yml), "--show-warnings"],
            cwd=DOWNLOADER_DIR,
        )
    finally:
        try:
            tmp_yml.unlink(missing_ok=True)
        except OSError:
            pass

    if rc != 0:
        return rc
    # 退出码 0 也可能有博主被风控（下载器对单 URL 失败只打印不报错），扫描输出兜底
    hits = [pattern for pattern in RISK_PATTERNS if pattern in output]
    if hits:
        report_risk_control(output, bloggers)
        return DOWNLOAD_BLOCKED_RC
    return 0


def step_transcribe(target_date: str) -> int:
    cmd = [
        str(VENV_PYTHON),
        str(TRANSCRIBE_SCRIPT),
        "--root", str(day_download_root(target_date)),
        "--date", target_date,
        "--db", str(STATE_ROOT / "transcribe.db"),
    ]
    if MODEL_DIR.is_dir():
        cmd.extend(["--model", str(MODEL_DIR)])
    return run(cmd)


def step_aggregate(target_date: str) -> int:
    return run([
        str(VENV_PYTHON),
        str(AGGREGATE_SCRIPT),
        "--root", str(day_download_root(target_date)),
        "--output-root", str(BLOGGER_VISIBLE_ROOT),
        "--summary-root", str(SUMMARY_VISIBLE_ROOT),
        "--bloggers", str(BLOGGERS_CONFIG),
        "--date", target_date,
    ])


def expected_outputs(target_date: str) -> list[Path]:
    outputs = [BLOGGER_VISIBLE_ROOT / item["name"] / f"{target_date}.md" for item in load_bloggers()]
    outputs.append(SUMMARY_VISIBLE_ROOT / f"{target_date}.md")
    return outputs


def cleanup_day(target_date: str, dry_run: bool = False) -> int:
    """只有全部 MD 已落盘才清理目标日期目录；任何失败都保留原始素材。"""
    outputs = expected_outputs(target_date)
    missing = [path for path in outputs if not path.is_file()]
    if missing:
        for path in missing:
            print(f"[ERROR] 缺少成品，拒绝清理：{path}", file=sys.stderr)
        return 3

    pending_marker = "WORKBUDDY_"
    pending = [
        path
        for path in outputs
        if pending_marker in path.read_text(encoding="utf-8", errors="replace")
    ]
    if pending:
        for path in pending:
            print(f"[ERROR] {path.name} 仍有待补齐内容，拒绝清理原始素材", file=sys.stderr)
        return 4

    day_root = day_download_root(target_date)
    if not day_root.exists():
        print(f"[清理] 当天目录不存在，无需处理：{day_root}")
        return 0
    if dry_run:
        print(f"[dry-run] 将清理：{day_root}")
        return 0

    shutil.rmtree(day_root)
    print(f"[清理] 已删除当天视频、音频、图片、JSON、转写中间文件：{day_root}")
    return 0


def open_summary(target_date: str) -> None:
    """跑完自动弹出汇总日报；解决'脚本退出来才能点成品'的痛点。"""
    path = SUMMARY_VISIBLE_ROOT / f"{target_date}.md"
    if not path.is_file():
        print(f"[提示] 汇总日报不存在，跳过自动打开：{path}")
        return
    try:
        os.startfile(path)  # type: ignore[attr-defined]  # Windows only
        print(f"[打开] {path}")
    except AttributeError:
        # 非 Windows 环境，尝试 xdg-open
        import subprocess as sp
        sp.Popen(["xdg-open", str(path)])
    except OSError as exc:
        print(f"[提示] 无法自动打开汇总：{exc}；路径：{path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="每日抖音监控一键脚本")
    parser.add_argument("--target", default=None, help="目标日期 YYYY-MM-DD，默认今天")
    parser.add_argument("--yesterday", action="store_true", help="获取昨天内容，覆盖默认")
    parser.add_argument("--skip-download", action="store_true")
    parser.add_argument("--skip-transcribe", action="store_true")
    parser.add_argument("--skip-aggregate", action="store_true")
    parser.add_argument("--keep-downloads", action="store_true", help="生成 MD 后保留当天原始素材")
    parser.add_argument("--cleanup-only", action="store_true", help="只验证成品并清理目标日期素材")
    parser.add_argument("--cleanup-dry-run", action="store_true", help="只显示将清理的目录，不删除")
    parser.add_argument("--open-summary", action="store_true", help="跑完自动用系统默认程序打开汇总日报")
    args = parser.parse_args()

    target = args.target
    if target is not None:
        try:
            parsed_date = date.fromisoformat(target)
        except ValueError:
            parser.error("--target 必须是有效的 YYYY-MM-DD 日期")
        if target != parsed_date.isoformat():
            parser.error("--target 必须是有效的 YYYY-MM-DD 日期")
    else:
        target = (date.today() - timedelta(days=1)).strftime("%Y-%m-%d") if args.yesterday else date.today().strftime("%Y-%m-%d")
    print(f"[目标日期] {target}")

    if args.cleanup_only:
        return cleanup_day(target, dry_run=args.cleanup_dry_run)

    steps: list[tuple[str, object]] = []
    if not args.skip_download:
        steps.append(("下载", lambda: step_download(target)))
    if not args.skip_transcribe:
        steps.append(("转写", lambda: step_transcribe(target)))
    if not args.skip_aggregate:
        steps.append(("生成 Markdown", lambda: step_aggregate(target)))

    for label, action in steps:
        rc = action()  # type: ignore[operator]
        if rc != 0:
            print(f"[ERROR] {label}失败 rc={rc}；当天素材保留在 {day_download_root(target)}", file=sys.stderr)
            return rc

    cleanup_rc = 0
    if not args.keep_downloads and not args.skip_aggregate:
        cleanup_rc = cleanup_day(target, dry_run=args.cleanup_dry_run)

    if args.open_summary and not args.skip_aggregate:
        open_summary(target)

    return cleanup_rc


if __name__ == "__main__":
    sys.exit(main())
