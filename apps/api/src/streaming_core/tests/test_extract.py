import unittest

from src.streaming_core.extract import (
	ensure_serialized_model_messages,
	extract_text_from_model_messages,
	extract_tool_calls_from_model_messages,
	normalize_todo_items,
)


class TestExtract(unittest.TestCase):
	def test_extract_text_from_string_content(self) -> None:
		msgs = [{"content": "hello"}, {"content": " world"}]
		self.assertEqual(extract_text_from_model_messages(msgs), "hello world")

	def test_extract_text_from_rich_parts(self) -> None:
		msgs = [
			{"content": [{"type": "text", "text": "hi"}, {"type": "image", "url": "x"}]},
			{"content": [{"type": "text", "text": " there"}]},
		]
		self.assertEqual(extract_text_from_model_messages(msgs), "hi there")

	def test_extract_tool_calls_new_format_parses_args(self) -> None:
		msgs = [
			{
				"tool_calls": [
					{"name": "readFiles", "args": "{\"paths\":[\"a.txt\"]}"},
					{"name": "write_todos", "args": {"todos": [{"content": "x"}]}} ,
				]
			}
		]
		tcs = extract_tool_calls_from_model_messages(msgs)
		self.assertEqual([tc["name"] for tc in tcs], ["readFiles", "write_todos"])
		self.assertEqual(tcs[0]["args"], {"paths": ["a.txt"]})

	def test_extract_tool_calls_legacy_function_call(self) -> None:
		msgs = [
			{
				"additional_kwargs": {
					"function_call": {"name": "createOrUpdateFiles", "arguments": "{\"files\":[]}"}
				}
			}
		]
		tcs = extract_tool_calls_from_model_messages(msgs)
		self.assertEqual(len(tcs), 1)
		self.assertEqual(tcs[0]["name"], "createOrUpdateFiles")
		self.assertEqual(tcs[0]["args"], {"files": []})

	def test_ensure_serialized_model_messages(self) -> None:
		data = {"model": {"messages": [{"content": "x"}]}}
		out = ensure_serialized_model_messages(data)
		self.assertIsInstance(out["model"]["messages"], list)
		self.assertIsInstance(out["model"]["messages"][0], dict)

	def test_normalize_todo_items(self) -> None:
		todos = normalize_todo_items([
			{"content": "a", "status": "completed"},
			{"task": "b", "status": "pending"},
			"c",
		])
		self.assertEqual(todos[0], {"content": "a", "status": "done"})
		self.assertEqual(todos[1], {"content": "b", "status": "pending"})
		self.assertEqual(todos[2], {"content": "c", "status": "pending"})


if __name__ == "__main__":
	unittest.main()
