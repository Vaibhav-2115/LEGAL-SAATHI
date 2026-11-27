"""
Legal Saathi - Hybrid Retrieval Service (retrieval_service.py)
Implements Dual Hybrid Search: BM25 Lexical + Vector/Semantic Search with
Reciprocal Rank Fusion (RRF) over Indian Legal Acts and Judgments.
Per Section 7 of the Technical Blueprint.
"""

import json
import math
import os
import re
from typing import Any, Dict, List, Optional, Tuple
import zlib

import numpy as np
from rank_bm25 import BM25Okapi

from backend.core.config import settings
from backend.core.logging import logger
from backend.schemas.retrieval import ChunkItem, SearchResponse, SourceDetail


# Bilingual legal synonym expansion dictionary for cross-lingual English-Hindi statutory retrieval
BILINGUAL_LEGAL_MAP: Dict[str, str] = {
    "उपभोक्ता": "consumer protection deficiency refund warranty replacement unfair trade",
    "ग्राहक": "consumer customer deficiency service refund",
    "किराया": "rent tenancy landlord eviction lease security deposit",
    "किरायेदार": "tenant tenancy rent lease premises eviction",
    "मकान": "property landlord house rent tenant flat premises",
    "मकानमालिक": "landlord eviction rent deposit tenancy",
    "धोखाधड़ी": "cheating fraud theft criminal section 415 420 bns",
    "चोरी": "stolen theft property possession section 378 411 ipc bns",
    "चेक": "cheque dishonour section 138 negotiable instruments payment bank",
    "बाउंस": "dishonour cheque bounce section 138 notice",
    "बिल्डर": "builder possession rera delay flat apartment allottee compensation",
    "फ्लैट": "flat apartment builder rera possession delay",
    "हिंसा": "domestic violence physical assault protection order woman",
    "दहेज": "dowry harassment domestic violence cruelty section 498a",
    "वेतन": "salary wages unpaid payment gratuity termination employment labor",
    "नौकरी": "employment termination wages unpaid notice dismissal",
    "आरटीआई": "rti right to information pio authority public cpio appeal",
    "सूचना": "information rti public authority right disclosure",
    "साइबर": "cyber fraud otp upi unauthorized bank transaction 1930 hacking",
    "पुलिस": "police fir complaint station investigation report",
    # English citizen acronyms & shorthand expansions
    "rti": "right information act pio public cpio authority appeal disclosure 6 7 19",
    "rera": "real estate regulation development builder possession allottee promoter 18 19",
    "deposit": "security deposit rent tenant tenancy landlord refund premises",
    "evict": "eviction notice tenant landlord premises possession 106",
    "eviction": "eviction notice tenant landlord premises possession 106",
    "upi": "cyber fraud unauthorized online bank transfer 1930 transaction scam",
    "scam": "fraud cheating cyber unauthorized transfer 318 420",
    "stolen": "theft stolen property dishonestly section 378 379 ipc bns",
    "cheque": "cheque dishonour section 138 negotiable instruments bank",
    "salary": "salary wages unpaid payment gratuity termination employment labor wages act",
}


def tokenize_text(text: str) -> List[str]:
    """Lowercase tokenizer supporting alphanumeric, Devanagari Unicode, and punctuation removal."""
    cleaned = re.sub(r"[^\w\s\u0900-\u097F]", " ", text.lower())
    return [w for w in cleaned.split() if len(w) > 1]


def expand_query_terms(tokens: List[str]) -> List[str]:
    """Expands query tokens using the bilingual Hindi-to-English legal map for enhanced statutory recall."""
    expanded = list(tokens)
    for token in tokens:
        if token in BILINGUAL_LEGAL_MAP:
            for syn in BILINGUAL_LEGAL_MAP[token].split():
                if syn not in expanded:
                    expanded.append(syn)
    return expanded


