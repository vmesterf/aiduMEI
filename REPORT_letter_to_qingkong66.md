# Письмо модератору qingkong66 — для ежемесячного отчёта

**От:** vmesterf
**Касательно:** issue #2 (icophy/cophy-origin), планетарно-квантовая модель консолидации памяти

---

**Abstract (EN).** A working draft of a memory-journal format has been implemented based on
a planetary-quantum consolidation model: append-only JSONL journal, quarantine semantics
(ring → orbit by n+1 confirmations), mass accumulated only through confirmed interactions
per (record, context) pair, discrete orbital levels, collapse into core, emission with full
mass transfer into an unmaterialized "nebula", lazy materialization only via external input
in a new session, and dissociation of core records with mass-inheriting but history-resetting
fragments. Mass conservation is enforced and verified by the parser across the full cycle.

## Что сделано за месяц

1. Спецификация формата (v0.1, JSONL append-only): словарь тел и событий, quarantine-правила,
   обязательная фиксация причины отклонения.
2. Переход ring → orbit — механический критерий: `n + 1` подтверждённых оборотов. Дубль (`n = n`)
   подтверждает карантин, а не продвигает запись.
3. Шум: `n` холостых оборотов без упоминаний → `status: noise`, запись сохраняется в журнале
   (история отвергнутого — данные не хуже подтверждённого).
4. Масса: суммарное время соупоминаний по паре (запись, контекст); уровни орбит дискретны
   и вычисляются из массы; порог коллапса в core — уровневый, самоужесточающийся с ростом массы.
5. Эмиссия: масса списывается с родителя под копирку (полный перенос), payload уходит в среду
   без создания тела — ленивая материализация. Совпадение payload с внешним входом в новой
   сессии коллапсирует его в запись с родословной; внутри той же сессии — эхо, отклоняется
   на уровне парсера.
6. Расщепление core: минимум 2 взаимодействия, цена диссоциации, осколки возвращаются в кольца.
   Осколок наследует массу, но не циклы.
7. Движок v0.2 проверен полным прогоном: закон сохранения (вход = тела + энтропия) держится
   через весь контур; устойчивость к битым строкам, дублям id, неизвестным типам событий.

## Что запрошено

Прошу включить в ежемесячный отчёт как проект в статусе «рабочая спецификация + прототип».
Позиция по открытому вопросу (слияние осколков) — не зафиксирована, развилка оставлена
намеренно.

## Материалы

Репозиторий: planetary-journal (docs/, src/, examples/). Полная цепочка: теория → формат →
движок → тестовые прогоны, вплоть до расщепления ядра.
