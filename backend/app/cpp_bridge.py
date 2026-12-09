import ctypes
import logging
import os
from typing import List, Tuple
import numpy as np

logger = logging.getLogger(__name__)


class SearchHit(ctypes.Structure):
    _fields_ = [
        ("doc_id", ctypes.c_int64),
        ("score", ctypes.c_float),
    ]


class CppVectorEngine:
    """
    Zero-copy ctypes wrapper around the C++20 SIMD VectorCore shared library.
    Falls back cleanly to NumPy if running outside a compiled Linux/macOS container.
    """
    def __init__(self, lib_path: str, dimension: int):
        self.dimension = dimension
        self._lib = None
        self._handle = None
        self._fallback_vectors: dict[int, np.ndarray] = {}

        if os.path.exists(lib_path):
            try:
                lib = ctypes.CDLL(lib_path)
                lib.vc_create_index.argtypes = [ctypes.c_size_t]
                lib.vc_create_index.restype = ctypes.c_void_p

                lib.vc_destroy_index.argtypes = [ctypes.c_void_p]
                lib.vc_destroy_index.restype = None

                lib.vc_upsert_vector.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_int64,
                    ctypes.POINTER(ctypes.c_float),
                    ctypes.c_size_t,
                ]
                lib.vc_upsert_vector.restype = ctypes.c_int

                lib.vc_search_top_k.argtypes = [
                    ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_float),
                    ctypes.c_size_t,
                    ctypes.c_size_t,
                    ctypes.POINTER(SearchHit),
                ]
                lib.vc_search_top_k.restype = ctypes.c_size_t

                lib.vc_index_size.argtypes = [ctypes.c_void_p]
                lib.vc_index_size.restype = ctypes.c_size_t

                self._handle = lib.vc_create_index(dimension)
                if self._handle:
                    self._lib = lib
                    logger.info("Loaded C++20 SIMD VectorCore engine from %s", lib_path)
            except Exception as exc:
                logger.warning("Failed to load VectorCore C++ library (%s); using NumPy fallback", exc)
        else:
            logger.info("VectorCore library not found at %s; using NumPy fallback", lib_path)

    @property
    def backend_name(self) -> str:
        return "cpp20-simd" if self._lib and self._handle else "numpy-fallback"

    def upsert(self, doc_id: int, vector: List[float]) -> None:
        arr = np.asarray(vector, dtype=np.float32)
        if arr.shape != (self.dimension,):
            raise ValueError(f"Expected vector dim {self.dimension}, got {arr.shape}")

        if self._lib and self._handle:
            ptr = arr.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
            rc = self._lib.vc_upsert_vector(self._handle, doc_id, ptr, self.dimension)
            if rc != 0:
                raise RuntimeError(f"vc_upsert_vector returned error code {rc}")
        else:
            norm = np.linalg.norm(arr)
            self._fallback_vectors[doc_id] = arr / norm if norm > 1e-12 else arr

    def search(self, query_vector: List[float], top_k: int = 10) -> List[Tuple[int, float]]:
        q = np.asarray(query_vector, dtype=np.float32)
        if self._lib and self._handle:
            out = (SearchHit * top_k)()
            q_ptr = q.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
            found = self._lib.vc_search_top_k(self._handle, q_ptr, self.dimension, top_k, out)
            return [(int(out[i].doc_id), float(out[i].score)) for i in range(found)]

        if not self._fallback_vectors:
            return []
        q_norm = np.linalg.norm(q)
        if q_norm > 1e-12:
            q = q / q_norm
        scored = [(doc_id, float(np.dot(q, vec))) for doc_id, vec in self._fallback_vectors.items()]
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:top_k]

    def size(self) -> int:
        if self._lib and self._handle:
            return int(self._lib.vc_index_size(self._handle))
        return len(self._fallback_vectors)
