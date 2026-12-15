import pygame
import threading
from openai import OpenAI
from npc_prompts import npc_prompts


pygame.init()
pygame.font.init()


scene = {
    "bg": "assets/npc_room_bg.png",
    "npcs": [],
    "enter": None,
    "update": None,
    "handle_event": None
}



OPENAI_API_KEY = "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"
MODEL_NAME = "gpt-4o"
client = OpenAI(api_key=OPENAI_API_KEY)
font = pygame.font.Font("C:/Windows/Fonts/msyh.ttc", 24)
input_box_rect = pygame.Rect(60, 580, 900, 40)
dialogue_histories = {}
conversation_history = []
input_text = ""
input_active = False
cursor_visible = True
scroll_offset = 0
max_scroll = 0
prev_max_scroll = 0
cursor_counter = 0
switch_to_scene_callback = None
back_rect = pygame.Rect(20, 20, 200, 50)

def draw_button(screen, rect, text, font, *,
                bg=(210, 210, 220), fg=(0, 0, 0),
                hover_bg=None, border=(60, 60, 60),
                radius=10, border_width=2):
    mouse_pos = pygame.mouse.get_pos()
    is_hover = rect.collidepoint(mouse_pos)
    color = hover_bg if (hover_bg is not None and is_hover) else bg
    pygame.draw.rect(screen, color, rect, border_radius=radius)
    pygame.draw.rect(screen, border, rect, width=border_width, border_radius=radius)
    txt = font.render(text, True, fg)
    screen.blit(txt, txt.get_rect(center=rect.center))

def draw_round_input(screen, rect, *,
                     fill=(255, 255, 255), border=(200, 200, 200),
                     radius=10, border_width=2):
    pygame.draw.rect(screen, fill, rect, border_radius=radius)
    pygame.draw.rect(screen, border, rect, width=border_width, border_radius=radius)

def enter(callback):
    global dialogue_histories, input_text, conversation_history
    global input_active, cursor_visible, cursor_counter, switch_to_scene_callback, font
    switch_to_scene_callback = callback
    input_text = ""
    input_active = False
    cursor_visible = True
    cursor_counter = 0
    conversation_history.clear()
    if not pygame.font.get_init():
        pygame.font.init()
    font = pygame.font.Font("C:/Windows/Fonts/msyh.ttc", 24)
    for npc in scene["npcs"]:
        if npc["npc_name"] not in dialogue_histories:
            dialogue_histories[npc["npc_name"]] = []

scene["enter"] = enter



def chat_with_openai(player_input, npc_data, history):
    messages = []
    system_content = (
        f"{npc_prompts[npc_data['npc_name']]}\n"
        f"You are {npc_data['npc_display_name']}.")
    messages.append({"role": "system", "content": system_content})
    for turn in history:
        if turn["speaker"] == "player":
            messages.append({"role": "user", "content": turn["text"]})
        else:
            messages.append({"role": "assistant", "content": turn["text"]})
    messages.append({"role": "user", "content": player_input})
    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=messages
        )
        return response.choices[0].message.content
    except Exception as e:
        return "[Error] " + str(e)

def draw_text_wrapped(surface, text, pos, font, color, max_width):
    words = text.split(' ')
    lines = []
    while len(words) > 0:
        line_words = []
        while len(words) > 0:
            line_words.append(words.pop(0))
            fw, _ = font.size(' '.join(line_words + words[:1]))
            if fw > max_width:
                break
        lines.append(' '.join(line_words))
    y_offset = 0
    for line in lines:
        txt = font.render(line, True, color)
        surface.blit(txt, (pos[0], pos[1] + y_offset))
        y_offset += font.get_height() + 5
    return y_offset

