def hybrid_rank(content_scores, user_scores, popularity, alpha=0.55, beta=0.30, gamma=0.15):
    ids = set(content_scores.keys()) | set(user_scores.keys()) | set(popularity.keys())
    out = {}
    for cid in ids:
        out[cid] = alpha*content_scores.get(cid,0.0) + beta*user_scores.get(cid,0.0) + gamma*popularity.get(cid,0.0)
    return out
