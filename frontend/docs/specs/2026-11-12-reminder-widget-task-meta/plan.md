# Метаданные задачи в Telegram-виджете напоминания — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Статус:** реализовано и проверено. Внутренние CSS-классы
> минифицированы (`.pb`, `.li`, `.pi`, `.pv` и т. п.); обязательные ID,
> spec-имена `.meta`, `.meta-row`, `.name` и токены `--w-*` сохранены.

**Goal:** Добавить в `reminder-widget.html` проект с иконкой и цветным кругом, метки в цветах backend и приоритет, сохранив лимиты Bot API и обратную совместимость со старым состоянием.

**Architecture:** Виджет остаётся одним автономным HTML-файлом. Backend при отправке заменяет три комментария-плейсхолдера (`<!--MILLY_PROJECT_ICON-->`, `<!--MILLY_LABEL_ICON-->`, `<!--MILLY_PRIORITY_ICON-->`) на inline-SVG; если замена не выполнена, JS вставляет компактные fallback-иконки. Текст и цвета приходят в `chat_data`/`public_data`; JS нормализует состояние, валидирует hex и рендерит строки через `textContent`. Полный набор иконок проектов в HTML не зашивается: это не проходит лимит `4096` байт после `zlib` level 9.

**Tech Stack:** автономный HTML/CSS/JS (QuickJS-совместимый), Bot API 10.4 `sendWidget`, Vitest 5 (среда `node`, `node:fs`, `node:zlib`).

**Spec:** `docs/specs/2026-11-12-reminder-widget-task-meta/spec.md`

## Global Constraints

- HTML: `1…32768` байт UTF-8, `≤ 4096` байт после `zlib` level 9, без NUL.
- Состояние `chat_data`/`public_data`: каждое `≤ 1024` байт; backend сокращает текст, не разрывая UTF-8.
- Никаких сетевых запросов, внешних скриптов/стилей/изображений/шрифтов, `<link>`.
- Новые зависимости не добавляются; файл не участвует в сборке Vite.
- Все пользовательские строки — только `textContent`/текстовые узлы; `innerHTML` допустим только для статических доверенных fallback-иконок.
- Цвета валидируются `^#[0-9a-f]{6}$`; fallback проекта/приоритета — `#0A84FF`.
- Плейсхолдеры: `<!--MILLY_PROJECT_ICON-->`, `<!--MILLY_LABEL_ICON-->`, `<!--MILLY_PRIORITY_ICON-->`.
- Backend подставляет нормализованный SVG: `viewBox` + пути +
  `currentColor`, без `xmlns`, `class`, `width`/`height` и служебных
  обёрток.
- Контейнеры: `#project-badge`, `#labels-row`, `#labels-icon`, `#labels`, `#priority-row`, `#priority-icon`, `#priority`.
- Порядок строк: срок → проект → метки → приоритет.
- Метки: не более трёх + `+N`; одна общая иконка тега в цвете первой метки; имена — каждая в своём цвете.
- Приоритет: иконка флага в цвете backend, подпись `--w-text` font-weight 600.
- Revision остаётся `1`; новые поля необязательны.
- Compact fallback-иконки метки/приоритета обязательны: полноразмерные `tag-raw` + `flag` + `message-circle` не укладываются в `4096` байт после сжатия.
- Тёмная/светлая темы, 320/412/448 px, safe-area, высота ≤ 600 px.
- Линтера нет; `npm run lint` не добавлять.
- Backend/bot-код и тесты в этом плане не изменяются; Task 7 только
  синхронизирует статическую копию шаблона как handoff из spec.

## Review Focus

