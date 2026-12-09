#include "vector_core.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <mutex>
#include <queue>
#include <shared_mutex>
#include <unordered_map>
#include <vector>

#if defined(__AVX2__)
#include <immintrin.h>
#endif

struct VectorIndexHandle {
    size_t dimension;
    mutable std::shared_mutex rw_lock;
    std::unordered_map<int64_t, std::vector<float>> vectors;
};

namespace {

float dot_product_fast(const float* a, const float* b, size_t dim) {
    float sum = 0.0f;
    size_t i = 0;

#if defined(__AVX2__)
    __m256 acc = _mm256_setzero_ps();
    for (; i + 8 <= dim; i += 8) {
        __m256 va = _mm256_loadu_ps(a + i);
        __m256 vb = _mm256_loadu_ps(b + i);
        acc = _mm256_fmadd_ps(va, vb, acc);
    }
    alignas(32) float buf[8];
    _mm256_store_ps(buf, acc);
    for (int k = 0; k < 8; ++k) {
        sum += buf[k];
    }
#endif

    for (; i < dim; ++i) {
        sum += a[i] * b[i];
    }
    return sum;
}

void l2_normalize(std::vector<float>& v) {
    float norm_sq = dot_product_fast(v.data(), v.data(), v.size());
    if (norm_sq > 1e-12f) {
        float inv_norm = 1.0f / std::sqrt(norm_sq);
        for (float& x : v) {
            x *= inv_norm;
        }
    }
}

} // namespace

extern "C" {

VectorIndexHandle* vc_create_index(size_t dimension) {
    if (dimension == 0 || dimension > 16384) {
        return nullptr;
    }
    auto* handle = new VectorIndexHandle();
    handle->dimension = dimension;
    return handle;
}

void vc_destroy_index(VectorIndexHandle* handle) {
    delete handle;
}

int vc_upsert_vector(VectorIndexHandle* handle, int64_t doc_id, const float* vec, size_t dim) {
    if (!handle || !vec || dim != handle->dimension) {
        return -1;
    }
    std::vector<float> copy(vec, vec + dim);
    l2_normalize(copy);

    std::unique_lock lock(handle->rw_lock);
    handle->vectors[doc_id] = std::move(copy);
    return 0;
}

int vc_remove_vector(VectorIndexHandle* handle, int64_t doc_id) {
    if (!handle) {
        return -1;
    }
    std::unique_lock lock(handle->rw_lock);
    return handle->vectors.erase(doc_id) > 0 ? 0 : 1;
}

float vc_cosine_similarity(const float* a, const float* b, size_t dim) {
    if (!a || !b || dim == 0) {
        return 0.0f;
    }
    float dot = dot_product_fast(a, b, dim);
    float na = std::sqrt(dot_product_fast(a, a, dim));
    float nb = std::sqrt(dot_product_fast(b, b, dim));
    if (na < 1e-12f || nb < 1e-12f) {
        return 0.0f;
    }
    return dot / (na * nb);
}

size_t vc_search_top_k(
    const VectorIndexHandle* handle,
    const float* query_vec,
    size_t dim,
    size_t top_k,
    SearchHit* out_hits
) {
    if (!handle || !query_vec || !out_hits || dim != handle->dimension || top_k == 0) {
        return 0;
    }

    std::vector<float> q(query_vec, query_vec + dim);
    l2_normalize(q);

    auto cmp = [](const SearchHit& lhs, const SearchHit& rhs) {
        return lhs.score > rhs.score; // Min-heap by score
    };
    std::priority_queue<SearchHit, std::vector<SearchHit>, decltype(cmp)> min_heap(cmp);

    {
        std::shared_lock lock(handle->rw_lock);
        for (const auto& [doc_id, vec] : handle->vectors) {
            float score = dot_product_fast(q.data(), vec.data(), dim);
            if (min_heap.size() < top_k) {
                min_heap.push(SearchHit{doc_id, score});
            } else if (score > min_heap.top().score) {
                min_heap.pop();
                min_heap.push(SearchHit{doc_id, score});
            }
        }
    }

    size_t count = min_heap.size();
    for (size_t i = count; i > 0; --i) {
        out_hits[i - 1] = min_heap.top();
        min_heap.pop();
    }
    return count;
}

size_t vc_index_size(const VectorIndexHandle* handle) {
    if (!handle) {
        return 0;
    }
    std::shared_lock lock(handle->rw_lock);
    return handle->vectors.size();
}

} // extern "C"
