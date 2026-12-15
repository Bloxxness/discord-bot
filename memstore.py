"""memory.json: the AI's per-user memory plus a rolling log of everything the bot does."""
import json
import time

import storage

LOG_LIMIT = 800  # newest entries kept; older ones stay in the repo's git history


class Store:
    def __init__(self):
        self.users = {}   # user id -> recent exchanges, fed back to the AI
        self.log = []     # chronological: chat (both sides), moderation, blacklist, roles
        self.dirty = False

    def load(self):
        data = storage.load("memory.json")
        if "users" in data or "log" in data:
            self.users, self.log = data.get("users", {}), data.get("log", [])
        else:  # old flat format: {user id: [...]}
            self.users = data
        return self

    def add_log(self, kind, **fields):
        self.log.append({"time": int(time.time()), "type": kind, **fields})
        del self.log[:-LOG_LIMIT]
        self.dirty = True

    def dump(self):
        return json.dumps({"users": self.users, "log": self.log}, indent=2, ensure_ascii=False)


store = Store()
