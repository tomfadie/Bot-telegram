import requests
import logging
import os
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ConversationHandler,
)
from flask import Flask, request, jsonify # <-- IMPORT BARU
import re

# --- KONFIGURASI DAN STATES ---

# Ganti dengan Token API bot Anda atau gunakan Environment Variable (disarankan)
TOKEN = os.environ.get("BOT_TOKEN", "8570457404:AAH6kcG_5FuGGQ7fOAeR37mhRBqg5Y3BG0E") 

# URL Webhook Make Anda (Ganti dengan URL Asli Anda)
MAKE_WEBHOOK_URL = "https://hook.eu2.make.com/b80ogwk3q1wuydgfgwjgq0nsvcwhot96"

# Konfigurasi untuk Webhook
PORT = int(os.environ.get('PORT', 5000))
# GANTI DENGAN URL PUBLIK DARI RENDER/HEROKU ANDA
WEBHOOK_URL_BASE = os.environ.get("WEBHOOK_URL", "https://GANTI_DENGAN_URL_DEPLOYMENT_ANDA.com") 
WEBHOOK_PATH = f'/{TOKEN}' # Path rahasia menggunakan token

# Konfigurasi logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# Definisi States (TETAP SAMA)
START_ROUTE, CHOOSE_CATEGORY, GET_NOMINAL, GET_DESCRIPTION, PREVIEW = range(5)

# Definisi Menu Kategori (TETAP SAMA)
KATEGORI_MASUK = {
    'Gaji': 'masuk_gaji', 'Bonus': 'masuk_bonus', 'Hadiah': 'masuk_hadiah', 
    'Lainnya': 'masuk_lainnya'
}

KATEGORI_KELUAR = {
    'Angsuran': 'keluar_angsuran', 'Asuransi': 'keluar_asuransi', 'Belanja': 'keluar_belanja', 
    'Hewan': 'keluar_hewan', 'Hiburan': 'keluar_hiburan', 'Investasi': 'keluar_investasi', 
    'Kendaraan': 'keluar_kendaraan', 'Kesehatan': 'keluar_kesehatan', 'Langganan': 'keluar_langganan', 
    'Makan': 'keluar_makan', 'Pajak': 'keluar_pajak', 'Pakaian': 'keluar_pakaian', 
    'Pendidikan': 'keluar_pendidikan', 'Perawatan': 'keluar_perawatan', 
    'RumahTangga': 'keluar_rumahtangga', 'Tabungan': 'keluar_tabungan', 'Lainnya': 'keluar_lainnya'
}

# --- FUNGSI PENGIRIMAN KE MAKE ---
# (TETAP SAMA)

def send_to_make(data):
    """Mengirim seluruh payload data (message dan user info) ke webhook Make."""
    try:
        response = requests.post(MAKE_WEBHOOK_URL, json=data) 
        response.raise_for_status() 
        logging.info(f"Data terkirim ke Make. Status: {response.status_code}")
        return True
    except requests.exceptions.RequestException as e:
        logging.error(f"Gagal mengirim data ke Make: {e}")
        return False

# --- UTILITY FUNCTIONS ---
# (TETAP SAMA)

def format_nominal(nominal):
    """Memformat angka menjadi format mata uang dengan titik (tanpa Rupiah)."""
    return "{:,.0f}".format(nominal).replace(",", ".")

def generate_preview(user_data):
    """Membuat teks preview dari data yang tersimpan."""
    transaksi = user_data.get('transaksi', 'N/A')
    kategori_nama = user_data.get('kategori_nama', 'N/A')
    nominal = user_data.get('nominal', 0)
    keterangan = user_data.get('keterangan', 'N/A')
    
    nominal_formatted = format_nominal(nominal)
    
    preview_text = f"*Inputan Anda:*\n\n"
    preview_text += f"*Transaksi:* {transaksi}\n"
    preview_text += f"*Kategori:* {kategori_nama}\n"
    preview_text += f"*Nominal:* Rp {nominal_formatted}\n"
    preview_text += f"*Keterangan:* {keterangan}\n\n"
    
    preview_text += f"`{transaksi} {nominal} {kategori_nama} {keterangan}`"
    
    return preview_text

