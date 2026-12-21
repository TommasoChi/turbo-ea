"""Keep AREA's deployment defaults when adopting upstream packaging changes."""

import json
import re
import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
CHART = ROOT / "charts/turbo-ea"


def test_application_image_bases():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    stages = {name: image for image, name in re.findall(r"^FROM (\S+) AS (\S+)", dockerfile, re.M)}
    assert stages["drawio"] == "alpine/git:v2.56.1"
    assert stages["frontend"] == stages["nginx"] == "nginx:1.30.9-alpine"


def test_one_compatible_telemetry_constraint():
    project = tomllib.loads((ROOT / "backend/pyproject.toml").read_text(encoding="utf-8"))
    telemetry = [d for d in project["project"]["dependencies"] if d.startswith("opentelemetry-api")]
    assert telemetry == ["opentelemetry-api>=1.44.0,<1.46"]


def test_deployment_defaults():
    values = yaml.safe_load((CHART / "values.yaml").read_text(encoding="utf-8"))["mcp"]
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    service = compose["services"]["mcp-server"]
    assert values["enabled"] is False
    assert values["resources"]["limits"]["memory"] == "768Mi"
    assert values["resources"]["requests"]["memory"] == "128Mi"
    assert service["deploy"]["resources"]["limits"]["memory"] == "${MCP_MEMORY_LIMIT:-768M}"
    assert values["fileContent"]["enabled"] is False
    assert values["fileContent"]["maxCharsPerCall"] == 50000
    assert values["fileContent"]["maxImageBytes"] == 3145728
    example = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    assert "MCP_MEMORY_LIMIT=768M" in example
    for name, default in (
        ("MCP_FILE_CONTENT_ENABLED", "false"),
        ("MCP_MAX_FILE_CHARS_PER_CALL", "50000"),
        ("MCP_MAX_FILE_IMAGE_BYTES", "3145728"),
    ):
        assert service["environment"][name] == f"${{{name}:-{default}}}"
        assert f"#{name}={default}" in example or f"{name}={default}" in example


def test_file_content_is_opt_in():
    schema = json.loads((CHART / "values.schema.json").read_text(encoding="utf-8"))
    mcp = schema["properties"]["mcp"]["properties"]
    assert "fileContent" in mcp
    enabled = mcp["fileContent"]["properties"]["enabled"]
    assert enabled["type"] == "boolean"
    assert enabled["default"] is False
    template = (CHART / "templates/mcp-deployment.yaml").read_text(encoding="utf-8")
    # Upgrades that reuse older values may omit the entire fileContent map.
    assert "$fileContent := .Values.mcp.fileContent | default dict" in template
    for name, expression in (
        ("MCP_FILE_CONTENT_ENABLED", 'dig "enabled" false $fileContent | quote'),
        ("MCP_MAX_FILE_CHARS_PER_CALL", 'dig "maxCharsPerCall" 50000 $fileContent | int64 | quote'),
        ("MCP_MAX_FILE_IMAGE_BYTES", 'dig "maxImageBytes" 3145728 $fileContent | int64 | quote'),
    ):
        value = re.escape("{{ " + expression + " }}")
        assert re.search(rf"(?m)^ +- name: {name}\s+value: {value}$", template), name
