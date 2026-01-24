import os
import asyncio
import logging
from datetime import datetime, timedelta
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.utils.keyboard import ReplyKeyboardBuilder, InlineKeyboardBuilder
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from utils.database import Database

load_dotenv()
db = Database()
bot = Bot(token=os.getenv("BOT_TOKEN"))
dp = Dispatcher()

# ADMIN SOZLAMALARI
ADMIN_LOGIN = "admin"
ADMIN_PASS = "123" 

class AdForm(StatesGroup):
    type = State()
    from_loc = State()
    to_loc = State()
    date = State()
    hour = State()
    minute = State()
    phone = State()
    comment = State()
    confirm = State()

class AdminState(StatesGroup):
    login, password, broadcast = State(), State(), State()

# --- TUGMALAR ---
def main_menu():
    builder = ReplyKeyboardBuilder()
    builder.button(text="🙋‍♂️ Yo'lovchiman")
    builder.button(text="🚗 Haydovchiman")
    builder.button(text="🗂 Mening e'lonlarim")
    builder.adjust(2)
    return builder.as_markup(resize_keyboard=True)

def time_kb(mode, selected_hour=None):
    builder = InlineKeyboardBuilder()
    if mode == "hour":
        for i in range(24):
            builder.button(text=f"{i:02d}", callback_data=f"hour_{i}")
        builder.adjust(6)
    else:
        builder.button(text="00", callback_data=f"min_{selected_hour}_00")
        builder.button(text="30", callback_data=f"min_{selected_hour}_30")
        builder.adjust(2)
    return builder.as_markup()

# --- HANDLERLAR ---

@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    db.add_user(message.from_user.id)
    await message.answer("Xush kelibsiz! Yo'nalishni tanlang:", reply_markup=main_menu())

@dp.message(F.text.in_(["🙋‍♂️ Yo'lovchiman", "🚗 Haydovchiman"]))
async def start_ad(message: types.Message, state: FSMContext):
    role = 'passenger' if "Yo'lovchi" in message.text else 'driver'
    await state.update_data(type=role)
    await state.set_state(AdForm.from_loc)
    await message.answer("📍 Qayerdan? (tuman, viloyat shaxar nomi)", reply_markup=types.ReplyKeyboardRemove())

@dp.message(AdForm.from_loc)
async def set_from(message: types.Message, state: FSMContext):
    await state.update_data(from_loc=message.text.strip())
    await state.set_state(AdForm.to_loc)
    await message.answer("🏁 Qayerga?")

@dp.message(AdForm.to_loc)
async def set_to(message: types.Message, state: FSMContext):
    await state.update_data(to_loc=message.text.strip())
    await state.set_state(AdForm.date)
    kb = ReplyKeyboardBuilder()
    kb.button(text="Bugun")
    kb.button(text="Ertaga")
    await message.answer("📅 Sanani tanlang:", reply_markup=kb.as_markup(resize_keyboard=True))

@dp.message(AdForm.date, F.text.in_(["Bugun", "Ertaga"]))
async def set_date(message: types.Message, state: FSMContext):
    target_date = datetime.now() if message.text == "Bugun" else datetime.now() + timedelta(days=1)
    await state.update_data(date=target_date.strftime("%Y-%m-%d"))
    await state.set_state(AdForm.hour)
    await message.answer("⏰ Soatni tanlang:", reply_markup=time_kb("hour"))

@dp.callback_query(F.data.startswith("hour_"))
async def set_hour(call: types.CallbackQuery, state: FSMContext):
    hour = call.data.split("_")[1]
    await call.message.edit_text(f"⏰ Soat: {hour.zfill(2)}\nEndi daqiqani tanlang:", reply_markup=time_kb("min", hour))

@dp.callback_query(F.data.startswith("min_"))
async def set_min(call: types.CallbackQuery, state: FSMContext):
    _, hour, minute = call.data.split("_")
    time_str = f"{hour.zfill(2)}:{minute}"
    await state.update_data(time=time_str)
    await call.message.delete()
    await state.set_state(AdForm.phone)
    await call.message.answer("📞 Telefon raqamingizni yuboring:")

@dp.message(AdForm.phone)
async def set_phone(message: types.Message, state: FSMContext):
    await state.update_data(phone=message.text.strip())
    await state.set_state(AdForm.comment)
    kb = ReplyKeyboardBuilder()
    kb.button(text="❌ Izohsiz")
    await message.answer("💬 Qo'shimcha izoh qoldirasizmi? (Narx, yuk, bo'sh joy...)", reply_markup=kb.as_markup(resize_keyboard=True))

@dp.message(AdForm.comment)
async def set_comment(message: types.Message, state: FSMContext):
    comment = "" if message.text == "❌ Izohsiz" else message.text
    await state.update_data(comment=comment)
    data = await state.get_data()
    
    summary = (
        f"🧐 **E'lonni tasdiqlang:**\n\n"
        f"👤 Turi: {'Haydovchi' if data['type']=='driver' else 'Yoʻlovchi'}\n"
        f"📍 Yo'nalish: {data['from_loc'].capitalize()} ➔ {data['to_loc'].capitalize()}\n"
        f"📅 Sana: {data['date']}\n"
        f"⏰ Vaqt: {data['time']}\n"
        f"📞 Tel: {data['phone']}\n"
        f"💬 Izoh: {comment if comment else 'Yoʻq'}"
    )
    
    kb = ReplyKeyboardBuilder()
    kb.button(text="✅ Tasdiqlash")
    kb.button(text="🗑 Bekor qilish")
    await state.set_state(AdForm.confirm)
    await message.answer(summary, reply_markup=kb.as_markup(resize_keyboard=True), parse_mode="Markdown")

