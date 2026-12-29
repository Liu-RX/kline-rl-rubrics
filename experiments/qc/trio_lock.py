"""Local process locks for resumable trio workers. Never unlink a live lock."""
from contextlib import contextmanager
import fcntl

@contextmanager
def exclusive(directory, stage):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ('.' + stage + '.lock')).open('a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield
