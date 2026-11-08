from game_override import GameStateOverride
from src.events.events import update_freespin_event


class GameState(GameStateOverride):
    def run_spin(self, sim: int, simulation_seed=None):
        self.reset_seed(sim)
        self.repeat = True
        while self.repeat:
            self.reset_book()
            self.draw_board()
            self.tumble_sequence()
            self.win_manager.update_gametype_wins(self.gametype)

            if self.check_fs_condition() and self.check_freespin_entry():
                self.run_freespin_from_base()

            self.evaluate_finalwin()
            self.check_repeat()
        self.imprint_wins()

    def tumble_sequence(self):
        self.get_scatterpays_update_wins()
        self.emit_tumble_win_events()
        while self.win_data["totalWin"] > 0 and not self.wincap_triggered:
            self.tumble_game_board()
            self.get_scatterpays_update_wins()
            self.emit_tumble_win_events()
        self.end_sequence()

    def run_freespin(self):
        self.reset_fs_spin()
        if self.lure > 0:
            # super mode: the meter starts lit; tell the client before the first spin
            from game_events import lure_collect_event
            lure_collect_event(self, 0, [])
        while self.fs < self.tot_fs and not self.wincap_triggered:
            self.update_freespin()
            self.draw_board()
            self.tumble_sequence()
            self.win_manager.update_gametype_wins(self.gametype)
            if self.check_fs_condition() and not self.wincap_triggered:
                self.update_fs_retrigger_amt()
        self.end_freespin()
