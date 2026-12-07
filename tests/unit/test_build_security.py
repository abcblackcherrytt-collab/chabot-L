"""Container buildに一時認証情報を混入させないための回帰テスト。"""

import os
import subprocess
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_google_auth_credentials_are_excluded_from_git_and_docker() -> None:
    """GitHub Actionsが生成する認証JSONを追跡・COPY対象から除外すること。"""
    for filename in (".gitignore", ".dockerignore"):
        contents = (PROJECT_ROOT / filename).read_text(encoding="utf-8")
        assert "gha-creds-*.json" in contents


def test_cloud_run_deploy_continuation_passes_all_options_to_one_stubbed_call(
    tmp_path: Path,
) -> None:
    """Deploy stepの継続行を安全なstubで実行し、引数が1回に集約されること。"""
    workflow = (PROJECT_ROOT / ".github/workflows/deploy.yml").read_text(
        encoding="utf-8"
    )
    step_start = workflow.index("      - name: Deploy to Cloud Run\n")
    run_start = workflow.index("        run: |\n", step_start) + len("        run: |\n")
    env_start = workflow.index("        env:\n", run_start)
    script = "\n".join(
        line[10:] if line.startswith("          ") else line
        for line in workflow[run_start:env_start].splitlines()
    )
    script = script.replace(
        "${{ steps.build.outputs.image_uri }}", "asia-northeast1-docker.pkg.dev/test/chabot:sha"
    )

    stub_bin = tmp_path / "bin"
    stub_bin.mkdir()
    args_file = tmp_path / "gcloud-args.txt"
    calls_file = tmp_path / "gcloud-calls.txt"
    gcloud_stub = stub_bin / "gcloud"
    gcloud_stub.write_text(
        """#!/usr/bin/env bash
set -euo pipefail
if [[ "${1-}" == "run" && "${2-}" == "deploy" ]]; then
  printf 'deploy\\n' >> "$STUB_CALLS_FILE"
  printf '%s\\n' "$@" > "$STUB_ARGS_FILE"
  exit 0
fi
printf 'unexpected gcloud command: %s\\n' "$*" >&2
exit 1
""",
        encoding="utf-8",
    )
    gcloud_stub.chmod(0o700)

    environment = os.environ.copy()
    environment.update(
        {
            "PATH": f"{stub_bin}:{environment['PATH']}",
            "GITHUB_SHA": "1234567890abcdef",
            "GITHUB_RUN_NUMBER": "17",
            "REGION": "asia-northeast1",
            "PROJECT_ID": "test-project",
            "SERVICE_NAME": "test-service",
            "SERVICE_ACCOUNT": "test-service-account",
            "SERVICE_URL": "https://example.invalid",
            "LINE_TASKS_INVOKER_SERVICE_ACCOUNT": (
                "line-webhook-invoker@test-project.iam.gserviceaccount.com"
            ),
            "LINE_TASKS_INVOKER_SUBJECT": "123456789012345678901",
            "APP_ENV": "production",
            "STUB_ARGS_FILE": str(args_file),
            "STUB_CALLS_FILE": str(calls_file),
        }
    )

    result = subprocess.run(
        ["bash", "-euo", "pipefail", "-c", script],
        cwd=PROJECT_ROOT,
        env=environment,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert calls_file.read_text(encoding="utf-8").splitlines() == ["deploy"]
    args = args_file.read_text(encoding="utf-8").splitlines()
    assert "--timeout=300s" in args
    assert "--service-account=test-service-account" in args
    assert any(arg.startswith("--set-env-vars=") for arg in args)
    assert any(arg.startswith("--set-secrets=") for arg in args)


def test_cloud_tasks_uses_dedicated_invoker_without_self_token_creator() -> None:
    """Cloud Tasks呼び出しidentityを分離し、自己TokenCreator付与を戻さない。"""
    workflow = (PROJECT_ROOT / ".github/workflows/deploy.yml").read_text(
        encoding="utf-8"
    )

    assert (
        "LINE_TASKS_INVOKER_SERVICE_ACCOUNT: "
        "line-webhook-invoker@takahashi-451312.iam.gserviceaccount.com"
    ) in workflow
    assert "LINE_TASKS_INVOKER_SUBJECT: '100779174446637291070'" in workflow
    assert "roles/iam.serviceAccountTokenCreator" not in workflow
    assert "gcloud iam service-accounts add-iam-policy-binding" not in workflow
