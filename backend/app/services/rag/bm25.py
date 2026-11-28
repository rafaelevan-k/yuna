"""BM25 sederhana tanpa dependency, dioptimalkan untuk teks kode."""
import math
import re
from collections import Counter

_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\d+")
_CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")

STOPWORDS = {
    # umum di kode
    "self", "this", "return", "def", "function", "const", "let", "var", "import", "from",
    "the", "and", "for", "if", "else", "in", "is", "of", "to", "a", "an", "true", "false",
    "null", "none", "new", "public", "private", "class",
    # bahasa Indonesia sehari-hari
    "yang", "di", "ke", "dan", "ini", "itu", "apa", "ada", "untuk", "dengan", "pada",
    "apakah", "bagaimana", "mana", "saja", "aku", "kamu",
}


def tokenize(text: str) -> list[str]:
    """`getUserById` → ['getuserbyid', 'get', 'user', 'by', 'id']."""
    tokens: list[str] = []
    for raw in _TOKEN.findall(text):
        low = raw.lower()
        parts = [p.lower() for piece in raw.split("_") for p in _CAMEL.findall(piece)]
        for t in {low, *parts}:
            if len(t) > 1 and t not in STOPWORDS:
                tokens.append(t)
    return tokens


class BM25:
    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.doc_tf: list[dict[str, int]] = []
        self.doc_len: list[int] = []
        self.df: dict[str, int] = {}
        self.avgdl = 0.0

    def build(self, docs: list[list[str]]) -> "BM25":
        self.doc_tf = [dict(Counter(d)) for d in docs]
        self.doc_len = [len(d) for d in docs]
        df: Counter = Counter()
        for tf in self.doc_tf:
            df.update(tf.keys())
        self.df = dict(df)
        self.avgdl = (sum(self.doc_len) / len(docs)) if docs else 0.0
        return self

    def _idf(self, term: str) -> float:
        n, df = len(self.doc_tf), self.df.get(term, 0)
        return math.log(1 + (n - df + 0.5) / (df + 0.5))

    def search(self, query_tokens: list[str], k: int = 5) -> list[tuple[int, float]]:
        if not self.doc_tf:
            return []
        scores: dict[int, float] = {}
        for term in set(query_tokens):
            if term not in self.df:
                continue
            idf = self._idf(term)
            for i, tf in enumerate(self.doc_tf):
                f = tf.get(term)
                if not f:
                    continue
                denom = f + self.k1 * (1 - self.b + self.b * self.doc_len[i] / (self.avgdl or 1))
                scores[i] = scores.get(i, 0.0) + idf * f * (self.k1 + 1) / denom
        return sorted(scores.items(), key=lambda x: x[1], reverse=True)[:k]

    def to_dict(self) -> dict:
        return {"k1": self.k1, "b": self.b, "doc_tf": self.doc_tf, "doc_len": self.doc_len, "df": self.df, "avgdl": self.avgdl}

    @classmethod
    def from_dict(cls, d: dict) -> "BM25":
        obj = cls(d["k1"], d["b"])
        obj.doc_tf, obj.doc_len, obj.df, obj.avgdl = d["doc_tf"], d["doc_len"], d["df"], d["avgdl"]
        return obj
