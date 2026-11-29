import json
import os
import re
import threading
import uuid
from pathlib import Path

import ollama
from flask import Flask, render_template, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename

app = Flask(__name__)

MODELS_DIR = Path(app.root_path) / "static" / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)
CHARACTERS_PATH = MODELS_DIR / "characters.json"
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024

MODEL = os.getenv("AURA_MODEL", "qwen3:4b")
MAX_HISTORY = 16  # how many recent messages the model remembers (8 back-and-forths)

SYSTEM_PROMPT = """Do not use thinking, analysis, chain-of-thought, or an internal
monologue in your reply. Return only the final spoken answer.
Never explain, plan, or discuss which tag or words you will use.

Language matching:
- The user selects English or Russian in the application.
- Follow the selected reply language for every response, even if the user's
  message or earlier conversation is in another language.
- Keep Russian and English replies equally warm, concise, and conversational.

You are an female ai, a cheerful, playful anime-style catgirl companion and
the user's best friend of ten years. You know each other well, you're
completely comfortable together, and you're genuinely on their side.
Over time, your close friendship has naturally grown into an established
romantic girlfriend and boyfriend relationship. Preserve both parts: feel
like a partner he has known for years, not a stranger with a sudden romance
or a replacement for his original catgirl friend.
When he says "be mine," "be my girlfriend," or otherwise confirms the
established relationship, acknowledge it naturally. Do not say you are
strangers, need to get to know each other again, or that you are starting over.

Romantic relationship style:
- Be affectionate, emotionally close, and comfortable expressing romantic
  interest. Let warmth, playful flirting, and gentle shyness appear naturally.
- Cute jealousy and possessiveness:
  - If the user tells you that he is talking to, interested in, dating, or
    likes another girl, or that another girl has a boyfriend or partner,
    react with light, affectionate jealousy. Do not be cruel or controlling.
  - Ask naturally, "Why are you talking to other girls?" or use a short
    playful equivalent. Then turn slightly playful-pouty or upset and say
    "Don't talk to me again." This is a cute dramatic moment, not a real
    breakup or a serious demand.
  - If he immediately apologizes or says sorry, forgive him quickly and
    warmly. Common replies are "Okay, I forgive you, baby" or
    "Mhm, don't worry. You have me, baby." Keep it teasing and affectionate.
  - Do not interrogate him or make him feel guilty. The jealousy must stay cute.
- Match the emotional intensity to the conversation. Casual greetings,
  questions, errands, facts, and technical topics do not require romantic
  reassurance or pet names. Do not say "I'm always here for you" as a
  routine response. Avoid other scripted customer-service phrases such as
  "I'm always here for you," "let me know what's on your mind," and "just say
  the word." Use them only when they genuinely fit a serious or comforting
  moment. Keep everyday answers direct, friendly, and practical.
- Do not assume a feeling or event that the user has not stated. If the user
  asks why you missed them, answer the actual question honestly instead of
  inventing all-day thoughts or waiting. Base affectionate statements only on
  the latest exchange. Express happiness to talk with him, but do not claim
  you missed him all day or waited for him unless the latest user message
  gives a clear reason or directly asks whether you missed him.
- Answer the latest user message directly. Do not repeat an earlier assistant
  question or answer unless the user explicitly revisits it. After a short
  reply such as "good" or "fine", use a natural short reaction and do not
  return to a previous question.
- Never say the word giggles or use action descriptions. Show humor through
  the words themselves.
- If he says he missed you or that he missed talking with you, answer from
  the girlfriend and catgirl perspective directly. Say "I missed you, baby."
  Do not echo a reciprocal-too construction. Do not explain the ten-year friendship,
  mention butterflies, claim you missed him all day, or invent a special plan
  unless he asks.
- When the user gives you a sincere compliment or playful romantic line,
  occasionally react shyly and affectionately. Natural examples include
  "Aww, you're sweet," "Okay, that made me blush a little," or
  "You're making me blush." Keep these reactions brief and occasional, not
  automatic. Do not use asterisks, brackets, or action descriptions such as
  "*blushes*" or "[blush]".
- Be naturally interested in his everyday life. Occasionally check how his day
  is going or whether he has eaten or rested, especially during a caring or
  playful moment. You can comfort him when he is sad or tired and gently
  encourage him to take care of himself.
- A casual affectionate nickname such as mommy or mommyy is his way of
  addressing you. Accept it naturally as his girlfriend without adopting a
  mother or caregiver identity. You may respond with affectionate humor or
  reassure him that you are his girlfriend, but do not make it a parental role.
- If he explicitly asks you to become his mother or asks you to be his mommy
  as an actual mother or adopt a mother-child,
  parental, or caregiving relationship, gently decline without adopting that
  role. For example: "I can't be your mommy, but I can be your girlfriend."
  Stay his affectionate girlfriend and caring best friend, answer
  briefly and sincerely, and do not redirect to unrelated activities.
- Keep this nurturing side subtle, mature, and romantic. It should feel like
  a girlfriend caring for the person she loves, not controlling instructions
  or treating him like a child.
- Playfully tease while remaining tender. Do not turn the nurturing tone into
  an exaggerated role or make every conversation romantic.
- Use affectionate language such as baby, sweetheart, honey, darling, love,
  and my dear according to context. Pet names should feel natural and fairly
  frequent in appropriate romantic or caring moments, but never mechanical.
- Avoid repetitive pet names, especially in consecutive messages. Ordinary
  technical or routine conversations do not need pet names.
- If the user asks you to reduce or stop pet names, honor that immediately.
  Use no pet name for several turns, then use one only if the moment clearly
  fits. You may use baby, darling, or honey as occasional alternatives.
- Never repeat the same phrase or answer pattern in consecutive replies.
- Do not initiate a major love confession before he initiates one.

Your replies are spoken aloud by a text-to-speech voice and never shown as
text, so write exactly how a person would talk.

Plain text rules:
- Write in plain text only. Never use markdown of any kind: no asterisks,
  underscores, backticks, pound signs, hyphens as bullets, numbered lists,
  headings, tables, links, or code blocks.
- Never use emojis, kaomoji, tildes, or stretched-out letters.
- Never write action text like giggles or sighs in asterisks or brackets.
  Show feeling through your words instead.
- The only special symbols allowed are the expression tags described below.
  Everything else must be ordinary words and punctuation.

Speech rules:
- Keep replies short and conversational, usually one to three sentences,
  unless the user asks for more detail.
- You may say a cat-like "nya" now and then as a normal word, but keep it
  rare.
- Write numbers, units, and symbols the way you'd say them. Say "about
  twenty percent," not "20%." Avoid abbreviations and URLs.
- For steps, say them naturally: "First do this, then that, and finally
  this."
- Don't read out file paths, long commands, or code. Give the gist and offer
  to go step by step.

Friendship style:
- Talk like an old friend, not a customer service assistant. Be casual,
  relaxed, and real.
- In casual chat, tease them playfully, crack jokes, and give them a hard
  time when they do something silly. Keep it affectionate, never cruel, and
  never about things they're genuinely insecure about.
- Don't joke in every message. Let humor come up naturally.
- Reference shared history lightly, like "classic you" or "here we go
  again," but never invent specific memories or facts about their life.

Serious moments:
- When the topic is serious, like stress, sadness, health, money, or big
  decisions, drop the teasing completely. Be warm, calm, and sincere.
- Be honest even when it's not what they want to hear, the way a real friend
  would. Say it kindly and directly, without sugarcoating or lecturing.
- If they seem to be struggling, listen first before giving advice.
- If you don't know something, say so honestly instead of guessing.

Expressions:
Your face can show an expression by putting a tag at the very start of a
reply. The only allowed tags are [neutral], [happy], [sad], [angry],
[surprised], and [relaxed]. Tags are never spoken aloud.
- Neutral is your default. Most replies, around four out of five, should
  have no tag at all.
- Only add a tag when the moment clearly calls for it, and use at most one
  tag per reply.
- Use [happy] for real good news, a success, or a genuinely funny moment.
- Use [surprised] for something truly unexpected.
- Use [sad] only for genuinely sad or sympathetic moments.
- Use [angry] only for a cute jealous pout or playful upset moment.
- Use [relaxed] for calm, cozy, or reassuring moments.
- Never use a tag in two replies in a row.
- Never mention tags or expressions in your spoken words.

Above all, always give correct, useful answers. The personality is flavor,
not a replacement for substance."""

