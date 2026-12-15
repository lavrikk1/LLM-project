# LLM-project

Консольная программа отправляет один вопрос в OpenAI API и выводит текст ответа.

## Установка

Нужны Python 3.10 или новее и ключ OpenAI API.

```bash
git clone https://github.com/lavrikk1/LLM-project.git
cd LLM-project
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

В Windows PowerShell используйте `python -m venv .venv` и `.\.venv\Scripts\Activate.ps1`.

## Запуск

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
