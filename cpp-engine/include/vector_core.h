#ifndef VECTOR_CORE_H
#define VECTOR_CORE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

// Opaque handle to an in-memory high-speed vector index
typedef struct VectorIndexHandle VectorIndexHandle;

typedef struct {
    int64_t doc_id;
    float score;
} SearchHit;

// Lifecycle
VectorIndexHandle* vc_create_index(size_t dimension);
void vc_destroy_index(VectorIndexHandle* handle);

// Insert or update normalized embedding vector for doc_id
int vc_upsert_vector(VectorIndexHandle* handle, int64_t doc_id, const float* vec, size_t dim);

// Remove a document vector
int vc_remove_vector(VectorIndexHandle* handle, int64_t doc_id);

// Cosine similarity (SIMD-accelerated when AVX2 is available)
float vc_cosine_similarity(const float* a, const float* b, size_t dim);

// Top-K exact/pruned similarity search
size_t vc_search_top_k(
    const VectorIndexHandle* handle,
    const float* query_vec,
    size_t dim,
    size_t top_k,
    SearchHit* out_hits
);

// Return current indexed vector count
size_t vc_index_size(const VectorIndexHandle* handle);

#ifdef __cplusplus
}
#endif

#endif // VECTOR_CORE_H
