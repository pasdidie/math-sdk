"""Optimizer targets for GLOWMAW.

Shares mirror the raw (natural) simulation measured by tools/raw_rtp.py, so the
optimizer only nudges weights instead of reshaping the game:
  base  raw: basegame 0.715 / free spins 0.235, hit 26.8 %, FS 1 in 360
  ante  raw: basegame 0.524 / free spins 0.444 (cost-normalised), FS 1 in 167
"""

from optimization_program.optimization_config import (
    ConstructScaling,
    ConstructParameters,
    ConstructConditions,
    ConstructFenceBias,
    verify_optimization_input,
)


def params(test_spins, test_weights):
    return ConstructParameters(
        num_show=5000,
        num_per_fence=10000,
        min_m2m=4,
        max_m2m=8,
        pmb_rtp=1.0,
        sim_trials=5000,
        test_spins=test_spins,
        test_weights=test_weights,
        score_type="rtp",
    ).return_dict()


class OptimizationSetup:
    def __init__(self, game_config):
        self.game_config = game_config
        cap = {bm.get_name(): bm.get_wincap() for bm in game_config.bet_modes}

        def base_like(name, wincap_rtp, fs_rtp, fs_hr, base_hr):
            base_rtp = round(game_config.rtp - wincap_rtp - fs_rtp, 4)
            return {
                "conditions": {
                    "wincap": ConstructConditions(rtp=wincap_rtp, av_win=cap[name], search_conditions=cap[name]).return_dict(),
                    "0": ConstructConditions(rtp=0, av_win=0, search_conditions=0).return_dict(),
                    "freegame": ConstructConditions(rtp=fs_rtp, hr=fs_hr, search_conditions={"symbol": "scatter"}).return_dict(),
                    "basegame": ConstructConditions(hr=base_hr, rtp=base_rtp).return_dict(),
                },
                "scaling": ConstructScaling(
                    [
                        {"criteria": "basegame", "scale_factor": 1.1, "win_range": (1, 3), "probability": 1.0},
                        {"criteria": "freegame", "scale_factor": 1.1, "win_range": (1000, 5000), "probability": 1.0},
                    ]
                ).return_dict(),
                "parameters": params([50, 100, 200], [0.3, 0.4, 0.3]),
                "distribution_bias": ConstructFenceBias(
                    applied_criteria=["basegame"], bias_ranges=[(2.0, 4.0)], bias_weights=[0.4]
                ).return_dict(),
            }

        def buy(name, wincap_rtp, lo, hi):
            return {
                "conditions": {
                    "wincap": ConstructConditions(rtp=wincap_rtp, av_win=cap[name], search_conditions=cap[name]).return_dict(),
                    "freegame": ConstructConditions(rtp=round(game_config.rtp - wincap_rtp, 4), hr="x").return_dict(),
                },
                "scaling": ConstructScaling(
                    [{"criteria": "freegame", "scale_factor": 1.1, "win_range": (1000, 5000), "probability": 1.0}]
                ).return_dict(),
                "parameters": params([10, 20, 50], [0.6, 0.2, 0.2]),
                "distribution_bias": ConstructFenceBias(
                    applied_criteria=["freegame"], bias_ranges=[(lo, hi)], bias_weights=[0.1]
                ).return_dict(),
            }

        self.game_config.opt_params = {
            "base": base_like("base", 0.003, 0.24, 360, 3.7),
            "ante": base_like("ante", 0.003, 0.44, 167, 3.45),
            "bonus": buy("bonus", 0.004, 80.0, 140.0),
            "super": buy("super", 0.0035, 160.0, 260.0),
            # very volatile: most rounds well under the price; max win ~1 in 13,000 buys (etl10k limit 0.8)
            "feast": buy("feast", 0.0015, 60.0, 300.0),
        }
        verify_optimization_input(self.game_config, self.game_config.opt_params)
