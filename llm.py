import argparse
import os
import sys

from openai import APIConnectionError, APIStatusError, OpenAI


def main() -> int:
    parser = argparse.ArgumentParser(description="Задать вопрос модели OpenAI.")
    parser.add_argument("prompt", help="Текст вопроса")
    parser.add_argument(
        "--model",
        default="gpt-5-mini",
        help="Идентификатор модели (по умолчанию %(default)s)",
    )
    args = parser.parse_args()
    prompt = args.prompt.strip()
    if not prompt:
        parser.error("Введите текст вопроса.")

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        print("Задайте переменную OPENAI_API_KEY.", file=sys.stderr)
        return 1

    try:
        with OpenAI(api_key=api_key, timeout=60, max_retries=0) as client:
            response = client.responses.create(
                model=args.model,
                input=prompt,
                store=False,
            )
    except APIConnectionError:
        print("Не удалось подключиться к OpenAI API или истекло время ожидания.", file=sys.stderr)
        return 1
    except APIStatusError as error:
        print(f"OpenAI API вернул ошибку HTTP {error.status_code}.", file=sys.stderr)
        return 1

    if response.status != "completed" or not response.output_text.strip():
        print("Модель не вернула полный текстовый ответ.", file=sys.stderr)
        return 1

    print(response.output_text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