def get_menu_transaksi():
    """Mengembalikan markup untuk menu transaksi."""
    keyboard = [
        [InlineKeyboardButton("✅ Masuk", callback_data='transaksi_masuk')],
        [InlineKeyboardButton("❌ Keluar", callback_data='transaksi_keluar')],
        [InlineKeyboardButton("💳 Tabungan", callback_data='transaksi_tabungan')]
    ]
    return InlineKeyboardMarkup(keyboard)

def get_menu_kategori(kategori_dict, route_name):
    """Mengembalikan markup untuk menu Kategori berdasarkan dictionary yang diberikan."""
    keyboard = []
    row = []
    
    for nama, data in kategori_dict.items():
        row.append(InlineKeyboardButton(nama, callback_data=data))
        if len(row) == 2:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    
    keyboard.append([InlineKeyboardButton("⬅️ Kembali ke Menu Transaksi", callback_data='kembali_transaksi')])
    
    return InlineKeyboardMarkup(keyboard)

def get_menu_preview():
    """Mengembalikan markup untuk menu Preview."""
    keyboard = [
        [InlineKeyboardButton("✅ Kirim", callback_data='aksi_kirim')],
        [InlineKeyboardButton("Ubah Transaksi", callback_data='ubah_transaksi'), 
         InlineKeyboardButton("Ubah Kategori", callback_data='ubah_kategori')],
        [InlineKeyboardButton("Ubah Nominal", callback_data='ubah_nominal'), 
         InlineKeyboardButton("Ubah Keterangan", callback_data='ubah_keterangan')]
    ]
    return InlineKeyboardMarkup(keyboard)

def get_menu_kembali(callback_data):
    """Mengembalikan markup untuk tombol kembali."""
    keyboard = [
        [InlineKeyboardButton("⬅️ Kembali ke Menu Sebelumnya", callback_data=callback_data)],
    ]
    return InlineKeyboardMarkup(keyboard)


# --- HANDLERS UTAMA (TETAP SAMA) ---

async def start(update: Update, context):
    """Memulai percakapan, menyimpan ID pengguna, dan menampilkan menu transaksi."""
    
    # 1. Tentukan objek user dari message atau callback_query
    if update.message:
        user = update.message.from_user
    elif update.callback_query:
        query = update.callback_query
        user = query.from_user
        await query.answer()

    # 2. SIMPAN DATA IDENTITAS PENGGUNA SEMENTARA
    user_data_identity = {
        'user_id': user.id,
        'first_name': user.first_name,
        'username': user.username if user.username else 'NoUsername'
    }

    # 3. KOSONGKAN HANYA DATA TRANSAKSI LAMA
    context.user_data.clear() 

    # 4. KEMBALIKAN DATA IDENTITAS PENGGUNA
    context.user_data.update(user_data_identity)
    # --------------------------
    
    text = "Halo! Silakan pilih transaksi yang ingin Anda catat:"
    
    if update.message:
        await update.message.reply_text(text, reply_markup=get_menu_transaksi())
    elif update.callback_query:
        try:
            await update.callback_query.message.edit_text(text, reply_markup=get_menu_transaksi())
        except Exception:
            # Fallback jika tidak bisa edit
            await context.bot.send_message(user.id, text, reply_markup=get_menu_transaksi())
        
    return CHOOSE_CATEGORY 

async def cancel(update: Update, context):
    """Mengakhiri percakapan."""
    await update.message.reply_text("Pencatatan dibatalkan. Gunakan /start untuk memulai lagi.")
    context.user_data.clear()
    return ConversationHandler.END

async def choose_route(update: Update, context):
    """Menangani pemilihan menu transaksi dan menampilkan menu Kategori."""
    query = update.callback_query
    await query.answer()
    data = query.data
    
    # MENGUBAH KE KAPITAL AGAR KONSISTEN DENGAN REGEX DI MAKE
    if data == 'transaksi_masuk':
        context.user_data['transaksi'] = 'Masuk' 
        context.user_data['kategori_dict'] = KATEGORI_MASUK
        text = "Silahkan Pilih Kategori dari Pemasukan"
    elif data == 'transaksi_keluar':
        context.user_data['transaksi'] = 'Keluar'
        context.user_data['kategori_dict'] = KATEGORI_KELUAR
        text = "Silahkan Pilih Kategori dari Pengeluaran"
    elif data == 'transaksi_tabungan':
        context.user_data['transaksi'] = 'Tabungan'
        context.user_data['kategori_dict'] = KATEGORI_KELUAR 
        text = "Anda memilih *Tabungan*. Pengeluaran akan dilakukan dari Tabungan. Silahkan Pilih Kategori:"
    else:
        await query.edit_message_text("Terjadi kesalahan. Silakan mulai ulang dengan /start.")
        return ConversationHandler.END

    await query.edit_message_text(
        text, 
        reply_markup=get_menu_kategori(context.user_data['kategori_dict'], data),
        parse_mode='Markdown'
    )
    return GET_NOMINAL 

