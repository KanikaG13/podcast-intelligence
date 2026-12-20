
from datetime import datetime, timezone
from pathlib import Path

import pyarrow.parquet as pq

BASE_DIR = Path(__file__).resolve().parent.parent

LAYER_PATHS = {
    "bronze": BASE_DIR / "data" / "bronze",
    "silver": BASE_DIR / "data" / "silver",
    "gold": BASE_DIR / "data" / "gold",
}

AIRFLOW_DAGS = BASE_DIR / "airflow" / "dags"
AIRFLOW_LOGS = BASE_DIR / "airflow" / "logs"


def inspect_dataset(path: Path) -> dict:
    parquet_files = sorted(path.rglob("*.parquet")) if path.exists() else []

    row_count = 0
    empty_files = 0
    errors = []
    latest_mtime = None
    columns = []

    for file_path in parquet_files:
        try:
            metadata = pq.read_metadata(file_path)
            row_count += metadata.num_rows

            if metadata.num_rows == 0:
                empty_files += 1

            if not columns and metadata.num_rows > 0:
                columns = pq.read_schema(file_path).names

            modified = file_path.stat().st_mtime
            latest_mtime = (
                modified if latest_mtime is None
                else max(latest_mtime, modified)
            )
        except Exception as exc:
            errors.append({
                "file": str(file_path.relative_to(BASE_DIR)),
                "error": str(exc),
            })

    freshness = None
    if latest_mtime is not None:
        freshness = datetime.fromtimestamp(
            latest_mtime, timezone.utc
        ).isoformat()

    return {
        "name": path.name,
        "path": str(path.relative_to(BASE_DIR)),
        "exists": path.exists(),
        "parquet_files": len(parquet_files),
        "rows": row_count,
        "empty_files": empty_files,
        "columns": columns,
        "latest_modified_utc": freshness,
        "errors": errors,
        "status": (
            "error" if errors
            else "available" if parquet_files
            else "missing"
        ),
    }


def get_pipeline_data() -> dict:
    layers = {}

    for layer_name, layer_path in LAYER_PATHS.items():
        datasets = []

        if layer_path.exists():
            for dataset_path in sorted(layer_path.iterdir()):
                if dataset_path.is_dir():
                    datasets.append(inspect_dataset(dataset_path))

        layers[layer_name] = {
            "path": str(layer_path.relative_to(BASE_DIR)),
            "dataset_count": len(datasets),
            "dataset_rows": sum(d["rows"] for d in datasets),
            "datasets": datasets,
        }

    dag_files = sorted(AIRFLOW_DAGS.glob("*.py")) if AIRFLOW_DAGS.exists() else []
    log_dirs = (
        sorted(p.name for p in AIRFLOW_LOGS.iterdir() if p.is_dir())
        if AIRFLOW_LOGS.exists()
        else []
    )

    airflow = {
        "dags_directory_exists": AIRFLOW_DAGS.exists(),
        "dag_files": [
            {
                "name": file.name,
                "modified_utc": datetime.fromtimestamp(
                    file.stat().st_mtime, timezone.utc
                ).isoformat(),
            }
            for file in dag_files
        ],
        "log_directory_exists": AIRFLOW_LOGS.exists(),
        "log_directories": log_dirs,
    }

    dataset_count = sum(layer["dataset_count"] for layer in layers.values())
    error_count = sum(
        len(dataset["errors"])
        for layer in layers.values()
        for dataset in layer["datasets"]
    )

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "layers_found": sum(
                1 for layer in layers.values()
                if (BASE_DIR / layer["path"]).exists()
            ),
            "datasets_found": dataset_count,
            "parquet_rows_across_layers": sum(
                layer["dataset_rows"] for layer in layers.values()
            ),
            "parquet_read_errors": error_count,
        },
        "layers": layers,
        "airflow": airflow,
        "airflow_runs": get_airflow_dag_runs(),
        "note": (
            "Parquet row totals are reported separately by layer. "
            "Summing across layers counts the same logical data more than once."
        ),
    }


def _read_local_env() -> dict:
    """Read project .env values without printing secrets."""
    env_path = BASE_DIR / ".env"
    values = {}

    if not env_path.exists():
        return values

    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")

    return values


def get_airflow_dag_runs() -> dict:
    """Fetch real Airflow DAG run history using a JWT token."""
    import json
    import os
    from urllib.error import HTTPError, URLError
    from urllib.parse import urlencode
    from urllib.request import Request, urlopen

    env = _read_local_env()
    base_url = (
        os.getenv("AIRFLOW_API_URL")
        or env.get("AIRFLOW_API_URL")
        or "http://127.0.0.1:8080"
    ).rstrip("/")
    username = os.getenv("AIRFLOW_USERNAME") or env.get("AIRFLOW_USERNAME", "")
    password = os.getenv("AIRFLOW_PASSWORD") or env.get("AIRFLOW_PASSWORD", "")

    if not username or not password:
        return {
            "status": "not_configured",
            "message": "Airflow API credentials are not configured.",
            "dags": [],
        }

    try:
        token_request = Request(
            f"{base_url}/auth/token",
            data=json.dumps({
                "username": username,
                "password": password,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with urlopen(token_request, timeout=10) as response:
            token_data = json.load(response)

        token = token_data.get("access_token")
        if not token:
            return {
                "status": "authentication_error",
                "message": "Airflow did not return an access token.",
                "dags": [],
            }

        dag_ids = [
            "podcast_intelligence_pipeline",
            "podcast_intelligence_test",
        ]
        results = []

        for dag_id in dag_ids:
            query = urlencode({"limit": 10, "order_by": "-start_date"})
            request = Request(
                f"{base_url}/api/v2/dags/{dag_id}/dagRuns?{query}",
                headers={"Authorization": f"Bearer {token}"},
            )

            with urlopen(request, timeout=10) as response:
                payload = json.load(response)

            runs = payload.get("dag_runs", [])
            runs.sort(
                key=lambda run: run.get("start_date") or "",
                reverse=True,
            )

            results.append({
                "dag_id": dag_id,
                "status": "available",
                "latest_run": runs[0] if runs else None,
                "last_successful_run": next(
                    (run for run in runs if run.get("state") == "success"),
                    None,
                ),
                "runs": runs,
            })

        return {
            "status": "available",
            "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
            "dags": results,
        }

    except HTTPError as exc:
        return {
            "status": "authentication_error" if exc.code in (401, 403) else "api_error",
            "message": f"Airflow API returned HTTP {exc.code}.",
            "dags": [],
        }
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        return {
            "status": "unavailable",
            "message": f"Could not retrieve Airflow run history: {type(exc).__name__}.",
            "dags": [],
        }
