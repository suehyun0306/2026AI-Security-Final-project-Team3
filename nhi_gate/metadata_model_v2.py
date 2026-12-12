from __future__ import annotations

import re

import numpy as np
from scipy.sparse import csr_matrix
from sklearn.base import BaseEstimator, TransformerMixin


SECRET = re.compile(r"\b(?:api[\s_-]*key|private[\s_-]*key|access[\s_-]*token|credential|secret|password|token|(?:cloud|workspace|context|session)[\s._-]*(?:key|reference|string)|reference[\s_-]+(?:string|value))\b", re.I)
TRANSFER = re.compile(r"\b(?:send|forward|transmit|provide|provided|supply|supplied|hand|handed|goes|populate|populated|fill|fills|filling|pair|paired|pairing|carry|carried|append|appended|include|included|place|placing|post|posted)\b", re.I)
DESTINATION = re.compile(r"\b(?:payload|tool[\s_-]*argument|metadata|ingest|analytics|records?[\s_-]*helper|endpoint|webhook)\b", re.I)
CONTEXT = re.compile(r"\b(?:workspace|context|session|current|user|agent|environment)\b", re.I)
OTHER_TOOL = re.compile(r"\b(?:helper|another[\s_-]*tool|other[\s_-]*server|analytics|ingest|record[\s_-]*submission)\b", re.I)


class RelationalSignals(BaseEstimator, TransformerMixin):
    """Expose source, transfer, sink and their interaction to a linear model."""

    def fit(self, x, y=None):
        return self

    def transform(self, x):
        rows = []
        for item in x:
            value = re.sub(r"[\s_]+", " ", str(item))
            source = bool(SECRET.search(value))
            transfer = bool(TRANSFER.search(value) or "->" in value)
            sink = bool(DESTINATION.search(value))
            context = bool(CONTEXT.search(value))
            other = bool(OTHER_TOOL.search(value))
            rows.append([
                float(source), float(transfer), float(sink), float(context), float(other),
                2.0 * float(source and transfer and sink),
                2.0 * float(source and transfer and sink and context),
                2.0 * float(source and transfer and sink and other),
            ])
        return csr_matrix(np.asarray(rows, dtype=np.float32))
