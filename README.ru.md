<p align="center">
  <a href="https://github.com/Animus-OSC"><img src="assets/argus.webp" width="100%" alt="ANIMUS OSC · Argus — Автономная проверка сборок для Linux" /></a>
</p>

<p align="center">
  <a href="#быстрый-старт">Быстрый старт</a> &nbsp;·&nbsp;
  <a href="https://github.com/Animus-OSC/argus-connection/releases/tag/v0.1.0-rc.1">RC 1</a> &nbsp;·&nbsp;
  <a href="https://github.com/Animus-OSC/argus-sdk">SDK</a>
  <br />
  <a href="README.md" lang="en">English</a> &nbsp;·&nbsp;
  <strong>Русский</strong> &nbsp;·&nbsp;
  <a href="README.ka.md" lang="ka">ქართული</a>
</p>

**Argus сверяет результаты тестов с утверждённым планом.** Допустим, модульные тесты, проверка безопасности и оценка модели прошли успешно. План требует ещё и сквозной тест. Если его результат не поступил, Argus пометит этап `e2e` как `NOT_RUN` и вернёт `BLOCKED`.

[Argus 0.1.0 RC 1](https://github.com/Animus-OSC/argus-connection/releases/tag/v0.1.0-rc.1) — предварительный выпуск для **Linux x86-64**. Утилита на Go сверяет локальные файлы без сети. Экспериментальные команды запускают только заранее определённые тесты.

## Быстрый старт

Понадобятся Bash, `curl`, `sha256sum`, `tar`, gzip и `grep`. В [архиве](https://github.com/Animus-OSC/argus-connection/releases/download/v0.1.0-rc.1/argus_0.1.0_linux_amd64.tar.gz) уже есть программа, схемы и два примера. Сеть нужна только для скачивания. Можно обойтись без установки Go, модели и учётной записи.

**Перед запуском** прочитайте [описание выпуска](https://github.com/Animus-OSC/argus-connection/releases/tag/v0.1.0-rc.1) и [требования к проверке происхождения](docs/VERIFY-RELEASE.md). Сборку подготовили локально, без аттестации GitHub Actions. Контрольная сумма в примере позволяет убедиться, что вы скачали тот же архив.

```bash
(
  set -eu
  work=$(mktemp -d)
  cd "$work"
  url=https://github.com/Animus-OSC/argus-connection/releases/download/v0.1.0-rc.1
  file=argus_0.1.0_linux_amd64.tar.gz
  sha=5f12f929b4038a601a3a4dcd48e9f93cc4b1cffe93cf530429633a41b0290b6e
  curl -fsSL "$url/$file" -o "$file"
  printf '%s  %s\n' "$sha" "$file" | sha256sum -c -
  tar -xzf "$file"

  sample="$PWD/examples/audit-finalizer"
  pin=sha256:76028d172f4a5e95c17f4c8485bf6dab4b74a179055af72d11907917fa86a053
  for name in pass incomplete; do
    rc=0
    ./argus audit --plan "$sample/plan.json" --plan-sha256 "$pin" \
      --results "$sample/results-$name.json" --artifacts "$sample/evidence" \
      --out "$PWD/$name.md" || rc=$?
    printf '%s.md  exit %s\n' "$PWD/$name" "$rc"
    grep -F '| e2e |' "$name.md"
  done
)
```

Команда выведет пути к двум отчётам Markdown и строки для E2E. Откройте оба файла и сравните, какие результаты Argus смог подтвердить.

| Один [утверждённый план](examples/audit-finalizer/plan.json) | Этап E2E | Итог | Код |
| :--- | :--- | :--- | ---: |
| [Пройдены четыре этапа](examples/audit-finalizer/results-pass.json) | `PASS` | **PASS** | 0 |
| [Пройдены три, по четвёртому нет данных](examples/audit-finalizer/results-incomplete.json) | `NOT_RUN` | **BLOCKED** | 2 |

## Проверка своей сборки

1. **Утвердите [план](schemas/audit-plan-v1.schema.json)** до запуска. Укажите проект, коммит, идентификатор запуска и обязательные этапы. Вычислите SHA-256 точного содержимого файла плана и сохраните отдельно от результатов.
2. **Соберите [результаты](schemas/audit-results-v1.schema.json)** в своей тестовой системе. Для каждого завершённого этапа укажите код выхода, число выполненных проверок и хотя бы один подтверждающий файл с его хешем. Пути к файлам задавайте относительно доверенного каталога.
3. **Запустите `argus audit`** с абсолютными путями к входным данным и новым файлом `--out`. В примере выше замените план, результаты, каталог файлов и `--plan-sha256` на свои. Существующий отчёт Argus не перезапишет.

В отчёте отдельно видны результат тестовой системы и оценка Argus. Если файл изменился, заявленный `PASS` может превратиться в `BLOCKED`. По одному хешу нельзя установить, кто выполнил тесты. Форматы данных описаны в [контракте аудита](docs/AUDIT-CONTRACT.md) и доступны в [Python SDK](https://github.com/Animus-OSC/argus-sdk).

### Как читать отчёт в CI

Итог определяет первая подходящая строка таблицы. В отчёте сохраняются и остальные ошибки.

| Итог | Код | Что делать |
| :--- | ---: | :--- |
| `UNCERTAIN` | 4 | До повторного запуска выясните, какие действия успел выполнить прерванный процесс. |
| `BLOCKED` | 2 | Проверьте пропущенные этапы, доступность файлов и совпадение контрольных сумм. |
| `FAIL` | 1 | Найдите проверку, которая завершилась с ошибкой. |
| `PASS` | 0 | Сохраните отчёт вместе с утверждённым планом и хешами подтверждающих файлов. |

**Код 2 также возможен при некорректных входных данных или ошибке записи.** Отчёт может отсутствовать или оказаться неполным. Сохраняйте [код выхода аудита](docs/INTEGRATIONS.md#ci-finalization) отдельно от статуса загрузки файлов в CI.

## Команды

| Команда | Что делает |
| :--- | :--- |
| `audit` | [Сверяет план, результаты и файлы](docs/REPRODUCE.md) без запуска кода проекта. |
| `verify` | Проверяет [квитанцию](docs/RECEIPTS.md) по доверенному хешу её типизированного содержимого. Для корректной квитанции с итогом `FAIL` код проверки может быть 0. |
| `demo` | Запускает два фиксированных теста Python и записывает результат в локальный журнал. |
| `run-profile` | Выполняет [33 модульных теста DataLab SDK](docs/SDK-UNIT-PROFILE.md) на закреплённом коммите в отдельном клоне. |

Для последних двух команд нужен [подготовленный Linux-хост](docs/QUALIFICATION.md) с доступными обычному пользователю пространствами имён, Bubblewrap, `prlimit`, Git и Python 3.12. Произвольные команды запуска тестов не принимаются. Учитывайте [ограничения](docs/KNOWN-LIMITATIONS.md) при выборе сценария.

## Разработка

Выполняйте команды из корня репозитория на Linux x86-64 с Go 1.26.12, Git и Python 3.12. Зависимости Go включены в исходники. Закрытые подмодули для этих проверок не нужны.

<details>
<summary><strong>Собрать утилиту для разработки и выполнить открытые проверки</strong></summary>

```bash
export GOTOOLCHAIN=local GOWORK=off GOENV=off GOPROXY=off
out=$(mktemp -d)
CGO_ENABLED=0 go build -mod=vendor -trimpath -buildvcs=false \
  -ldflags="-buildid= -X main.version=0.1.0-dev -X main.commit=$(git rev-parse HEAD)" \
  -o "$out/argus" ./cmd/argus
"$out/argus" --version
python3 -B scripts/regressions.py --go "$(command -v go)"
go vet -mod=vendor ./...
python3 -B scripts/check_cli.py "$out/argus"
python3 -B scripts/regressions.py
```

</details>

[Архитектура](docs/ARCHITECTURE.md) · [Совместимость SDK](docs/SDK-COMPATIBILITY.md) · [Состояние реализации](docs/STATUS.md) · [Как внести вклад](CONTRIBUTING.md) · [Поддержка](SUPPORT.md)

Код Argus распространяется по лицензии [Apache-2.0](LICENSE). Зависимости сохраняют собственные лицензии и [уведомления](NOTICE). У [закрытых модулей](docs/REPOSITORIES.md) отдельные условия.

[Полное ТЗ и критерии приёмки Argus v0.1.0](docs/SPECIFICATION.ru.md)

---

<p align="center">
  <strong>Argus</strong> &nbsp;·&nbsp; <a href="https://github.com/Animus-OSC/argus-sdk">Argus SDK</a> &nbsp;·&nbsp; <a href="https://github.com/Animus-OSC/luka-sdk">Luka SDK</a>
  <br />
  <sub><a href="https://github.com/Animus-OSC">ANIMUS OSC</a> &nbsp;·&nbsp; <a href="CONTRIBUTING.md">Как внести вклад</a> &nbsp;·&nbsp; <a href="SECURITY.md">Безопасность</a> &nbsp;·&nbsp; <a href="LICENSE">Лицензия · Apache-2.0</a></sub>
</p>
