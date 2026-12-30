class AppError(Exception):
    """An expected problem. The message is shown to the user, so it is in Indonesian."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message
