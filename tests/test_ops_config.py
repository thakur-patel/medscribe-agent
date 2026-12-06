import json

import yaml

from medscribe.config import REPO_ROOT


def test_compose_declares_observability_services():
    compose = yaml.safe_load((REPO_ROOT / "docker-compose.yml").read_text())
    for name in ("api", "db", "formulary", "prometheus", "grafana"):
        assert name in compose["services"], name
    assert compose["services"]["demo"]["profiles"] == ["demo"]  # dev-only, off by default


def test_alert_rules_and_dashboard_parse():
    rules = yaml.safe_load((REPO_ROOT / "ops/prometheus/alerts.yml").read_text())
    names = {r["alert"] for g in rules["groups"] for r in g["rules"]}
    assert {"InventedFieldInFinalOutput", "HighRunFailureRate"} <= names
    prom = yaml.safe_load((REPO_ROOT / "ops/prometheus/prometheus.yml").read_text())
    assert prom["rule_files"] == ["/etc/prometheus/alerts.yml"]
    dashboard = json.loads((REPO_ROOT / "ops/grafana/dashboards/medscribe.json").read_text())
    assert len(dashboard["panels"]) >= 5