@dp.message(AdForm.confirm, F.text == "✅ Tasdiqlash")
async def process_confirm(message: types.Message, state: FSMContext):
    data = await state.get_data()
    db.add_ad(message.from_user.id, data['type'], data['from_loc'], data['to_loc'], data['date'], data['time'], data['phone'], data['comment'])
    
    await message.answer("🎉 E'loningiz qabul qilindi!", reply_markup=main_menu())
    
    matches = db.get_matches(data['type'], data['from_loc'], data['to_loc'], data['date'], data['time'])
    if matches:
        await message.answer("🔍 **Sizga mos hamrohlar topildi:**", parse_mode="Markdown")
        for ad in matches:
            role_icon = "🚗" if ad[2] == 'driver' else "🙋‍♂️"
            comment_text = f"\n💬 Izoh: {ad[8]}" if ad[8] else ""
            await message.answer(f"{role_icon} {ad[3].capitalize()} - {ad[4].capitalize()}\n⏰ {ad[6]} {comment_text}\n📞 {ad[7]}")
            
            try:
                alert = f"🔔 Yangi mos e'lon!\n📍 {data['from_loc']} - {data['to_loc']}\n⏰ {data['time']}\n📞 {data['phone']}"
                await bot.send_message(ad[1], alert)
            except: pass
    await state.clear()

@dp.message(F.text == "🗑 Bekor qilish")
async def cancel_process(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer("🔄 Jarayon bekor qilindi.", reply_markup=main_menu())

# --- ADMIN PANEL (YANGILANGAN) ---
@dp.message(Command("admin"))
async def admin_auth(message: types.Message, state: FSMContext):
    await message.answer("👤 Admin login:")
    await state.set_state(AdminState.login)

@dp.message(AdminState.login)
async def process_login(message: types.Message, state: FSMContext):
    if message.text == ADMIN_LOGIN:
        await message.answer("🔑 Parol:")
        await state.set_state(AdminState.password)
    else: await state.clear()

@dp.message(AdminState.password)
async def process_pass(message: types.Message, state: FSMContext):
    if message.text == ADMIN_PASS:
        builder = InlineKeyboardBuilder()
        builder.button(text="📣 Reklama", callback_data="adm_send")
        builder.button(text="📊 Statistika", callback_data="adm_stats")
        builder.adjust(1)
        await message.answer("✅ Admin Panelga xush kelibsiz!", reply_markup=builder.as_markup())
        await state.clear()

@dp.callback_query(F.data == "admin_menu")
async def admin_menu_back(call: types.CallbackQuery):
    builder = InlineKeyboardBuilder()
    builder.button(text="📣 Reklama", callback_data="adm_send")
    builder.button(text="📊 Statistika", callback_data="adm_stats")
    builder.adjust(1)
    await call.message.edit_text("✅ Admin Panel:", reply_markup=builder.as_markup())

@dp.callback_query(F.data == "adm_stats")
async def show_stats(call: types.CallbackQuery):
    # Bu yerda yangi get_detailed_stats ishlatiladi
    total_u, total_a, active_a, finished_a, today_a = db.get_detailed_stats()
    
    stats_text = (
        "📊 **BOTNING TO'LIQ STATISTIKASI**\n\n"
        f"👥 **Foydalanuvchilar:** {total_u} nafar\n"
        f"📝 **Jami e'lonlar:** {total_a} ta\n"
        "--- --- --- --- ---\n"
        f"🟢 **Hozir faol:** {active_a} ta\n"
        f"✅ **Yakunlangan:** {finished_a} ta\n"
        f"📅 **Bugungi yangi:** {today_a} ta\n\n"
        f"🕒 _Yangilangan: {datetime.now().strftime('%H:%M')}_"
    )
    
    kb = InlineKeyboardBuilder()
    kb.button(text="🔄 Yangilash", callback_data="adm_stats")
    kb.button(text="⬅️ Orqaga", callback_data="admin_menu")
    kb.adjust(1)
    
    await call.message.edit_text(stats_text, reply_markup=kb.as_markup(), parse_mode="Markdown")

# --- MENING E'LONLARIM ---
@dp.message(F.text == "🗂 Mening e'lonlarim")
async def my_ads(message: types.Message):
    ads = db.get_my_ads(message.from_user.id)
    if not ads:
        await message.answer("Sizda hali faol e'lonlar yo'q.")
        return
    for ad in ads:
        kb = InlineKeyboardBuilder()
        kb.button(text="🗑 O'chirish", callback_data=f"del_{ad[0]}")
        await message.answer(f"📍 {ad[3]}-{ad[4]}\n📅 {ad[5]} ⏰ {ad[6]}", reply_markup=kb.as_markup())

@dp.callback_query(F.data.startswith("del_"))
async def del_ad(call: types.CallbackQuery):
    db.delete_ad(call.data.split("_")[1])
    await call.message.edit_text("✅ E'lon o'chirildi va statistika yangilandi.")

# --- AUTO CLEANUP ---
async def auto_cleanup():
    while True:
        try:
            db.cleanup_old_ads()
        except Exception as e:
            logging.error(f"Cleanup error: {e}")
        await asyncio.sleep(600) 

async def main():
    asyncio.create_task(auto_cleanup())
    print("🚀 Bot barcha yangi funksiyalar bilan ishga tushdi...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())