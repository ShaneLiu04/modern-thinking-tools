#!/usr/bin/env python3
"""校验工具库结构（仅用标准库）。

检查：
- SKILL.md 的 frontmatter、篇幅
- 每张卡字段齐全，证据等级有效，编号与名称不重复，板块计数正确
- 索引和运行卡里写的“编号 名称”与卡片一致，且每张卡都能从信号表找到
- “配对”至少指向一张真实存在的卡，引用的编号都存在
- 来源表引用的卡存在
- 本地链接有效；没有泄露邮箱、本机路径或令牌（README 公开的维护者联系方式除外）

用法：python scripts/validate_skill.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / "references" / "tools"
INDEX = ROOT / "references" / "index.md"
PLAYBOOKS = ROOT / "references" / "playbooks.md"
SOURCES = ROOT / "references" / "sources.md"
SKILL = ROOT / "SKILL.md"

FIELDS = ["搜索词", "何时调用", "不适用", "机制", "运行", "检查问", "产出", "边界与误用", "证据", "配对"]
GRADES = ("强", "中", "弱", "框架")
MAX_SKILL_CHARS = 3000
CARD_ID = r"\d{1,2}\.\d{1,2}"

LEAKS = {
    "本机路径": re.compile(r"(?<![A-Za-z])[A-Za-z]:\\[^\s`\"']+"),
    "邮箱": re.compile(r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}"),
    "疑似令牌": re.compile(r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])"),
}
# README 中明确公开的维护者联系邮箱，不算泄露。
PUBLIC_CONTACTS = {("README.md", "919903369" + "@" + "qq.com")}


def short_name(title: str) -> str:
    return re.split(r"[（(]", title)[0].strip()


def check_frontmatter(errors: list[str]) -> None:
    text = SKILL.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        errors.append("SKILL.md：缺少 frontmatter")
        return
    name = re.search(r"^name:\s*(\S+)\s*$", m[1], re.M)
    desc = re.search(r"^description:\s*(.+)$", m[1], re.M)
    if not name or not re.fullmatch(r"[a-z0-9-]{1,64}", name[1]):
        errors.append("SKILL.md：name 缺失或格式不对")
    if not desc:
        errors.append("SKILL.md：缺少 description")
    else:
        if len(desc[1]) > 1024:
            errors.append("SKILL.md：description 超过 1024 字符")
        if not desc[1].startswith("Use when"):
            errors.append("SKILL.md：description 应以 Use when 开头，只写触发条件")
        if ": " in desc[1] and desc[1][0] not in "\"'":
            errors.append("SKILL.md：description 含“: ”却没加引号，YAML 会解析失败")
    if len(text) > MAX_SKILL_CHARS:
        errors.append(f"SKILL.md：{len(text)} 字符，超过上限 {MAX_SKILL_CHARS}，请移到 references")


def load_cards(errors: list[str]) -> dict[str, tuple[str, str]]:
    cards: dict[str, tuple[str, str]] = {}
    names: dict[str, str] = {}
    for path in sorted(TOOLS_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        marks = list(re.finditer(r"(?m)^## (.+)$", text))
        for i, m in enumerate(marks):
            hm = re.match(rf"({CARD_ID}) (.+)$", m[1])
            if not hm:
                errors.append(f"{path.name}：标题缺编号：{m[1]}")
                continue
            cid, name = hm[1], short_name(hm[2])
            body = text[m.end(): marks[i + 1].start() if i + 1 < len(marks) else len(text)]
            if cid in cards:
                errors.append(f"编号重复：{cid}")
            if name in names:
                errors.append(f"名称重复：{name}（{names[name]}、{cid}）")
            if int(cid.split(".")[0]) != int(path.name[:2]):
                errors.append(f"{cid} 放错了文件：{path.name}")
            cards[cid] = (name, body)
            names[name] = cid
            for f in FIELDS:
                if body.count(f"- **{f}**：") != 1:
                    errors.append(f"{cid} {name}：字段“{f}”应恰好出现一次")
        declared = re.search(r"共 (\d+) 个工具", text)
        if not declared or int(declared[1]) != len(marks):
            errors.append(f"{path.name}：开头写的工具数与实际 {len(marks)} 不符")
    return cards


def check_cards(cards: dict[str, tuple[str, str]], errors: list[str]) -> None:
    names = [n for n, _ in cards.values()]
    # 复合名称允许只写其中一段，例如“智件”“礼”。
    aliases = {part for n in names for part in re.split(r"[、：与]", n) if part} | set(names)
    for cid, (name, body) in cards.items():
        ev = re.search(r"\*\*证据\*\*：(.*)", body)
        if ev and not ev[1].startswith(GRADES):
            errors.append(f"{cid} {name}：证据应以 {'/'.join(GRADES)} 开头")
        pair = re.search(r"\*\*配对\*\*：(.*)", body)
        if not pair:
            continue
        ids = re.findall(rf"(?<!\d){CARD_ID}(?!\d)", pair[1])
        for ref in ids:
            if ref not in cards:
                errors.append(f"{cid} {name}：配对指向不存在的 {ref}")
        if not ids and not any(a in pair[1] for a in aliases):
            errors.append(f"{cid} {name}：配对没有指向任何真实的卡")


def check_references(cards: dict[str, tuple[str, str]], errors: list[str]) -> None:
    for path in (INDEX, PLAYBOOKS):
        text = path.read_text(encoding="utf-8")
        seen = set()
        for m in re.finditer(rf"(?<![\d.])({CARD_ID}) (?=[^\d\s])", text):
            cid = m[1]
            if cid not in cards:
                errors.append(f"{path.name}：引用了不存在的 {cid}")
            elif not text.startswith(cards[cid][0], m.end()):
                errors.append(f"{path.name}：{cid} 的名称应为“{cards[cid][0]}”")
            else:
                seen.add(cid)
        if path == INDEX:
            for cid in cards.keys() - seen:
                errors.append(f"index.md：信号表里找不到 {cid} {cards[cid][0]}，它不会被用到")
    for row in re.findall(r"(?m)^\| ([\d.、]+)(?: ⏱)? \|", SOURCES.read_text(encoding="utf-8")):
        for cid in row.split("、"):
            if cid not in cards:
                errors.append(f"sources.md：引用了不存在的 {cid}")


def text_files() -> list[Path]:
    return [p for p in ROOT.rglob("*")
            if p.is_file() and ".git" not in p.parts
            and p.suffix.lower() in {".md", ".py", ".txt", ".json", ".yml", ".yaml"}]


def check_links_and_leaks(errors: list[str]) -> None:
    for p in text_files():
        text = p.read_text(encoding="utf-8")
        rel = p.relative_to(ROOT).as_posix()
        if p.suffix.lower() == ".md":
            for target in re.findall(r"\[[^\]]*\]\(([^)\s]+)\)", text):
                if target.startswith(("http://", "https://", "#", "mailto:")):
                    continue
                if not (p.parent / target.split("#")[0]).exists():
                    errors.append(f"{rel}：链接失效 {target}")
        for label, rx in LEAKS.items():
            for hit in rx.findall(text):
                if label == "邮箱" and (rel, hit) in PUBLIC_CONTACTS:
                    continue
                errors.append(f"{rel}：{label} {hit}")


def run() -> list[str]:
    errors: list[str] = []
    check_frontmatter(errors)
    cards = load_cards(errors)
    if not cards:
        errors.append("references/tools：没有找到工具卡")
        return errors
    check_cards(cards, errors)
    check_references(cards, errors)
    check_links_and_leaks(errors)
    return errors


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    errors = run()
    for e in errors:
        print(" -", e)
    print(f"发现 {len(errors)} 个问题" if errors else "通过：工具库结构有效")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
