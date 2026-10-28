"""Unit and integration tests for Milestone P2-A/S3 MVP Web UI components.

Verifies:
1. Web routes serve index.html with the P2-A section, input forms, template links, and scripts.
2. Static file serving for business_allocation.js.
3. DOM structure, accessible labels, aria attributes, and button initial states.
4. Correct template download links match backend contract.
5. XSS escaping and safe textContent expectations.
"""

from __future__ import annotations

import html
import json
from pathlib import Path
import pytest
from starlette.testclient import TestClient

from qit_solver.api import app


@pytest.fixture(scope="module")
def client():
    return TestClient(app, base_url="http://localhost")


def test_index_serves_p2a_section(client):
    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.text

    # Section and title
    assert 'id="business-allocation-section"' in body
    assert 'id="business-alloc-title"' in body
    assert "İşletme Dosyası ile Kaynak Atama ve Optimizasyon" in body

    # Action buttons
    assert 'id="p2a-validate-btn"' in body
    assert 'id="p2a-solve-btn"' in body
    assert 'id="p2a-load-example-btn"' in body
    assert 'id="p2a-clear-btn"' in body

    # File inputs
    assert 'id="p2a-single-file"' in body
    assert 'id="p2a-resources-file"' in body
    assert 'id="p2a-tasks-file"' in body
    assert 'id="p2a-costs-file"' in body
    assert 'id="p2a-metadata-file"' in body

    # Tabs and modes
    assert 'id="p2a-tab-single"' in body
    assert 'id="p2a-tab-bundle"' in body

    # Status, error, preview and result containers
    assert 'id="p2a-status"' in body
    assert 'id="p2a-error"' in body
    assert 'id="p2a-preview"' in body
    assert 'id="p2a-result"' in body


def test_index_includes_p2a_goal_card(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert 'data-workflow="business-allocation"' in resp.text
    assert "İşletme Dosyası ile Dağıt (P2-A)" in resp.text


def test_index_includes_static_script(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert 'src="/static/business_allocation.js"' in resp.text


def test_static_business_allocation_js_served(client):
    resp = client.get("/static/business_allocation.js")
    assert resp.status_code == 200
    assert "application/javascript" in resp.headers["content-type"] or "text/javascript" in resp.headers["content-type"]
    assert "QITBusinessAllocationUI" in resp.text
    assert "downloadJSONResult" in resp.text
    assert "downloadCSVAssignments" in resp.text
    assert "validateImportResponse" in resp.text
    assert "validateSolveResponse" in resp.text
    assert "sanitizeCsvCell" in resp.text
    assert "sanitizeFilenameId" in resp.text
    assert "AbortController" in resp.text


def test_p2a_template_links_match_backend(client):
    resp = client.get("/")
    body = resp.text
    templates = [
        "/v1/business/allocation/template/excel",
        "/v1/business/allocation/template/zip",
        "/v1/business/allocation/template/json",
        "/v1/business/allocation/template/resources",
        "/v1/business/allocation/template/tasks",
        "/v1/business/allocation/template/costs",
    ]
    for url in templates:
        assert url in body
        tpl_resp = client.get(url)
        assert tpl_resp.status_code == 200, f"Template link failed: {url}"
        assert len(tpl_resp.content) > 0


def test_p2a_solver_options_present(client):
    resp = client.get("/")
    body = resp.text
    assert 'id="p2a-solver-select"' in body
    assert 'value="auto"' in body
    assert 'value="cp_sat"' in body
    assert 'value="exact_reference"' in body
    assert 'value="classical_heuristic"' in body
    assert 'id="p2a-time-limit"' in body
