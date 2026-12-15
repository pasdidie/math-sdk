"""Main file for generating results for sample lines-pay game."""

import os
import sys

from gamestate import GameState
from game_config import GameConfig
from game_optimization import OptimizationSetup
from optimization_program.run_script import OptimizationExecution
from utils.game_analytics.run_analysis import create_stat_sheet
from utils.rgs_verification import execute_all_tests
from src.state.run_sims import create_books
from src.write_data.write_configs import generate_configs

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
from shape_hold import shape_mode  # noqa: E402

if __name__ == "__main__":

    num_threads = 10
    rust_threads = 20
    batching_size = 5000
    compression = True
    profiling = False

    num_sim_args = {
        "base": int(1e6),
        "ante": int(1e6),
        "bonus": int(1e6),
        "super": int(1e6),
        "reels": int(1e6),
    }

    run_conditions = {
        "run_sims": True,
        "run_optimization": True,  # Phase 3 (math optimisee)
        "run_analysis": True,
        "run_format_checks": True,
    }
    # Iteration helpers (defaults = the full 1M run of every mode):
    #   SLAP_SIMS=100000         sims per mode
    #   SLAP_MODES=base,reels    only these modes (sims + optimisation)
    #   SLAP_STEPS=sims,opt      subset of sims,opt,analysis,checks
    if os.environ.get("SLAP_SIMS"):
        num_sim_args = {m: int(float(os.environ["SLAP_SIMS"])) for m in num_sim_args}
    if os.environ.get("SLAP_MODES"):
        num_sim_args = {m: n for m, n in num_sim_args.items() if m in os.environ["SLAP_MODES"].split(",")}
    if os.environ.get("SLAP_STEPS"):
        steps = os.environ["SLAP_STEPS"].split(",")
        run_conditions = {
            "run_sims": "sims" in steps,
            "run_optimization": "opt" in steps,
            "run_analysis": "analysis" in steps,
            "run_format_checks": "checks" in steps,
        }
    target_modes = list(num_sim_args.keys())

    config = GameConfig()
    gamestate = GameState(config)
    if run_conditions["run_optimization"] or run_conditions["run_analysis"]:
        optimization_setup_class = OptimizationSetup(config)

    if run_conditions["run_sims"]:
        create_books(
            gamestate,
            config,
            num_sim_args,
            batching_size,
            num_threads,
            compression,
            profiling,
        )

    generate_configs(gamestate)

    if run_conditions["run_optimization"]:
        OptimizationExecution().run_all_modes(config, target_modes, rust_threads)
        # v6: natural shape for the Silver Reels fences (tools/shape_hold.py),
        # before the configs so the lookup-table hashes are final
        for mode in target_modes:
            shape_mode(mode)
        generate_configs(gamestate)

    if run_conditions["run_analysis"]:
        custom_keys = [{"symbol": "scatter"}]
        try:
            create_stat_sheet(gamestate, custom_keys=custom_keys)
        except KeyError as exc:
            # v5: the exact-win line fences (line1/2/3, av_win + search, like
            # wincap) carry no "hr", which the SDK stat sheet requires. The
            # PAR sheet comes from tools/par_sheet.py instead.
            print(f"stat sheet skipped ({exc!r}); use tools/par_sheet.py")

    if run_conditions["run_format_checks"]:
        execute_all_tests(config)
