class QuotaExceededError(Exception):
    def __init__(self, current_balance: float, deficit: float):
        self.current_balance = current_balance
        self.deficit = deficit
        super().__init__(f"Quota exceeded by {deficit} credits")

class UserNotFoundError(Exception):
    def __init__(self):
        super().__init__("User not found")

class UserAlreadyExistsError(Exception):
    def __init__(self):
        super().__init__("User already exists")