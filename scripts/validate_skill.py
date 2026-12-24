#!/usr/bin/env python3
"""Validate the modern-thinking-tools skill catalog.

Checks:
- SKILL.md frontmatter (name, description)
- every tool card has the 9 required fields and a section-based ID
- IDs / names are unique
- references/index.md lists every tool file and every tool name
- local markdown links resolve
- no obvious personal/absolute-path/email leakage

Usage: python scripts/validate_skill.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / "references" / "tools"
INDEX = ROOT / "references" / "index.md"
SKILL = ROOT / "SKILL.md"

REQUIRED_FIELDS = [
    "**搜索词**",
    "**何时调用**",
    "**不适用**",
    "**机制**",
    "**运行**",
    "**检查问**",
    "**产出**",
    "**边界与误用**",
    "**配对**",
]

errors: list[str] = []
warnings: list[str] = []


def check_frontmatter() -> None:
    text = SKILL.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        errors.append("SKILL.md: missing YAML frontmatter")
        return
    front = m.group(1)
    for key in ("name:", "description:"):
        if key not in front:
            errors.append(f"SKILL.md: frontmatter missing {key}")
    desc_match = re.search(r"^description:\s*(.*)$", front, re.M)
    if desc_match:
        desc = desc_match.group(1).strip()
        if len(desc) > 1024:
            errors.append("SKILL.md: description exceeds 1024 chars")
        if not desc.lower().startswith("use when"):
            warnings.append("SKILL.md: description should start with 'Use when'")
        if "流程" in desc or "workflow" in desc.lower():
            warnings.append("SKILL.md: description looks like a workflow summary")


def parse_tool_file(path: Path):
    text = path.read_text(encoding="utf-8")
    matches = list(re.finditer(r"(?m)^## (.+)$", text))
    cards = []
    for i, m in enumerate(matches):
        heading = m.group(1).strip()
        hm = re.match(r"^([0-9]+(?:\.[0-9]+)?)\s+(.+)$", heading)
        if not hm:
            errors.append(f"{path.name}: heading lacks section ID: {heading}")
            continue
        card_id, name = hm.group(1), hm.group(2)
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[start:end]
        missing = [f for f in REQUIRED_FIELDS if f not in body]
        if missing:
            errors.append(f"{path.name} [{card_id}] missing fields: {missing}")
        cards.append((card_id, name))
    return cards, text


def check_catalog() -> None:
    index_text = INDEX.read_text(encoding="utf-8")
    files = sorted(TOOLS_DIR.glob("*.md"))
    if not files:
        errors.append("references/tools: no tool files found")
        return

    seen_ids: dict[str, str] = {}
    seen_names: dict[str, str] = {}
    total = 0
    for f in files:
        cards, text = parse_tool_file(f)
        total += len(cards)
        if f.name not in index_text:
            errors.append(f"references/index.md does not mention file {f.name}")
        for card_id, name in cards:
            short = re.split(r"[（(]", name)[0].strip()
            if card_id in seen_ids:
                errors.append(f"duplicate tool id {card_id}: {seen_ids[card_id]} / {f.name}")
            seen_ids[card_id] = f.name
            if short in seen_names:
                errors.append(f"duplicate tool name {short}: {seen_names[short]} / {f.name}")
            seen_names[short] = f.name
            if short not in index_text:
                errors.append(f"index missing tool name: {short} ({f.name})")
    print(f"tools: {total} cards in {len(files)} files")


def check_local_links() -> None:
    pattern = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
    for md in [ROOT / "SKILL.md", ROOT / "README.md", ROOT / "NOTICE.md",
               ROOT / "references" / "index.md", ROOT / "references" / "playbooks.md",
               ROOT / "references" / "examples.md"] + sorted((ROOT / "evals").glob("*.md")):
        if not md.exists():
            continue
        for target in pattern.findall(md.read_text(encoding="utf-8")):
            if target.startswith(("http://", "https://", "#", "mailto:")):
                continue
            target_path = (md.parent / target.split("#")[0]).resolve()
            if not target_path.exists():
                errors.append(f"{md.relative_to(ROOT)}: broken link -> {target}")


def check_leakage() -> None:
    patterns = {
        "absolute windows path": re.compile(r"[A-Za-z]:\\\\[^\s`]+"),
        "email": re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
    }
    for p in ROOT.rglob("*"):
        if ".git" in p.parts or not p.is_file():
            continue
        if p.suffix.lower() not in {".md", ".py", ".txt", ".json", ".yml", ".yaml"}:
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        for label, rx in patterns.items():
            for hit in rx.findall(text):
                errors.append(f"{p.relative_to(ROOT)}: possible sensitive info ({label}): {hit}")


def main() -> int:
    check_frontmatter()
    check_catalog()
    check_local_links()
    check_leakage()
    for w in warnings:
        print("WARN:", w)
    if errors:
        print("\nFAILED:")
        for e in errors:
            print(" -", e)
        return 1
    print("OK: skill catalog is valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