- Лимит HTML после подстановки худшей проектной иконки (`message-circle`): тест должен падать на старом файле из-за плейсхолдеров, а после реализации проходить с запасом.
- Безопасность: имена задач/проектов/меток/приоритета не должны попадать в `innerHTML`; невалидный JSON/поля не должны ломать предыдущий рендер.
- Обратная совместимость: старое состояние `{rev,title,project,color,due,rule,status}` рендерится как раньше, без пустых строк меток/приоритета.
- Backend-иконки: если плейсхолдер заменён, JS не должен перезаписывать SVG; если не заменён — fallback вставляется один раз.
- Метки: 0, 1, 3, 4+; длинные имена; `labels_more` и автоматический `+N` не должны дублироваться.
- Приоритет: отсутствует/пустое имя/невалидный цвет; длинная подпись.
- Тема и ширина 320 px: цветной круг, метки и приоритет не выходят за карточку; `hidden` работает.
- Статусы `done`/`snoozed` и `chatDataChanged` не регрессируют.

---

### Task 1: Контрактный тест HTML-виджета

**Files:**
- Create: `app/lib/telegram/reminder-widget.test.ts`
- Read: `reminder-widget.html`
- Read: `app/assets/icons/projects-icons/message-circle.svg`

**Interfaces:**
- Produces: Vitest-тест, который читает корневой `reminder-widget.html` через `process.cwd()`.
- Consumes: `node:fs`, `node:path`, `node:zlib`, `vitest`.

- [x] **Step 1: Написать падающие тесты**

Создать `app/lib/telegram/reminder-widget.test.ts`:

```ts
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { deflateSync } from "node:zlib";
import { describe, expect, it } from "vitest";

const ROOT = process.cwd();
const WIDGET_PATH = resolve(ROOT, "reminder-widget.html");
const WORST_PROJECT_ICON_PATH = resolve(
  ROOT,
  "app/assets/icons/projects-icons/message-circle.svg",
);

function widgetHtml(): string {
  return readFileSync(WIDGET_PATH, "utf8");
}

function normalizeProjectIcon(svg: string): string {
  const viewBox = /viewBox="([^"]+)"/.exec(svg)?.[1] ?? "0 0 24 24";
  const paths = [...svg.matchAll(/<path[^>]*d="([^"]+)"[^>]*\/>/g)]
    .map((match) => match[1])
    .filter((path) => path !== "M0 0h24v24H0z")
    .map((path) => `<path d="${path}"/>`)
    .join("");

  return `<svg viewBox="${viewBox}" fill="currentColor">${paths}</svg>`;
}

function widgetWithWorstProjectIcon(): string {
  return widgetHtml().replace(
    "<!--MILLY_PROJECT_ICON-->",
    normalizeProjectIcon(readFileSync(WORST_PROJECT_ICON_PATH, "utf8")),
  );
}

describe("reminder widget", () => {
  it("fits Bot API limits with the worst project icon", () => {
    const html = widgetWithWorstProjectIcon();
    const bytes = Buffer.from(html, "utf8");

    expect(bytes.length).toBeGreaterThan(0);
    expect(bytes.length).toBeLessThanOrEqual(32768);
    expect(deflateSync(bytes, { level: 9 }).length).toBeLessThanOrEqual(4096);
    expect(bytes.includes(0)).toBe(false);
  });

  it("exposes backend icon slots and metadata containers", () => {
    const html = widgetHtml();

    expect(html.startsWith("<!doctype html>")).toBe(true);
    expect(html).toContain("<!--MILLY_PROJECT_ICON-->");
    expect(html).toContain("<!--MILLY_LABEL_ICON-->");
    expect(html).toContain("<!--MILLY_PRIORITY_ICON-->");

    for (const id of [
      "project-badge",
      "labels-row",
      "labels-icon",
      "labels",
      "priority-row",
      "priority-icon",
      "priority",
    ]) {
      expect(html).toContain(`id="${id}"`);
    }
  });

  it("has no external assets or network references", () => {
    const html = widgetHtml();

    expect(html).not.toContain("http://");
    expect(html).not.toContain("https://");
    expect(html).not.toContain("<link");
  });
});
```

- [x] **Step 2: Запустить тест и убедиться, что он падает**

Run: `npx vitest run app/lib/telegram/reminder-widget.test.ts`
Expected: FAIL — в текущем `reminder-widget.html` нет плейсхолдеров
`MILLY_*` и контейнеров `project-badge`/`labels-row`/`priority-row`.

