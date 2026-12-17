# -*- coding: utf-8 -*-
"""抖音监控诊断脚本 — 检查环境是否就绪，并单独测试下载步骤。"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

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


def main() -> int:
    parser = argparse.ArgumentParser(description="检查环境，可选单独运行下载步骤")
    parser.add_argument("--download", action="store_true", help="实际联网，只下载并更新增量状态")
    args = parser.parse_args()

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
    import yaml
    cfg = yaml.safe_load(BLOGGERS.read_text(encoding="utf-8")) or {}
    bloggers = cfg.get("bloggers", [])
    if not bloggers:
        print("请在 bloggers.yml 中至少配置一位博主。")
        return 2
    print(f"  共 {len(bloggers)} 位博主")
    for b in bloggers:
        print(f"     {b['name']}")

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
