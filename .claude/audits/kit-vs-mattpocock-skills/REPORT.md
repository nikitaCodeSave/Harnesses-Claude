# Аудит: кит `harness` поверх `mattpocock-skills` — что в своём слое лишнее

- **Дата:** 2026-11-29
- **Объект:** кит `harness` 3.4.0 (`claude-code-harness` @ `6d74cb6`), `mattpocock-skills` 1.3.2
  (@ `a496f55`, маркетплейс на `bbadaa6`, версия та же), лаборатория @ `ed51795`, Claude Code 2.1.332.
- **Источник правды по Pocock** — сам плагин, а не страница `aihero.dev/skills`. Она отстаёт: в
  «Featured» там `/domain-model`, `/to-prd`, `/to-issues` — имена до переименований. Кит
  везде пишет текущие имена.
- **Метод:** построчно прочитаны все `SKILL.md` и шаблоны кита и пересекающиеся с ними скиллы
  Pocock; механические оракулы кита; две headless-пробы во временных репозиториях
  (`probe-*.log` рядом, $0.41 на обе).

## Итог

Над Pocock у кита почти нет лишнего. Где кит расходится с Pocock, у расхождения есть
названное основание: замер `pipeline-ab`/`guard-ab` или ADR оператора. Это интервью и сборка в
одной сессии, независимые приёмочные тесты, ревью только на корректность, один исполнитель и
отказ от `/tdd`. Ядро кита у Pocock аналога не имеет: permissions, компонентные `CLAUDE.md`,
`AGENTS.md`, авто-память, жизненный цикл артефактов.

Лишнее нашлось в трёх местах:
1. **Внутри своего же слоя.** Две команды повторяют строки шаблона, а замер N/C показал, что
   команды качества сверх шаблона не дают.
2. **На шве с Pocock.** Две дороги сборки тикета. Шестнадцать имён чужих скиллов, не закрытых
   проверкой. Причина deny `/tdd` записана устаревшая.
3. **В собственных правилах лаборатории.** Правила противоречат киту, который лаборатория
   обосновывает.

## Механика

| Оракул | Результат |
|---|---|
| `evals/mech/kit_consistency.sh` (M1–M9) | все PASS, exit 0 |
| `claude plugin validate .` (кит) | passed |

## Карта пересечений

Контекст в проекте всегда занимают шаблон `CLAUDE.md` (~770 слов) и описание setup-скилла.
Девять команд кита — user-invoked, пока их не набрали, контекст они не занимают. У Pocock
always-on 11 описаний model-invoked скиллов. `tdd` — среди них даже под deny: он есть в
init-списке скиллов пробы.

| Компонент кита | Аналог | Пересечение | Основание версии кита | Вердикт |
|---|---|---|---|---|
| `harness` §1–4, §6–8: CLAUDE.md, settings, компоненты, `AGENTS.md`, память | `/init`; `setup-matt-pocock-skills` трогает только трекер, метки и domain docs | нет | правила загрузки CC, замер шаблона | ядро, оставить |
| `harness` §5: обёртка над Pocock | `setup-matt-pocock-skills` | обёртка | — | частично устарел (F1, F3) |
| `/harness:start` | `/ask-matt` | Pocock-маршруты (`start:26-28, 39, 43-45, 57-58`) — сжатая копия `ask-matt`; разбор состояния репо уникален | ADR 0003: навигация | копия без проверки (F2) |
| `/harness:task` | `/grill-with-docs` → `/to-spec` → `/implement` | другой поток | `pipeline-ab`: 9/9 у шаблона, 8/9 через команду | дублирует строку шаблона (F4) |
| `/harness:bugfix` | `diagnosing-bugs` (model-invoked, для трудных багов) | его подмножество | testing rule 5 | дублирует строку шаблона (F4) |
| `/harness:tests` | нет; у Pocock тесты пишет исполнитель | противоречит «Horizontal slicing» в `tdd` | 9/9, независимый оракул | уникален, оставить |
| `/harness:build` | `/implement` | замещает его | 9/9 | оставить; см. F1 |
| `/harness:check` | встроенный `/code-review`; ось Spec в `mattpocock-skills:code-review` | частично | `guard-ab`; «fix-all раздувает код» | оставить |
| `/harness:wrap` | `domain-modeling` (глоссарий и ADR по ходу); `/handoff` — о другом | шаги 1–2 — страховка от узкого порога ADR у Pocock (ADR 0009); шаг 4 уникален | ADR 0006/0009, не измерено | оставить |
| `/harness:skill` | `writing-for-agents`, `skill-creator` | форму отдаёт им | ADR 0003, не измерено | оставить, низкий приоритет |
| `/harness:trajectory` | `/retro` (категории Tool economy, Navigation) | частично | не измерено | F6 |
| *Project knowledge*: «Before changing an area, read…» (`CLAUDE.md:62`) | `docs/agents/domain.md` от setup Pocock | правило чтения записано дважды; у кита плюс «skip deprecated» | ADR 0006 | F7 |