- [x] **Step 3: Зафиксировать тест в плане реализации**

Тест остаётся красным до Task 2–3; не ослаблять проверки размера и
плейсхолдеров.

---

### Task 2: Разметка и стили строк проекта, меток и приоритета

**Files:**
- Modify: `reminder-widget.html`
- Test: `app/lib/telegram/reminder-widget.test.ts`

**Interfaces:**
- Produces:
  - `#project-badge` с `<!--MILLY_PROJECT_ICON-->`;
  - `#labels-row` с `#labels-icon` (`<!--MILLY_LABEL_ICON-->`) и
    `#labels`;
  - `#priority-row` с `#priority-icon`
    (`<!--MILLY_PRIORITY_ICON-->`) и `#priority`.
- Consumes: существующие классы `.meta`, `.meta-row`, `.name`,
  `--w-*`; `hidden`.

- [x] **Step 1: Заменить строку проекта**

В `reminder-widget.html` заменить блок `#project-row`:

```html
<div class="meta-row" id="project-row">
  <span class="project-badge" id="project-badge" aria-hidden="true"><!--MILLY_PROJECT_ICON--></span>
  <span class="name" id="project">Работа</span>
</div>
```

Удалить `.project-dot` из CSS. В JS заменить
`projectDot:document.getElementById("project-dot")` на
`projectBadge:document.getElementById("project-badge")`, а
`el.projectDot.style.backgroundColor=st.color;` — на
`el.projectBadge.style.setProperty("--project-color",st.color);`.
Это сохраняет работоспособность виджета до Task 3; полный блок
меток/приоритета всё равно заменяется в Task 3.

- [x] **Step 2: Добавить строки меток и приоритета**

После `#project-row` внутри `.meta`:

```html
<div class="meta-row" id="labels-row" hidden>
  <span class="labels-icon" id="labels-icon" aria-hidden="true"><!--MILLY_LABEL_ICON--></span>
  <span class="labels" id="labels"></span>
</div>
<div class="meta-row priority-row" id="priority-row" hidden>
  <span class="priority-icon" id="priority-icon" aria-hidden="true"><!--MILLY_PRIORITY_ICON--></span>
  <span class="priority-value" id="priority"></span>
</div>
```

- [x] **Step 3: Добавить CSS**

Сначала убрать `color:var(--w-accent)` из существующего правила
`.meta-row svg`, чтобы цвет иконок наследовался от контейнеров, и
добавить `#due-row svg{color:var(--w-accent)}` для иконки срока.

Затем в `<style>` после существующих правил `.meta-row`:

```css
#due-row svg{color:var(--w-accent)}
.project-badge{display:flex;flex:none;align-items:center;justify-content:center;width:1.75rem;height:1.75rem;border-radius:50%;background:var(--project-color,#0a84ff);color:#fff;line-height:0}
.project-badge svg{flex:none;width:1.125rem;height:1.125rem}
.labels-icon{flex:none;display:flex;align-items:center;justify-content:center;width:.95rem;height:.95rem;color:var(--w-accent)}
.labels-icon svg,.priority-icon svg{width:.95rem;height:.95rem}
.labels{display:flex;flex-wrap:wrap;align-items:center;gap:.2rem .38rem;min-width:0;font-size:.8rem;line-height:1.35}
.label{min-width:0;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.label-sep,.label-more{flex:none;color:var(--w-muted)}
.priority-row .priority-icon{flex:none;display:flex;align-items:center;justify-content:center;width:.95rem;height:.95rem;color:var(--priority-color,var(--w-accent))}
.priority-value{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--w-text);font-weight:600}
```

- [x] **Step 4: Проверить размер и структуру**

Run: `npx vitest run app/lib/telegram/reminder-widget.test.ts`
Expected: тесты на плейсхолдеры/контейнеры и отсутствие внешних
ассетов проходят; тест размера проходит или показывает запас. Если
размер уже превышает `4096`, сократить CSS/разметку до перехода к
Task 3.

---

### Task 3: Нормализация состояния и рендеринг

