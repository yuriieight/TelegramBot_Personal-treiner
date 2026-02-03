from aiogram.utils.keyboard import ReplyKeyboardBuilder, InlineKeyboardBuilder
from aiogram.types import ReplyKeyboardMarkup, InlineKeyboardMarkup
from app.seed import MUSCLES, EQUIPMENT
from app.utils import DOW_NAMES

def kb_main() -> ReplyKeyboardMarkup:
    from app.texts import BTN_WORKOUTS, BTN_EXERCISES, BTN_PROGRESS, BTN_MEMBERSHIP, BTN_HELP
    b = ReplyKeyboardBuilder()
    b.button(text=BTN_WORKOUTS)
    b.button(text=BTN_EXERCISES)
    b.button(text=BTN_PROGRESS)
    b.button(text=BTN_MEMBERSHIP)
    b.button(text=BTN_HELP)
    b.adjust(2, 2, 1)
    return b.as_markup(resize_keyboard=True)

def kb_back() -> ReplyKeyboardMarkup:
    from app.texts import BTN_BACK
    b = ReplyKeyboardBuilder()
    b.button(text=BTN_BACK)
    return b.as_markup(resize_keyboard=True)

def ik_muscles(prefix: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for m in MUSCLES:
        b.button(text=m, callback_data=f"{prefix}:muscle:{m}")
    b.adjust(2, 2, 2, 2)
    return b.as_markup()

def ik_equipment(prefix: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for e in EQUIPMENT:
        b.button(text=e, callback_data=f"{prefix}:eq:{e}")
    b.adjust(2, 2, 2)
    return b.as_markup()

def ik_days(prefix: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for i, d in enumerate(DOW_NAMES):
        b.button(text=d, callback_data=f"{prefix}:day:{i}")
    b.button(text="Без прив’язки", callback_data=f"{prefix}:day:none")
    b.adjust(4, 3)
    return b.as_markup()
