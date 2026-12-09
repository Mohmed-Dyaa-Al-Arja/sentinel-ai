from zap.zap_client import ZapClient


def test_openapi_passive_scan_imports_spec_without_active_scan(monkeypatch):
    calls = []
    def fake_get(self, path, **params):
        calls.append((path, params))
        if path.endswith("/action/importUrl/"): return {"Result": "OK"}
        if path.endswith("/action/scan/"): return {"scan": "1"}
        if path.endswith("/view/status/"): return {"status": "100"}
        if path.endswith("/view/recordsToScan/"): return {"recordsToScan": "0"}
        if path.endswith("/view/alerts/"): return {"alerts": []}
        raise AssertionError(path)
    monkeypatch.setattr(ZapClient, "_get", fake_get)
    result = ZapClient().scan_openapi_passive("http://127.0.0.1:8000", "http://localhost:8000/openapi.json", max_seconds=1)
    assert result == []
    paths = [p for p, _ in calls]
    assert any("openapi/action/importUrl" in p for p in paths)
    assert any("spider/action/scan" in p for p in paths)
    assert not any("ascan/action/scan" in p for p in paths)
