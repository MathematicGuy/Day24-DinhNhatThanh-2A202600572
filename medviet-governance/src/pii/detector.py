# src/pii/detector.py
import logging
import re
from typing import List

import spacy
from presidio_analyzer import (
    AnalyzerEngine,
    PatternRecognizer,
    Pattern,
    EntityRecognizer,
    RecognizerResult,
)
from presidio_analyzer.nlp_engine import SpacyNlpEngine
from presidio_analyzer.predefined_recognizers import EmailRecognizer

logger = logging.getLogger(__name__)

VI_SPACY_MODEL = "vi_core_news_lg"


class _ResilientViNlpEngine(SpacyNlpEngine):
    """
    SpacyNlpEngine that prefers the full Vietnamese spaCy model
    (`vi_core_news_lg`) but transparently falls back to a *blank* Vietnamese
    model when the full model is unavailable (e.g. no network access, or the
    model is not published for the installed spaCy version).

    A blank model still provides tokenization, which is all the custom
    `ViPersonRecognizer` needs for its capitalized-word-sequence heuristic.
    The regex-based recognizers (CCCD, phone, email) are model-independent.
    """

    def load(self) -> None:
        self.nlp = {}
        for model in self.models:
            lang_code = model["lang_code"]
            model_name = model["model_name"]
            if spacy.util.is_package(model_name) or _is_path(model_name):
                self.nlp[lang_code] = spacy.load(model_name)
                logger.info("Loaded spaCy model '%s' for lang '%s'.",
                            model_name, lang_code)
            else:
                # Full model unavailable. Try a blank Vietnamese model first
                # (needs pyvi); if that also fails, use a blank English model
                # whose whitespace tokenizer is language-agnostic. Our regex
                # recognizers and the capitalized-word PERSON heuristic do not
                # depend on Vietnamese-specific tokenization.
                fallbacks = [lang_code, "en"]
                loaded = False
                for fb in fallbacks:
                    try:
                        self.nlp[lang_code] = spacy.blank(fb)
                        loaded = True
                        logger.warning(
                            "spaCy model '%s' is not installed and could not "
                            "be downloaded. Using blank '%s' tokenizer as a "
                            "fallback. NER/POS accuracy will be reduced; "
                            "regex recognizers are unaffected.",
                            model_name, fb,
                        )
                        break
                    except (ImportError, OSError, RuntimeError) as fb_err:
                        logger.warning(
                            "spacy.blank('%s') failed: %s", fb, fb_err
                        )
                if not loaded:
                    raise ImportError(
                        f"Could not load spaCy model '{model_name}' nor any "
                        f"blank fallback tokenizer. Install pyvi "
                        f"(pip install pyvi) or the full Vietnamese model."
                    )


def _is_path(name: str) -> bool:
    from pathlib import Path
    return Path(name).exists()


class ViPersonRecognizer(EntityRecognizer):
    """
    Custom recognizer to detect PERSON names in Vietnamese.

    The published `vi_core_news_lg` has no NER component, so we combine:
    1. spaCy POS tags (proper nouns tagged as "Np") — available only with the
       full model.
    2. Capitalized word-sequence detection — works on any tokenizer (including
       the blank fallback) and is robust for Vietnamese names.
    """

    def __init__(self):
        super().__init__(
            supported_entities=["PERSON"],
            supported_language="vi",
        )

    def analyze(
        self,
        text: str,
        entities: List[str],
        nlp_artifacts=None,
    ) -> List[RecognizerResult]:
        results = []

        # 1. POS-tag analysis (only when the full model is loaded)
        if nlp_artifacts and nlp_artifacts.tokens:
            for token in nlp_artifacts.tokens:
                tag = getattr(token, "tag_", "") or ""
                if tag == "Np":
                    results.append(
                        RecognizerResult(
                            entity_type="PERSON",
                            start=token.idx,
                            end=token.idx + len(token.text),
                            score=0.85,
                        )
                    )

        # 2. Contiguous capitalized word-sequence detection
        words = []
        for m in re.finditer(r"\w+", text):
            words.append(
                {"text": m.group(), "start": m.start(), "end": m.end()}
            )

        capitalized = [
            bool(w["text"]) and w["text"][0].isupper() for w in words
        ]
        i = 0
        n = len(words)
        while i < n:
            if capitalized[i]:
                j = i
                while j < n and capitalized[j]:
                    j += 1
                # A name is a run of >=2 capitalized words, or a single
                # capitalized word when the whole cell is very short.
                if (j - i >= 2) or (n <= 2 and j - i >= 1):
                    start = words[i]["start"]
                    end = words[j - 1]["end"]
                    if not any(r.start == start for r in results):
                        results.append(
                            RecognizerResult(
                                entity_type="PERSON",
                                start=start,
                                end=end,
                                score=0.85,
                            )
                        )
                i = j
            else:
                i += 1

        return results


