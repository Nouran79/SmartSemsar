from backend.schema.contracts import NodeContract, apply_node_contract
from backend.agents.input_node import input_node
from backend.agents.routing_node import supervisor_router_node, routing_node
from backend.agents.intent_detector import detect_intent_node
from backend.agents.matching_node import match_properties_node, select_property_node
from backend.agents.final_report_node import telegram_report_node
from backend.agents.sketch_2D_to_svg_node import sketch_to_svg_node
from backend.agents.staging_3d_node import staging_3d_node
from backend.agents.furniture_node import furniture_node


INPUT_NODE_CONTRACT = NodeContract(
    node_name="input_extraction",
    reads={"micro_intent","user_query","user_req_text","user_req_audio_path", "user_input_type","customer_reqs",},
    writes={"user_req_text","user_query","customer_reqs","top_properties","selected_property_id","selected_property","error_message",},
)


SUPERVISOR_ROUTER_CONTRACT = NodeContract(
    node_name="supervisor_router",
    reads={"user_query", "current_stage", "macro_intent", "uploaded_sketch_path"},
    writes={"macro_intent", "micro_intent", "agent_response", "quick_actions", "error_message"},
)

DETECT_INTENT_CONTRACT = NodeContract(
    node_name="detect_micro_intent",
    reads={"micro_intent", "user_query"},
    writes={"micro_intent", "intent_confidence", "intent_reason", "error_message"},
)

MATCH_PROPERTIES_CONTRACT = NodeContract(
    node_name="match_properties",
    reads={"customer_reqs", "macro_intent", "micro_intent"},
    writes={
        "top_properties",
        "total_found",
        "used_fallback",
        "available_deal_types",
        "current_stage",
        "error_message",
    },
)

SELECT_PROPERTY_CONTRACT = NodeContract(
    node_name="select_property",
    reads={"selected_property_id", "top_properties"},
    writes={"selected_property_id", "selected_property", "current_stage", "error_message"},
)

ROUTING_NODE_CONTRACT = NodeContract(
    node_name="routing",
    reads={"model_state"},
    writes={"next_step", "error", "error_message"},
)

SKETCH_TO_SVG_CONTRACT = NodeContract(
    node_name="sketch_to_svg",
    reads={"uploaded_sketch_path"},
    writes={"svg_data", "error_message"},
)

STAGING_3D_CONTRACT = NodeContract(
    node_name="staging_3d",
    reads={"selected_property"},
    writes={"model_state", "error_message"},
)

FURNITURE_CONTRACT = NodeContract(
    node_name="furniture",
    reads={"selected_property", "model_state", "furniture_state"},
    writes={"furniture_state", "next_step", "error", "error_message"},
)

TELEGRAM_REPORT_CONTRACT = NodeContract(
    node_name="telegram_report",
    reads={"telegram_chat_id", "selected_property", "booking_data"},
    writes={"telegram_report_sent", "agent_response", "error_message"},
)

guarded_input_node = apply_node_contract(INPUT_NODE_CONTRACT)(input_node)
guarded_supervisor_router = apply_node_contract(SUPERVISOR_ROUTER_CONTRACT)(supervisor_router_node)
guarded_detect_intent = apply_node_contract(DETECT_INTENT_CONTRACT)(detect_intent_node)
guarded_match_properties = apply_node_contract(MATCH_PROPERTIES_CONTRACT)(match_properties_node)
guarded_select_property = apply_node_contract(SELECT_PROPERTY_CONTRACT)(select_property_node)
guarded_routing_node = apply_node_contract(ROUTING_NODE_CONTRACT)(routing_node)
guarded_telegram_report = apply_node_contract(TELEGRAM_REPORT_CONTRACT)(telegram_report_node)
guarded_sketch_to_svg = apply_node_contract(SKETCH_TO_SVG_CONTRACT)(sketch_to_svg_node)
guarded_staging_3d = apply_node_contract(STAGING_3D_CONTRACT)(staging_3d_node)
guarded_furniture = apply_node_contract(FURNITURE_CONTRACT)(furniture_node)