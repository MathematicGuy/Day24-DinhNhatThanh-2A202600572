# src/pii/anonymizer.py
import hashlib
import re
import pandas as pd
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig
from faker import Faker
from .detector import build_vietnamese_analyzer, detect_pii

fake = Faker("vi_VN")


class MedVietAnonymizer:

    def __init__(self):
        self.analyzer = build_vietnamese_analyzer()
        self.anonymizer = AnonymizerEngine()

    def anonymize_text(self, text: str, strategy: str = "replace") -> str:
        """
        Anonymize text with the chosen strategy.

        Strategies:
        - "mask"    : Nguyen Van A → N****** V** A
        - "replace" : replace with fake data (using Faker)
        - "hash"    : SHA-256 one-way hash
        """
        results = detect_pii(str(text), self.analyzer)
        if not results:
            return text

        operators = {}

        if strategy == "replace":
            operators = {
                "PERSON": OperatorConfig("replace",
                          {"new_value": fake.name()}),
                "EMAIL_ADDRESS": OperatorConfig("replace",
                                 {"new_value": fake.email()}),
                "VN_CCCD": OperatorConfig("replace",
                           {"new_value": str(fake.random_number(digits=12))}),
                "VN_PHONE": OperatorConfig("replace",
                            {"new_value": fake.phone_number()}),
            }
        elif strategy == "mask":
            for result in results:
                entity = result.entity_type
                original = text[result.start:result.end]

                if entity == "PERSON":
                    # Mask: keep first char, replace rest with *
                    words = original.split()
                    masked = " ".join(
                        w[0] + "*" * (len(w) - 1) if len(w) > 1 else w
                        for w in words
                    )
                    operators[entity] = OperatorConfig(
                        "replace", {"new_value": masked}
                    )
                elif entity == "VN_CCCD":
                    masked = original[:3] + "*" * (len(original) - 3)
                    operators[entity] = OperatorConfig(
                        "replace", {"new_value": masked}
                    )
                elif entity == "VN_PHONE":
                    masked = original[:3] + "*" * (len(original) - 3)
                    operators[entity] = OperatorConfig(
                        "replace", {"new_value": masked}
                    )
                else:
                    operators[entity] = OperatorConfig(
                        "replace", {"new_value": "[REDACTED]"}
                    )
        elif strategy == "hash":
            operators = {
                "PERSON": OperatorConfig("replace",
                          {"new_value": hashlib.sha256(str(text).encode()).hexdigest()[:16]}),
                "EMAIL_ADDRESS": OperatorConfig("replace",
                                 {"new_value": hashlib.sha256(str(text).encode()).hexdigest()[:16]}),
                "VN_CCCD": OperatorConfig("replace",
                           {"new_value": hashlib.sha256(str(text).encode()).hexdigest()[:16]}),
                "VN_PHONE": OperatorConfig("replace",
                            {"new_value": hashlib.sha256(str(text).encode()).hexdigest()[:16]}),
            }

        anonymized = self.anonymizer.anonymize(
            text=str(text),
            analyzer_results=results,
            operators=operators
        )
        return anonymized.text

    def anonymize_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Anonymize entire DataFrame.
        - Text columns (ho_ten, dia_chi, email): use anonymize_text()
        - Columns cccd, so_dien_thoai: replace directly with fake data
        - Columns benh, ket_qua_xet_nghiem: KEEP UNCHANGED (needed for model training)
        - Column patient_id: KEEP UNCHANGED (pseudonym is safe enough)
        """
        df_anon = df.copy()

        # Text columns: anonymize using the NLP pipeline
        text_pii_columns = ["ho_ten", "dia_chi", "email"]
        for col in text_pii_columns:
            if col in df_anon.columns:
                df_anon[col] = df_anon[col].apply(
                    lambda x: self.anonymize_text(str(x), strategy="replace")
                )

        # Direct-replace columns: generate fresh fake values
        direct_pii_columns = ["cccd", "so_dien_thoai"]
        for col in direct_pii_columns:
            if col in df_anon.columns:
                df_anon[col] = df_anon[col].apply(lambda _: self._fake_direct_value(col))

        # bac_si_phu_trach also contains PII (person names) — anonymize it too
        if "bac_si_phu_trach" in df_anon.columns:
            df_anon["bac_si_phu_trach"] = df_anon["bac_si_phu_trach"].apply(
                lambda x: fake.name()
            )

        return df_anon

    @staticmethod
    def _fake_direct_value(column: str) -> str:
        """Generate a fake value for direct-replace columns."""
        if column == "cccd":
            return str(fake.random_number(digits=12)).zfill(12)
        elif column == "so_dien_thoai":
            return fake.phone_number()
        return str(fake.random_number(digits=12))

    def calculate_detection_rate(self,
                                  original_df: pd.DataFrame,
                                  pii_columns: list) -> float:
        """
        Calculate % of PII successfully detected.
        Target: > 95%

        Logic: for each cell in pii_columns,
               check if detect_pii() finds at least 1 entity.
        """
        total = 0
        detected = 0

        for col in pii_columns:
            for value in original_df[col].astype(str):
                total += 1
                results = detect_pii(value, self.analyzer)
                if len(results) > 0:
                    detected += 1

        return detected / total if total > 0 else 0.0
