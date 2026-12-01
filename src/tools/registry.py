"""Provider-neutral tool registry.

Each tool is declared once (name, description, JSON-schema parameters, Python fn)
and translated to each provider's tool format on demand. This keeps the three
LLM adapters thin and guarantees they all expose the *same* tools, which is what
makes the model comparison fair.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Callable

from src.tools import calculator, retriever, scorecard


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict           # JSON schema
    fn: Callable[..., object]

    def to_anthropic(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.parameters,
        }

    def to_openai(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolRegistry:
    def __init__(self, specs: list[ToolSpec]):
        self._specs = {s.name: s for s in specs}

    @property
    def names(self) -> list[str]:
        return list(self._specs)

    def anthropic_tools(self) -> list[dict]:
        return [s.to_anthropic() for s in self._specs.values()]

    def openai_tools(self) -> list[dict]:
        return [s.to_openai() for s in self._specs.values()]

    def execute(self, name: str, arguments: dict) -> str:
        """Run a tool by name and return a JSON string result.

        Errors are returned (not raised) as JSON so the model can react to them
        gracefully instead of the whole turn crashing.
        """
        spec = self._specs.get(name)
        if spec is None:
            return json.dumps({"error": f"unknown tool: {name}"})
        try:
            result = spec.fn(**arguments)
        except Exception as exc:  # surface tool errors to the model as data
            return json.dumps({"error": str(exc)})
        # A tool may return a pre-formatted plain-text string (easier for small
        # models to consume); pass it through un-escaped. Structured results are
        # JSON-encoded.
        if isinstance(result, str):
            return result
        return json.dumps(result, default=str)


def build_registry(use_retrieval: bool = True) -> ToolRegistry:
    """Assemble the default tool set.

    `use_retrieval=False` withholds the policy-doc search tool, used by the
    grounding-OFF configuration in the comparison.
    """
    specs = [
        ToolSpec(
            name=calculator.CALCULATOR_TOOL_SCHEMA["name"],
            description=calculator.CALCULATOR_TOOL_SCHEMA["description"],
            parameters=calculator.CALCULATOR_TOOL_SCHEMA["parameters"],
            fn=calculator.calculate_loan,
        ),
        ToolSpec(
            name=scorecard.SCORECARD_TOOL_SCHEMA["name"],
            description=scorecard.SCORECARD_TOOL_SCHEMA["description"],
            parameters=scorecard.SCORECARD_TOOL_SCHEMA["parameters"],
            fn=scorecard.lookup_college,
        ),
    ]
    if use_retrieval:
        specs.append(
            ToolSpec(
                name=retriever.RETRIEVER_TOOL_SCHEMA["name"],
                description=retriever.RETRIEVER_TOOL_SCHEMA["description"],
                parameters=retriever.RETRIEVER_TOOL_SCHEMA["parameters"],
                fn=retriever.search_policy_docs,
            )
        )
    return ToolRegistry(specs)