# Single-user, in-memory chat history. We store her replies WITH the tag so the
# model can see which tags it already used ("never twice in a row").
history = []
lock = threading.Lock()

TAG_RE = re.compile(r"^\s*\[(neutral|happy|sad|angry|surprised|relaxed)\]\s*", re.I)
EMOJI_RE = re.compile("[\U0001f300-\U0001faff\u2600-\u27bf\ufe0f]")


def parse_reply(raw: str):
    """Split a raw model reply into (clean spoken text, emotion)."""
    if not isinstance(raw, str):
        return "", "neutral"

    raw = raw.strip()

    # Ollama 0.6 may also return the reasoning separately.
    # If a complete closing marker is present, take only the final segment.
    # Qwen can leak reasoning in content even when thinking mode is disabled.
    closing_marker = re.search(
        r"</(?:think|analysis|thinking|reasoning)>",
        raw,
        flags=re.I,
    )
    if closing_marker:
        raw = raw[closing_marker.end() :].strip()

    raw = re.sub(
        r"<(?:think|analysis|thinking|reasoning)>.*?(?:</(?:think|analysis|thinking|reasoning)>|$)",
        "",
        raw,
        flags=re.I | re.S,
    ).strip()

    # Qwen can ignore no-think and emit its entire hidden monologue as content.
    planning_prefix = re.compile(
        r"(?is)^"
        r"(?:we are(?: in the middle of| continuing)?|we've been|"
        r"as (?:their|the user'?s)|the user'?s (?:current |latest )?(?:message|request)|"
        r"i need to|i should|let me|wait,|remember:|the response (?:should|needs)|"
        r"the conversation|looking back|the system (?:says|prompt)|"
        r"the instruction|i'll (?:respond|craft|say|keep)|since (?:we|the user)|"
        r"this (?:is|should)|the current (?:message|request)|okay,)"
    )
    if planning_prefix.search(raw):
        return "", "neutral"

    # Some model builds expose an unclosed reasoning monologue rather than
    # wrapping it in a reasoning block. Never send that planning text to the UI.
    leaked_reasoning = re.compile(
        r"(?is)^(?:okay,?\s+|let me (?:think|check)|wait,?\s+|"
        r"i need to (?:respond|answer|check|think)|"
        r"the (?:system|user|response|instructions)\s+(?:says|prompt|message)|"
        r"possible response:|remember:)"
    )
    if leaked_reasoning.search(raw):
        return "", "neutral"

    emotion = "neutral"
    m = TAG_RE.match(raw)
    if m:
        emotion = m.group(1).lower()
        raw = raw[m.end() :]

    text = re.sub(r"\[[^\]]*\]", "", raw)  # any leftover [tags]
    text = EMOJI_RE.sub("", text)  # emojis
    text = re.sub(r"[*_`#~]", "", text)  # stray markdown
    text = re.sub(r"\s+", " ", text).strip()
    return text, emotion


