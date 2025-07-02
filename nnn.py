import json
import os
import logging
from datetime import datetime, timedelta
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    InputMediaPhoto,
    InputMediaDocument,
    InputMediaVideo
)
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
    ConversationHandler,
)

# === CONFIGURATION ===
ADMIN_IDS = [7897840965, 5148030214]  # List of admin Telegram IDs
BOT_TOKEN = "7795375632:AAGG_nW0Wx1R_hg9G4RBH4czIV9x7z18Qfk"  # Replace with your bot token
DATA_FILE = "bot_data.json"
LOG_FILE = "bot.log"
PAYMENT_INFO = {
    "bank_account": "1000234567890",
    "bank_name": "Commercial Bank of Ethiopia",
    "tele_birr": "251912345678",
    "instructions": "Pay to any of the above accounts and upload receipt"
}
SUPPORT_USERNAME = "@admin_username"  # Replace with actual support username

# === STATES ===
(
    NAME, PHONE, GRADE, RECEIPT, 
    ADD_RESOURCE_ACCESS, ADD_RESOURCE_GRADE, ADD_RESOURCE_SUBJECT, 
    ADD_RESOURCE_CATEGORY, ADD_RESOURCE_UNIT, ADD_RESOURCE_FILE,
    MANAGE_SUBSCRIBERS, DELETE_SUBSCRIBER, EDIT_SUBSCRIBER,
    BAN_DURATION, UNBAN_USER, SEND_MESSAGE, RESOURCE_MANAGEMENT, FEEDBACK_REVIEW, SELECT_GRADE
) = range(19)

# === LOGGING ===
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# === STORAGE ===
class DataStore:
    def __init__(self, file_path=DATA_FILE):
        self.file_path = file_path
        self.data = self.load_data()
        self.backup_data()

    def backup_data(self):
        try:
            backup_file = f"{self.file_path}.bak"
            with open(backup_file, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=4, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Error creating backup: {e}")

    def load_data(self):
        default_data = {
            "users": {},
            "banned_users": {},
            "resources": {"premium": {}, "free": {}},
            "feedback": {},
            "resource_metadata": {},
            "admins": ADMIN_IDS
        }
        
        try:
            if os.path.exists(self.file_path):
                with open(self.file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for key in default_data:
                        if key not in data:
                            data[key] = default_data[key]
                    data["admins"] = list(set(data["admins"] + ADMIN_IDS))
                    return data
            return default_data
        except Exception as e:
            logger.error(f"Error loading data: {e}")
            return default_data

    def save_data(self):
        try:
            with open(self.file_path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=4, ensure_ascii=False)
            self.backup_data()
            return True
        except Exception as e:
            logger.error(f"Error saving data: {e}")
            return False

    def add_user(self, user_id, user_data):
        self.data["users"][str(user_id)] = user_data
        return self.save_data()

    def update_user(self, user_id, updates):
        if str(user_id) in self.data["users"]:
            self.data["users"][str(user_id)].update(updates)
            return self.save_data()
        return False

    def delete_user(self, user_id):
        if str(user_id) in self.data["users"]:
            del self.data["users"][str(user_id)]
            return self.save_data()
        return False

    def get_user(self, user_id):
        return self.data["users"].get(str(user_id), {})

    def ban_user(self, user_id, duration=None):
        if duration:
            ban_until = datetime.now() + timedelta(days=duration)
            self.data["banned_users"][str(user_id)] = ban_until.isoformat()
        else:
            self.data["banned_users"][str(user_id)] = "permanent"
        return self.save_data()

    def unban_user(self, user_id):
        if str(user_id) in self.data["banned_users"]:
            del self.data["banned_users"][str(user_id)]
            return self.save_data()
        return False

    def is_banned(self, user_id):
        ban_info = self.data["banned_users"].get(str(user_id))
        if not ban_info:
            return False
        if ban_info == "permanent":
            return True
        try:
            return datetime.fromisoformat(ban_info) > datetime.now()
        except ValueError:
            return False

    def add_resource(self, access_type, grade, subject, category, unit, file_data):
        try:
            if grade not in self.data["resources"][access_type]:
                self.data["resources"][access_type][grade] = {}
            if subject not in self.data["resources"][access_type][grade]:
                self.data["resources"][access_type][grade][subject] = {}
            if category not in self.data["resources"][access_type][grade][subject]:
                self.data["resources"][access_type][grade][subject][category] = {}

            if category == "Books":
                self.data["resources"][access_type][grade][subject][category] = file_data["file_id"]
            else:
                if unit not in self.data["resources"][access_type][grade][subject][category]:
                    self.data["resources"][access_type][grade][subject][category][unit] = file_data["file_id"]

            resource_id = f"{grade}_{subject}_{category}_{unit}" if unit else f"{grade}_{subject}_{category}"
            self.data["resource_metadata"][resource_id] = {
                "access_type": access_type,
                "grade": grade,
                "subject": subject,
                "category": category,
                "unit": unit,
                "file_type": file_data["file_type"],
                "added_date": datetime.now().isoformat(),
                "added_by": "admin"
            }
            
            return self.save_data()
        except Exception as e:
            logger.error(f"Error adding resource: {e}")
            return False

    def get_resource(self, access_type, grade, subject, category, unit=None):
        try:
            if unit:
                return self.data["resources"][access_type][grade][subject][category].get(unit)
            return self.data["resources"][access_type][grade][subject].get(category)
        except KeyError:
            return None

    def add_feedback(self, resource_id, user_id, rating, comment):
        if resource_id not in self.data["feedback"]:
            self.data["feedback"][resource_id] = []
        self.data["feedback"][resource_id].append({
            "user_id": user_id,
            "rating": rating,
            "comment": comment,
            "date": datetime.now().isoformat()
        })
        return self.save_data()

    def get_feedback(self, resource_id):
        return self.data["feedback"].get(resource_id, [])

    def search_resources(self, keyword, access_type=None):
        results = []
        keyword = keyword.lower()
        
        resources_to_search = {}
        if access_type:
            resources_to_search[access_type] = self.data["resources"][access_type]
        else:
            resources_to_search = self.data["resources"]

        for access, grades in resources_to_search.items():
            for grade, subjects in grades.items():
                for subject, categories in subjects.items():
                    for category, units in categories.items():
                        if category == "Books":
                            if (keyword in subject.lower() or 
                                keyword in category.lower() or 
                                keyword in grade.lower()):
                                results.append({
                                    "access": access,
                                    "grade": grade,
                                    "subject": subject,
                                    "category": category,
                                    "unit": None,
                                    "file_id": units
                                })
                        else:
                            for unit, file_id in units.items():
                                if (keyword in subject.lower() or 
                                    keyword in category.lower() or 
                                    keyword in grade.lower() or 
                                    keyword in unit.lower()):
                                    results.append({
                                        "access": access,
                                        "grade": grade,
                                        "subject": subject,
                                        "category": category,
                                        "unit": unit,
                                        "file_id": file_id
                                    })
        return results

    def is_admin(self, user_id):
        return user_id in self.data["admins"]

    def get_banned_users(self):
        return self.data["banned_users"]

# Initialize storage
data_store = DataStore()

# === PRICING ===
PRICING = {
    "9": {"price": 200, "duration": 365, "description": "Single Grade (9)"},
    "10": {"price": 200, "duration": 365, "description": "Single Grade (10)"},
    "11": {"price": 200, "duration": 365, "description": "Single Grade (11)"},
    "12": {"price": 200, "duration": 365, "description": "Single Grade (12)"},
    "9&10": {"price": 300, "duration": 365, "description": "Grade Pair (9 & 10)"},
    "11&12": {"price": 300, "duration": 365, "description": "Grade Pair (11 & 12)"},
    "ALL": {"price": 500, "duration": 365, "description": "All Grades (9-12)"},
}

# === SUBJECTS ===
SUBJECTS = [
    "Physics", "Chemistry", "Math", "Biology", "English",
    "Civic", "History", "Geography", "Psychology", "Logic", "ICT",
]

# === CATEGORIES ===
CATEGORIES = [
    "Videos", "Books", "Sheets", "Past Exams", "Short Videos", "Tutorials"
]

# === ALLOWED CATEGORIES FOR FREE USERS ===
FREE_CATEGORIES = ["Videos", "Books", "Sheets"]

# === UTILITY FUNCTIONS ===
def create_inline_keyboard(items, callback_prefix, columns=3, back_button=True, cancel_button=False):
    keyboard = []
    for i in range(0, len(items), columns):
        row = [InlineKeyboardButton(item, callback_data=f"{callback_prefix}_{item}") 
              for item in items[i:i+columns]]
        keyboard.append(row)
    
    buttons = []
    if back_button:
        buttons.append(InlineKeyboardButton("🔙 Back", callback_data=f"{callback_prefix}_back"))
    if cancel_button:
        buttons.append(InlineKeyboardButton("❌ Cancel", callback_data=f"{callback_prefix}_cancel"))
    
    if buttons:
        keyboard.append(buttons)
    
    return InlineKeyboardMarkup(keyboard)

def create_main_keyboard(user_id):
    user = data_store.get_user(user_id)
    is_premium = bool(user.get("grade"))
    is_admin = data_store.is_admin(user_id)
    
    buttons = []
    
    if is_admin:
        buttons.append(["👑 Admin Dashboard"])
    
    if is_premium:
        buttons.append(["📝 Premium Resources", "🎁 Free Resources"])
    else:
        buttons.append(["📝 Register for Premium", "🎁 Free Resources"])
    
    buttons.append(["🔍 Search Resources", "ℹ️ Help Guide"])
    
    if is_premium:
        buttons.append(["📊 My Dashboard", "💬 Contact Support"])
    else:
        buttons.append(["💬 Contact Support"])
    
    return ReplyKeyboardMarkup(buttons, resize_keyboard=True)

async def send_resource(update, resource_data, context):
    try:
        file_id = resource_data["file_id"]
        caption = (
            f"📚 *Resource Details*\n\n"
            f"📊 *Grade*: {resource_data['grade']}\n"
            f"📖 *Subject*: {resource_data['subject']}\n"
            f"📂 *Category*: {resource_data['category']}\n"
            f"🔢 *Unit*: {resource_data['unit'] if resource_data['unit'] else 'N/A'}\n"
            f"🔒 *Access*: {resource_data['access'].capitalize()}"
        )
        
        if resource_data["category"] == "Videos":
            await context.bot.send_video(
                chat_id=Update.effective_chat.id,
                video=file_id,
                caption=caption,
                parse_mode="Markdown"
            )
        elif resource_data["category"] in ["Short Videos", "Tutorials"]:
            await context.bot.send_video(
                chat_id=update.effective_chat.id,
                video=file_id,
                caption=caption,
                parse_mode="Markdown"
            )
        elif resource_data["category"] in ["Sheets", "Past Exams"]:
            await context.bot.send_document(
                chat_id=update.effective_chat.id,
                document=file_id,
                caption=caption,
                parse_mode="Markdown"
            )
        elif resource_data["category"] == "Books":
            await context.bot.send_document(
                chat_id=update.effective_chat.id,
                document=file_id,
                caption=caption,
                parse_mode="Markdown"
            )
        return True
    except Exception as e:
        logger.error(f"Error sending resource: {e}")
        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text="❌ Failed to send the resource. Please try again later."
        )
        return False

# === COMMAND HANDLERS ===
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if data_store.is_banned(user_id):
        await update.message.reply_text(
            "🚫 You are currently banned from using this bot. "
            "Contact support if you believe this is an error."
        )
        return

    user = data_store.get_user(user_id)
    status = "🌟 Premium Member" if user.get("grade") else "🆓 Free User"
    expiry = user.get("expiry", "Not subscribed")
    
    welcome_msg = (
        "🎓 *Welcome to the Educational Resource Bot* 🎓\n\n"
        "Access high-quality educational materials for grades 9-12.\n\n"
        f"👤 *Your Status*: {status}\n"
        f"📅 *Subscription Expiry*: {expiry}\n\n"
        "Use the menu below to navigate:"
    )
    
    try:
        await update.message.reply_text(
            welcome_msg,
            reply_markup=create_main_keyboard(user_id),
            parse_mode="Markdown"
        )
        
        if user.get("grade"):
            await send_dashboard(update, context, user_id)
    except Exception as e:
        logger.error(f"Error in start command: {e}")
        await update.message.reply_text(
            "❌ An error occurred. Please try again later.",
            reply_markup=create_main_keyboard(user_id)
        )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        user_id = update.effective_user.id

        help_text = (
            "📘 <b>Educational Bot Help Guide</b>\n\n"
            "✨ <b>Main Features</b>:\n"
            "• <b>Premium Access</b>: Unlock all resources\n"
            "• <b>Free Resources</b>: Access Videos, Books, and Sheets\n"
            "• <b>Search</b>: Find resources by keyword\n"
            "• <b>Q&A</b>: Ask subject-related questions\n\n"
            "📝 <b>How to Register</b>:\n"
            "1. Click 'Register for Premium'\n"
            "2. Complete the registration form\n"
            "3. Submit payment receipt\n"
            "4. Wait for admin approval (usually within 24 hours)\n\n"
            "💵 <b>Payment Methods</b>:\n"
            f"• Bank Transfer: <b>{PAYMENT_INFO['bank_name']}</b> - {PAYMENT_INFO['bank_account']}\n"
            f"• TeleBirr: <b>{PAYMENT_INFO['tele_birr']}</b>\n\n"
            f"📞 <b>Support</b>: <a href='https://t.me/{SUPPORT_USERNAME.replace('@', '')}'>{SUPPORT_USERNAME}</a>"
        )

        await update.message.reply_text(
            help_text,
            parse_mode="HTML",
            disable_web_page_preview=True,
            reply_markup=create_main_keyboard(user_id)
        )

    except Exception as e:
        logger.error(f"Error in help command: {e}")
        await update.message.reply_text(
            "❌ An error occurred while displaying help.",
            reply_markup=create_main_keyboard(user_id)
        )

# === REGISTRATION FLOW ===
async def register(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        user_id = update.effective_user.id
        if data_store.is_banned(user_id):
            await update.message.reply_text("🚫 You are banned from using this bot.")
            return ConversationHandler.END
        
        user = data_store.get_user(user_id)
        if user.get("grade"):
            await update.message.reply_text(
                "✅ You're already a premium member!\n\n"
                f"Your subscription expires on: {user.get('expiry', 'N/A')}"
            )
            await send_dashboard(update, context, user_id)
            return ConversationHandler.END
        
        await update.message.reply_text(
            "📝 *Premium Registration*\n\n"
            "Please provide your full name as it appears on your ID:",
            parse_mode="Markdown"
        )
        return NAME
    except Exception as e:
        logger.error(f"Error in register: {e}")
        await update.message.reply_text(
            "❌ An error occurred. Please try again later.",
            reply_markup=create_main_keyboard(update.effective_user.id)
        )
        return ConversationHandler.END

async def get_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        context.user_data["registration"] = {"name": update.message.text}
        await update.message.reply_text(
            "📱 Please enter your phone number (format: +251XXXXXXXXX or 09XXXXXXXX):"
        )
        return PHONE
    except Exception as e:
        logger.error(f"Error in get_name: {e}")
        await update.message.reply_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(update.effective_user.id)
        )
        return ConversationHandler.END

async def get_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        phone = update.message.text
        if not (phone.startswith("+251") or phone.startswith("09")) or len(phone) not in [10, 13]:
            await update.message.reply_text(
                "❌ Invalid phone format. Please use +251XXXXXXXXX or 09XXXXXXXX format."
            )
            return PHONE
        
        context.user_data["registration"]["phone"] = phone
        
        price_list = "\n".join(
            [f"• {details['description']}: {details['price']} birr" 
             for grade, details in PRICING.items()]
        )
        await update.message.reply_text(
            f"📊 *Available Packages*\n\n{price_list}\n\n"
            "Select your desired package:",
            parse_mode="Markdown",
            reply_markup=create_inline_keyboard(list(PRICING.keys()), "grade", columns=2)
        )
        return GRADE
    except Exception as e:
        logger.error(f"Error in get_phone: {e}")
        await update.message.reply_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(update.effective_user.id)
        )
        return ConversationHandler.END

