import re
import os
import asyncio
from telethon import TelegramClient, events
from telethon.tl.functions.messages import CreateChatRequest
from deep_translator import GoogleTranslator

# --- CẤU HÌNH THÔNG TIN TỪ USER ---
API_ID = 36934134
API_HASH = '865c31c8343b05bdcd84ab54830369d1'
PHONE_NUMBER = '+56941312874' 
CHANNEL_USERNAME = 'phongvan_nhanvien'  

LOG_FILE = "processed_codes.txt"

# Danh sách các câu hỏi cần loại bỏ hoàn toàn
EXCLUDE_QUESTIONS = {1, 2, 4, 5, 13, 14, 15, 32, 37, 38, 43, 44}

client = TelegramClient('user_session', API_ID, API_HASH)
pending_reports = {}

def load_processed_codes():
    if not os.path.exists(LOG_FILE):
        return set()
    with open(LOG_FILE, "r", encoding="utf-8") as f:
        return set(line.strip() for line in f if line.strip())

def save_processed_code(code_id):
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"{code_id}\n")

def clean_and_filter_text(text):
    """Xử lý loại bỏ ngoặc đơn và lọc danh sách câu hỏi bỏ qua"""
    parsed_data = []
    blocks = text.split('🔹')
    for block in blocks:
        block = block.strip()
        if not block:
            continue
        lines = [line.strip() for line in block.split('\n') if line.strip()]
        if len(lines) >= 2:
            question = lines[0]
            
            # Trích xuất số thứ tự của câu hỏi (Ví dụ: "1. Name" -> số 1)
            num_match = re.match(r'^(\d+)', question)
            if num_match:
                q_num = int(num_match.group(1))
                if q_num in EXCLUDE_QUESTIONS:
                    continue  # Loại bỏ hoàn toàn câu hỏi nằm trong danh sách đen
            
            # Loại bỏ nội dung trong dấu ngoặc đơn (...) của câu hỏi
            question = re.sub(r'\(.*?\)', '', question).strip()
            # Dọn dẹp nếu còn khoảng trống thừa do xóa ngoặc tạo ra
            question = re.sub(r'\s+', ' ', question)

            answer = "N/A"
            for line in lines:
                if line.startswith('🖋️'):
                    answer = line.replace('🖋️', '').strip()
                    break
            parsed_data.append((question, answer))
    return parsed_data

def translate_data(data, target_lang):
    """Dịch nội dung câu hỏi và câu trả lời sang ngôn ngữ đích"""
    translated_data = []
    translator = GoogleTranslator(source='auto', target=target_lang)
    
    for q, a in data:
        try:
            # Chỉ dịch nếu văn bản thực sự tồn tại và không phải N/A
            q_trans = translator.translate(q) if q else q
            a_trans = translator.translate(a) if (a and a != "N/A") else a
            translated_data.append((q_trans, a_trans))
        except Exception as e:
            print(f"⚠️ Lỗi dịch dòng sang '{target_lang}': {e}")
            translated_data.append((q, a)) # Giữ nguyên văn bản gốc nếu lỗi dịch
    return translated_data

async def create_lang_group_and_send(code_id, lang_suffix, lang_name, full_data):
    """Tạo nhóm theo ngôn ngữ chỉ định và gửi nội dung vào đó"""
    group_title = f"Group {code_id} - {lang_suffix}"
    print(f"🛠️ Đang tiến hành tạo {group_title}...")
    
    bot_username = "@interview_employee_girl_bot"
    
    try:
        # 1. Gửi lệnh tạo nhóm chat
        await client(CreateChatRequest(
            title=group_title,
            users=[bot_username]
        ))
        await asyncio.sleep(1.5) # Chờ Telegram đồng bộ danh sách chat
        
        # 2. Quét danh sách cuộc hội thoại để bốc chuẩn xác ID phòng vừa tạo
        new_group_id = None
        dialogs = await client.get_dialogs(limit=5)
        for dialog in dialogs:
            if dialog.name == group_title:
                new_group_id = dialog.id
                break

        if not new_group_id:
            print(f"❌ Không tìm thấy nhóm '{group_title}' vừa tạo trên Telegram.")
            return False
            
        print(f"👑 Khởi tạo thành công {group_title} (ID: {new_group_id}). Đang nạp dữ liệu...")
        
        # 3. Biên soạn nội dung tin nhắn gửi vào nhóm tương ứng
        header = f"📋 **CLEANED REPORT ({lang_name}) - CODE: {code_id}**"
        messages_to_send = []
        current_msg = header + "\n━━━━━━━━━━━━━━━━━━━━\n\n"
        
        for q, a in full_data:
            item_text = f"❓ **Q:** {q}\n💡 **A:** {a}\n\n"
            if len(current_msg) + len(item_text) > 3500:
                messages_to_send.append(current_msg)
                current_msg = header + " (Continued)...\n━━━━━━━━━━━━━━━━━━━━\n\n" + item_text
            else:
                current_msg += item_text
                
        if current_msg:
            messages_to_send.append(current_msg)
            
        # 4. Thực hiện đẩy dữ liệu vào nhóm chat
        for msg in messages_to_send:
            await client.send_message(new_group_id, msg)
            await asyncio.sleep(0.5)
            
        print(f"🚀 Hoàn tất gửi dữ liệu vào {group_title}!")
        return True
    except Exception as e:
        print(f"❌ Thất bại khi xử lý nhóm {group_title}: {e}")
        return False

