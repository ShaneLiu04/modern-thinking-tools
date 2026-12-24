#!/usr/bin/env python3
"""只取需要的工具卡，避免整份板块文件进入上下文（仅用标准库）。

用法：
  python scripts/card.py 3.6 3.7        按编号取卡
  python scripts/card.py 凯利公式        按名称取卡
  python scripts/card.py --find 止损     在全部卡片里搜关键词，只列编号、名称和触发信号
  python scripts/card.py --play 2        只取一张场景运行卡
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REFERENCES = Path(__file__).resolve().parents[1] / "references"
TOOLS_DIR = REFERENCES / "tools"
HEADING = re.compile(r"(?m)^## (\d+\.\d+) (.+)$")


def load() -> dict[str, tuple[str, str]]:
    """编号 → (标题, 整张卡的文本)。"""
    cards: dict[str, tuple[str, str]] = {}
    for path in sorted(TOOLS_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        marks = list(HEADING.finditer(text))
        for i, m in enumerate(marks):
            end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
            cards[m.group(1)] = (m.group(2).strip(), text[m.start():end].strip())
    return cards


def pick(cards: dict[str, tuple[str, str]], key: str) -> list[str]:
    if key in cards:
        return [key]
    exact = [i for i, (title, _) in cards.items() if re.split(r"[（(]", title)[0].strip() == key]
    return exact or [i for i, (title, _) in cards.items() if key.lower() in title.lower()]


def find(cards: dict[str, tuple[str, str]], word: str) -> list[str]:
    """命中搜索词、触发信号或标题的排前面，其余正文命中排后面。"""
    word = word.lower()
    front, back = [], []
    for i, (title, body) in cards.items():
        head = title + "".join(re.findall(r"\*\*(?:搜索词|何时调用)\*\*：(.*)", body))
        if word in head.lower():
            front.append(i)
        elif word in body.lower():
            back.append(i)
    return front + back


def playbook(number: str) -> str | None:
    text = (REFERENCES / "playbooks.md").read_text(encoding="utf-8")
    m = re.search(rf"(?ms)^## {re.escape(number)}\. .*?(?=^## |\Z)", text)
    return m.group(0).strip() if m else None


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "--play":
        found = playbook(argv[1]) if len(argv) > 1 else None
        if not found:
            print("没有这张运行卡，编号见 references/playbooks.md", file=sys.stderr)
            return 1
        print(found)
        return 0
    cards = load()
    if argv[0] == "--find":
        if len(argv) < 2:
            print("--find 后面要跟关键词", file=sys.stderr)
            return 2
        hits = find(cards, argv[1])
        for i in hits[:12]:
            title, body = cards[i]
            m = re.search(r"\*\*何时调用\*\*：(.*)", body)
            print(f"{i} {title}\n   {m.group(1) if m else ''}")
        if not hits:
            print("没有命中，换个说法，或看 references/index.md 的信号表", file=sys.stderr)
        return 0 if hits else 1
    status = 0
    for key in argv:
        ids = pick(cards, key)
        if not ids:
            print(f"找不到：{key}", file=sys.stderr)
            status = 1
        for i in ids:
            print(cards[i][1] + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