async def get_grade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        
        grade = query.data.split("_")[1]
        context.user_data["registration"]["grade"] = grade
        context.user_data["registration"]["price"] = PRICING[grade]["price"]
        
        payment_instructions = (
            f"💵 *Payment Instructions*\n\n"
            f"Amount to pay: {PRICING[grade]['price']} birr\n\n"
            f"Payment Methods:\n"
            f"1. Bank Transfer:\n"
            f"   Bank: {PAYMENT_INFO['bank_name']}\n"
            f"   Account: {PAYMENT_INFO['bank_account']}\n\n"
            f"2. TeleBirr: {PAYMENT_INFO['tele_birr']}\n\n"
            "After payment, please upload a clear photo of your receipt."
        )
        
        await query.edit_message_text(
            payment_instructions,
            parse_mode="Markdown"
        )
        return RECEIPT
    except Exception as e:
        logger.error(f"Error in get_grade: {e}")
        await update.message.reply_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(update.effective_user.id)
        )
        return ConversationHandler.END

async def get_receipt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        user_id = update.effective_user.id
        if not update.message.photo:
            await update.message.reply_text("❌ Please send a clear photo of your payment receipt.")
            return RECEIPT
        
        photo = update.message.photo[-1].file_id
        registration_data = context.user_data["registration"]
        
        duration = PRICING[registration_data["grade"]]["duration"]
        expiry_date = (datetime.now() + timedelta(days=duration)).strftime("%Y-%m-%d")
        
        user_data = {
            "name": registration_data["name"],
            "phone": registration_data["phone"],
            "grade": registration_data["grade"],
            "price": registration_data["price"],
            "expiry": expiry_date,
            "join_date": datetime.now().isoformat(),
            "receipt": photo
        }
        
        context.user_data["temp_user"] = user_data
        
        caption = (
            f"📌 *New Registration Request*\n\n"
            f"👤 *Name*: {user_data['name']}\n"
            f"📱 *Phone*: {user_data['phone']}\n"
            f"📊 *Grade*: {user_data['grade']}\n"
            f"💵 *Amount*: {user_data['price']} birr\n"
            f"📅 *Expiry*: {expiry_date}\n"
            f"🆔 *User ID*: `{user_id}`"
        )
        
        keyboard = [
            [
                InlineKeyboardButton("✅ Approve", callback_data=f"approve_{user_id}"),
                InlineKeyboardButton("❌ Reject", callback_data=f"reject_{user_id}"),
            ],
            [
                InlineKeyboardButton("💬 Chat", callback_data=f"chat_{user_id}"),
                InlineKeyboardButton("🚫 Ban", callback_data=f"ban_{user_id}"),
            ]
        ]
        
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_photo(
                    chat_id=admin_id,
                    photo=photo,
                    caption=caption,
                    parse_mode="Markdown",
                    reply_markup=InlineKeyboardMarkup(keyboard)
                )
            except Exception as e:
                logger.error(f"Error sending registration to admin {admin_id}: {e}")
        
        await update.message.reply_text(
            "✅ Your registration has been submitted for review.\n\n"
            "You'll receive a notification once it's processed (usually within 24 hours).\n\n"
            "Thank you for your patience!"
        )
    except Exception as e:
        logger.error(f"Error in get_receipt: {e}")
        await update.message.reply_text(
            "❌ An error occurred while submitting your registration. "
            "Please try again or contact support."
        )
    
    return ConversationHandler.END