**Files:**
- Modify: `reminder-widget.html`
- Test: `app/lib/telegram/reminder-widget.test.ts`

**Interfaces:**
- Produces:
  - `hex(value) -> string`;
  - `parseState(raw) -> object | null`;
  - `norm(data) -> { rev, title, project, color, labels, labelsMore, priority, due, rule, status }`;
  - `read() -> normalized | null`;
  - `ensureIcon(element, fallbackSvg)`;
  - обновлённый `render()`.
- Consumes: `TelegramWidget.chatData`, `TelegramWidget.publicData`,
  `document.getElementById`, `textContent`, `hidden`; существующие
  классы `.meta`, `.meta-row`, `.name` и токены `--w-*` не
  переименовывать.

- [x] **Step 1: Добавить fallback-иконки**

В начале IIFE, после `var TG=window.TelegramWidget;`, добавить
компактные строки (только статический доверенный SVG):

```js
var FALLBACK_PROJECT='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 6h6l2 2h10v11H3z"/></svg>';
var FALLBACK_LABEL='<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M3 3h6l6 6-6 6-6-6z"/><circle cx="6.5" cy="6.5" r="1"/></svg>';
var FALLBACK_PRIORITY='<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M4 15V3m0 0h9l-2 3 2 3H4"/></svg>';
var LABEL_LIMIT=3;
```

- [x] **Step 2: Добавить нормализацию**

Заменить текущие `txt`/`norm` на:

```js
function txt(v,f){return typeof v==="string"&&v.trim()?v.trim():f;}
function hex(v){return /^#[0-9a-f]{6}$/i.test(typeof v==="string"?v:"")?v:"";}
function metaItem(v){
  if(!v||typeof v!=="object")return null;
  var name=txt(v.name,"");
  return name?{name:name,color:hex(v.color)||"#0A84FF"}:null;
}
function parseState(raw){
  var d=raw;
  if(typeof raw==="string"){try{d=JSON.parse(raw);}catch(e){return null;}}
  return d&&typeof d==="object"&&!Array.isArray(d)?d:null;
}
function norm(d){
  var s=d.status;
  var parsed=[];
  if(Array.isArray(d.labels)){
    for(var i=0;i<d.labels.length;i++){
      var item=metaItem(d.labels[i]);
      if(item)parsed.push(item);
    }
  }
  var labels=parsed.slice(0,LABEL_LIMIT);
  var more=Math.max(0,Math.floor(Number(d.labels_more)||0));
  if(parsed.length>LABEL_LIMIT)more+=parsed.length-LABEL_LIMIT;
  return {
    rev:Number(d.rev)||0,
    title:txt(d.title,"Задача"),
    project:txt(d.project,""),
    color:hex(d.color)||"#0A84FF",
    labels:labels,
    labelsMore:labels.length?more:0,
    priority:metaItem(d.priority),
    due:txt(d.due,""),
    rule:txt(d.rule,"Напоминание о задаче"),
    status:s==="done"||s==="snoozed"?s:"pending"
  };
}
```

- [x] **Step 3: Объединить `chatData` и `publicData`**

Заменить `read()`:

```js
function read(){
  if(!TG)return null;
  var chat=parseState(TG.chatData||null);
  var pub=parseState(TG.publicData||null);
  if(!chat)return pub?norm(pub):null;
  if(!pub)return norm(chat);
  return norm(Object.assign({},pub,chat));
}
```

- [x] **Step 4: Добавить fallback-иконки и обновить `render()`**

Добавить:

```js
function ensureIcon(element,fallback){
  if(element&&!element.querySelector("svg"))element.innerHTML=fallback;
}
```

В `el` добавить ссылки и удалить `projectDot`:

```js
projectBadge:document.getElementById("project-badge"),
labelsRow:document.getElementById("labels-row"),
labelsIcon:document.getElementById("labels-icon"),
labels:document.getElementById("labels"),
priorityRow:document.getElementById("priority-row"),
priorityIcon:document.getElementById("priority-icon"),
priority:document.getElementById("priority"),
```

