#include "vector_core.h"
#include <iostream>
#include <vector>

int main() {
    constexpr size_t dim = 4;
    VectorIndexHandle* idx = vc_create_index(dim);
    float v1[dim] = {1.0f, 0.0f, 0.0f, 0.0f};
    float v2[dim] = {0.8f, 0.6f, 0.0f, 0.0f};
    float q[dim]  = {0.9f, 0.4f, 0.0f, 0.0f};

    vc_upsert_vector(idx, 101, v1, dim);
    vc_upsert_vector(idx, 102, v2, dim);

    SearchHit hits[2];
    size_t found = vc_search_top_k(idx, q, dim, 2, hits);
    std::cout << "VectorCore self-test found " << found << " hits:\n";
    for (size_t i = 0; i < found; ++i) {
        std::cout << "  doc_id=" << hits[i].doc_id << " score=" << hits[i].score << "\n";
    }
    vc_destroy_index(idx);
    return 0;
}