async def choose_category(update: Update, context):
    """Menangani pemilihan Kategori dan meminta Nominal."""
    query = update.callback_query
    await query.answer()
    data = query.data
    
    if data == 'kembali_transaksi':
        return await start(update, context) 
    
    kategori_dict = context.user_data.get('kategori_dict', {})
    kategori_nama = next((nama for nama, data_cb in kategori_dict.items() if data_cb == data), 'N/A')
    
    context.user_data['kategori_nama'] = kategori_nama
    
    text = f"Anda memilih *Transaksi {context.user_data['transaksi']}* dengan *Kategori {kategori_nama}*.\n\n"
    text += "Sekarang, *tuliskan jumlah nominal transaksi* (hanya angka, tanpa titik/koma/Rp):"
    
    # KIRIM PESAN BARU UNTUK MEMINTA NOMINAL + TOMBOL KEMBALI
    sent_message = await update.callback_query.message.reply_text(
        text, 
        reply_markup=get_menu_kembali('kembali_kategori'), # <-- Tombol Kembali ke Pilih Kategori
        parse_mode='Markdown'
    )
    
    await update.callback_query.message.delete()

    context.user_data['nominal_request_message_id'] = sent_message.message_id
    
    return GET_DESCRIPTION 

async def get_nominal(update: Update, context):
    """Menangani input Nominal dan meminta Keterangan."""
    
    chat_id = update.message.chat_id
    user_message_id = update.message.message_id
    
    # 1. Hapus Pesan Peringatan Lama (Jika Ada)
    error_message_id = context.user_data.pop('error_message_id', None)
    if error_message_id:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=error_message_id)
        except Exception as e:
            logging.warning(f"Gagal menghapus pesan error lama: {e}")
            
    bot_message_to_delete_id = context.user_data.get('nominal_request_message_id')
    
    # Validasi input nominal
    try:
        nominal_str = re.sub(r'\D', '', update.message.text)
        nominal = int(nominal_str)
        if nominal <= 0:
            raise ValueError
    except (ValueError, TypeError):
        # --- KASUS: VALIDASI GAGAL ---
        await context.bot.delete_message(chat_id=chat_id, message_id=user_message_id) 
        
        # Kirim pesan peringatan baru
        error_msg = await update.message.reply_text(
            "Nominal tidak valid. Harap masukkan *Hanya Angka Positif* (tanpa titik/koma/Rp).",
            parse_mode='Markdown'
        )
        # 2. Simpan ID Pesan Peringatan Baru
        context.user_data['error_message_id'] = error_msg.message_id
        
        return GET_DESCRIPTION 

    # --- KASUS: VALIDASI BERHASIL ---
    
    # Aksi Penghapusan Pesan Pengguna dan Pesan Permintaan Nominal Bot
    await context.bot.delete_message(chat_id=chat_id, message_id=user_message_id) 
    
    if bot_message_to_delete_id:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=bot_message_to_delete_id)
            context.user_data.pop('nominal_request_message_id', None)
        except Exception as e:
            logging.warning(f"Gagal menghapus pesan bot: {e}")
    
    # Simpan Nominal
    context.user_data['nominal'] = nominal
    
    text = f"Nominal: *Rp {format_nominal(nominal)}* berhasil dicatat.\n\n"
    text += "Sekarang, tambahkan *Keterangan* dari transaksi tersebut (misalnya, 'Bubur Ayam', 'Bayar Listrik'):"
    
    # Kirim pesan permintaan Keterangan baru + TOMBOL KEMBALI
    sent_message = await update.message.reply_text(
        text, 
        reply_markup=get_menu_kembali('kembali_nominal'), # <-- Tombol Kembali ke Input Nominal
        parse_mode='Markdown'
    )
    context.user_data['description_request_message_id'] = sent_message.message_id 
    
    return PREVIEW 

