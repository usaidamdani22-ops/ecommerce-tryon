"""Python content-based product recommender for MyStore.

Uses scikit-learn TF-IDF vectorization and cosine similarity over product
name, category, tags and description. This is an algorithmic ML/NLP
recommendation approach; it does not train a neural network or use user history.
"""
from __future__ import annotations

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def recommend(products, product_id, limit=4):
    products = list(products or [])
    target_index = next((i for i, p in enumerate(products)
                         if str(p.get("id")) == str(product_id)), None)
    if target_index is None:
        return []

    documents = [
        " ".join(str(p.get(field) or "") for field in ("name", "cat", "tags", "desc"))
        for p in products
    ]
    if len(documents) < 2 or not any(doc.strip() for doc in documents):
        return []

    matrix = TfidfVectorizer(
        lowercase=True,
        stop_words="english",
        ngram_range=(1, 2),
        sublinear_tf=True
    ).fit_transform(documents)

    similarities = cosine_similarity(matrix[target_index], matrix).ravel()
    target = products[target_index]
    ranked = []
    for i, product in enumerate(products):
        if i == target_index:
            continue
        shared_category = product.get("cat") == target.get("cat")
        score = float(similarities[i])
        if shared_category:
            reason = f"Similar {str(product.get('cat') or 'category').lower()} item"
        else:
            reason = "Related product based on its name, tags and description"
        ranked.append({
            "product": product,
            "score": round(score, 6),
            "reason": reason
        })

    ranked.sort(key=lambda item: (-item["score"], str(item["product"].get("id"))))
    try:
        limit = max(1, min(int(limit), 12))
    except (TypeError, ValueError):
        limit = 4
    return ranked[:limit]
