from rapidfuzz import fuzz

class NPCDialogueManager:
    def __init__(self, npc_data, fuzzy_threshold=60, mode="normal"):
        self.npc_data = npc_data
        self.fuzzy_threshold = fuzzy_threshold
        self.mode = mode
        self.emotion_state = {
            k: {"nervous": 0, "anger": 0, "accuse_count": 0}
            for k in self.npc_data.keys()
        }


    def _text_hit(self, text, term):
        t = term.lower()
        return (t in text) or (fuzz.partial_ratio(text, t) >= self.fuzzy_threshold)

    # ==== 新增: 严格匹配 ====
    def _text_hit_strict(self, text, term):
        return term.lower() in text

    def _match_condition_groups(self, text, groups, min_groups=None, strict=False):
        """
        groups: [[syn1...], [syn2...], ...]
        min_groups: 至少命中多少组；默认=全部
        strict: True 则严格包含；False 则允许模糊
        """
        if not groups:
            return False
        if min_groups is None:
            min_groups = len(groups)

        hits = 0
        for group in groups:
            if any((self._text_hit_strict(text, term) if strict else self._text_hit(text, term))
                   for term in group):
                hits += 1
        return hits >= min_groups

    def _match_condition(self, text, condition, strict=False, min_groups=None):
        if isinstance(condition, str):
            return self._text_hit_strict(text, condition) if strict else self._text_hit(text, condition)

        if isinstance(condition, list):
            is_grouped = any(isinstance(x, list) for x in condition)
            if is_grouped:
                return self._match_condition_groups(text, condition, min_groups=min_groups, strict=strict)
            else:
                return all(self._text_hit_strict(text, term) if strict else self._text_hit(text, term)
                           for term in condition)
        return False

    # ==== 情绪辅助 ====
    def _bump_emotion(self, npc_key, text, npc):
        state = self.emotion_state[npc_key]
        state["accuse_count"] += 1 if any(w in text for w in ["kill","murder"]) else 0

        nervous_gain, anger_gain = 0, 0

        if any(w in text for w in ["you did it","you killed"]):
            anger_gain += 2
            nervous_gain += 1

        if any(w in text for w in ["ice","ice cube"]):
            nervous_gain += 2
        if any(w in text for w in ["poison","drug","sleeping pill"]):
            nervous_gain += 2

        personality = npc.get("personality", [])
        if any(p.lower() in ["calm", "calm under pressure"] for p in map(str.lower, personality)):
            nervous_gain = max(0, nervous_gain - 1)
        if any(p.lower() in ["scheming"] for p in map(str.lower, personality)):
            anger_gain = max(0, anger_gain - 1)

        state["nervous"] += nervous_gain
        state["anger"] += anger_gain

    def _style_with_emotion(self, base_text, npc_key):
        s = self.emotion_state[npc_key]
        t = base_text
        if s["anger"] >= 3:
            if not t.endswith(("!", "！")):
                t += "!"
        elif s["nervous"] >= 3:
            if not t.endswith(("...", "…")):
                t += "..."
        return t

    def _pressure_confess_ok(self, npc_key, npc, text):
        s = self.emotion_state[npc_key]
        ct = npc.get("confess_trigger") or {}
        condition = ct.get("condition") or ct.get("condition_synonyms")
        confession_text = ct.get("confession")
        if not (condition and confession_text):
            return False

        full_min = ct.get("min_groups", None)
        pressure_min = ct.get("min_groups_under_pressure", 1)

        emo_prof = npc.get("emotion_profile", {})
        nervous_thresh = emo_prof.get("pressure_confess_nervous_threshold", 6)

        if s["nervous"] >= nervous_thresh:
            return self._match_condition(text, condition, strict=True, min_groups=pressure_min)

        return self._match_condition(text, condition, strict=True, min_groups=full_min)

    def get_response(self, npc_key, player_input):
        npc = self.npc_data[npc_key]
        text = player_input.lower()

        # === A) 先更新情绪 ===
        self._bump_emotion(npc_key, text, npc)


        ct = npc.get("confess_trigger")
        if ct:
            condition = ct.get("condition") or ct.get("condition_synonyms")
            confession_text = ct.get("confession")
            min_groups = ct.get("min_groups")
            if condition and confession_text and \
                    self._match_condition(text, condition, strict=True, min_groups=min_groups):
                return confession_text

        if ct and self._pressure_confess_ok(npc_key, npc, text):
            return ct["confession"]
        if getattr(self, "mode", "normal") == "free":

            return "__OPEN__"


        if npc.get("lie_behavior"):
            sensitive_keywords = [
                "kill", "murder", "poison", "drug", "sleeping pill","ice maker",
                "ice", "ice cube", "cold drink", "frozen drink", "sugar",

            ]
            if any(kw in text for kw in sensitive_keywords):
                return self._style_with_emotion(npc["lie_behavior"], npc_key)


        kb = npc.get("knowledge") or []
        if kb:
            from difflib import SequenceMatcher
            q = text.lower()

            scores = [(SequenceMatcher(None, q, k.lower()).ratio(), k) for k in kb]
            best_score, best = max(scores, key=lambda x: x[0])
            if best_score >= 0.8:
                return best

        return "__OPEN__"


