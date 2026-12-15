"""Set conditions/parameters for optimization program program"""

from optimization_program.optimization_config import (
    ConstructScaling,
    ConstructParameters,
    ConstructConditions,
    ConstructFenceBias,
    verify_optimization_input,
)


class OptimizationSetup:
    """"""

    def __init__(self, game_config):
        self.game_config = game_config
        wincaps = {}
        for bm in game_config.bet_modes:
            wincaps[bm.get_name()] = bm.get_wincap()

        self.game_config.opt_params = {}
        # v5 base / Double Chance split. Every entry is (hit rate 1-in-N,
        # average win in bet multiples); RTP share = avg / hr / cost. Line wins
        # are split by size (exact 1x / 2x / 3x criteria, then 4x+) so the
        # base pays real mid wins instead of collapsing onto 1x. The 4x+ line
        # fence takes the remaining RTP (its average must stay above 8x: the
        # optimizer needs a fence average above twice its smallest win).
        spin_split = {
            # v6: base hit rate 19 % -> 27 %. RTP moves from the top of the line
            # wins (4x+ fence 1/52 -> 1/160) into 1x / 2x hits, about half of
            # which are pie gag wins (the gag always pays).
            "base": {"freegame": (210, 61.0), "hold": (130, 21.0), "collect": (30, 2.8), "collectbig": (300, 12.0),
                     "line1": (8.7, 1.0), "line2": (12.5, 2.0), "line3": (50, 3.0), "basegame": 190},
            "ante": {"freegame": (105, 61.0), "hold": (130, 21.0), "collect": (30, 2.8), "collectbig": (300, 12.0),
                     "line1": (9, 1.0), "line2": (15.5, 2.0), "line3": (65, 3.0), "basegame": 190},
        }
        searches = {
            "freegame": {"symbol": "scatter"},
            "hold": {"symbol": "hold"},
            "collect": {"symbol": "collect", "size": "small"},
            "collectbig": {"symbol": "collect", "size": "big"},
        }
        for spin_mode_name, split in spin_split.items():
            cost = next(bm.get_cost() for bm in game_config.bet_modes if bm.get_name() == spin_mode_name)
            conds = {
                "wincap": ConstructConditions(
                    rtp=0.001, av_win=wincaps[spin_mode_name], search_conditions=wincaps[spin_mode_name]
                ).return_dict(),
                "0": ConstructConditions(rtp=0, av_win=0, search_conditions=0).return_dict(),
            }
            used = 0.001
            for crit, (hr, avg) in ((k, v) for k, v in split.items() if k != "basegame"):
                rtp = round(avg / hr / cost, 6)
                used += rtp
                if crit.startswith("line"):
                    # exact-win fence (like wincap): av_win in bet multiples
                    conds[crit] = ConstructConditions(rtp=rtp, av_win=avg, search_conditions=avg).return_dict()
                else:
                    conds[crit] = ConstructConditions(rtp=rtp, hr=hr, search_conditions=searches[crit]).return_dict()
            conds["basegame"] = ConstructConditions(hr=split["basegame"], rtp=round(game_config.rtp - used, 6)).return_dict()
            self.game_config.opt_params[spin_mode_name] = {
                "conditions": conds,
                "scaling": ConstructScaling(
                    [
                        {"criteria": "basegame", "scale_factor": 0.1, "win_range": (30, 1000), "probability": 1.0},
                        {"criteria": "collectbig", "scale_factor": 0.1, "win_range": (30, 1000), "probability": 1.0},
                        {"criteria": "freegame", "scale_factor": 0.8, "win_range": (500, 1000), "probability": 1.0},
                        {"criteria": "freegame", "scale_factor": 1.2, "win_range": (3000, 4900), "probability": 1.0},
                    ]
                ).return_dict(),
                "parameters": ConstructParameters(
                    num_show=5000,
                    num_per_fence=10000,
                    # v5: a mean/median floor of 4 forced skewed, mostly-dead
                    # distributions (the judges' "dead base wins")
                    min_m2m=1.0,
                    max_m2m=8,
                    pmb_rtp=1.0,
                    sim_trials=5000,
                    test_spins=[50, 100, 200],
                    test_weights=[0.3, 0.4, 0.3],
                    score_type="rtp",
                ).return_dict(),
                "distribution_bias": ConstructFenceBias(
                    applied_criteria=["basegame", "collect", "collectbig"],
                    bias_ranges=[(4.0, 10.0), (2.0, 3.5), (6.0, 15.0)],
                    bias_weights=[0.6, 0.5, 0.6],
                ).return_dict(),
            }

        # Single buy-bonus mode (55x), originally one block per Azure Anvil tier, all three starting from the same shape/values as
        # the original single "bonus" mode's block (same 0.001/0.964 RTP
        # split, same win-range scaling/bias). These are starting points for
        # the optimizer, not hand-tuned per tier -- revisit scaling/bias if
        # a tier's optimized win distribution looks off after a real run
        # (e.g. the 15-spin tier may want its win-range buckets shifted
        # higher than the 10-spin tier's, since more spins -> higher typical
        # win -- not assumed here, let the optimizer/analysis surface it).
        # v5: flatten the bottom of the buys (share of rounds under a quarter
        # of the cost): low range scaled down, cost-ish range scaled up.
        #            low range, low factor, mid range, mid factor, bias range
        buy_shape = {
            "bonus": ((0, 20), 0.5, (20, 80), 1.5, (30.0, 120.0)),
            "super": ((0, 44), 0.5, (44, 175), 1.6, (60.0, 250.0)),
        }
        for bonus_mode_name in ("bonus", "super"):
            low, low_f, mid, mid_f, bias = buy_shape[bonus_mode_name]
            self.game_config.opt_params[bonus_mode_name] = {
                "conditions": {
                    "wincap": ConstructConditions(
                        rtp=0.001,
                        av_win=wincaps[bonus_mode_name],
                        search_conditions=wincaps[bonus_mode_name],
                    ).return_dict(),
                    "freegame": ConstructConditions(rtp=0.964, hr="x").return_dict(),
                },
                "scaling": ConstructScaling(
                    [
                        {"criteria": "freegame", "scale_factor": low_f, "win_range": low, "probability": 1.0},
                        {"criteria": "freegame", "scale_factor": mid_f, "win_range": mid, "probability": 1.0},
                        {
                            "criteria": "freegame",
                            "scale_factor": 0.8,
                            "win_range": (500, 1000),
                            "probability": 1.0,
                        },
                        # v5: keep the expected win from rounds >= 40x cost
                        # (SDK 3-star etl40b limit 0.9) low: the Premiere
                        # upgrade adds many 3000x+ Matinee rounds
                        {
                            "criteria": "freegame",
                            "scale_factor": 1.2 if bonus_mode_name == "super" else 0.05,
                            "win_range": (3000, 4999),
                            "probability": 1.0,
                        },
                    ]
                ).return_dict(),
                "parameters": ConstructParameters(
                    num_show=5000,
                    num_per_fence=10000,
                    # v5: low mean/median so the bottom of the buy is flatter
                    # (a floor of 4 forced the median under a quarter of the cost).
                    min_m2m=1.0,
                    max_m2m=3,
                    pmb_rtp=1.0,
                    sim_trials=5000,
                    test_spins=[10, 20, 50],
                    test_weights=[0.6, 0.2, 0.2],
                    score_type="rtp",
                ).return_dict(),
                "distribution_bias": ConstructFenceBias(
                    applied_criteria=["freegame"],
                    bias_ranges=[bias],
                    bias_weights=[0.3],
                ).return_dict(),
            }

        # Silver Reels (hold & win buy, v3): one "hold" criteria + wincap.
        self.game_config.opt_params["reels"] = {
            "conditions": {
                "wincap": ConstructConditions(
                    rtp=0.001, av_win=wincaps["reels"], search_conditions=wincaps["reels"]
                ).return_dict(),
                "hold": ConstructConditions(rtp=0.964, hr="x").return_dict(),
            },
            "scaling": ConstructScaling(
                [
                    # v5: fewer rounds under a quarter of the cost (15.5x)
                    {"criteria": "hold", "scale_factor": 0.7, "win_range": (0, 15), "probability": 1.0},
                    {"criteria": "hold", "scale_factor": 1.3, "win_range": (15, 60), "probability": 1.0},
                    {"criteria": "hold", "scale_factor": 1.2, "win_range": (200, 600), "probability": 1.0},
                ]
            ).return_dict(),
            "parameters": ConstructParameters(
                num_show=5000,
                num_per_fence=10000,
                # v5: low mean/median so the bottom of the buy is flatter
                # (a floor of 4 forced the median under a quarter of the cost).
                min_m2m=1.0,
                max_m2m=3,
                pmb_rtp=1.0,
                sim_trials=5000,
                test_spins=[10, 20, 50],
                test_weights=[0.6, 0.2, 0.2],
                score_type="rtp",
            ).return_dict(),
            "distribution_bias": ConstructFenceBias(
                applied_criteria=["hold"],
                bias_ranges=[(25.0, 120.0)],
                bias_weights=[0.3],
            ).return_dict(),
        }

        verify_optimization_input(self.game_config, self.game_config.opt_params)