class HybridRetrievalService:
    def __init__(self, corpus_path: Optional[str] = None):
        self.corpus_path = corpus_path or os.path.join(
            os.path.dirname(__file__), "..", "data", "corpus", "indian_legal_acts.json"
        )
        self.documents: List[Dict[str, Any]] = []
        self.bm25_index: Optional[BM25Okapi] = None
        self.doc_tokens: List[List[str]] = []
        self.vector_dim: int = 512
        self.doc_vectors: Optional[np.ndarray] = None
        self.idf_weights: Dict[str, float] = {}
        self._load_and_index_corpus()

    def _vectorize_tokens(self, tokens: List[str]) -> np.ndarray:
        """Projects token + bigram TF-IDF weights into an L2-normalized 512-dim float32 vector."""
        vec = np.zeros(self.vector_dim, dtype=np.float32)
        if not tokens:
            return vec
        counts: Dict[str, int] = {}
        for t in tokens:
            counts[t] = counts.get(t, 0) + 1
        for i in range(len(tokens) - 1):
            bg = f"{tokens[i]}_{tokens[i + 1]}"
            counts[bg] = counts.get(bg, 0) + 1
        for term, tf in counts.items():
            idf = self.idf_weights.get(term, 1.5)
            weight = (1.0 + math.log(tf)) * idf
            h = zlib.crc32(term.encode("utf-8"))
            idx = h % self.vector_dim
            sign = 1.0 if ((h >> 16) & 1) == 0 else -1.0
            vec[idx] += sign * weight
        norm = float(np.linalg.norm(vec))
        if norm > 0.0:
            vec /= norm
        return vec

    def _load_and_index_corpus(self):
        """Loads corpus documents and builds BM25 lexical + dense cosine vector indexes."""
        try:
            if os.path.exists(self.corpus_path):
                with open(self.corpus_path, "r", encoding="utf-8") as f:
                    self.documents = json.load(f)
                logger.info(f"Loaded {len(self.documents)} legal chunks from corpus.")
            else:
                logger.warning(f"Corpus path {self.corpus_path} not found. Initializing empty index.")
                self.documents = []
        except Exception as e:
            logger.error(f"Error loading corpus from {self.corpus_path}: {e}")
            self.documents = []

        if self.documents:
            self.doc_tokens = [
                tokenize_text(f"{doc.get('title', '')} {doc.get('section_ref', '')} {doc.get('text', '')}")
                for doc in self.documents
            ]
            self.bm25_index = BM25Okapi(self.doc_tokens)

            # Build IDF lookup and vectorized 512-dim L2-normalized semantic matrix
            n_docs = len(self.doc_tokens)
            df: Dict[str, int] = {}
            for toks in self.doc_tokens:
                seen = set(toks)
                for i in range(len(toks) - 1):
                    seen.add(f"{toks[i]}_{toks[i + 1]}")
                for term in seen:
                    df[term] = df.get(term, 0) + 1
            self.idf_weights = {
                term: math.log((n_docs + 1.0) / (cnt + 1.0)) + 1.0
                for term, cnt in df.items()
            }
            self.doc_vectors = np.vstack([self._vectorize_tokens(t) for t in self.doc_tokens])

    def search(
        self,
        query: str,
        corpus: str = "acts",
        top_k: int = 5,
        issue_type_filter: Optional[str] = None
    ) -> List[ChunkItem]:
        """
        Performs dual hybrid search (BM25 + Dense Vector Cosine) combined with Reciprocal Rank Fusion (RRF).
        RRF Score = 1 / (60 + rank_bm25) + 1 / (60 + rank_vector)
        """
        if not self.documents or not self.bm25_index:
            return []

        q_tokens = tokenize_text(query)
        if not q_tokens:
            return []

        expanded_tokens = expand_query_terms(q_tokens)

        # 1. BM25 Lexical Ranking
        bm25_scores = np.asarray(self.bm25_index.get_scores(expanded_tokens), dtype=np.float32)
        bm25_ranked_indices = np.argsort(-bm25_scores).tolist()

        # 2. Vectorized Semantic Cosine Ranking
        if self.doc_vectors is not None:
            q_vec = self._vectorize_tokens(expanded_tokens)
            semantic_scores = self.doc_vectors @ q_vec
            semantic_ranked_indices = np.argsort(-semantic_scores).tolist()
        else:
            semantic_scores = np.zeros(len(self.documents), dtype=np.float32)
            semantic_ranked_indices = list(range(len(self.documents)))

        # 3. Reciprocal Rank Fusion (RRF)
        rrf_k = settings.HYBRID_RRF_K  # 60
        rrf_scores: Dict[int, float] = {}

        for rank, idx in enumerate(bm25_ranked_indices):
            # Only consider docs with non-zero relevance
            if bm25_scores[idx] > 0.01:
                rrf_scores[idx] = rrf_scores.get(idx, 0.0) + (1.0 / (rrf_k + rank + 1))

        for rank, idx in enumerate(semantic_ranked_indices):
            if semantic_scores[idx] > 0.01:
                rrf_scores[idx] = rrf_scores.get(idx, 0.0) + (1.0 / (rrf_k + rank + 1))

        # 4. Filter by Corpus & Issue Type if requested
        fused_candidates = []
        for idx, score in rrf_scores.items():
            doc = self.documents[idx]
            
            # Corpus filter
            if corpus == "acts" and doc.get("type") not in ("Act", "Transition Mapping", "Scheme / Regulation", "Repealed Statute"):
                continue
            elif corpus == "judgments" and doc.get("type") != "Judgment":
                continue
            elif corpus == "incidents" and doc.get("type") != "IncidentCluster":
                continue
            
            # Issue type filter (soft boost or filter)
            if issue_type_filter and issue_type_filter != "general":
                if doc.get("issue_type") == issue_type_filter:
                    score *= 1.25  # Domain boost

            fused_candidates.append((idx, score))

        # Sort by final RRF score
        fused_candidates.sort(key=lambda x: x[1], reverse=True)

        # 5. Format results into ChunkItem models
        results: List[ChunkItem] = []
        for idx, score in fused_candidates[:top_k]:
            doc = self.documents[idx]
            normalized_score = min(0.99, round(score * 30.0, 3))  # Scale RRF into readable [0, 1] range
            results.append(
                ChunkItem(
                    chunk_id=doc.get("chunk_id", f"chunk_{idx}"),
                    text=doc.get("text", ""),
                    source_id=doc.get("source_id", f"src_{idx}"),
                    title=doc.get("title", "Statutory Provision"),
                    section_ref=doc.get("section_ref", "Act"),
                    jurisdiction=doc.get("jurisdiction", "India (Central)"),
                    date=doc.get("date"),
                    type=doc.get("type", "Act"),
                    score=normalized_score,
                    metadata={
                        "issue_type": doc.get("issue_type", "general"),
                        "official_link": doc.get("official_link")
                    }
                )
            )

        return results

    def list_sources(
        self,
        query: Optional[str] = None,
        category: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> Dict[str, Any]:
        """
        Lists and filters verified legal sources from the 9,549 canonical documents.
        """
        type_to_category = {
            "Act": "ACTS",
            "Judgment": "JUDGMENTS",
            "Scheme / Regulation": "RULES",
            "Transition Mapping": "SECTIONS",
            "Repealed Statute": "OTHER_VERIFIED_SOURCES",
            "IncidentCluster": "OTHER_VERIFIED_SOURCES"
        }

        matched = []
        q_lower = query.lower().strip() if query else ""

        seen_sources = set()
        for doc in self.documents:
            sid = doc.get("source_id") or doc.get("chunk_id")
            if sid in seen_sources:
                continue

            doc_type = doc.get("type", "Act")
            cat = type_to_category.get(doc_type, "ACTS")

            if category and category != "ALL" and cat != category:
                continue

            title = doc.get("title", "")
            section_ref = doc.get("section_ref", "")
            text = doc.get("text", "")

            if q_lower:
                if q_lower not in title.lower() and q_lower not in section_ref.lower() and q_lower not in text.lower():
                    continue

            seen_sources.add(sid)
            matched.append({
                "id": sid,
                "title": title,
                "section": section_ref,
                "category": cat,
                "relevance": f"Statutory authority under {title} ({section_ref})",
                "excerpt": text[:260] + ("..." if len(text) > 260 else ""),
                "verified": True,
                "officialLink": doc.get("official_link"),
                "readMoreUrl": doc.get("official_link"),
                "jurisdiction": doc.get("jurisdiction", "India (Central)"),
                "date": doc.get("date")
            })

        total = len(matched)
        paginated = matched[offset : offset + limit]

        return {
            "total": total,
            "sources": paginated
        }

    def get_source_detail(self, source_id: str) -> Optional[SourceDetail]:
        """Fetches complete source metadata for citation drilldown."""
        for doc in self.documents:
            if doc.get("source_id") == source_id or doc.get("chunk_id") == source_id:
                return SourceDetail(
                    source_id=doc.get("source_id") or doc.get("chunk_id"),
                    title=doc.get("title"),
                    section_ref=doc.get("section_ref"),
                    jurisdiction=doc.get("jurisdiction", "India (Central)"),
                    type=doc.get("type", "Act"),
                    date=doc.get("date"),
                    full_text=doc.get("text"),
                    official_link=doc.get("official_link"),
                    summary=f"Statutory authority under {doc.get('title')} ({doc.get('section_ref')})"
                )
        return None


retrieval_service = HybridRetrievalService()