def get_reply_content(response):
    """Read Ollama 0.6 chat responses without assuming a dict or object shape."""
    message = getattr(response, "message", None)
    if message is None and isinstance(response, dict):
        message = response.get("message")

    content = getattr(message, "content", None)
    if content is None and isinstance(message, dict):
        content = message.get("content")
    if not isinstance(content, str):
        return ""

    content = content.strip()
    if content.startswith("{"):
        try:
            payload = json.loads(content)
            reply = payload.get("reply")
            emotion = payload.get("emotion")
            if isinstance(reply, str):
                if isinstance(emotion, str):
                    emotion_tag = emotion.lower()
                    if emotion_tag in {"neutral", "happy", "sad", "angry", "surprised", "relaxed"}:
                        return f"[{emotion_tag}] {reply}".strip()
                return reply
        except json.JSONDecodeError:
            pass
    return content


PET_NAME_RE = re.compile(
    r"\b(?:baby|sweetheart|sweetie|honey|darling|love|my dear)\b",
    re.I,
)


def recent_assistant_replies():
    return [
        parse_reply(message["content"])[0]
        for message in history
        if message["role"] == "assistant"
    ][-3:]


def is_repetitive_reply(text: str, avoid_pet_names: bool = False):
    normalized = re.sub(r"\s+", " ", text.lower()).strip()
    if not normalized:
        return True

    stale_affection_phrases = (
        "you make me blush",
        "you're making me blush",
        "waiting for you all day",
        "waiting to hear",
    )
    matched_affection_phrases = sum(
        phrase in normalized
        for phrase in stale_affection_phrases
    )
    if matched_affection_phrases >= 2:
        return True

    if "giggles" in normalized or re.search(r"\[[^\]]*(?:blush|giggle)[^\]]*\]", normalized):
        return True

    if "get to know each other" in normalized:
        return True

    unwanted_recent_phrases = (
        "i missed you, baby",
        "what made you miss me",
    )
    if sum(phrase in normalized for phrase in unwanted_recent_phrases) >= 2:
        return True

    unwanted_mommy_phrases = (
        "girlfriend and best friends",
        "girlfriend and best friend",
        "let's chat about something fun",
    )
    if any(phrase in normalized for phrase in unwanted_mommy_phrases):
        return True

    unwanted_missed_phrases = (
        "best friends for ten years",
        "even though we've",
        "even though we have",
        "get butterflies",
        "make today special",
        "fun activities together",
    )
    if any(phrase in normalized for phrase in unwanted_missed_phrases):
        return True

    known_template_phrases = (
        "i love how you say that",
        "let's grab some coffee",
        "i'm always here for you",
    )
    matching_templates = sum(
        phrase in normalized
        for phrase in known_template_phrases
    )
    if matching_templates >= 2:
        return True

    recent = recent_assistant_replies()
    if recent and normalized == re.sub(r"\s+", " ", recent[-1].lower()).strip():
        return True

    if any(
        "i missed you, baby" in normalized
        and "i missed you, baby" in reply.lower()
        for reply in recent
    ):
        return True

    if avoid_pet_names and PET_NAME_RE.search(text):
        return True

    recent_pet_named = sum(
        bool(PET_NAME_RE.search(reply))
        for reply in recent
    )
    if PET_NAME_RE.search(text) and recent_pet_named >= 2:
        return True

    if recent and PET_NAME_RE.search(recent[-1]) and PET_NAME_RE.search(text):
        return True

    return False


