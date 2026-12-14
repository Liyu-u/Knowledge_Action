import os,time
from copy import deepcopy
from uuid import uuid4
_MODEL_CONFIG={}
from demo.scenarios import get_scenario, list_scenarios  # noqa: E402
from integration.adapters import intent, strategy, tracecoder  # noqa: E402
from integration.adapters import perception as perception_adapter  # noqa: E402
from integration.adapters.executor import ExecutorAdapter  # noqa: E402
from integration.pipeline import run_pipeline  # noqa: E402
from integration.acceptance_metrics import compute_metrics  # noqa: E402
from modules.evaluator.tracecoder.experience import ExperienceStore  # noqa: E402
from modules.executor.mock_backend import MockBackend  # noqa: E402


class _DemoStrategyAdapter:
    """Use B's local strategy while removing recovery for the D-repair demo."""

    def run(self, task: dict) -> dict:
        output = deepcopy(strategy.run(task))
        for step in output.get("steps", []):
            step.pop("on_failure", None)
        output["mode"] = "tracecoder_demo_baseline"
        output["message"] = "TraceCoder 修复演示：故意移除动作级恢复，等待 D 生成 patch"
        return output

    def health(self) -> dict:
        return strategy.health()


class _IsolatedTraceCoderAdapter:
    """Keep each browser run independent from the process-level HLLM memory."""

    def run(self, input_json: dict) -> dict:
        return tracecoder.run(
            input_json,
            experience_store=ExperienceStore(),
        )

    def health(self) -> dict:
        return tracecoder.health()


def _safe_health(adapter: object) -> dict:
    """Normalize adapter health without allowing one module to hide failures."""
    try:
        value = adapter.health()
        if isinstance(value, dict):
            normalized = dict(value)
            # Adapters historically used either {status: ...} or
            # {healthy: ...}; expose one stable aggregate field to the UI.
            normalized.setdefault(
                "status",
                "ok" if normalized.get("healthy", True) is not False else "degraded",
            )
            return normalized
        return {
            "healthy": False,
            "status": "degraded",
            "message": "health() did not return an object",
        }
    except Exception as exc:  # pragma: no cover - defensive HTTP boundary
        return {
            "healthy": False,
            "status": "degraded",
            "message": f"health check failed: {type(exc).__name__}: {exc}",
        }


def _is_healthy(value: dict) -> bool:
    if "healthy" in value:
        return bool(value["healthy"])
    return value.get("status") in {"ok", "healthy"}


def _acceptance_summary(
    scenario: dict,
    result: dict,
    instruction: str | None = None,
) -> dict:
    """Compare the scenario expectation with the actual pipeline result."""

    expected = scenario.get("expected")
    # A workcell can expose several preset commands with different expected
    # outcomes. Compare the command currently being run, not the default
    # outcome of the containing scene.
    for command in scenario.get("commands", []):
        if instruction and command.get("instruction") == instruction:
            expected = command.get("expected", expected)
            break
    actual = result.get("status")
    return {
        "expected_status": expected,
        "actual_status": actual,
        "passed": expected == actual,
        "message": "实际结果符合场景预期" if expected == actual else "实际结果与场景预期不一致",
    }


def _run_demo(payload: dict) -> dict:
    scene_id = payload.get("scene_id", "stacking_cubes")
    instruction = str(payload.get("instruction") or "").strip()
    configured_engine = "llm" if _MODEL_CONFIG.get("modules", {}).get("A", {}).get("mode") == "smart" else "rule"
    engine = str(payload.get("engine") or configured_engine).strip().lower()
    if engine not in {"rule", "hybrid", "llm"}:
        engine = "rule"
    if not instruction:
        raise ValueError("instruction 不能为空")
    request_id = str(payload.get("request_id") or f"demo-{uuid4().hex}")

    scenario = get_scenario(scene_id)
    scene = scenario["scene"]
    # Keep the actual perception adapter in the loop for the canonical scene;
    # custom demo fixtures enter at the same perception.v1 boundary.
    if scene_id in {"stacking_cubes", "sorting_workcell"}:
        scene = perception_adapter.run({"scene_id": scene_id, "backend": "mock"})
    backend = MockBackend.from_perception(
        scene,
        failures=scenario.get("executor_failures"),
    )
    strategy_adapter = (
        _DemoStrategyAdapter()
        if scenario.get("tracecoder_repair")
        else strategy
    )
    adapters = {
        "intent": intent,
        "strategy": strategy_adapter,
        "executor": ExecutorAdapter(backend),
        "tracecoder": _IsolatedTraceCoderAdapter(),
    }

    started = time.perf_counter()
    result = run_pipeline(
        scene,
        instruction,
        adapters,
        engine=engine,
        request_id=request_id,
    )
    elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
    backend_snapshot = backend.snapshot()
    # Keep the snapshot both beside and inside the result for callers that
    # consume the pipeline object directly rather than the HTTP envelope.
    result["backend_snapshot"] = backend_snapshot
    scenario_summary = {
        "id": scene_id,
        **{key: value for key, value in scenario.items() if key != "scene"},
    }
    acceptance = _acceptance_summary(scenario, result, instruction)
    metrics = compute_metrics([{
        "expected": {"pipeline_status": acceptance["expected_status"]},
        "actual": result,
    }])
    return {
        "ok": True,
        "server_mode": "real-adapters-with-mock-executor",
        "request_id": request_id,
        "elapsed_ms": elapsed_ms,
        "scenario": scenario_summary,
        "scene": scene,
        "result": result,
        "backend_snapshot": backend_snapshot,
        "acceptance": acceptance,
        "metrics": metrics,
    }



