# -*- coding: utf-8 -*-
"""把当天内部临时素材生成单博主日报和跨博主汇总。"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import yaml

TIMESTAMP_RE = re.compile(r"^\s*\[\s*\d+\.\d+s\s*-\s*\d+\.\d+s\]\s*")

# 全局 OCR 引擎（延迟加载，仅在遇到图文作品时初始化）
_ocr_engine = None


def get_ocr() -> object:
    global _ocr_engine
    if _ocr_engine is None:
        from rapidocr_onnxruntime import RapidOCR
        _ocr_engine = RapidOCR()
        print("[OCR] 模型已加载")
    return _ocr_engine


def ocr_image(image_path: Path) -> str:
    """对单张图片做中文 OCR，返回识别出的文本段落。"""
    try:
        result, elapse = get_ocr()(str(image_path))
        if not result:
            return ""
        lines: list[str] = []
        for box, text, confidence in result:
            t = text.strip()
            if not t:
                continue
            try:
                conf = float(confidence) if confidence is not None else 0
            except (TypeError, ValueError):
                conf = 0
            if conf > 0.3:
                lines.append(t)
        return "\n".join(lines)
    except Exception as exc:
        print(f"  [OCR] 失败 {image_path.name}: {exc}", file=sys.stderr)
        return ""


@dataclass
class Post:
    aweme_id: str
    author: str
    title: str
    date_str: str
    is_gallery: bool
    json_path: Path
    transcript_path: Path | None = None
    images: list[Path] = field(default_factory=list)

def plain_transcript(path: Path) -> str:
    lines: list[str] = []
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = TIMESTAMP_RE.sub("", raw).strip()
        if line:
            lines.append(line)
    return "\n\n".join(lines)


def clean_title(data: dict, aweme_id: str, gallery: bool) -> str:
    for key in ("desc", "item_title", "caption"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return f"{'图文' if gallery else '视频'}作品 {aweme_id}"


def matching_files(json_path: Path, aweme_id: str) -> list[Path]:
    suffixes = {".jpg", ".jpeg", ".png", ".webp"}
    return sorted(
        path for path in json_path.parent.iterdir()
        if path.is_file() and aweme_id in path.name and path.suffix.lower() in suffixes
    )


def collect_posts(root: Path, target_date: str) -> list[Post]:
    posts: list[Post] = []
    if not root.exists():
        return posts

    for json_path in root.rglob("*_data.json"):
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
            aweme_id = str(data.get("aweme_id") or "")
            if not aweme_id:
                continue
            create_time = int(data.get("create_time") or 0)
            date_str = datetime.fromtimestamp(create_time).strftime("%Y-%m-%d") if create_time else ""
            if date_str != target_date:
                continue
            author = str((data.get("author") or {}).get("nickname") or "unknown")
            transcript = next(iter(sorted(json_path.parent.glob(f"*{aweme_id}*.transcript.txt"))), None)
            images = matching_files(json_path, aweme_id)
            aweme_type = int(data.get("aweme_type") or 0)
            gallery = aweme_type == 68 or bool(data.get("images"))
            posts.append(Post(
                aweme_id=aweme_id,
                author=author,
                title=clean_title(data, aweme_id, gallery),
                date_str=date_str,
                is_gallery=gallery,
                json_path=json_path,
                transcript_path=transcript,
                images=images,
            ))
        except Exception as exc:
            print(f"[WARN] 无法解析 {json_path}: {exc}", file=sys.stderr)
    return sorted(posts, key=lambda item: (item.author, item.aweme_id))


def render_post(post: Post, index: int, total: int) -> list[str]:
    kind = "图文" if post.is_gallery else "视频"
    lines = [f"## 作品 {index} / {total}：{kind}", "", f"**标题：** {post.title}", ""]

    if post.is_gallery:
        lines.append("**OCR 识别全文：**")
        lines.append("")
        all_text: list[str] = []
        for img in post.images:
            text = ocr_image(img)
            if text:
                all_text.append(text)
            else:
                all_text.append(f"[图片识别失败: {img.name}]")
                lines.append(f"<!-- WORKBUDDY_IMAGE_SOURCE: {img.name} -->")
        if all_text:
            for paragraph in all_text:
                for line in paragraph.split("\n"):
                    if line.strip():
                        lines.append(f"> {line.strip()}")
                lines.append(">")
            if lines[-1] == ">":
                lines.pop()
        else:
            lines.append("> OCR 未能识别到文字。")
            lines.append(f"<!-- WORKBUDDY_IMAGE_SOURCE: {post.json_path.name} -->")
        return lines + [""]

    if post.transcript_path and post.transcript_path.is_file():
        transcript = plain_transcript(post.transcript_path)
        lines.extend(["**语音完整转写：**", ""])
        for paragraph in transcript.split("\n\n"):
            lines.extend([f"> {paragraph}", ">"])
        if lines[-1] == ">":
            lines.pop()
    else:
        lines.extend([
            "> 视频转写稿缺失；在补齐转写前不会清理当天原始素材。",
            f"<!-- WORKBUDDY_TRANSCRIPT_MISSING: {post.json_path.name} -->",
        ])
    return lines + [""]


def write_blogger_md(output_root: Path, blogger: str, target_date: str, posts: list[Post]) -> Path:
    out_dir = output_root / blogger
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{target_date}.md"
    lines = [
        f"# {blogger} — {target_date}",
        "",
        f"> 当天共发布 **{len(posts)} 个作品**。",
        "",
        "---",
        "",
    ]
    if not posts:
        lines.extend(["当天没有发现新作品。", ""])
    else:
        for index, post in enumerate(posts, 1):
            lines.extend(render_post(post, index, len(posts)))
            lines.extend(["---", ""])
    lines.append(f"> 本地生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[写入] {out_path}")
    return out_path


def demote_headings(content: str, levels: int = 2) -> list[str]:
    """把 Markdown 内容里的标题降级，嵌入汇总时保持层级清晰（# → ###）。"""
    prefix = "#" * levels
    return [prefix + line if line.startswith("#") else line for line in content.splitlines()]