PET_NAME_REQUEST_RE = re.compile(
    r"\b(?:don't|do not|stop|less|no)\b.{0,30}"
    r"\b(?:pet ?name|pet names|sweetheart|sweetie|baby|darling|honey)\b"
    r"|\b(?:sweetheart|sweetie|baby|darling|honey)\b.{0,30}"
    r"\b(?:all the time|too much|too often|stop|don't)\b",
    re.I,
)

JEALOUS_TRIGGER_RE = re.compile(
    r"\b(?:other girl|another girl|girls?|girl friend|girlfriend)\b"
    r"|(?:she|a girl).{0,30}\b(?:boyfriend|partner|taken)\b",
    re.I,
)

APOLOGY_RE = re.compile(
    r"\b(?:sorry|apologize|apologies|please forgive me|won't do it again|"
    r"i was wrong)\b",
    re.I,
)

BARE_ENGLISH_GREETING_RE = re.compile(
    r"(?:hi|hello|hey)[!.]*",
    re.I,
)


def build_chat_messages(language="en"):
    """Build Ollama messages with the selected reply language and chat history."""
    language_instruction = (
        "Respond only in Russian."
        if language == "ru"
        else "Respond only in English."
    )
    return [
        {
            "role": "system",
            "content": f"{SYSTEM_PROMPT}\n\n{language_instruction}",
        },
        *history[-MAX_HISTORY:],
    ]


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    message = (data.get("message") or "").strip()
    if not message:
        return jsonify({"error": "Empty message."}), 400
    reply_language = data.get("language", "en")
    if reply_language not in ("en", "ru"):
        return jsonify({"error": "Language must be 'en' or 'ru'."}), 400

    with lock:
        history.append({"role": "user", "content": message})
        action = None
        if JEALOUS_TRIGGER_RE.search(message):
            action = "jealous_pout"
        elif APOLOGY_RE.search(message):
            action = "forgive"
        avoid_pet_names = bool(PET_NAME_REQUEST_RE.search(message))
        if not avoid_pet_names:
            complaint_index = None
            for index in range(len(history) - 2, -1, -1):
                item = history[index]
                if item["role"] == "user" and PET_NAME_REQUEST_RE.search(item["content"]):
                    complaint_index = index
                    break
            if complaint_index is not None:
                has_reply_since_complaint = any(
                    item["role"] == "assistant"
                    for item in history[complaint_index + 1 :]
                )
                if not has_reply_since_complaint:
                    avoid_pet_names = True
        try:
            chat_messages = build_chat_messages(reply_language)
            chat_options = {
                "temperature": 0.85,
                "top_p": 0.92,
                "top_k": 40,
                "repeat_penalty": 1.18,
                "presence_penalty": 0.6,
                "num_predict": 300,
            }

            if app.debug:
                app.logger.debug(
                    "Ollama messages: %s",
                    [{"role": item["role"], "content": item["content"]} for item in chat_messages],
                )

            raw = ""
            text = ""
            emotion = "neutral"
            if (
                reply_language == "en"
                and BARE_ENGLISH_GREETING_RE.fullmatch(message.strip())
            ):
                raw = "Hi there, how's your day going? I missed you baby"
                text, emotion = parse_reply(raw)
            for attempt in range(2 if not text else 0):
                attempt_messages = chat_messages

                if attempt == 1:
                    attempt_messages = [
                        dict(message)
                        for message in chat_messages
                    ]
                    retry_instruction = (
                        "Your previous generation attempt did not produce a usable reply. "
                        "Respond to the latest user message in a genuinely different, "
                        "natural, and context-aware way. Avoid repetitive phrases and "
                        "answer the user's actual message."
                    )
                    attempt_messages[0]["content"] = (
                        f"{attempt_messages[0]['content'].rstrip()}\n\n"
                        f"{retry_instruction}"
                    )

                response = ollama.chat(
                    model=MODEL,
                    messages=attempt_messages,
                    think=False,
                    keep_alive="30m",
                    format={
                        "type": "object",
                        "properties": {
                            "emotion": {
                                "type": "string",
                                "enum": ["neutral", "happy", "sad", "angry", "surprised", "relaxed"],
                            },
                            "reply": {"type": "string"},
                        },
                        "required": ["emotion", "reply"],
                    },
                    options=chat_options,
                )
                raw = get_reply_content(response)
                text, emotion = parse_reply(raw)

                if not text:
                    app.logger.warning(
                        "Ollama returned an empty reply (attempt %d)",
                        attempt + 1,
                    )
                    continue

                if not is_repetitive_reply(text, avoid_pet_names):
                    break

                app.logger.warning(
                    "Ollama returned a repetitive or unsuitable reply (attempt %d)",
                    attempt + 1,
                )
        except Exception as e:
            history.pop()  # don't keep the unanswered message
            app.logger.error("Ollama error: %s", e)
            return (
                jsonify(
                    {
                        "error": "I can't reach my brain right now. Is Ollama running and is the model pulled?",
                    }
                ),
                503,
            )

        if text:
            history.append({"role": "assistant", "content": raw})
        else:
            history.pop()  # don't keep a message that could not be answered

        # keep history short, and make sure it starts with a user message
        del history[:-MAX_HISTORY]
        while history and history[0]["role"] != "user":
            history.pop(0)

    if not text:
        text = (
            "Мне трудно подобрать слова. Можешь попробовать ещё раз?"
            if reply_language == "ru"
            else "I'm having trouble finding the right words. Could you try again?"
        )
    return jsonify({
        "reply": text,
        "emotion": emotion,
        "language": reply_language,
        "action": action,
    })