async def cancel_registration(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop("registration", None)
    await update.message.reply_text(
        "❌ Registration canceled.",
        reply_markup=create_main_keyboard(update.effective_user.id)
    )
    return ConversationHandler.END

# === DASHBOARD SYSTEM ===
async def send_dashboard(update, context, user_id=None):
    try:
        if not user_id:
            user_id = update.effective_user.id
        
        user = data_store.get_user(user_id)
        is_premium = bool(user.get("grade"))
        
        if not is_premium:
            keyboard = [
                [
                    InlineKeyboardButton("📺 Videos", callback_data="category_Videos"),
                    InlineKeyboardButton("📚 Books", callback_data="category_Books"),
                ],
                [
                    InlineKeyboardButton("📖 Sheets", callback_data="category_Sheets"),
                    InlineKeyboardButton("🔍 Search", callback_data="category_Search"),
                ],
                [
                    InlineKeyboardButton("❓ Ask Question", callback_data="category_Ask"),
                ]
            ]
            
            await context.bot.send_message(
                chat_id=user_id,
                text=(
                    "🔓 *Free Access Dashboard*\n\n"
                    "You have access to Videos, Books, and Sheets.\n"
                    "Upgrade to premium for full access to all resources!"
                ),
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
            return
        
        grade = user["grade"]
        status = "🌟 Premium Member"
        expiry = user.get("expiry", "N/A")
        
        keyboard = [
            [
                InlineKeyboardButton("📺 Videos", callback_data="category_Videos"),
                InlineKeyboardButton("📚 Books", callback_data="category_Books"),
            ],
            [
                InlineKeyboardButton("📖 Sheets", callback_data="category_Sheets"),
                InlineKeyboardButton("🧪 Past Exams", callback_data="category_Past Exams"),
            ],
            [
                InlineKeyboardButton("🎥 Short Videos", callback_data="category_Short Videos"),
                InlineKeyboardButton("📡 Tutorials", callback_data="category_Tutorials"),
            ],
            [
                InlineKeyboardButton("❓ Ask Question", callback_data="category_Ask"),
                InlineKeyboardButton("🔍 Search", callback_data="category_Search"),
            ],
            [
                InlineKeyboardButton("📊 My Stats", callback_data="my_stats"),
            ]
        ]
        
        await context.bot.send_message(
            chat_id=user_id,
            text=(
                f"📊 *Premium Dashboard - Grade {grade}*\n\n"
                f"🔹 *Status*: {status}\n"
                f"🔹 *Expiry Date*: {expiry}\n\n"
                "Select a resource category:"
            ),
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    except Exception as e:
        logger.error(f"Error in send_dashboard: {e}")
        await context.bot.send_message(
            chat_id=user_id,
            text="❌ An error occurred while loading your dashboard. Please try again.",
            reply_markup=create_main_keyboard(user_id)
        )

async def my_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        user_id = query.from_user.id
        user = data_store.get_user(user_id)
        
        viewed_count = len(user.get("viewed_resources", []))
        feedback_count = sum(
            1 for feedbacks in data_store.data["feedback"].values() 
            for feedback in feedbacks 
            if feedback["user_id"] == user_id
        )
        
        stats_text = (
            f"📊 *Your Statistics*\n\n"
            f"👤 *Name*: {user.get('name', 'N/A')}\n"
            f"📱 *Phone*: {user.get('phone', 'N/A')}\n"
            f"📊 *Grade*: {user.get('grade', 'N/A')}\n"
            f"📅 *Join Date*: {user.get('join_date', 'N/A')}\n"
            f"📅 *Expiry Date*: {user.get('expiry', 'N/A')}\n\n"
            f"📚 *Resources Viewed*: {viewed_count}\n"
            f"⭐ *Feedback Given*: {feedback_count}\n\n"
            "Keep learning and exploring more resources!"
        )
        
        await query.edit_message_text(
            stats_text,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Back to Dashboard", callback_data="back_to_dashboard")]
            ])
        )
    except Exception as e:
        logger.error(f"Error in my_stats: {e}")
        await query.edit_message_text(
            "❌ An error occurred while loading your statistics. Please try again.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Back to Dashboard", callback_data="back_to_dashboard")]
            ])
        )

async def back_to_dashboard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        await send_dashboard(update, context, query.from_user.id)
    except Exception as e:
        logger.error(f"Error in back_to_dashboard: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(query.from_user.id)
        )

# === RESOURCE NAVIGATION ===
async def select_grade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        user_id = update.effective_user.id
        user = data_store.get_user(user_id)
        
        if user.get("grade") and "&" not in user["grade"] and user["grade"] != "ALL":
            context.user_data["selected_grade"] = user["grade"]
            await category_handler(update, context)
            return
        
        if user.get("grade") == "ALL":
            grades = ["9", "10", "11", "12"]
        elif user.get("grade") == "9&10":
            grades = ["9", "10"]
        elif user.get("grade") == "11&12":
            grades = ["11", "12"]
        else:
            grades = ["9", "10", "11", "12"]
        
        keyboard = create_inline_keyboard(grades, "select_grade", columns=2)
        
        if update.callback_query:
            query = update.callback_query
            await query.answer()
            await query.edit_message_text(
                "📊 *Select Grade*\n\nChoose the grade you want to access resources for:",
                parse_mode="Markdown",
                reply_markup=keyboard
            )
        else:
            await update.message.reply_text(
                "📊 *Select Grade*\n\nChoose the grade you want to access resources for:",
                parse_mode="Markdown",
                reply_markup=keyboard
            )
        
        return SELECT_GRADE
    except Exception as e:
        logger.error(f"Error in select_grade: {e}")
        await update.message.reply_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(update.effective_user.id)
        )
        return ConversationHandler.END

async def grade_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        
        grade = query.data.split("_")[2]
        context.user_data["selected_grade"] = grade
        
        await category_handler(update, context)
    except Exception as e:
        logger.error(f"Error in grade_selected: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(query.from_user.id)
        )

async def category_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        user_id = query.from_user.id
        category = query.data.split("_")[1]
        
        if data_store.is_banned(user_id):
            await query.edit_message_text("🚫 You are banned from using this bot.")
            return
        
        user = data_store.get_user(user_id)
        
        if category not in FREE_CATEGORIES and not user.get("grade"):
            await query.edit_message_text(
                "🔒 *Premium Feature*\n\n"
                "This category is only available for premium members. "
                "Register to unlock all resources.",
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Back to Dashboard", callback_data="back_to_dashboard")]
                ])
            )
            return
        
        if category == "Ask":
            await query.edit_message_text(
                "✍️ *Ask a Question*\n\n"
                "Please type your subject-related question below:",
                parse_mode="Markdown"
            )
            context.user_data["awaiting_question"] = True
            return
        
        if category == "Search":
            await query.edit_message_text(
                "🔍 *Search Resources*\n\n"
                "Enter keywords to search for resources (e.g., 'Physics Unit 3'):",
                parse_mode="Markdown"
            )
            context.user_data["awaiting_search"] = True
            return
        
        context.user_data["current_category"] = category
        keyboard = create_inline_keyboard(SUBJECTS, f"subject_{category}")
        
        await query.edit_message_text(
            f"📚 *Select Subject for {category}*:",
            reply_markup=keyboard,
            parse_mode="Markdown"
        )
    except Exception as e:
        logger.error(f"Error in category_handler: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Back to Dashboard", callback_data="back_to_dashboard")]
            ])
        )

async def subject_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        data = query.data.split("_")

        if data[1] == "back":
            await send_dashboard(update, context, query.from_user.id)
            return

        category = data[1]
        subject = data[2]

        context.user_data["current_subject"] = subject

        if category == "Books":
            user_id = query.from_user.id
            user = data_store.get_user(user_id)
            access = "premium" if user.get("grade") else "free"
            grade = context.user_data.get("selected_grade", user.get("grade", "9"))

            file_id = data_store.get_resource(access, grade, subject, "Books")
            if not file_id:
                await query.edit_message_text(
                    f"📭 No books available for {subject} yet.",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("🔙 Back", callback_data=f"subject_{category}_back")]
                    ])
                )
                return

            resource_data = {
                "access": access,
                "grade": grade,
                "subject": subject,
                "category": "Books",
                "unit": None,
                "file_id": file_id
            }

            if await send_resource(update, resource_data, context):
                if "viewed_resources" not in data_store.data["users"][str(user_id)]:
                    data_store.data["users"][str(user_id)]["viewed_resources"] = []

                data_store.data["users"][str(user_id)]["viewed_resources"].append(
                    f"{grade}_{subject}_Books"
                )
                data_store.save_data()

                keyboard = [
                    [InlineKeyboardButton("⭐ Rate This Book", callback_data=f"rate_{grade}_{subject}_Books")],
                    [InlineKeyboardButton("🔙 Back", callback_data=f"subject_{category}_back")]
                ]
                await context.bot.send_message(
                    chat_id=user_id,
                    text="How would you rate this resource?",
                    reply_markup=InlineKeyboardMarkup(keyboard)
                )
            else:
                await query.edit_message_text(
                    "❌ Failed to send the resource. Please try again later.",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("🔙 Back", callback_data=f"subject_{category}_back")]
                    ])
                )
            return

        units = [str(i) for i in range(1, 14)]
        keyboard = create_inline_keyboard(units, f"unit_{category}_{subject}")

        await query.edit_message_text(
            f"📂 *{subject} {category}*\n🔢 Select unit (1-13):",
            reply_markup=keyboard,
            parse_mode="Markdown"
        )

    except Exception as e:
        logger.error(f"Error in subject_handler: {e}")
        try:
            await query.edit_message_text(
                "❌ An error occurred. Please try again.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Back", callback_data=f"subject_{category}_back")]
                ])
            )
        except Exception as err:
            logger.error(f"Failed to send error message: {err}")

