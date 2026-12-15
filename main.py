# -*- coding: utf-8 -*-
import pygame
import sys
import os, json, datetime

sys.stdout.reconfigure(encoding='utf-8')
from openai import OpenAI
import threading


from npc_prompts import npc_prompts, NPCDialogueManager
manager = NPCDialogueManager(npc_prompts, mode="free")
from scene1 import scene as scene1
from hall import scene as hall
from room import scene as room
from npc_room import scene as npc_room
from difflib import SequenceMatcher



OPENAI_API_KEY = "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"
MODEL_NAME = "gpt-4o"

client = OpenAI(api_key=OPENAI_API_KEY)
LOG_DIR = "logs"
os.makedirs(LOG_DIR, exist_ok=True)
SESSION_STAMP = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
TXT_LOG = os.path.join(LOG_DIR, f"dialogue-{SESSION_STAMP}.txt")
JSON_LOG = os.path.join(LOG_DIR, f"dialogue-{SESSION_STAMP}.json")

# 全局聚合（按 NPC 存历史）
all_dialogues = {}  # { npc_name: [ {"player": "...", "npc": "...", "ts": "..."} ] }

WIDTH, HEIGHT = 1000, 600
WHITE, BLACK, GRAY = (255, 255, 255), (0, 0, 0), (200, 200, 200)

pygame.init()
pygame.mixer.init()
pygame.mixer.music.load("assets/bgm1.mp3")
pygame.mixer.music.set_volume(0.5)
pygame.mixer.music.play(-1)
turn_finish_time = None
turn_displaying = False

screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.RESIZABLE)
pygame.display.set_caption("game")
font = pygame.font.Font("C:/Windows/Fonts/msyh.ttc", 24)
clock = pygame.time.Clock()

scenes = [scene1, hall, room, npc_room]
current_scene_index = 0
current_scene = scenes[current_scene_index]
current_npc_index = 0
input_text = ""
dialogue_histories = {}
current_turn = {"player": "", "npc": ""}
show_history = False
history_scroll = 0
history_content_height = 0

input_active = False
cursor_visible = True
cursor_counter = 0

crime_scene_image = pygame.image.load("assets/crime_scene.png")
show_crime_scene = False

group_select_mode = False
selected_npcs = []

current_text = ""
target_text = ""
last_char_time = 0
char_interval = 30
hold_until = 0

show_help_popup = False
help_page = 0

help_scroll = 0
help_max_scroll = 0
# —— 全局：即兴记忆（可选）
npc_story_memory = {}
npc_story_memory_lock = threading.Lock()
EXPAND_STORY_ON_MINE = True

help_texts = [
    [
    "    ",
    "Tips:",
    "     Try to talk more with everyone.",
    "     Ask them what they have been doing.",
    "         ",
     "      **A little help keeps the challenge alive",


     ],
    [
        "                    List of items in each room",
        "Master's Room:",
        "- Sleeping pills",
        "- Bedside lamp",
        "- Newspaper",
        "- Fountain pen",
        "- Glasses case",
        "- Painting",
        "---------------------------------------",
        "Secretary's Room:",
        "- Mini ice maker",
        "- Folder",
        "- Coffee cup",
        "- Handbag",
        "- Makeup mirror",
        "- Laptop",
        "---------------------------------------",
        "Butler's Room:",
        "- Alarm clock",
        "- Neatly kept notebook",
        "- Keychain",
        "- Folding umbrella",
        "- Desk calendar",
        "- Old handkerchief",
        "---------------------------------------",
        "Chef's Room:",
        "- Cookbooks",
        "- Magazines",
        "- Apron",
        "- Recipe notes",
        "- Peeler",
        "- Spice jars",
        "---------------------------------------",
        "Doctor's Room:",
        "- Stethoscope",
        "- Medical books",
        "- Prescription pad",
        "- Glasses",
        "- Notebook",
        "- Medicine box",
        "---------------------------------------",
        "Guest's Room:",
        "- Suitcase",
        "- Torn envelope",
        "- Coat",
        "- Books",
        "- Photo album",
        "- Fruit basket",
    ],
[
    "    ",

    "     According to the CCTV, ",
    "     in the afternoon ",
    "     the Butler was cleaning on the same floor as the  ",
    "     Master's Room. "

     ],
[
    "    ",

    "     According to the CCTV in the living room, ",
    "     in the afternoon ",
    "     Only the master and the guest were sitting on ",
    "     the sofa drinking tea",

     ],
[
    "    ",

    "     Based on the background investigation, ",
    "     Master and partner have some conflicts",
    "     in the company's interest."
     ],
[
    "    ",

    "     The police discovered that ",
    "     the partner and the secretary had a large-scale ",
    "     financial transaction ",
    "     a month ago."
     ]
]
current_more_button = None
current_close_button = None


world_events = []  # [{'type','who','target','time','place','note','source','confidence','status'}]
world_events_lock = threading.Lock()

# 参与者别名（中英都能命中）
NPC_ALIASES = {
    "butler": ["butler","管家"],
    "chef": ["chef","厨师"],
    "secretary": ["secretary","秘书"],
    "partner": ["partner","客人","合伙人","生意伙伴","guest"],
    "doctor": ["doctor","医生"],
}

ALLOWED_NPCS = list(NPC_ALIASES.keys())
ALLOWED_SET = set(ALLOWED_NPCS)

from collections import Counter
import math, statistics, json, os, datetime, threading


_metrics_lock = threading.Lock()
story_metrics = {
    "open_questions": 0,
    "completions": 0,
}

def mark_open_question(triggered: bool, completed: bool):
    with _metrics_lock:
        if triggered:
            story_metrics["open_questions"] += 1
            if completed:
                story_metrics["completions"] += 1

def _event_key(ev):
    return (
        ev.get("type") or "",
        ev.get("who") or "",
        ev.get("target") or "",
        ev.get("time") or "",
        ev.get("place") or "",
    )

