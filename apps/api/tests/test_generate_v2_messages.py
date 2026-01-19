from __future__ import annotations

from typing import Any, Dict, List

from langchain_core.messages import AIMessage, HumanMessage

from src.functions.model_input import build_user_messages


def _hm_text(m: Any) -> str:
    if isinstance(m, HumanMessage):
        return str(m.content or "")
    return ""


def test_build_user_messages_includes_recent_user_components_only_when_tagged() -> None:
    project_context = {
        "recent_user_components": [
            {
                "id": "c1",
                "variantName": "hero_basic",
                "category": "HERO",
                "layout": "CENTER",
                "style": "MINIMAL",
                "theme": "DARK",
                "visualDensity": "MEDIUM",
                "description": "A hero",
                "reactCode": "",
                "offlineHtml": "<div>Hero</div>",
            }
        ]
    }

    messages = build_user_messages(
        prompt="use @hero_basic in this change",
        conversation_history=None,
        selected_components=None,
        project_context=project_context,
    )

    assert any(
        _hm_text(m).startswith("RECENT USER COMPONENT 1/1") for m in messages
    ), "Expected recent user component block"


def test_build_user_messages_omits_recent_user_components_when_not_tagged() -> None:
    project_context = {
        "recent_user_components": [
            {
                "id": "c1",
                "variantName": "hero_basic",
                "offlineHtml": "<div>Hero</div>",
            }
        ]
    }

    messages = build_user_messages(
        prompt="do something without mentioning components",
        conversation_history=None,
        selected_components=None,
        project_context=project_context,
    )

    assert not any(
        _hm_text(m).startswith("RECENT USER COMPONENT") for m in messages
    ), "Did not expect recent user component blocks without tagging"


def test_build_user_messages_includes_conversation_history_ordered() -> None:
    conversation_history: List[Dict[str, Any]] = [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "hello"},
    ]

    messages = build_user_messages(
        prompt="final",
        conversation_history=conversation_history,
        selected_components=None,
        project_context=None,
    )

    # Should include both history messages + final prompt
    assert any(isinstance(m, HumanMessage) and m.content == "hi" for m in messages)
    assert any(isinstance(m, AIMessage) and m.content == "hello" for m in messages)
    assert isinstance(messages[-1], HumanMessage)
    assert messages[-1].content == "final"


def test_build_user_messages_includes_project_context_names() -> None:
    project_context = {
        "project_files": ["app/components/hero.tsx", "app/routes.ts"],
        "dependency_names": ["react", "fastapi"],
    }

    messages = build_user_messages(
        prompt="final",
        conversation_history=None,
        selected_components=None,
        project_context=project_context,
    )

    assert any(
        _hm_text(m).startswith("PROJECT STRUCTURE")
        for m in messages
    )


def test_build_user_messages_includes_recent_files_contents() -> None:
    project_context = {
        "recent_files": [
            {"path": "app/routes.ts", "content": "export const x = 1;"},
        ]
    }

    messages = build_user_messages(
        prompt="final",
        conversation_history=None,
        selected_components=None,
        project_context=project_context,
    )

    assert any(
        _hm_text(m).startswith("RECENTLY EDITED FILE 1/1") for m in messages
    )


def test_build_user_messages_includes_recent_project_component_files() -> None:
    project_context = {
        "recent_project_component_files": [
            {"path": "app/components/button.tsx", "content": "export function Button() {}"},
        ]
    }

    messages = build_user_messages(
        prompt="final",
        conversation_history=None,
        selected_components=None,
        project_context=project_context,
    )

    assert any(
        _hm_text(m).startswith("RECENT PROJECT COMPONENT FILE 1/1")
        for m in messages
    )


def test_selected_component_falls_back_to_offline_html() -> None:
    # reactCode sometimes contains a placeholder; offlineHtml should be used.
    selected_components = [
        {
            "id": "comp_1",
            "variantName": "cta_simple",
            "reactCode": "offlineHtml stored in structureJson",
            "offlineHtml": "<section>CTA</section>",
        }
    ]

    messages = build_user_messages(
        prompt="final",
        conversation_history=None,
        selected_components=selected_components,
        project_context=None,
    )

    found = False
    for m in messages:
        txt = _hm_text(m)
        if txt.startswith("USER SELECTED COMPONENT 1/1"):
            assert "```html" in txt
            assert "<section>CTA</section>" in txt
            found = True
            break

    assert found, "Expected selected component block"


def test_chunking_splits_large_blocks_without_truncation() -> None:
    # Use recent project component file block since it has chunking.
    big = "a" * 25000
    project_context = {
        "recent_project_component_files": [
            {"path": "components/big.tsx", "content": big},
        ]
    }

    messages = build_user_messages(
        prompt="final",
        conversation_history=None,
        selected_components=None,
        project_context=project_context,
    )

    chunk_msgs = [m for m in messages if _hm_text(m).startswith("RECENT PROJECT COMPONENT FILE")]
    assert len(chunk_msgs) >= 2, "Expected chunking to split big block into multiple messages"

    combined = "".join(_hm_text(m) for m in chunk_msgs)
    assert big[:200] in combined
    assert big[-200:] in combined


def test_build_user_messages_includes_memory_files() -> None:
    project_context = {
        "memory_files": [
            {"path": "_memory/design_plan.json", "content": "{\"template_id\":\"t1\"}"},
            {"path": "_memory/user_context.md", "content": "Brand: Luna"},
        ]
    }

    messages = build_user_messages(
        prompt="final",
        conversation_history=None,
        selected_components=None,
        project_context=project_context,
    )

    assert any(
        _hm_text(m).startswith("DESIGN MEMORY FILE 1/2") for m in messages
    ), "Expected memory file blocks"


def test_build_user_messages_with_reference_images_builds_multimodal_final_message() -> None:
    messages = build_user_messages(
        prompt="Recreate this portfolio layout",
        conversation_history=None,
        selected_components=None,
        reference_images=[
            {"data_url": "data:image/png;base64,AAAA", "name": "ref.png"},
            {"data_url": "data:image/png;base64,AAAA", "name": "ref2.png"},
        ],
        project_context=None,
    )

    assert isinstance(messages[-1], HumanMessage)
    assert isinstance(messages[-1].content, list)
    parts = messages[-1].content
    assert parts and isinstance(parts[0], dict) and parts[0].get("type") == "text"
    assert any(isinstance(p, dict) and p.get("type") == "image_url" for p in parts)


def test_chunking_splits_large_memory_files() -> None:
    big = "b" * 25000
    project_context = {
        "memory_files": [
            {"path": "_memory/design_plan.json", "content": big},
        ]
    }

    messages = build_user_messages(
        prompt="final",
        conversation_history=None,
        selected_components=None,
        project_context=project_context,
    )

    chunk_msgs = [m for m in messages if _hm_text(m).startswith("DESIGN MEMORY FILE")]
    assert len(chunk_msgs) >= 2, "Expected chunking to split large memory file"

    combined = "".join(_hm_text(m) for m in chunk_msgs)
    assert big[:200] in combined
    assert big[-200:] in combined
