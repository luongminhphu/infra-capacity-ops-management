"""k8s manifests: every pod's DB pool together, at the HPA ceiling and during a rollout, stays under PostgreSQL's
max_connections (a pod past it gets "too many clients" instead of a 503 it can retry)."""
import pathlib
import re

K8S = pathlib.Path(__file__).resolve().parents[2] / "k8s"


def _num(text: str, pattern: str) -> int:
    m = re.search(pattern, text)
    assert m, pattern
    return int(m.group(1))


def test_db_connection_budget_fits_max_connections():
    cm = (K8S / "01-configmap.yaml").read_text()
    worker = (K8S / "06-worker.yaml").read_text()
    web_pool = _num(cm, r'DB_POOL_SIZE: "(\d+)"') + _num(cm, r'DB_MAX_OVERFLOW: "(\d+)"')
    worker_pool = (_num(worker, r'name: DB_POOL_SIZE, value: "(\d+)"') + _num(worker, r'name: DB_MAX_OVERFLOW, value: "(\d+)"'))
    max_web = _num((K8S / "07-hpa.yaml").read_text(), r"maxReplicas: (\d+)")
    max_conn = _num((K8S / "03-postgres.yaml").read_text(), r"max_connections=(\d+)")
    assert "replicas:" not in re.sub(r"#.*", "", (K8S / "04-app.yaml").read_text())   # the HPA owns the count
    # +1 web pod (maxSurge) and a second worker while either rolls out; 3 superuser slots + 10 for psql / backups
    assert (max_web + 1) * web_pool + 2 * worker_pool <= max_conn - 13