def build_vietnamese_analyzer() -> AnalyzerEngine:
    """
    Build an AnalyzerEngine with custom recognizers for Vietnamese PII.

    Resilient to a missing `vi_core_news_lg` model: a blank Vietnamese
    tokenizer is used as a fallback so that the regex recognizers and the
    capitalized-word PERSON heuristic keep working.
    """

    # --- TASK 2.2.1 ---
    # CCCD recognizer: Vietnamese national ID is 12 digits. We also accept
    # 11 digits for cases where pandas/csv drops a leading zero.
    cccd_pattern = Pattern(
        name="cccd_pattern",
        regex=r"\b\d{11,12}\b",
        score=0.9,
    )
    cccd_recognizer = PatternRecognizer(
        supported_entity="VN_CCCD",
        supported_language="vi",
        patterns=[cccd_pattern],
        context=["cccd", "căn cước", "chứng minh", "cmnd"],
    )

    # --- TASK 2.2.2 ---
    # Phone recognizer: Vietnamese phone (0[3|5|7|8|9]xxxxxxxx). Optional
    # leading zero to survive csv parsing that drops it.
    phone_recognizer = PatternRecognizer(
        supported_entity="VN_PHONE",
        supported_language="vi",
        patterns=[Pattern(
            name="vn_phone",
            regex=r"\b0?[35789]\d{8}\b",
            score=0.85,
        )],
        context=["điện thoại", "sdt", "phone", "liên hệ"],
    )

    # Predefined EmailRecognizer scoped to Vietnamese
    email_recognizer = EmailRecognizer(supported_language="vi")

    # Custom PersonRecognizer for Vietnamese proper nouns / name casing
    person_recognizer = ViPersonRecognizer()

    # --- TASK 2.2.3 ---
    # NLP engine using the Vietnamese spaCy model with a blank-model fallback.
    nlp_engine = _ResilientViNlpEngine(
        models=[{"lang_code": "vi", "model_name": VI_SPACY_MODEL}]
    )
    nlp_engine.load()

    # --- TASK 2.2.4 ---
    analyzer = AnalyzerEngine(nlp_engine=nlp_engine)
    analyzer.registry.add_recognizer(cccd_recognizer)
    analyzer.registry.add_recognizer(phone_recognizer)
    analyzer.registry.add_recognizer(email_recognizer)
    analyzer.registry.add_recognizer(person_recognizer)

    return analyzer


def detect_pii(text: str, analyzer: AnalyzerEngine) -> list:
    """
    Detect PII in Vietnamese text.
    Returns list of RecognizerResult.
    Entities to detect: PERSON, EMAIL_ADDRESS, VN_CCCD, VN_PHONE
    """
    results = analyzer.analyze(
        text=text,
        language="vi",
        entities=["PERSON", "EMAIL_ADDRESS", "VN_CCCD", "VN_PHONE"],
    )
    return results
