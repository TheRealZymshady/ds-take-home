"""The last step: turn the risk level, the board and the industry view into a decision the vetting team can act on.

Why this exists (the project owner's reasoning, checked from an auditor's side in eval/decisions_draft.md):
- Different kinds of evidence carry different weight. The accounts describe the past (12-21 months old here). The board,
  any change of control, pending court cases and status say more about the future, because the board makes the
  decisions from here on. So a good past with a weak or brand-new board can't be trusted to continue.
- A company with modest revenue can still be the strongest in its industry, which matters when choosing a *main*
  supplier or client.

Decisions, best first:
- Preferred (main supplier candidate): Low risk, a strong board (8+/10), and the best in its industry (of 3+).
- Suitable: Low risk.
- Acceptable with conditions: Medium risk. Go ahead only once the flagged points are checked.
- Look closer: High risk. Don't take on without a closer review.
- Not eligible: being wound up, or no financial statements at all.
"""

from dataclasses import dataclass

from src.flags import Facts
from src.industry import Standing
from src.score import Scorecard

STRONG_BOARD = 8.0


@dataclass
class Decision:
    label: str
    reason: str
    outlook: list[str]  # what the forward-looking evidence says, in plain words

    def text(self) -> str:
        return f"Decision: {self.label}. {self.reason}\nLooking ahead: " + " ".join(self.outlook)


def board_rating(card: Scorecard) -> float | None:
    return next(p.rating for p in card.pillars if p.name == "Board and ownership")


def outlook(company: dict, facts: Facts, card: Scorecard) -> list[str]:
    """Separate what points to the future from what describes the past."""
    codes = {f.code for f in facts.flags}
    board = board_rating(card)
    out = []

    if "control_change" in codes or "board_turnover" in codes:
        out.append("The board changed in the last year, so the financial results were earned under the previous "
                   "board and may not carry on.")  # fmt: skip
    elif board is not None and board >= STRONG_BOARD:
        out.append(f"The board is stable and experienced ({board:.1f}/10), which supports the current performance continuing.")
    elif board is not None:
        out.append(f"The board rates {board:.1f}/10, so how well the company is steered from here is less certain.")

    pending = [k for k in company["litigation"]["cases"] if k["role"] == "defendant" and k["status"] == "Pending"]
    if pending:
        total = sum(k["claimAmount"] for k in pending)
        out.append(f"{len(pending)} case(s) against it are still open (RM{total / 1e6:.2f}M claimed), which could still land on it.")

    years = company["financials"]["years"]
    if len(years) > 1 and years[0]["statements"]["revenue"] > 0:
        first, last = years[0]["statements"], years[-1]["statements"]
        rev = last["revenue"] / first["revenue"] - 1
        profit_up = last["profitAfterTax"] > first["profitAfterTax"]
        direction = "growing" if rev > 0.05 else "shrinking" if rev < -0.05 else "flat"
        out.append(f"Revenue has been {direction} ({rev:+.0%} over the years shown) and profit is "
                   f"{'improving' if profit_up else 'getting worse'}.")  # fmt: skip
    if years:
        out.append(f"The latest accounts end {years[-1]['financialYearEnd']}, so all of this is at least a year old.")
    return out


def decide(company: dict, facts: Facts, card: Scorecard, standing: Standing) -> Decision:
    codes = {f.code for f in facts.flags}
    board = board_rating(card)
    look = outlook(company, facts, card)

    if "status" in codes:
        return Decision("Not eligible", "It is being wound up.", look)
    if not company["financials"]["years"]:
        return Decision("Not eligible", "There are no financial statements, so it can't be evaluated; it needs to "
                        "provide audited accounts first.", look)  # fmt: skip
    if card.risk == "High":
        why = "; ".join(card.knockouts) if card.knockouts else f"its score is {card.total:.0f}/100"
        return Decision("Look closer", f"High risk because {why}. Don't take it on without a closer review.", look)
    if card.risk == "Medium":
        return Decision("Acceptable with conditions", f"Medium risk ({card.total:.0f}/100): go ahead only once the "
                        "flagged points are checked.", look)  # fmt: skip

    top_of_industry = standing.rank == 1 and standing.peers >= 3
    if board is not None and board >= STRONG_BOARD and top_of_industry:
        return Decision("Preferred (main supplier candidate)",
                        f"Low risk ({card.total:.0f}/100), a strong board ({board:.1f}/10), and the strongest of "
                        f"{standing.peers} in {standing.industry} in this sample.", look)  # fmt: skip
    held_back = []
    if not top_of_industry:
        held_back.append("it isn't the strongest in its industry here")
    if board is None or board < STRONG_BOARD:
        held_back.append(f"its board rates {board:.1f}/10, below the 8 needed for a main supplier")
    return Decision("Suitable", f"Low risk ({card.total:.0f}/100). Not a main-supplier pick because "
                    + " and ".join(held_back) + ".", look)  # fmt: skip
