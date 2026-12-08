# RAG pipeline
1. **Ingest:** shallow clone or safe unzip; skip `node_modules`, `.git`, venvs, build dirs, binaries, `.env`, key files, files over the size limit.
2. **Parse:** Python via `ast`; JavaScript via a regex + brace scanner (tree-sitter is the planned upgrade). Output: kind, name, signature, start/end line, imports.
3. **Chunk:** one chunk per function/method; oversized functions use overlapping windows; leftover module-level code is chunked separately. Metadata: repo_id, file, symbol, kind, line range.
4. **Index:** per-repo `RepoIndex`. `add()` rejects chunks from another repo. Keyword side: BM25 over file path + symbol + code, with snake_case/camelCase splitting. Vector side: `SentenceTransformerEmbedder` (production) or the offline `HashingEmbedder` (tests; weak semantically).
5. **Retrieve:** BM25 and vector rankings fused by Reciprocal Rank Fusion (k=60), so no score normalisation is needed.
6. **Answer:** only the top-k snippets go to the LLM, fenced as untrusted. Citations are built from the retrieved chunks' file and line metadata, not from model output.
Re-indexing = clear + rebuild. ChromaDB persistence is not wired yet.
