# LLM-project

Консольная программа задаёт один вопрос языковой модели и выводит текст ответа.

## Локальный запуск через Ollama

Нужны Python 3.10 или новее и [Ollama](https://ollama.com/download). Когда Ollama запущена, выполните команды в терминале.

```bash
git clone https://github.com/lavrikk1/LLM-project.git
cd LLM-project
ollama pull qwen3:4b
python llm.py --provider ollama "Объясни, что такое токен, одним предложением."
```

Для локального режима достаточно стандартной библиотеки Python. Скрипт отправляет вопрос серверу Ollama на том же компьютере. Если Ollama ещё не запущена, выполните `ollama serve` в отдельном терминале. Чтобы выбрать другую загруженную модель, передайте её имя через `--model`.

## Запуск через OpenAI API

В каталоге проекта установите зависимости.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

В Windows PowerShell используйте `python -m venv .venv` и `.\.venv\Scripts\Activate.ps1`.

Задайте `OPENAI_API_KEY` в текущем сеансе терминала. В Bash можно ввести ключ без отображения на экране.

```bash
read -r -s -p "OpenAI API key: " OPENAI_API_KEY
export OPENAI_API_KEY
printf '\n'
python llm.py "Объясни, что такое токен, одним предложением."
```

По умолчанию используется модель `gpt-5-mini`. Параметр `--model` позволяет указать другую модель, доступную вашему API-проекту и поддерживающую Responses API.

```bash
python llm.py --help
```
