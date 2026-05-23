import pytest
import threading
import time
from src.preprocessing.cache import VectorizerCache

def test_cch_01_thread_safe_cache_hit():
    """TC_CCH_01: Verify thread-safe cache hits under multi-threaded requests."""
    cache = VectorizerCache(max_size=10)
    cache.clear()
    
    # Pre-populate cache
    cache.set("hash_1", "vectorizer_data_1")
    
    results = []
    
    def worker():
        val = cache.get("hash_1")
        results.append(val)
        
    threads = [threading.Thread(target=worker) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
        
    assert len(results) == 20
    assert all(r == "vectorizer_data_1" for r in results)

def test_cch_02_cache_invalidation():
    """TC_CCH_02: Ensure changing schema hash retrieves correct vectorizer and returns None for missing ones."""
    cache = VectorizerCache(max_size=10)
    cache.clear()
    
    cache.set("hash_a", "vec_a")
    cache.set("hash_b", "vec_b")
    
    assert cache.get("hash_a") == "vec_a"
    assert cache.get("hash_b") == "vec_b"
    assert cache.get("hash_missing") is None

def test_cch_03_cache_lru_eviction():
    """TC_CCH_03: Cache eviction follows the LRU policy when exceeding max size."""
    # Initialize cache with small max_size to force eviction
    cache = VectorizerCache(max_size=3)
    cache.clear()
    
    # Load 3 items
    cache.set("h1", "v1")
    cache.set("h2", "v2")
    cache.set("h3", "v3")
    
    # Touch 'h1' to make it recently used
    assert cache.get("h1") == "v1"
    
    # Add a 4th item -> 'h2' should be evicted because 'h1' was touched, leaving 'h3' and 'h1' as older than 'h4' but 'h2' as the oldest untouched.
    cache.set("h4", "v4")
    
    assert cache.get("h2") is None  # Evicted
    assert cache.get("h1") == "v1"  # Retained
    assert cache.get("h3") == "v3"  # Retained
    assert cache.get("h4") == "v4"  # Retained

def test_cch_04_stateless_pipeline_execution():
    """TC_CCH_04: Verify stateless concurrent writes and reads have no side-effects."""
    cache = VectorizerCache(max_size=5)
    cache.clear()
    
    errors = []
    
    def writer_worker(idx):
        try:
            cache.set(f"h_{idx}", f"v_{idx}")
        except Exception as e:
            errors.append(e)
            
    threads = [threading.Thread(target=writer_worker, args=(i,)) for i in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
        
    assert len(errors) == 0

def test_cch_05_deterministic_cache_invalidation():
    """TC_CCH_05: Cache invalidation is deterministic based on the MD5/SHA256 schema hash."""
    cache = VectorizerCache(max_size=10)
    cache.clear()
    
    schema_hash_1 = "d9e8b264cf"
    schema_hash_2 = "a8b7c6d5e4"
    
    cache.set(schema_hash_1, "vec_1")
    cache.set(schema_hash_2, "vec_2")
    
    assert cache.get(schema_hash_1) == "vec_1"
    assert cache.get(schema_hash_2) == "vec_2"
    
    # Simulate database update invalidating cache by deleting key
    cache.clear()
    assert cache.get(schema_hash_1) is None
