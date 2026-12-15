"""Main file for generating results for GLOWMAW."""

from gamestate import GameState
from game_config import GameConfig
from game_optimization import OptimizationSetup
from optimization_program.run_script import OptimizationExecution
from utils.game_analytics.run_analysis import create_stat_sheet
from utils.rgs_verification import execute_all_tests
from src.state.run_sims import create_books
from src.write_data.write_configs import generate_configs

if __name__ == "__main__":

    num_threads = 10
    rust_threads = 20
    batching_size = 10000
    compression = True
    profiling = False

    import sys
    # Free-spin books are ~2.3 kB each (many tumble events): 100k bought bonuses
    # already weigh ~230 MB per mode, so buy modes run fewer sims than base modes.
    N = int(float(sys.argv[1])) if len(sys.argv) > 1 else int(5e5)
    NB = int(float(sys.argv[2])) if len(sys.argv) > 2 else int(1e5)
    num_sim_args = {"base": N, "ante": N, "bonus": NB, "super": NB, "feast": NB}
    if len(sys.argv) > 3:  # optional: only re-run some modes, e.g. "super"
        num_sim_args = {m: num_sim_args[m] for m in sys.argv[3].split(",")}

    run_conditions = {
        "run_sims": True,
        "run_optimization": True,  # Phase 3 (math optimisee)
        "run_analysis": True,
        "run_format_checks": True,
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
        generate_configs(gamestate)

    if run_conditions["run_analysis"]:
        custom_keys = [{"symbol": "scatter"}]
        create_stat_sheet(gamestate, custom_keys=custom_keys)

    if run_conditions["run_format_checks"]:
        execute_all_tests(config)