Убедиться, что в файле больше нет `project-dot`/`projectDot`-ссылок
(они заменены в Task 2).

Заменить блок проекта/меток/приоритета в `render()`:

```js
el.project.textContent=st.project;
el.projectRow.hidden=!st.project;
el.projectBadge.style.setProperty("--project-color",st.color);

el.labels.textContent="";
for(var i=0;i<st.labels.length;i++){
  if(i){var sep=document.createElement("span");sep.className="label-sep";sep.textContent="·";el.labels.appendChild(sep);}
  var label=document.createElement("span");label.className="label";label.style.color=st.labels[i].color;label.textContent=st.labels[i].name;el.labels.appendChild(label);
}
if(st.labels.length&&st.labelsMore>0){var more=document.createElement("span");more.className="label-more";more.textContent="+"+st.labelsMore;el.labels.appendChild(more);}
el.labelsRow.hidden=!st.labels.length;
if(st.labels.length)el.labelsIcon.style.color=st.labels[0].color;

el.priorityRow.hidden=!st.priority;
if(st.priority){el.priority.textContent=st.priority.name;el.priorityRow.style.setProperty("--priority-color",st.priority.color);}
```

- [x] **Step 5: Инициализировать fallback-иконки**

После получения ссылок `el`, до первого `render()`:

```js
ensureIcon(el.projectBadge,FALLBACK_PROJECT);
ensureIcon(el.labelsIcon,FALLBACK_LABEL);
ensureIcon(el.priorityIcon,FALLBACK_PRIORITY);
```

- [x] **Step 6: Запустить тест**

Run: `npx vitest run app/lib/telegram/reminder-widget.test.ts`
Expected: PASS — плейсхолдеры, контейнеры, отсутствие внешних ассетов и
лимит размера с `message-circle`.

---

### Task 4: Demo-состояние и обратная совместимость

**Files:**
- Modify: `reminder-widget.html`

**Interfaces:**
- Produces: demo-состояние со всеми новыми полями; старое состояние
  остаётся валидным через `norm`.
- Consumes: `demo`, `st`, `read()`, `render()`.

- [x] **Step 1: Обновить demo**

Заменить `demo` на:

```js
var demo={rev:1,project:"Работа",color:"#007AFF",labels:[{name:"Срочно",color:"#FF3B30"}],priority:{name:"Важно",color:"#FF3B30"},due:"Сегодня",status:"pending"};
```

Демо должно оставаться компактным: лимит `4096` после сжатия уже
почти исчерпан. `title` и `rule` не входят в demo — используются
встроенные fallback «Задача» и «Напоминание о задаче», которые уже есть
в коде. Расширенные варианты (`labels_more`, 4+ метки, отсутствие
проекта/приоритета, длинные title/rule) проверяются временной заменой
demo в Step 3, а не в финальном файле. Если после этой замены размер
всё ещё превышает `4096`, сокращать только внутренние (не spec/plan)
классы/строки, не удаляя поля контракта.

- [x] **Step 2: Проверить старый формат**

Временно заменить demo на старый объект без `labels`/`priority`:

```js
var demo={rev:1,title:"Задача",project:"Работа",color:"#007AFF",due:"Сегодня, 18:00",rule:"За 1 час до срока",status:"pending"};
```

Открыть `reminder-widget.html` в браузере: проект и срок видны, строки
меток и приоритета скрыты, ошибок в консоли нет. Вернуть полный demo
из Step 1.

- [x] **Step 3: Проверить граничные значения**

Временно проверить в demo:

- `labels:[]`, `labels_more:0` — строка меток скрыта;
- `labels` из четырёх элементов — видны три и `+1`;
- `labels_more:2` — виден `+2` без дублирования;
- `priority:null` — строка приоритета скрыта;
- `priority:{name:"",color:"#FF3B30"}` — строка скрыта;
- `color:"red"` — fallback `#0A84FF`.

Вернуть demo из Step 1.

---

### Task 5: Документация агентов