async def get_description(update: Update, context):
    """Menangani input Keterangan dan menampilkan Preview."""
    
    chat_id = update.message.chat_id
    user_message_id = update.message.message_id
    bot_message_to_delete_id = context.user_data.pop('description_request_message_id', None)
    
    keterangan = update.message.text
    context.user_data['keterangan'] = keterangan
    
    # --- Aksi Penghapusan ---
    await context.bot.delete_message(chat_id=chat_id, message_id=user_message_id)
    
    if bot_message_to_delete_id:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=bot_message_to_delete_id)
        except Exception as e:
            logging.warning(f"Gagal menghapus pesan bot Keterangan: {e}")
            
    # Tampilkan Preview
    preview_text = generate_preview(context.user_data)
    
    await update.message.reply_text(
        preview_text,
        reply_markup=get_menu_preview(),
        parse_mode='Markdown'
    )
    return PREVIEW 

async def handle_kembali_actions(update: Update, context):
    query = update.callback_query
    await query.answer()
    action = query.data
    
    chat_id = query.message.chat_id
    
    # 1. Hapus pesan yang memiliki tombol kembali saat ini
    await query.message.delete()
    
    if action == 'kembali_kategori':
        # Kembali dari meminta Nominal ke Pilih Kategori
        
        kategori_dict = context.user_data.get('kategori_dict', {})
        transaksi = context.user_data.get('transaksi', 'N/A').lower()
        
        # Kirim pesan Kategori baru (Menu Kategori)
        await context.bot.send_message(
            chat_id=chat_id,
            text=f"Silakan pilih Kategori baru untuk {context.user_data['transaksi']}:",
            reply_markup=get_menu_kategori(kategori_dict, transaksi),
            parse_mode='Markdown'
        )
        return GET_NOMINAL 
        
    elif action == 'kembali_nominal':
        # Kembali dari meminta Keterangan ke Input Nominal
        
        text = "Silakan *Tuliskan Jumlah Nominal Transaksi Baru* (hanya angka):"
        sent_message = await context.bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_markup=get_menu_kembali('kembali_kategori'), # Kembali ke Kategori
            parse_mode='Markdown'
        )
        context.user_data['nominal_request_message_id'] = sent_message.message_id
        
        return GET_DESCRIPTION 

    return ConversationHandler.END


