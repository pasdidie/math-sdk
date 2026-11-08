"""Raw (natural, un-optimised) RTP of GLOWMAW, outside any forced distribution.

Base / ante: plain spins from the base reelstrip, free spins only when they trigger
naturally (no wincap forcing, no criteria repeat). Bonus / super: free spins entered
with the bought scatter count distribution, no wincap forcing.

Usage: PYTHONPATH=.:games/glowmaw python games/glowmaw/tools/raw_rtp.py [mode ...] [-n N]
"""
import sys
import argparse
from multiprocessing import Pool

sys.path[:0] = [".", "games/glowmaw"]
from game_config import GameConfig
from gamestate import GameState
from src.wins.win_manager import WinManager


class Natural(GameState):
    def setup(self, mode):
        self.betmode = mode
        bm = self.get_betmode(mode)
        dists = {d._criteria: d._conditions for d in bm.get_distributions()}
        self.buy = bm._name in ("bonus", "super")
        fg = dists["freegame"]
        self.nat = {
            "reel_weights": fg["reel_weights"],
            "mult_values": fg["mult_values"],
            "scatter_triggers": fg["scatter_triggers"],
            "force_wincap": False,
            "force_freegame": self.buy,
        }
        self.criteria = "freegame"
        self.win_manager = WinManager(self.config.basegame_type, self.config.freegame_type, bm._wincap)

    def get_current_distribution_conditions(self):
        return self.nat

    def check_freespin_entry(self, scatter_key="scatter"):
        return True

    def check_repeat(self):
        self.repeat = False

    def draw_board(self, emit_event=True, trigger_symbol="scatter"):
        if self.buy and self.gametype == self.config.basegame_type:
            from src.calculations.statistics import get_random_outcome
            self.force_special_board(trigger_symbol, get_random_outcome(self.nat["scatter_triggers"]))
        else:
            self.create_board_reelstrips()
        if emit_event:
            from src.events.events import reveal_event
            reveal_event(self)

    def imprint_wins(self):
        self.temp_wins = []


def work(args):
    mode, start, n = args
    gs = Natural(GameConfig())
    gs.setup(mode)
    tot = base = free = 0.0
    hits = fs = 0
    big = 0
    mx = 0.0
    fsw = []
    for sim in range(start, start + n):
        gs.run_spin(sim)
        w = gs.final_win
        tot += w
        base += gs.book.basegame_wins
        free += gs.book.freegame_wins
        hits += w > 0
        if gs.triggered_freegame:
            fs += 1
            fsw.append(gs.book.freegame_wins)
        mx = max(mx, w)
        big += w >= 100
    return tot, base, free, hits, fs, mx, big, fsw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("modes", nargs="*", default=["base", "ante", "bonus", "super"])
    ap.add_argument("-n", type=int, default=200000)
    ap.add_argument("-p", type=int, default=10)
    a = ap.parse_args()
    cfg = GameConfig()
    for mode in a.modes:
        n = a.n if mode in ("base", "ante") else max(a.n // 5, 2000)
        chunk = n // a.p
        with Pool(a.p) as pool:
            res = pool.map(work, [(mode, 10_000_000 + i * chunk, chunk) for i in range(a.p)])
        n = chunk * a.p
        tot = sum(r[0] for r in res); base = sum(r[1] for r in res); free = sum(r[2] for r in res)
        hits = sum(r[3] for r in res); fs = sum(r[4] for r in res); mx = max(r[5] for r in res)
        big = sum(r[6] for r in res)
        fsw = sorted(x for r in res for x in r[7])
        cost = cfg.mode_costs[mode]
        print(f"[{mode}] n={n} cost={cost} RTP={tot / n / cost:.4f} (base {base / n / cost:.4f} / free {free / n / cost:.4f})"
              f" hit={hits / n:.4f} FS=1/{n / fs if fs else 0:.0f} max={mx:.0f}x  >=100x 1/{n / big if big else 0:.0f}")
        if fsw:
            q = lambda p: fsw[min(len(fsw) - 1, int(p * len(fsw)))]
            print(f"     FS avg {sum(fsw) / len(fsw):.1f}x  median {q(0.5):.1f}  p90 {q(0.9):.1f}  p99 {q(0.99):.1f}  max {fsw[-1]:.0f}")


if __name__ == "__main__":
    main()