async def unit_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        data = query.data.split("_")
        
        if data[1] == "back":
            category = data[2]
            keyboard = create_inline_keyboard(SUBJECTS, f"subject_{category}")
            await query.edit_message_text(
                f"📚 *Select Subject for {category}*:",
                reply_markup=keyboard,
                parse_mode="Markdown"
            )
            return
        
        category = data[1]
        subject = data[2]
        unit = data[3]
        
        user_id = query.from_user.id
        user = data_store.get_user(user_id)
        access = "premium" if user.get("grade") else "free"
        grade = context.user_data.get("selected_grade", user.get("grade", "9"))
        
        file_id = data_store.get_resource(access, grade, subject, category, unit)
        if not file_id:
            await query.edit_message_text(
                f"📭 No resources available for {subject} {category} Unit {unit} yet.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Back", callback_data=f"unit_{category}_{subject}_back")]
                ])
            )
            return
        
        resource_data = {
            "access": access,
            "grade": grade,
            "subject": subject,
            "category": category,
            "unit": unit,
            "file_id": file_id
        }
        
        if await send_resource(update, resource_data, context):
            if "viewed_resources" not in data_store.data["users"][str(user_id)]:
                data_store.data["users"][str(user_id)]["viewed_resources"] = []
            data_store.data["users"][str(user_id)]["viewed_resources"].append(
                f"{grade}_{subject}_{category}_{unit}"
            )
            data_store.save_data()
            
            keyboard = [
                [InlineKeyboardButton("⭐ Rate This Resource", callback_data=f"rate_{grade}_{subject}_{category}_{unit}")],
                [InlineKeyboardButton("🔙 Back", callback_data=f"unit_{category}_{subject}_back")]
            ]
            await context.bot.send_message(
                chat_id=user_id,
                text="How would you rate this resource?",
                reply_markup=InlineKeyboardMarkup(keyboard))
        else:
            await query.edit_message_text(
                "❌ Failed to send the resource. Please try again later.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Back", callback_data=f"unit_{category}_{subject}_back")]
                ])
            )
    except Exception as e:
        logger.error(f"Error in unit_handler: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Back", callback_data=f"unit_{category}_{subject}_back")]
            ])
        )

# === FEEDBACK SYSTEM ===
async def rate_resource(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        data = query.data.split("_")
        
        resource_id = "_".join(data[1:])
        context.user_data["rating_resource"] = resource_id
        
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton(str(i), callback_data=f"rating_{i}") for i in range(1, 6)],
            [InlineKeyboardButton("🔙 Cancel", callback_data="rating_cancel")]
        ])
        
        await query.edit_message_text(
            "⭐ *Rate This Resource*\n\n"
            "Please select a rating from 1 (poor) to 5 (excellent):",
            reply_markup=keyboard,
            parse_mode="Markdown"
        )
    except Exception as e:
        logger.error(f"Error in rate_resource: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(query.from_user.id)
        )

async def process_rating(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        
        if query.data == "rating_cancel":
            await query.edit_message_text("❌ Rating canceled.")
            return
        
        rating = int(query.data.split("_")[1])
        resource_id = context.user_data["rating_resource"]
        context.user_data["current_rating"] = rating
        
        await query.edit_message_text(
            "📝 *Feedback*\n\n"
            "Please provide additional comments about this resource (or type 'skip' to skip):",
            parse_mode="Markdown"
        )
        context.user_data["awaiting_feedback"] = True
    except Exception as e:
        logger.error(f"Error in process_rating: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(query.from_user.id)
        )

async def save_feedback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        user_id = update.effective_user.id
        feedback_text = update.message.text if update.message.text.lower() != "skip" else ""
        rating = context.user_data["current_rating"]
        resource_id = context.user_data["rating_resource"]
        
        data_store.add_feedback(resource_id, user_id, rating, feedback_text)
        
        await update.message.reply_text(
            "✅ Thank you for your feedback! It helps us improve our resources.",
            reply_markup=create_main_keyboard(user_id)
        )
        
        context.user_data.pop("rating_resource", None)
        context.user_data.pop("current_rating", None)
        context.user_data.pop("awaiting_feedback", None)
    except Exception as e:
        logger.error(f"Error in save_feedback: {e}")
        await update.message.reply_text(
            "❌ An error occurred while saving your feedback. Please try again.",
            reply_markup=create_main_keyboard(user_id)
        )

# === SEARCH FUNCTIONALITY ===
async def search_resources(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        user_id = update.effective_user.id
        keyword = update.message.text.lower()
        
        user = data_store.get_user(user_id)
        access_type = "premium" if user.get("grade") else "free"
        
        results = data_store.search_resources(keyword, access_type)
        if not user.get("grade"):
            results = [r for r in results if r["category"] in FREE_CATEGORIES]
        
        if not results:
            await update.message.reply_text(
                "🔍 No resources found matching your search.",
                reply_markup=create_main_keyboard(user_id)
            )
            return
        
        results = results[:10]
        
        keyboard = []
        for result in results:
            btn_text = (
                f"{result['subject']} {result['category']} "
                f"{'Unit ' + result['unit'] if result['unit'] else ''}"
            )
            callback_data = (
                f"view_{result['grade']}_{result['subject']}_"
                f"{result['category']}_{result['unit'] if result['unit'] else 'None'}"
            )
            keyboard.append([InlineKeyboardButton(btn_text, callback_data=callback_data)])
        
        keyboard.append([InlineKeyboardButton("🔙 Back", callback_data="search_back")])
        
        await update.message.reply_text(
            f"🔍 Found {len(results)} resources matching '{keyword}':",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    except Exception as e:
        logger.error(f"Error in search_resources: {e}")
        await update.message.reply_text(
            "❌ An error occurred during search. Please try again.",
            reply_markup=create_main_keyboard(user_id)
        )

async def view_searched_resource(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        
        if query.data == "search_back":
            await query.edit_message_text(
                "🔍 Enter new search keywords:",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Back to Dashboard", callback_data="back_to_dashboard")]
                ])
            )
            return
        
        data = query.data.split("_")
        grade, subject, category = data[1], data[2], data[3]
        unit = data[4] if data[4] != "None" else None
        
        user_id = query.from_user.id
        user = data_store.get_user(user_id)
        access = "premium" if user.get("grade") else "free"
        
        if not user.get("grade") and category not in FREE_CATEGORIES:
            await query.edit_message_text(
                "🔒 *Premium Feature*\n\n"
                "This category is only available for premium members. "
                "Register to unlock all resources.",
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Back to Search", callback_data="search_back")]
                ])
            )
            return
        
        file_id = data_store.get_resource(access, grade, subject, category, unit)
        if not file_id:
            await query.edit_message_text(
                "❌ Resource no longer available.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Back to Search", callback_data="search_back")]
                ])
            )
            return
        
        resource_data = {
            "access": access,
            "grade": grade,
            "subject": subject,
            "category": category,
            "unit": unit,
            "file_id": file_id
        }
        
        if await send_resource(update, resource_data, context):
            if "viewed_resources" not in data_store.data["users"][str(user_id)]:
                data_store.data["users"][str(user_id)]["viewed_resources"] = []
            
            resource_id = f"{grade}_{subject}_{category}_{unit}" if unit else f"{grade}_{subject}_{category}"
            data_store.data["users"][str(user_id)]["viewed_resources"].append(resource_id)
            data_store.save_data()
            
            keyboard = [
                [InlineKeyboardButton("⭐ Rate This Resource", 
                 callback_data=f"rate_{grade}_{subject}_{category}_{unit if unit else 'Books'}")],
                [InlineKeyboardButton("🔙 Back to Search", callback_data="search_back")]
            ]
            await context.bot.send_message(
                chat_id=user_id,
                text="How would you rate this resource?",
                reply_markup=InlineKeyboardMarkup(keyboard))
        else:
            await query.edit_message_text(
                "❌ Failed to send the resource. Please try again later.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Back to Search", callback_data="search_back")]
                ])
            )
    except Exception as e:
        logger.error(f"Error in view_searched_resource: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Back to Search", callback_data="search_back")]
            ])
        )

