"""Offline tests for tool nodes prompt/schema coherence."""

from brown.nodes.tool_nodes import GeneratedMermaidDiagram, MermaidDiagramGenerator


def test_mermaid_prompt_is_coherent_with_structured_output_schema() -> None:
    prompt = MermaidDiagramGenerator.prompt_template
    rendered = prompt.format(description_of_the_diagram="Input flows to output")

    # Every structured output field must be described in the prompt so constrained decoding can finish cleanly.
    for field_name in GeneratedMermaidDiagram.model_fields:
        assert f"`{field_name}`" in rendered

    # Must not contradict the two-field schema by demanding only a bare code block.
    assert "only the mermaid code block" not in rendered.lower()

    # Existing Mermaid formatting guardrails stay intact.
    assert "double quotes" in rendered.lower()
    assert "never use semicolons" in rendered.lower()
