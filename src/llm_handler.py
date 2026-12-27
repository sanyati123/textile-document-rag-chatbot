"""
Google Gemini LLM Handler (Phase 2)

Integrates Google Gemini using the official Google Gen AI SDK (`google-genai`).
Reads `GEMINI_API_KEY` exclusively from environment variables / `.env` file.
Enforces strict document-grounded answering to minimize hallucinations and
returns the exact fallback message when context is insufficient.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional

from google import genai
from google.genai import types

from config import DEFAULT_CONFIG, INSUFFICIENT_INFO_RESPONSE

logger = logging.getLogger("textile_rag_phase2")

STRICT_SYSTEM_INSTRUCTION = f"""You are the Textile Knowledge Assistant for LabhTex Consulting LLP.

STRICT GROUNDING RULES — FOLLOW WITHOUT EXCEPTION:
1. Answer the user's question EXCLUSIVELY using facts explicitly stated in the RETRIEVED CONTEXT provided below.
2. NEVER use outside knowledge, training memory, assumptions, or extrapolation to fill missing details.
3. Even if a question sounds familiar or refers to a well-known general fact, if the retrieved context does NOT explicitly contain the answer, respond with EXACTLY:
   "{INSUFFICIENT_INFO_RESPONSE}"
4. Do NOT fabricate numbers, formulas, processes, or source citations.
5. When the retrieved context comes from multiple documents, synthesize information cleanly and reference the exact source numbers provided (e.g., [Source 1], [Source 2]).
6. Keep answers clear, concise, technically accurate, and faithful to the textile terminology in the context.
7. If the context only partially answers the question, state clearly what IS supported by the documents and explicitly note what is NOT covered in the available documents.
"""


def _build_user_prompt(question: str, context_text: str) -> str:
    return (
        "RETRIEVED CONTEXT:\n"
        "==================\n"
        f"{context_text}\n"
        "==================\n\n"
        f"USER QUESTION: {question}\n\n"
        "Provide an answer strictly grounded in the retrieved context above. "
        "Include inline source references like [Source 1] matching the context headers. "
        f'If the context does not contain sufficient information to answer the question, reply exactly with: "{INSUFFICIENT_INFO_RESPONSE}"'
    )


class GeminiLLMHandler:
    """Wrapper for Google Gemini generation using the `google-genai` SDK."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: str = DEFAULT_CONFIG.gemini_model,
        temperature: float = DEFAULT_CONFIG.gemini_temperature,
        max_output_tokens: int = DEFAULT_CONFIG.max_output_tokens,
    ) -> None:
        self._explicit_api_key = api_key
        self.model_name = model_name
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens

    def _get_api_key(self) -> str:
        if self._explicit_api_key:
            return self._explicit_api_key
        return DEFAULT_CONFIG.gemini_api_key

    def is_configured(self) -> bool:
        key = self._get_api_key()
        return bool(key) and key != "your_gemini_api_key_here"

    def generate_answer(
        self,
        question: str,
        context_text: str,
        chat_history: Optional[List[Dict]] = None,
    ) -> Dict:
        """
        Generate a strictly grounded answer from retrieved context.

        Returns
        -------
        dict
            {
                "answer": str,
                "is_insufficient": bool,
                "model": str,
                "error": str | None,
            }
        """
        if not (context_text or "").strip():
            return {
                "answer": INSUFFICIENT_INFO_RESPONSE,
                "is_insufficient": True,
                "model": self.model_name,
                "error": None,
            }

        if not self.is_configured():
            msg = (
                "Gemini API key is not configured. For local use, copy `.env.example` to `.env` "
                "and set `GEMINI_API_KEY=<your-key>`. For Streamlit Cloud, add `GEMINI_API_KEY` under App Settings → Secrets."
            )
            logger.warning(msg)
            return {
                "answer": "",
                "is_insufficient": False,
                "model": self.model_name,
                "error": msg,
            }

        api_key = self._get_api_key()
        prompt = _build_user_prompt(question=question, context_text=context_text)

        # Optionally include a brief note of prior turns ONLY for pronoun resolution
        # (never as a factual source).
        if chat_history:
            recent = [
                f"{m['role'].title()}: {m['content'][:250]}"
                for m in chat_history[-4:]
                if m.get("role") in ("user", "assistant") and m.get("content")
            ]
            if recent:
                prompt = (
                    "RECENT CONVERSATION (for context/pronoun clarity only, NOT a factual source):\n"
                    + "\n".join(recent)
                    + "\n\n"
                    + prompt
                )

        try:
            client = genai.Client(api_key=api_key)
            response = client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=STRICT_SYSTEM_INSTRUCTION,
                    temperature=self.temperature,
                    max_output_tokens=self.max_output_tokens,
                ),
            )
            answer_text = (getattr(response, "text", None) or "").strip()
            if not answer_text:
                return {
                    "answer": INSUFFICIENT_INFO_RESPONSE,
                    "is_insufficient": True,
                    "model": self.model_name,
                    "error": None,
                }

            normalized_ans = answer_text.lower().strip(' ."')
            normalized_fallback = INSUFFICIENT_INFO_RESPONSE.lower().strip(' ."')
            # Only treat as a full refusal when the entire answer is essentially the refusal message
            # (prevents wiping out sources on multi-bullet partial answers).
            is_insufficient = (
                normalized_ans == normalized_fallback
                or (
                    len(answer_text) <= len(INSUFFICIENT_INFO_RESPONSE) + 45
                    and (
                        normalized_fallback in normalized_ans
                        or "do not contain sufficient information" in normalized_ans
                        or "does not contain sufficient information" in normalized_ans
                    )
                )
            )

            return {
                "answer": answer_text,
                "is_insufficient": is_insufficient,
                "model": self.model_name,
                "error": None,
            }
        except Exception as exc:  # noqa: BLE001
            logger.error("Gemini API error (%s): %s", self.model_name, exc)
            return {
                "answer": "",
                "is_insufficient": False,
                "model": self.model_name,
                "error": f"Gemini API call failed: {exc}",
            }
