from datetime import datetime, timedelta, date
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.exceptions import TelegramBadRequest

from app.texts import BTN_PROGRESS, BTN_BACK, BTN_CALENDAR, BTN_EX_STATS
from app.keyboards import kb_main, kb_back, ik_muscles
from app.utils import month_calendar_with_marks, safe_text
from app import db
from app.states import ProgressSearch

router = Router()


def _progress_kb():
    from aiogram.utils.keyboard import ReplyKeyboardBuilder
    b = ReplyKeyboardBuilder()
    b.button(text=BTN_CALENDAR)
    b.button(text=BTN_EX_STATS)
    b.button(text=BTN_BACK)
    b.adjust(2, 1)
    return b.as_markup(resize_keyboard=True)


@router.message(F.text == BTN_PROGRESS)
async def progress(m: Message, state: FSMContext):
    await state.clear()
    total = await db.count_sessions(m.from_user.id)
    week_since = (datetime.utcnow() - timedelta(days=7)).isoformat(timespec="seconds")
    month_since = (datetime.utcnow() - timedelta(days=30)).isoformat(timespec="seconds")
    wcount = await db.count_sessions(m.from_user.id, since_iso=week_since)
    mcount = await db.count_sessions(m.from_user.id, since_iso=month_since)
    prs = await db.top_prs(m.from_user.id, limit=5)

    lines = [
        "📈 *Твій прогрес:*",
        f"• Всього тренувань: *{total}*",
        f"• За 7 днів: *{wcount}*",
        f"• За 30 днів: *{mcount}*",
        "",
        "🏆 *Топ PR (макс вага):*"
    ]
    if prs:
        for r in prs:
            if r["max_w"] is None:
                continue
            lines.append(f"• {r['ex_name']}: *{float(r['max_w']):g} кг*")
    else:
        lines.append("— поки немає даних")

    await m.answer("\n".join(lines), parse_mode="Markdown", reply_markup=_progress_kb())