## Находки (по убыванию веса)

### F1. Две дороги сборки тикета — CONFIRMED (по тексту)

Шаблон (`templates/CLAUDE.md:32`), `/harness:start` (`start:37`) и мануал ведут тикет через
`/harness:tests` → `/harness:build`. Другие файлы называют дефолтом `/implement`:
- `harness/SKILL.md:191`: «one `/implement` per ticket is» [the default];
- `harness/SKILL.md:188-190` и `README.md:139`: deny `/tdd` объяснён через `/implement`;
- `README.md:78`: `/implement` в списке process tools;
- лаборатория: `workflow.md:106` и таблица на строке 100.

`/implement` у Pocock — это `tdd` на швах, `code-review` и commit. Независимых тестов и
read-only проверки в нём нет. Поток с `/implement` по тикету мерился в многосессионном стенде
`pipeline-ab`: на фичах, которые помещаются в одну сессию, 2/3 при ×11 к цене. Сессия, которая ставит кит, читает §5 и ведёт оператора по одной дороге, а `start` — по
другой.

**Правка:** одна дорога — `/harness:tests` → `/harness:build`. `/implement` из §5, README и
`workflow.md` убрать или назвать не-дефолтом. Это правка кита — сначала спросить.

### F2. Шестнадцать имён Pocock в ките не закрыты проверкой — CONFIRMED

В `SKILL.md` и шаблоне кита стоят имена, совпадающие с именами скиллов Pocock. Под
`code-review` кит имеет в виду встроенный. Вот они: `ask-matt code-review grill-me grill-with-docs handoff implement
implement-spec retro setup-matt-pocock-skills tdd to-questionnaire to-spec to-tickets triage
wait-what wayfinder`. M8 проверяет только `/harness:*`. Сейчас все имена живые.

Но Pocock переименовывает скиллы постоянно: `to-prd`→`to-spec`, `to-issues`→`to-tickets`,
`diagnose`→`diagnosing-bugs`, `decision-mapping`→`wayfinder`, `review`→`code-review`,
`writing-great-skills`→`writing-for-agents`, `CONTEXT.md`→`GLOSSARY.md`. Каждое переименование —
в `CHANGELOG.md` плагина. Установка — с `autoUpdate: true`, тегов нет. Очередное переименование
молча сломает маршруты `start`, шаблона и мануала.

Туда же относятся семантические утверждения кита о чужом поведении. Механически их не проверить,
ниже они названы, чтобы сверять при обновлении:
- `setup-matt-pocock-skills` предлагает multi-context только по JS-сигналам — верно в 1.3.2;
- блок «Agent skills» плюс `docs/agents/` — верно;
- узкий порог ADR у `domain-modeling` — верно.

**Правка (сначала оракул):** M10 в `kit_consistency.sh` — каждое `` `/имя` `` в отгружаемом
тексте есть либо среди `/harness:*`, либо в `skills[]` манифеста Pocock, либо в явном списке
встроенных. Источник манифеста — клон маркетплейса или `gh api`.

### F3. Причина deny `/tdd` записана устаревшая — CONFIRMED по тексту; эффект — гипотеза

Кит объясняет deny так: чтобы `/implement` собирал без `tdd`. После F1 `/implement` в потоке
нет. Остаётся другая, незаписанная причина: `tdd` — model-invoked, его триггер включает «wants
integration tests», а тело называет «writing all tests first» анти-паттерном *Horizontal
slicing* (`tdd/SKILL.md:32`). Ровно это делает `/harness:tests`.

У тиммейта без user-deny (`SKILL.md:189-190` прямо это допускает) `/harness:tests` может
подтянуть `tdd` с противоположной инструкцией. **Не проверено:** у оператора deny стоит
глобально, и проба его не снимает. Проверка — прогон `/harness:tests` под `CLAUDE_CONFIG_DIR`
без deny, с подсчётом `Skill(tdd)`.

Попутно подтверждено: deny блокирует вызов, но не убирает описание `tdd` из контекста — оно есть
и в списке этой сессии, и в init пробы.

### F4. `/harness:bugfix` и `/harness:task` дублируют строки шаблона — CONFIRMED; удалять или нет — решает оператор

- `bugfix` — два предложения, по сути строка шаблона «A bug gets a failing check before the
  fix» (`CLAUDE.md:39-40`), плюс testing rule 5.
- `task` — строка *How we work* `CLAUDE.md:27`.

Замер N/C (`pipeline-ab/RESULTS.md`, HC2) показал: качества сверх шаблона команды не дают, это
навигация. По ADR 0003 навигация — законная причина, поэтому это избыток, а не дефект.