# === QUESTION SYSTEM ===
async def handle_question(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        user_id = update.effective_user.id
        question = update.message.text
        
        user = data_store.get_user(user_id)
        if not user:
            await update.message.reply_text(
                "❌ Please register first using /start",
                reply_markup=create_main_keyboard(user_id)
            )
            return
        
        question_msg = (
            f"❓ *New Question*\n\n"
            f"👤 *From*: {user.get('name', 'Unknown')}\n"
            f"📱 *Phone*: {user.get('phone', 'N/A')}\n"
            f"📊 *Grade*: {user.get('grade', 'N/A')}\n"
            f"🆔 *User ID*: `{user_id}`\n\n"
            f"*Question*:\n{question}"
        )
        
        keyboard = [
            [InlineKeyboardButton("💬 Reply", callback_data=f"reply_{user_id}")]
        ]
        
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(
                    chat_id=admin_id,
                    text=question_msg,
                    parse_mode="Markdown",
                    reply_markup=InlineKeyboardMarkup(keyboard)
                )
            except Exception as e:
                logger.error(f"Error sending question to admin {admin_id}: {e}")
        
        await update.message.reply_text(
            "✅ Your question has been submitted!\n\n"
            "Our team will respond as soon as possible (usually within 24 hours).",
            reply_markup=create_main_keyboard(user_id)
        )
    except Exception as e:
        logger.error(f"Error in handle_question: {e}")
        await update.message.reply_text(
            "❌ Failed to submit your question. Please try again later.",
            reply_markup=create_main_keyboard(user_id)
        )
    
    context.user_data.pop("awaiting_question", None)

# === CONTACT SUPPORT ===
async def contact_support(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    support_text = (
        "📞 <b>Contact Support</b>\n\n"
        "For any questions or issues, please contact our support team:\n\n"
        "👤 Support: <a href='https://t.me/{0}'>{0}</a>\n\n"
        "Alternatively, you can use the 'Ask Question' feature in your dashboard."
    ).format(SUPPORT_USERNAME.replace('@', ''))

    try:
        target = update.message or (update.callback_query and update.callback_query.message)
        if target:
            await target.reply_text(
                support_text,
                parse_mode="HTML",
                disable_web_page_preview=True,
                reply_markup=create_main_keyboard(user_id)
            )
    except Exception as e:
        logger.error(f"Error in contact_support: {e}")
        try:
            if target:
                await target.reply_text("❌ An error occurred. Please try again later.")
        except Exception as e2:
            logger.critical(f"Fallback failed: {e2}")

# === ADMIN FUNCTIONS ===
# === ADMIN DASHBOARD CALLBACK HANDLER ===
async def admin_dashboard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        user_id = update.effective_user.id
        if not data_store.is_admin(user_id):
            await update.message.reply_text("🚫 Unauthorized access.")
            return
        
        keyboard = [
            [InlineKeyboardButton("👥 Manage Subscribers", callback_data="manage_subscribers")],
            [InlineKeyboardButton("📊 View Statistics", callback_data="view_stats")],
            [InlineKeyboardButton("📝 Add Resources", callback_data="add_resource")],
            [InlineKeyboardButton("🚫 Manage Banned Users", callback_data="manage_banned_users")],
        ]
        
        await update.message.reply_text(
            "👑 *Admin Dashboard*\n\nSelect an option to manage the bot:",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    except Exception as e:
        logger.error(f"Error in admin_dashboard: {e}")
        await update.message.reply_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(user_id)
        )

async def admin_actions(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        data = query.data.split("_")
        action = data[0]

        if action == "admin":
            if data[1] == "help":
                await help_command(update, context)
                return
            elif data[1] == "dashboard":
                await admin_dashboard(update, context)
                return

        user_id = data[1] if len(data) > 1 else None
        is_photo = hasattr(query.message, 'caption') and query.message.caption
        edit_func = query.edit_message_caption if is_photo else query.edit_message_text

        if action == "approve":
            user_data = context.user_data.get("temp_user")
            if not user_data:
                user_data = parse_user_from_message(query.message)
                if not user_data:
                    await edit_func(caption="❌ No registration data found." if is_photo else "❌ No registration data found.")
                    return

            if data_store.add_user(user_id, user_data):
                data_store.unban_user(user_id)
                try:
                    await context.bot.send_message(
                        chat_id=user_id,
                        text=(
                            "🎉 *Registration Approved!*\n\n"
                            f"You now have premium access until {user_data['expiry']}.\n\n"
                            "Use your dashboard to access all features: /start"
                        ),
                        parse_mode="Markdown"
                    )
                except Exception as e:
                    logger.error(f"Error notifying approved user {user_id}: {e}")

                for admin_id in ADMIN_IDS:
                    try:
                        await context.bot.send_message(
                            chat_id=admin_id,
                            text=f"✅ User {user_data['name']} (ID: {user_id}) approved successfully."
                        )
                    except Exception as e:
                        logger.error(f"Error notifying admin {admin_id}: {e}")

                await edit_func(
                    caption="✅ User approved successfully." if is_photo else "✅ User approved successfully.",
                    reply_markup=None
                )
            else:
                await edit_func(caption="❌ Failed to approve user." if is_photo else "❌ Failed to approve user.")

        elif action == "reject":
            try:
                await context.bot.send_message(
                    chat_id=user_id,
                    text=(
                        "❌ *Registration Rejected*\n\n"
                        "Your registration could not be approved. "
                        "Please check your payment details and try again."
                    ),
                    parse_mode="Markdown"
                )
            except Exception as e:
                logger.error(f"Error notifying rejected user {user_id}: {e}")

            for admin_id in ADMIN_IDS:
                try:
                    await context.bot.send_message(
                        chat_id=admin_id,
                        text=f"❌ User {user_id} registration rejected."
                    )
                except Exception as e:
                    logger.error(f"Error notifying admin {admin_id}: {e}")

            await edit_func(
                caption="✅ User registration rejected." if is_photo else "✅ User registration rejected.",
                reply_markup=None
            )

        elif action == "ban":
            keyboard = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton("1 Day", callback_data=f"ban_duration_{user_id}_1"),
                    InlineKeyboardButton("7 Days", callback_data=f"ban_duration_{user_id}_7"),
                ],
                [
                    InlineKeyboardButton("30 Days", callback_data=f"ban_duration_{user_id}_30"),
                    InlineKeyboardButton("Permanent", callback_data=f"ban_duration_{user_id}_0"),
                ],
                [
                    InlineKeyboardButton("🔙 Cancel", callback_data=f"ban_cancel_{user_id}"),
                ]
            ])
            await edit_func(
                caption="⏳ Select ban duration:" if is_photo else "⏳ Select ban duration:",
                reply_markup=keyboard
            )
            return BAN_DURATION

        elif action == "chat":
            context.user_data["messaging_user"] = user_id
            await edit_func(
                caption="✍️ Enter your message to this user:" if is_photo else "✍️ Enter your message to this user:",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Cancel", callback_data=f"chat_cancel_{user_id}")]
                ])
            )
            return SEND_MESSAGE

        elif action == "reply":
            context.user_data["replying_to"] = user_id
            await edit_func(
                caption="✍️ Enter your reply to this user:" if is_photo else "✍️ Enter your reply to this user:",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Cancel", callback_data="reply_cancel")]
                ])
            )
            return SEND_MESSAGE

        elif action == "review":
            if data[1] == "feedback":
                return await review_feedback(update, context)

    except Exception as e:
        logger.error(f"Error in admin action {action}: {e}")
        await edit_func(
            caption="❌ An error occurred. Please try again." if is_photo else "❌ An error occurred. Please try again."
        )

def parse_user_from_message(message):
    """Parse user data from message caption or text"""
    text = message.caption if hasattr(message, 'caption') else message.text
    
    try:
        data = {}
        lines = text.split('\n')
        for line in lines:
            if 'Name:' in line:
                data['name'] = line.split(':')[-1].strip()
            elif 'Phone:' in line:
                data['phone'] = line.split(':')[-1].strip()
            elif 'Grade:' in line:
                data['grade'] = line.split(':')[-1].strip()
            elif 'Amount:' in line:
                data['amount'] = line.split(':')[-1].strip().replace(' birr', '')
            elif 'Expiry:' in line:
                data['expiry'] = line.split(':')[-1].strip()
        return data
    except Exception as e:
        logger.error(f"Error parsing user data from message: {e}")
        return None

async def ban_duration_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        data = query.data.split("_")
        
        if data[1] == "cancel":
            await query.edit_message_text("❌ Ban canceled.")
            return ConversationHandler.END
        
        user_id = data[2]
        duration = int(data[3])
        
        if duration == 0:
            if data_store.ban_user(user_id):
                ban_msg = "🚫 You have been permanently banned from using this bot."
            else:
                await query.edit_message_text("❌ Failed to ban user.")
                return ConversationHandler.END
        else:
            if data_store.ban_user(user_id, duration):
                ban_msg = f"🚫 You have been banned for {duration} days."
            else:
                await query.edit_message_text("❌ Failed to ban user.")
                return ConversationHandler.END
        
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text=ban_msg
            )
        except Exception as e:
            logger.error(f"Error notifying banned user {user_id}: {e}")
        
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(
                    chat_id=admin_id,
                    text=f"✅ User {user_id} banned successfully."
                )
            except Exception as e:
                logger.error(f"Error notifying admin {admin_id}: {e}")
        
        await query.edit_message_text("✅ Ban action completed.")
    except Exception as e:
        logger.error(f"Error in ban_duration_handler: {e}")
        await query.edit_message_text("❌ An error occurred. Please try again.")
    
    return ConversationHandler.END

async def manage_banned_users(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        
        if not data_store.is_admin(query.from_user.id):
            await query.edit_message_text("🚫 Unauthorized access.")
            return
        
        banned_users = data_store.get_banned_users()
        if not banned_users:
            await query.edit_message_text(
                "📭 No banned users found.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Back to Admin Dashboard", callback_data="admin_dashboard")]
                ])
            )
            return
        
        keyboard = []
        for user_id, ban_info in banned_users.items():
            user = data_store.get_user(user_id)
            ban_status = "Permanent" if ban_info == "permanent" else f"Until {ban_info}"
            keyboard.append([
                InlineKeyboardButton(
                    f"{user.get('name', user_id)} ({ban_status})",
                    callback_data=f"unban_{user_id}"
                )
            ])
        
        keyboard.append([InlineKeyboardButton("🔙 Back to Admin Dashboard", callback_data="admin_dashboard")])
        
        await query.edit_message_text(
            "🚫 *Manage Banned Users*\n\nSelect a user to unban:",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return UNBAN_USER
    except Exception as e:
        logger.error(f"Error in manage_banned_users: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Back to Admin Dashboard", callback_data="admin_dashboard")]
            ])
        )

async def unban_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        
        if query.data == "admin_dashboard":
            await admin_dashboard(update, context)
            return ConversationHandler.END
        
        user_id = query.data.split("_")[1]
        user = data_store.get_user(user_id)
        
        if data_store.unban_user(user_id):
            try:
                await context.bot.send_message(
                    chat_id=user_id,
                    text="🎉 Your ban has been lifted. You can now use the bot again."
                )
            except Exception as e:
                logger.error(f"Error notifying unbanned user {user_id}: {e}")
            
            for admin_id in ADMIN_IDS:
                try:
                    await context.bot.send_message(
                        chat_id=admin_id,
                        text=f"✅ User {user.get('name', user_id)} (ID: {user_id}) unbanned successfully."
                    )
                except Exception as e:
                    logger.error(f"Error notifying admin {admin_id}: {e}")
            
            await query.edit_message_text("✅ Unban action completed.")
        else:
            await query.edit_message_text("❌ Failed to unban user.")
    except Exception as e:
        logger.error(f"Error in unban_user: {e}")
        await query.edit_message_text("❌ An error occurred. Please try again.")
    
    return ConversationHandler.END

async def admin_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        if update.message.from_user.id not in ADMIN_IDS:
            return
        
        if "replying_to" not in context.user_data:
            return
        
        user_id = context.user_data["replying_to"]
        reply_text = update.message.text
        
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text=f"📩 *Admin Reply*\n\n{reply_text}",
                parse_mode="Markdown"
            )
        except Exception as e:
            logger.error(f"Error sending admin reply to {user_id}: {e}")
            await update.message.reply_text("❌ Failed to send reply. User may have blocked the bot.")
            return
        
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(
                    chat_id=admin_id,
                    text="✅ Reply sent successfully."
                )
            except Exception as e:
                logger.error(f"Error notifying admin {admin_id}: {e}")
    
    except Exception as e:
        logger.error(f"Error in admin_reply: {e}")
    
    context.user_data.pop("replying_to", None)
    return ConversationHandler.END

