from game_override import GameStateOverride
from src.events.events import reveal_event


class GameState(GameStateOverride):
    """Handles game logic and events for a single simulation number/game-round."""

    def run_spin(self, sim, simulation_seed=None):
        self.reset_seed(sim)
        self.repeat = True
        while self.repeat:
            self.reset_book()
            if self.hold_mode():
                # Silver Reels buy: the hold & win feature is the whole round
                self.run_hold()
                self.evaluate_finalwin()
                self.check_repeat()
                continue
            self.draw_board()
            # Base game random feature: the pie gag (never on a trigger board,
            # scatters are never splattered).
            self.apply_pie_gag()

            self.evaluate_lines_board()
            if self.check_collect_condition():
                # v5: the projector collects the 1-3 canisters on the board
                self.run_canister_collect()

            self.win_manager.update_gametype_wins(self.gametype)
            if self.check_fs_condition():
                self.run_freespin_from_base()
            elif self.check_hold_condition():
                # v4: natural Silver Reels, the board's canisters are held
                self.run_hold(start_coins=self.board_coins())

            self.evaluate_finalwin()
            self.check_repeat()
        self.imprint_wins()

    def run_freespin(self):
        self.reset_fs_spin()
        self.sticky_wilds = []
        self.upgraded = False
        self.global_multiplier = 1
        while self.fs < self.tot_fs and not self.wincap_triggered:
            self.update_freespin()
            # re-read every spin: a Matinee retrigger upgrades to the Premiere
            sticky = self.sticky_mode()
            encore = self.encore_mode()
            if sticky:
                self.draw_board(emit_event=False)
                self.overlay_sticky_wilds()
                reveal_event(self)
                new_wilds = self.lock_new_wilds()
                if encore:
                    self.update_encore(len(new_wilds))
            else:
                self.draw_board()
                if encore:
                    self.update_encore()

            self.evaluate_lines_board()

            if self.check_fs_condition():
                self.update_fs_retrigger_amt()
                if encore and not self.upgraded:
                    self.upgrade_to_premiere()

            self.win_manager.update_gametype_wins(self.gametype)
            self.evaluate_wincap()

        self.end_freespin()
