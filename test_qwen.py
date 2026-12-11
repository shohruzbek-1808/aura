import os

from dotenv import load_dotenv
from openai import OpenAI


def main():
    load_dotenv()
    client = OpenAI(
        api_key=os.getenv("GROQ_API_KEY"),
        base_url=os.getenv(
            "GROQ_BASE_URL",
            "https://api.groq.com/openai/v1",
        ),
    )
    response = client.chat.completions.create(
        model=os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b"),
        messages=[
            {"role": "user", "content": "Hello! Introduce yourself naturally."}
        ],
    )
    print(response.choices[0].message.content)


if __name__ == "__main__":
    main()
