"""Explicit live API smoke test (may incur small token charges).

Checks 1) the Groq key and model work and 2) the model can call tools,
which the research agents require.
"""
from langchain_core.tools import tool

from nasrin_ismet_capstone.config import get_model
from nasrin_ismet_capstone.workflow import message_text


@tool
def ping(word: str) -> str:
    """Echo a word back. Used only to test tool calling."""
    return word


def main():
    try:
        model = get_model()
        response = model.invoke("Explain an AI agent in one short sentence.")
        print("1. Chat OK:", message_text(response))
        print("   Usage:", response.usage_metadata)
        call = model.bind_tools([ping]).invoke("Call the ping tool with the word 'ready'.")
        if call.tool_calls:
            print("2. Tool calling OK:", call.tool_calls[0]["name"], call.tool_calls[0]["args"])
        else:
            print("2. WARNING: the model answered without calling the tool. Choose a tool-capable model.")
    except Exception as exc:
        print(f"Connection failed ({type(exc).__name__}). Check .env, model access, billing and network.")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
