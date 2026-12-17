# -*- coding: utf-8 -*-
"""抖音监控诊断脚本 — 检查环境是否就绪，并单独测试下载步骤。"""
from __future__ import annotations

import argparse
import ntpath
import re
import subprocess
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).parent.resolve()
WORK_ROOT = HERE.parent
PROJECT_ROOT = WORK_ROOT.parent

VENV_PY = PROJECT_ROOT / ".douyin-venv" / "Scripts" / "python.exe"
RUN_DAILY = HERE / "run_daily.py"
DOWNLOADER = PROJECT_ROOT / "douyin-downloader" / "run.py"
BLOGGERS = HERE / "bloggers.yml"
DOWNLOADER_CONFIG = HERE / "downloader_config.yml"


def check(label: str, ok: bool, detail: str = "") -> None:
    icon = "OK" if ok else "FAIL"
    print(f"  [{icon}] {label}" + (f"  {detail}" if detail else ""))


def check_bloggers() -> int:
    """检查实际使用的博主清单，只读取本地 YAML。"""
    try:
        config = yaml.safe_load(BLOGGERS.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, yaml.YAMLError):
        print(f"[FAIL] 无法读取 {BLOGGERS.name}，请检查文件是否存在、编码和 YAML 格式。")
        return 2

    bloggers = config.get("bloggers") if isinstance(config, dict) else None
    if not isinstance(bloggers, list) or not bloggers:
        print("[FAIL] 请在 bloggers.yml 的 bloggers 列表中至少配置一位博主。")
        return 2

    names: set[str] = set()
    account_ids: set[str] = set()
    for index, blogger in enumerate(bloggers, start=1):
        name = blogger.get("name") if isinstance(blogger, dict) else None
        url = blogger.get("url") if isinstance(blogger, dict) else None
        if (
            not isinstance(name, str)
            or not name
            or name != name.strip()
            or name in {".", ".."}
            or "/" in name
            or "\\" in name
            or ntpath.isreserved(name)
        ):
            print(f"[FAIL] 第 {index} 项的 name 应为有效的 Windows 目录名，且首尾没有空白。")
            return 2

        profile = re.fullmatch(
            r"https://(?:www\.)?douyin\.com/user/([A-Za-z0-9_-]+)/?(?:\?[^\s#]*)?(?:#[^\s]*)?",
            url if isinstance(url, str) else "",
        )
        if profile is None or profile[1].startswith("REPLACE_WITH_"):
            print(f"[FAIL] 第 {index} 项的 url 应为带真实 sec_uid 的抖音博主主页。")
            return 2
        if name.casefold() in names or profile[1] in account_ids:
            print(f"[FAIL] 第 {index} 项与已有博主的昵称或主页重复。")
            return 2
        names.add(name.casefold())
        account_ids.add(profile[1])

    print(f"[OK] {len(bloggers)} 位博主的清单格式通过，未访问抖音。")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="检查环境，可选单独运行下载步骤")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--download", action="store_true", help="实际联网，只下载并更新增量状态")
    mode.add_argument("--check-bloggers", action="store_true", help="只检查本地博主清单")
    args = parser.parse_args()
    if args.check_bloggers:
        return check_bloggers()

    print("=" * 55)
    print("  抖音监控诊断")
    print("=" * 55)

    print("\n[1/4] 检查文件结构")
    required = {
        "Python 环境": VENV_PY,
        "下载器": DOWNLOADER,
        "主脚本": RUN_DAILY,
        "博主配置": BLOGGERS,
        "下载器配置": DOWNLOADER_CONFIG,
    }
    for label, path in required.items():
        check(label, path.is_file(), str(path))
    if not all(path.is_file() for path in required.values()):
        print("请先按 README 完成安装和配置。")
        return 2

    print("\n[2/4] 检查博主列表")
    status = check_bloggers()
    if status != 0:
        return status

    print("\n[3/4] 语法检查")
    syntax = subprocess.run([str(VENV_PY), "-m", "py_compile", str(RUN_DAILY)], capture_output=True)
    check("run_daily.py", syntax.returncode == 0, syntax.stderr.decode(errors="replace"))
    if syntax.returncode != 0:
        return syntax.returncode

    if not args.download:
        print("\n[4/4] 本地检查结束。使用 --download 可单独测试下载步骤。")
        return 0

    print("\n[4/4] 只跑下载步骤（约1-3分钟）")
    print("  命令: run_daily.py --skip-transcribe --skip-aggregate")
    print("-" * 55)
    sys.stdout.flush()

    cmd = [str(VENV_PY), str(RUN_DAILY), "--skip-transcribe", "--skip-aggregate"]
    result = subprocess.run(cmd)
    print("-" * 55)

    if result.returncode != 0:
        print(f"\n[FAIL] 下载步骤返回错误码 {result.returncode}")
        print("可能是 Cookie 过期或网络问题。")
        return result.returncode

    print("\n[OK] 下载步骤完成。")
    print('如果上面 Summary 中 Success > 0，说明能正常下载。')
    print('可以运行根目录的「一键启动.bat」继续转写和汇总。')
    return 0


if __name__ == "__main__":
    sys.exit(main())