def compute_story_metrics(world_events: list):
    """
    返回一个 dict，包含：
    - completion_rate
    - consistency
    - diversity_index
    - avg_confidence
    - redundancy
    - totals
    """
    with world_events_lock:
        events = list(world_events)

    totals = {"events": len(events), "unique_keys": 0}
    if not events:
        # 没有事件时，给出空结果
        base = {
            "completion_rate": 0.0,
            "consistency": 0.0,
            "diversity_index": 0.0,
            "avg_confidence": 0.0,
            "redundancy": 0.0,
            "totals": totals,
        }

        with _metrics_lock:
            oq = story_metrics["open_questions"]
            cp = story_metrics["completions"]
        base["totals"].update({"open_questions": oq, "completions": cp})
        return base


    with _metrics_lock:
        open_q = story_metrics["open_questions"] or len(events)
        completions = story_metrics["completions"] or len(events)
    completion_rate = 0.0 if open_q == 0 else completions / open_q

    key_sources = {}
    for ev in events:
        k = _event_key(ev)
        srcs = set(str(s).strip() for s in (ev.get("source") or "").split(",") if s)
        key_sources.setdefault(k, set()).update(srcs)
    totals["unique_keys"] = len(key_sources)
    confirmed = sum(1 for s in key_sources.values() if len(s) >= 2)
    consistency = 0.0 if not key_sources else confirmed / len(key_sources)


    type_counts = Counter((ev.get("type") or "event").lower() for ev in events)
    n = sum(type_counts.values())
    entropy = -sum((c/n) * math.log((c/n)+1e-12, 2) for c in type_counts.values())

    max_entropy = math.log(max(len(type_counts), 1), 2)
    diversity_index = 0.0 if max_entropy <= 0 else entropy / max_entropy


    confidences = [float(ev.get("confidence", 0.0)) for ev in events if ev.get("confidence") is not None]
    avg_conf = statistics.fmean(confidences) if confidences else 0.0


    redundancy = 0.0 if n == 0 else max(0.0, (n - len(key_sources)) / n)

    result = {
        "completion_rate": round(completion_rate, 3),
        "consistency": round(consistency, 3),
        "diversity_index": round(diversity_index, 3),
        "avg_confidence": round(avg_conf, 3),
        "redundancy": round(redundancy, 3),
        "totals": {**totals, "type_breakdown": type_counts.most_common(), "open_questions": open_q, "completions": completions},
    }
    return result

def export_story_metrics(path=None):
    """导出指标到 logs/story-metrics-*.json"""
    base_dir = os.path.abspath(os.path.dirname(__file__))
    log_dir = os.path.join(base_dir, "logs")
    os.makedirs(log_dir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    path = path or os.path.join(log_dir, f"story-metrics-{stamp}.json")
    data = compute_story_metrics(world_events)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("[METRICS] exported:", path)
    return path


def log_turn(npc_name: str, player: str, npc_reply: str):
    """把一轮对话同时写入 TXT 和 JSON（追加式）"""
    ts = datetime.datetime.now().strftime("%H:%M:%S")
    # 1) 内存聚合
    all_dialogues.setdefault(npc_name, []).append(
        {"player": player, "npc": npc_reply, "ts": ts}
    )
    # 2) 追加到 TXT（便于肉眼查看）
    with open(TXT_LOG, "a", encoding="utf-8") as f:
        f.write(f"[{ts}] NPC={npc_name}\nYou: {player}\n{npc_name}: {npc_reply}\n\n")
    # 3) 覆盖写 JSON（保持结构化）
    with open(JSON_LOG, "w", encoding="utf-8") as f:
        json.dump(all_dialogues, f, ensure_ascii=False, indent=2)

def export_dialogues_manual(path_txt=None, path_json=None):
    """手动导出一份快照（比如按键触发）"""
    path_txt = path_txt or os.path.join(LOG_DIR, "dialogue-latest.txt")
    path_json = path_json or os.path.join(LOG_DIR, "dialogue-latest.json")
    # TXT
    with open(path_txt, "w", encoding="utf-8") as f:
        for npc_name, turns in all_dialogues.items():
            f.write(f"=== {npc_name} ===\n")
            for t in turns:
                f.write(f"[{t['ts']}] You: {t['player']}\n{npc_name}: {t['npc']}\n")
            f.write("\n")
    # JSON
    with open(path_json, "w", encoding="utf-8") as f:
        json.dump(all_dialogues, f, ensure_ascii=False, indent=2)

def _normalize_npc_name(text: str):
    t = text.lower()
    for key, aliases in NPC_ALIASES.items():
        if any(a in t for a in aliases):
            return key
    return t.strip()

def add_memory(npc_key: str, lines: list[str]):
    if not lines:
        return
    with npc_story_memory_lock:
        mem = npc_story_memory.setdefault(npc_key, [])
        for ln in lines:
            if ln and ln not in mem:
                mem.append(ln)

def get_npc_memory(npc_key: str, limit: int = 8):
    with npc_story_memory_lock:
        return (npc_story_memory.get(npc_key) or [])[:limit]


def ai_expand_event(seed_event: dict):
    """
    输入一条“种子事件”（如 {'type':'meet','who':'butler','target':'chef','time':'afternoon'}）
    → 让模型扩写为：更多细节事件 + 为相关NPC写入“私有记忆”
    → 统统落地到 world_events / npc_story_memory。
    """
    try:
        who = seed_event.get("who"); target = seed_event.get("target")
        when = seed_event.get("time") or "today"

        # 给模型一点上下文，避免与现有事实冲突
        world_notes_for_w = get_world_notes_for(who) if who else []
        world_notes_for_t = get_world_notes_for(target) if target else []
        context = (world_notes_for_w + world_notes_for_t)[:16]

        sys = (
            "You are a narrative world builder. Expand a seed social event into a small believable micro-story "
            "that fits existing facts (avoid contradictions). RETURN ONLY JSON with keys: "
            '"events" (array of structured events), "memories" (object keyed by npc, array of short first-person lines). '
            "Max 4 events. Allowed event types: visit, meet, call, deliver, errand, exchange."
        )
        user = (
            f"Seed event: {seed_event}. Existing world notes for involved NPCs: {context}. "
            "Invent brief details (reason/place/item), maybe add a follow-up (e.g., deliver to secretary), "
            "but don't reveal hidden truths unless already implied. JSON shape:\n"
            '{\n  "events":[{"type":"meet","who":"butler","target":"chef","time":"afternoon","place":"kitchen door","note":"asked about sauce","confidence":0.7}],\n'
            '  "memories":{"butler":["I asked the chef about the sauce by the kitchen door."],"chef":["The butler checked on the sauce briefly."]}\n}'
        )

        messages = [{"role":"system","content":sys},
                    {"role":"user","content":user}]
        resp = client.chat.completions.create(model=MODEL_NAME, messages=messages, temperature=0.9)
        raw = resp.choices[0].message.content.strip()

        # 宽容解析
        import re, json as _json
        def _parse_loose(s: str):
            s = s.strip()
            s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.I)
            s = re.sub(r"\s*```$", "", s)
            m = re.search(r"\{.*\}", s, flags=re.S)
            if m: s = m.group(0)
            s = s.replace("“", "\"").replace("”", "\"").replace("’", "'")
            try:
                return _json.loads(s)
            except Exception:
                return None

        data = _parse_loose(raw)
        if not isinstance(data, dict):
            return

        evs = data.get("events") or []
        mems = data.get("memories") or {}

        if evs:
            record_world_events(evs, seed_event.get("who") or "system")

        for npc_key, lines in mems.items():
            add_memory(npc_key, lines if isinstance(lines, list) else [str(lines)])

    except Exception as e:
        print("[ai_expand_event] failed:", e)



