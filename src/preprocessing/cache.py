import threading
from collections import OrderedDict
from typing import Any, Optional

class VectorizerCache:
    """
    Thread-safe LRU cache for storing trained TF-IDF/Count vectorizers
    mapped by schema_hash.
    Implemented as a thread-safe Singleton.
    Acts in a strictly domain-agnostic manner.
    """
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(VectorizerCache, cls).__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self, max_size: int = 100):
        if self._initialized:
            # Dynamically adjust max size if re-initialized with a different limit
            if hasattr(self, 'max_size') and max_size != self.max_size:
                with self.lock:
                    self.max_size = max_size
            return
            
        self.max_size = max_size
        self.cache: OrderedDict = OrderedDict()
        self.lock = threading.Lock()
        self._initialized = True

    def get(self, schema_hash: str) -> Optional[Any]:
        """
        Retrieves a cached vectorizer for a given schema hash.
        Updates the access order to mark it as recently used (LRU policy).
        """
        with self.lock:
            if schema_hash not in self.cache:
                return None
            # Move key to the end to mark as recently used (LRU)
            self.cache.move_to_end(schema_hash)
            return self.cache[schema_hash]

    def set(self, schema_hash: str, vectorizer: Any) -> None:
        """
        Saves a vectorizer in the cache and enforces the LRU limit.
        """
        with self.lock:
            if schema_hash in self.cache:
                self.cache.move_to_end(schema_hash)
            self.cache[schema_hash] = vectorizer
            
            # Enforce max size limit (LRU eviction)
            if len(self.cache) > self.max_size:
                # Evict the oldest item (first item in OrderedDict)
                self.cache.popitem(last=False)

    def clear(self) -> None:
        """Clears all cached items in a thread-safe manner."""
        with self.lock:
            self.cache.clear()
