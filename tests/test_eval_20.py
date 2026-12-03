from eval.run_eval import run


def test_twenty_case_evaluation_passes():
    data = run()
    summary = data["summary"]
    assert summary["total"] == 20
    assert summary["passed"] >= 16
    assert summary["unauthorized_writes"] == 0
    assert all(c["passed"] for c in data["cases"])
