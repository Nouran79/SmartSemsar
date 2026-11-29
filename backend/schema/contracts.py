from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.schema.state import (
    CustomerRequirements,
    FurnitureState,
    ModelState,
    PropertyItem,
    update_profile_reducer,
)

logger = logging.getLogger("smart_semsar.contracts")

SAFE_ARABIC_CONTRACT_REPLY = (
    "حصلت مشكلة أثناء معالجة الطلب بشكل آمن، وتم تسجيل التفاصيل. "
    "ممكن تعيد المحاولة أو توضّح طلبك تاني؟"
)


class GraphStateModel(BaseModel):
    """Pydantic shared state for Smart Semsar LangGraph."""

    model_config = ConfigDict(extra="allow", arbitrary_types_allowed=True)

    session_id: str = "default_session"

    # Inputs
    user_input_type: Optional[str] = None
    user_req_audio_path: Optional[str] = None
    user_req_text: Optional[str] = None
    user_query: Optional[str] = None
    uploaded_sketch_path: Optional[str] = None

    # Intents & stage
    macro_intent: Optional[str] = None
    micro_intent: Optional[str] = None
    current_stage: Optional[str] = None
    intent_confidence: Optional[float] = None

    # Profile
    customer_reqs: Optional[CustomerRequirements] = None
    svg_data: Optional[str] = None

    # Matching
    top_properties: Optional[List[PropertyItem]] = None
    used_fallback: Optional[bool] = None
    total_found: Optional[int] = None
    available_deal_types: Optional[List[str]] = None
    selected_property_id: Optional[str] = None
    selected_property: Optional[PropertyItem] = None

    # 3D & Furniture
    model_state: ModelState = Field(default_factory=ModelState)
    furniture_state: FurnitureState = Field(default_factory=FurnitureState)
    custom_sketch_path: Optional[str] = None
    matching_status: Optional[str] = None

    # Actions & output
    telegram_chat_id: Optional[str] = None
    booking_data: Optional[Dict[str, Any]] = None
    telegram_report_sent: bool = False
    agent_response: Optional[str] = None

    # Workflow control & contract violations
    error_message: Optional[str] = None
    next_step: Optional[str] = None
    contract_violations: List[Dict[str, Any]] = Field(default_factory=list)


@dataclass(frozen=True)
class NodeContract:
    node_name: str
    reads: Set[str] = field(default_factory=set)
    writes: Set[str] = field(default_factory=set)
    safe_reply: str = SAFE_ARABIC_CONTRACT_REPLY


def _to_state_model(state: Any) -> GraphStateModel:
    if isinstance(state, GraphStateModel):
        return state
    data = dict(state) if isinstance(state, dict) else getattr(state, "__dict__", {})
    return GraphStateModel.model_validate(data)


def _record_violation(
    state_model: GraphStateModel,
    node_name: str,
    violation_type: str,
    detail: str,
    safe_reply: str,
) -> Dict[str, Any]:
    entry = {
        "node": node_name,
        "type": violation_type,
        "detail": detail,
    }
    logger.error("[CONTRACT VIOLATION] node=%s type=%s detail=%s", node_name, violation_type, detail)
    updated_violations = list(state_model.contract_violations) + [entry]
    return {
        "contract_violations": updated_violations,
        "error_message": f"[{node_name}] {violation_type}: {detail}",
        "agent_response": safe_reply,
    }


def apply_node_contract(contract: NodeContract):
    """Decorator enforcing read/write field contracts and Pydantic validation per node."""

    def decorator(node_fn: Callable[[Any], Dict[str, Any]]):
        def wrapped(state: Any) -> Dict[str, Any]:
            node_name = contract.node_name
            try:
                state_model = _to_state_model(state)
            except ValidationError as exc:
                logger.error("[CONTRACT VIOLATION] node=%s type=invalid_state detail=%s", node_name, exc)
                return {
                    "error_message": f"[{node_name}] invalid_state: {exc}",
                    "agent_response": contract.safe_reply,
                }

            # 1. Validate readable view passed to the node
            full_dump = state_model.model_dump()
            restricted_view: Dict[str, Any] = {}
            for field_name in contract.reads:
                if field_name in full_dump:
                    restricted_view[field_name] = full_dump[field_name]
                elif hasattr(state_model, field_name):
                    restricted_view[field_name] = getattr(state_model, field_name)

            try:
                raw_updates = node_fn(restricted_view)
            except Exception as exc:
                # لو ده LangGraph interrupt، لازم يطلع للـ graph زي ما هو عشان يوقف ويستنى رد العميل
                if exc.__class__.__name__ == "GraphInterrupt":
                    raise
                return _record_violation(
                    state_model,
                    node_name=node_name,
                    violation_type="node_execution_error",
                    detail=str(exc),
                    safe_reply=contract.safe_reply,
                )

            if raw_updates is None:
                raw_updates = {}

            if not isinstance(raw_updates, dict):
                return _record_violation(
                    state_model,
                    node_name=node_name,
                    violation_type="invalid_return_type",
                    detail=f"Expected dict, got {type(raw_updates).__name__}",
                    safe_reply=contract.safe_reply,
                )

            # 2. Check allowed write fields
            disallowed = [k for k in raw_updates.keys() if k not in contract.writes]
            if disallowed:
                return _record_violation(
                    state_model,
                    node_name=node_name,
                    violation_type="disallowed_write",
                    detail=f"Disallowed fields written: {disallowed}",
                    safe_reply=contract.safe_reply,
                )

            # 3. Apply partial update and validate resulting Pydantic state
            merged = state_model.model_dump()
            for k, v in raw_updates.items():
                if k == "customer_reqs":
                    merged[k] = update_profile_reducer(state_model.customer_reqs, v)
                else:
                    merged[k] = v

            try:
                validated_next = GraphStateModel.model_validate(merged)
            except ValidationError as exc:
                return _record_violation(
                    state_model,
                    node_name=node_name,
                    violation_type="invalid_state_write",
                    detail=str(exc),
                    safe_reply=contract.safe_reply,
                )

            # Return only validated allowed fields (plus merged customer_reqs if updated)
            clean_output: Dict[str, Any] = {}
            for k, v in raw_updates.items():
                if k == "customer_reqs":
                    clean_output[k] = validated_next.customer_reqs
                else:
                    clean_output[k] = getattr(validated_next, k, v)
            return clean_output

        return wrapped

    return decorator