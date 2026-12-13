from game_calculations import GameCalculations
from src.calculations.lines import Lines


class GameExecutables(GameCalculations):

    def evaluate_lines_board(self):
        """Populate win-data, record wins, transmit events."""
        # "combined": Wild multipliers added on the line, times the global
        # (Encore) multiplier, which stays 1 outside Matinee free spins.
        self.win_data = Lines.get_lines(
            self.board, self.config, multiplier_method="combined", global_multiplier=self.global_multiplier
        )
        Lines.record_lines_wins(self)
        self.win_manager.update_spinwin(self.win_data["totalWin"])
        Lines.emit_linewin_events(self)
