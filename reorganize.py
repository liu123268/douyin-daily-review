# -*- coding: utf-8 -*-
"""检查抖音监控目录是否保持"用户内容"和"程序内部文件"分离。

这个脚本只检查、不删除文件。用户可在 DailyReview 根目录运行：
    python reorganize.py
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent
BLOGGER_DIR = ROOT / "抖音监控"
SUMMARY_DIR = ROOT / "汇总"
INTERNAL = ROOT / "_抖音监控工作区"
TEMP = ROOT / "_当天下载"


def list_files(path: Path) -> list[Path]:
    return [item for item in path.rglob("*") if item.is_file()] if path.exists() else []


def main() -> int:
    print("=== 抖音监控目录检查 ===")
    print(f"项目根目录：{ROOT}")
    print(f"博主日报目录：{BLOGGER_DIR}")
    print(f"汇总日报目录：{SUMMARY_DIR}")
    print(f"内部工作区：{INTERNAL}")
    print(f"当天临时下载：{TEMP}")
    print()

    errors: list[str] = []
    if not BLOGGER_DIR.is_dir():
        errors.append(f"缺少博主日报目录：{BLOGGER_DIR}")
    if not SUMMARY_DIR.is_dir():
        errors.append(f"缺少汇总日报目录：{SUMMARY_DIR}")
    if not INTERNAL.is_dir():
        errors.append(f"缺少内部目录：{INTERNAL}")
    if not TEMP.is_dir():
        errors.append(f"缺少临时目录：{TEMP}")

    if BLOGGER_DIR.is_dir():
        for child in sorted(BLOGGER_DIR.iterdir()):
            if not child.is_dir():
                errors.append(f"抖音监控根目录出现非目录文件：{child.name}")
                continue
            visible_files = list_files(child)
            bad = [p for p in visible_files if p.suffix.lower() not in {".md"}]
            print(f"{child.name}/：{len(visible_files)} 个文件")
            for path in bad:
                errors.append(f"博主目录混入非 Markdown 文件：{path}")

    if SUMMARY_DIR.is_dir():
        summary_files = list_files(SUMMARY_DIR)
        bad = [p for p in summary_files if p.suffix.lower() not in {".md"}]
        print(f"根目录 汇总/：{len(summary_files)} 个文件")
        for path in bad:
            errors.append(f"汇总目录混入非 Markdown 文件：{path}")

    if errors:
        print("\n[发现问题]")
        for error in errors:
            print(f"- {error}")
        return 1

    print("\n[通过] 抖音监控目录只包含用户需要查看的 Markdown 文件。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
