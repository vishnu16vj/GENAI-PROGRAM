import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI


def main() -> None:
    load_dotenv()

    if not os.getenv("OPENAI_API_KEY"):
        raise EnvironmentError(
            "OPENAI_API_KEY was not found. Ensure it is set in your .env file."
        )

    # gpt-6-luna is OpenAI's lowest-cost current-generation model ($0.10/1M in, $0.50/1M out)
    # max_tokens=100 prevents runaway output tokens
    llm = ChatOpenAI(
        model="gpt-6-luna",
        max_tokens=100,
    )

    # Keep the prompt short to minimize input token cost
    prompt = "5 healthy breakfast ideas. Numbered 1-5, one line each, no preamble."

    response = llm.invoke(prompt)
    print(response.content.strip())



if __name__ == "__main__":
    main()