async def handle_preview_actions(update: Update, context):
    """Menangani tombol Ubah dan Kirim di menu Preview."""
    query = update.callback_query
    await query.answer()
    action = query.data
    
    preview_message = query.message
    chat_id = preview_message.chat_id
    
    # Aksi: Kirim
    if action == 'aksi_kirim':
        transaksi = context.user_data.get('transaksi')
        kategori = context.user_data.get('kategori_nama')
        nominal = context.user_data.get('nominal')
        keterangan = context.user_data.get('keterangan')
        
        final_message = f"{transaksi} {nominal} {kategori} {keterangan}" 
        
        # 1. SIAPKAN PAYLOAD LENGKAP UNTUK MAKE (TERMASUK ID PENGGUNA)
        payload_to_make = {
            "message": final_message,
            "user_id": context.user_data.get('user_id'),
            "first_name": context.user_data.get('first_name'),
            "username": context.user_data.get('username')
        }
        
        # --- KIRIM DATA LENGKAP KE MAKE ---
        success = send_to_make(payload_to_make) 
        # -----------------------------------
        
        if success:
            text_konfirmasi = f"✅ *Pencatatan berhasil dikirim!*\n\n`{final_message}`"
        else:
            text_konfirmasi = f"⚠️ *Pencatatan GAGAL dikirim ke Server*. Mohon coba lagi."


        # 2. UBAH PESAN PREVIEW menjadi pesan KONFIRMASI AKHIR
        await query.edit_message_text(text_konfirmasi, parse_mode='Markdown', reply_markup=None)
        
        # 3. KIRIM PESAN BARU (MENU UTAMA)
        text_menu = "Halo! Silakan pilih transaksi yang ingin Anda catat:"
        await context.bot.send_message(
            chat_id=chat_id,
            text=text_menu,
            reply_markup=get_menu_transaksi()
        )
        
        context.user_data.clear()
        return CHOOSE_CATEGORY
        
    # --- Aksi Ubah: Hapus Preview dan Kirim Permintaan Baru ---

    # Aksi: Ubah Transaksi
    elif action == 'ubah_transaksi':
        
        await preview_message.delete()
        
        return await start(update, context) 

    # Aksi: Ubah Kategori
    elif action == 'ubah_kategori':
        kategori_dict = context.user_data['kategori_dict']
        route_name = context.user_data['transaksi'].lower()
        
        await preview_message.delete()
        
        await context.bot.send_message(
            chat_id=chat_id,
            text=f"Silakan pilih Kategori baru untuk {context.user_data['transaksi']}:",
            reply_markup=get_menu_kategori(kategori_dict, route_name)
        )
        return GET_NOMINAL 

    # Aksi: Ubah Nominal
    elif action == 'ubah_nominal':
        text = "Silakan *Tuliskan Jumlah Nominal Transaksi Baru* (hanya angka):"
        
        await preview_message.delete()
        
        sent_message = await context.bot.send_message(
            chat_id=chat_id,
            text=text,
            parse_mode='Markdown'
        )
        context.user_data['nominal_request_message_id'] = sent_message.message_id
        
        return GET_DESCRIPTION 

    # Aksi: Ubah Keterangan
    elif action == 'ubah_keterangan':
        text = "Silakan *Tuliskan Keterangan Transaksi Baru*:"
        
        await preview_message.delete()
        
        sent_message = await context.bot.send_message(
            chat_id=chat_id,
            text=text,
            parse_mode='Markdown'
        )
        context.user_data['description_request_message_id'] = sent_message.message_id
        
        return PREVIEW 
    
    return PREVIEW


# --- STRUKTUR WEBHOOK UTAMA (PERUBAHAN KRITIS) ---

# Inisialisasi Aplikasi Flask dan Telegram Bot di luar main() agar bisa diakses oleh rute
app = Flask(__name__)
application = None 

@app.route(WEBHOOK_PATH, methods=['POST'])
def webhook():
    """
    Rute Flask yang menerima POST request dari Telegram (Updates).
    Menerjemahkan JSON ke Update Telegram dan memasukkannya ke antrian.
    """
    if request.method == "POST":
        try:
            # Gunakan application.bot yang sudah terinisialisasi
            update = Update.de_json(request.get_json(force=True), application.bot)
            # Memasukkan Update ke antrian untuk diproses oleh library
            application.update_queue.put(update)
            return jsonify({'status': 'ok'}), 200
        except Exception as e:
            logging.error(f"Error processing update: {e}")
            return jsonify({'status': 'error'}), 500
    return jsonify({'status': 'ok'}), 200


def main():
    """Menjalankan bot dalam mode Webhook."""
    global application
    
    # 1. Inisialisasi Application dan Handler (SAMA SEPERTI SEBELUMNYA)
    application = Application.builder().token(TOKEN).build()
    
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            CHOOSE_CATEGORY: [CallbackQueryHandler(choose_route, pattern='^transaksi_')],
            GET_NOMINAL: [CallbackQueryHandler(choose_category, pattern='^((masuk|keluar)_|kembali_transaksi)')],
            GET_DESCRIPTION: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, get_nominal),
                CallbackQueryHandler(handle_kembali_actions, pattern='^kembali_kategori$')
            ],
            PREVIEW: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, get_description),
                CallbackQueryHandler(handle_kembali_actions, pattern='^kembali_nominal$'),
                CallbackQueryHandler(handle_preview_actions, pattern='^aksi_|ubah_')
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True
    )
    
    application.add_handler(conv_handler)

    # 2. Set Webhook di Telegram
    full_webhook_url = WEBHOOK_URL_BASE + WEBHOOK_PATH
    
    # application.run_webhook adalah cara termudah untuk mengintegrasikan Flask/Python-Telegram-Bot
    application.run_webhook(
        listen="0.0.0.0",
        port=PORT,
        url_path=TOKEN,
        webhook_url=full_webhook_url
    )

if __name__ == '__main__':
    main()