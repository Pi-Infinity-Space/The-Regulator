from control.auction.auctioneer import Auctioneer, Bid
from control.policy.presets import load_presets
from control.router.cascade import CascadeRouter
from control.supervisor.detectors import Supervisor


def test_presets_load():
    presets = load_presets()
    assert set(presets) == {"frugal", "balanced", "quality-first"}


def test_cascade_routes_to_small_cheapest_tier():
    router = CascadeRouter()
    plan = router.route(load_presets()["frugal"])
    assert plan.chain[0] == "small-cheap"


def test_supervisor_loop_detection():
    supervisor = Supervisor({"loop_n": 3, "stall_m": 5, "burn_k": 2})
    finding = None
    for _ in range(3):
        finding = supervisor.observe("agent-1", "search", '{"q":"same"}', True)
    assert finding is not None
    assert finding.kind == "loop"


def test_auction_is_value_ranked_with_fifo_fallback():
    auction = Auctioneer(slots=1)
    auction.submit(Bid("low", 1))
    auction.submit(Bid("high", 10))
    winners = auction.clear()
    assert winners[0].task_id == "high"