async def process_pipeline_for_code(code_id, p1_text, p2_text):
    """Quy trình tổng thể: Lọc dữ liệu -> Dịch sang 3 thứ tiếng -> Tạo 3 nhóm và phân phối dữ liệu"""
    # Bước 1: Trích xuất và lọc sạch dữ liệu thô gốc (Tiếng Anh)
    part1_cleaned = clean_and_filter_text(p1_text)
    part2_cleaned = clean_and_filter_text(p2_text)
    base_data = part1_cleaned + part2_cleaned
    
    if not base_data:
        print(f"⚠️ Không có dữ liệu hợp lệ sau khi lọc cho Code {code_id}")
        return False

    print(f"🔄 Đang xử lý dịch thuật cho Code {code_id} (Có thể mất một chút thời gian)...")
    
    # Bước 2: Biên dịch sang 3 ngôn ngữ đích
    data_vi = translate_data(base_data, 'vi')
    data_zh = translate_data(base_data, 'zh-CN')
    data_ko = translate_data(base_data, 'ko')

    # Bước 3: Khởi tạo phòng chat và gửi bài viết tuần tự cho từng ngôn ngữ
    success_vi = await create_lang_group_and_send(code_id, "VI", "TIẾNG VIỆT", data_vi)
    success_zh = await create_lang_group_and_send(code_id, "ZH", "TIẾNG TRUNG", data_zh)
    success_ko = await create_lang_group_and_send(code_id, "KO", "TIẾNG HÀN", data_ko)
    
    # Chỉ đánh dấu hoàn thành nếu cả 3 nhóm đều được tạo và nhận tin nhắn thành công
    return success_vi and success_zh and success_ko

# === 1. QUÉT TIN NHẮN CŨ ===
async def scan_old_messages():
    print("🔍 Đang tải danh sách công việc đã làm từ log...")
    processed_codes = load_processed_codes()
    print(f"ℹ️ Đã từng hoàn thành {len(processed_codes)} báo cáo trước đây.")
    
    print("🔍 Đang quét lại lịch sử tin nhắn trong kênh...")
    history_parts = {}
    
    async for message in client.iter_messages(CHANNEL_USERNAME, limit=100):
        text = message.message
        if not text:
            continue
            
        if "NEW INTERVIEW REPORT" in text:
            code_match = re.search(r'🔑 Code:\s*(\d+)', text)
            if code_match:
                code_id = code_match.group(1)
                if code_id in processed_codes:
                    continue
                if code_id not in history_parts:
                    history_parts[code_id] = {}
                history_parts[code_id]['part1'] = text

        elif "(Continued...)" in text:
            current_msg_id = message.id
            history_parts[current_msg_id] = {'part2': text}

    # Tiến hành xử lý gộp nhóm dữ liệu cũ theo quy trình mới
    for part1_code, p1_data in list(history_parts.items()):
        if isinstance(part1_code, str) and 'part1' in p1_data:
            p1_text = p1_data['part1']
            
            for k, v in list(history_parts.items()):
                if isinstance(k, int) and 'part2' in v:
                    p2_text = v['part2']
                    
                    success = await process_pipeline_for_code(part1_code, p1_text, p2_text)
                    if success:
                        save_processed_code(part1_code)
                        processed_codes.add(part1_code)
                        
                    history_parts.pop(k)
                    break
                    
    print("🏁 Hoàn thành quét tin nhắn cũ!")

# === 2. LẮNG NGHE TIN NHẮN MỚI TRỰC TUYẾN ===
@client.on(events.NewMessage(chats=CHANNEL_USERNAME))
async def handle_new_message(event):
    global pending_reports
    text = event.message.message
    if not text:
        return

    if "NEW INTERVIEW REPORT" in text:
        code_match = re.search(r'🔑 Code:\s*(\d+)', text)
        code_id = code_match.group(1) if code_match else "Unknown"
        
        processed_codes = load_processed_codes()
        if code_id in processed_codes:
            print(f"⚠️ Code {code_id} đã có trong log, bỏ qua.")
            return

        pending_reports[code_id] = {'code': code_id, 'part1_text': text}
        print(f"-> Nhận Phần 1 MỚI (Code: {code_id}). Đang đợi Phần 2...")
        return

    if "(Continued...)" in text:
        if pending_reports:
            code_id = list(pending_reports.keys())[-1] 
            saved_report = pending_reports.pop(code_id)
            
            success = await process_pipeline_for_code(saved_report['code'], saved_report['part1_text'], text)
            if success:
                save_processed_code(saved_report['code'])

# Khởi chạy hệ thống
async def main():
    await client.start(phone=PHONE_NUMBER)
    print("🤖 Tài khoản cá nhân đã kết nối thành công!")
    await scan_old_messages()
    print("📢 Bắt đầu lắng nghe tin nhắn mới trực tuyến...")
    await client.run_until_disconnected()

if __name__ == '__main__':
    asyncio.run(main())