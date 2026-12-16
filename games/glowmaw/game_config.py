"""GLOWMAW - 6x5 pay-anywhere tumble slot, abyssal bioluminescence theme.

Symbols: H1-H4 (high), L1-L5 (low), S (scatter "Abyss Pearl"), M (multiplier "Glow Orb").
- 8+ identical paying symbols anywhere pay; winners dissolve and the board tumbles.
- Base game: when the tumble sequence ends with a win, all Glow Orbs on the board
  are added together and multiply the sequence win.
- Free spins ("Feeding Frenzy"): Maw swallows every Glow Orb that lands; its value is
  added to the Lure meter, which never resets during the feature. Every winning free
  spin is multiplied by the Lure meter.
"""

import os
from src.config.config import Config
from src.config.distributions import Distribution
from src.config.betmode import BetMode


class GameConfig(Config):
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        super().__init__()
        self.game_id = "glowmaw"
        self.provider_number = 0
        self.provider_name = "GAMBDIDIE"
        self.game_name = "glowmaw"
        self.working_name = "Glowmaw"
        self.wincap = 10000.0
        self.win_type = "scatter"
        self.rtp = 0.9650
        self.construct_paths()

        self.num_reels = 6
        self.num_rows = [5] * self.num_reels

        t1, t2, t3 = (8, 9), (10, 11), (12, 30)
        pays = {
            "H1": (10.0, 25.0, 50.0),
            "H2": (2.5, 10.0, 25.0),
            "H3": (2.0, 5.0, 15.0),
            "H4": (1.5, 2.0, 12.0),
            "L1": (1.0, 1.5, 10.0),
            "L2": (0.8, 1.2, 8.0),
            "L3": (0.5, 1.0, 5.0),
            "L4": (0.4, 0.9, 4.0),
            "L5": (0.3, 0.8, 2.0),
        }
        pay_group = {}
        for sym, (a, b, c) in pays.items():
            pay_group[(t1, sym)] = a
            pay_group[(t2, sym)] = b
            pay_group[(t3, sym)] = c
        self.paytable = self.convert_range_table(pay_group)

        self.include_padding = True
        self.special_symbols = {"wild": [], "scatter": ["S"], "multiplier": ["M"]}

        self.freespin_triggers = {
            self.basegame_type: {4: 12, 5: 15, **{n: 20 for n in range(6, 31)}},
            self.freegame_type: {n: 5 for n in range(3, 31)},
        }
        self.anticipation_triggers = {
            self.basegame_type: min(self.freespin_triggers[self.basegame_type].keys()) - 1,
            self.freegame_type: min(self.freespin_triggers[self.freegame_type].keys()) - 1,
        }

        reels = {"BR0": "BR0.csv", "BR1": "BR1.csv", "FR0": "FR0.csv", "WCAP": "WCAP.csv"}
        self.reels = {}
        for r, f in reels.items():
            self.reels[r] = self.read_reels_csv(os.path.join(self.reels_path, f))
        self.padding_reels[self.basegame_type] = self.reels["BR0"]
        self.padding_reels[self.freegame_type] = self.reels["FR0"]

        # Glow Orb values (weights). Base orbs only matter on a winning sequence.
        base_mults = {2: 440, 3: 250, 4: 150, 5: 120, 6: 60, 8: 50, 10: 40, 12: 18, 15: 14, 20: 10, 25: 6, 50: 3, 100: 1.5, 250: 0.4, 500: 0.15}
        free_mults = {2: 640, 3: 300, 4: 200, 5: 150, 6: 80, 8: 60, 10: 45, 12: 20, 15: 15, 20: 12, 25: 8, 50: 4, 100: 2, 250: 0.6, 500: 0.25}
        wcap_mults = {25: 10, 50: 10, 100: 10, 250: 5, 500: 3}
        self.lure_start = {"base": 0, "ante": 0, "bonus": 0, "super": 25, "feast": 100}
        # ABYSS FEAST (very volatile buy): the round is one of three catches (free spins, Lure start, weight),
        # drawn when the feature starts; the client stages it as a pick (the shell the player opens reveals it)
        self.fs_fixed = {}
        self.fs_catch = {"feast": [(12, 50, 40), (8, 100, 40), (4, 250, 20)]}

        b, f = self.basegame_type, self.freegame_type
        maxwin = self.wincap

        def base_like(name, cost, base_reel, fs_hit_shape):
            return BetMode(
                name=name,
                cost=cost,
                rtp=self.rtp,
                max_win=maxwin,
                auto_close_disabled=False,
                is_feature=True,
                is_buybonus=False,
                distributions=[
                    Distribution(
                        criteria="wincap",
                        quota=0.001,
                        win_criteria=maxwin,
                        conditions={
                            "reel_weights": {b: {base_reel: 1}, f: {"FR0": 1, "WCAP": 4}},
                            "mult_values": {b: base_mults, f: wcap_mults},
                            "scatter_triggers": {4: 3, 5: 2, 6: 1},
                            "force_wincap": True,
                            "force_freegame": True,
                        },
                    ),
                    Distribution(
                        criteria="freegame",
                        quota=fs_hit_shape,
                        conditions={
                            "reel_weights": {b: {base_reel: 1}, f: {"FR0": 1}},
                            "mult_values": {b: base_mults, f: free_mults},
                            "scatter_triggers": {4: 100, 5: 12, 6: 2},
                            "force_wincap": False,
                            "force_freegame": True,
                        },
                    ),
                    Distribution(
                        criteria="0",
                        quota=0.4,
                        win_criteria=0.0,
                        conditions={
                            "reel_weights": {b: {base_reel: 1}},
                            "mult_values": {b: base_mults, f: free_mults},
                            "force_wincap": False,
                            "force_freegame": False,
                        },
                    ),
                    Distribution(
                        criteria="basegame",
                        quota=0.6 - fs_hit_shape - 0.001,
                        conditions={
                            "reel_weights": {b: {base_reel: 1}},
                            "mult_values": {b: base_mults, f: free_mults},
                            "force_wincap": False,
                            "force_freegame": False,
                        },
                    ),
                ],
            )

        def buy(name, cost, wincap_quota=0.002):
            return BetMode(
                name=name,
                cost=cost,
                rtp=self.rtp,
                max_win=maxwin,
                auto_close_disabled=False,
                is_feature=False,
                is_buybonus=True,
                distributions=[
                    Distribution(
                        criteria="wincap",
                        quota=wincap_quota,
                        win_criteria=maxwin,
                        conditions={
                            "reel_weights": {b: {"BR0": 1}, f: {"FR0": 1, "WCAP": 4}},
                            "mult_values": {b: base_mults, f: wcap_mults},
                            "scatter_triggers": {4: 3, 5: 2, 6: 1},
                            "force_wincap": True,
                            "force_freegame": True,
                        },
                    ),
                    Distribution(
                        criteria="freegame",
                        quota=1 - wincap_quota,
                        conditions={
                            "reel_weights": {b: {"BR0": 1}, f: {"FR0": 1}},
                            "mult_values": {b: base_mults, f: free_mults},
                            "scatter_triggers": {4: 100, 5: 12, 6: 2},
                            "force_wincap": False,
                            "force_freegame": True,
                        },
                    ),
                ],
            )

        self.mode_costs = {"base": 1.0, "ante": 1.25, "bonus": 100.0, "super": 200.0, "feast": 500.0}
        self.bet_modes = [
            base_like("base", self.mode_costs["base"], "BR0", 0.1),
            base_like("ante", self.mode_costs["ante"], "BR1", 0.15),
            buy("bonus", self.mode_costs["bonus"]),
            buy("super", self.mode_costs["super"]),
            buy("feast", self.mode_costs["feast"], 0.004),
        ]
