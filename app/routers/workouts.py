import logging
from datetime import date
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext

from app.texts import BTN_WORKOUTS, BTN_BACK, BTN_W_TODAY, BTN_W_TEMPLATES, BTN_W_CREATE, BTN_W_MY, BTN_W_HISTORY
from app.keyboards import kb_main, kb_back, ik_muscles, ik_days, ik_equipment
from app.states import WorkoutCreate, WorkoutEdit, LogWorkout
from app.utils import safe_text, DOW_NAMES
from app import db

router = Router()


def _w_menu_kb():
    from aiogram.utils.keyboard import ReplyKeyboardBuilder
    b = ReplyKeyboardBuilder()
    b.button(text=BTN_W_TODAY)
    b.button(text=BTN_W_TEMPLATES)
    b.button(text=BTN_W_CREATE)
    b.button(text=BTN_W_MY)
    b.button(text=BTN_W_HISTORY)
    b.button(text=BTN_BACK)
    b.adjust(2, 2, 2)
    return b.as_markup(resize_keyboard=True)


@router.message(F.text == BTN_WORKOUTS)
async def menu(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("🏋️ *Тренування*: обери дію", reply_markup=_w_menu_kb(), parse_mode="Markdown")


@router.message(F.text == BTN_BACK)
async def back(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("📍 Головне меню:", reply_markup=kb_main())


@router.message(F.text == BTN_W_TODAY)
async def today(m: Message):
    dow = date.today().weekday()
    rows = await db.list_workouts(m.from_user.id, day_of_week=dow, only_mine=False)
    if not rows:
        await m.answer("На сьогодні немає шаблонів. Відкрий 📦 Шаблони або створи своє ➕")
        return
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    b = InlineKeyboardBuilder()
    for r in rows[:18]:
        tag = DOW_NAMES[int(r["day_of_week"])] if r["day_of_week"] is not None else "Будь-коли"
        b.button(text=f"▶️ {r['name']} ({tag})", callback_data=f"log:start:{r['id']}")
    b.adjust(1)
    await m.answer("Обери, щоб почати лог:", reply_markup=b.as_markup())


@router.message(F.text == BTN_W_TEMPLATES)
async def templates(m: Message):
    await m.answer("Обери групу м’язів (фільтр):", reply_markup=ik_muscles("wtemp"))


@router.callback_query(F.data.startswith("wtemp:muscle:"))
async def templates_list(cb: CallbackQuery):
    focus = cb.data.split("wtemp:muscle:", 1)[1]
    rows = await db.list_workouts(cb.from_user.id, focus=focus, only_mine=False)
    if not rows:
        await cb.message.answer("Немає тренувань під цей фільтр.")
        await cb.answer()
        return
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    b = InlineKeyboardBuilder()
    for r in rows[:25]:
        tag = DOW_NAMES[int(r["day_of_week"])] if r["day_of_week"] is not None else "Будь-коли"
        owner = "моє" if r["user_id"] == cb.from_user.id else "шаблон"
        b.button(text=f"📄 {r['name']} ({tag}) [{owner}]", callback_data=f"w:view:{r['id']}")
    b.adjust(1)
    await cb.message.answer(f"📦 Тренування: *{focus}*", parse_mode="Markdown", reply_markup=b.as_markup())
    await cb.answer()


@router.message(F.text == BTN_W_MY)
async def my_workouts(m: Message):
    rows = await db.list_workouts(m.from_user.id, only_mine=True)
    if not rows:
        await m.answer("У тебе ще немає своїх тренувань. Створи через ➕")
        return
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    b = InlineKeyboardBuilder()
    for r in rows[:25]:
        tag = DOW_NAMES[int(r["day_of_week"])] if r["day_of_week"] is not None else "Будь-коли"
        b.button(text=f"📄 {r['name']} ({tag})", callback_data=f"w:view:{r['id']}")
    b.adjust(1)
    await m.answer("👤 *Мої тренування:*", parse_mode="Markdown", reply_markup=b.as_markup())


@router.callback_query(F.data.startswith("w:view:"))
async def view(cb: CallbackQuery):
    wid = int(cb.data.split("w:view:", 1)[1])
    w = await db.get_workout(wid, cb.from_user.id)
    if not w:
        await cb.answer("Не знайдено", show_alert=True)
        return
    items = await db.get_workout_items(wid)
    tag = DOW_NAMES[int(w["day_of_week"])] if w["day_of_week"] is not None else "Будь-коли"
    owner = "Твоє" if w["user_id"] == cb.from_user.id else "Шаблон"

    lines = [f"🏋️ *{w['name']}*", f"Фокус: *{w['focus']}*", f"День: *{tag}*", f"Тип: _{owner}_", "", "Склад:"]
    for i, it in enumerate(items, 1):
        lines.append(f"{i}. {it['ex_name']} — {it['sets']}x{it['reps']}")

    from aiogram.utils.keyboard import InlineKeyboardBuilder
    b = InlineKeyboardBuilder()
    b.button(text="▶️ Почати лог", callback_data=f"log:start:{wid}")
    b.button(text="✏️ Редагувати", callback_data=f"w:edit:{wid}")
    if w["user_id"] == cb.from_user.id:
        b.button(text="🗑 Видалити", callback_data=f"w:del:{wid}")
    b.adjust(1)
    await cb.message.answer("\n".join(lines), parse_mode="Markdown", reply_markup=b.as_markup())
    await cb.answer()


@router.callback_query(F.data.startswith("w:del:"))
async def delete(cb: CallbackQuery):
    wid = int(cb.data.split("w:del:", 1)[1])
    w = await db.get_workout(wid, cb.from_user.id)
    if not w or w["user_id"] != cb.from_user.id:
        await cb.answer("Можна видаляти тільки свої тренування.", show_alert=True)
        return
    await db.delete_workout(wid)
    await cb.message.answer("🗑 Тренування видалено.")
    await cb.answer()


# --- СТВОРЕННЯ ТРЕНУВАННЯ ---
@router.message(F.text == BTN_W_CREATE)
async def create_start(m: Message, state: FSMContext):
    await state.set_state(WorkoutCreate.name)
    await m.answer("Введи *назву тренування*:", parse_mode="Markdown", reply_markup=kb_back())


@router.message(WorkoutCreate.name)
async def create_name(m: Message, state: FSMContext):
    name = safe_text(m.text, 80)
    if len(name) < 3:
        await m.answer("Назва закоротка.")
        return
    await state.update_data(w_name=name, picked_order=[], temp_items=[], param_index=0)
    await state.set_state(WorkoutCreate.focus)
    await m.answer("Обери *фокус/групу*:", parse_mode="Markdown", reply_markup=ik_muscles("wcreate"))


@router.callback_query(F.data.startswith("wcreate:muscle:"), WorkoutCreate.focus)
async def create_focus(cb: CallbackQuery, state: FSMContext):
    focus = cb.data.split("wcreate:muscle:", 1)[1]
    await state.update_data(w_focus=focus)
    await state.set_state(WorkoutCreate.day)
    await cb.message.edit_text("Обери день (або Без прив’язки):", reply_markup=ik_days("wcreate"))
    await cb.answer()


@router.callback_query(F.data.startswith("wcreate:day:"), WorkoutCreate.day)
async def create_day(cb: CallbackQuery, state: FSMContext):
    v = cb.data.split("wcreate:day:", 1)[1]
    dow = None if v == "none" else int(v)
    await state.update_data(w_dow=dow)
    await state.set_state(WorkoutCreate.picking_exercises)
    await cb.message.answer("Додай вправи: натисни групу м’язів нижче:", reply_markup=ik_muscles("wadd"))
    await cb.answer()


@router.callback_query(F.data.startswith("wadd:muscle:"), WorkoutCreate.picking_exercises)
async def create_pick_muscle(cb: CallbackQuery, state: FSMContext):
    muscle = cb.data.split("wadd:muscle:", 1)[1]
    rows, _ = await db.find_exercises(cb.from_user.id, muscle, None, 0, page_size=15)
    if not rows:
        await cb.message.answer("Немає вправ у цій групі. Додай їх у 📚 Вправи.")
        await cb.answer()
        return
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    b = InlineKeyboardBuilder()
    for r in rows:
        b.button(text=f"➕ {r['name'][:30]}", callback_data=f"wadd:add:{r['id']}")
    b.button(text="✅ Готово", callback_data="wadd:done")
    b.adjust(1)
    await cb.message.answer(f"Обери вправи (*{muscle}*):", parse_mode="Markdown", reply_markup=b.as_markup())
    await cb.answer()


@router.callback_query(F.data.startswith("wadd:add:"), WorkoutCreate.picking_exercises)
async def create_add_ex(cb: CallbackQuery, state: FSMContext):
    ex_id = int(cb.data.split("wadd:add:", 1)[1])
    data = await state.get_data()
    order = data.get("picked_order", [])
    if ex_id in order:
        await cb.answer("Вже додано")
        return
    order.append(ex_id)
    await state.update_data(picked_order=order)
    await cb.answer("➕ Додано!")


@router.callback_query(F.data == "wadd:done", WorkoutCreate.picking_exercises)
async def create_done(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    order = data.get("picked_order", [])
    if not order:
        await cb.answer("Додай хоча б 1 вправу", show_alert=True)
        return
    await state.update_data(param_index=0, temp_items=[])
    await state.set_state(WorkoutCreate.set_params)
    ex = await db.get_exercise(order[0], cb.from_user.id)
    await cb.message.answer(
        f"Налаштування 1/{len(order)}: *{ex['name']}*\n"
        "Введи: `сети повтори відпочинок_сек` (напр. `3 10 90`)",
        parse_mode="Markdown"
    )
    await cb.answer()


@router.message(WorkoutCreate.set_params)
async def create_set_params(m: Message, state: FSMContext):
    data = await state.get_data()
    order = data["picked_order"]
    idx = int(data["param_index"])
    parts = (m.text or "").strip().split()
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        await m.answer("Формат: `3 10 90`", parse_mode="Markdown")
        return
    sets, reps, rest = map(int, parts)
    temp = data.get("temp_items", [])
    temp.append((order[idx], sets, reps, rest))
    idx += 1

    if idx >= len(order):
        await db.ensure_user(m.from_user.id)
        try:
            wid = await db.create_workout(m.from_user.id, data["w_name"], data["w_focus"], data["w_dow"])
            for ex_id, s, r, rest2 in temp:
                await db.add_workout_item(wid, int(ex_id), int(s), int(r), int(rest2))
            await m.answer("✅ Тренування створено!", reply_markup=kb_main())
        except Exception:
            await m.answer("⚠️ Не вдалося зберегти (можливо, така назва вже є).", reply_markup=kb_main())
        await state.clear()
        return

    await state.update_data(param_index=idx, temp_items=temp)
    ex = await db.get_exercise(order[idx], m.from_user.id)
    await m.answer(f"Налаштування {idx + 1}/{len(order)}: *{ex['name']}*\nВведи: `сети повтори відпочинок_сек`",
                   parse_mode="Markdown")


# -----------------------
# EDIT WORKOUT + manage items
# -----------------------

def _edit_menu_kb(wid: int):
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    b = InlineKeyboardBuilder()
    b.button(text="🧩 Вправи в тренуванні", callback_data="wedit:items")
    b.button(text="🏷 Перейменувати", callback_data="wedit:rename")
    b.button(text="📅 Змінити день", callback_data="wedit:day")
    b.button(text="💪 Змінити фокус", callback_data="wedit:focus")
    b.button(text="↩️ Назад", callback_data=f"w:view:{wid}")
    b.adjust(1, 2, 2)
    return b.as_markup()


async def _send_items_menu(chat, wid: int):
    # Лагодимо нумерацію перед показом
    await db.normalize_workout_order(wid)

    items = await db.get_workout_items(wid)
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    b = InlineKeyboardBuilder()

    b.button(text="➕ Додати вправу", callback_data="witems:add")

    if not items:
        b.button(text="↩️ Назад", callback_data="wedit:menu")
        b.adjust(1)
        txt = "У тренуванні поки немає вправ."
    else:
        for i, it in enumerate(items):
            # Безпечне відображення назви
            name = it['ex_name'][:25]
            b.button(text=f"{i + 1}. {name}", callback_data=f"witems:item:{it['id']}")

        b.button(text="↩️ Назад", callback_data="wedit:menu")
        b.adjust(1)
        txt = "🧩 *Вправи в тренуванні* (натисни на вправу, щоб редагувати/перемістити):"

    try:
        # Перевіряємо, чи це Message чи CallbackQuery
        if isinstance(chat, Message):
            await chat.answer(txt, parse_mode="Markdown", reply_markup=b.as_markup())
        else:
            await chat.message.edit_text(txt, parse_mode="Markdown", reply_markup=b.as_markup())
    except Exception:
        try:
            if hasattr(chat, "message"):
                await chat.message.answer(txt, parse_mode="Markdown", reply_markup=b.as_markup())
            else:
                await chat.answer(txt, parse_mode="Markdown", reply_markup=b.as_markup())
        except Exception:
            pass


@router.callback_query(F.data.startswith("w:edit:"))
async def edit_start(cb: CallbackQuery, state: FSMContext):
    wid = int(cb.data.split("w:edit:", 1)[1])
    w = await db.get_workout(wid, cb.from_user.id)
    if not w:
        await cb.answer("Не знайдено", show_alert=True)
        return
    if w["user_id"] is None:
        wid = await db.clone_workout_to_user(wid, cb.from_user.id)
        await cb.message.answer("🧩 Це був *шаблон*. Я створив *твою копію* для редагування.", parse_mode="Markdown")
    await state.set_state(WorkoutEdit.menu)
    await state.update_data(wid=wid)
    await cb.message.answer("✏️ *Редагування тренування*:", parse_mode="Markdown", reply_markup=_edit_menu_kb(wid))
    await cb.answer()


@router.callback_query(F.data == "wedit:menu")
async def wedit_menu(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    wid = int(data.get("wid", 0))
    if not wid:
        await cb.answer("Відкрий тренування ще раз.", show_alert=True)
        return
    await state.set_state(WorkoutEdit.menu)
    await cb.message.edit_text("✏️ *Редагування тренування*:", parse_mode="Markdown", reply_markup=_edit_menu_kb(wid))
    await cb.answer()


@router.callback_query(F.data == "wedit:items")
async def wedit_items(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    wid = int(data.get("wid", 0))
    if not wid:
        await cb.answer("Відкрий тренування ще раз.", show_alert=True)
        return
    await state.set_state(WorkoutEdit.items_menu)
    await _send_items_menu(cb, wid)
    await cb.answer()


@router.callback_query(F.data == "wedit:rename")
async def wedit_rename(cb: CallbackQuery, state: FSMContext):
    await state.set_state(WorkoutEdit.rename)
    await cb.message.answer("Введи нову назву:", reply_markup=kb_back())
    await cb.answer()


@router.message(WorkoutEdit.rename)
async def wedit_rename_apply(m: Message, state: FSMContext):
    data = await state.get_data()
    wid = int(data["wid"])
    name = safe_text(m.text, 80)
    try:
        await db.update_workout(wid, "name", name)
        await m.answer("✅ Оновлено.", reply_markup=kb_main())
    except Exception:
        await m.answer("⚠️ Не вдалося (можливо, така назва вже є).", reply_markup=kb_main())
    await state.clear()


@router.callback_query(F.data == "wedit:day")
async def wedit_day(cb: CallbackQuery, state: FSMContext):
    await state.set_state(WorkoutEdit.set_day)
    await cb.message.answer("Обери день:", reply_markup=ik_days("weditset"))
    await cb.answer()


@router.callback_query(F.data.startswith("weditset:day:"), WorkoutEdit.set_day)
async def wedit_day_apply(cb: CallbackQuery, state: FSMContext):
    v = cb.data.split("weditset:day:", 1)[1]
    dow = None if v == "none" else int(v)
    data = await state.get_data()
    await db.update_workout(int(data["wid"]), "day_of_week", dow)
    await cb.message.answer("✅ Оновлено.", reply_markup=kb_main())
    await state.clear()
    await cb.answer()


@router.callback_query(F.data == "wedit:focus")
async def wedit_focus(cb: CallbackQuery, state: FSMContext):
    await state.set_state(WorkoutEdit.set_focus)
    await cb.message.answer("Обери фокус:", reply_markup=ik_muscles("weditset"))
    await cb.answer()


@router.callback_query(F.data.startswith("weditset:muscle:"), WorkoutEdit.set_focus)
async def wedit_focus_apply(cb: CallbackQuery, state: FSMContext):
    focus = cb.data.split("weditset:muscle:", 1)[1]
    data = await state.get_data()
    await db.update_workout(int(data["wid"]), "focus", focus)
    await cb.message.answer("✅ Оновлено.", reply_markup=kb_main())
    await state.clear()
    await cb.answer()


@router.callback_query(F.data.startswith("witems:item:"))
async def witems_item(cb: CallbackQuery, state: FSMContext):
    try:
        data = await state.get_data()
        wid = int(data.get("wid", 0))
        item_id = int(cb.data.split("witems:item:", 1)[1])

        # Спочатку нормалізуємо, щоб ord був правильний (1, 2, 3...)
        await db.normalize_workout_order(wid)

        row = await db.fetchone('''
            SELECT wi.id, wi.workout_id, wi.sets, wi.reps, wi.rest_sec, wi.ord,
                   e.name AS ex_name, e.muscle AS ex_muscle, e.equipment AS ex_eq,
                   (SELECT COUNT(*) FROM workout_items WHERE workout_id=wi.workout_id) as total_items
            FROM workout_items wi
            JOIN exercises e ON e.id = wi.exercise_id
            WHERE wi.id=? AND wi.workout_id=?
        ''', (item_id, wid))

        if not row:
            await cb.answer("Не знайдено (можливо, вправа була видалена)", show_alert=True)
            await _send_items_menu(cb, wid)
            return

        from aiogram.utils.keyboard import InlineKeyboardBuilder
        b = InlineKeyboardBuilder()

        # Кнопки переміщення
        b.button(text="⬆️ Вгору", callback_data=f"witems:move:up:{item_id}")
        b.button(text="⬇️ Вниз", callback_data=f"witems:move:down:{item_id}")

        # --- НОВА КНОПКА ДЛЯ ШВИДКОГО ПЕРЕМІЩЕННЯ ---
        b.button(text="🔢 Змінити номер", callback_data=f"witems:pos:{item_id}")

        b.button(text="✏️ Змінити (сети/повт)", callback_data=f"witems:params:{item_id}")
        b.button(text="🗑 Видалити з тренування", callback_data=f"witems:del:{item_id}")
        b.button(text="↩️ Назад до списку", callback_data="wedit:items")
        b.adjust(2, 1, 1, 1, 1)

        # ТЕКСТ З НОМЕРОМ
        txt = (
            f"⚙️ *{row['ex_name']}*\n"
            f"Вправа № {row['ord']} із {row['total_items']}\n"
            f"{row['ex_muscle']} | {row['ex_eq']}\n\n"
            f"План: {row['sets']}x{row['reps']} | відпочинок {row['rest_sec']}с"
        )
        await cb.message.edit_text(txt, parse_mode=None, reply_markup=b.as_markup())
        await cb.answer()
    except Exception as e:
        print(f"ERROR in witems_item: {e}")
        await cb.answer("Помилка відображення.", show_alert=True)


@router.callback_query(F.data.startswith("witems:move:"))
async def witems_move(cb: CallbackQuery, state: FSMContext):
    try:
        parts = cb.data.split(":")
        direction = parts[2]
        item_id = int(parts[3])

        data = await state.get_data()
        wid = int(data.get("wid", 0))

        items = await db.get_workout_items(wid)

        current_idx = -1
        for i, it in enumerate(items):
            if it["id"] == item_id:
                current_idx = i
                break

        if current_idx == -1:
            await cb.answer("Помилка: елемент не знайдено", show_alert=True)
            return

        swap_target_id = None
        if direction == "up":
            if current_idx > 0:
                swap_target_id = items[current_idx - 1]["id"]
            else:
                await cb.answer("Вже нагорі")
                return
        elif direction == "down":
            if current_idx < len(items) - 1:
                swap_target_id = items[current_idx + 1]["id"]
            else:
                await cb.answer("Вже внизу")
                return

        if swap_target_id:
            await db.swap_workout_items(item_id, swap_target_id)
            # Оновлюємо це ж саме вікно, щоб побачити новий номер
            # Це створює "живий" ефект зміни номера
            await witems_item(cb, state)
            # await cb.answer("Переміщено") # Можна не показувати, зміна номера буде очевидною
    except Exception as e:
        print(f"ERROR in move: {e}")
        await cb.answer("Помилка переміщення", show_alert=True)


# --- ЛОГІКА "ЗМІНИТИ НОМЕР" ---
@router.callback_query(F.data.startswith("witems:pos:"))
async def witems_pos_ask(cb: CallbackQuery, state: FSMContext):
    item_id = int(cb.data.split("witems:pos:", 1)[1])
    await state.set_state(WorkoutEdit.edit_item_position)
    await state.update_data(edit_item_id=item_id)
    await cb.message.answer("Введи новий номер позиції (напр. 1):", reply_markup=kb_back())
    await cb.answer()


@router.message(WorkoutEdit.edit_item_position)
async def witems_pos_apply(m: Message, state: FSMContext):
    data = await state.get_data()
    item_id = int(data.get("edit_item_id"))

    if not (m.text or "").strip().isdigit():
        await m.answer("Введи число.")
        return

    new_pos = int(m.text)

    success = await db.move_item_to_position(item_id, new_pos)
    if success:
        await m.answer(f"✅ Переміщено на позицію {new_pos}.", reply_markup=kb_main())
    else:
        await m.answer("⚠️ Помилка переміщення.", reply_markup=kb_main())

    await state.clear()


# --- (РЕДАГУВАННЯ ПАРАМЕТРІВ ЗАЛИШАЄТЬСЯ БЕЗ ЗМІН) ---
@router.callback_query(F.data.startswith("witems:params:"))
async def witems_params(cb: CallbackQuery, state: FSMContext):
    item_id = int(cb.data.split("witems:params:", 1)[1])
    await state.set_state(WorkoutEdit.edit_item_params)
    await state.update_data(edit_item_id=item_id)
    await cb.message.answer("Введи: `сети повтори відпочинок_сек` (напр. `3 10 90`)", parse_mode="Markdown",
                            reply_markup=kb_back())
    await cb.answer()


@router.message(WorkoutEdit.edit_item_params)
async def witems_params_apply(m: Message, state: FSMContext):
    data = await state.get_data()
    item_id = int(data.get("edit_item_id"))
    parts = (m.text or "").strip().split()
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        await m.answer("Формат: `3 10 90`", parse_mode="Markdown")
        return
    sets, reps, rest = map(int, parts)
    await db.update_workout_item(item_id, sets, reps, rest)
    await m.answer("✅ Оновлено.", reply_markup=kb_main())
    await state.clear()


@router.callback_query(F.data.startswith("witems:del:"))
async def witems_delete(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    wid = int(data.get("wid", 0))
    item_id = int(cb.data.split("witems:del:", 1)[1])
    await db.delete_workout_item(item_id)
    await cb.answer("🗑 Видалено.")
    await _send_items_menu(cb, wid)


@router.callback_query(F.data == "witems:add")
async def witems_add(cb: CallbackQuery, state: FSMContext):
    await state.set_state(WorkoutEdit.add_pick_muscle)
    await cb.message.answer("Обери групу м’язів:", reply_markup=ik_muscles("waddex"))
    await cb.answer()


@router.callback_query(F.data.startswith("waddex:muscle:"), WorkoutEdit.add_pick_muscle)
async def waddex_pick_muscle(cb: CallbackQuery, state: FSMContext):
    muscle = cb.data.split("waddex:muscle:", 1)[1]
    rows, _ = await db.find_exercises(cb.from_user.id, muscle, None, 0, page_size=20)
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    b = InlineKeyboardBuilder()
    b.button(text="➕ Нова вправа (своя назва)", callback_data="waddex:new")
    for r in rows[:20]:
        b.button(text=f"➕ {r['name'][:30]}", callback_data=f"waddex:pick:{r['id']}")
    b.button(text="↩️ Назад", callback_data="wedit:items")
    b.adjust(1)

    await cb.message.edit_text(f"Обери вправу (*{muscle}*) або створи нову:", parse_mode="Markdown",
                               reply_markup=b.as_markup())
    await cb.answer()


@router.callback_query(F.data == "waddex:new")
async def waddex_new(cb: CallbackQuery, state: FSMContext):
    await state.set_state(WorkoutEdit.new_ex_name)
    await cb.message.answer("Введи назву нової вправи:", reply_markup=kb_back())
    await cb.answer()


@router.message(WorkoutEdit.new_ex_name)
async def waddex_new_name(m: Message, state: FSMContext):
    name = safe_text(m.text, 80)
    if len(name) < 3:
        await m.answer("Назва закоротка. Спробуй ще раз.")
        return
    await state.update_data(new_ex_name=name)
    await state.set_state(WorkoutEdit.new_ex_muscle)
    await m.answer("Обери групу м’язів:", reply_markup=ik_muscles("wnewex"))


@router.callback_query(F.data.startswith("wnewex:muscle:"), WorkoutEdit.new_ex_muscle)
async def waddex_new_muscle(cb: CallbackQuery, state: FSMContext):
    muscle = cb.data.split("wnewex:muscle:", 1)[1]
    await state.update_data(new_ex_muscle=muscle)
    await state.set_state(WorkoutEdit.new_ex_equipment)
    await cb.message.answer("Обери обладнання:", reply_markup=ik_equipment("wnewex"))
    await cb.answer()


@router.callback_query(F.data.startswith("wnewex:eq:"), WorkoutEdit.new_ex_equipment)
async def waddex_new_eq(cb: CallbackQuery, state: FSMContext):
    eq = cb.data.split("wnewex:eq:", 1)[1]
    await state.update_data(new_ex_equipment=eq)
    await state.set_state(WorkoutEdit.new_ex_instructions)
    await cb.message.answer("Опис/техніка (або `-` щоб пропустити):", parse_mode="Markdown")
    await cb.answer()


@router.message(WorkoutEdit.new_ex_instructions)
async def waddex_new_finish(m: Message, state: FSMContext):
    data = await state.get_data()
    ins = (m.text or "").strip()
    if ins == "-":
        ins = ""
    ins = safe_text(ins, 300)
    await db.ensure_user(m.from_user.id)
    try:
        ex_id = await db.create_exercise(
            m.from_user.id,
            data["new_ex_name"],
            data["new_ex_muscle"],
            data["new_ex_equipment"],
            ins
        )
    except Exception:
        await m.answer("⚠️ Не вдалося створити вправу (можливо, така назва вже є).", reply_markup=kb_main())
        await state.clear()
        return

    await state.set_state(WorkoutEdit.add_params)
    await state.update_data(picked_ex_id=ex_id)
    await m.answer("✅ Вправу створено. Введи параметри: `сети повтори відпочинок_сек` (напр. `3 10 90`)",
                   parse_mode="Markdown", reply_markup=kb_back())


@router.callback_query(F.data.startswith("waddex:pick:"))
async def waddex_pick_existing(cb: CallbackQuery, state: FSMContext):
    ex_id = int(cb.data.split("waddex:pick:", 1)[1])
    await state.set_state(WorkoutEdit.add_params)
    await state.update_data(picked_ex_id=ex_id)
    ex = await db.get_exercise(ex_id, cb.from_user.id)
    await cb.message.answer(
        f"Вибрано: *{ex['name']}*\nВведи параметри: `сети повтори відпочинок_сек` (напр. `3 10 90`)",
        parse_mode="Markdown",
        reply_markup=kb_back()
    )
    await cb.answer()


@router.message(WorkoutEdit.add_params)
async def waddex_add_params(m: Message, state: FSMContext):
    data = await state.get_data()
    wid = int(data.get("wid", 0))
    ex_id = int(data.get("picked_ex_id", 0))
    if not wid or not ex_id:
        await m.answer("⚠️ Не вдалося. Відкрий тренування і спробуй ще раз.", reply_markup=kb_main())
        await state.clear()
        return

    parts = (m.text or "").strip().split()
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        await m.answer("Формат: `3 10 90`", parse_mode="Markdown")
        return

    sets, reps, rest = map(int, parts)
    await db.add_workout_item(wid, ex_id, sets, reps, rest)

    await m.answer("✅ Додано у тренування.", reply_markup=kb_main())
    await state.clear()


@router.message(F.text == BTN_W_HISTORY)
async def history(m: Message):
    rows = await db.fetchall('''
        SELECT s.id, s.started_at, s.finished_at, w.name AS wname
        FROM sessions s
        LEFT JOIN workouts w ON w.id = s.workout_id
        WHERE s.user_id=? AND s.finished_at IS NOT NULL
        ORDER BY s.finished_at DESC
        LIMIT 20
    ''', (m.from_user.id,))
    if not rows:
        await m.answer("Поки немає завершених тренувань.")
        return
    lines = ["📜 *Останні тренування:*", ""]
    for r in rows:
        dt = str(r["finished_at"])[:10]
        nm = r["wname"] or "Без назви"
        lines.append(f"• {dt} — {nm}")
    await m.answer("\n".join(lines), parse_mode="Markdown")


@router.callback_query(F.data.startswith("log:start:"))
async def log_start(cb: CallbackQuery, state: FSMContext):
    wid = int(cb.data.split("log:start:", 1)[1])
    w = await db.get_workout(wid, cb.from_user.id)
    if not w:
        await cb.answer("Не знайдено", show_alert=True)
        return
    items = await db.get_workout_items(wid)
    if not items:
        await cb.answer("Порожнє тренування", show_alert=True)
        return

    await db.ensure_user(cb.from_user.id)
    sid = await db.start_session(cb.from_user.id, wid)

    await state.set_state(LogWorkout.enter_set)
    await state.update_data(
        session_id=sid,
        workout_id=wid,
        item_index=0,
        set_no=1,
        items=[{
            "exercise_id": int(it["exercise_id"]),
            "ex_name": it["ex_name"],
            "sets": int(it["sets"]),
            "reps": int(it["reps"]),
            "rest": int(it["rest_sec"]),
        } for it in items]
    )

    first = items[0]
    await cb.message.answer(
        f"▶️ *Старт:* {w['name']}\n\n"
        f"Вправа 1/{len(items)}: *{first['ex_name']}*\n"
        f"План: {first['sets']}x{first['reps']} | відпочинок {first['rest_sec']}с\n\n"
        "Введи: `вага повт` (напр. `40 10`) або `0`",
        parse_mode="Markdown",
        reply_markup=kb_back()
    )
    await cb.answer()


@router.message(LogWorkout.enter_set)
async def log_enter_set(m: Message, state: FSMContext):
    data = await state.get_data()
    sid = int(data["session_id"])
    items = data["items"]
    item_index = int(data["item_index"])
    set_no = int(data["set_no"])

    cur = items[item_index]
    total_sets = int(cur["sets"])

    txt = (m.text or "").strip()
    if txt == "0":
        await db.add_session_set(sid, cur["exercise_id"], set_no, None, None)
    else:
        parts = txt.split()
        if len(parts) != 2:
            await m.answer("Формат: `40 10` або `0`", parse_mode="Markdown")
            return
        try:
            weight = float(parts[0].replace(",", "."))
            reps = int(parts[1])
        except Exception:
            await m.answer("Формат: `40 10` або `0`", parse_mode="Markdown")
            return
        await db.add_session_set(sid, cur["exercise_id"], set_no, weight, reps)

    if set_no < total_sets:
        set_no += 1
        await state.update_data(set_no=set_no)
        await m.answer(f"✅ Записано. *{cur['ex_name']}* — сет {set_no}/{total_sets}\nВведи: `вага повт` або `0`",
                       parse_mode="Markdown")
        return

    item_index += 1
    if item_index >= len(items):
        await db.finish_session(sid)
        today_iso = date.today().isoformat()
        await db.increment_membership_if_active(m.from_user.id, today_iso)
        await state.clear()
        await m.answer("🏁 *Тренування завершено!* ✅", parse_mode="Markdown", reply_markup=kb_main())
        return

    await state.update_data(item_index=item_index, set_no=1)
    nxt = items[item_index]
    await m.answer(
        f"➡️ Вправа {item_index + 1}/{len(items)}: *{nxt['ex_name']}*\n"
        f"План: {nxt['sets']}x{nxt['reps']} | відпочинок {nxt['rest']}с\n\n"
        "Введи сет 1: `вага повт` або `0`",
        parse_mode="Markdown"
    )