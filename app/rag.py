
import os
import re
import requests

from app.nli_verifier import NLIVerifier

OLLAMA_URL = os.getenv(
    "OLLAMA_URL",
    "http://localhost:11434/api/generate",
)
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")


class PodcastRAG:
    def __init__(self, search_engine):
        self.search_engine = search_engine
        self.nli_verifier = None

    def _verify_claim_evidence(
        self,
        claims: list[dict],
    ) -> list[dict]:
        """Verify generated claims against their cited transcript evidence."""

        if not claims:
            return claims

        try:
            if self.nli_verifier is None:
                self.nli_verifier = NLIVerifier()

            for claim in claims:
                evidence_checks = []

                for evidence in claim.get("evidence", []):
                    segments = [
                        text.strip()
                        for text in evidence.get("segments", [])
                        if isinstance(text, str) and text.strip()
                    ]

                    if not segments:
                        continue

                    result = self.nli_verifier.verify(
                        claim=claim["claim"],
                        evidence=segments,
                    )

                    evidence_checks.append({
                        "source_id": evidence.get("source_id"),
                        **result,
                    })

                decisions = {
                    item["decision"]
                    for item in evidence_checks
                }

                if not evidence_checks:
                    status = "MISSING_EVIDENCE"
                elif (
                    "SUPPORTED" in decisions
                    and "CONTRADICTED" in decisions
                ):
                    status = "CONFLICTING_EVIDENCE"
                elif "SUPPORTED" in decisions:
                    status = "SUPPORTED"
                elif "CONTRADICTED" in decisions:
                    status = "CONTRADICTED"
                else:
                    status = "INSUFFICIENT_EVIDENCE"

                claim["verification_status"] = status
                claim["semantic_verification"] = {
                    "status": status,
                    "evidence_checks": evidence_checks,
                }

            return claims

        except Exception as exc:
            for claim in claims:
                claim["verification_status"] = "VERIFICATION_ERROR"
                claim["semantic_verification"] = {
                    "status": "VERIFICATION_ERROR",
                    "error": f"{type(exc).__name__}: {exc}",
                    "evidence_checks": [],
                }

            return claims

    def _answer_claims(self, answer: str) -> list[dict]:
        """Split an answer into claims and extract citations from each claim."""

        citation_pattern = re.compile(
            r"\[\s*Source\s+(\d+)\s*\]"
            r"|\(\s*Source\s+(\d+)\b[^)]*\)",
            re.IGNORECASE,
        )

        claims = []

        for raw_line in answer.splitlines():
            line = raw_line.strip()

            if not line:
                continue

            # Remove common Markdown bullet prefixes.
            line = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", line)

            # Ignore simple section headings such as "The transcript says:"
            if line.endswith(":") and not citation_pattern.search(line):
                continue

            # Keep citations attached to the sentence they support.
            sentences = re.split(r"(?<=[.!?])\s+(?!\[\s*Source\s+\d+\s*\])", line)

            for sentence in sentences:
                sentence = sentence.strip()

                if not sentence:
                    continue

                matches = list(citation_pattern.finditer(sentence))
                cited_ids = []

                for match in matches:
                    source_id = match.group(1) or match.group(2)
                    if source_id not in cited_ids:
                        cited_ids.append(source_id)

                clean_claim = citation_pattern.sub("", sentence).strip()
                clean_claim = re.sub(r"\s+", " ", clean_claim)

                if clean_claim:
                    claims.append({
                        "claim": clean_claim,
                        "cited_source_ids": cited_ids,
                    })

        return claims

    def _validate_citations(
        self,
        answer: str,
        sources: list[dict],
    ) -> dict:
        """Validate citation references against retrieved source IDs."""

        available_ids = {
            str(source["source_id"])
            for source in sources
            if source.get("source_id") is not None
        }

        parsed_claims = self._answer_claims(answer)

        cited_ids = {
            source_id
            for claim in parsed_claims
            for source_id in claim["cited_source_ids"]
        }

        invalid_ids = cited_ids - available_ids

        uncited_sentences = [
            claim["claim"]
            for claim in parsed_claims
            if not claim["cited_source_ids"]
        ]

        return {
            "valid": not invalid_ids and not uncited_sentences,
            "available_source_ids": sorted(available_ids),
            "cited_source_ids": sorted(cited_ids),
            "invalid_source_ids": sorted(invalid_ids),
            "uncited_sentences": uncited_sentences,
            "structural_only": True,
        }

    def _map_claims_to_evidence(
        self,
        answer: str,
        sources: list[dict],
    ) -> list[dict]:
        """Map answer claims to cited transcript evidence."""

        source_lookup = {
            str(source["source_id"]): source
            for source in sources
            if source.get("source_id") is not None
        }

        claims = []

        for parsed_claim in self._answer_claims(answer):
            cited_ids = parsed_claim["cited_source_ids"]
            evidence = []

            for source_id in cited_ids:
                source = source_lookup.get(source_id)

                if source is None:
                    continue

                evidence.append({
                    "source_id": int(source_id),
                    "episode_id": source.get("episode_id"),
                    "title": source.get("title"),
                    "segments": [
                        segment.get("text", "").strip()
                        for segment in source.get("segments", [])
                        if isinstance(segment, dict)
                        and segment.get("text", "").strip()
                    ],
                })

            claims.append({
                "claim": parsed_claim["claim"],
                "cited_source_ids": [
                    int(source_id) for source_id in cited_ids
                ],
                "evidence": evidence,
                "verification_status": (
                    "UNVERIFIED"
                    if evidence
                    else "MISSING_EVIDENCE"
                ),
            })

        return claims

    def decompose_question(self, question: str) -> list[str]:
        """Create targeted queries for common comparison questions."""

        import re

        question = question.strip()
        question_lower = question.lower()

        patterns = [
            r"what are the differences between (.+?) and (.+?)[?.!]*$",
            r"what is the difference between (.+?) and (.+?)[?.!]*$",
            r"compare (.+?) and (.+?)[?.!]*$",
            r"(.+?) versus (.+?)[?.!]*$",
            r"(.+?) vs\.? (.+?)[?.!]*$",
        ]


        for pattern in patterns:
            match = re.search(pattern, question_lower)

            if match:
                first = match.group(1).strip()
                second = match.group(2).strip()

                if first and second:
                    return [
                        f"{first} overview, features, and use cases",
                        f"{second} overview, features, and use cases",
                    ]

        return []

    def _select_context_segments(
        self,
        neighbors: list[dict],
        matched_index: int,
    ) -> list[dict]:
        """Select transcript context while preserving the matched segment."""

        valid_segments = [
            segment
            for segment in neighbors
            if segment.get("text", "").strip()
        ]

        valid_segments.sort(
            key=lambda segment: int(segment.get("_index", 0))
        )

        matched = [
            segment
            for segment in valid_segments
            if segment.get("_index") == matched_index
        ]

        if not matched:
            return []

        return valid_segments

    def retrieve(
        self,
        question: str,
        top_k: int = 5,
        topic: str | None = None,
        sub_queries: list[str] | None = None,
    ) -> dict:
        """Retrieve balanced transcript evidence without calling Ollama."""

        question = question.strip()

        if not question:
            raise ValueError("Question cannot be empty.")

        source_limit = max(1, min(int(top_k), 6))

        queries = [question]

        automatic_queries = self.decompose_question(question)

        if sub_queries:
            automatic_queries.extend(
                q.strip()
                for q in sub_queries
                if isinstance(q, str) and q.strip()
            )

        queries.extend(automatic_queries)

        queries = list(dict.fromkeys(queries))

        results_by_query = []

        for query in queries:
            results = self.search_engine.search(
                query,
                top_k=min(source_limit * 3, 18),
                topic=topic,
            )

            unique_results = {}

            for item in results:
                index = item.get("_index")

                if index is None:
                    continue

                existing = unique_results.get(index)

                if (
                    existing is None
                    or item.get("similarity", 0)
                    > existing.get("similarity", 0)
                ):
                    unique_results[index] = item

            # Preserve the search engine's episode-aware ranking.
            # Re-sorting by individual similarity here would discard it.
            ranked_results = list(unique_results.values())

            results_by_query.append(ranked_results)

        if not any(results_by_query):
            return {
                "context": "",
                "sources": [],
            }

        retrieved = []
        seen_indices = set()
        episode_counts = {}
        max_per_episode = 3
        query_positions = [0] * len(results_by_query)

        while len(retrieved) < source_limit:
            added_in_round = False

            for query_index, query_results in enumerate(results_by_query):
                while query_positions[query_index] < len(query_results):
                    item = query_results[query_positions[query_index]]
                    query_positions[query_index] += 1

                    index = item.get("_index")

                    if index is None or index in seen_indices:
                        continue

                    episode_id = item.get("episode_id")
                    episode_key = (
                        episode_id if episode_id is not None
                        else ("unknown", index)
                    )

                    if episode_counts.get(episode_key, 0) >= max_per_episode:
                        continue

                    seen_indices.add(index)
                    episode_counts[episode_key] = (
                        episode_counts.get(episode_key, 0) + 1
                    )

                    retrieved.append(item)
                    added_in_round = True
                    break

                if len(retrieved) >= source_limit:
                    break

            if not added_in_round:
                break

        sources = []
        context_parts = []
        seen_segments = set()

        for item in retrieved:
            neighbors = self.search_engine.get_neighboring_segments(
                item,
                window=2,
            )

            if not neighbors:
                continue

            neighbors = self._select_context_segments(
                neighbors,
                matched_index=item.get("_index"),
            )

            if not neighbors:
                continue

            segments = []

            for segment in neighbors:
                text = segment.get("text", "").strip()

                if not text:
                    continue

                segment_index = segment.get("_index")

                if segment_index in seen_segments:
                    continue

                seen_segments.add(segment_index)

                segments.append({
                    "start": segment.get("start"),
                    "end": segment.get("end"),
                    "text": text,
                })

            if not segments:
                continue

            source_id = len(sources) + 1

            source = {
                "source_id": source_id,
                "episode_id": item.get("episode_id"),
                "title": item.get("title", "Unknown episode"),
                "guest": item.get("guest", "Unknown guest"),
                "start": segments[0]["start"],
                "end": segments[-1]["end"],
                "segments": segments,
                "similarity": item.get("similarity"),
            }

            sources.append(source)

            transcript_lines = "\n".join(
                f"[{segment['start']} - {segment['end']}] "
                f"{segment['text']}"
                for segment in segments
            )

            context_parts.append(
                f"[Source {source_id}]\n"
                f"Episode: {source['title']}\n"
                f"Guest: {source['guest']}\n"
                f"Transcript segments:\n{transcript_lines}"
            )

        return {
            "context": "\n\n".join(context_parts),
            "sources": sources,
        }

    def _generate(self, prompt: str) -> str:
        """Generate an answer using the configured Ollama model."""

        response = requests.post(
            OLLAMA_URL,
            json={
                "model": OLLAMA_MODEL,
                "keep_alive": "30m",
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.0,
                    "num_predict": 250,
                },
            },
            timeout=(5, 300),
        )

        response.raise_for_status()

        answer = response.json().get("response", "").strip()

        if not answer:
            raise RuntimeError("Ollama returned an empty answer.")

        return answer

    def ask(
        self,
        question: str,
        top_k: int = 5,
        topic: str | None = None,
        sub_queries: list[str] | None = None,
    ) -> dict:
        """Retrieve evidence and generate an evidence-grounded answer."""

        question = question.strip()

        if not question:
            raise ValueError("Question cannot be empty.")

        result = self.retrieve(
            question=question,
            top_k=top_k,
            topic=topic,
            sub_queries=sub_queries,
        )

        sources = result["sources"]
        context = result["context"].strip()

        if not sources:
            return {
                "answer": (
                    "I couldn't find relevant transcript evidence "
                    "for this question."
                ),
                "sources": [],
            }

        usable_segments = [
            segment
            for source in sources
            for segment in source.get("segments", [])
            if segment.get("text", "").strip()
        ]

        if not usable_segments or not context:
            return {
                "answer": (
                    "I found potential sources, but they do not contain "
                    "usable transcript evidence to answer this question."
                ),
                "sources": [],
            }

        prompt = f"""You are Ask the Podcast, an evidence-grounded transcript assistant.

Answer the question using ONLY the supplied transcript evidence.

STRICT GROUNDING RULES:
- Every factual statement must be directly supported by its cited transcript source.
- Do not use outside knowledge, assumptions, or unsupported interpretations.
- Do not strengthen, exaggerate, or change the meaning of a speaker's words.
- Preserve who performed an action, who received it, and what the transcript actually describes.
- Do not infer causation, chronology, intention, or relationships unless explicitly supported.
- Do not combine facts from different episodes into one claim.
- Treat each source as a separate episode unless the evidence explicitly establishes otherwise.
- When multiple episodes discuss the topic, describe their statements separately.
- Do not attribute a statement from one episode to another episode or guest.
- A source citation must support the entire sentence immediately before it.
- Cite each factual bullet separately.
- Use ONLY this exact citation format: [Source 1]
- Do not put timestamps inside citations.
- Use only source IDs that appear in the supplied transcript evidence.
- Never attach a citation merely because the source mentions the same topic.
- If the evidence does not support a detail, omit that detail.
- If no supplied passage answers the question, say that the retrieved transcript passages do not establish an answer.
- Do not claim that something is absent from an entire episode based only on retrieved passages.

ANSWER FORMAT:
- Write no more than 4 concise bullet points.
- Each bullet must express one complete, independently understandable claim.
- Use this exact structure:
  - A complete factual statement. [Source 1]
- ALWAYS put the citation at the END of the bullet.
- NEVER begin a bullet with a citation.
- Never place a citation before the claim it supports.
- Do not turn an incomplete transcript fragment into a complete quotation.
- Paraphrase fragmented speech carefully without changing its meaning.
- When describing a scene, distinguish the actor, the character, and the action.
- Keep evidence from different episodes in separate bullets.
- Do not merge statements from different speakers or episodes.
- If a detail cannot be established, omit it.
- Do not repeat the same point.
- Do not include uncited factual statements.
- Do not reproduce long transcript quotations.
- Finish every bullet with a complete sentence and citation.
- Do not add a speculative conclusion or unsupported summary.

TRANSCRIPT EVIDENCE:
{context}

QUESTION:
{question}

EVIDENCE-BASED ANSWER:"""

        statuses = [
            "SUPPORTED",
            "CONTRADICTED",
            "INSUFFICIENT_EVIDENCE",
            "MISSING_EVIDENCE",
            "CONFLICTING_EVIDENCE",
            "VERIFICATION_ERROR",
        ]

        def evaluate_answer(candidate: str) -> dict:
            validation = self._validate_citations(
                answer=candidate,
                sources=sources,
            )

            claims = self._map_claims_to_evidence(
                answer=candidate,
                sources=sources,
            )

            claims = self._verify_claim_evidence(claims)

            summary = {
                status: sum(
                    claim.get("verification_status") == status
                    for claim in claims
                )
                for status in statuses
            }

            all_supported = (
                validation["valid"]
                and bool(claims)
                and all(
                    claim.get("verification_status") == "SUPPORTED"
                    for claim in claims
                )
            )

            return {
                "citation_validation": validation,
                "claim_evidence": claims,
                "semantic_verification_summary": summary,
                "all_supported": all_supported,
            }

        # Attempt 1: Generate and validate the initial answer.
        answer = self._generate(prompt)
        evaluation = evaluate_answer(answer)

        print("\\n===== RAG ATTEMPT 1 =====", flush=True)
        print("RAW ANSWER:", repr(answer), flush=True)
        print("VALIDATION:", evaluation["citation_validation"], flush=True)
        print("CLAIMS:", evaluation["claim_evidence"], flush=True)
        print("SUMMARY:", evaluation["semantic_verification_summary"], flush=True)
        print("ACCEPTED:", evaluation["all_supported"], flush=True)

        retry_used = False

        # Attempt 2: Retry once when citations or semantic grounding fail.
        if not evaluation["all_supported"]:
            retry_used = True

            retry_prompt = f"""{prompt}

RETRY INSTRUCTIONS:
Your previous answer failed evidence validation.

Previous answer:
{answer}

Citation validation:
{evaluation["citation_validation"]}

Semantic verification summary:
{evaluation["semantic_verification_summary"]}

Generate a corrected answer from scratch.

- Use only claims directly supported by the supplied transcript.
- Every factual bullet MUST end with a valid citation such as [Source 1].
- Never begin a bullet with a citation.
- Do not combine evidence from different episodes.
- Do not infer facts, causation, or relationships.
- Omit claims that cannot be directly supported.
- Do not include a claim unless its cited passage supports the complete claim.
- If no useful claim is supported, explicitly state that the retrieved evidence is insufficient.
- Return only the corrected answer.
"""

            retry_answer = self._generate(retry_prompt)
            retry_evaluation = evaluate_answer(retry_answer)

            print("\\n===== RAG ATTEMPT 2 =====", flush=True)
            print("RAW ANSWER:", repr(retry_answer), flush=True)
            print("VALIDATION:", retry_evaluation["citation_validation"], flush=True)
            print("CLAIMS:", retry_evaluation["claim_evidence"], flush=True)
            print("SUMMARY:", retry_evaluation["semantic_verification_summary"], flush=True)
            print("ACCEPTED:", retry_evaluation["all_supported"], flush=True)

            answer = retry_answer
            evaluation = retry_evaluation

        # Safe fallback: retain only claims that the verifier marked
        # SUPPORTED and that have at least one supporting source citation.
        fallback_used = False

        if not evaluation["all_supported"]:
            supported_lines = []

            for claim in evaluation["claim_evidence"]:
                if claim.get("verification_status") != "SUPPORTED":
                    continue

                semantic = claim.get("semantic_verification", {})
                evidence_checks = semantic.get("evidence_checks", [])

                supported_source_ids = list(dict.fromkeys(
                    str(check.get("source_id"))
                    for check in evidence_checks
                    if check.get("decision") == "SUPPORTED"
                    and check.get("source_id") is not None
                ))

                if not supported_source_ids:
                    continue

                citations = " ".join(
                    f"[Source {source_id}]"
                    for source_id in supported_source_ids
                )

                supported_lines.append(
                    f"- {claim['claim']} {citations}"
                )

            fallback_used = True

            if supported_lines:
                answer = "\\n".join(supported_lines)
                evaluation = evaluate_answer(answer)
            else:
                answer = (
                    "The retrieved transcript passages do not provide "
                    "enough verified evidence to answer this question."
                )

                # This is an explicit abstention, not a factual transcript claim.
                evaluation = {
                    "citation_validation": {
                        "valid": True,
                        "available_source_ids": sorted({
                            str(source["source_id"])
                            for source in sources
                            if source.get("source_id") is not None
                        }),
                        "cited_source_ids": [],
                        "invalid_source_ids": [],
                        "uncited_sentences": [],
                        "structural_only": True,
                    },
                    "claim_evidence": [],
                    "semantic_verification_summary": {
                        status: 0 for status in statuses
                    },
                    "all_supported": False,
                }

        return {
            "answer": answer,
            "sources": sources,
            "citation_validation": evaluation["citation_validation"],
            "claim_evidence": evaluation["claim_evidence"],
            "semantic_verification_summary": (
                evaluation["semantic_verification_summary"]
            ),
            "generation_attempts": 2 if retry_used else 1,
            "retry_used": retry_used,
            "grounding_fallback_used": fallback_used,
            "grounding_status": (
                "VERIFIED"
                if evaluation["all_supported"]
                else "PARTIALLY_VERIFIED"
                if evaluation["claim_evidence"]
                else "ABSTAINED"
            ),
        }
