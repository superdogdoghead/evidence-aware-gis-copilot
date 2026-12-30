"""Bounded, independent local polygon workspaces; never evict a live owner."""
from secrets import token_urlsafe
from tempfile import TemporaryDirectory


class GenericSessions:
    def __init__(self, path, limit=16):
        self.path = path
        self.limit = limit
        self.sessions = {}

    def start(self):
        try:
            from generic_workspace import LocalResearch
        except ModuleNotFoundError as e:
            raise ValueError("Install requirements-generic.txt to use Generic Spatial Research.") from e
        if len(self.sessions) >= self.limit:
            raise ValueError('Too many polygon workspaces. Save and close unused tabs, then try again.')
        owner = token_urlsafe(24)
        folder = TemporaryDirectory(prefix='polygon-', dir=self.path)
        try:
            local = LocalResearch(folder.name)
        except Exception:
            folder.cleanup()
            raise
        self.sessions[owner] = (local, folder)
        return owner

    def get(self, owner):
        if not owner or owner not in self.sessions:
            raise ValueError('Polygon workspace unavailable. Reopen a saved project or reimport exact sources; restore an available tab draft.')
        return self.sessions[owner][0]

    def close(self, owner):
        entry = self.sessions.pop(owner, None)
        if entry:
            entry[1].cleanup()
        return bool(entry)

    def clear(self):
        for owner in list(self.sessions):
            self.close(owner)
