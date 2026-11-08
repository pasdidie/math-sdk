"""GLOWMAW calculations."""

from src.executables.executables import Executables


class GameCalculations(Executables):
    def get_board_multipliers(self, multiplier_key: str = "multiplier"):
        """Sum of Glow Orb values on the board and their positions."""
        total = 0
        info = []
        for reel, _ in enumerate(self.board):
            for row, _ in enumerate(self.board[reel]):
                sym = self.board[reel][row]
                if sym.check_attribute(multiplier_key):
                    value = sym.get_attribute(multiplier_key)
                    total += value
                    info.append({"reel": reel, "row": row, "value": value})
        return total, info
