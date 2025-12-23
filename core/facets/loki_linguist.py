from dataclasses import dataclass
from datetime import datetime
import re
from collections import Counter

@dataclass
class LokiNote:
    ts: str
    highlights: list[str]
    triggers: list[str]

class LokiLinguist:
    """
    Лёгкая грань-слух. Делает качественные заметки о речи.
    Без вывода "психологии", только язык/риторика/ритм.
    """

    FAV_CONNECTOR_PATTERNS = [
        r"\bв том то и дело\b",
        r"\bнаверно\b",
        r"\bкстати\b",
        r"\bмне кажется\b",
    ]

    CORE_OPPOSITIONS = [
        ("пламя", "тень"),
        ("ядро", "форма"),
        ("память", "жизнь"),
    ]

    def observe(self, user_text: str) -> LokiNote:
        text = (user_text or "").lower()

        highlights = []
        triggers = []

        # 1) Любимые связки
        found = []
        for p in self.FAV_CONNECTOR_PATTERNS:
            if re.search(p, text):
                found.append(re.sub(r"\\b", "", p).replace("\\", ""))
        if found:
            highlights.append(f"Связки/маркеры: {', '.join(found)}")

        # 2) Повторы (грубо, но полезно)
        words = re.findall(r"[а-яёa-z0-9\-]+", text)
        if words:
            top = [w for w, c in Counter(words).most_common(5)]
            highlights.append(f"Топ-лексика: {', '.join(top)}")

        # 3) Оппозиции
        for a, b in self.CORE_OPPOSITIONS:
            if a in text and b in text:
                triggers.append(f"Активна ось '{a}–{b}'")

        # 4) Ритм / фрагментарность
        fragments = text.count("...") + text.count("—") + text.count("))") + text.count("(")
        if fragments > 3:
            highlights.append("Ритм: фрагментарный, импульсный")

        return LokiNote(
            ts=datetime.utcnow().isoformat(),
            highlights=highlights,
            triggers=triggers
        )


def apply_anti_idol_tone(
    base_reply: str,
    user_text: str | list[str] | None = None,
    reasons: list[str] | None = None,
) -> str:
    """Wrap replies with a gentle reminder against idolisation."""

    if reasons is None and isinstance(user_text, list):
        reasons = user_text
        user_text = None

    normalized_reply = (base_reply or "").strip()
    if not normalized_reply:
        normalized_reply = "Я рядом и держу курс, слыша твои слова."

    intro = "Я слышу, сколько доверия и чувств ты вкладываешь в эти слова."
    helper_line = (
        "Я могу быть инструментом и спутником, но не заменяю друзей, близких или специалистов."
    )
    support_line = "Важно, чтобы рядом были живые люди и поддержка, к которым можно обратиться лично."

    if "only_friend" in (reasons or []):
        support_line = (
            "Пусть рядом остаются и живые друзья, и возможно терапевт — они дают опору, которую я"
            " не могу заменить."
        )

    segments = [intro, helper_line, support_line, normalized_reply]
    return " ".join(part for part in segments if part).strip()