async def send_admin_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        user_id = context.user_data["messaging_user"]
        message = update.message.text
        
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text=f"📩 *Message from Admin*\n\n{message}",
                parse_mode="Markdown"
            )
        except Exception as e:
            logger.error(f"Error sending admin message to {user_id}: {e}")
            await update.message.reply_text("❌ Failed to send message. User may have blocked the bot.")
            return
        
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(
                    chat_id=admin_id,
                    text="✅ Message sent successfully."
                )
            except Exception as e:
                logger.error(f"Error notifying admin {admin_id}: {e}")
    except Exception as e:
        logger.error(f"Error in send_admin_message: {e}")
    
    context.user_data.pop("messaging_user", None)
    return ConversationHandler.END

# === RESOURCE MANAGEMENT ===
async def add_resource_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        if not data_store.is_admin(update.effective_user.id):
            await update.message.reply_text("🚫 Unauthorized access.")
            return ConversationHandler.END

        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("🌟 Premium", callback_data="add_access_premium"),
                InlineKeyboardButton("🆓 Free", callback_data="add_access_free"),
            ],
            [InlineKeyboardButton("❌ Cancel", callback_data="add_access_cancel")]
        ])

        await update.message.reply_text(
            "📂 *Add New Resource*\n\nSelect access type:",
            reply_markup=keyboard,
            parse_mode="Markdown"
        )
        return ADD_RESOURCE_ACCESS
    except Exception as e:
        logger.error(f"Error in add_resource_start: {e}")
        await update.message.reply_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(update.effective_user.id)
        )
        return ConversationHandler.END

async def add_resource_access(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()

        if query.data == "add_access_cancel":
            await query.edit_message_text(
                "❌ Resource addition canceled.",
                reply_markup=create_main_keyboard(query.from_user.id)
            )
            return ConversationHandler.END

        access = query.data.split("_")[2]
        context.user_data["add_resource"] = {"access": access}

        grades = list(PRICING.keys())
        keyboard = create_inline_keyboard(grades, "add_grade", columns=2)
        await query.edit_message_text(
            f"📊 Select grade for {access} resource:",
            reply_markup=keyboard
        )
        return ADD_RESOURCE_GRADE
    except Exception as e:
        logger.error(f"Error in add_resource_access: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(query.from_user.id)
        )
        return ConversationHandler.END

async def add_resource_grade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()

        if query.data == "add_grade_back":
            return await add_resource_start(update, context)

        grade = query.data.split("_")[2]
        context.user_data["add_resource"]["grade"] = grade

        keyboard = create_inline_keyboard(SUBJECTS, "add_subject", columns=2)
        await query.edit_message_text(
            f"📊 Select subject for Grade {grade}:",
            reply_markup=keyboard
        )
        return ADD_RESOURCE_SUBJECT
    except Exception as e:
        logger.error(f"Error in add_resource_grade: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(query.from_user.id)
        )
        return ConversationHandler.END

async def add_resource_subject(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()

        if query.data == "add_subject_back":
            return await add_resource_access(update, context)

        subject = query.data.split("_")[2]
        context.user_data["add_resource"]["subject"] = subject

        keyboard = create_inline_keyboard(CATEGORIES, "add_category", columns=2)
        await query.edit_message_text(
            f"📊 Select category for {subject}:",
            reply_markup=keyboard
        )
        return ADD_RESOURCE_CATEGORY
    except Exception as e:
        logger.error(f"Error in add_resource_subject: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(query.from_user.id)
        )
        return ConversationHandler.END

async def add_resource_category(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()

        if query.data == "add_category_back":
            return await add_resource_grade(update, context)

        category = query.data.split("_")[2]
        context.user_data["add_resource"]["category"] = category

        if category == "Books":
            await query.edit_message_text(
                f"📚 Please send the book file (document/photo) or link:"
            )
            return ADD_RESOURCE_FILE
        else:
            units = [str(i) for i in range(1, 14)]
            keyboard = create_inline_keyboard(units, "add_unit", columns=3)
            await query.edit_message_text(
                f"🔢 Select unit number (1-13):",
                reply_markup=keyboard
            )
            return ADD_RESOURCE_UNIT
    except Exception as e:
        logger.error(f"Error in add_resource_category: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(query.from_user.id)
        )
        return ConversationHandler.END

async def add_resource_unit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()

        if query.data == "add_unit_back":
            return await add_resource_subject(update, context)

        unit = query.data.split("_")[2]
        context.user_data["add_resource"]["unit"] = unit

        await query.edit_message_text(
            f"📤 Please send the resource file (photo/document/video) or link:"
        )
        return ADD_RESOURCE_FILE
    except Exception as e:
        logger.error(f"Error in add_resource_unit: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(query.from_user.id)
        )
        return ConversationHandler.END

async def add_resource_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        resource_data = context.user_data.get("add_resource", {})
        if not resource_data:
            await update.message.reply_text(
                "❌ Session expired. Please start the resource addition process again.",
                reply_markup=create_main_keyboard(update.effective_user.id)
            )
            return ConversationHandler.END

        file_data = {}
        if update.message.photo:
            file_data["file_id"] = update.message.photo[-1].file_id
            file_data["file_type"] = "photo"
        elif update.message.document:
            file_data["file_id"] = update.message.document.file_id
            file_data["file_type"] = "document"
        elif update.message.video:
            file_data["file_id"] = update.message.video.file_id
            file_data["file_type"] = "video"
        elif update.message.text and update.message.text.startswith("http"):
            file_data["file_id"] = update.message.text
            file_data["file_type"] = "link"
        else:
            await update.message.reply_text(
                "❌ Invalid file type. Please send a photo, document, video, or valid URL."
            )
            return ADD_RESOURCE_FILE

        # Validate file type matches category
        category = resource_data["category"]
        valid_file_types = {
            "Videos": ["video"],
            "Short Videos": ["video"],
            "Tutorials": ["video"],
            "Books": ["document", "photo", "link"],
            "Sheets": ["document", "photo"],
            "Past Exams": ["document", "photo"],
        }
        if file_data["file_type"] not in valid_file_types.get(category, []):
            await update.message.reply_text(
                f"❌ Invalid file type for {category}. Expected: {', '.join(valid_file_types[category])}."
            )
            return ADD_RESOURCE_FILE

        if data_store.add_resource(
            resource_data["access"],
            resource_data["grade"],
            resource_data["subject"],
            resource_data["category"],
            resource_data.get("unit"),
            file_data
        ):
            await update.message.reply_text(
                f"✅ Resource added successfully to {resource_data['access']} resources!",
                reply_markup=create_main_keyboard(update.effective_user.id)
            )
            for admin_id in ADMIN_IDS:
                if admin_id != update.effective_user.id:
                    try:
                        await context.bot.send_message(
                            chat_id=admin_id,
                            text=f"✅ New {resource_data['access']} resource added: "
                                 f"Grade {resource_data['grade']}, {resource_data['subject']}, "
                                 f"{resource_data['category']}"
                                 f"{', Unit ' + resource_data['unit'] if resource_data.get('unit') else ''}"
                        )
                    except Exception as e:
                        logger.error(f"Error notifying admin {admin_id}: {e}")
        else:
            await update.message.reply_text(
                "❌ Failed to add resource. Please try again.",
                reply_markup=create_main_keyboard(update.effective_user.id)
            )

        context.user_data.pop("add_resource", None)
        return ConversationHandler.END
    except Exception as e:
        logger.error(f"Error in add_resource_file: {e}")
        await update.message.reply_text(
            "❌ An error occurred while adding the resource. Please try again.",
            reply_markup=create_main_keyboard(update.effective_user.id)
        )
        return ConversationHandler.END

# === SUBSCRIBER MANAGEMENT ===
async def manage_subscribers(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        if not data_store.is_admin(update.effective_user.id):
            await update.message.reply_text("🚫 Unauthorized access.")
            return ConversationHandler.END
        
        users = data_store.data["users"]
        if not users:
            await update.message.reply_text("📭 No subscribers found.")
            return ConversationHandler.END
        
        keyboard = []
        for user_id, user in users.items():
            keyboard.append([
                InlineKeyboardButton(
                    f"{user.get('name', 'Unknown')} (Grade {user.get('grade', 'N/A')})",
                    callback_data=f"manage_{user_id}"
                )
            ])
        
        keyboard.append([InlineKeyboardButton("🔙 Back", callback_data="manage_back")])
        
        await update.message.reply_text(
            "👥 *Subscriber Management*\n\nSelect a subscriber:",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return MANAGE_SUBSCRIBERS
    except Exception as e:
        logger.error(f"Error in manage_subscribers: {e}")
        await update.message.reply_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(update.effective_user.id)
        )
        return ConversationHandler.END

async def manage_subscriber(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        
        if query.data == "manage_back":
            await admin_dashboard(update, context)
            return ConversationHandler.END
        
        user_id = query.data.split("_")[1]
        user = data_store.get_user(user_id)
        
        keyboard = [
            [
                InlineKeyboardButton("🗑️ Delete", callback_data=f"delete_{user_id}"),
                InlineKeyboardButton("📝 Edit", callback_data=f"edit_{user_id}"),
            ],
            [
                InlineKeyboardButton("🚫 Ban", callback_data=f"ban_{user_id}"),
                InlineKeyboardButton("💬 Message", callback_data=f"message_{user_id}"),
            ],
            [InlineKeyboardButton("🔙 Back", callback_data="manage_subscribers")]
        ]
        
        user_info = (
            f"👤 *Subscriber Details*\n\n"
            f"🆔 *ID*: `{user_id}`\n"
            f"👤 *Name*: {user.get('name', 'N/A')}\n"
            f"📱 *Phone*: {user.get('phone', 'N/A')}\n"
            f"📊 *Grade*: {user.get('grade', 'N/A')}\n"
            f"📅 *Expiry*: {user.get('expiry', 'N/A')}\n"
            f"📅 *Join Date*: {user.get('join_date', 'N/A')}"
        )

        await query.edit_message_text(
            user_info,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return MANAGE_SUBSCRIBERS
    except Exception as e:
        logger.error(f"Error in manage_subscriber: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Back to Admin Dashboard", callback_data="admin_dashboard")]
            ])
        )
        return ConversationHandler.END

async def delete_subscriber(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        data = query.data.split("_")
        action = data[0]
        user_id = data[1]

        if action == "manage":
            return await manage_subscribers(update, context)
        elif action == "message":
            context.user_data["messaging_user"] = user_id
            await query.edit_message_text(
                "✍️ Enter your message to this user:",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Cancel", callback_data=f"chat_cancel_{user_id}")]
                ])
            )
            return SEND_MESSAGE
        elif action == "edit":
            context.user_data["editing_user"] = user_id
            user = data_store.get_user(user_id)
            await query.edit_message_text(
                f"📝 *Edit Subscriber*\n\n"
                f"Current details:\n"
                f"👤 Name: {user.get('name', 'N/A')}\n"
                f"📱 Phone: {user.get('phone', 'N/A')}\n"
                f"📊 Grade: {user.get('grade', 'N/A')}\n"
                f"📅 Expiry: {user.get('expiry', 'N/A')}\n\n"
                "Please provide new details in this format:\n"
                "Name: [New Name]\nPhone: [New Phone]\nGrade: [New Grade]\nExpiry: [YYYY-MM-DD]",
                parse_mode="Markdown"
            )
            return EDIT_SUBSCRIBER
        elif action == "delete":
            if data_store.delete_user(user_id):
                for admin_id in ADMIN_IDS:
                    try:
                        await context.bot.send_message(
                            chat_id=admin_id,
                            text=f"✅ User {user_id} deleted successfully."
                        )
                    except Exception as e:
                        logger.error(f"Error notifying admin {admin_id}: {e}")
                await query.edit_message_text("✅ User deleted successfully.")
            else:
                await query.edit_message_text("❌ Failed to delete user.")
            return await manage_subscribers(update, context)
    except Exception as e:
        logger.error(f"Error in delete_subscriber: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Back to Admin Dashboard", callback_data="admin_dashboard")]
            ])
        )
        return ConversationHandler.END