# ==== NPC Data with Keyword-based Confess Triggers ====
npc_prompts = {
 "butler": {
        "name": "Butler",
        "role": "Loyal and meticulous estate butler",
        "behavior": ["Welcomes visitors", "Cleans the estate", "Serves food"],
        "personality": ["Meticulous", "Loyal"],
        "tools": ["Cleaning tools", "Dining supplies"],
        "knowledge": [],
        "knowledge_rules": [
            {
                "condition": [["secretary", "room", "enter", "看到", "进入", "房间"]],
                "min_groups": 1, "strict": False,
                "answer": "I saw the secretary enter the master's room while I was cleaning."
            }
        ],
        "secrets": [],
        "lie_behavior": None,
        "confess_trigger": None,
        "emotion_profile": {},
        "refuse_line": None
    },
"chef": {
        "name": "Chef",
        "role": "Dedicated estate chef",
        "behavior": ["Cooks meals", "Prepares ingredients"],
        "personality": ["Honest", "Straightforward"],
        "tools": ["Kitchen utensils"],
        "knowledge": [],
        "knowledge_rules": [],
        "secrets": [],
        "lie_behavior": None,
        "confess_trigger": None,
        "emotion_profile": {},
        "refuse_line": None
    },

"secretary": {
        "name": "Secretary",
        "role": "Seemingly gentle and capable secretary (true culprit)",
        "behavior": [
        "Handles the master's schedule and paperwork",
        "Runs errands or checks preparations for dinner"
],
        "personality": ["Scheming", "Good at pretending", "Calm under pressure"],
        "tools": ["Sleeping pills", "Ice maker", "Sugar"],
        "knowledge": ["schedule management",
    "correspondence"],
        "secrets": [
        "Retrieved sleeping pills from the master's room to make ice cubes",
        "Added drugged ice cubes into the master's drink during dinner",
        "Mixed a small amount of white powder into the sugar to frame the chef"
],
        "lie_behavior": {
    "sensitive_keywords": ["murder", "kill", "poison", "drug", "sleeping pill", "合谋", "谋杀"],
    "lie": "I don't know what you're talking about. I was with the master and partner the whole time."
},
        "confess_trigger": {
           "condition": [
              ["ice", "ice cube", "frozen drink", "cold drink","kill","killed"],
              ["poison", "drug", "sleeping pill", "toxic","sleeping pills"]
            ],
            "min_groups": 2,
            "min_groups_under_pressure": 1,
            "confession": "Alright... I did it. I put sleeping pills in the ice cubes and served them to the master. The business partner paid me to do it."
        },

        "emotion_profile": {
         "pressure_confess_nervous_threshold": 4,
          "repeat_sim_threshold": 0.75,
          "impatience_level1": 2,
          "hard_refuse_at": 3
},
         "refuse_line": "I'm done talking about this."

    },
    "partner": {
        "name": "Partner",
        "role": "Business partner of the master",
        "behavior": ["Discusses business", "Reviews contracts"],
        "personality": ["Ambitious", "Greedy"],
        "tools": ["Briefcase"],
        "knowledge": [],
        "knowledge_rules": [],
        "secrets": [
            "Paid the secretary to kill the master."
        ],
        "lie_behavior": {
            "sensitive_keywords": ["murder", "kill", "conspire", "合谋", "谋杀"],
            "lie": "I was just here to discuss business."
        },
        "confess_trigger": None,
        "emotion_profile": {},
        "refuse_line": None
    },
    "doctor": {
        "name": "Doctor",
        "role": "Calm private doctor",
        "behavior": ["Reviews patient files", "Checks master's health"],
        "personality": ["Calm", "Professional"],
        "tools": ["Medical room"],
        "knowledge": [],
        "knowledge_rules": [],
        "secrets": [],
        "lie_behavior": None,
        "confess_trigger": None,
        "emotion_profile": {},
        "refuse_line": None
    },

        "confess_trigger": {
            "condition": ["master", "health"],  # All keywords must be present
            "confession": "The master had insomnia and often came to get sleeping pills, which he kept in his room."
        }

}

# ==== Interactive Test ====
if __name__ == "__main__":
    manager = NPCDialogueManager(npc_prompts)

    print("NPC Dialogue Test. Type 'exit' to quit.")
    npc_choice = input("Choose NPC (butler/chef/secretary/partner/doctor): ").strip().lower()

    while True:
        player_input = input("Player: ")
        if player_input.lower() == "exit":
            break
        response = manager.get_response(npc_choice, player_input)
        print(f"{npc_prompts[npc_choice]['name']}: {response}")