@router.message(F.text == BTN_BACK)
async def back(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("📍 Головне меню:", reply_markup=kb_main())


# --- КАЛЕНДАР ---
@router.message(F.text == BTN_CALENDAR)
async def calendar_now(m: Message, state: FSMContext):
    today = date.today()
    await state.update_data(cal_year=today.year, cal_month=today.month)
    await _send_calendar(m, state, m.from_user.id)


async def _send_calendar(m: Message, state: FSMContext, user_id: int, edit: bool = False):
    data = await state.get_data()
    y = int(data["cal_year"])
    mo = int(data["cal_month"])
    days = await db.month_workout_days(user_id, y, mo)
    caltxt = month_calendar_with_marks(y, mo, days)

    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️", callback_data="cal:prev")
    kb.button(text="Сьогодні", callback_data="cal:today")
    kb.button(text="➡️", callback_data="cal:next")
    kb.adjust(3)

    txt = "🗓 *Календар тренувань* (• = тренування):\n\n```text\n" + caltxt + "\n```"
    if edit:
        try:
            await m.edit_text(txt, parse_mode="Markdown", reply_markup=kb.as_markup())
        except TelegramBadRequest as e:
            if "message is not modified" in str(e).lower():
                return
            raise
    else:
        await m.answer(txt, parse_mode="Markdown", reply_markup=kb.as_markup())


@router.callback_query(F.data.in_({"cal:prev", "cal:next", "cal:today"}))
async def cal_nav(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    y = int(data.get("cal_year", date.today().year))
    mo = int(data.get("cal_month", date.today().month))
    if cb.data == "cal:today":
        y, mo = date.today().year, date.today().month
    elif cb.data == "cal:prev":
        mo -= 1
        if mo <= 0:
            mo = 12
            y -= 1
    elif cb.data == "cal:next":
        mo += 1
        if mo >= 13:
            mo = 1
            y += 1
    await state.update_data(cal_year=y, cal_month=mo)
    await _send_calendar(cb.message, state, cb.from_user.id, edit=True)
    await cb.answer()


# --- СТАТИСТИКА ВПРАВ ---

@router.message(F.text == BTN_EX_STATS)
async def ex_stats_prompt(m: Message, state: FSMContext):
    await state.set_state(ProgressSearch.waiting_for_name)
    # Пропонуємо ввести назву АБО обрати м'яз зі списку
    await m.answer(
        "Введи назву вправи (або її частину) або *обери категорію*:",
        parse_mode="Markdown",
        reply_markup=ik_muscles("prog")
    )


@router.callback_query(F.data.startswith("prog:muscle:"), ProgressSearch.waiting_for_name)
async def progress_muscle_pick(cb: CallbackQuery, state: FSMContext):
    muscle = cb.data.split("prog:muscle:", 1)[1]
    # Шукаємо всі вправи цієї групи
    rows, count = await db.find_exercises(cb.from_user.id, muscle=muscle, query=None, page=0, page_size=50)

    if not rows:
        await cb.answer("Вправ не знайдено.")
        return

    b = InlineKeyboardBuilder()
    for r in rows:
        # Кнопка для кожної вправи
        b.button(text=r['name'][:30], callback_data=f"prog:ex:{r['id']}")
    b.adjust(1)

    await cb.message.edit_text(f"Вправи: *{muscle}*", reply_markup=b.as_markup(), parse_mode="Markdown")
    await cb.answer()


@router.callback_query(F.data.startswith("prog:ex:"), ProgressSearch.waiting_for_name)
async def progress_ex_pick(cb: CallbackQuery, state: FSMContext):
    ex_id = int(cb.data.split("prog:ex:", 1)[1])
    # Показуємо статистику для обраної вправи
    await show_exercise_stats(cb.message, cb.from_user.id, ex_id)
    await cb.answer()
    await state.clear()


@router.message(ProgressSearch.waiting_for_name)
async def ex_stats_search(m: Message, state: FSMContext):
    q = safe_text(m.text, 80)
    # Шукаємо вправи за назвою
    rows, total = await db.find_exercises(m.from_user.id, muscle=None, query=q, page=0, page_size=10)

    if not rows:
        await m.answer("Не знайшов вправу. Спробуй іншу назву або обери категорію вище.")
        return

    if len(rows) == 1:
        # Якщо результат один - показуємо зразу
        await show_exercise_stats(m, m.from_user.id, rows[0]['id'])
        await state.clear()
    else:
        # Якщо декілька - даємо вибрати
        b = InlineKeyboardBuilder()
        for r in rows:
            b.button(text=r['name'][:30], callback_data=f"prog:ex:{r['id']}")
        b.adjust(1)
        await m.answer(f"Знайдено декілька вправ ({total}). Обери:", reply_markup=b.as_markup())


async def show_exercise_stats(message: Message, user_id: int, ex_id: int):
    # Отримуємо дані вправи
    ex = await db.get_exercise(ex_id, user_id)
    if not ex:
        if isinstance(message, Message):
            await message.answer("Вправа не знайдена.")
        return

    sets = await db.exercise_last_sets(user_id, ex_id, limit=15)
    pr = await db.exercise_pr(user_id, ex_id)

    header = f"📌 *{ex['name']}*"
    pr_text = f"🏆 PR: *{float(pr):g} кг*" if pr else "🏆 PR: —"

    if not sets:
        await message.answer(f"{header}\n{pr_text}\n\nПоки немає записів тренувань.", parse_mode="Markdown")
        return

    lines = [header, pr_text, "", "📋 *Останні підходи:*"]
    for r in sets:
        dt = str(r["finished_at"])[:10]
        w_val = float(r['weight']) if r['weight'] is not None else 0
        r_val = r['reps']
        lines.append(f"• {dt} — *{w_val:g} кг* × {r_val}")

    # Відправляємо нове повідомлення зі статистикою
    await message.answer("\n".join(lines), parse_mode="Markdown", reply_markup=kb_main())