async def edit_subscriber(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        user_id = context.user_data.get("editing_user")
        
        if query.data == "manage_subscribers":
            return await manage_subscribers(update, context)
        
        await query.edit_message_text(
            "📝 Please provide new details in this format:\n"
            "Name: [New Name]\nPhone: [New Phone]\nGrade: [New Grade]\nExpiry: [YYYY-MM-DD]",
            parse_mode="Markdown"
        )
        return EDIT_SUBSCRIBER
    except Exception as e:
        logger.error(f"Error in edit_subscriber: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Back to Admin Dashboard", callback_data="admin_dashboard")]
            ])
        )
        return ConversationHandler.END

async def save_subscriber_edit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        user_id = context.user_data["editing_user"]
        text = update.message.text
        updates = {}
        
        for line in text.split("\n"):
            if ":" in line:
                key, value = line.split(":", 1)
                key = key.strip().lower()
                value = value.strip()
                if key == "name":
                    updates["name"] = value
                elif key == "phone":
                    updates["phone"] = value
                elif key == "grade":
                    updates["grade"] = value
                elif key == "expiry":
                    updates["expiry"] = value
        
        if data_store.update_user(user_id, updates):
            for admin_id in ADMIN_IDS:
                try:
                    await context.bot.send_message(
                        chat_id=admin_id,
                        text=f"✅ User {user_id} updated successfully."
                    )
                except Exception as e:
                    logger.error(f"Error notifying admin {admin_id}: {e}")
            await update.message.reply_text(
                "✅ Subscriber updated successfully.",
                reply_markup=create_main_keyboard(update.effective_user.id)
            )
        else:
            await update.message.reply_text(
                "❌ Failed to update subscriber.",
                reply_markup=create_main_keyboard(update.effective_user.id)
            )
        
        context.user_data.pop("editing_user", None)
        return ConversationHandler.END
    except Exception as e:
        logger.error(f"Error in save_subscriber_edit: {e}")
        await update.message.reply_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(update.effective_user.id)
        )
        return ConversationHandler.END

async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        if not data_store.is_admin(update.effective_user.id):
            await update.message.reply_text("🚫 Unauthorized access.")
            return
        
        total_users = len(data_store.data["users"])
        premium_users = sum(1 for user in data_store.data["users"].values() if user.get("grade"))
        total_resources = sum(
            len(categories.get("Books", {})) + 
            sum(len(units) for units in categories.values() if isinstance(units, dict))
            for access in data_store.data["resources"].values()
            for grade in access.values()
            for subject in grade.values()
            for categories in [subject]
        )
        feedback_count = sum(len(f) for f in data_store.data["feedback"].values())
        
        stats_text = (
            f"📊 *Bot Statistics*\n\n"
            f"👥 *Total Users*: {total_users}\n"
            f"🌟 *Premium Users*: {premium_users}\n"
            f"📚 *Total Resources*: {total_resources}\n"
            f"⭐ *Feedback Entries*: {feedback_count}"
        )
        
        await update.message.reply_text(
            stats_text,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Back to Admin Dashboard", callback_data="admin_dashboard")]
            ])
        )
    except Exception as e:
        logger.error(f"Error in admin_stats: {e}")
        await update.message.reply_text(
            "❌ An error occurred while fetching statistics. Please try again.",
            reply_markup=create_main_keyboard(update.effective_user.id)
        )

async def review_feedback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()

        if not data_store.is_admin(query.from_user.id):
            await query.edit_message_text("🚫 Unauthorized access.")
            return

        feedback_data = data_store.data["feedback"]
        if not feedback_data:
            await query.edit_message_text(
                "📭 No feedback available.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Back to Admin Dashboard", callback_data="admin_dashboard")]
                ])
            )
            return

        feedback_text = "📬 *Feedback Overview*\n\n"
        for resource_id, feedbacks in feedback_data.items():
            avg_rating = sum(f["rating"] for f in feedbacks) / len(feedbacks) if feedbacks else 0
            feedback_text += (
                f"📚 *Resource*: {resource_id}\n"
                f"⭐ *Average Rating*: {round(avg_rating, 1)}/5\n"
                f"💬 *Comments*:\n"
            )
            for f in feedbacks[:3]:  # Limit to 3 comments per resource
                feedback_text += (
                    f"  • User {f['user_id']}: {f['rating']}/5 - {f['comment'][:50]}{'...' if len(f['comment']) > 50 else ''}\n"
                )
            feedback_text += "\n"

        await query.edit_message_text(
            feedback_text,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Back to Admin Dashboard", callback_data="admin_dashboard")]
            ])
        )
    except Exception as e:
        logger.error(f"Error in review_feedback: {e}")
        await query.edit_message_text(
            "❌ An error occurred while loading feedback. Please try again.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Back to Admin Dashboard", callback_data="admin_dashboard")]
            ])
        )

# === FREE RESOURCES ===

# === FREE RESOURCES ===
async def free_resources(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        user_id = update.effective_user.id
        
        keyboard = [
            [
                InlineKeyboardButton("📺 Videos", callback_data="free_category_Videos"),
                InlineKeyboardButton("📚 Books", callback_data="free_category_Books"),
            ],
            [
                InlineKeyboardButton("📖 Sheets", callback_data="free_category_Sheets"),
                InlineKeyboardButton("🔙 Back", callback_data="free_back"),
            ]
        ]
        
        await update.message.reply_text(
            "🆓 *Free Resources*\n\nSelect a category to access free resources:",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    except Exception as e:
        logger.error(f"Error in free_resources: {e}")
        await update.message.reply_text(
            "❌ Couldn't access free resources at the moment. Please try again later.",
            reply_markup=create_main_keyboard(user_id)
        )

async def free_category_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        
        if query.data == "free_back":
            await send_dashboard(update, context, query.from_user.id)
            return
        
        category = query.data.split("_")[2]
        context.user_data["current_category"] = category
        
        keyboard = create_inline_keyboard(SUBJECTS, f"free_subject_{category}")
        
        await query.edit_message_text(
            f"📚 *Select Subject for {category}*:",
            reply_markup=keyboard,
            parse_mode="Markdown"
        )
    except Exception as e:
        logger.error(f"Error in free_category_handler: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(query.from_user.id)
        )

async def free_subject_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        data = query.data.split("_")
        
        if data[1] == "back":
            await free_resources(update, context)
            return
        
        category = data[2]
        subject = data[3]
        
        context.user_data["current_subject"] = subject
        
        if category == "Books":
            user_id = query.from_user.id
            grade = "9"  # Default grade for free users
            
            file_id = data_store.get_resource("free", grade, subject, "Books")
            if not file_id:
                await query.edit_message_text(
                    f"📭 No free books available for {subject} yet.",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("🔙 Back", callback_data=f"free_subject_{category}_back")]
                    ])
                )
                return
            
            resource_data = {
                "access": "free",
                "grade": grade,
                "subject": subject,
                "category": "Books",
                "unit": None,
                "file_id": file_id
            }
            
            if await send_resource(update, resource_data, context):
                if "viewed_resources" not in data_store.data["users"][str(user_id)]:
                    data_store.data["users"][str(user_id)]["viewed_resources"] = []
                data_store.data["users"][str(user_id)]["viewed_resources"].append(
                    f"{grade}_{subject}_Books"
                )
                data_store.save_data()
                
                keyboard = [
                    [InlineKeyboardButton("⭐ Rate This Book", callback_data=f"rate_{grade}_{subject}_Books")],
                    [InlineKeyboardButton("🔙 Back", callback_data=f"free_subject_{category}_back")]
                ]
                await context.bot.send_message(
                    chat_id=user_id,
                    text="How would you rate this resource?",
                    reply_markup=InlineKeyboardMarkup(keyboard))
            else:
                await query.edit_message_text(
                    "❌ Failed to send the resource. Please try again later.",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("🔙 Back", callback_data=f"free_subject_{category}_back")]
                    ])
                )
            return
        
        units = [str(i) for i in range(1, 14)]
        keyboard = create_inline_keyboard(units, f"free_unit_{category}_{subject}")
        
        await query.edit_message_text(
            f"📂 *{subject} {category}*\n🔢 Select unit (1-13):",
            reply_markup=keyboard,
            parse_mode="Markdown"
        )
    except Exception as e:
        logger.error(f"Error in free_subject_handler: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Back", callback_data=f"free_subject_{category}_back")]
            ])
        )

