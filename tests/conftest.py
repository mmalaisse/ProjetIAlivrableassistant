import hashlib
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ijc_quality.parsers import parse_document  # noqa: E402
from scripts import generate_samples  # noqa: E402

SAMPLES = ROOT / "samples"


@pytest.fixture(scope="session", autouse=True)
def samples():
    if not (SAMPLES / "a_relire" / "exemple_note_restaurant_universitaire.docx").exists():
        generate_samples.main()
    return SAMPLES


def load(rel: str):
    path = SAMPLES / rel
    data = path.read_bytes()
    return parse_document(path.name, data), data


class HashEmbedder:
    """Deterministic bag-of-words embedder: no model download needed in tests."""

    dim = 64

    def embed(self, texts):
        out = []
        for t in texts:
            v = [0.0] * self.dim
            for w in t.lower().split():
                v[int(hashlib.md5(w.encode()).hexdigest(), 16) % self.dim] += 1
            n = math.sqrt(sum(x * x for x in v)) or 1
            out.append([x / n for x in v])
        return out
