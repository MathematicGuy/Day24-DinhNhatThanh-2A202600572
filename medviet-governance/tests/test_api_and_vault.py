# tests/test_api_and_vault.py
import pytest
import os, sys
from fastapi.testclient import TestClient

root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, root_dir)

from src.api.main import app
from src.encryption.vault import SimpleVault
from src.quality.validation import validate_anonymized_data
from src.pii.anonymizer import MedVietAnonymizer
import pandas as pd

client = TestClient(app)


class TestFastAPIRBAC:

    def test_health(self):
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "service": "MedViet Data API"}

    def test_get_raw_patients_admin(self):
        # Alice is admin
        response = client.get("/api/patients/raw", headers={"Authorization": "Bearer token-alice"})
        assert response.status_code == 200
        assert "data" in response.json()
        assert len(response.json()["data"]) <= 10

    def test_get_raw_patients_ml_engineer_denied(self):
        # Bob is ml_engineer, should be forbidden (403) from raw data
        response = client.get("/api/patients/raw", headers={"Authorization": "Bearer token-bob"})
        assert response.status_code == 403

    def test_get_anonymized_patients_ml_engineer(self):
        # Bob is ml_engineer, should be allowed to read anonymized training data
        response = client.get("/api/patients/anonymized", headers={"Authorization": "Bearer token-bob"})
        assert response.status_code == 200
        assert "data" in response.json()

    def test_get_aggregated_metrics_data_analyst(self):
        # Carol is data_analyst, should be allowed to read aggregated metrics
        response = client.get("/api/metrics/aggregated", headers={"Authorization": "Bearer token-carol"})
        assert response.status_code == 200
        assert "total_patients" in response.json()

    def test_delete_patient_ml_engineer_denied(self):
        # Bob cannot delete patient data
        response = client.delete("/api/patients/patient-123", headers={"Authorization": "Bearer token-bob"})
        assert response.status_code == 403

    def test_delete_patient_admin_allowed(self):
        # Alice can delete patient data
        response = client.delete("/api/patients/patient-123", headers={"Authorization": "Bearer token-alice"})
        assert response.status_code == 200
        assert "deleted_by" in response.json()


class TestEncryptionVault:

    def test_vault_round_trip(self):
        vault = SimpleVault()
        original = "Patient ID: 9999-CCCD: 098765432101"
        encrypted = vault.encrypt_data(original)
        assert "encrypted_dek" in encrypted
        assert "ciphertext" in encrypted
        
        decrypted = vault.decrypt_data(encrypted)
        assert decrypted == original

    def test_encrypt_column(self):
        vault = SimpleVault()
        df = pd.DataFrame({"secret_col": ["secret1", "secret2"]})
        df_enc = vault.encrypt_column(df, "secret_col")
        assert df_enc["secret_col"].iloc[0] != "secret1"
        assert "encrypted_dek" in df_enc["secret_col"].iloc[0]


class TestValidation:

    def test_data_validation(self):
        # Let's save a clean anonymized df and validate it
        df_raw = pd.read_csv("data/raw/patients_raw.csv")
        anonymizer = MedVietAnonymizer()
        df_anon = anonymizer.anonymize_dataframe(df_raw)
        
        # Save to temp file
        temp_path = "data/processed/patients_anonymized_temp.csv"
        os.makedirs(os.path.dirname(temp_path), exist_ok=True)
        df_anon.to_csv(temp_path, index=False)
        
        try:
            results = validate_anonymized_data(temp_path)
            assert results["success"] is True, f"Validation failed: {results['failed_checks']}"
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