def record_world_events(events_to_add, source_npc):
    """把模型即兴的事件写入世界日志：同类事件会合并并提升可信度。"""
    if not events_to_add:
        return
    with world_events_lock:
        for ev in events_to_add:
            # 只保留关键信息
            ev = {k: ev.get(k) for k in ["type","who","target","time","place","note","confidence","status"] if isinstance(ev, dict)}
            ev["source"] = source_npc
            ev["type"] = (ev.get("type") or "event").lower()
            ev["who"] = _normalize_npc_name(ev.get("who",""))
            ev["target"] = _normalize_npc_name(ev.get("target",""))
            ev["time"] = (ev.get("time") or "").lower()
            ev["place"] = (ev.get("place") or "").lower()
            ev["note"] = (ev.get("note") or "").strip()
            ev["status"] = (ev.get("status") or "rumor").lower()
            ev["confidence"] = float(ev.get("confidence") or 0.6)

            # 合并：type+who+target+time+place 相同视为同一事件
            same = None
            for old in world_events:
                if (old.get("type")==ev["type"] and old.get("who")==ev["who"] and
                    old.get("target")==ev["target"] and old.get("time")==ev["time"] and
                    old.get("place")==ev["place"]):
                    same = old
                    break
            if same:
                # 第二个来源确认 → 提升可信度，状态从 rumor 升为 noted
                same["confidence"] = min(0.99, max(same.get("confidence",0.6), ev["confidence"], 0.75))
                same["status"] = "noted"
                # 把备注合并一下
                if ev["note"] and ev["note"] not in (same.get("note") or ""):
                    same["note"] = (same.get("note","") + " " + ev["note"]).strip()
                # 追加来源
                same["source"] = (same.get("source","") + "," + source_npc).strip(",")
            else:
                world_events.append(ev)

def get_world_notes_for(npc_key):
    """把与该 NPC 相关的事件 + 该NPC的私有记忆，转成可读上下文。"""
    with world_events_lock:
        events = list(world_events)

    notes = []
    for ev in events:
        if ev.get("who")==npc_key or ev.get("target")==npc_key:
            who = ev.get("who") or "someone"
            target = ev.get("target") or ""
            when = ev.get("time") or "unknown time"
            place = (" at " + ev["place"]) if ev.get("place") else ""
            if ev["type"] in ("visit","meet"):
                if ev["who"]==npc_key:
                    notes.append(f"{who} visited/met {target} in the {when}{place}.")
                elif ev["target"]==npc_key:
                    notes.append(f"{target} visited/met {who} in the {when}{place}.")
            else:
                note = (" " + ev["note"]) if ev.get("note") else ""
                notes.append(f"{who} {ev['type']} {target} in the {when}{place}.{note}")

    mem = get_npc_memory(npc_key)
    notes.extend([f"[MEM] {m}" for m in mem])
    return notes[:12]


def _detect_other_npc(text: str):
    """
    从一段中文/英文文本里，粗略识别文中提到的另一位 NPC（返回其 key，如 'chef'）。
    利用已存在的 NPC_ALIASES。
    """
    t = (text or "").lower()
    for key, aliases in NPC_ALIASES.items():
        for a in aliases:
            if a and a in t:
                return key
    return None

def opportunistic_event_miner(npc_name: str, player_input: str, reply_text: str):
    """
    机会式“事件挖掘器”：这一轮问答里如果出现‘见过/聊过/拜访/来了’等词，
    先落一条低置信度的“种子事件”，再让 AI 自动扩写成更完整的小剧情。
    """
    t = f"{player_input} {reply_text}".lower()

    VERBS_MEET = ["talk", "spoke", "speak", "met", "meet", "聊", "见", "碰到"]
    VERBS_VISIT = ["visit", "visited", "came by", "找", "拜访", "来过"]

    other = _detect_other_npc(t)
    if not other or other == npc_name:
        return
    if other not in ALLOWED_SET:
        return

    when = "afternoon" if ("afternoon" in t or "下午" in t) else ("evening" if ("evening" in t or "晚上" in t) else "")
    if any(v in t for v in VERBS_MEET):
        ev_type = "meet"
    elif any(v in t for v in VERBS_VISIT):
        ev_type = "visit"
    else:
        return

    seed = {
        "type": ev_type, "who": npc_name, "target": other,
        "time": when, "place": "", "note": "", "confidence": 0.55, "status": "rumor"
    }
    try:
        record_world_events([seed], npc_name)
        if EXPAND_STORY_ON_MINE:
            ai_expand_event(seed)
    except Exception as e:
        print("[miner] record/expand failed:", e)


def align_with_world(npc_name: str, player_input: str):
    """
    如果已存在“NPC A ↔ NPC B”的互动事件或记忆：
    - 优先从该 NPC 的私有记忆里找涉及对方的句子，直接用“细节化回答”；
    - 否则根据事件可信度，给出“明确/模糊承认”的统一口径。
    命中返回字符串；未命中返回 None。
    """
    other = _detect_other_npc(player_input)
    if not other:
        return None

    with world_events_lock:
        hits = [ev for ev in world_events
                if (ev.get("who")==npc_name and ev.get("target")==other)
                or (ev.get("who")==other and ev.get("target")==npc_name)]

    # 私有记忆里找与对方相关的句子（更具体）
    mems = get_npc_memory(npc_name)
    mem_hit = None
    for m in mems:
        if any(alias in m.lower() for alias in NPC_ALIASES.get(other, [other])):
            mem_hit = m; break

    if not hits and not mem_hit:
        return None

    # 事件→统一口径基础信息
    when, conf, place_note = "earlier", 0.6, ""
    if hits:
        ev = sorted(hits, key=lambda e: float(e.get("confidence") or 0), reverse=True)[0]
        when = ev.get("time") or when
        conf = float(ev.get("confidence") or 0.6)
        if ev.get("place"):
            place_note += f" near {ev['place']}"
        if ev.get("note"):
            place_note += f" ({ev['note']})"

    if mem_hit:
        # 用记忆句子做“细节回答”
        return mem_hit

    # 没有记忆就用通用口径（按可信度强弱）
    if conf >= 0.8:
        return f"Yes, we spoke briefly in the {when}{place_note}."
    elif conf >= 0.6:
        return f"I recall a brief exchange in the {when}{place_note}."
    else:
        return f"Maybe just a quick word in passing in the {when}{place_note}."



