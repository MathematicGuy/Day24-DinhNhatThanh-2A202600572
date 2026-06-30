# src/api/main.py
from fastapi import FastAPI, Depends, HTTPException
from fastapi.responses import JSONResponse
import pandas as pd
from src.access.rbac import get_current_user, require_permission
from src.pii.anonymizer import MedVietAnonymizer

app = FastAPI(title="MedViet Data API", version="1.0.0")
anonymizer = MedVietAnonymizer()

# --- ENDPOINT 1 ---
@app.get("/api/patients/raw")
@require_permission(resource="patient_data", action="read")
async def get_raw_patients(
    current_user: dict = Depends(get_current_user)
):
    """
    Return raw patient data (admin only).
    Load from data/raw/patients_raw.csv
    Return first 10 records as JSON.
    """
    df = pd.read_csv("data/raw/patients_raw.csv")
    data = df.head(10).to_dict(orient="records")
    return {"data": data, "count": len(data)}

# --- ENDPOINT 2 ---
@app.get("/api/patients/anonymized")
@require_permission(resource="training_data", action="read")
async def get_anonymized_patients(
    current_user: dict = Depends(get_current_user)
):
    """
    Return anonymized data (ml_engineer and admin only).
    Load raw data → anonymize → return as JSON.
    """
    df = pd.read_csv("data/raw/patients_raw.csv")
    df_anon = anonymizer.anonymize_dataframe(df)
    data = df_anon.to_dict(orient="records")
    return {"data": data, "count": len(data)}

# --- ENDPOINT 3 ---
@app.get("/api/metrics/aggregated")
@require_permission(resource="aggregated_metrics", action="read")
async def get_aggregated_metrics(
    current_user: dict = Depends(get_current_user)
):
    """
    Return aggregated metrics (data_analyst, ml_engineer, admin).
    Example: patient count by disease (no PII).
    """
    df = pd.read_csv("data/raw/patients_raw.csv")

    # Aggregate by disease type
    by_disease = df.groupby("benh").size().reset_index(name="count")
    by_disease = by_disease.to_dict(orient="records")

    # Aggregate by examination result ranges
    df["result_range"] = pd.cut(
        df["ket_qua_xet_nghiem"],
        bins=[0, 5, 8, 12],
        labels=["normal", "warning", "critical"]
    )
    by_result = df["result_range"].value_counts().to_dict()

    return {
        "total_patients": len(df),
        "by_disease": by_disease,
        "by_result_range": {str(k): int(v) for k, v in by_result.items()},
    }

# --- ENDPOINT 4 ---
@app.delete("/api/patients/{patient_id}")
@require_permission(resource="patient_data", action="delete")
async def delete_patient(
    patient_id: str,
    current_user: dict = Depends(get_current_user)
):
    """
    Only admin can delete. Other roles receive 403.
    """
    # The RBAC decorator already handles permission checks.
    # If this endpoint is reached, the user has admin privileges.
    return {
        "message": f"Patient {patient_id} deleted successfully",
        "deleted_by": current_user["username"]
    }

@app.get("/health")
async def health():
    return {"status": "ok", "service": "MedViet Data API"}
