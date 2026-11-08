"""GLOWMAW executables."""

from copy import copy

from game_calculations import GameCalculations
from game_events import board_mult_info_event, lure_collect_event, lure_apply_event
from src.calculations.scatter import Scatter
from src.events.events import set_win_event, set_total_event, update_tumble_win_event


class GameExecutables(GameCalculations):
    def get_scatterpays_update_wins(self):
        self.win_data = Scatter.get_scatterpay_wins(self.config, self.board, global_multiplier=1)
        Scatter.record_scatter_wins(self)
        self.win_manager.tumble_win = self.win_data["totalWin"]
        self.win_manager.update_spinwin(self.win_data["totalWin"])

    def apply_orbs_base(self):
        """Base game: if the sequence won, multiply it by the sum of orbs on the board."""
        board_mult, info = self.get_board_multipliers()
        if self.win_manager.spin_win > 0 and board_mult > 0:
            base_win = copy(self.win_manager.spin_win)
            self.win_manager.set_spin_win(base_win * board_mult)
            board_mult_info_event(self, board_mult, info, base_win, self.win_manager.spin_win)
            update_tumble_win_event(self)
            self.record({"kind": "orb", "symbol": "M", "mult": int(min(board_mult, 100)), "gametype": self.gametype})

    def apply_lure_free(self):
        """Free spins: every orb is swallowed (Lure += value); winning spins are multiplied by the Lure."""
        added, info = self.get_board_multipliers()
        if added > 0:
            self.lure += added
            lure_collect_event(self, added, info)
        if self.win_manager.spin_win > 0 and self.lure > 1:
            base_win = copy(self.win_manager.spin_win)
            self.win_manager.set_spin_win(base_win * self.lure)
            lure_apply_event(self, base_win, self.win_manager.spin_win)
            update_tumble_win_event(self)

    def end_sequence(self):
        if self.gametype == self.config.freegame_type:
            self.apply_lure_free()
        else:
            self.apply_orbs_base()
        self.evaluate_wincap()
        if self.wincap_triggered:
            # clamp the spin so base + free never exceeds the cap
            over = self.win_manager.running_bet_win - self.config.wincap
            if over > 0:
                self.win_manager.set_spin_win(self.win_manager.spin_win - over)
        if self.win_manager.spin_win > 0:
            set_win_event(self)
        set_total_event(self)
