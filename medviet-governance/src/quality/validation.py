# src/quality/validation.py
import pandas as pd


def validate_anonymized_data(filepath: str) -> dict:
    """
    Validate anonymized data.
    Returns dict: {"success": bool, "failed_checks": list, "stats": dict}
    """
    df = pd.read_csv(filepath)
    results = {
        "success": True,
        "failed_checks": [],
        "stats": {
            "total_rows": len(df),
            "columns": list(df.columns)
        }
    }

    # Check 1: No original CCCD as pure numbers
    # (after anonymization, cccd must be fake or masked)
    original_df = pd.read_csv("data/raw/patients_raw.csv")
    if "cccd" in df.columns and "cccd" in original_df.columns:
        original_cccds = set(original_df["cccd"].astype(str))
        anonymized_cccds = set(df["cccd"].astype(str))
        overlap = original_cccds & anonymized_cccds
        if overlap:
            results["success"] = False
            results["failed_checks"].append(
                f"Found {len(overlap)} original CCCD values still in anonymized data"
            )

    # Check 2: No null values in critical columns
    critical_columns = ["patient_id", "benh", "ket_qua_xet_nghiem"]
    for col in critical_columns:
        if col in df.columns:
            null_count = df[col].isnull().sum()
            if null_count > 0:
                results["success"] = False
                results["failed_checks"].append(
                    f"Column '{col}' has {null_count} null values"
                )

    # Check 3: Row count must equal original
    if len(df) != len(original_df):
        results["success"] = False
        results["failed_checks"].append(
            f"Row count mismatch: anonymized={len(df)}, original={len(original_df)}"
        )

    # Check 4: Non-PII columns must be unchanged
    non_pii_columns = ["benh", "ket_qua_xet_nghiem"]
    for col in non_pii_columns:
        if col in df.columns and col in original_df.columns:
            if not df[col].equals(original_df[col]):
                results["success"] = False
                results["failed_checks"].append(
                    f"Non-PII column '{col}' was modified during anonymization"
                )

    return results
