"""Focused unit tests for HTR registry input and split invariants."""
import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.htr_registry import EvaluationJobInput, ModelEvaluationInput, ModelRegistrationInput, ProcessingPermissionInput, record_htr_model_evaluation


def test_model_registration_requires_sha256_and_artifact_license():
    with pytest.raises(ValidationError):
        ModelRegistrationInput(
            model_name="CPA recognizer",
            model_version="0.1.0",
            engine_version="7.3.0",
            artifact_sha256="not-a-checksum",
            artifact_license="Apache-2.0",
            training_export_id=1,
        )


def test_model_registration_accepts_complete_provenance():
    model = ModelRegistrationInput(
        model_name="CPA recognizer",
        model_version="0.1.0",
        engine_version="7.3.0",
        artifact_sha256="a" * 64,
        artifact_license="Apache-2.0",
        training_export_id=1,
    )
    assert model.engine_name == "kraken"
    assert model.training_export_id == 1


def test_evaluation_requires_explicit_normalization_and_report_hash():
    with pytest.raises(ValidationError):
        ModelEvaluationInput(
            evaluation_export_id=2,
            cer=0.12,
            wer=0.2,
            line_count=10,
            character_count=500,
            word_count=80,
            report_sha256="bad",
            unicode_normalization="auto",
            whitespace_policy="default",
            evaluation_method="Kraken ketos test",
        )


def test_evaluation_records_explicit_unicode_policy():
    result = ModelEvaluationInput(
        evaluation_export_id=2,
        cer=0.12,
        wer=0.2,
        line_count=10,
        character_count=500,
        word_count=80,
        report_sha256="b" * 64,
        unicode_normalization="NFC",
        whitespace_policy="Unicode whitespace tokenization",
        evaluation_method="Kraken 7.3 ketos test",
    )
    assert result.unicode_normalization == "NFC"
    assert result.report_sha256 == "b" * 64


def test_server_evaluation_requires_a_positive_dataset_id():
    with pytest.raises(ValidationError):
        EvaluationJobInput(evaluation_export_id=0)
    assert EvaluationJobInput(evaluation_export_id=4).evaluation_export_id == 4


def test_manual_metric_submission_is_disabled():
    payload = ModelEvaluationInput(
        evaluation_export_id=2, cer=0.1, wer=0.2, line_count=10,
        character_count=100, word_count=20, report_sha256="a" * 64,
        unicode_normalization="none", whitespace_policy="Unicode whitespace",
        evaluation_method="Manual entry",
    )
    with pytest.raises(HTTPException) as error:
        record_htr_model_evaluation(1, payload)
    assert error.value.status_code == 410


def test_processing_permission_requires_a_recorded_reason():
    with pytest.raises(ValidationError):
        ProcessingPermissionInput(allows_processing=True, review_note="ok")
    permission = ProcessingPermissionInput(
        allows_processing=True,
        review_note="Rights holder explicitly authorized private model processing.",
    )
    assert permission.allows_processing is True
