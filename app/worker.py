"""Batch execution: plan the output path for every item and convert in parallel."""
from __future__ import annotations

import os
import queue
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import imaging
from .naming import RenameRule, unique_path
from .settings import Settings


@dataclass
class BatchItem:
    path: Path
    rel: str = ""            # sub-folder relative to an imported root
    width: int = 0           # original pixel width
    height: int = 0          # original pixel height
    fmt: str = ""            # source format (JPEG ...)
    alpha: bool = False
    size: int = 0            # original bytes
    status: str = "待处理"
    detail: str = ""
    out_name: str = ""
    iid: str = ""
    new_width: int = 0
    new_height: int = 0
    new_bytes: int = 0
    new_fmt: str = ""


@dataclass
class BatchConfig:
    settings: Settings
    output_root: Path | None = None


def build_options(cfg: Settings) -> imaging.JobOptions:
    width = 0
    height = 0
    try:
        width = int(str(cfg.width).strip() or 0)
    except ValueError:
        width = 0
    try:
        height = int(str(cfg.height).strip() or 0)
    except ValueError:
        height = 0

    def parse_color(text: str) -> tuple[int, int, int]:
        text = (text or "").strip().lstrip("#")
        if len(text) == 6:
            try:
                return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
            except ValueError:
                pass
        return (255, 255, 255)

    return imaging.JobOptions(
        out_format=cfg.out_format,
        quality=cfg.quality,
        target_kb=cfg.target_kb,
        png_quantize=cfg.png_quantize,
        width=width,
        height=height,
        size_mode=cfg.size_mode,
        no_upscale=cfg.no_upscale,
        bg=parse_color(cfg.bg_color),
        keep_exif=cfg.keep_exif,
    )


def plan_target(item: BatchItem, cfg: Settings, index: int,
                taken: set[str]) -> tuple[Path, str]:
    """Return (destination path, format key) for one item before processing."""
    fmt_key = imaging.target_format(cfg.out_format, item.fmt, item.alpha)
    ext = imaging.FORMATS[fmt_key][1]
    rule = RenameRule(cfg.rename_template, cfg.rename_start, cfg.rename_padding,
                      cfg.rename_case, cfg.find_text, cfg.replace_text)
    if cfg.rename_enabled:
        name = rule.render(item.path, index, ext, fmt_key)
    else:
        name = item.path.stem + ext

    if cfg.output_mode == "overwrite":
        folder = item.path.parent
    else:
        root = Path(cfg.output_dir) if cfg.output_dir else Path(item.path.parent)
        folder = root / item.rel if (cfg.preserve_tree and item.rel) else root
    target = folder / name

    if cfg.output_mode == "overwrite" and str(target).lower() == str(item.path).lower():
        taken.add(str(target).lower())
        return target, fmt_key
    target = unique_path(target, taken)
    taken.add(str(target).lower())
    return target, fmt_key


def describe_error(exc: Exception, target: Path) -> str:
    """Turn a low-level OSError into something a user can act on."""
    if isinstance(exc, PermissionError):
        return (f"没有写入权限：{target}。可能是文件夹只读、文件被占用、"
                "被安全软件/受控文件夹访问拦截，或程序运行在受限环境（沙箱/服务账户）中。")
    if isinstance(exc, OSError) and getattr(exc, "winerror", None) in (32, 33):
        return f"文件正被其他程序占用：{target.parent}，关闭后重试。"
    return str(exc)[:300]


def run_batch(items: list[BatchItem], cfg: Settings, events: "queue.Queue[dict]",
              cancel: threading.Event) -> None:
    """Run the batch on a background thread; never raises."""
    total = len(items)
    options = build_options(cfg)
    taken: set[str] = set()
    plans: list[tuple[int, BatchItem, Path, str] | None] = [None] * total
    try:
        for index, item in enumerate(items):
            if cancel.is_set():
                break
            try:
                plans[index] = (index, item, *plan_target(item, cfg, index, taken))
            except Exception as exc:  # pragma: no cover - defensive
                events.put({"type": "item", "index": index, "status": "失败",
                            "detail": f"路径规划失败: {exc}"})
        done = 0
        failed = 0
        workers = max(1, min(8, (os.cpu_count() or 4)))
        lock = threading.Lock()

        def work(plan) -> None:
            nonlocal done, failed
            index, item, dst, fmt_key = plan
            if cancel.is_set():
                return
            events.put({"type": "item", "index": index, "status": "处理中"})
            try:
                result = imaging.convert(item.path, dst, fmt_key, options)
                removed = ""
                if cfg.output_mode == "overwrite" and str(dst).lower() != str(item.path).lower():
                    from .winapi import recycle_files

                    if recycle_files([str(item.path)]):
                        removed = "，原文件已移至回收站"
                    else:
                        try:
                            os.remove(item.path)
                            removed = "，原文件已删除"
                        except OSError as exc:
                            removed = f"，原文件未删除: {exc}"
                with lock:
                    done += 1
                events.put({
                    "type": "item", "index": index, "status": "完成",
                    "detail": removed,
                    "out": str(result["path"]), "out_name": Path(result["path"]).name,
                    "width": result["width"], "height": result["height"],
                    "bytes": result["bytes"], "format": result["format"],
                    "source_format": result["source_format"],
                })
            except Exception as exc:
                with lock:
                    done += 1
                    failed += 1
                events.put({"type": "item", "index": index, "status": "失败",
                            "detail": describe_error(exc, dst)})
            finally:
                events.put({"type": "progress", "done": done, "total": total})

        from concurrent.futures import ThreadPoolExecutor, as_completed

        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(work, plan) for plan in plans if plan]
            for _future in as_completed(futures):
                if cancel.is_set():
                    break
    except Exception as exc:  # pragma: no cover - defensive
        events.put({"type": "fatal", "detail": str(exc)})
    finally:
        events.put({"type": "done", "total": total, "done": done, "failed": failed})
