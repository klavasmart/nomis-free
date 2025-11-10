"""
Evaluator: run simple evaluation of generated artifacts in a sandbox.
- If docker is available, runs tests inside nomis_sandbox image (if present) or python:3.11
- Fallback: runs pytest locally (may be unsafe)
"""

import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any


def _docker_image():
    # prefer nomis_sandbox if present
    try:
        out = subprocess.run(
            ["docker", "images", "-q", "nomis_sandbox:20250829"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if out.stdout.strip():
            return "nomis_sandbox:20250829"
    except Exception:
        pass
    return "python:3.11-slim"


def _run_in_docker(workdir: Path, timeout: int = 60, image: str = None) -> tuple[int, str, str]:
    image = image or _docker_image()
    cmd = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--cpus=1.0",
        "--memory=2g",
        "--pids-limit=128",
        "--security-opt=no-new-privileges",
        "--cap-drop=ALL",
        "-v",
        f"{str(workdir)}:/work",
        "-w",
        "/work",
        image,
        "bash",
        "-lc",
        "pytest -q || true",
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def _run_locally(workdir: Path, timeout: int = 30) -> tuple[int, str, str]:
    cmd = ["pytest", "-q"]
    p = subprocess.run(cmd, cwd=str(workdir),
                       capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def evaluate_artifact(
    artifact_files: dict[str, str], run_in_docker: bool = True, timeout: int = 60
) -> dict[str, Any]:
    """
    artifact_files: dict path -> content
    returns dict: {score, result, details}
    """
    tmp = Path(tempfile.mkdtemp(prefix="ark_eval_"))
    try:
        for p, cont in artifact_files.items():
            fp = tmp / p
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text(cont, encoding="utf-8")
        # optional lint
        lint_ok = False
        try:
            subprocess.run(
                ["flake8", "."], cwd=str(tmp), capture_output=True, text=True, timeout=20
            )
            lint_ok = True
        except Exception:
            lint_ok = False

        start = time.time()
        if run_in_docker and shutil.which("docker"):
            code, out, err = _run_in_docker(tmp, timeout=timeout)
        else:
            code, out, err = _run_locally(tmp, timeout=timeout)
        elapsed = time.time() - start
        tests_passed = (code == 0) and ("failed" not in out.lower())
        score = 0.0
        if tests_passed:
            score += 0.6
        if lint_ok:
            score += 0.15
        if code == 0:
            score += 0.15
        result = "success" if score >= 0.8 else (
            "partial" if score >= 0.5 else "failure")
        return {
            "score": round(score, 3),
            "result": result,
            "tests_out": out,
            "tests_err": err,
            "elapsed": elapsed,
        }
    finally:
        try:
            shutil.rmtree(str(tmp))
        except Exception:
            pass