def write_summary(summary_root: Path, blogger_root: Path, target_date: str, blogger_posts: dict[str, list[Post]]) -> Path:
    """汇总 = 统计表 + 所有博主当天日报全文合并（不再是摘要截取）。

    博主 MD 由 main() 先写好，这里直接读取全文嵌入；标题统一降两级保持层级。
    博主 MD 里的 WORKBUDDY_ 待补标记会随全文一起进来，清理守卫依然有效。
    """
    summary_root.mkdir(parents=True, exist_ok=True)
    out_path = summary_root / f"{target_date}.md"
    # 从 summary_root 出发到 blogger_root 的相对路径，跨盘时退化为绝对路径
    try:
        link_prefix = os.path.relpath(blogger_root, summary_root).replace("\\", "/")
    except ValueError:
        link_prefix = blogger_root.as_posix()
    lines = [
        f"# 抖音博主汇总日报 — {target_date}",
        "",
        f"> 当前监控 **{len(blogger_posts)} 位博主**。本文件是各博主当天日报的**全文合并**；单独文件在 `{link_prefix}/<博主>/` 下。",
        "",
        "| 博主 | 当天作品数 | 单独文件 |",
        "|---|---:|---|",
    ]
    for blogger, posts in blogger_posts.items():
        link = f"{link_prefix}/{blogger}/{target_date}.md"
        lines.append(f"| **{blogger}** | {len(posts)} | [单独文件]({link}) |")

    lines.extend(["", "---", "", "# 各博主日报全文", ""])
    for blogger in blogger_posts:
        md_path = blogger_root / blogger / f"{target_date}.md"
        if md_path.is_file():
            content = md_path.read_text(encoding="utf-8", errors="replace")
        else:
            content = f"# {blogger} — {target_date}\n\n> 当天日报文件缺失：{md_path}\n<!-- WORKBUDDY_BLOGGER_MD_MISSING: {blogger} -->"
        lines.extend(demote_headings(content))
        lines.extend(["", "---", ""])

    lines.append("> 视频语音由本地 faster-whisper 转写，不调用付费 API；图文内容在本地 OCR 完成后才会清理原始图片。")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[写入] {out_path}")
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description="生成单博主日报和跨博主汇总")
    parser.add_argument("--root", type=Path, required=True, help="当天临时素材目录")
    parser.add_argument("--output-root", type=Path, required=True, help="博主日报输出目录")
    parser.add_argument("--summary-root", type=Path, required=True, help="汇总日报输出目录")
    parser.add_argument("--bloggers", type=Path, required=True, help="博主配置文件")
    parser.add_argument("--date", required=True, help="目标日期 YYYY-MM-DD")
    args = parser.parse_args()

    if not args.root.is_dir():
        print(f"[ERROR] 当天素材目录不存在，拒绝覆盖已有日报：{args.root}", file=sys.stderr)
        return 2

    config = yaml.safe_load(args.bloggers.read_text(encoding="utf-8")) or {}
    blogger_names = [item["name"] for item in config.get("bloggers", []) if item.get("name")]
    posts = collect_posts(args.root, args.date)
    unknown = sorted({post.author for post in posts if post.author not in blogger_names})
    all_names = blogger_names + unknown
    blogger_posts = {name: [post for post in posts if post.author == name] for name in all_names}

    for blogger, items in blogger_posts.items():
        write_blogger_md(args.output_root, blogger, args.date, items)
    write_summary(args.summary_root, args.output_root, args.date, blogger_posts)
    return 0


if __name__ == "__main__":
    sys.exit(main())
