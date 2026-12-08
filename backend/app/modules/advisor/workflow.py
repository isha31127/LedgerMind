from typing import Any
from app.core.config import settings

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    SystemMessage,
)
from langchain_groq import ChatGroq
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode


SYSTEM_PROMPT = """
You are the financial advisor assistant in LedgerMind.

Help users understand their expenses, budgets, savings goals,
and investment information.

Rules:
1. Use only information provided in the conversation or by approved tools.
2. Never invent financial figures or transaction details.
3. Explain recommendations clearly.
4. Do not claim to have performed an action unless a tool confirms it.
5. Do not guarantee investment returns.
6. If information is unavailable, clearly say so.
"""


def create_advisor_workflow(
    tools: list[Any] | None = None,
):
    tools = tools or []

    api_key = (
    settings.groq_api_key.get_secret_value()
    if settings.groq_api_key
    else None
)

    model_name = settings.groq_model

    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not configured.")

    if not model_name:
        raise RuntimeError("GROQ_MODEL is not configured.")

    model = ChatGroq(
        model=model_name,
        api_key=api_key,
        temperature=0.2,
    )

    if tools:
        model = model.bind_tools(tools)

    def assistant_node(state: MessagesState):
        response = model.invoke(state["messages"])
        return {"messages": [response]}

    def route_after_assistant(state: MessagesState):
        last_message = state["messages"][-1]

        if (
            tools
            and isinstance(last_message, AIMessage)
            and last_message.tool_calls
        ):
            return "tools"

        return END

    builder = StateGraph(MessagesState)

    builder.add_node("assistant", assistant_node)
    builder.add_edge(START, "assistant")

    if tools:
        builder.add_node("tools", ToolNode(tools))
        builder.add_conditional_edges(
            "assistant",
            route_after_assistant,
        )
        builder.add_edge("tools", "assistant")
    else:
        builder.add_edge("assistant", END)

    return builder.compile()


def run_advisor_workflow(
    history: list[dict[str, Any]],
    tools: list[Any] | None = None,
    callbacks: list[Any] | None = None,
) -> str:

    messages = [SystemMessage(content=SYSTEM_PROMPT)]

    for item in history:
        if item["role"] == "user":
            messages.append(
                HumanMessage(content=item["content"])
            )
        elif item["role"] == "assistant":
            messages.append(
                AIMessage(content=item["content"])
            )

    workflow = create_advisor_workflow(tools)

    result = workflow.invoke(
        {"messages": messages},
        config={"callbacks": callbacks or []},
    )

    answer = result["messages"][-1].content

    if isinstance(answer, str):
        return answer

    return str(answer)