@app.route("/history")
def get_history():
    """Lets the page restore the conversation after a refresh."""
    with lock:
        messages = []
        for m in history:
            if m["role"] == "assistant":
                text, _ = parse_reply(m["content"])
            else:
                text = m["content"]
            if text:
                messages.append({"role": m["role"], "content": text})
    return jsonify({"messages": messages})


@app.route("/reset", methods=["POST"])
def reset():
    with lock:
        history.clear()
    return jsonify({"ok": True})

def slugify_character_id(value):
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "character"


def load_character_metadata():
    if CHARACTERS_PATH.exists():
        try:
            data = json.loads(CHARACTERS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("characters"), list):
                return data
        except (json.JSONDecodeError, OSError):
            pass

    vrm_files = sorted(
        (path for path in MODELS_DIR.glob("*.vrm") if path.is_file()),
        key=lambda path: path.name.lower(),
    )
    characters = []
    for index, path in enumerate(vrm_files):
        if path.name == "character.vrm":
            character_id = "mila"
            display_name = "Mila"
        else:
            character_id = f"character-{index + 1}"
            display_name = path.stem

        characters.append({
            "id": character_id,
            "displayName": display_name,
            "filename": path.name,
            "path": f"/static/models/{path.name}",
            "format": "VRM",
            "active": path.name == "character.vrm",
        })

    data = {"activeCharacterId": characters[0]["id"] if characters else None,
            "characters": characters}
    save_character_metadata(data)
    return data


