# Как Matt Pocock стандартизирует процесс разработки с агентами в своих репозиториях

Что прочитано: локальный клон `mattpocock/skills` (`~/.claude/plugins/marketplaces/mattpocock`, коммит `bbadaa6` от 2026-11-27, версия 1.3.2) и, через `gh api` (read-only), репозитории `mattpocock/{sandcastle, cookout, course-video-manager, ts-reset, cohort-005-project-fork-3, dictionary-of-ai-coding, ai-hero-cli}`.
Когда: 2026-11-29. Ниже `skills:` значит путь в клоне, `<repo>:` значит путь в GitHub-репо `mattpocock/<repo>`. Интерпретация вынесена в абзацы **Интерпретация** и в последний раздел.

Что смотрел в GitHub: корневые CLAUDE.md/AGENTS.md (во всех семи); GLOSSARY.md, `docs/adr/` (список и выборочное чтение), `docs/agents/*`, `.out-of-scope/`, `.github/workflows/*`, `.claude/settings.json`, `.claude/skills/` (sandcastle, cookout, course-video-manager); `sandcastle:.sandcastle/{review,implement}-prompt.md`, `.sandcastle/CODING_STANDARDS.md` (заголовки); `cookout:docs/{coding-standards.md,routines/*}`; списки labels и число открытых issues; коммиты с «retro» (`gh search commits`) и `sandcastle` PR #1375.

## 1. Типы сессий: этапы и скиллы по порядку

Карта живёт в одном user-invoked скилле-роутере `skills:skills/engineering/ask-matt/SKILL.md`: «A **flow** is a path through the skills. Most paths run along one **main flow**, and two **on-ramps** merge onto it». Роутер обязан читать SKILL.md, а не верить своим резюме: «Before stating what a skill does or recommending a step be skipped, read that skill's SKILL.md».