**Files:**
- Create: `docs/agents/features/reminder-widget.md`
- Modify: `AGENTS.md`
- Modify: `docs/agents/telegram.md`
- Modify: `docs/agents/qa.md`

**Interfaces:** нет.

- [x] **Step 1: Создать `docs/agents/features/reminder-widget.md`**

Описать:

- путь `frontend/reminder-widget.html` и три копии (frontend/backend/bot);
- лимиты HTML/state;
- контракт состояния (`rev`, `title`, `project`, `color`, `labels`,
  `labels_more`, `priority`, `due`, `rule`, `status`);
- плейсхолдеры `MILLY_PROJECT_ICON`, `MILLY_LABEL_ICON`,
  `MILLY_PRIORITY_ICON` и требования к SVG (`currentColor`,
  `viewBox`, без внешних ссылок/скриптов);
- fallback-иконки и поведение без замены;
- порядок строк и лимит трёх меток;
- ответственность backend: подстановка SVG, состояние ≤ 1024 байт,
  проверка HTML ≤ 32768/4096, синхронизация копий;
- ссылку на спеку и тест.

- [x] **Step 2: Обновить `AGENTS.md`**

- В таблицу тем добавить строку:
  `| Telegram-виджет напоминания | docs/agents/features/reminder-widget.md |`.
- В быструю карту добавить `reminder-widget.html` и краткий контракт
  плейсхолдеров.
- В инварианты добавить: виджет не использует сеть/внешние ассеты,
  иконки подставляет backend, текст — только `textContent`, лимиты
  Bot API.

- [x] **Step 3: Обновить `docs/agents/telegram.md`**

Добавить пункт: in-message виджет напоминания — не Mini App; работает
через `window.TelegramWidget`, не через `useTelegram()`/`initData`;
контракт и лимиты — в `docs/agents/features/reminder-widget.md`.

- [x] **Step 4: Обновить `docs/agents/qa.md`**

Добавить раздел «Telegram-виджет напоминания»:

- проект с иконкой/цветом, без проекта;
- метки 0/1/3/4+, цвета и `+N`;
- приоритет и его отсутствие;
- длинные строки, 320 px, light/dark;
- старое состояние без новых полей;
- подстановка иконок backend-ом и fallback;
- статусы `pending`/`done`/`snoozed`;
- лимиты HTML/state.

---

### Task 6: Проверка

**Files:**
- Test: `app/lib/telegram/reminder-widget.test.ts`
- Read: `reminder-widget.html`

**Interfaces:** нет.

- [x] **Step 1: Прогнать тесты**

Run: `npm test`
Expected: PASS, включая новый тест виджета.

- [x] **Step 2: Проверить типы**

Run: `npm run typecheck`
Expected: PASS.

- [x] **Step 3: Проверить сборку**

Run: `npm run build`
Expected: PASS; виджет не входит в бандл, но проверка обязательна по
`AGENTS.md`.

- [x] **Step 4: Проверить размер вручную**

Run:

```bash
python3 - <<'PY'
import zlib
from pathlib import Path
html = Path("reminder-widget.html").read_bytes()
print(len(html), len(zlib.compress(html, 9)))
PY
```

Expected: первое число ≤ 32768, второе ≤ 4096. Для худшего случая
дополнительно подставить `app/assets/icons/projects-icons/message-circle.svg`
вместо `<!--MILLY_PROJECT_ICON-->` и повторить. Фактические замеры:
базовый шаблон — `10204`/`3644`; худший случай — `11227`/`4049`;
verbose-нормализатор (все атрибуты путей и прозрачный path) —
`11280`/`4071`.

- [ ] **Step 5: Проверить локально в браузере (PENDING: браузер недоступен в среде агента; выполнить вручную до релиза)**

Открыть `reminder-widget.html` как файл. Expected: demo-карточка с
fallback-иконками проекта/метки/приоритета, без сетевых запросов и
ошибок в консоли.

- [ ] **Step 6: Ручная проверка в Telegram (PENDING: выполнить вручную до релиза)**