def is_repeated_question(player_input, dialogue_history, threshold=0.75):
    player_input = player_input.lower()
    for turn in dialogue_history[-5:]:  # 只检查最近5轮
        past_input = turn["player"].lower()
        similarity = SequenceMatcher(None, player_input, past_input).ratio()
        if similarity >= threshold:
            return True
    return False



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

def _sanitize_events(evs):

    cleaned = []
    for ev in evs or []:
        if not isinstance(ev, dict):
            continue
        who = (ev.get("who") or "").lower()
        tgt = (ev.get("target") or "").lower()
        if who in ALLOWED_SET and tgt in ALLOWED_SET:
            cleaned.append(ev)

    return cleaned



def chat_with_openai(player_input, npc_data, dialogue_history):
    npc_name = npc_data["npc_name"]

    prelude = ""
    if npc_name == "secretary" and hasattr(manager, "maybe_proactive_lie"):
        try:
            line, claim_ev = manager.maybe_proactive_lie(npc_name, player_input, dialogue_history)
            if line:
                prelude = line.strip()
                if claim_ev:
                    record_world_events([claim_ev], npc_name)
        except Exception as e:
            print("[maybe_proactive_lie] skipped:", e)

    aligned = align_with_world(npc_name, player_input)

    if aligned:
        opportunistic_event_miner(npc_name, player_input, aligned)
        return aligned
    resp_rule = manager.get_response(npc_name, player_input)


    if ("Alright... I did it" in resp_rule) or ("I did it" in resp_rule):
        return resp_rule

    if resp_rule != "__OPEN__":
        out = resp_rule
        if prelude:
            out = (prelude + " " + out).strip()
        opportunistic_event_miner(npc_name, player_input, out)
        return out


    prof = npc_prompts.get(npc_name, {}).get("emotion_profile", {})
    sim_threshold = prof.get("repeat_sim_threshold", 0.75)
    impatience_at = prof.get("impatience_level1", 3)
    hard_refuse_at = prof.get("hard_refuse_at", 999)

    from difflib import SequenceMatcher
    def is_repeated_local(q, history, thr):
        q = q.lower()
        for turn in history[-5:]:
            past = turn["player"].lower()
            if SequenceMatcher(None, q, past).ratio() >= thr:
                return True
        return False

    repeated = is_repeated_local(player_input, dialogue_history, sim_threshold)
    if "repeat_count" not in npc_data:
        npc_data["repeat_count"] = 0
    npc_data["repeat_count"] = npc_data["repeat_count"] + 1 if repeated else max(0, npc_data["repeat_count"] - 1)

    if npc_data["repeat_count"] >= hard_refuse_at:
        refuse_line = npc_prompts.get(npc_name, {}).get("refuse_line")
        if not refuse_line:
            fallback = {
                "butler":   "Sir, I have told you everything I know.",
                "chef":     "Enough. I'm not answering that again.",
                "secretary":"I'm done talking about this.",
                "partner":  "We're repeating ourselves. No further comment.",
                "doctor":   "Please don't ask the same question again."
            }
            refuse_line = fallback.get(npc_name, "I won't answer this anymore.")
        return refuse_line

    mood = "very_impatient" if npc_data["repeat_count"] >= impatience_at else ("impatient" if npc_data["repeat_count"] > 0 else "neutral")
    tone_instruction = {
        "neutral": "Respond normally and politely.",
        "impatient": "You are getting impatient. Be curt, hint the user already asked this.",
        "very_impatient": "You are very impatient. Be blunt and terse; say this was already asked and push them to move on."
    }


    world_notes = get_world_notes_for(npc_name)

    allowed_hint = (
        f"Allowed named NPCs (use ONLY these keys for who/target): {ALLOWED_NPCS}. "
        "DO NOT invent new named characters. "
        "If someone else is needed, refer to them generically as 'a staff member' or 'a worker', "
        "and DO NOT create events for unnamed extras."
    )

    system_content = (
            f"You are {npc_data['npc_display_name']}.\n"
            f"{npc_prompts[npc_name]}\n"
            f"Current mood: '{mood}'. Tone guideline: {tone_instruction[mood]}\n"
            "Stay in character. Never break character. Reply in 1-2 short sentences.\n"
            "When the user's question is not predefined, you MUST improvise a small realistic activity "
            "(meeting, errand, phone call, delivery) that fits the character. "
            "Do NOT answer 'nobody' or 'nothing'. Always invent a plausible detail consistent with world notes.\n"
            + allowed_hint + "\n"
                             f"WORLD NOTES (may or may not involve you): {world_notes}\n"
                             'Return ONLY compact JSON like: {"reply":"...","events":[{...}]}. '
                             "Each event has: type (visit|meet|call|deliver|errand|exchange), who, target, time, place, note, confidence.\n"
    )

    messages = [{"role": "system", "content": system_content}]
    for turn in dialogue_history[-6:]:
        messages.append({"role": "user", "content": turn["player"]})
        messages.append({"role": "assistant", "content": turn["npc"]})
    messages.append({"role": "user", "content": player_input})

    try:
        resp = client.chat.completions.create(model=MODEL_NAME, messages=messages, temperature=0.9)
        raw = resp.choices[0].message.content.strip()
    except Exception as e:
        return "[Error] " + str(e)


    import json, re

    def parse_json_loose(s: str):

        s = s.strip()
        s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.I)
        s = re.sub(r"\s*```$", "", s)


        m = re.search(r"\{.*\}", s, flags=re.S)
        if m:
            s = m.group(0)


        s = s.replace("“", "\"").replace("”", "\"").replace("’", "'")


        try:
            return json.loads(s)
        except Exception:
            return None



    data = parse_json_loose(raw)
    if data is None:

        reply_text = raw
        events = []
    else:
        reply_text = data.get("reply") or ""
        events = data.get("events") or []

    mark_open_question(triggered=True, completed=bool(events))


    events = _sanitize_events(events)
    if events:
        record_world_events(events, npc_name)


    if events:
        record_world_events(events, npc_name)

    final_reply = reply_text or "I handled a few small tasks around the house."
    if prelude:
        final_reply = (prelude + " " + final_reply).strip()
    opportunistic_event_miner(npc_name, player_input, final_reply)
    return final_reply


