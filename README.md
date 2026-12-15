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
Set-Location ./LLM-project
py -3 -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe app.py
```

Если команда `py` недоступна, используйте `python -m venv .venv`. При запуске через `python.exe` из папки `.venv` активация не нужна.

Откройте [127.0.0.1:8000](http://127.0.0.1:8000) в браузере.

1. Укажите название и дату экзамена, а также дневной лимит занятий. Для ещё одного экзамена нажмите **Добавить экзамен**. Переключайтесь между экзаменами по ссылкам над настройками.
2. Добавьте темы и время на каждую. Чтобы изменить тему, раскройте её строку.
3. Расписание распределяет темы целиком с текущего дня до дня перед экзаменом. Темы, для которых не хватило времени, показаны под расписанием.
4. Отмечайте изученные темы. Даты остальных тем сохранятся. Если пропустили день, нажмите **Пропустить сегодня**. План пересчитается на оставшиеся дни. При переходе на следующий день невыполненные темы также пересчитываются автоматически.

Настройки, темы и отметки сохраняются в SQLite в файле `instance/exam.sqlite3`. Планировщик работает без модели и API-ключа.

## Спецификации

- [Настройка экзамена](specs/exam-settings.md)
- [Список тем](specs/topics.md)
- [Расписание подготовки](specs/study-schedule.md)
- [Прогресс и пересчёт](specs/replan.md)
- [Раскрытая форма темы](specs/topic-editor-layout.md)
- [Сохранение дат после отметки](specs/stable-study-plan.md)
- [Несколько экзаменов](specs/multiple-exams.md)

## Тесты и покрытие

Запустите тесты из папки `LLM-project` после установки зависимостей.

**Windows (Git Bash или PowerShell)**

```bash
./.venv/Scripts/python.exe -m unittest discover -s tests -v
```

**macOS и Linux** (с активированным `.venv`)

```bash
python -m unittest discover -s tests -v
```

### Покрытие кода с учётом ветвлений

**Windows (Git Bash или PowerShell)**

```bash
./.venv/Scripts/python.exe -m pip install -r requirements.txt coverage
./.venv/Scripts/python.exe -m coverage run --branch '--source=app,database,schedule' -m unittest discover -s tests -v
./.venv/Scripts/python.exe -m coverage report -m
```

**macOS и Linux** (с активированным `.venv`)

```bash
python -m pip install coverage
python -m coverage run --branch --source=app,database,schedule -m unittest discover -s tests -v
python -m coverage report -m
```

Правила работы с фичами, тестами и ревью описаны в [AGENTS.md](AGENTS.md).
