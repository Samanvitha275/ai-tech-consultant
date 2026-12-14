import os
import numpy as np

_m = None


def _model():
    global _m
    if _m is None:
        _m = False
        if os.getenv("EMBEDDINGS", "1") == "1":
            try:
                from fastembed import TextEmbedding
                _m = TextEmbedding("BAAI/bge-small-en-v1.5")
            except Exception:
                _m = False
    return _m


def embed(texts: list[str]):
    m = _model()
    if not m:
        return None
    return [np.asarray(v, dtype=np.float32) for v in m.embed(texts)]
