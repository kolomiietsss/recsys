from typing import List, Dict, Optional
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

class TfidfContentModel:
    def __init__(self, course_ids: List[int], matrix, vectorizer: TfidfVectorizer):
        self.course_ids = course_ids
        self.matrix = matrix
        self.vectorizer = vectorizer
        self._id2idx = {cid: i for i, cid in enumerate(course_ids)}

    @classmethod
    def build_from_courses(cls, courses):
        texts, ids = [], []
        for c in courses:
            texts.append(f"{c.title} {c.description}")
            ids.append(c.id)
        if not ids:
            return cls([], None, TfidfVectorizer())
        vec = TfidfVectorizer(max_features=5000)
        X = vec.fit_transform(texts)
        return cls(ids, X, vec)

    def vector_for_course_id(self, course_id: int):
        if self.matrix is None or course_id not in self._id2idx:
            return None
        i = self._id2idx[course_id]
        return self.matrix[i].toarray()[0]

    def content_similarity_to_set(self, liked_ids: List[int]) -> Dict[int, float]:
        if not liked_ids or self.matrix is None or self.matrix.shape[0] == 0:
            return {cid: 0.0 for cid in self.course_ids}
        liked_idx = [self._id2idx[cid] for cid in liked_ids if cid in self._id2idx]
        if not liked_idx:
            return {cid: 0.0 for cid in self.course_ids}
        sims = np.mean([cosine_similarity(self.matrix[i], self.matrix).flatten() for i in liked_idx], axis=0)
        return {cid: float(sims[self._id2idx[cid]]) for cid in self.course_ids}

    def content_similarity_to_vec(self, vec):
        if vec is None or self.matrix is None or self.matrix.shape[0] == 0:
            return {cid: 0.0 for cid in self.course_ids}
        sims = cosine_similarity(vec.reshape(1,-1), self.matrix).flatten()
        return {cid: float(sims[self._id2idx[cid]]) for cid in self.course_ids}

    def similar_course_ids(self, course_id: int, top_k: int = 10):
        if self.matrix is None or course_id not in self._id2idx:
            return []
        i = self._id2idx[course_id]
        sims = cosine_similarity(self.matrix[i], self.matrix).flatten()
        order = sims.argsort()[::-1][:top_k]
        return [self.course_ids[j] for j in order]

    def zero_scores(self):
        return {cid: 0.0 for cid in self.course_ids}