Проба (`probe-bugfix.log`, n=1, простой баг) опровергла мою гипотезу о двойной загрузке:
`diagnosing-bugs` не подтянулся. Сессия написала тест, увидела падение на симптоме
(`assert 2.0 == 3.0`), исправила, тест прошёл — то же поведение, что задаёт шаблон.

**Вариант:** `start` маршрутизирует баг так: «опиши его обычным запросом; трудный —
`/diagnosing-bugs`». Это минус одна команда. `task` дешевле оставить: он подставляет аргумент и
путь спеки.

### F5. Собственные правила лаборатории противоречат киту — CONFIRMED

Лаборатория грузит их в каждую сессию.
- `rules/docs-discipline.md:7` («Bootstrap canonical layout» с `ARCHITECTURE.md`/`CODE-MAP.md`/
  `CONVENTIONS.md`/`RUNBOOKS/`) и правило 2 (`:33`) противоречат правилу 0 того же файла (прозу с
  таблицей модулей — удалять) и киту (`SKILL.md:91,265`: no module maps or architecture
  overviews). Путь C кита (`SKILL.md:137`) помечает как дефект скопированные свод-правила `workflow.md`/
  `testing.md`/`docs-discipline.md`. В лаборатории первый лежит в `.claude/docs/`, два других —
  в `.claude/rules/`, и подаются они как «harness invariant» для любого проекта.
- `workflow.md:28` (Cold start: `/init` + bootstrap canonical docs) — то же противоречие.
- Правило 5 (Glossary first-use) в лаборатории не исполняется: `GLOSSARY.md` нет, хотя
  собственные термины есть («плечо», «стенд», «кит», L1/L2). Своему правилу лаборатория не
  следует. В проектах эту работу делает `domain-modeling` Pocock.
- Три разных порога ADR в контексте одной сессии лаборатории: `AGENTS.md` («later work must follow»), правило 6
  («>5 минут в Slack», формат с *Alternatives considered*) и узкий порог Pocock.

**Правка:** вычистить из `docs-discipline.md` bootstrap-раскладку и строки, которые она тянет;
правило 5 либо исполнить, либо снять. Это правка инварианта лаборатории, поэтому — ADR.

### F6. `/harness:trajectory` частично пересекается с `/retro` — PLAUSIBLE, низкий вес

Категории `/retro` «Tool economy» и «Navigation» — это разбор траектории в масштабе окружения.
`trajectory` правит конкретный скилл, `/retro` предлагает изменения окружения. Ни то, ни другое
лабораторией не измерено; у `/retro` есть внешний замер (2 из 7). Решения не требует, пока нет
замера.

### F7. Мелкое — nit

- **Формат ADR от двух авторов.** Pocock пишет `Status` необязательным frontmatter со значением
  `superseded by ADR-NNNN`; кит — `Status:` со значением `superseded by NNNN`. В проекте, где ADR
  пишут и `/grill-with-docs`, и `/harness:wrap`, форматы смешаются. Правило чтения «skip
  deprecated/superseded» работает с обоими, `grep` по статусу — нет.
- **Правило чтения знаний записано дважды:** `CLAUDE.md:62` и `docs/agents/domain.md` от Pocock.
- **Формат `_Avoid_`** пересказан в шаблоне, хотя им владеет `GLOSSARY-FORMAT.md` Pocock.

## Что проверено пробами

| Проба | Результат |
|---|---|
| Набранный `/code-review` при двух скиллах с этим именем (встроенный и `mattpocock-skills:code-review`) | Запускается **встроенный**: формат «🔴 Important + Failure scenario», фиксированную точку не спрашивал (`probe-code-review.log`). Строка шаблона `CLAUDE.md:43` работает как задумано. Двухосевое ревью Pocock доступно только как `/mattpocock-skills:code-review`; его описание висит в контексте, а поток кита до него не доходит. |
| `/harness:bugfix` на простом баге | `Skill` не вызывался ни разу; тест упал на симптоме, затем фикс (`probe-bugfix.log`). |

## Не проверено

- F3: подтягивает ли `/harness:tests` скилл `tdd` без deny.
- Какой `code-review` получает `Skill("code-review")` из `/implement` Pocock. Вероятно,
  встроенный — тогда Pocock-поток теряет ось Spec. Для кита после F1 это неважно.
- Обе пробы — n=1, на одном поколении модели и одной версии CC.

## Порядок правок

1. **F2** — оракул M10 в ките, до любых правок текста (rule 0: оракул раньше прозы). Это правка
   кита — сначала спросить.
2. **F1** и вместе с ним **F3** — одна дорога тикета и действующая причина deny в §5, README и
   `workflow.md`. Это правка кита — сначала спросить.
3. **F5** — чистка `docs-discipline.md` и `workflow.md` в лаборатории, с ADR.
4. **F4** — решение оператора: оставить `bugfix` как навигацию или заменить строкой маршрута в
   `start`.
5. F6, F7 — по случаю.
