#!/usr/bin/env python3
"""判断类问题的小计算器（仅用标准库）。

用法示例：
  python scripts/calc.py bet --p 0.7 --win 0.3 --loss 0.6 --capital 200000 --stake 100000
  python scripts/calc.py ruin --p 0.7 --win 0.3 --loss 0.6 --fraction 0.5 --rounds 20 --floor 0.5
  python scripts/calc.py bayes --prior 0.01 --hit 0.9 --false-alarm 0.05
  python scripts/calc.py evpi --probs 0.4,0.6 --option 做=100,-50 --option 不做=0,0
  python scripts/calc.py brier 0.7:1 0.6:0 0.9:1
  python scripts/calc.py sample --base 0.40 --lift 0.015

win / loss 都是相对投入额的比例：赢时赚 30% 写 0.3，输时亏 60% 写 0.6，全亏写 1。
"""
from __future__ import annotations

import argparse
import math
import random
import sys
from statistics import NormalDist


def edge(p: float, win: float, loss: float) -> float:
    """单次期望收益，相对投入额。"""
    return p * win - (1 - p) * loss


def breakeven(win: float, loss: float) -> float:
    """期望刚好为零的胜率。"""
    return loss / (win + loss)


def kelly(p: float, win: float, loss: float, rate: float = 0.0) -> float:
    """令长期对数增长最大的投入比例；不值得投时为 0。可大于 1（意味着加杠杆）。

    rate 是每轮把钱存着能拿到的无风险收益率。
    """
    if win <= rate:
        return 0.0
    return max(0.0, (1 + rate) * (p / (loss + rate) - (1 - p) / (win - rate)))


def growth(p: float, win: float, loss: float, fraction: float) -> float:
    """每轮投入总资本的 fraction 时，每轮的对数增长率。"""
    if fraction * loss >= 1:
        return -math.inf
    return p * math.log(1 + fraction * win) + (1 - p) * math.log(1 - fraction * loss)


def posterior(prior: float, hit: float, false_alarm: float) -> float:
    """看到一次阳性证据后，假设为真的概率。"""
    true_pos = prior * hit
    total = true_pos + (1 - prior) * false_alarm
    if total == 0:
        raise ValueError("在这组数字下不可能出现阳性证据")
    return true_pos / total


def evpi(probs: list[float], payoffs: dict[str, list[float]]) -> tuple[str, float, float]:
    """返回（当前最优选项，其期望，完全信息的价值上限）。"""
    expected = {k: sum(p * v for p, v in zip(probs, vals)) for k, vals in payoffs.items()}
    best = max(expected, key=expected.get)
    informed = sum(p * max(vals[i] for vals in payoffs.values()) for i, p in enumerate(probs))
    return best, expected[best], informed - expected[best]


def ruin(p: float, win: float, loss: float, fraction: float, rounds: int, floor: float,
         trials: int = 20000, seed: int = 0) -> tuple[float, float]:
    """模拟：返回（途中跌破 floor×初始资本的比例，期末资本中位数/初始资本）。"""
    rng = random.Random(seed)
    broke, finals = 0, []
    for _ in range(trials):
        wealth, hit_floor = 1.0, False
        for _ in range(rounds):
            wealth *= 1 + fraction * win if rng.random() < p else 1 - fraction * loss
            if wealth <= floor:
                hit_floor = True
        broke += hit_floor
        finals.append(wealth)
    finals.sort()
    mid = len(finals) // 2
    median = finals[mid] if len(finals) % 2 else (finals[mid - 1] + finals[mid]) / 2
    return broke / trials, median


def brier(pairs: list[tuple[float, int]]) -> float:
    """布里尔分数，越低越好；永远报 50% 得 0.25。"""
    return sum((p - o) ** 2 for p, o in pairs) / len(pairs)


def sample_size(base: float, lift: float, power: float = 0.8, alpha: float = 0.05) -> int:
    """两组比较比例时，每组需要的人数（双侧检验，正态近似）。"""
    other = base + lift
    if not (0 < base < 1 and 0 < other < 1) or lift == 0:
        raise ValueError("base 与 base+lift 都要在 0 和 1 之间，lift 不能为 0")
    z = NormalDist().inv_cdf(1 - alpha / 2) + NormalDist().inv_cdf(power)
    return math.ceil(z ** 2 * (base * (1 - base) + other * (1 - other)) / lift ** 2)


def _prob(text: str) -> float:
    value = float(text)
    if not 0 <= value <= 1:
        raise argparse.ArgumentTypeError(f"概率要在 0 到 1 之间：{text}")
    return value


def _positive(text: str) -> float:
    value = float(text)
    if value <= 0:
        raise argparse.ArgumentTypeError(f"要大于 0：{text}")
    return value


def _loss(text: str) -> float:
    value = _positive(text)
    if value > 1:
        raise argparse.ArgumentTypeError("loss 是亏掉投入额的比例，最大为 1")
    return value


