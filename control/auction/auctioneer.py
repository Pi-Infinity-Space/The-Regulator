from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Bid:
    task_id: str
    value: float


class Auctioneer:
    def __init__(self, slots: int, window_s: float = 5.0) -> None:
        self.slots = slots
        self.window_s = window_s
        self.queue: list[Bid] = []

    def submit(self, bid: Bid) -> None:
        self.queue.append(bid)

    def clear(self) -> list[Bid]:
        try:
            ranked = sorted(self.queue, key=lambda bid: bid.value, reverse=True)
            winners, self.queue = ranked[: self.slots], ranked[self.slots :]
            return winners
        except (TypeError, ValueError, OverflowError):
            winners, self.queue = self.queue[: self.slots], self.queue[self.slots :]
            return winners