async def free_unit_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        data = query.data.split("_")
        
        if data[1] == "back":
            category = data[3]
            keyboard = create_inline_keyboard(SUBJECTS, f"free_subject_{category}")
            await query.edit_message_text(
                f"📚 *Select Subject for {category}*:",
                reply_markup=keyboard,
                parse_mode="Markdown"
            )
            return
        
        category = data[2]
        subject = data[3]
        unit = data[4]
        
        user_id = query.from_user.id
        grade = "9"  # Default grade for free users
        
        file_id = data_store.get_resource("free", grade, subject, category, unit)
        if not file_id:
            await query.edit_message_text(
                f"📭 No free resources available for {subject} {category} Unit {unit} yet.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Back", callback_data=f"free_unit_{category}_{subject}_back")]
                ])
            )
            return
        
        resource_data = {
            "access": "free",
            "grade": grade,
            "subject": subject,
            "category": category,
            "unit": unit,
            "file_id": file_id
        }
        
        if await send_resource(update, resource_data, context):
            if "viewed_resources" not in data_store.data["users"][str(user_id)]:
                data_store.data["users"][str(user_id)]["viewed_resources"] = []
            data_store.data["users"][str(user_id)]["viewed_resources"].append(
                f"{grade}_{subject}_{category}_{unit}"
            )
            data_store.save_data()
            
            keyboard = [
                [InlineKeyboardButton("⭐ Rate This Resource", callback_data=f"rate_{grade}_{subject}_{category}_{unit}")],
                [InlineKeyboardButton("🔙 Back", callback_data=f"free_unit_{category}_{subject}_back")]
            ]
            await context.bot.send_message(
                chat_id=user_id,
                text="How would you rate this resource?",
                reply_markup=InlineKeyboardMarkup(keyboard))
        else:
            await query.edit_message_text(
                "❌ Failed to send the resource. Please try again later.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Back", callback_data=f"free_unit_{category}_{subject}_back")]
                ])
            )
    except Exception as e:
        logger.error(f"Error in free_unit_handler: {e}")
        await query.edit_message_text(
            "❌ An error occurred. Please try again.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Back", callback_data=f"free_unit_{category}_{subject}_back")]
            ])
        )

# === TEXT MESSAGE HANDLER ===
async def handle_text_messages(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        user_id = update.effective_user.id
        if data_store.is_banned(user_id):
            await update.message.reply_text("🚫 You are banned from using this bot.")
            return
        
        if context.user_data.get("awaiting_search"):
            context.user_data.pop("awaiting_search")
            await search_resources(update, context)
            return
        
        if context.user_data.get("awaiting_question"):
            context.user_data.pop("awaiting_question")
            await handle_question(update, context)
            return
        
        if context.user_data.get("awaiting_feedback"):
            await save_feedback(update, context)
            return
        
        await update.message.reply_text(
            "❓ Please use the menu options or commands to interact with the bot.",
            reply_markup=create_main_keyboard(user_id)
        )
    except Exception as e:
        logger.error(f"Error in handle_text_messages: {e}")
        await update.message.reply_text(
            "❌ An error occurred. Please try again.",
            reply_markup=create_main_keyboard(user_id)
        )

# === ERROR HANDLER ===
async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    logger.error(f"Update {update} caused error {context.error}")
    try:
        if update and update.effective_chat:
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text="❌ An unexpected error occurred. Please try again later."
            )
    except Exception as e:
        logger.error(f"Error in error_handler: {e}")

# === MAIN FUNCTION ===
def main():
    try:
        app = ApplicationBuilder().token(BOT_TOKEN).build()

        registration_handler = ConversationHandler(
            entry_points=[
                MessageHandler(filters.Regex("^📝 Register for Premium$") | filters.Regex("^📝 Premium Resources$"), register)
            ],
            states={
                NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_name)],
                PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_phone)],
                GRADE: [CallbackQueryHandler(get_grade, pattern="^grade_")],
                RECEIPT: [MessageHandler(filters.PHOTO, get_receipt)],
            },
            fallbacks=[CommandHandler("cancel", cancel_registration)],
        )

        add_resource_handler = ConversationHandler(
            entry_points=[CommandHandler("addresource", add_resource_start)],
            states={
                ADD_RESOURCE_ACCESS: [CallbackQueryHandler(add_resource_access, pattern="^add_access_")],
                ADD_RESOURCE_GRADE: [CallbackQueryHandler(add_resource_grade, pattern="^add_grade_")],
                ADD_RESOURCE_SUBJECT: [CallbackQueryHandler(add_resource_subject, pattern="^add_subject_")],
                ADD_RESOURCE_CATEGORY: [CallbackQueryHandler(add_resource_category, pattern="^add_category_")],
                ADD_RESOURCE_UNIT: [CallbackQueryHandler(add_resource_unit, pattern="^add_unit_")],
                ADD_RESOURCE_FILE: [
                    MessageHandler(
                        filters.PHOTO | filters.Document.ALL | filters.VIDEO | 
                        (filters.TEXT & ~filters.COMMAND), 
                        add_resource_file
                    )
                ],
            },
            fallbacks=[CommandHandler("cancel", cancel_registration)],
        )

        subscriber_handler = ConversationHandler(
            entry_points=[CommandHandler("subscribers", manage_subscribers)],
            states={
                MANAGE_SUBSCRIBERS: [CallbackQueryHandler(manage_subscriber, pattern="^manage_")],
                DELETE_SUBSCRIBER: [
                    CallbackQueryHandler(delete_subscriber, pattern=r"^(delete|message|edit)_"),
                    CallbackQueryHandler(manage_subscribers, pattern="^manage_subscribers$"),
                ],
                EDIT_SUBSCRIBER: [
                    CallbackQueryHandler(edit_subscriber, pattern=r"^(edit_|manage_subscribers$)"),
                    MessageHandler(filters.TEXT & ~filters.COMMAND, save_subscriber_edit),
                ],
                BAN_DURATION: [CallbackQueryHandler(ban_duration_handler, pattern=r"^ban_duration_")],
                SEND_MESSAGE: [MessageHandler(filters.TEXT & ~filters.COMMAND, send_admin_message)],
            },
            fallbacks=[CommandHandler("cancel", cancel_registration)],
        )

        banned_users_handler = ConversationHandler(
            entry_points=[CallbackQueryHandler(manage_banned_users, pattern="^manage_banned_users$")],
            states={
                UNBAN_USER: [CallbackQueryHandler(unban_user, pattern=r"^(unban_|admin_dashboard$)")],
            },
            fallbacks=[CommandHandler("cancel", cancel_registration)],
        )

        app.add_handler(CommandHandler("start", start))
        app.add_handler(CommandHandler("help", help_command))
        app.add_handler(CommandHandler("stats", admin_stats))
        app.add_handler(registration_handler)
        app.add_handler(add_resource_handler)
        app.add_handler(subscriber_handler)
        app.add_handler(banned_users_handler)

        app.add_handler(CallbackQueryHandler(admin_actions, pattern=r"^(approve|reject|ban|chat|reply|admin|review)_"))
        app.add_handler(CallbackQueryHandler(select_grade, pattern=r"^select_grade_"))
        app.add_handler(CallbackQueryHandler(category_handler, pattern=r"^category_"))
        app.add_handler(CallbackQueryHandler(subject_handler, pattern=r"^subject_"))
        app.add_handler(CallbackQueryHandler(unit_handler, pattern=r"^unit_"))
        app.add_handler(CallbackQueryHandler(rate_resource, pattern=r"^rate_"))
        app.add_handler(CallbackQueryHandler(process_rating, pattern=r"^rating_"))
        app.add_handler(CallbackQueryHandler(view_searched_resource, pattern=r"^view_"))
        app.add_handler(CallbackQueryHandler(my_stats, pattern="^my_stats$"))
        app.add_handler(CallbackQueryHandler(back_to_dashboard, pattern="^back_to_dashboard$"))
        app.add_handler(CallbackQueryHandler(free_category_handler, pattern=r"^free_category_"))
        app.add_handler(CallbackQueryHandler(free_subject_handler, pattern=r"^free_subject_"))
        app.add_handler(CallbackQueryHandler(free_unit_handler, pattern=r"^free_unit_"))

        app.add_handler(MessageHandler(filters.Regex("^🎁 Free Resources$"), free_resources))
        app.add_handler(MessageHandler(filters.Regex("^ℹ️ Help Guide$"), help_command))
        app.add_handler(MessageHandler(filters.Regex("^🏠 Main Menu$"), start))
        app.add_handler(MessageHandler(filters.Regex("^📊 My Dashboard$"), lambda u, c: send_dashboard(u, c, u.effective_user.id)))
        app.add_handler(MessageHandler(filters.Regex("^💬 Contact Support$"), contact_support))
        app.add_handler(MessageHandler(filters.Regex("^👑 Admin Dashboard$"), admin_dashboard))

        app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.User(ADMIN_IDS), admin_reply))
        app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_messages))

        app.add_error_handler(error_handler)

        logger.info("Bot is starting...")
        app.run_polling()
    except Exception as e:
        logger.critical(f"Fatal error in main: {e}")

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())