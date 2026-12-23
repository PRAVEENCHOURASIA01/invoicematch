class Problem(Exception):
    status = 422

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFound(Problem):
    status = 404


class NoWorkspace(Problem):
    status = 401


class Conflict(Problem):
    status = 409


class TooManyRequests(Problem):
    status = 429
