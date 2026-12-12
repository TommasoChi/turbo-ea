"""The TurboLens analysis enums format as their stored value."""

from app.api.v1.turbolens import AnalysisStatus, AnalysisType


def test_analysis_enums_format_as_their_value() -> None:
    assert str(AnalysisType.COMPLIANCE) == "compliance"
    assert f"{AnalysisStatus.RUNNING}" == "running"
    assert AnalysisType.COMPLIANCE == "compliance"
