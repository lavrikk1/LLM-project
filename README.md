# LLM-project

Локальное веб-приложение для подготовки к экзамену.

## Планировщик

Нужен Python 3.10 или новее.

### macOS и Linux

```bash
git clone https://github.com/lavrikk1/LLM-project.git
cd LLM-project
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

### Windows PowerShell

Если репозиторий ещё не скачан, выполните команды ниже. Если он уже на компьютере, перейдите в существующую папку `LLM-project` и начните с `py -3 -m venv .venv`.

```powershell
Set-Location $env:USERPROFILE
git clone https://github.com/lavrikk1/LLM-project.git
Set-Location .\LLM-project
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Если команда `py` недоступна, используйте `python -m venv .venv`. При запуске через `python.exe` из папки `.venv` активация не нужна.

Откройте [127.0.0.1:8000](http://127.0.0.1:8000) в браузере.

1. Укажите название и дату экзамена, а также дневной лимит занятий.
2. Добавьте темы и время на каждую. Чтобы изменить тему, раскройте её строку.
3. Расписание распределяет темы целиком с текущего дня до дня перед экзаменом. Темы, для которых не хватило времени, показаны под расписанием.
4. Отмечайте изученные темы. Если пропустили день, нажмите **Пропустить сегодня**. План пересчитается на оставшиеся дни. При переходе на следующий день невыполненные темы также пересчитываются автоматически.

Настройки, темы и отметки сохраняются в SQLite в файле `instance/exam.sqlite3`. Планировщик работает без модели и API-ключа.

Запуск тестов после установки зависимостей.

```bash
python -m unittest discover -s tests -v
```

## Консольная утилита для вопросов к языковой модели

Утилита `llm.py` принимает один вопрос и выводит текст ответа.

### Локальный запуск через Ollama

Нужны Python 3.10 или новее и [Ollama](https://ollama.com/download). Когда Ollama запущена, выполните команды в терминале.

```bash
git clone https://github.com/lavrikk1/LLM-project.git
cd LLM-project
ollama pull qwen3:4b
python llm.py --provider ollama "Объясни, что такое токен, одним предложением."
```

Для локального режима достаточно стандартной библиотеки Python. Скрипт отправляет вопрос серверу Ollama на том же компьютере. Если Ollama ещё не запущена, выполните `ollama serve` в отдельном терминале. Чтобы выбрать другую загруженную модель, передайте её имя через `--model`.

### Запуск через OpenAI API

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
