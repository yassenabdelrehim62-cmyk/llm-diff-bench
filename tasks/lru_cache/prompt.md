Implement the class `LRUCache` in `lru.py`: a least-recently-used cache where every operation
runs in O(1) average time. Do not use `functools.lru_cache`.

* `LRUCache(capacity)`
  * `capacity` must be an `int` (a `bool` does **not** count) or raise `TypeError`.
  * A negative capacity raises `ValueError`. A capacity of `0` is allowed: the cache then never
    stores anything.
* `get(key, default=None)` returns the stored value, or `default` if the key is missing.
  A successful `get` makes the key the most recently used.
* `put(key, value)` stores the value and makes the key the most recently used. Updating an
  existing key never evicts anything. If inserting a new key pushes the cache over capacity, the
  least recently used entry is evicted.
  `put` returns the evicted `(key, value)` tuple, or `None` if nothing was evicted.
  With capacity `0`, `put` stores nothing and returns `None`.
* `key in cache` tells whether the key is stored **without** changing its recency.
* `len(cache)` is the number of stored entries.
* `keys()` returns a `list` of keys from least to most recently used.
* `capacity` is available as a read-only attribute (assigning to it raises `AttributeError`).

Stored values may be `None`, so `get` must still treat such a key as present.
