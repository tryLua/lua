import json
from typing import Any, Dict, List, Optional


def _safe_json_loads(value: Any) -> Any:
	if not isinstance(value, str):
		return value
	try:
		return json.loads(value)
	except Exception:
		return value


def ensure_serialized_model_messages(data: Any) -> Any:
	"""Ensure `data.model.messages` is JSON-friendly (list of dicts).

	Some providers yield LangChain message objects (e.g., AIMessage) that would
	otherwise be stringified by json.dumps, losing tool_calls.
	"""
	if not isinstance(data, dict):
		return data

	model = data.get("model")
	if not isinstance(model, dict):
		return data

	messages = model.get("messages")
	if not isinstance(messages, list):
		return data

	serialized: List[Any] = []
	for m in messages:
		if m is None:
			serialized.append(m)
			continue

		if isinstance(m, dict):
			serialized.append(m)
			continue

		# Pydantic v2
		if hasattr(m, "model_dump"):
			try:
				serialized.append(m.model_dump())
				continue
			except Exception:
				pass

		# Pydantic v1
		if hasattr(m, "dict"):
			try:
				serialized.append(m.dict())
				continue
			except Exception:
				pass

		# Fallback: best-effort extract common fields
		msg_dict: Dict[str, Any] = {}
		for key in ("type", "content", "tool_calls", "additional_kwargs", "name"):
			if hasattr(m, key):
				try:
					msg_dict[key] = getattr(m, key)
				except Exception:
					pass
		serialized.append(msg_dict if msg_dict else str(m))

	model["messages"] = serialized
	data["model"] = model
	return data


def extract_text_from_model_messages(messages: List[Any]) -> str:
	"""Concatenate text across *all* model messages."""
	out: List[str] = []
	for model_msg in messages or []:
		if not model_msg:
			continue

		content: Any = ""
		if isinstance(model_msg, dict):
			content = model_msg.get("content", "")
		elif hasattr(model_msg, "content"):
			try:
				content = model_msg.content
			except Exception:
				content = ""

		if isinstance(content, str):
			if content:
				out.append(content)
			continue

		if isinstance(content, list):
			chunk = ""
			for part in content:
				if isinstance(part, dict) and part.get("type") == "text":
					chunk += str(part.get("text", ""))
			if chunk:
				out.append(chunk)

	return "".join(out)


def _extract_tool_calls_from_single_message(model_msg: Any) -> List[Dict[str, Any]]:
	extracted: List[Dict[str, Any]] = []
	if not model_msg:
		return extracted

	# New format: tool_calls
	tool_calls: Any = None
	if isinstance(model_msg, dict):
		tool_calls = model_msg.get("tool_calls")
	elif hasattr(model_msg, "tool_calls"):
		tool_calls = getattr(model_msg, "tool_calls")

	if tool_calls:
		if not isinstance(tool_calls, list):
			tool_calls = [tool_calls]
		for tc in tool_calls:
			if not tc:
				continue
			if isinstance(tc, dict):
				name = tc.get("name")
				args = tc.get("args")
			else:
				name = getattr(tc, "name", None)
				args = getattr(tc, "args", None)
			extracted.append({"name": name, "args": _safe_json_loads(args)})

		return [tc for tc in extracted if tc.get("name")]

	# Legacy format: additional_kwargs.function_call
	function_call: Any = None
	if isinstance(model_msg, dict):
		additional_kwargs = model_msg.get("additional_kwargs") or {}
		function_call = additional_kwargs.get("function_call") or model_msg.get("function_call")
	elif hasattr(model_msg, "additional_kwargs"):
		try:
			function_call = (getattr(model_msg, "additional_kwargs") or {}).get("function_call")
		except Exception:
			function_call = None

	if function_call:
		if isinstance(function_call, dict):
			fc_name = function_call.get("name")
			fc_args = function_call.get("arguments")
		else:
			fc_name = getattr(function_call, "name", None)
			fc_args = getattr(function_call, "arguments", None)

		if fc_name:
			extracted.append({"name": fc_name, "args": _safe_json_loads(fc_args)})

	return [tc for tc in extracted if tc.get("name")]


def extract_tool_calls_from_model_messages(messages: List[Any]) -> List[Dict[str, Any]]:
	"""Extract tool calls from *all* model messages.

	Supports both `tool_calls` and legacy `additional_kwargs.function_call`.
	Normalizes output to dicts with `{name, args}` where args is dict when possible.
	"""
	tool_calls: List[Dict[str, Any]] = []
	for model_msg in messages or []:
		tool_calls.extend(_extract_tool_calls_from_single_message(model_msg))
	return tool_calls


def normalize_todo_items(todos: Any) -> List[Dict[str, Any]]:
	"""Normalize todo payloads into a stable shape for persistence/UI."""
	if not isinstance(todos, list):
		return []

	normalized: List[Dict[str, Any]] = []
	for t in todos:
		if t is None:
			continue

		if isinstance(t, dict):
			content = t.get("content") or t.get("task") or t.get("label")
			status = t.get("status")
		else:
			content = t
			status = None

		status_str = str(status or "pending")
		if status_str in ("done", "completed"):
			status_str = "done"
		else:
			status_str = "pending"

		normalized.append({"content": str(content or ""), "status": status_str})

	return normalized