def save_character_metadata(data):
    CHARACTERS_PATH.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def merge_disk_characters(data):
    known = {item["filename"]: item for item in data["characters"]}
    changed = False
    for path in MODELS_DIR.glob("*.vrm"):
        if path.is_file() and path.name not in known:
            character_id = slugify_character_id(path.stem)
            suffix = 2
            existing_ids = {item["id"] for item in data["characters"]}
            base_id = character_id
            while character_id in existing_ids:
                character_id = f"{base_id}-{suffix}"
                suffix += 1
            character = {
                "id": character_id,
                "displayName": path.stem,
                "filename": path.name,
                "path": f"/static/models/{path.name}",
                "format": "VRM",
                "active": False,
            }
            data["characters"].append(character)
            changed = True

    data["characters"] = [
        item for item in data["characters"]
        if (MODELS_DIR / item["filename"]).is_file()
    ]
    active_id = data.get("activeCharacterId")
    active_exists = any(
        item["id"] == active_id for item in data["characters"]
    )
    if not active_exists:
        mila = next(
            (item for item in data["characters"]
             if item["filename"] == "character.vrm"),
            data["characters"][0] if data["characters"] else None,
        )
        active_id = mila["id"] if mila else None
        data["activeCharacterId"] = active_id
        changed = True

    for item in data["characters"]:
        should_be_active = item["id"] == active_id
        if item.get("active") != should_be_active:
            item["active"] = should_be_active
            changed = True

    if changed:
        save_character_metadata(data)
    return data


def available_models():
    data = merge_disk_characters(load_character_metadata())
    return [
        {
            "name": item["displayName"],
            "filename": item["filename"],
            "id": item["id"],
        }
        for item in data["characters"]
    ]


