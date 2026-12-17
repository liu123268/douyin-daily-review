# -*- coding: utf-8 -*-
"""使用本地 faster-whisper 转写当天临时目录中的抖音视频。"""

from __future__ import annotations

import argparse
import os
import re
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")


@dataclass
class VideoTask:
    mp4_path: Path
    aweme_id: str
    author: str
    title: str
    date_str: str


AWEME_ID_RE = re.compile(r"_([A-Za-z0-9_-]{15,20})$")


def init_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS transcribed (
            aweme_id TEXT PRIMARY KEY,
            mp4_path TEXT NOT NULL,
            txt_path TEXT NOT NULL,
            transcribed_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        )
        """
    )
    conn.commit()
    return conn


def is_transcribed(conn: sqlite3.Connection, aweme_id: str, txt_path: Path) -> bool:
    row = conn.execute(
        "SELECT 1 FROM transcribed WHERE aweme_id = ?", (aweme_id,)
    ).fetchone()
    return row is not None and txt_path.is_file()


def mark_transcribed(
    conn: sqlite3.Connection,
    aweme_id: str,
    mp4_path: Path,
    txt_path: Path,
) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO transcribed (aweme_id, mp4_path, txt_path)
        VALUES (?, ?, ?)
        """,
        (aweme_id, str(mp4_path), str(txt_path)),
    )
    conn.commit()


def transcript_path(mp4_path: Path) -> Path:
    return mp4_path.parent / f"{mp4_path.stem}.transcript.txt"


def extract_aweme_id(path: Path) -> str | None:
    for name in (path.stem, path.parent.name):
        match = AWEME_ID_RE.search(name)
        if match:
            return match.group(1)
    return None


def discover_videos(download_root: Path, target_date: str | None) -> Iterable[VideoTask]:
    if not download_root.exists():
        return

    for mp4 in download_root.rglob("*.mp4"):
        try:
            aweme_id = extract_aweme_id(mp4)
            if not aweme_id:
                print(f"[WARN] 文件名中没有作品 ID，跳过：{mp4}", file=sys.stderr)
                continue

            date_match = re.match(r"(\d{4}-\d{2}-\d{2})", mp4.stem)
            if not date_match:
                date_match = re.match(r"(\d{4}-\d{2}-\d{2})", mp4.parent.name)
            date_str = date_match.group(1) if date_match else "unknown"
            if target_date and date_str != target_date:
                continue

            if "post" in mp4.parts:
                post_idx = mp4.parts.index("post")
                author = mp4.parts[post_idx - 1] if post_idx > 0 else "unknown"
            else:
                author = mp4.parents[1].name if len(mp4.parents) >= 2 else "unknown"

            title = re.sub(r"^\d{4}-\d{2}-\d{2}_", "", mp4.stem)
            title = re.sub(r"_[A-Za-z0-9_-]{15,20}$", "", title)
            if not title or title == "no_title":
                title = "无标题视频"

            yield VideoTask(mp4, aweme_id, author, title, date_str)
        except Exception as exc:
            print(f"[WARN] 跳过 {mp4}: {exc}", file=sys.stderr)


def transcribe_one(task: VideoTask, model) -> Path:
    out_path = transcript_path(task.mp4_path)
    print(f"\n[转写] {task.author} — {task.title} ({task.date_str})")

    segments, _ = model.transcribe(
        str(task.mp4_path),
        language="zh",
        beam_size=5,
        vad_filter=True,
    )
    lines = [
        f"[{segment.start:>6.1f}s - {segment.end:>6.1f}s] {segment.text.strip()}"
        for segment in segments
        if segment.text.strip()
    ]
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description="抖音视频本地转写")
    parser.add_argument("--root", type=Path, required=True, help="当天下载根目录")
    parser.add_argument("--date", default=None, help="只处理指定日期 YYYY-MM-DD")
    parser.add_argument("--db", type=Path, required=True, help="转写状态数据库")
    parser.add_argument("--model", default="small", help="模型名或本地模型目录")
    parser.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
    parser.add_argument("--compute-type", default="int8")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    tasks = list(discover_videos(args.root, args.date))
    if not tasks:
        print(f"[INFO] {args.root} 没有需要转写的视频；图文作品会在聚合步骤处理")
        return 0

    conn = init_db(args.db)
    pending = [
        task
        for task in tasks
        if not is_transcribed(conn, task.aweme_id, transcript_path(task.mp4_path))
    ]
    print(f"[扫描] 共 {len(tasks)} 条视频，未转写 {len(pending)} 条")

    if args.dry_run:
        for task in pending:
            print(f"  · {task.author} | {task.date_str} | {task.title} | {task.aweme_id}")
        conn.close()
        return 0

    if not pending:
        conn.close()
        return 0

    from faster_whisper import WhisperModel

    print(f"[加载模型] {args.model}")
    model = WhisperModel(args.model, device=args.device, compute_type=args.compute_type)
    failures = 0
    for task in pending:
        try:
            txt_path = transcribe_one(task, model)
            mark_transcribed(conn, task.aweme_id, task.mp4_path, txt_path)
        except Exception as exc:
            failures += 1
            print(f"[ERROR] 转写失败 {task.mp4_path.name}: {exc}", file=sys.stderr)

    conn.close()
    if failures:
        print(f"[ERROR] {failures} 条视频转写失败；保留临时素材", file=sys.stderr)
        return 1
    print(f"[完成] 已转写 {len(pending)} 条视频")
    return 0


if __name__ == "__main__":
    sys.exit(main())
