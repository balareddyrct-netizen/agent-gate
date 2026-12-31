"""FastAPI routes for versioned eval datasets and A/B prompt/model comparison."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from agentgate.datasets import VariantSpec, compare_dataset_variants
from agentgate.ui.middleware import read_json_object, require_auth
from agentgate.ui.state import ALLOWED_DEMO_PYTHON_TARGETS, UIState


def build_datasets_router(state: UIState) -> APIRouter:
    router = APIRouter()

    @router.get("/api/datasets", response_model=None)
    def list_datasets(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        return {"datasets": state._datasets.list_datasets()}

    @router.post("/api/datasets", response_model=None)
    async def save_dataset(request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        ds = state._datasets.save_dataset(payload)
        return dict(ds.model_dump(mode="json"))

    @router.get("/api/datasets/{dataset_id}", response_model=None)
    def get_dataset(dataset_id: str, request: Request) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        ds = state._datasets.get_dataset(dataset_id)
        return dict(ds.model_dump(mode="json"))

    @router.delete("/api/datasets/{dataset_id}", response_model=None)
    def delete_dataset(dataset_id: str, request: Request) -> JSONResponse:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        deleted = state._datasets.delete_dataset(dataset_id)
        return JSONResponse(status_code=200 if deleted else 404, content={"deleted": deleted})

    @router.post("/api/datasets/{dataset_id}/compare", response_model=None)
    async def compare_dataset(
        dataset_id: str, request: Request
    ) -> JSONResponse | dict[str, object]:
        denied = require_auth(request, state)
        if denied is not None:
            return denied
        payload = await read_json_object(request)
        ds = state._datasets.get_dataset(dataset_id)
        var_a = VariantSpec.model_validate(payload.get("variant_a") or {"label": "A"})
        var_b = VariantSpec.model_validate(payload.get("variant_b") or {"label": "B"})
        # Block arbitrary non-allowlisted Python entrypoints inside web UI.
        for var in (var_a, var_b):
            if not var.entrypoint.startswith(("http://", "https://")) and (
                var.entrypoint not in ALLOWED_DEMO_PYTHON_TARGETS
            ):
                return JSONResponse(
                    status_code=400,
                    content={
                        "error": (
                            f"Python entrypoint '{var.entrypoint}' is not allowlisted "
                            "for web UI dataset comparison."
                        )
                    },
                )
        result = compare_dataset_variants(ds, var_a, var_b)
        return dict(result.model_dump(mode="json"))

    return router
