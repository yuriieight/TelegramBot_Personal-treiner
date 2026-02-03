from aiogram.fsm.state import StatesGroup, State

class ExAdd(StatesGroup):
    name = State()
    muscle = State()
    equipment = State()
    instructions = State()

class ExSearch(StatesGroup):
    query = State()

class ExEdit(StatesGroup):
    pick = State()
    field = State()
    new_value = State()

class WorkoutCreate(StatesGroup):
    name = State()
    focus = State()
    day = State()
    picking_exercises = State()
    set_params = State()

class WorkoutEdit(StatesGroup):
    menu = State()
    rename = State()
    set_day = State()
    set_focus = State()

    items_menu = State()
    add_pick_muscle = State()
    add_pick_ex = State()
    add_params = State()
    edit_item_params = State()
    # НОВЕ: для зміни позиції
    edit_item_position = State()

    new_ex_name = State()
    new_ex_muscle = State()
    new_ex_equipment = State()
    new_ex_instructions = State()

class LogWorkout(StatesGroup):
    enter_set = State()

class MembershipSet(StatesGroup):
    purchased = State()
    valid_until = State()
    total_sessions = State()

class ProgressSearch(StatesGroup):
    waiting_for_name = State()