| Цель сессии | Путь (по `ask-matt`, если не указано иное) |
|---|---|
| Фича, влезающая в одну сессию | `/grill-with-docs` → (если вопрос требует исполняемого ответа: `/handoff` → `/prototype` → `/handoff` назад) → `/implement` «right here, in the same context window» (внутри `/tdd` и `/code-review`) → `/pr` (model-invoked) → `/retro` |
| Сырая идея без рабочего каталога | `/grill-me`, stateless; в репо всегда `/grill-with-docs`: «strictly the better one» |
| Многосессионная сборка | `/grill-with-docs` → `/to-spec` → `/to-tickets` (у каждого тикета **blocking edges**) → либо `/implement` на тикет, «**`/clear`ing context between each one**», либо `/implement-spec`: граф задач, implementer-субагенты по **frontier**, одна **integration branch**, один `/code-review` |
| Огромное туманное усилие | `/wayfinder`: карта **decision tickets** на трекере, «**decisions, not deliverables**»; когда туман рассеялся, «it hands off, it doesn't build» и вливается в поток на `/to-spec` |
| Свой трудный баг | `/diagnosing-bugs` («refuses to theorise until it has a **tight feedback loop**»), затем `/retro` в той же сессии; если нет seam, чтобы закрепить фикс, то `/improve-codebase-architecture` |
| Входящие баги и запросы | `/triage` → agent-ready issue → `/implement`. «Tickets that `/to-tickets` produced are already agent-ready, so **don't triage them**» |
| Исследование | `/research`: фоновый агент, primary sources, Markdown-файл в репо; результат несут «*into* the main flow at `/grill-with-docs`» |
| Здоровье кода | `/improve-codebase-architecture` («every few days», `skills:docs/engineering/improve-codebase-architecture.md`); выбранный кандидат становится идеей для `/grill-with-docs`. В `course-video-manager:.github/workflows/architecture-review.yml` это cron по будням, который пропускает запуск, если открыто ≥10 issues с `source:architecture-review` |
| Улучшение harness'а | `/retro` (раздел 6), `/writing-for-agents`; in-progress `chief-of-staff` («After friction») |
| Возобновление | Отдельного resume-скилла нет. Тикет самодостаточен («the last one's context is disposable»); «`/clear` also isn't terminal: the old session stays resumable» (PHASE-BOUNDARIES.md); карта wayfinder «loaded once per session»; `/handoff` нужен, только если работа «путешествует» |
| AFK-исполнение (app-репо) | Labels `ready-for-agent` (в cvm называется `Sandcastle`), `agent:implement`, `agent:review`, `agent:update-branch` запускают workflows `agent-*.yml`; промпты лежат в `sandcastle:.sandcastle/{implement,review,merge,plan}-prompt.md` |

Предусловие для всего: `/setup-matt-pocock-skills`, «run before your first engineering flow».

**Интерпретация.** Тип сессии задаётся не ярлыком задачи, а двумя развилками: «можно ли решить всё разговором» и «влезает ли в одну сессию». Bug, research и health — on-ramps, которые порождают работу для того же main flow. Самостоятельных конвейеров у них нет.

## 2. Как стандартный поток доходит до агента

**Поток в репо не прописан.** Ни в одном прочитанном CLAUDE.md/AGENTS.md нет `grill`, `to-spec`, `to-tickets`, `ask-matt`, `retro` или `wayfinder` (grep по sandcastle, cookout, course-video-manager дал 0 совпадений). Поток приходит с плагином: user-invoked скиллы, роутер `ask-matt`, ссылки «Call the Skill tool with…» (`skills:.agents/invocation.md`).

**В репо приходит конфигурационный шов.** `/setup-matt-pocock-skills` пишет в CLAUDE.md (или в AGENTS.md, если CLAUDE.md нет) блок `## Agent skills` из трёх подразделов (Issue tracker, Triage labels, Domain docs) с указателями на `docs/agents/issue-tracker.md`, `triage-labels.md`, `domain.md` (`skills:skills/engineering/setup-matt-pocock-skills/SKILL.md`, шаг 4). Блок есть в skills, sandcastle, course-video-manager и cohort-005. В cvm в блок добавлены свои подразделы: «Landing a change», «Verifying a change in the real app». `domain.md` велит: «If any of these files don't exist, **proceed silently**».

Hard и soft зависимости от этого шва разведены ADR: указатель «run `/setup-matt-pocock-skills` if not» ставится только там, где без конфигурации «output is wrong, not just fuzzy» (`skills:.agents/adr/0001-…`).

| Репо | Steering-файл | Размер | Содержание |
|---|---|---|---|
| skills | CLAUDE.md; AGENTS.md: symlink на него | 33 стр., 4.2 KB | правила сопровождения каталога: бакеты, манифест, docs-страницы, синхронизация `ask-matt`, запрет em-dash, «start it with a fresh context window» |
| sandcastle | CLAUDE.md и AGENTS.md, две одинаковые копии | 41 стр., 5 KB | команды (`typecheck`, `test`, скилл `verify`), gotcha про TS7, releasing → `docs/agents/releasing.md`, changesets, правила user docs, которые держит `tests/docs-guide.test.ts` |
| cookout | CLAUDE.md = `@AGENTS.md` | 32 стр., 14.8 KB; одна строка-пункт про `pnpm check` занимает 6.9 KB | механика check/landing/CI/release, указатели на `docs/coding-standards.md`, `docs/adr/`, `docs/lint-opt-outs.md`, `docs/verification.md` |
| course-video-manager | только CLAUDE.md | 81 стр., 13 KB | `## Agent skills`, логи dev-сервера, layout, Testing, Checks, Coding standards, CLI `cvm` |
| ts-reset | CLAUDE.md | 5 стр. | pnpm, entrypoints, `pnpm typecheck` |
| cohort-005-project-fork-3 | CLAUDE.md = AGENTS.md | 19 стр. | порядок проверок, таблица симптомов, `## Agent skills` |

Доктрина задана в `skills:skills/engineering/retro/SKILL.md`: CLAUDE.md/AGENTS.md «should be used incredibly sparingly, usually only for **navigation pointers** to other files». Скиллы предназначены для «docs (since their description goes into the agent's context window), or for user-invoked commands».

Что лежит в `docs/agents/` помимо трёх файлов от setup: процедуры конкретного репо. Это `course-video-manager:docs/agents/{merging.md, testing.md, backlog.md}` и `sandcastle:docs/agents/{releasing.md, adding-an-agent-provider.md}`. Проектные скиллы лежат в `.claude/skills/`: в cvm это `verify-cvm`, `deploy-migration`, `to-prd-project`, `to-issues-project` и ещё пять, в sandcastle (`.agents/skills/`) это `verify` и `pre-release`, в ts-reset `research-ts-decisions`.

**Согласованность между репо** обеспечивается только повторным запуском setup-скилла. В CHANGELOG 1.3.2 несколько раз встречается «Re-run `/setup-matt-pocock-skills` to refresh `docs/agents/`». Проверочного режима нет, это отклонено: «run `/setup-matt-pocock-skills` and tell it to verify your current setup» (`skills:.out-of-scope/setup-skill-verify-mode.md`). Факт дрейфа: `docs/agents/domain.md` в sandcastle и в cvm совпадают со *старым* шаблоном: в них ещё есть em-dash и «The producer skill (`/grill-with-docs`)» вместо текущего `/domain-modeling` (сверено через `diff` с `skills:…/setup-matt-pocock-skills/domain.md`).

**Интерпретация.** Доктрина «steering file содержит только указатели» соблюдается в skills, sandcastle, ts-reset и cohort. Её нарушают два самых активных app-репо: в cookout и cvm AGENTS.md/CLAUDE.md весят 13–15 KB и описывают механику CI. Единый стандарт держится за счёт плагина и шва `## Agent skills` + `docs/agents/`, а не за счёт одинаковых CLAUDE.md. Содержимое шва между репо дрейфует молча.

## 3. Порог ADR на практике и где живут идеи «на потом»

Правило из `skills:skills/engineering/domain-modeling/ADR-FORMAT.md`: ADR предлагается, только если выполнены все три условия: «**Hard to reverse**», «**Surprising without context**», «**The result of a real trade-off**». Шаблон: заголовок и «1-3 sentences», а «An ADR can be a single paragraph». Каталог создаётся лениво. Статус опционален.

| Репо | Файлов в `docs/adr/` | Что решают |
|---|---|---|
| skills (`.agents/adr/`) | 2 | hard и soft зависимость от setup; поставка плагином |
| sandcastle | 24 (номера до 0024, 0005 дважды, 0013 нет) | семантика публичного API: per-step timeouts, resume/fork, worktree locking, sandbox providers |
| course-video-manager | 64 (номера до 0061, дубли 0008, 0043, 0046) | домен и архитектура (sidecar, recorder, storage roots) плюс процесс (`0008-agent-implement-zero-commit-runs`, `0046-tests-share-one-postgres-container…`) |
| cookout | 128 (номера до 0163; репо создан 2026-11-22, ADR 0001 датирован 2026-11-22, ADR 0163 датирован 2026-11-28) | очень мелкие решения, включая CI и процесс: `0030-time-budgets-warn-and-never-block`, `0113-a-local-check-runs-only-what-the-change-reaches…`, `0127-a-worker-lands-its-own-pull-request…`, `0128-a-red-v1-is-reverted-after-30-minutes`, клавиатурные сочетания |

В cookout у ADR есть датировка и цитата решения («Matt, 2026-11-23: "…"»), а также `Supersedes ADR 0013`. Дубли номеров ловит CI-job `adr-numbers` (`cookout:docs/adr/0139-…`). В skills ADR 0002 дописывается секциями «## Update, 2026-08-05», «Update, 2026-10-07» и «Update, 2026-10-08», то есть принятый ADR редактируется.

Идеи «на потом» лежат в нескольких местах:
- **Issues в трекере с triage-ролями** `needs-triage / needs-info / ready-for-agent / ready-for-human / wontfix` (`skills:docs/agents/triage-labels.md`). Открытых issues и PR: skills 261, sandcastle 143, cvm 110, cookout 16. `needs-info` закрывается через 14 дней (`skills:.github/workflows/needs-info.yml`), `needs-triage` ставится автоматически (`triage-label.yml`).
- **`.out-of-scope/`** хранит только отказы: «Only when an **enhancement** (not a bug) is *rejected* as `wontfix`», «One file per **concept**, not per issue», в каждом файле есть раздел «Prior requests». Отложенное сюда не пишется: «Avoid referencing temporary circumstances… those aren't real rejections, they're deferrals» (`skills:skills/engineering/triage/OUT-OF-SCOPE.md`). Используется в skills (8 файлов), sandcastle (8) и ts-reset (6).
- **Карта wayfinder**: разделы «Not yet specified» (туман, «graduates as the frontier advances») и «Out of scope» («closed, never graduates»).
- **Каталоги-черновики**: `sandcastle:{ideas/, plans/, research/}`, `course-video-manager:{docs/plans/, docs/research/, plans/backlog}`.
- **Планка для изменения скилла** (`skills:SCOPE.md`): «**Observed failure.** It describes something that went wrong in a real session… A hypothetical improvement… does not clear this part». И ещё: «Reactions and +1 comments do not count».

**Интерпретация.** Трёхкритериальный порог не самоисполняется. Где решения записывает агент под постоянным надзором (cookout, chief-of-staff), ADR становятся журналом мелких решений: больше 120 за неделю. Где пишет человек (sandcastle), их около двух десятков за 8 месяцев. Основной носитель «на потом» — трекер. `.out-of-scope/` существует для дедупликации отказов, а не для бэклога.

## 4. Тесты и CI: что идёт на PR и как длинные наборы вынесены из inner loop

- **skills.** На PR запускается только `check.yml`, проверка парсинга frontmatter всех SKILL.md (`scripts/check-frontmatter.mjs`: «the parser the `skills` installer uses»). Релиз собирается через changesets (`release.yml`).
- **Правило в скилле** (`skills:skills/engineering/implement/SKILL.md`): «Run typechecking regularly, single test files regularly, and the full test suite once at the end».
- **course-video-manager.** Используются два уровня (`docs/agents/testing.md`): «Two tiers, on purpose — don't run a package's full suite… by hand while iterating». Выбор тестов ручной: «deliberately manual rather than diff-derived — no `turbo --affected`, no vitest `--changed`». Шапка `test.yml` поясняет: «docs/agents/testing.md tells every agent to stay targeted locally because this workflow runs the whole suite on every PR — so this file is what makes that instruction true». Там же docs-only fast path, шардирование `@cvm/local` на 4 части, единственный required context `check` и lint-ratchet с `lint-baseline.json`, «the shrink-only record of violations that predate a rule».
- **sandcastle.** `ci.yml` гоняет format, typecheck, build, `api:report --check` (изменение отчёта «CODEOWNERS routes to Matt»), lint ratchet и coverage floor, плюс отдельные jobs на Windows и macOS. Набор с реальными Docker/Podman (`npm run test:local`) в CI не запускается вовсе: «before merging the changesets **Version Packages** PR, run `npm run test:local` (real Docker and Podman; CI never runs it)» (CLAUDE.md). `lint-shrink.yml` после каждого push в main понижает baselines и поднимает floor, а изменения оформляет PR-ом: «It never pushes to main».
- **cookout.** Объём локального прогона решает скрипт: «`pnpm check` runs… what the change since origin/v1 reaches; the script decides, not you» (AGENTS.md, ADR 0113: `vitest related`, без lint/types, потому что их уже прогнал pre-commit hook). e2e на Docker идёт только в CI (ADR 0088, затем 0132). Бюджеты времени только предупреждают: «A check over its budget never fails `pnpm check` or CI»; причина: «A failing budget turns runner noise and slow drift into a blocked merge» (ADR 0030). `pnpm budgets`: «An over-budget stage is a defect ticket… it is never a failure on time alone». Ослабление lint-конфига блокируется, разблокировать может только trailer `Lint-approved-by:` (ADR 0109).

**Интерпретация.** Общая схема одна: целевые тесты локально, исчерпывающий прогон в CI, и CI есть единственный gate. Вместо жёстких порогов три механизма: (а) ratchet от измеренного состояния main (baseline только уменьшается, floor только растёт, сдвиг автоматическим PR); (б) бюджеты времени только предупреждают; (в) тяжёлые наборы вынесены в CI или в явный релизный шаг. Как выбирать локальные тесты, единого ответа нет: cvm выбирает вручную и прямо отвергает diff-derived выбор, cookout выбирает скриптом по import-графу.

## 5. Границы фаз и длинный контекст

`skills:skills/engineering/ask-matt/PHASE-BOUNDARIES.md`, дословно:

- Где решать: «The **phase boundary** is the gap between two phases, and it is the only place this decision belongs. Mid-phase there is no decision to make: continue, or split the work that's left into subagents. Compacting mid-phase makes the agent lose the thread.»
- Дерево: «Work top to bottom at the boundary. The first **yes** wins.»
  1. «**Can you continue in this session?** … the next phase needs this phase as a **primary source**, or you have enough smart zone left (~150k tokens)… Continue costs nothing and loses nothing, so rule it out before anything else.»
  2. «**Is the context irrelevant to what comes next?** … If so, **`/clear`**.» Цена ошибки: «Clear a *relevant* context and you lose the **why** behind what you built».
  3. «**Do you need to hand off?** `/handoff` is narrow»: new harness, new directory or repo, colleague, side task found mid-phase. «That list is the whole clause.»
  4. «**Can the task be done AFK?** … Then send it to a **subagent**… Automated review is the standard case».
  5. «**Otherwise, `/compact`.** … Pass it an instruction (`/compact we're going to QA this area`)». «`/compact` is the **default, not the first reach**. … The failure mode when people start here is a fresh session that is confidently wrong about a decision the summary flattened.»
- Обоснование: «Every move except **Continue** turns a **primary source** into a **secondary source**». «These are judgement calls… The value is in asking them **in order**».

Связанные факты:
- `ask-matt`, Context hygiene: «Keep steps 1–3 in **one unbroken context window** (don't compact or clear until after `/to-tickets`)»; «Run `/retro` in the session it's looking back on, before you clear».
- `/handoff` (`skills:skills/productivity/handoff/SKILL.md`, 16 строк) пишет файл в `$TMPDIR` с разделом «suggested skills». Правило: «Do not duplicate content already captured in other artifacts (specs, plans, ADRs, issues, commits, diffs). Reference them by path or URL instead». In-progress `claude-handoff` запускает файл через `claude --bg --name …`.
- Субагенты: «Every skill that dispatches a subagent says to start it with a fresh context window» (skills CLAUDE.md). В `implement-spec` общение «primarily through **context pointers**», exploration-субагент сохраняет заметки «in a directory outside the repo». Защиту от рекурсии субагентов Pocock считает задачей harness'а: «The harness should be responsible for stopping infinite subagent loops, not skills» (`.out-of-scope/subagent-recursion.md`).
- В `cookout:.claude/settings.json` стоит `"autoCompactWindow": 300000`, что вдвое больше «~150k» из PHASE-BOUNDARIES.

## 6. Как он улучшает окружение по итогам сессий

`skills:skills/engineering/retro/SKILL.md` (44 строки, user-invoked) задаёт семь категорий: Navigation, Automated checks, Coding standards, Global AGENTS.md, Tool economy, No-ops, Information access. Куда идёт находка:
- **Механическое нарушение становится проверкой**: «a **mechanical** one (a fixed syntactic pattern, a banned API, an import shape, a file-location rule) gets a deterministic check, full stop… Default to building the check over writing the rule».
- **Суждение идёт в стандарт для ревьюера**: «Reserve `CODING_STANDARDS.md` for genuine **judgement calls**». Обоснование: «the review agent should be responsible for imposing coding standards, not the implementation agent»; `CODING_STANDARDS.md` «is read during review, not implementation».
- **Существующая проверка**: «a check that already exists but sits unwired or silently broken is the finding, not a reinvention». Отсутствие guardrail тоже находка: «an un-linted repo is a standing missed opportunity».
- **AGENTS.md** нужен в основном для navigation pointers; категория «Global AGENTS.md» выносит steering в standards или checks.
- Retro только предлагает, применяет человек. Docs-страница (`skills:docs/engineering/retro.md`) признаёт слабое место: «It does not audit the lint rules, hooks, or CI jobs it proposed last month», и предупреждает, что запуск после каждой сессии «mostly produces rules nobody needed».
- `chief-of-staff` (in-progress) запускает retro «on about one in five of your subagents' sessions… Pick first the ones where something went wrong», а после трения спрашивает: «what would have made that easier?»

Как это выглядит в его репо:
- `sandcastle` PR #1375 «Retro follow-up»: новый источник lint ratchet `ratchet/match-object-undefined` с unit-тестом и доказательством до и после (`npm run lint` exit 1 → exit 0), плюс раздел «New-file budget» в `.sandcastle/CODING_STANDARDS.md` с пометкой «needs your review».
- `cookout` коммит `6c24234`: две строки в AGENTS.md (одобрение доменных терминов, работа в worktree) с пометкой «From the ticket-4 retro». ADR 0026 вырос из наблюдения «The #7 implementer ran `pnpm fix` 26 times»: в AGENTS.md появилась строка, а вывод hook'а был урезан до одной диагностики.
- `course-video-manager:.claude/settings.json`: PreToolUse-hook `block-npx-tsc.sh`, то есть механическое правило, превращённое в hook.
- Где лежат стандарты: в sandcastle `.sandcastle/CODING_STANDARDS.md`, и его читает ревью-промпт («@.sandcastle/CODING_STANDARDS.md»). cvm перенёс файл в корень, сознательно: «Read it while writing code, not only while reviewing it… It sits at the repo root rather than in `.sandcastle/` for that reason». cookout держит `docs/coding-standards.md`: «The judgement calls that no check makes. Everything mechanical is a check in `pnpm check`», с указанием «Read it before writing code».

**Интерпретация.** Правило «механическое → проверка» соблюдается последовательно и с доказательством, что проверка способна упасть. Правило «стандарты только ревьюеру» в двух из трёх app-репо отменено: стандарт читают и при написании кода. Строки в AGENTS.md из retro всё равно появляются. Порог изменения у него — одно наблюдённое падение в реальной сессии (SCOPE.md), а не повторяемость. Лаборатория требует большего: single-incident в invariant не превращается.

## Что брать в кит как есть / что не брать

Брать:
1. **Упорядоченное дерево границ фаз** (Continue → `/clear` → `/handoff` только по четырём триггерам → субагент для AFK → `/compact` с инструкцией), с решением только на границе и с объяснением через primary и secondary source. Число «~150k» брать не надо: cookout у него же работает с `autoCompactWindow: 300000`. Источник: `skills:…/ask-matt/PHASE-BOUNDARIES.md`.
2. **Классификацию находок retro**: механическое становится проверкой, которая падает; суждение идёт в стандарт; CLAUDE.md — указатели; «неподключённая существующая проверка — это и есть находка». Ложится на `/harness:wrap` и `/harness:trajectory`. Источник: `skills:…/retro/SKILL.md`, пример `sandcastle` PR #1375.
3. **Два уровня тестов**: целевые локально, исчерпывающие в CI; комментарий в CI-workflow делает инструкцию правдой. Без чисел и без выбора способа таргетинга. Источник: `course-video-manager:docs/agents/testing.md` и `.github/workflows/test.yml`.
4. **Ratchet от состояния main вместо порогов**: baseline только уменьшается, floor только растёт, сдвиг автоматическим PR. Источник: `sandcastle:.github/workflows/lint-shrink.yml`, `course-video-manager:lint-baseline.json`.
5. **Бюджеты времени только предупреждают, превышение становится тикетом.** Источник: `cookout:docs/adr/0030-time-budgets-warn-and-never-block.md`.
6. **`.out-of-scope/<concept>.md` с разделом «Prior requests»**, только для отказов, не для отложенного. Источник: `skills:…/triage/OUT-OF-SCOPE.md`; используется в трёх его репо.
7. **Тройной критерий ADR и ленивое создание каталога.** Источник: `skills:…/domain-modeling/ADR-FORMAT.md`. В паре с напоминанием, что критерий не самоисполняется: в cookout больше 120 ADR за неделю.
8. **Шов «блок указателей в CLAUDE.md + `docs/agents/*`» с правилом «proceed silently», если файлов нет, и с разделением hard и soft зависимостей.** Источник: `skills:…/setup-matt-pocock-skills/{SKILL.md,domain.md}`, `skills:.agents/adr/0001-…`. Дрейф копий (sandcastle и cvm отстают от шаблона) показывает, что кит должен проверять совпадение с шаблоном, а не надеяться на перезапуск setup.

Не брать:
9. **Датированную историю в рабочих документах и правку принятого ADR дописыванием.** Примеры: «Matt, 2026-11-23» в `cookout:docs/coding-standards.md`, «Write history, not the present» у `chief-of-staff`, секции «## Update, 2026-…» в `skills:.agents/adr/0002-…`. Это прямо противоречит правилу лаборатории (docs-discipline, правило 3; ADR 0007).
10. **AGENTS.md, пересказывающий механику CI** (`cookout:AGENTS.md`: 14.8 KB, одна строка 6.9 KB), и **порог «одно наблюдённое падение»** для изменения правил (`skills:SCOPE.md`). Первое противоречит его же доктрине из `retro`. Второе слабее планки лаборатории: single-incident в invariant не превращается.
