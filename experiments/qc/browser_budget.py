"""Bound local Chromium processes separately from remote model concurrency."""
import os
from functools import wraps
from threading import BoundedSemaphore

slots=BoundedSemaphore(max(1,int(os.getenv('QC_BROWSER_SLOTS','6'))))

def limited(fn):
    @wraps(fn)
    def call(*args,**kwargs):
        with slots:
            return fn(*args,**kwargs)
    return call