def fade_transition(message="Switching...", duration=800):
    current_width, current_height = pygame.display.get_surface().get_size()
    fade_surface = pygame.Surface((current_width, current_height))
    fade_surface.fill((0, 0, 0))
    fade_surface.set_alpha(220)
    text = font.render(message, True, WHITE)
    text_rect = text.get_rect(center=(current_width // 2, current_height // 2))
    start_time = pygame.time.get_ticks()
    while pygame.time.get_ticks() - start_time < duration:
        screen.blit(fade_surface, (0, 0))
        screen.blit(text, text_rect)
        pygame.display.flip()
        clock.tick(60)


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

def draw_elevated_panel(screen, rect, *,
                        fill=(245, 245, 245), border=(80, 80, 80),
                        radius=16, border_width=3, dim_bg=True):

    if dim_bg:
        overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 120))  # 半透明黑幕
        screen.blit(overlay, (0, 0))
    pygame.draw.rect(screen, fill, rect, border_radius=radius)
    pygame.draw.rect(screen, border, rect, width=border_width, border_radius=radius)

def draw_speech_bubble(screen, text, pos, font,
                       bg=(240, 240, 240), fg=(0, 0, 0),
                       border=(180, 180, 180), padding=10, radius=8):

    txt_surf = font.render(text, True, fg)
    txt_rect = txt_surf.get_rect()
    bubble_rect = pygame.Rect(pos[0], pos[1],
                              txt_rect.width + padding*2,
                              txt_rect.height + padding*2)
    pygame.draw.rect(screen, bg, bubble_rect, border_radius=radius)
    pygame.draw.rect(screen, border, bubble_rect, width=2, border_radius=radius)
    screen.blit(txt_surf, (bubble_rect.x + padding, bubble_rect.y + padding))
    return bubble_rect

def draw_glow_outline(screen, rect, color=(80, 220, 120), radius=12, width=3, glow=8):

    pygame.draw.rect(screen, color, rect, width=width, border_radius=radius)

    glow_surf = pygame.Surface((rect.width + glow*2, rect.height + glow*2), pygame.SRCALPHA)
    for i in range(glow, 0, -1):
        a = int(18 * (i / glow))
        pygame.draw.rect(
            glow_surf,
            (*color, a),
            pygame.Rect(i, i, rect.width, rect.height),
            width=2,
            border_radius=radius + 2
        )
    screen.blit(glow_surf, (rect.x - glow, rect.y - glow))

def draw_check_badge(screen, rect, text="✓", font=None, fill=(60, 190, 120), border=(30, 120, 80)):

    r = 16
    badge_rect = pygame.Rect(rect.right - r*2 - 4, rect.y + 4, r*2, r*2)
    pygame.draw.rect(screen, fill, badge_rect, border_radius=r)
    pygame.draw.rect(screen, border, badge_rect, width=2, border_radius=r)
    if font:
        t = font.render(text, True, (255, 255, 255))
        screen.blit(t, t.get_rect(center=badge_rect.center))
    return badge_rect

def draw_hover_tint(screen, rect, tint=(0, 0, 0, 50), radius=12):

    s = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
    pygame.draw.rect(s, tint, s.get_rect(), border_radius=radius)
    screen.blit(s, rect.topleft)