def cmd_bet(a: argparse.Namespace) -> None:
    f = kelly(a.p, a.win, a.loss)
    print(f"单次期望：投入额的 {edge(a.p, a.win, a.loss):+.1%}")
    print(f"盈亏平衡胜率：{breakeven(a.win, a.loss):.1%}（你的估计是 {a.p:.1%}）")
    print(f"凯利上限：总资本的 {f:.1%}；半凯利 {f / 2:.1%}")
    if a.capital:
        print(f"折成金额：上限 {f * a.capital:,.0f}；半凯利 {f / 2 * a.capital:,.0f}")
    if a.rate:
        g = kelly(a.p, a.win, a.loss, a.rate)
        money = f"，约 {g * a.capital:,.0f}；半凯利约 {g / 2 * a.capital:,.0f}" if a.capital else ""
        print(f"若存着每轮能拿 {a.rate:.1%}：上限降到总资本的 {g:.1%}{money}")
    if a.capital and a.stake:
        share = a.stake / a.capital
        rate = growth(a.p, a.win, a.loss, share)
        verdict = "长期会缩水" if rate < 0 else "长期为正"
        shown = "归零" if rate == -math.inf else f"{math.exp(rate) - 1:+.2%}"
        print(f"若每轮都投总资本的 {share:.1%}：每轮典型增长 {shown}（{verdict}）")
    print("胜率估错时的凯利上限：")
    for delta in (-0.10, -0.05, 0.05):
        q = a.p + delta
        if 0 < q < 1:
            print(f"  胜率 {q:.0%} → {kelly(q, a.win, a.loss):.1%}")
    print("前提：可反复下注、按当前资本比例投入、各次独立。一次性赌局只看能否承受最坏结果。")


def cmd_ruin(a: argparse.Namespace) -> None:
    broke, median = ruin(a.p, a.win, a.loss, a.fraction, a.rounds, a.floor, a.trials)
    print(f"{a.rounds} 轮内曾跌破初始资本 {a.floor:.0%} 的概率：约 {broke:.0%}")
    print(f"期末资本中位数：初始的 {median:.2f} 倍（模拟 {a.trials} 次）")


def cmd_bayes(a: argparse.Namespace) -> None:
    post = posterior(a.prior, a.hit, a.false_alarm)
    print(f"更新前 {a.prior:.1%} → 更新后 {post:.1%}")
    if a.false_alarm > 0:
        print(f"证据强度（似然比）：{a.hit / a.false_alarm:.1f}")


def cmd_evpi(a: argparse.Namespace) -> None:
    probs = [_prob(x) for x in a.probs.split(",")]
    if abs(sum(probs) - 1) > 1e-6:
        raise ValueError("各情形的概率之和要等于 1")
    payoffs: dict[str, list[float]] = {}
    for item in a.option:
        name, _, vals = item.partition("=")
        payoffs[name] = [float(x) for x in vals.split(",")]
        if len(payoffs[name]) != len(probs):
            raise ValueError(f"选项“{name}”的收益个数与情形个数不一致")
    best, value, cap = evpi(probs, payoffs)
    print(f"现在就定：选“{best}”，期望 {value:g}")
    print(f"完全信息的价值上限：{cap:g}。任何调研的成本超过它就不值得做。")


def cmd_brier(a: argparse.Namespace) -> None:
    pairs = []
    for item in a.pairs:
        p, _, o = item.partition(":")
        if o not in ("0", "1"):
            raise ValueError(f"格式是 概率:结果，结果只能是 0 或 1：{item}")
        pairs.append((_prob(p), int(o)))
    print(f"布里尔分数：{brier(pairs):.3f}（越低越好；一直报 50% 得 0.250），共 {len(pairs)} 条")


def cmd_sample(a: argparse.Namespace) -> None:
    n = sample_size(a.base, a.lift)
    print(f"从 {a.base:.1%} 变到 {a.base + a.lift:.1%}：每组约 {n:,} 人（八成把握测出，5% 误报）")
    print("人数不够时，“没测出差异”不等于没有效果。")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="判断类问题的小计算器")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def odds(s: argparse.ArgumentParser) -> None:
        s.add_argument("--p", type=_prob, required=True, help="胜率")
        s.add_argument("--win", type=_positive, required=True, help="赢时收益 / 投入额")
        s.add_argument("--loss", type=_loss, required=True, help="输时亏损 / 投入额")

    s = sub.add_parser("bet", help="期望、盈亏平衡、凯利仓位")
    odds(s)
    s.add_argument("--capital", type=_positive)
    s.add_argument("--stake", type=_positive)
    s.add_argument("--rate", type=_prob, default=0.0, help="同一段时间存着能拿的利率，如 0.015")
    s.set_defaults(func=cmd_bet)

    s = sub.add_parser("ruin", help="模拟反复下注的出局概率")
    odds(s)
    s.add_argument("--fraction", type=_prob, required=True, help="每轮投入总资本的比例")
    s.add_argument("--rounds", type=int, default=20)
    s.add_argument("--floor", type=_prob, default=0.5, help="跌到初始资本的几成算出局")
    s.add_argument("--trials", type=int, default=20000)
    s.set_defaults(func=cmd_ruin)

    s = sub.add_parser("bayes", help="用基准率和证据更新概率")
    s.add_argument("--prior", type=_prob, required=True)
    s.add_argument("--hit", type=_prob, required=True, help="假设为真时出现该证据的概率")
    s.add_argument("--false-alarm", type=_prob, required=True, help="假设为假时出现该证据的概率")
    s.set_defaults(func=cmd_bayes)

    s = sub.add_parser("evpi", help="信息最多值多少钱")
    s.add_argument("--probs", required=True)
    s.add_argument("--option", action="append", required=True, help="名称=各情形收益")
    s.set_defaults(func=cmd_evpi)

    s = sub.add_parser("sample", help="随机试验每组要多少人")
    s.add_argument("--base", type=float, required=True, help="现在的比例，如 0.40")
    s.add_argument("--lift", type=float, required=True, help="想测出的变化，如 0.015 表示 1.5 个百分点")
    s.set_defaults(func=cmd_sample)

    s = sub.add_parser("brier", help="给一组预测打分")
    s.add_argument("pairs", nargs="+")
    s.set_defaults(func=cmd_brier)
    return ap


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except (ValueError, argparse.ArgumentTypeError) as exc:
        print(f"输入有误：{exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
