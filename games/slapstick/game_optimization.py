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
        # v4 split (fractions of the mode cost; avg win = hr * rtp * cost):
        # free spins (Matinee with Encore) ~56x, natural Silver Reels ~24x,
        # line wins the rest. Double Chance (ante) = free spins twice as often,
        # Silver Reels unchanged.
        #           fs_hr fs_rtp hold_hr hold_rtp bg_hr bg_rtp
        spin_split = {
            "base": (200, 0.280, 120, 0.200, 3.6, 0.484),
            "ante": (100, 0.448, 120, 0.160, 3.6, 0.356),
        }
        for spin_mode_name, (fs_hr, fs_rtp, hold_hr, hold_rtp, bg_hr, bg_rtp) in spin_split.items():
            self.game_config.opt_params[spin_mode_name] = {
                "conditions": {
                    "wincap": ConstructConditions(
                        rtp=0.001, av_win=wincaps[spin_mode_name], search_conditions=wincaps[spin_mode_name]
                    ).return_dict(),
                    "0": ConstructConditions(rtp=0, av_win=0, search_conditions=0).return_dict(),
                    # CLAUDE.md section 4: base RTP split ~65-70% basegame /
                    # ~30-35% freegame. 0.647/0.317 (of total 0.965) -> ~67/33.
                    "freegame": ConstructConditions(
                        rtp=fs_rtp, hr=fs_hr, search_conditions={"symbol": "scatter"}
                    ).return_dict(),
                    "hold": ConstructConditions(
                        rtp=hold_rtp, hr=hold_hr, search_conditions={"symbol": "hold"}
                    ).return_dict(),
                    "basegame": ConstructConditions(hr=bg_hr, rtp=bg_rtp).return_dict(),
                },
                "scaling": ConstructScaling(
                    [
                        {"criteria": "basegame", "scale_factor": 1.2, "win_range": (1, 2), "probability": 1.0},
                        {"criteria": "basegame", "scale_factor": 1.5, "win_range": (10, 20), "probability": 1.0},
                        {
                            "criteria": "freegame",
                            "scale_factor": 0.8,
                            "win_range": (500, 1000),
                            "probability": 1.0,
                        },
                        {
                            "criteria": "freegame",
                            "scale_factor": 1.2,
                            "win_range": (3000, 4900),
                            "probability": 1.0,
                        },
                    ]
                ).return_dict(),
                "parameters": ConstructParameters(
                    num_show=5000,
                    num_per_fence=10000,
                    min_m2m=4,
                    max_m2m=8,
                    pmb_rtp=1.0,
                    sim_trials=5000,
                    test_spins=[50, 100, 200],
                    test_weights=[0.3, 0.4, 0.3],
                    score_type="rtp",
                ).return_dict(),
                "distribution_bias": ConstructFenceBias(
                    applied_criteria=["basegame"],
                    bias_ranges=[(2.0, 3.0)],
                    bias_weights=[0.5],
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
        for bonus_mode_name in ("bonus", "super"):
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
                        {
                            "criteria": "freegame",
                            "scale_factor": 1.2,
                            "win_range": (1, 20),
                            "probability": 1.0,
                        },
                        {
                            "criteria": "freegame",
                            "scale_factor": 0.5,
                            "win_range": (20, 50),
                            "probability": 1.0,
                        },
                        {
                            "criteria": "freegame",
                            "scale_factor": 1.8,
                            "win_range": (50, 100),
                            "probability": 1.0,
                        },
                        {
                            "criteria": "freegame",
                            "scale_factor": 0.8,
                            "win_range": (500, 1000),
                            "probability": 1.0,
                        },
                        {
                            "criteria": "freegame",
                            "scale_factor": 1.2,
                            "win_range": (3000, 4900),
                            "probability": 1.0,
                        },
                    ]
                ).return_dict(),
                "parameters": ConstructParameters(
                    num_show=5000,
                    num_per_fence=10000,
                    min_m2m=4,
                    max_m2m=8,
                    pmb_rtp=1.0,
                    sim_trials=5000,
                    test_spins=[10, 20, 50],
                    test_weights=[0.6, 0.2, 0.2],
                    score_type="rtp",
                ).return_dict(),
                "distribution_bias": ConstructFenceBias(
                    applied_criteria=["freegame"],
                    bias_ranges=[(50.0, 100.0)],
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
                    {"criteria": "hold", "scale_factor": 1.1, "win_range": (10, 40), "probability": 1.0},
                    {"criteria": "hold", "scale_factor": 1.2, "win_range": (200, 600), "probability": 1.0},
                ]
            ).return_dict(),
            "parameters": ConstructParameters(
                num_show=5000,
                num_per_fence=10000,
                min_m2m=4,
                max_m2m=8,
                pmb_rtp=1.0,
                sim_trials=5000,
                test_spins=[10, 20, 50],
                test_weights=[0.6, 0.2, 0.2],
                score_type="rtp",
            ).return_dict(),
            "distribution_bias": ConstructFenceBias(
                applied_criteria=["hold"],
                bias_ranges=[(60.0, 150.0)],
                bias_weights=[0.3],
            ).return_dict(),
        }

        verify_optimization_input(self.game_config, self.game_config.opt_params)
