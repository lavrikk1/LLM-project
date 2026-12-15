import argparse
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener


def ask_ollama(prompt: str, model: str) -> str:
    request = Request(
        "http://127.0.0.1:11434/api/chat",
        data=json.dumps(
            {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "think": False,
            }
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    opener = build_opener(ProxyHandler({}))
    try:
        with opener.open(request, timeout=120) as reply:
            response = json.load(reply)
        answer = response["message"]["content"]
        if response["done"] is True and isinstance(answer, str) and answer.strip():
            return answer
    except HTTPError as error:
        if error.code == 404:
            raise RuntimeError(
                f"Модель не найдена. Скачайте её командой ollama pull {model}."
            ) from error
        raise RuntimeError(f"Ollama вернула ошибку HTTP {error.code}.") from error
    except (URLError, TimeoutError) as error:
        raise RuntimeError("Нет ответа от Ollama. Проверьте, что сервер запущен.") from error
    except (ValueError, KeyError, TypeError) as error:
        raise RuntimeError("Ollama вернула ответ в неожиданном формате.") from error
    raise RuntimeError("Модель не вернула полный текстовый ответ.")


def ask_openai(prompt: str, model: str) -> str:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Задайте переменную OPENAI_API_KEY.")

    try:
        from openai import APIConnectionError, APIStatusError, OpenAI
    except ModuleNotFoundError as error:
        if error.name != "openai":
            raise
        raise RuntimeError(
            "Установите зависимости командой python -m pip install -r requirements.txt."
        ) from error

    try:
        with OpenAI(api_key=api_key, timeout=60, max_retries=0) as client:
            response = client.responses.create(
                model=model,
                input=prompt,
                store=False,
            )
    except APIConnectionError as error:
        raise RuntimeError(
            "Не удалось подключиться к OpenAI API или истекло время ожидания."
        ) from error
    except APIStatusError as error:
        raise RuntimeError(f"OpenAI API вернул ошибку HTTP {error.status_code}.") from error

    if response.status != "completed" or not response.output_text.strip():
        raise RuntimeError("Модель не вернула полный текстовый ответ.")
    return response.output_text


def main() -> int:
    parser = argparse.ArgumentParser(description="Задать вопрос языковой модели.")
    parser.add_argument("prompt", help="Текст вопроса")
    parser.add_argument(
        "--provider",
        choices=("openai", "ollama"),
        default="openai",
        help="Способ запуска модели (по умолчанию %(default)s)",
    )
    parser.add_argument("--model", help="Модель (OpenAI: gpt-5-mini, Ollama: qwen3:4b)")
    args = parser.parse_args()
    prompt = args.prompt.strip()
    if not prompt:
        parser.error("Введите текст вопроса.")

    try:
        if args.provider == "ollama":
            answer = ask_ollama(prompt, args.model or "qwen3:4b")
        else:
            answer = ask_openai(prompt, args.model or "gpt-5-mini")
    except RuntimeError as error:
        print(error, file=sys.stderr)
        return 1

    print(answer)
    return 0


if __name__ == "__main__":
    sys.exit(main())
