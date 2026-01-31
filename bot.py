import os
import logging
import asyncio
from datetime import datetime, timedelta
import pytz
import re
import requests
from bs4 import BeautifulSoup
from telegram import Update, ReplyKeyboardMarkup, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler
import google.generativeai as genai

# Logging setup
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Set API keys directly
BOT_TOKEN = "7787459044:AAFOKCxBPz3v6iAoStNt9rrQ8mbRJPLOrWI"
GEMINI_API_KEY = "AIzaSyCNtA5amgTJec5_biSLsZNl-RwHzqpjttQ"

# Configure Gemini AI
genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel('gemini-1.5-flash-latest')

# Global dictionary to store conversation contexts
conversation_contexts = {}

# Notification status for users
notification_status = {}

# Web search function
async def search_web(query: str) -> str:
    """Search the web for information"""
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        
        # Use DuckDuckGo for search (no API key needed)
        search_url = f"https://duckduckgo.com/html/?q={requests.utils.quote(query)}"
        response = requests.get(search_url, headers=headers, timeout=10)
        
        if response.status_code == 200:
            soup = BeautifulSoup(response.content, 'html.parser')
            results = soup.find_all('a', class_='result__a')
            
            search_results = []
            for i, result in enumerate(results[:3]):  # Top 3 results
                title = result.get_text().strip()
                if title:
                    search_results.append(f"{i+1}. {title}")
            
            if search_results:
                return "🌐 İnternetdə tapılan məlumatlar:\n" + "\n".join(search_results)
            else:
                return "🌐 Axtarış nəticəsi tapılmadı."
        else:
            return "🌐 Axtarış zamanı xəta baş verdi."

            
    except Exception as e:
        logger.error(f"Web search error: {e}")
        return "🌐 Axtarış zamanı texniki xəta baş verdi."

# Azerbaijan timezone
BAKU_TZ = pytz.timezone('Asia/Baku')

# Class schedules data
CLASS_SCHEDULES = {
    "I növbə": {
        "1-ci": {"start": "08:30", "end": "09:50"},
        "2-ci": {"start": "10:05", "end": "11:25"},
        "3-cü": {"start": "11:40", "end": "13:00"}
    },
    "II növbə": {
        "1-ci": {"start": "13:15", "end": "14:35"},
        "2-ci": {"start": "14:50", "end": "16:10"},
        "3-cü": {"start": "16:25", "end": "17:45"}
    }
}

# Weekly schedule data
WEEKLY_SCHEDULE = {
    "Bazar ertəsi": [
        "1-ci saat - Azərbaycan dilində akademik və işgüzar kommunikasiya ( mühazirə ) - otaq ➡️ 1112",
        "2-ci saat - Heyvan ekologiyası ( laboratoriya ) - otaq ➡️ 1405",
        "3-cü saat - Xarici dildə akademik və işgüzar kommunikasiya ( seminar ) - otaq ➡️ 1112"
    ],
    "Çərşənbə axşamı": [
        "1-ci saat - Heyvan ekologiyası ( mühazirə ) - otaq ➡️ 1305",
        "2-ci saat - Azərbaycan tarixi ( mühazirə ) - otaq ➡️ 1005",
        "3-cü saat - Xarici dildə akademik və işgüzar kommunikasiya - otaq ➡️ 1112"
    ],
    "Çərşənbə": [],  # No classes
    "Cümə axşamı": [
        "1-ci saat - Ümumi ekologiya ( laboratoriya ) - otaq ➡️ 1311",
        "2-ci saat - Ümumi ekologiya ( mühazirə ) - otaq ➡️ 1008",
        "3-cü saat - Azərbaycan tarixi ( seminar ) - otaq ➡️ 1006"
    ],
    "Cümə": [
        "1-ci saat - Ekologiyada informasiya texnologiyalarının tətbiqi ( mühazirə ) - otaq ➡️ 1105",
        "2-ci saat - Xarici dildə akademik və işgüzar kommunikasiya - otaq ➡️ 1118",
        "3-cü saat - Azərbaycan dilində akademik və işgüzar kommunikasiya ( mühazirə ) - otaq ➡️ 1004"
    ],
    "Şənbə": [],  # No classes
    "Bazar": []   # No classes
}

