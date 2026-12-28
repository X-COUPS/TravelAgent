# TravelAgent V0.3.0 — RAG lab (step 1)

This standalone lab does not alter LangGraph, existing .env, checkpoint DB or tools. It makes no LLM, Search or Fetch API calls. It uses the four successful snapshots in the user's benchmark archive `20261201T130655681695Z.zip`. These are dated 2026-12-01 (batch date, not exact per-page timestamp or policy effective date). They are candidate evidence, not verified current policy.

## Windows CMD (from the existing TravelAgent project root)

Unzip so that `rag_lab\rag_demo.py` exists. Inspect the actual chunks without installing anything:

```bat
.\.venv\Scripts\python.exe rag_lab\rag_demo.py inspect
```

Keep heavy dependencies isolated from the existing Agent:

```bat
.\.venv\Scripts\python.exe -m venv .venv-rag
.\.venv-rag\Scripts\python.exe -m pip install -r rag_lab\requirements-rag.txt
.\.venv-rag\Scripts\python.exe rag_lab\rag_demo.py index
.\.venv-rag\Scripts\python.exe rag_lab\rag_demo.py query "法国旅游签证需要哪些材料？" --scope general --top-k 3
.\.venv-rag\Scripts\python.exe rag_lab\rag_demo.py query "在中国大陆申请法国签证在哪里预约？" --scope china --top-k 3
.\.venv-rag\Scripts\python.exe rag_lab\rag_demo.py query "法国签证费用是多少？" --scope france --top-k 3
```

First index run downloads the model from Hugging Face; network access and compatible Python/torch wheels are needed. If pip fails under Python 3.13, use a separate Python 3.12 environment if available (`py -3.12 -m venv .venv-rag` after choosing a new/empty environment path). Do not downgrade or modify the Agent environment. No API key is needed. CPU is used; downloads and disk use are not zero-cost. Once dependencies and model are cached, local retrieval can work without the search API. To test Hugging Face offline mode after successful download, set `HF_HUB_OFFLINE=1` in the current CMD before querying.

The lab uses normalized E5 query/passage vectors, explicit embeddings in a local Chroma cosine collection, top-k and scope filters. `general` only includes the three English general documents; `china` only includes the Chinese France page; `france` includes both. These are fixed seed-corpus labels, not policy verification. Scores are cosine similarities, not probabilities. Chunk sizes are 400 characters, overlap 70; exact token lengths checked at encoding. The raw snapshots remain unchanged. The known Chinese cookie prefix is removed before chunking. Other boilerplate may remain. The collection name is derived from the corpus and schema; repeated indexing of identical inputs upserts stable IDs. Changing the corpus creates a different collection, leaving the old one on disk. No automatic refresh or old-collection cleanup yet.

## Checks

```bat
cd rag_lab
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Nine tests run successfully in the development environment, including mocked encoder/collection interfaces. Actual model download, Chroma operations, and semantic quality have not been run in that environment (dependencies absent). Run index and query on your own machine before claiming they work. No fabricated similarity scores.

## ADR-002 (proposed)

User-selected target: hybrid local RAG + live search; for learning and freshness. Initial implementation: local multilingual E5-small, Chroma persistent store, overlapping chunks, metadata filters. These component choices are provisional; alternatives include SQLite keyword search, FAISS, and hosted embeddings. Trade-offs: local dependencies/download and indexing/refresh overhead vs repeated network calls and whole-page context. This phase tests retrieval only. No freshness router, automatic ingestion, answer generation, or LangGraph integration. For future live policy answers, require current official verification or explicitly state verification unavailable. Next evaluate retrieved chunks against actual questions, then integrate live search and compare against the V0.2.4 baseline.