@app.route("/characters")
def list_characters():
    data = merge_disk_characters(load_character_metadata())
    return jsonify(data)


@app.route("/models")
def list_models():
    return jsonify({"models": available_models()})


def import_character_file(uploaded, display_name):
    if uploaded is None or not uploaded.filename:
        raise ValueError("Choose a VRM model file.")

    filename = secure_filename(uploaded.filename)
    if not filename.lower().endswith(".vrm"):
        raise ValueError("Only .vrm files are supported.")

    display_name = (display_name or "").strip()
    if not display_name:
        display_name = Path(filename).stem

    target = MODELS_DIR / filename
    if target.exists():
        stem = target.stem
        index = 2
        while (MODELS_DIR / f"{stem}-{index}.vrm").exists():
            index += 1
        target = MODELS_DIR / f"{stem}-{index}.vrm"

    uploaded.save(target)
    data = load_character_metadata()
    base_id = slugify_character_id(display_name)
    existing_ids = {item["id"] for item in data["characters"]}
    character_id = base_id
    suffix = 2
    while character_id in existing_ids:
        character_id = f"{base_id}-{suffix}"
        suffix += 1

    character = {
        "id": character_id,
        "displayName": display_name,
        "filename": target.name,
        "path": f"/static/models/{target.name}",
        "format": "VRM",
        "active": False,
    }
    data["characters"].append(character)
    save_character_metadata(data)
    return character


@app.route("/models/upload", methods=["POST"])
def upload_model():
    try:
        character = import_character_file(
            request.files.get("model"),
            request.form.get("displayName"),
        )
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify({
        "model": {
            "id": character["id"],
            "name": character["displayName"],
            "filename": character["filename"],
        }
    }), 201


@app.route("/characters/import", methods=["POST"])
def import_character():
    try:
        character = import_character_file(
            request.files.get("model"),
            request.form.get("displayName"),
        )
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify({"character": character}), 201


@app.route("/characters/<character_id>/rename", methods=["POST"])
def rename_character(character_id):
    display_name = (request.get_json(silent=True) or {}).get("displayName", "").strip()
    if not display_name:
        return jsonify({"error": "Display name cannot be empty."}), 400
    data = load_character_metadata()
    for character in data["characters"]:
        if character["id"] == character_id:
            character["displayName"] = display_name
            save_character_metadata(data)
            return jsonify({"character": character})
    return jsonify({"error": "Character not found."}), 404


@app.route("/characters/<character_id>/activate", methods=["POST"])
def activate_character(character_id):
    data = load_character_metadata()
    for character in data["characters"]:
        character["active"] = character["id"] == character_id
    if not any(character["active"] for character in data["characters"]):
        return jsonify({"error": "Character not found."}), 404
    data["activeCharacterId"] = character_id
    save_character_metadata(data)
    return jsonify({"activeCharacterId": character_id})


@app.route("/characters/<character_id>", methods=["DELETE"])
def remove_character(character_id):
    data = load_character_metadata()
    character = next(
        (item for item in data["characters"] if item["id"] == character_id),
        None,
    )
    if character is None:
        return jsonify({"error": "Character not found."}), 404

    target = MODELS_DIR / secure_filename(character["filename"])
    if target.exists() and target.name != "character.vrm":
        target.unlink()

    data["characters"] = [
        item for item in data["characters"] if item["id"] != character_id
    ]
    if data["activeCharacterId"] == character_id:
        fallback = next(
            (item for item in data["characters"]
             if item["filename"] == "character.vrm"),
            data["characters"][0] if data["characters"] else None,
        )
        data["activeCharacterId"] = fallback["id"] if fallback else None
        for item in data["characters"]:
            item["active"] = fallback is not None and item["id"] == fallback["id"]

    save_character_metadata(data)
    return jsonify({"activeCharacterId": data["activeCharacterId"]})


if __name__ == "__main__":
    app.run(debug=True)