# Main keyboard with notifications button added in 3rd position
def get_main_keyboard():
    keyboard = [
        ['Dərs cədvəli 📚'],
        ['Dərsin bitməsinə qalan vaxt ⏳'],
        ['Bildirişlər 📣'],
        ['Süni intellekt ( Aİ ) dəstəyi 🤖']
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=False)

# AI conversation keyboard
def get_ai_keyboard():
    keyboard = [
        ['Söhbəti sıfırla 🔄'],
        ['Süni intellekt sessiyasını sonlandır 🛑']
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=False)

# Notifications keyboard
def get_notifications_keyboard():
    keyboard = [
        [InlineKeyboardButton("Bildirişləri aktiv et 🔔", callback_data="activate_notifications")],
        [InlineKeyboardButton("Bildirişləri deaktiv et 🔕", callback_data="deactivate_notifications")],
        [InlineKeyboardButton("Bu günün dərsləri 📑", callback_data="today_schedule")]
    ]
    return InlineKeyboardMarkup(keyboard)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Start command - welcome message with user's name"""
    if update.message:
        user_first_name = update.effective_user.first_name or "İstifadəçi"
        message = f"*Salam {user_first_name}  bota xoş gəlmişsiniz\\!*\n\n"
        message += "_Siz Universitetin rəsmi məlumat botuna daxil olmusunuz\\._\n\n"
        message += "Burada fakültələr, qəbul şərtləri, tədris planı və digər zəruri "
        message += "məlumatlarla tanış ola bilərsiniz\\.\n\n"
        message += "Zəhmət olmasa, maraqlandığınız mövzunu seçin\\. ⬇️\n\n"
        message += "📋 *Əmrlər:*\n"
        message += "/faculty \\- Fakültələr haqqında məlumat\n"
        message += "/entrance \\- Qəbul şərtləri\n"
        message += "/campus\\_view \\- Kampus görünüşü\n"
        message += "/location \\- Üniversitetin ünvanı"
        
        await update.message.reply_text(
            message, 
            parse_mode='MarkdownV2',
            reply_markup=get_main_keyboard()
        )