def update(screen):
    global current_height, current_width
    global scroll_offset, max_scroll, prev_max_scroll
    global cursor_counter, cursor_visible

    current_width, current_height = screen.get_size()
    screen.blit(pygame.transform.scale(pygame.image.load(scene["bg"]), (current_width, current_height)), (0, 0))

    npc_width = int(current_width * 0.12)
    npc_height = int(current_height * 0.45)
    spacing = npc_width + 40
    offset_x = 150
    floor_y = current_height - 100

    for idx, npc in enumerate(scene["npcs"]):
        npc_img = pygame.image.load(npc["npc"]).convert_alpha()
        npc_img = pygame.transform.scale(npc_img, (npc_width, npc_height))
        x = offset_x + idx * spacing
        y = floor_y - npc_height
        screen.blit(npc_img, (x, y))
        npc["rect"] = pygame.Rect(x, y, npc_width, npc_height)

    draw_button(
        screen, back_rect, "Back to Hall", font,
        bg=(210, 210, 230), hover_bg=(230, 230, 245), fg=(0, 0, 0)
    )

    # ===== 群组对话窗口：白色圆角半透明 =====
    window_w = current_width
    window_h = 200
    window_y = current_height - window_h - 60

    window_surface = pygame.Surface((window_w, window_h), pygame.SRCALPHA)
    pygame.draw.rect(window_surface, (255, 255, 255, 200), window_surface.get_rect(), border_radius=12)
    pygame.draw.rect(window_surface, (90, 90, 90), window_surface.get_rect(), 2, border_radius=12)

    # 1) 把所有文本画在一张“内容面板”上 —— 此处不使用 scroll_offset
    margin = 20
    usable_w = window_w - 2 * margin
    player_color = (20, 20, 20)
    npc_color = (80, 40, 40)

    # 先走一遍量总高度
    tmp = pygame.Surface((1, 1))
    total_h = 0
    for item in conversation_history:
        color = player_color if item["speaker"] in ("player", "You") else npc_color
        total_h += draw_text_wrapped(tmp,
                                     f"{('You' if item['speaker'] == 'player' else item['speaker'])}: {item['text']}",
                                     (0, 0), font, color, usable_w)

    content_height = total_h + margin * 2  # 上下各留 margin
    content_surface = pygame.Surface((window_w, max(content_height, 1)), pygame.SRCALPHA)

    # 真正绘制（顶部从 margin 开始）
    y = margin
    for item in conversation_history:
        color = player_color if item["speaker"] in ("player", "You") else npc_color
        h = draw_text_wrapped(
            content_surface,
            f"{('You' if item['speaker'] == 'player' else item['speaker'])}: {item['text']}",
            (margin, y),
            font,
            color,
            usable_w
        )
        y += h

    # 2) 计算滚动范围（内容超出窗口的部分）
    max_scroll = max(0, content_height - window_h)

    # 若上一帧正好在底部，新内容到来后继续贴底
    if -scroll_offset == prev_max_scroll:
        scroll_offset = -max_scroll
    prev_max_scroll = max_scroll

    # 3) 根据 scroll_offset 裁剪显示（注意：scroll_offset ∈ [-max_scroll, 0]）
    view_top = int(-scroll_offset)  # 0..max_scroll
    view_rect = pygame.Rect(0, view_top, window_w, window_h)
    window_surface.blit(content_surface, (0, 0), area=view_rect)

    # 4) 右侧滚动条（指示）
    if max_scroll > 0:
        bar_w = 6
        rail = pygame.Rect(window_w - bar_w - 8, 8, bar_w, window_h - 16)
        pygame.draw.rect(window_surface, (210, 210, 210), rail, border_radius=3)

        ratio = window_h / content_height
        knob_h = max(24, int(rail.height * ratio))
        t = view_top / max_scroll  # 0..1
        knob_y = rail.y + int((rail.height - knob_h) * t)
        knob = pygame.Rect(rail.x, knob_y, bar_w, knob_h)
        pygame.draw.rect(window_surface, (140, 140, 140), knob, border_radius=3)

    # 5) 贴到屏幕
    screen.blit(window_surface, (0, window_y))

    input_box_rect.y = current_height - 50
    input_box_rect.width = current_width - 120

    # 圆角输入框 + 轻边框
    draw_round_input(screen, input_box_rect, fill=(255, 255, 255), border=(200, 200, 200), radius=10, border_width=2)

    # 文本
    input_surf = font.render(input_text, True, (0, 0, 0))
    screen.blit(input_surf, (input_box_rect.x + 10, input_box_rect.y + 8))

    cursor_counter += 1
    if cursor_counter >= 30:
        cursor_counter = 0
        cursor_visible = not cursor_visible
    if input_active and cursor_visible:
        cursor_x = input_box_rect.x + 10 + input_surf.get_width() + 2
        cursor_y = input_box_rect.y + 8
        cursor_height = font.get_height()
        pygame.draw.line(screen, (0, 0, 0), (cursor_x, cursor_y), (cursor_x, cursor_y + cursor_height), 2)



scene["update"] = update

def handle_event(event):
    global input_active, input_text

    if event.type == pygame.MOUSEBUTTONDOWN:
        if back_rect.collidepoint(event.pos):
            if switch_to_scene_callback:
                switch_to_scene_callback()
        elif input_box_rect.collidepoint(event.pos):
            input_active = True
        else:
            input_active = False

    elif event.type == pygame.KEYDOWN:
        if input_active:
            if event.key == pygame.K_BACKSPACE:
                input_text = input_text[:-1]
            elif event.key == pygame.K_RETURN:
                if input_text.strip():
                    player_input = input_text.strip()
                    conversation_history.append({"speaker": "player", "text": player_input})
                    input_text = ""

                    def npc_sequence_reply():
                        context = conversation_history.copy()
                        for idx, npc in enumerate(scene["npcs"]):
                            if idx == 0:
                                # 第一个 NPC 回复玩家的问题
                                response = chat_with_openai(player_input, npc, context)
                            else:
                                # 后续 NPC 回复前一个 NPC 的话
                                prev_npc = scene["npcs"][idx - 1]
                                last_reply = context[-1]["text"]
                                prompt = f'{prev_npc["npc_display_name"]} said: "{last_reply}"\nWhat do you think?'
                                response = chat_with_openai(prompt, npc, context)

                            npc_speaker = npc["npc_display_name"]
                            reply_entry = {"speaker": npc_speaker, "text": response}
                            context.append(reply_entry)
                            conversation_history.append(reply_entry)
                            pygame.time.wait(300)  # 小停顿模拟对话节奏（可选）

                    threading.Thread(target=npc_sequence_reply).start()
            else:
                if event.unicode.isprintable():
                    input_text += event.unicode
    elif event.type == pygame.MOUSEWHEEL:
        global scroll_offset, max_scroll
        scroll_offset += event.y * 30  # 每次滚动移动 30 像素
        scroll_offset = max(min(scroll_offset, 0), -max_scroll)  # 限制滚动范围

scene["handle_event"] = handle_event