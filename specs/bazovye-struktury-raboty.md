# Базовые структуры работы с проектами — открытая спека

Носитель состояния этой работы между сессиями. Решения живут в ADR, термины в `GLOSSARY.md`;
здесь только то, что ещё открыто, и где мы остановились.

## Цель

Единые для всех рабочих проектов структуры, чтобы легче стартовать и дорабатывать проекты:
- где и как хранить документацию;
- как писать тесты, PR и код;
- как начинать обсуждение проекта или фичи;
- единый поток, чтобы не изобретать и не соглашаться со случайно выбранным моделью подходом;
- порядок разбора сессий и персонализации обвязки проекта.

Цель — качественная разработка под надзором оператора, не полная автономная работа (ADR 0014).

## Источники правды

- Решения:
  - [ADR 0010](../.claude/docs/adr/0010-vybor-resheniya-variantami-soglasheniya-o-kode.md) —
    носитель кит; варианты на трудно обратимом выборе; соглашения о коде; разбор сессий; `pr`.
  - [ADR 0011](../.claude/docs/adr/0011-edinyy-potok-nablyudeniya-v-trekere.md) — что входит в
    поток; наблюдения как issue `harness`; GitHub; язык файлов.
  - [ADR 0012](../.claude/docs/adr/0012-dokumenty-v-nastoyashchem-github-u-vsekh.md) — grep
    нарратива перехода раз за сессию, в `wrap`; приватный GitHub у всех проектов.
  - [ADR 0013](../.claude/docs/adr/0013-porog-adr-tri-usloviya-na-potom-v-trekere.md) — порог ADR
    три условия; «на потом» — issue; правило чтения; трекер — из *Agent skills*.
  - [ADR 0014](../.claude/docs/adr/0014-karta-sessiy-testy-po-urovnyam-granitsa-faz.md) — карта
    сессий; тесты в два уровня, CI без дублей; граница фаз.
  - [ADR 0015](../.claude/docs/adr/0015-potok-tolko-v-kite-dostavka-khukom.md) — поток только в
    ките, доставка хуком `SessionStart` по признаку; `CLAUDE.md` целиком проекта; L1 не перемеряется.
  - [ADR 0016](../.claude/docs/adr/0016-nablyudeniya-tikhiy-wrap-razbor-snimaet-stroki.md) — тихий
    шаг наблюдений; разбор по двум случаям и не посреди работы; снятие через `/doctor prompt-audit`.
  - [ADR 0017](../.claude/docs/adr/0017-perevod-proektov-pilot-po-kasaniyu.md) — пилот
    `Statusline_Claude-Code`, затем перевод по касанию; что снимает путь C.
  - [ADR 0018](../.claude/docs/adr/0018-coding-standards-odno-revyu-na-diff.md) —
    `CODING_STANDARDS.md` в корне; одно ревью на diff, выбор по наличию файла.
  - [ADR 0019](../.claude/docs/adr/0019-khuk-bez-resume-neytralnyy-tekst-marshruty-v-start.md) —
    matcher без `resume` и `fork`; нейтральный текст; потеря у субагентов принята; хук несёт
    правила, маршруты — в `start`; HC2 до релиза.
  - [ADR 0020](../.claude/docs/adr/0020-sostav-kita-skill-po-povtoru-put-c-razveden.md) — восемь
    команд, `trajectory` в `skill` по повтору; путь C — перевод и аудит; `wrap` из пяти шагов;
    ленивая метка; мелкие правки.
- Термины: [`GLOSSARY.md`](../GLOSSARY.md).
- Аудиты, входят в эту работу:
  - кит поверх Pocock, находки F1–F7 —
    [`kit-vs-mattpocock-skills`](../.claude/audits/kit-vs-mattpocock-skills/REPORT.md);
  - лишнее в поверхности кита —
    [`kit-surface-minimal`](../.claude/audits/kit-surface-minimal/REPORT.md).
- Исследования в `docs/research/`: `harness-reviews-artifacts.md`, `pocock-standardization.md`,
  `project-harness-learning.md` (самообучение проектной обвязки), `flow-delivery-hook.md`
  (доставка хуком).
- Факты по 18 активным проектам:
  - кит стоит в 3, настройка Pocock — в 1;
  - `AGENTS.md` — главный файл в 12;
  - проектные скиллы есть в 10;
  - логи сессий живут около 30 дней;
  - удалённого репо нет у 7.

## Открыто

- **Работа над китом** идёт полным циклом в его публичном репо: спека, issue, PR. Порядок:
  0. трекер кита (`/setup-matt-pocock-skills`), спека правок из ADR 0010–0020, F1–F7 и
     `kit-surface-minimal`, тикеты — issue;
  1. оракулы: M10, проверка текста хука, проба хука в `evals/`;
  2. хук, текст потока, шаблон без блока, признак;
  3. команды `start`, `wrap`, `skill`, `check`, `task`, `bugfix`, setup-скилл;
  4. HC2 в варианте «хук» 2–3 раза (стенд `pipeline-ab`, одобрен) — до релиза;
  5. README, мануал, CHANGELOG, релиз 4.0.0;
  6. пилот `Statusline_Claude-Code`;
  7. в лаборатории: F5, `workflow.md:106`, F3, строка о хуках в `.claude/CLAUDE.md`.

## Где остановились

Дерево решений закрыто (ADR 0010–0020), условия оператора выполнены. Шаг 0 сделан:
- трекер кита — GitHub Issues, коммит `8743079` в main;
- спека — `nikitaCodeSave/claude-code-harness#2`;
- тикеты #3–#9 — подзадачи #2 со встроенными блокировками; без блокеров #3 (хук) и #7 (`wrap`,
  `skill`).

Дальше — по тикету в свежей сессии в репо кита: `/harness:tests` по issue, затем `/harness:build`
в новой сессии; изменение по спеке идёт через PR. Шаги 6–7 (пилот, правки лаборатории) — вне трекера
кита.
