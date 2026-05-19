from __future__ import annotations

from src.azure_devops_client import AzureDevOpsClient
from src.json_loader import load_json_file
from tests.conftest import SAMPLE_RELEASE


class FakeResponse:
    def __init__(self, status_code=201, json_data=None, text="", content=b"{}"):
        self.status_code = status_code
        self._json_data = json_data or {}
        self.text = text
        self.content = content

    def json(self):
        return self._json_data


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append({"url": url, "kwargs": kwargs})
        return self.response


def test_create_release_definition_dry_run_does_not_call_api():
    definition = load_json_file(SAMPLE_RELEASE)
    session = FakeSession(FakeResponse())
    client = AzureDevOpsClient(organization="org", project="proj", pat="secret", session=session)

    result = client.create_release_definition(definition, dry_run=True)

    assert result["status"] == "dry-run"
    assert session.calls == []


def test_create_release_definition_uses_mock_request():
    definition = load_json_file(SAMPLE_RELEASE)
    session = FakeSession(
        FakeResponse(
            status_code=201,
            json_data={"id": 321, "name": "Created Release", "url": "https://example.test/321"},
        )
    )
    client = AzureDevOpsClient(
        organization="org",
        project="proj",
        pat="secret-pat",
        session=session,
    )

    result = client.create_release_definition(definition, dry_run=False)

    assert result["status"] == "created"
    assert result["created_definition_id"] == 321
    assert result["name"] == "Created Release"
    payload = session.calls[0]["kwargs"]["json"]
    assert "id" not in payload
    assert "revision" not in payload
    assert payload["environments"][0]["preDeployApprovals"]["approvals"][0]["id"] == 0


def test_create_release_definition_sanitizes_pat_from_errors():
    definition = load_json_file(SAMPLE_RELEASE)
    session = FakeSession(
        FakeResponse(status_code=401, text="bad token secret-pat", content=b"bad")
    )
    client = AzureDevOpsClient(
        organization="org",
        project="proj",
        pat="secret-pat",
        session=session,
    )

    result = client.create_release_definition(definition, dry_run=False)

    assert result["status"] == "failed"
    assert "secret-pat" not in result["message"]
    assert "[REDACTED]" in result["message"]
