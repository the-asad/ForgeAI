"""Lexical retrieval: a small, inspectable BM25 implementation (no vector DB, no embeddings API).

Chosen because the corpora are small, exact identifiers (codes, part numbers, clause numbers)
matter, and every score is explainable. Light normalisation (lowercase, plural stripping,
stopwords) improves recall for paraphrased questions.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from .schemas import Chunk, Evidence

STOP = set(
    """a an the and or of to in on for is are was were be been being with by at from as that this these those it its
    what which who whom whose when where why how do does did can could should would may might must will shall
    i you he she we they me my our your their them us not no yes if then than so such any all each about into
    there here have has had please tell give get know need want""".split()
)


def tokenize(text: str) -> list[str]:
    toks = re.findall(r"[a-z0-9]+(?:[-_./][a-z0-9]+)*", text.lower())
    out = []
    for t in toks:
        if t in STOP or len(t) < 2 and not t.isdigit():
            continue
        if len(t) > 4 and t.endswith("ies"):
            t = t[:-3] + "y"
        elif len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
            t = t[:-1]
        out.append(t)
    return out


class BM25Index:
    def __init__(self, chunks: list[Chunk], k1: float = 1.4, b: float = 0.75):
        self.chunks = chunks
        self.k1, self.b = k1, b
        self.docs = [Counter(tokenize(c.text)) for c in chunks]
        self.lens = [sum(d.values()) for d in self.docs]
        self.avg = (sum(self.lens) / len(self.lens)) if self.lens else 1.0
        df: Counter = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = len(chunks)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.by_id = {c.chunk_id: c for c in chunks}

    def scores(self, query: str) -> list[float]:
        q = tokenize(query)
        out = []
        for d, ln in zip(self.docs, self.lens):
            s = 0.0
            for t in q:
                f = d.get(t)
                if not f:
                    continue
                s += self.idf.get(t, 0.0) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * ln / self.avg))
            out.append(s)
        return out

    def search(self, query: str, top_k: int, min_score: float = 0.0) -> list[Evidence]:
        sc = self.scores(query)
        order = sorted(range(len(sc)), key=lambda i: -sc[i])[:top_k]
        return [
            Evidence(chunk_id=self.chunks[i].chunk_id, doc_id=self.chunks[i].doc_id, score=round(sc[i], 3),
                     snippet=self.chunks[i].text)
            for i in order
            if sc[i] > min_score
        ]