running = True
while running:
    current_width, current_height = pygame.display.get_surface().get_size()
    screen.fill(WHITE)

    if current_scene_index == 0:
        bg_img = pygame.image.load(current_scene["bg"]).convert()
        bg_img = pygame.transform.scale(bg_img, (current_width, current_height))
        screen.blit(bg_img, (0, 0))
        lines = [
            "Time of crime: July 1, 2025, 1 AM",
            "Victim: John Smith, 35, famous entrepreneur",
            "Dead in the study, scene messy, many doubts.",
            "As a police Detective, you must find the truth.",
            "Click to enter the hall and start investigating."
        ]
        y = 100
        for line in lines:
            txt = font.render(line, True, WHITE)
            screen.blit(txt, (100, y))
            y += 40
        enter_hall_rect = pygame.Rect(current_width // 2 - 100, current_height - 150, 200, 50)
        draw_button(screen, enter_hall_rect, "Enter Hall", font,
                    bg=(200, 200, 230), hover_bg=(220, 220, 250), fg=BLACK)




    elif current_scene_index == 1:
        bg_img = pygame.image.load(current_scene["bg"]).convert()
        bg_img = pygame.transform.scale(bg_img, (current_width, current_height))
        screen.blit(bg_img, (0, 0))

        if show_crime_scene:

            scaled_image = pygame.transform.scale(crime_scene_image, (current_width, current_height))
            screen.blit(scaled_image, (0, 0))

            back_button_rect = pygame.Rect(current_width - 150, 20, 120, 40)
            draw_button(screen, back_button_rect, "Back", font,
                        bg=(220, 200, 200), hover_bg=(240, 220, 220), fg=BLACK)



        else:
            # View Crime Scene
            crime_scene_button_rect = pygame.Rect(20, 20, 220, 40)
            draw_button(
                screen, crime_scene_button_rect, "View Crime Scene", font,
                bg=(184, 191, 236), hover_bg=(204, 209, 246), fg=BLACK
            )

            # Help
            help_button_rect = pygame.Rect(20, 70, 220, 40)
            draw_button(
                screen, help_button_rect, "Help", font,
                bg=(187, 230, 189), hover_bg=(207, 245, 209), fg=BLACK
            )

            # 右上角 Group Discussion
            group_button_rect = pygame.Rect(current_width - 250, 20, 220, 40)
            draw_button(
                screen, group_button_rect, "Group Discussion", font,
                bg=(236, 192, 192), hover_bg=(246, 212, 212), fg=BLACK
            )

            if group_select_mode:
                confirm_button_rect = pygame.Rect(current_width - 250, 70, 220, 40)
                draw_button(screen, confirm_button_rect, "Start Discussion", font,
                bg=(200, 230, 200), hover_bg=(220, 250, 220), fg=BLACK)


            npc_width = int(current_width * 0.12)
            npc_height = int(current_height * 0.5)
            spacing = npc_width + 40
            offset_x = 100
            offset_y = 80

            for idx, npc in enumerate(current_scene["npcs"]):
                npc_img = pygame.image.load(npc["npc"]).convert_alpha()
                npc_img = pygame.transform.scale(npc_img, (npc_width, npc_height))
                npc_x = offset_x + idx * spacing
                npc_y = int(current_height * 0.3) + offset_y
                screen.blit(npc_img, (npc_x, npc_y))
                npc["rect"] = pygame.Rect(npc_x, npc_y, npc_width, npc_height)
                if group_select_mode:
                    # 悬停高亮（可选）
                    if npc["rect"].collidepoint(pygame.mouse.get_pos()):
                        draw_hover_tint(screen, npc["rect"], tint=(255, 255, 255, 35), radius=12)

                    # 已选中的美化样式
                    if npc in selected_npcs:
                        draw_glow_outline(screen, npc["rect"], color=(80, 220, 120), radius=14, width=3, glow=10)
                        draw_check_badge(screen, npc["rect"], text="✓", font=font, fill=(70, 200, 130),
                                         border=(40, 120, 90))

            # Help 弹窗绘制
            if show_help_popup:
                popup_width, popup_height = 640, 420
                popup_x = (current_width - popup_width) // 2
                popup_y = (current_height - popup_height) // 2
                popup_rect = pygame.Rect(popup_x, popup_y, popup_width, popup_height)

                # 面板
                draw_elevated_panel(screen, popup_rect, fill=(250, 250, 250), border=(90, 90, 90),
                                    radius=18, border_width=3)

                # 标题
                title = font.render("Help", True, (30, 30, 30))
                screen.blit(title, (popup_x + 24, popup_y + 18))

                # ---- 可滚动内容 ----
                margin = 24
                usable_w = popup_width - 2 * margin
                view_top = popup_y + 60
                view_h = popup_height - 120
                view_rect = pygame.Rect(popup_x + margin, view_top, usable_w, view_h)


                tmp = pygame.Surface((1, 1))
                total_h = 0
                for line in help_texts[help_page]:
                    total_h += draw_text_wrapped(tmp, line, (0, 0), font, (35, 35, 35), usable_w) + 8
                total_h = max(total_h, view_h)


                content_surface = pygame.Surface((usable_w, total_h), pygame.SRCALPHA)
                y = 0
                for line in help_texts[help_page]:
                    y += draw_text_wrapped(content_surface, line, (0, y), font, (35, 35, 35), usable_w) + 8


                help_max_scroll = max(0, total_h - view_h)
                help_scroll = max(0, min(help_scroll, help_max_scroll))
                screen.set_clip(view_rect)
                screen.blit(content_surface, (view_rect.x, view_rect.y - help_scroll))
                screen.set_clip(None)

                # 滚动
                if help_max_scroll > 0:
                    bar_w = 6
                    rail = pygame.Rect(popup_rect.right - margin // 2 - bar_w,
                                       view_rect.y, bar_w, view_rect.height)
                    pygame.draw.rect(screen, (210, 210, 210), rail, border_radius=3)
                    ratio = view_rect.height / total_h
                    knob_h = max(24, int(rail.height * ratio))
                    knob_y = rail.y + int((rail.height - knob_h) * (help_scroll / help_max_scroll))
                    knob = pygame.Rect(rail.x, knob_y, bar_w, knob_h)
                    pygame.draw.rect(screen, (140, 140, 140), knob, border_radius=3)

                # More / Close
                btn_w, btn_h = 110, 40
                current_more_button = pygame.Rect(popup_rect.right - btn_w - 16,
                                                  popup_rect.bottom - btn_h - 16,
                                                  btn_w, btn_h)
                is_last = (help_page >= len(help_texts) - 1)
                draw_button(
                    screen, current_more_button, ("Close" if is_last else "More"), font,
                    bg=(210, 210, 210), hover_bg=(230, 230, 230), fg=(20, 20, 20), radius=10
                )


                current_close_button = pygame.Rect(popup_rect.right - 38, popup_y + 12, 26, 26)
                pygame.draw.rect(screen, (220, 90, 90), current_close_button, border_radius=6)
                pygame.draw.rect(screen, (140, 40, 40), current_close_button, width=2, border_radius=6)
                x_txt = font.render("X", True, (255, 255, 255))
                screen.blit(x_txt, x_txt.get_rect(center=current_close_button.center))
            else:
                current_more_button = None
                current_close_button = None





    elif current_scene_index == 2:
        bg_img = pygame.image.load(current_scene["bg"]).convert()
        bg_img = pygame.transform.scale(bg_img, (current_width, current_height))
        screen.blit(bg_img, (0, 0))

        npc_data = current_scene["npcs"][current_npc_index]
        npc_width = int(current_width * 0.3)
        npc_height = int(current_height * 0.7)
        npc_img = pygame.image.load(npc_data["npc"]).convert_alpha()
        npc_img = pygame.transform.scale(npc_img, (npc_width, npc_height))
        npc_x = current_width - npc_width - 20
        npc_y = int(current_height * 0.1)
        screen.blit(npc_img, (npc_x, npc_y))

        dialogue_area_height = int(current_height * 0.2)
        option_area_height = int(current_height * 0.2)
        dialogue_area_top = current_height - dialogue_area_height - option_area_height

        dialogue_box_width = current_width
        #回合对话框
        window_w, window_h = dialogue_box_width, dialogue_area_height


        window_surface = pygame.Surface((window_w, window_h), pygame.SRCALPHA)
        pygame.draw.rect(window_surface, (255, 255, 255, 200), window_surface.get_rect(), border_radius=12)
        pygame.draw.rect(window_surface, (90, 90, 90), window_surface.get_rect(), 2, border_radius=12)


        content_surface = pygame.Surface((window_w, max(window_h, 4000)), pygame.SRCALPHA)

        margin = 20
        y = margin
        now = pygame.time.get_ticks()


        if current_turn["player"]:
            y += draw_text_wrapped(
                content_surface, f"Player: {current_turn['player']}",
                (margin, y), font, (20, 20, 20), window_w - 2 * margin
            )

        if current_turn["npc"]:
            if len(current_text) < len(target_text) and now - last_char_time >= char_interval:
                current_text += target_text[len(current_text)]
                last_char_time = now

            y += draw_text_wrapped(
                content_surface, f"{npc_data['npc_display_name']}: {current_text}",
                (margin, y), font, (40, 20, 20), window_w - 2 * margin
            )


            if len(current_text) == len(target_text) and hold_until == 0:
                hold_until = now + 3000


        content_height = y + margin
        view_y = max(0, content_height - window_h)  # 让最后一行总是可见
        view_rect = pygame.Rect(0, view_y, window_w, window_h)


        window_surface.blit(content_surface, (0, 0), area=view_rect)

        screen.blit(window_surface, (0, dialogue_area_top))


        if hold_until != 0 and now >= hold_until:
            hold_until = 0
            current_turn = {"player": "", "npc": ""}
            current_text = ""
            target_text = ""






        #输入框
        input_box_height = int(option_area_height * 0.3)  # 输入框高度 = 底部区域 30%
        input_box_width = current_width - 100
        input_box_x = 50
        input_box_y = current_height - option_area_height + 20  # 从底部区域往上留 20

        input_box_rect = pygame.Rect(input_box_x, input_box_y, input_box_width, input_box_height)

        pygame.draw.rect(screen, (255, 255, 255), input_box_rect, border_radius=10)
        pygame.draw.rect(screen, (200, 200, 200), input_box_rect, width=2, border_radius=10)
        input_surf = font.render(input_text, True, BLACK)
        screen.blit(input_surf, (input_box_rect.x + 10, input_box_rect.y + 5))

        cursor_counter += 1
        if cursor_counter >= 30:
            cursor_counter = 0
            cursor_visible = not cursor_visible
        if input_active and cursor_visible:
            cursor_x = input_box_rect.x + 10 + input_surf.get_width() + 2
            cursor_y = input_box_rect.y + 5
            cursor_height = font.get_height()
            pygame.draw.line(screen, BLACK, (cursor_x, cursor_y), (cursor_x, cursor_y + cursor_height), 2)

        # 功能按钮
        button_width = 200
        button_height = 40
        button_margin = 10

        return_hall_rect = pygame.Rect(20, 20, button_width, button_height)
        history_button_rect = pygame.Rect(20, 20 + button_height + button_margin, button_width, button_height)

        draw_button(screen, return_hall_rect, "Back to Hall", font,
                    bg=(210, 210, 230), hover_bg=(230, 230, 245), fg=BLACK)

        draw_button(screen, history_button_rect, "Show History", font,
                    bg=(210, 210, 230), hover_bg=(230, 230, 245), fg=BLACK)

        # 选项
        button_width = 200
        button_height = 40

        button1_rect = pygame.Rect(
            input_box_x,
            input_box_rect.bottom + 10,
            button_width,
            button_height
        )

        button2_rect = pygame.Rect(
            input_box_x + button_width + 150,
            input_box_rect.bottom + 10,
            button_width,
            button_height
        )

        # 文案
        opt1_text = npc_data["options"][0]["q"]
        opt2_text = npc_data["options"][1]["q"]

        draw_button(screen, button1_rect, opt1_text, font,
                    bg=(200, 230, 230), hover_bg=(220, 250, 250), fg=BLACK)

        draw_button(screen, button2_rect, opt2_text, font,
                    bg=(200, 230, 230), hover_bg=(220, 250, 250), fg=BLACK)

        if show_history:
            history_rect = pygame.Rect(20, 80, current_width // 2, current_height - 150)

            # 窗口面板
            window_surface = pygame.Surface((history_rect.width, history_rect.height), pygame.SRCALPHA)
            pygame.draw.rect(window_surface, (255, 255, 255, 230), window_surface.get_rect(), border_radius=12)
            pygame.draw.rect(window_surface, (60, 60, 60), window_surface.get_rect(), 2, border_radius=12)


            margin = 20
            y = margin
            usable_w = history_rect.width - 2 * margin

            for item in dialogue_history:
                y += draw_text_wrapped(pygame.Surface((1, 1)), "You: " + item['player'], (0, 0), font, (0, 0, 0),
                                       usable_w)
                y += draw_text_wrapped(pygame.Surface((1, 1)), f"{npc_data['npc_display_name']}: " + item['npc'],
                                       (0, 0), font, (0, 0, 0), usable_w)
                y += 12  # 间距
            history_content_height = max(y + margin, history_rect.height)


            content_surface = pygame.Surface((history_rect.width, history_content_height), pygame.SRCALPHA)
            y = margin
            for item in dialogue_history:
                y += draw_text_wrapped(content_surface, "You: " + item['player'], (margin, y), font, (20, 20, 20),
                                       usable_w)
                y += draw_text_wrapped(content_surface, f"{npc_data['npc_display_name']}: " + item['npc'], (margin, y),
                                       font, (80, 40, 40), usable_w)
                y += 12


            max_scroll = max(0, history_content_height - history_rect.height)
            history_scroll = max(0, min(history_scroll, max_scroll))
            view_rect = pygame.Rect(0, history_scroll, history_rect.width, history_rect.height)
            window_surface.blit(content_surface, (0, 0), area=view_rect)


            if max_scroll > 0:
                bar_w = 6
                rail = pygame.Rect(history_rect.width - bar_w - 6, 8, bar_w, history_rect.height - 16)
                pygame.draw.rect(window_surface, (210, 210, 210), rail, border_radius=3)
                ratio = history_rect.height / history_content_height
                knob_h = max(24, int(rail.height * ratio))
                knob_y = rail.y + int((rail.height - knob_h) * (history_scroll / max_scroll))
                knob = pygame.Rect(rail.x, knob_y, bar_w, knob_h)
                pygame.draw.rect(window_surface, (140, 140, 140), knob, border_radius=3)

            screen.blit(window_surface, history_rect.topleft)




    elif current_scene_index == 3:
        bg_img = pygame.image.load(current_scene["bg"]).convert()
        bg_img = pygame.transform.scale(bg_img, (current_width, current_height))
        screen.blit(bg_img, (0, 0))
        current_scene["update"](screen)





    pygame.display.flip()


#事件
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            try:
                export_story_metrics()
            except Exception as e:
                print("[METRICS] export on quit failed:", e)
            running = False


        if current_scene_index == 3 and "handle_event" in current_scene:
            current_scene["handle_event"](event)

        elif event.type == pygame.MOUSEBUTTONDOWN:

            if current_scene_index == 0 and enter_hall_rect.collidepoint(event.pos):
                fade_transition("Entering Hall...", 800)
                current_scene_index = 1
                current_scene = scenes[current_scene_index]


            elif current_scene_index == 1:

                if show_help_popup:
                    if current_more_button and current_more_button.collidepoint(event.pos):
                        if help_page < len(help_texts) - 1:
                            help_page += 1
                            help_scroll = 0
                        else:
                            show_help_popup = False
                    elif current_close_button and current_close_button.collidepoint(event.pos):
                        show_help_popup = False


                    continue

                # 大厅
                if show_crime_scene:
                    back_button_rect = pygame.Rect(current_width - 150, 20, 120, 40)
                    if back_button_rect.collidepoint(event.pos):
                        show_crime_scene = False
                else:
                    # Crime Scene 按钮
                    crime_scene_button_rect = pygame.Rect(20, 20, 220, 40)
                    if crime_scene_button_rect.collidepoint(event.pos):
                        show_crime_scene = True

                    # Help 按钮
                    help_button_rect = pygame.Rect(20, 70, 220, 40)
                    if help_button_rect.collidepoint(event.pos):
                        show_help_popup = True
                        help_page = 0

                    # Group Discussion
                    group_button_rect = pygame.Rect(current_width - 250, 20, 220, 40)
                    if group_button_rect.collidepoint(event.pos):
                        group_select_mode = not group_select_mode
                        selected_npcs = []

                    # 确认按钮
                    def switch_to_scene(index):
                        global current_scene_index, current_scene
                        current_scene_index = index
                        current_scene = scenes[current_scene_index]

                    if group_select_mode:
                        confirm_button_rect = pygame.Rect(current_width - 250, 70, 220, 40)
                        if confirm_button_rect.collidepoint(event.pos):
                            if len(selected_npcs) >= 2:
                                import npc_room
                                npc_room.scene["npcs"] = selected_npcs
                                npc_room.scene["enter"](lambda: switch_to_scene(1))
                                current_scene_index = 3
                                current_scene = npc_room.scene
                                group_select_mode = False


                    for idx, npc in enumerate(current_scene["npcs"]):
                        if npc["rect"].collidepoint(event.pos):
                            if group_select_mode:
                                if npc not in selected_npcs:
                                    selected_npcs.append(npc)
                                else:
                                    selected_npcs.remove(npc)
                            else:
                                fade_transition(f"Interrogating {npc['npc_display_name']}...", 800)
                                current_scene_index = 2
                                current_scene = scenes[current_scene_index]
                                current_npc_index = idx
                                npc_name = npc["npc_name"]
                                if npc_name not in dialogue_histories:
                                    dialogue_histories[npc_name] = []
                                if "frustration" not in npc:
                                    npc["frustration"] = 0
                                dialogue_history = dialogue_histories[npc_name]
                                current_turn = {"player": "", "npc": ""}
                                current_text = ""
                                target_text = ""




            elif current_scene_index == 2:
                if return_hall_rect.collidepoint(event.pos):
                    fade_transition("Returning to Hall...", 500)
                    current_scene_index = 1
                    current_scene = scenes[current_scene_index]

                elif history_button_rect.collidepoint(event.pos):
                    show_history = not show_history
                elif button1_rect.collidepoint(event.pos):
                    question = npc_data["options"][0]["q"]
                    answer = npc_data["options"][0]["a"]
                    current_turn["player"] = question
                    current_turn["npc"] = ""
                    current_text = ""
                    target_text = ""


                    def get_reply():
                        global target_text, current_text, last_char_time, hold_until
                        npc_reply = answer
                        dialogue_history.append({"player": current_turn["player"], "npc": npc_reply})
                        log_turn(npc_data["npc_name"], current_turn["player"], npc_reply)
                        target_text = npc_reply
                        current_text = ""
                        last_char_time = pygame.time.get_ticks()
                        current_turn["npc"] = npc_reply
                        hold_until = 0


                    threading.Thread(target=get_reply).start()
                elif button2_rect.collidepoint(event.pos):
                    question = npc_data["options"][1]["q"]
                    answer = npc_data["options"][1]["a"]
                    current_turn["player"] = question
                    current_turn["npc"] = ""
                    current_text = ""
                    target_text = ""


                    def get_reply():
                        global target_text, current_text, last_char_time, hold_until
                        npc_reply = answer
                        dialogue_history.append({"player": current_turn["player"], "npc": npc_reply})
                        log_turn(npc_data["npc_name"], current_turn["player"], npc_reply)
                        target_text = npc_reply
                        current_text = ""
                        last_char_time = pygame.time.get_ticks()
                        current_turn["npc"] = npc_reply
                        hold_until = 0


                    threading.Thread(target=get_reply).start()
                elif input_box_rect.collidepoint(event.pos):
                    input_active = True

                else:
                    input_active = False

            elif current_scene_index == 3:
                back_rect = pygame.Rect(20, 20, 220, 40)
                if back_rect.collidepoint(event.pos):
                    fade_transition("Returning to Hall...", 500)
                    current_scene_index = 1
                    current_scene = scenes[current_scene_index]
                if "handle_event" in current_scene:
                    current_scene["handle_event"](event)


        elif event.type == pygame.MOUSEWHEEL:
            if current_scene_index == 2 and show_history:
                mx, my = pygame.mouse.get_pos()
                history_rect = pygame.Rect(20, 80, current_width // 2, current_height - 150)
                if history_rect.collidepoint(mx, my):
                    history_scroll -= event.y * 40
                    max_scroll = max(0, history_content_height - history_rect.height)
                    history_scroll = max(0, min(history_scroll, max_scroll))

            if current_scene_index == 1 and show_help_popup:
                help_scroll -= event.y * 30  # 调整滚动速度
                help_scroll = max(0, min(help_scroll, help_max_scroll))





        elif event.type == pygame.KEYDOWN and current_scene_index == 2:
            if input_active:
                if event.key == pygame.K_BACKSPACE:
                    input_text = input_text[:-1]
                elif event.key == pygame.K_RETURN:
                    if input_text.strip():
                        last_input = input_text.strip()
                        input_text = ""
                        current_turn["player"] = last_input
                        current_turn["npc"] = ""
                        current_text = ""
                        target_text = ""


                        def get_reply():
                            global target_text, current_text, last_char_time, hold_until
                            npc_reply = chat_with_openai(last_input, npc_data, dialogue_history)


                            dialogue_history.append({"player": current_turn["player"], "npc": npc_reply})
                            log_turn(npc_data["npc_name"], current_turn["player"], npc_reply)

                            target_text = npc_reply
                            current_text = ""
                            last_char_time = pygame.time.get_ticks()
                            current_turn["npc"] = npc_reply



                        threading.Thread(target=get_reply).start()
                else:
                    if event.unicode.isprintable():
                        input_text += event.unicode

        clock.tick(30)

pygame.mixer.music.stop()
pygame.quit()
sys.exit()
