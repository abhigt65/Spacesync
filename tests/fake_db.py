"""Small in-memory stand-in for firebase_admin.db used by tests and UI previews."""
import copy
from threading import RLock


class FakeDB:
    def __init__(self):
        self.data, self.lock = {}, RLock()

    def reference(self, path=""):
        return _Ref(self, [p for p in path.split("/") if p])


class _Ref:
    def __init__(self, store, parts):
        self.store, self.parts = store, parts

    def get(self):
        node = self.store.data
        for part in self.parts:
            node = node.get(part) if isinstance(node, dict) else None
        return copy.deepcopy(node)

    def set(self, value):
        with self.store.lock:
            node = self.store.data
            for part in self.parts[:-1]:
                node = node.setdefault(part, {})
            node[self.parts[-1]] = _strip(copy.deepcopy(value))

    def update(self, values):
        self.set({**(self.get() or {}), **values})

    def delete(self):
        with self.store.lock:
            node = self.store.data
            for part in self.parts[:-1]:
                node = node.get(part, {})
            node.pop(self.parts[-1], None)

    def transaction(self, fn):
        with self.store.lock:
            value = fn(self.get())
            self.set(value)
            return copy.deepcopy(value)

    def order_by_child(self, child):
        return _Query(self, child)


class _Query:
    def __init__(self, ref, child):
        self.ref, self.child, self.value = ref, child, None

    def equal_to(self, value):
        self.value = value
        return self

    def get(self):
        return {k: v for k, v in (self.ref.get() or {}).items() if v.get(self.child) == self.value}


def _strip(value):  # Firebase drops null children
    if isinstance(value, dict):
        return {k: _strip(v) for k, v in value.items() if v is not None}
    return value
