#!/usr/bin/env python3
"""new_doc.py — Arch Doc 模板脚手架（标准库，无第三方依赖）。

从 references/templates/ 的只读模板实例化一份新文档：不改模板本身，
只在副本上盖文档控制信息（标题 / ID / 版本 / 状态 / 日期）。

用法:
    python3 new_doc.py <profile> <doc-id> "<标题>" --out <路径.md> [--status Draft]

  <profile>  software-implementation-architecture | feature-detailed-design | prd | design-doc
  <doc-id>   形如 ARCH-2026-002 / DETAIL-2026-014 / PRD-2026-002
  --status   默认 Draft

行为:
  1. 复制模板到 --out（模板本体不动，PROVENANCE 哈希不受影响）。
  2. 各模板的标题占位替换为给定标题；选择入口在标题后附加给定标题。
  3. 在首个一级标题后插入文档控制行：ID / 版本 0.1 / 状态 / 日期。
退出码: 0 成功；1 参数或文件错误。
"""
import argparse
import datetime
import re
import sys
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parent.parent / "references" / "templates"
PROFILES = ("software-implementation-architecture", "design-doc",
            "feature-detailed-design", "prd")
PACKAGE_REFERENCES = {
    "design-doc.md": "design-doc.md",
    "prd.md": "references/templates/prd.md",
    "software-implementation-architecture.md": "references/templates/software-implementation-architecture.md",
    "feature-detailed-design.md": "references/templates/feature-detailed-design.md",
    "../adr-template.md": "references/adr-template.md",
    "industry-best-practice-baseline.md": "references/templates/industry-best-practice-baseline.md",
}


def main() -> int:
    ap = argparse.ArgumentParser(description="Scaffold a new document from a read-only template")
    ap.add_argument("profile", choices=PROFILES)
    ap.add_argument("doc_id", help="形如 ARCH-2026-002")
    ap.add_argument("title")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--status", default="Draft")
    args = ap.parse_args()

    src = TEMPLATES / f"{args.profile}.md"
    if not src.is_file():
        print(f"FAIL template not found: {src}")
        return 1
    text = src.read_text(encoding="utf-8")
    targets = "|".join(re.escape(target) for target in PACKAGE_REFERENCES)
    text = re.sub(
        rf"\[([^\]]+)\]\(({targets})(#[^)]*)?\)",
        lambda match: f"{match.group(1)}（super-arch-doc skill 内 {PACKAGE_REFERENCES[match.group(2)]}{match.group(3) or ''}）",
        text,
    )
    for placeholder in ("<产品或系统名称>", "<产品或功能名称>", "<功能或特性名称>", "<主题>", "<产品需求主题>"):
        text = text.replace(placeholder, args.title)
    control = (f"> 文档 ID：`{args.doc_id}` · 版本：`0.1` · 状态：`{args.status}`"
               f" · 日期：`{datetime.date.today().isoformat()}`\n\n")
    lines = text.split("\n")
    h1 = next((i for i, ln in enumerate(lines) if ln.startswith("# ")), None)
    if h1 is None:
        lines = [control] + lines
    else:
        if args.profile == "design-doc":
            lines[h1] += f"：{args.title}"
        lines.insert(h1 + 1, "\n" + control.rstrip("\n"))
    try:
        args.out.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"FAIL cannot prepare output directory: {exc.strerror or type(exc).__name__}", file=sys.stderr)
        return 1
    try:
        output = args.out.open("x", encoding="utf-8")
    except FileExistsError:
        print(f"FAIL output already exists (never overwrite): {args.out}")
        return 1
    except (OSError, UnicodeError) as exc:
        detail = exc.strerror if isinstance(exc, OSError) else "text encoding error"
        print(f"FAIL cannot create output: {detail or type(exc).__name__}", file=sys.stderr)
        return 1
    try:
        with output:
            output.write("\n".join(lines))
    except (OSError, UnicodeError) as exc:
        detail = exc.strerror if isinstance(exc, OSError) else "text encoding error"
        print(f"FAIL output write failed; inspect {args.out} for a partial file: {detail or type(exc).__name__}", file=sys.stderr)
        return 1
    print(f"scaffolded: {args.out} (profile={args.profile}, id={args.doc_id})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