async def faculty(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Faculty command - list of faculties"""
    if update.message:
        message = "Universitetdə 7 fakültə mövcuddur:\n\n"
        message += "1. İqtisadiyyat və idarəetmə;\n"
        message += "2. Fizika və elektroenergetika;\n"
        message += "3. Tarix və coğrafiya;\n"
        message += "4. Filologiya;\n"
        message += "5. Mühəndislik;\n"
        message += "6. Riyaziyyat;\n"
        message += "7. Kimya və biologiya.\n\n"
        message += "Daha ətraflı məlumatla aşağıdakı linkə keçid etməklə tanış ola bilərsiniz:\n"
        message += "https://www.sdu.edu.az/az/faculties"
        
        await update.message.reply_text(message, reply_markup=get_main_keyboard())

async def entrance(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Entrance command - admission requirements"""
    if update.message:
        message = "Qəbul şərtləri ilə aşağıdakı linkə keçid etməklə tanış ola bilərsiniz:\n"
        message += "https://www.sdu.edu.az/userfiles/file/pdfs/Plan_2024.pdf"
        
        await update.message.reply_text(message, reply_markup=get_main_keyboard())

async def campus_view(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Campus view command - campus photo"""
    if not update.message:
        return
        
    try:
        photo_path = 'uni.sekil.jpg'
        
        if os.path.exists(photo_path):
            with open(photo_path, 'rb') as photo:
                await update.message.reply_photo(photo=photo, reply_markup=get_main_keyboard())
        else:
            await update.message.reply_text(
                'Kampüs resmi dosyası bulunamadı!', 
                reply_markup=get_main_keyboard()
            )
    except Exception as e:
        logger.error(f"Campus photo error: {e}")
        await update.message.reply_text(
            'Kampüs resmi gönderilirken bir hata oluştu.',
            reply_markup=get_main_keyboard()
        )

async def location(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Location command - university address"""
    if update.message:
        message = "Sumqayıt Dövlət Universiteti\n"
        message += "1 Baku Street, Sumqayit 5008\n\n"
        message += "📍 Xəritədə görüntüləmək üçün:\n"
        message += "https://maps.app.goo.gl/5atKtA2s9w8j8Lid7"
        
        await update.message.reply_text(message, reply_markup=get_main_keyboard())

async def show_schedule(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show class schedule"""
    if update.message:
        message = "🗓️ I gün -\n"
        message += "1-ci saat - Azərbaycan dilində akademik və işgüzar kommunikasiya ( mühazirə ) - otaq ➡️ 1112\n"
        message += "2-ci saat - Heyvan ekologiyası ( laboratoriya ) - otaq ➡️ 1405\n"
        message += "3-cü saat - Xarici dildə akademik və işgüzar kommunikasiya ( seminar ) - otaq ➡️ 1112\n\n"
        
        message += "🗓️ II gün -\n"
        message += "1-ci saat - Heyvan ekologiyası ( mühazirə ) - otaq ➡️ 1305\n"
        message += "2-ci saat - Azərbaycan tarixi ( mühazirə ) - otaq ➡️ 1005\n"
        message += "3-cü saat - Xarici dildə akademik və işgüzar kommunikasiya - otaq ➡️ 1112\n\n"
        
        message += "🗓️ III gün - Bu gün üçün dərs cədvəli təyin olunmamışdır.\n\n"
        
        message += "🗓️ IV gün -\n"
        message += "1-ci saat - Ümumi ekologiya ( laboratoriya ) - otaq ➡️ 1311\n"
        message += "2-ci saat - Ümumi ekologiya ( mühazirə ) - otaq ➡️ 1008\n"
        message += "3-cü saat - Azərbaycan tarixi ( seminar ) - otaq ➡️ 1006\n\n"
        
        message += "🗓️ V gün -\n"
        message += "1-ci saat - Ekologiyada informasiya texnologiyalarının tətbiqi ( mühazirə ) - otaq ➡️ 1105\n"
        message += "2-ci saat - Xarici dildə akademik və işgüzar kommunikasiya - otaq ➡️ 1118\n"
        message += "3-cü saat - Azərbaycan dilində akademik və işgüzar kommunikasiya ( mühazirə ) - otaq ➡️ 1004"
        
        await update.message.reply_text(message, reply_markup=get_main_keyboard())

async def show_notifications(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show notifications menu"""
    user_id = update.effective_user.id
    status = "Aktiv🟢" if notification_status.get(user_id, False) else "Deaktiv🔴"
    
    message = "**Hörmətli istifadəçi, bu bölmədə sizə aşağıdakı məlumatlar təqdim olunacaq.⬇️**\n\n"
    message += "_🔸️ Elanlar və xəbərlər_\n"
    message += "_🔹️ Dərs və imtahan cədvəlləri_\n"
    message += "_🔸️ Seminar və konfrans proqramları_\n"
    message += "_🔹️ Akademik təqvimdə yeniliklər_\n\n"
    message += f"**🛜 Hazırkı status** - _{status}_"
    
    await update.message.reply_text(
        message,
        parse_mode='Markdown',
        reply_markup=get_notifications_keyboard()
    )

async def show_shift_selection(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show shift selection buttons"""
    keyboard = [
        [InlineKeyboardButton("🔹 I", callback_data="shift_I")],
        [InlineKeyboardButton("🔹 II", callback_data="shift_II")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        "Neçənci növbə olduğunuzu seçin. 🔔",
        reply_markup=reply_markup
    )

async def show_lesson_selection(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle shift selection and show lesson buttons"""
    query = update.callback_query
    await query.answer()
    
    shift = "I növbə" if query.data == "shift_I" else "II növbə"
    context.user_data['selected_shift'] = shift
    
    keyboard = [
        [InlineKeyboardButton("🔹 1-ci", callback_data="lesson_1")],
        [InlineKeyboardButton("🔹 2-ci", callback_data="lesson_2")],
        [InlineKeyboardButton("🔹 3-cü", callback_data="lesson_3")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        "Neçənci dərsdə olduğunuzu seçin. 🟢",
        reply_markup=reply_markup
    )

async def calculate_time_remaining(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Calculate and show time remaining for selected lesson"""
    query = update.callback_query
    await query.answer()
    
    shift = context.user_data.get('selected_shift', 'I növbə')
    lesson_data = query.data.split('_')[1]  # lesson_1 -> 1
    
    # Convert lesson number to proper format
    lesson_map = {"1": "1-ci", "2": "2-ci", "3": "3-cü"}
    lesson = lesson_map.get(lesson_data, "1-ci")
    
    # Get current time in Baku timezone
    now = datetime.now(BAKU_TZ)
    current_time = now.strftime("%H:%M")
    
    # Get lesson schedule
    schedule = CLASS_SCHEDULES[shift][lesson]
    start_time = schedule["start"]
    end_time = schedule["end"]
    
    # Convert time strings to datetime objects
    start_dt = datetime.strptime(start_time, "%H:%M").replace(
        year=now.year, month=now.month, day=now.day
    )
    start_dt = BAKU_TZ.localize(start_dt)
    
    end_dt = datetime.strptime(end_time, "%H:%M").replace(
        year=now.year, month=now.month, day=now.day
    )
    end_dt = BAKU_TZ.localize(end_dt)
    
    current_dt = now
    
    # Check if lesson has already ended
    if current_dt > end_dt:
        message = f"❌ Bu dərs artıq başa çatıb! {shift}, {lesson} dərs bitib."
    # Check if lesson hasn't started yet
    elif current_dt < start_dt:
        message = f"❌ {shift}, {lesson} dərs hələ başlamayıb! Real vaxtı yoxlayın."
    # Lesson is currently ongoing
    else:
        time_diff = end_dt - current_dt
        minutes_left = int(time_diff.total_seconds() // 60)
        
        if minutes_left <= 0:
            message = f"🔔 {shift}, {lesson} dərsin bitmə vaxtına 1 dəqiqədən az qalıb!"
        else:
            message = f"🔔 {shift}, {lesson} dərsin bitmə vaxtına {minutes_left} dəqiqə qalıb!"
    
    await query.edit_message_text(message)
    
    # Send main keyboard back after 3 seconds
    await asyncio.sleep(3)
    await update.effective_chat.send_message(
        "Ana menyuya qayıdırsınız...",
        reply_markup=get_main_keyboard()
    )

async def get_today_schedule(user_id: int = None) -> str:
    """Get today's schedule"""
    now = datetime.now(BAKU_TZ)
    weekday = now.strftime("%A")
    
    # Convert English day names to Azerbaijani
    day_map = {
        "Monday": "Bazar ertəsi",
        "Tuesday": "Çərşənbə axşamı", 
        "Wednesday": "Çərşənbə",
        "Thursday": "Cümə axşamı",
        "Friday": "Cümə",
        "Saturday": "Şənbə",
        "Sunday": "Bazar"
    }
    
    today_az = day_map.get(weekday, "Bazar ertəsi")
    schedule = WEEKLY_SCHEDULE.get(today_az, [])
    
    if not schedule:
        return f"📆 **{today_az}** - _Bu gün üçün dərs cədvəli təyin olunmamışdır._"
    
    message = f"📆 **{today_az}**\n\n"
    for lesson in schedule:
        message += f"{lesson}\n"
    
    return message

async def activate_notifications(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Activate notifications"""
    query = update.callback_query
    await query.answer()
    
    user_id = update.effective_user.id
    
    if notification_status.get(user_id, False):
        # Already active
        await query.edit_message_text(
            "Bildirişlər artıq aktiv olunub. Əlavə tədbirə ehtiyac yoxdur.⚠️"
        )
    else:
        notification_status[user_id] = True
        
        message = "**✅️ Bildirişlər uğurla aktivləşdirildi.**\n\n"
        message += "_📌 Beləliklə, siz akademik elanlar, imtahan cədvəlləri və digər yeniliklər barədə operativ məlumat alacaqsınız._"
        
        await query.edit_message_text(message, parse_mode='Markdown')
    
    # Return to main menu after 2 seconds
    await asyncio.sleep(2)
    await query.delete_message()

async def deactivate_notifications(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Deactivate notifications"""
    query = update.callback_query
    await query.answer()
    
    user_id = update.effective_user.id
    
    if not notification_status.get(user_id, False):
        # Already deactive
        await query.edit_message_text(
            "Bildirişlər artıq deaktiv olunub. Əlavə tədbirə ehtiyac yoxdur⚠️"
        )
    else:
        notification_status[user_id] = False
        
        message = "**🚫 Bildirişlər deaktiv edildi.**\n\n"
        message += "_📌 Artıq sizə akademik elanlar, imtahan cədvəlləri və digər yeniliklər barədə məlumat göndərilməyəcək._"
        
        await query.edit_message_text(message, parse_mode='Markdown')
    
    # Return to main menu after 2 seconds
    await asyncio.sleep(2)
    await query.delete_message()

async def show_today_schedule(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show today's schedule"""
    query = update.callback_query
    await query.answer()
    
    schedule_text = await get_today_schedule()
    await query.edit_message_text(schedule_text, parse_mode='Markdown')
    
    # Return to main menu after 2 seconds
    await asyncio.sleep(2)
    await query.delete_message()

async def send_daily_notifications(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send daily notifications at 06:00"""
    for user_id, is_active in notification_status.items():
        if is_active:
            try:
                username = "Hörmətli istifadəçi"  # Default username
                
                # Get user info if possible
                try:
                    user = await context.bot.get_chat(user_id)
                    if user.first_name:
                        username = f"@{user.username}" if user.username else user.first_name
                except:
                    pass
                
                schedule_text = await get_today_schedule(user_id)
                
                # Format the notification message
                message = f"**Salam, {username}, bu günə olan dərsləriniz aşağıdakılardır.⬇️🟢**\n\n"
                message += schedule_text
                
                await context.bot.send_message(
                    chat_id=user_id,
                    text=message,
                    parse_mode='Markdown'
                )
                
            except Exception as e:
                logger.error(f"Failed to send daily notification to user {user_id}: {e}")

async def start_ai_chat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Start AI chat session"""
    user_id = update.effective_user.id
    
    # Initialize conversation context
    if user_id not in conversation_contexts:
        conversation_contexts[user_id] = model.start_chat(history=[])
    
    context.user_data['ai_mode'] = True
    
    message = "*✅🤖 Süni intellekt dəstəyi aktivləşdirildi*\n"
    message += "_Zəhmət olmasa sualınızı dəqiq şəkildə qeyd edin. Cavablar yalnız məlumat xarakteri daşıyır.💬_\n\n"
    message += "_ℹ️ Qeyd - Sualınızın sonuna \"Araştır\" yazaraq internetdə real-zamanlı məlumat əldə edə bilərsiniz._"
    
    await update.message.reply_text(
        message,
        parse_mode='Markdown',
        reply_markup=get_ai_keyboard()
    )

async def handle_ai_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle AI conversation messages"""
    user_id = update.effective_user.id
    user_message = update.message.text
    
    # Check for research request
    should_search = user_message.lower().endswith('araştır')
    if should_search:
        await update.message.reply_text("🔍 İnternetdə axtarış edilir, zəhmət olmasa gözləyin...")
        # Remove "araştır" from the message for search
        search_query = user_message[:-7].strip()
    
    try:
        # Get or create conversation context
        if user_id not in conversation_contexts:
            conversation_contexts[user_id] = model.start_chat(history=[])
        
        chat = conversation_contexts[user_id]
        
        # Get current date and time for AI context
        current_time = datetime.now(BAKU_TZ)
        current_date = current_time.strftime("%Y-%m-%d %H:%M")
        
        # Prepare message for AI with current date context
        ai_prompt = f"Bugünkü tarix: {current_date} (Azərbaycan saatı). "
        
        if should_search:
            # Perform web search
            search_results = await search_web(search_query)
            ai_prompt += f"Web axtarış nəticələri '{search_query}' üçün: {search_results}. "
            ai_prompt += f"Bu məlumatları da nəzərə alaraq cavab ver: {search_query}"
        else:
            ai_prompt += user_message
        
        # Send message to AI
        response = await asyncio.to_thread(chat.send_message, ai_prompt)
        
        # Clean response text but keep some formatting
        clean_response = response.text
        # Don't remove all formatting, just problematic ones for Telegram
        clean_response = re.sub(r'```(.*?)```', r'\1', clean_response, flags=re.DOTALL)  # Remove code blocks
        clean_response = clean_response.replace('**', '*')  # Convert double asterisk to single for Telegram
        
        # Format and send response
        ai_message = f"🤖📌 {clean_response}\n\n"
        ai_message += "_💡 AI-ilə söhbəti sıfırlamaq və ya söhbəti sonlandırmaq üçün aşağıdakı əmrlərdən istifadə edin._"
        
        await update.message.reply_text(
            ai_message,
            parse_mode='Markdown',
            reply_markup=get_ai_keyboard()
        )
        
    except Exception as e:
        logger.error(f"AI error: {e}")
        await update.message.reply_text(
            "🤖 Xəta baş verdi. Zəhmət olmasa yenidən cəhd edin.",
            reply_markup=get_ai_keyboard()
        )

async def reset_conversation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Reset AI conversation"""
    user_id = update.effective_user.id
    
    # Reset conversation context
    conversation_contexts[user_id] = model.start_chat(history=[])
    
    await update.message.reply_text(
        "🔄 Söhbət sıfırlandı. Yeni sual verə bilərsiniz.",
        reply_markup=get_ai_keyboard()
    )

async def end_ai_session(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """End AI session"""
    user_id = update.effective_user.id
    
    # Clear conversation context
    if user_id in conversation_contexts:
        del conversation_contexts[user_id]
    
    context.user_data['ai_mode'] = False
    
    message = "*✅ Süni intellekt sessiyası uğurla sonlandırıldı.*\n"
    message += "_📌 Xidmətimizdən istifadə etdiyiniz üçün təşəkkür edirik._"
    
    await update.message.reply_text(
        message,
        parse_mode='Markdown',
        reply_markup=get_main_keyboard()
    )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle all text messages"""
    if not update.message:
        return
    
    message_text = update.message.text
    
    # Check if in AI mode
    if context.user_data.get('ai_mode', False):
        if message_text == 'Söhbəti sıfırla 🔄':
            await reset_conversation(update, context)
        elif message_text == 'Süni intellekt sessiyasını sonlandır 🛑':
            await end_ai_session(update, context)
        else:
            await handle_ai_message(update, context)
        return
    
    # Handle main menu buttons
    if message_text == 'Dərs cədvəli 📚':
        await show_schedule(update, context)
    elif message_text == 'Dərsin bitməsinə qalan vaxt ⏳':
        await show_shift_selection(update, context)
    elif message_text == 'Bildirişlər 📣':
        await show_notifications(update, context)
    elif message_text == 'Süni intellekt ( Aİ ) dəstəyi 🤖':
        await start_ai_chat(update, context)
    else:
        # Unknown command
        await update.message.reply_text(
            "❓ Bilinməyən əmr. Zəhmət olmasa, mövcud əmrlərdən birini seçin.",
            reply_markup=get_main_keyboard()
        )

async def handle_callback_query(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle callback queries"""
    query = update.callback_query
    
    if query.data.startswith("shift_"):
        await show_lesson_selection(update, context)
    elif query.data.startswith("lesson_"):
        await calculate_time_remaining(update, context)
    elif query.data == "activate_notifications":
        await activate_notifications(update, context)
    elif query.data == "deactivate_notifications":
        await deactivate_notifications(update, context)
    elif query.data == "today_schedule":
        await show_today_schedule(update, context)

def main() -> None:
    """Start the bot"""
    try:
        # Create the Application
        application = Application.builder().token(BOT_TOKEN).build()

        # Add command handlers
        application.add_handler(CommandHandler("start", start))
        application.add_handler(CommandHandler("faculty", faculty))
        application.add_handler(CommandHandler("entrance", entrance))
        application.add_handler(CommandHandler("campus_view", campus_view))
        application.add_handler(CommandHandler("location", location))
        
        # Add callback query handler
        application.add_handler(CallbackQueryHandler(handle_callback_query))
        
        # Add message handler
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

        # Set up daily notifications job (every day at 06:00 Baku time)
        job_queue = application.job_queue
        job_queue.run_daily(
            send_daily_notifications,
            time=datetime.strptime("06:00", "%H:%M").time(),
            days=(0, 1, 2, 3, 4, 5, 6)  # All days
        )

        # Start the bot
        print("🎓 Universitet bot başladı...")
        print("Bot hazır və komutları dinliyor!")
        application.run_polling(allowed_updates=Update.ALL_TYPES)
        
    except Exception as e:
        print(f"Bot başlatılamadı: {e}")
        print("Lütfen TELEGRAM_BOT_TOKEN ve GEMINI_API_KEY doğru ayarlandığından emin olun.")

if __name__ == '__main__':
    main()