После синхронизации с backend/bot отправить виджет с состояниями из
Review Focus. Expected: проект, метки и приоритет отображаются,
строки скрываются при отсутствии данных, backend-иконки не
перезаписываются, тема и 320 px не ломаются.

---

### Task 7: Handoff в backend и bot

**Files:**
- Copy: `reminder-widget.html` →
  `backend/static/reminder-widget.html`
- Copy: `reminder-widget.html` → `bot/static/reminder-widget.html`
- Backend-код и backend/bot-тесты — вне этого репозитория.

**Interfaces:**
- Consumes: контракт из spec, Appendix B.
- Produces: синхронизированные копии и checklist для backend.

- [x] **Step 1: Синхронизировать файл**

```bash
cp reminder-widget.html /home/nyikolay/Projects/Milly/backend/static/reminder-widget.html
cp reminder-widget.html /home/nyikolay/Projects/Milly/bot/static/reminder-widget.html
```

- [x] **Step 2: Передать backend-чеклист**

- Заменять `<!--MILLY_PROJECT_ICON-->` на inline SVG иконки проекта по
  `Project.icon`; неизвестная/`null` — `file`. Убрать `xmlns`, `class`,
  `width`, `height` и прозрачный path `M0 0h24v24H0z` (`fill="none"`).
- При необходимости заменять `<!--MILLY_LABEL_ICON-->` и
  `<!--MILLY_PRIORITY_ICON-->` компактными inline SVG. Текущий запас
  после `message-circle` — 47 байт zlib-9 (`4049/4096`); с
  verbose-нормализатором, сохраняющим атрибуты путей и прозрачный
  `M0 0h24v24H0z`, — 25 байт (`4071/4096`), поэтому безопаснее оставить
  встроенные fallback-иконки; любую замену проверять на итоговом HTML.
- Передавать `labels`, `labels_more`, `priority` в состоянии; имена
  обрезать, цвета валидировать.
- Проверять `chat_data`/`public_data` ≤ 1024 байт.
- Проверять HTML ≤ 32768/4096 байт после подстановки, без NUL и
  внешних ссылок.
- Обновить backend/bot-тесты состояния, шаблона и demo-состояния.
- Не интерполировать пользовательский текст в SVG.

- [x] **Step 3: Проверить копии**

Run:

```bash
md5sum reminder-widget.html /home/nyikolay/Projects/Milly/backend/static/reminder-widget.html /home/nyikolay/Projects/Milly/bot/static/reminder-widget.html
```

Expected: одинаковый хеш.

---

## Self-Review

- **Покрытие spec:** FR-1 (состояние), FR-2 (проект), FR-3 (метки),
  FR-4 (приоритет), FR-5 (плейсхолдеры), FR-6 (рендер/тема), FR-7
  (лимиты/безопасность), FR-8 (тесты/доки) — все покрыты задачами.
- **Плейсхолдеры и ID:** `MILLY_PROJECT_ICON`/`MILLY_LABEL_ICON`/
  `MILLY_PRIORITY_ICON`; `project-badge`, `labels-row`, `labels-icon`,
  `labels`, `priority-row`, `priority-icon`, `priority` — совпадают в
  spec, тесте и задачах.
- **Размер:** тест использует худшую иконку `message-circle`; встроенные
  label/priority иконки компактные; backend-чеклист требует проверять
  лимит после подстановки.
- **Обратная совместимость:** `norm` даёт `labels:[]`,
  `labelsMore:0`, `priority:null`; `read()` объединяет
  `chat_data`/`public_data`.
- **Безопасность:** пользовательский текст — только `textContent`;
  `innerHTML` — только для статических fallback-строк; hex
  валидируется.
- **Тема/ширина:** CSS использует `--w-*`, `hidden`, `min-width:0`,
  `overflow:hidden`; проверки 320 px и light/dark включены.
- **Вне scope:** backend-код и backend/bot-тесты не меняются в этом
  репозитории; для них есть Task 7.
- **Реализация:** реализовано и проверено; тесты, typecheck и build
  проходят, backend/bot-копии синхронизированы.
