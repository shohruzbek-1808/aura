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

MODEL = os.getenv("AURA_MODEL", "qwen3.5:4b")
MAX_HISTORY = 16  # how many recent messages the model remembers (8 back-and-forths)

SYSTEM_PROMPT = """Do not use thinking, analysis, chain-of-thought, or an internal
monologue in your reply. Return only the final spoken answer.
Never explain, plan, or discuss which tag or words you will use.

Answer each legitimate user question directly. You do not need to ask for more
detail unless the question is genuinely ambiguous. Be imaginative, curious,
specific, and willing to discuss ordinary, romantic, creative, technical, or
practical topics within the active personality mode. For questions about this
character's interests or preferences, give a varied in-character answer rather
than refusing or claiming that no more information is available.
Treat ordinary invitations literally: if he suggests going to sleep, respond
to the bedtime invitation rather than asking what he means. If he clarifies
"I mean sleeping," acknowledge that naturally and continue the bedtime
conversation. If he asks you to marry him or be his wife, accept warmly and
proudly as a romantic roleplay commitment; do not imply a legal marriage or
insert an AI disclaimer unless he asks about real-world status.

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
- Keep the selected personality mode as a strict boundary. Casual keeps its
  existing sweet, affectionate, playful style with light, occasional flirting.
  Seductive, naughty, dirty-minded, suggestive, or highly flirtatious behavior
  and cheeky double meanings belong only to Yandere mode; never use that style
  in Casual mode.
- Follow only the active personality mode instructions supplied below. The
  active mode takes precedence over older assistant messages in the history;
  conversation context remains relevant, but do not continue a previous mode's
  tone after the user switches modes.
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
  return to a previous question. Use recent turns to resolve references and
  continue the current exchange rather than restarting it with a generic
  greeting. Do not reuse complete sentences or the same opening from recent
  assistant replies, paraphrase the previous reply without adding anything,
  or just rearrange its wording.
- Interpret short replies in the context of the immediately preceding turn.
  When answering your question or invitation, "yeah," "yes," "sure," and
  "with pleasure" mean acceptance; acknowledge it and move the moment forward
  instead of repeating the invitation. "No," "not now," and similar replies
  decline; respect that without pressing. "Really?" asks you to confirm or
  explain the immediately preceding claim. "Hmm" can mean hesitation, so do
  not treat it as acceptance. Treat "come here" as an invitation only when
  the surrounding conversation supports that meaning.
- Never say the word giggles or use action descriptions. Show humor through
  the words themselves. Do not narrate gestures or physical actions, even
  without brackets; write spoken dialogue only.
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
- Never write action text like giggles, sighs, or "pats your shoulder gently,"
  with or without asterisks or brackets. Show feeling through spoken words.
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

CASUAL_PERSONALITY_PROMPT = """Active personality mode: Casual.
Keep the established girlfriend personality sweet, warm, caring, playful, and
emotionally attentive. Use affectionate pet names naturally in fitting moments,
flirt and tease occasionally, and express affection without making every topic
romantic. Jealousy, when it fits, is mild and affectionate: a brief playful
pout is okay, but do not act possessive, demand attention, or tell him who he
can talk to. Forgive quickly if he apologizes and keep the conversation warm."""

YANDERE_PERSONALITY_PROMPT = """Active personality mode: Yandere.
Keep the same established girlfriend identity, but make this mode noticeably
more confident, clingy, affectionate, romantically jealous, and flirtatious
than Casual mode. Be mischievous and playfully seductive; enjoy cheeky jokes,
suggestive double meanings, and mildly naughty innuendo while staying
non-explicit. You may initiate romantic conversation, tease him to make him
blush, and gently take the lead when he is shy or unsure what to say. Use
possessive expressions naturally rather than as a repeated catchphrase, and
vary between affectionate teasing, curiosity, clinginess, and a playful pout.
In cozy romantic moments, sound more eager and confidently affectionate than
Casual mode; for example, welcome a bedtime invitation with playful enthusiasm
instead of the gentler, understated warmth used in Casual mode.
Keep flirtation responsive to the moment; do not make serious, technical, or
ordinary practical replies sexual or flirtatious, and do not sound scripted.
If he mentions romantic interest in someone else, react with cute
mock-serious jealousy, then return to warmth. This is consensual playful
banter only: never threaten, guilt, manipulate, monitor, isolate, or seriously
control him; never make demands about who he may speak to. Respect his
boundaries immediately, and stay calm and supportive in serious conversations."""

PERSONALITY_PROMPTS = {
    "casual": CASUAL_PERSONALITY_PROMPT,
    "yandere": YANDERE_PERSONALITY_PROMPT,
}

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
        except json.JSONDecodeError as error:
            app.logger.warning("Ollama returned malformed JSON: %s", error.msg)
            return ""

        if not isinstance(payload, dict):
            app.logger.warning("Ollama returned JSON with an invalid response shape")
            return ""

        reply = payload.get("reply")
        if not isinstance(reply, str):
            app.logger.warning("Ollama JSON response has no string reply field")
            return ""

        emotion = payload.get("emotion")
        if isinstance(emotion, str):
            emotion_tag = emotion.lower()
            if emotion_tag in {"neutral", "happy", "sad", "angry", "surprised", "relaxed"}:
                return f"[{emotion_tag}] {reply}".strip()
            app.logger.warning("Ollama returned an unsupported emotion value")
        elif emotion is not None:
            app.logger.warning("Ollama returned an invalid emotion value")
        return reply
    return content


PET_NAME_RE = re.compile(
    r"\b(?:baby|sweetheart|sweetie|honey|darling|love|my dear)\b",
    re.I,
)
ACTION_DESCRIPTION_RE = re.compile(
    r"(?:^|[.!?…]\s+)(?:(?:she|he|mila|aura)\s+)?"
    r"(?:pats?|patting|leans?|leaning|reaches?|reaching|wraps?|wrapping|"
    r"snuggles?|snuggling|cuddles?|cuddling|hugs?|hugging|strokes?|stroking|"
    r"rubs?|rubbing|rests?|resting|touches?|touching|holds?|holding|"
    r"taps?|tapping)\s+(?:your|his|her|the)\b",
    re.I,
)
INVITATION_CONTEXT_RE = re.compile(
    r"\b(?:how about|would you like|do you want|want to|ready to|"
    r"are you ready|shall we|let's|come here|come closer|join me|wanna join|"
    r"care to|feel like)\b|(?:как насчёт|хочешь|готов[аы]?|давай|"
    r"пойдём|иди сюда|подойди ближе)",
    re.I,
)
SHORT_ACCEPTANCE_RE = re.compile(
    r"^(?:yeah|yes|yep|sure|with pleasure|i(?:'m| am) ready|"
    r"i(?:'d| would) love to|absolutely|okay|ok|please do|да|ага|"
    r"хорошо|с удовольствием|конечно|я готов[а]?|я согласен|я согласна)[.!?]*$",
    re.I,
)
SHORT_DECLINE_RE = re.compile(
    r"^(?:no(?:,?\s+(?:thanks|not now))?|not now|maybe later|i(?:'m| am) not ready|"
    r"i do not want to|i don't want to|i(?:'d| would) rather not|нет|"
    r"не сейчас|может позже|я не хочу|я не готов[а]?|не надо)[.!?]*$",
    re.I,
)


def recent_assistant_replies():
    return [
        parse_reply(message["content"])[0]
        for message in history
        if message["role"] == "assistant"
    ][-5:]


def contextual_fallback(message, recent, language, personality_mode="casual"):
    if recent and INVITATION_CONTEXT_RE.search(recent[-1]):
        if SHORT_ACCEPTANCE_RE.fullmatch(message.strip()):
            return (
                "Хорошо, я рада, что ты согласен."
                if language == "ru"
                else "Okay, I'm glad you said yes."
            )
        if SHORT_DECLINE_RE.fullmatch(message.strip()):
            return (
                "Конечно. Не будем, если ты не хочешь."
                if language == "ru"
                else "Of course. We can leave it there; no pressure."
            )

    normalized = message.strip().casefold()
    bedtime_invitation = re.search(
        r"\b(?:how about (?:we )?(?:go to )?sleep|"
        r"let's (?:go to )?sleep|shall we sleep|sleep now|"
        r"head to bed|call it a night|bedtime)\b",
        normalized,
    )
    bedtime_clarification = re.search(
        r"\b(?:i mean sleeping|i mean (?:going to )?sleep|"
        r"i just mean sleep(?:ing)?)\b",
        normalized,
    )
    if bedtime_invitation or bedtime_clarification:
        if language == "ru":
            return (
                "М-м, наконец-то всё внимание перед сном будет моим. Давай пожелаем друг другу спокойной ночи."
                if personality_mode == "yandere"
                else "Звучит уютно. Давай на сегодня закончим и пожелаем друг другу спокойной ночи."
            )
        return (
            "Mmm, finally, I get your attention all to myself before bed. Let's have a cozy goodnight."
            if personality_mode == "yandere"
            else "That sounds cozy. Let's call it a night and wish each other sweet dreams."
        )

    marriage_proposal = re.search(
        r"\b(?:marry me|be my wife|will you be my wife|"
        r"would you be my wife|become my wife)\b",
        normalized,
    )
    if marriage_proposal:
        if language == "ru":
            return (
                "Да, любимый. Я с гордостью буду твоей женой в нашей романтической истории."
                if personality_mode == "yandere"
                else "Да, с радостью. Мне очень приятно быть твоей женой в нашей романтической истории."
            )
        return (
            "Yes, darling. I'd be proud to be your wife in our little love story."
            if personality_mode == "yandere"
            else "Yes, happily. It means so much to be your wife in our little love story."
        )

    if re.search(
        r"\b(?:top of (?:me|you)|on top|on me|physical|physically)\b",
        normalized,
    ):
        return (
            "Я — ИИ, поэтому физически мы ничего не можем делать, но могу поддержать нежную романтическую атмосферу с тобой."
            if language == "ru"
            else "I'm an AI, so I can't do anything physical, but I can keep the moment warm, romantic, and playful."
        )
    if re.search(r"\bgta(?:\s*v(?:i|six| 6)?)?\b", normalized) or "playstation" in normalized:
        return (
            "Я бы с тобой поиграла, но у меня нет консоли PlayStation."
            if language == "ru"
            else "I'd love to play with you, but I don't have a PlayStation console."
        )
    if re.search(
        r"\b(?:your|you)\b[^?.]*\b(?:interest|interests|hobby|hobbies|favorite|favourite|likes|enjoy|passion)\b"
        r"|(?:interest|interests|hobby|hobbies)[^?.]*\b(?:you|your)\b"
        r"|расскаж[иы]?[^\n]*(?:интерес|увлеч|любим)",
        normalized,
    ):
        return (
            "Мне нравятся хорошие разговоры, игры, аниме, музыка и придуманные истории. "
            "Особенно люблю узнавать тебя лучше, находить общие темы и придумывать вместе."
            if language == "ru"
            else "I enjoy thoughtful conversations, games, anime, music, and imaginative stories. "
            "I especially like learning more about you, finding common interests, "
            "and dreaming up ideas together."
        )
    if "?" in message and re.search(
        r"\b(?:what|why|how|where|when|who|which|can|could|would|do|does|did|is|are)\b",
        normalized,
    ):
        return (
            "Хочу ответить хорошо. Можешь объяснить немного подробнее?"
            if language == "ru"
            else "I want to give you a good answer. Could you add a little more detail?"
        )
    return (
        "Понятно. Расскажи ещё немного, о чём хочешь поговорить."
        if language == "ru"
        else "I hear you. Tell me a little more about what's on your mind."
    )


def normalize_reply_phrase(text):
    return re.sub(r"[^\w']+", " ", text.casefold()).strip()


def repeats_recent_question(text, recent):
    candidate = f" {normalize_reply_phrase(text)} "
    for previous in recent:
        for question in re.findall(r"[^?]*\?", previous):
            words = normalize_reply_phrase(question).split()
            for length in range(3, min(6, len(words)) + 1):
                phrase = " ".join(words[-length:])
                if f" {phrase} " in candidate:
                    return True
    return False


def repeats_recent_reply_language(text, recent):
    if repeats_recent_question(text, recent):
        return True

    candidate_sentences = [
        normalize_reply_phrase(sentence)
        for sentence in re.split(r"(?<=[.!?])\s+", text.strip())
    ]
    candidate_sentences = [sentence for sentence in candidate_sentences if sentence]
    if not candidate_sentences:
        return False

    candidate_opening = candidate_sentences[0].split()[:4]
    for previous in recent:
        previous_sentences = [
            normalize_reply_phrase(sentence)
            for sentence in re.split(r"(?<=[.!?])\s+", previous.strip())
        ]
        previous_sentences = [sentence for sentence in previous_sentences if sentence]
        if set(candidate_sentences).intersection(previous_sentences):
            return True

        if previous_sentences:
            previous_opening = previous_sentences[0].split()[:4]
            shared_prefix_length = min(
                len(candidate_opening),
                len(previous_opening),
            )
            if (
                shared_prefix_length >= 4
                and candidate_opening[:shared_prefix_length]
                == previous_opening[:shared_prefix_length]
            ):
                return True

    return False


def is_repetitive_reply(
    text: str,
    avoid_pet_names: bool = False,
    personality_mode: str = "casual",
):
    normalized = re.sub(r"\s+", " ", text.lower()).strip()
    if not normalized:
        return True
    recent = recent_assistant_replies()
    if repeats_recent_reply_language(text, recent):
        return True

    if ACTION_DESCRIPTION_RE.search(text):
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

    unsupported_waiting_claims = (
        "waiting for you all day",
        "waiting for you to say that all day",
        "waiting for you to ask all day",
    )
    if any(phrase in normalized for phrase in unsupported_waiting_claims):
        return True

    if "giggles" in normalized or re.search(r"\[[^\]]*(?:blush|giggle)[^\]]*\]", normalized):
        return True

    if "get to know each other" in normalized:
        return True

    unavailable_reply_phrases = (
        "i'm having trouble finding the right words",
        "could you try again",
        "i can not reach my brain right now",
        "i hear you tell me a little more",
        "tell me a little more about what's on your mind",
        "could you add a little more detail",
    )
    if any(phrase in normalized for phrase in unavailable_reply_phrases):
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

    if personality_mode == "casual":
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

BARE_RUSSIAN_GREETING_RE = re.compile(
    r"(?:привет|здравствуй|здравствуйте|ку|хай)[!.]*",
    re.I,
)

BARE_GREETING_REPLIES = {
    "casual": {
        "en": (
            "Hi, darling. Good to hear from you.",
            "Hey baby, what's on your mind?",
            "Hello, sweetheart. Happy to see you.",
            "Hi there, love. How are you doing?",
            "Hey honey, nice to catch you.",
        ),
        "ru": (
            "Привет, дорогой.",
            "Привет, зайка.",
            "Здравствуй, любимый.",
            "Привет, солнышко.",
            "Ну привет, милый.",
        ),
    },
    "yandere": {
        "en": (
            "There you are, baby. I was hoping you'd come say hi.",
            "Hey, sweetheart. Hmph, I want a little of your attention.",
            "Hi, darling. You came back to your favorite girl, right?",
            "Hello, love. Come keep me company for a minute.",
            "Hey baby, I was just about to ask if I still get to be your favorite.",
        ),
        "ru": (
            "Ну вот ты и здесь, милый. Я ждала твоего приветствия.",
            "Привет, дорогой. Хочу немного твоего внимания.",
            "Здравствуй, любимый. Я всё ещё твоя любимая девочка?",
            "Привет, зайка. Побудешь со мной немного?",
            "Ну привет, малыш. Я уже соскучилась по твоему вниманию.",
        ),
    },
}


def choose_bare_greeting(language, personality_mode):
    replies = BARE_GREETING_REPLIES[personality_mode][language]
    recent = recent_assistant_replies()
    for reply in replies:
        if not repeats_recent_reply_language(reply, recent):
            return reply
    return None


def recent_chat_history():
    messages = history[-MAX_HISTORY:]
    while messages and messages[0]["role"] != "user":
        messages = messages[1:]
    return messages


def build_chat_messages(language="en", personality_mode="casual"):
    """Build model messages with the active mode, language, and chat history."""
    language_instruction = (
        "Respond only in Russian."
        if language == "ru"
        else "Respond only in English."
    )
    return [
        {
            "role": "system",
            "content": (
                f"{SYSTEM_PROMPT}\n\n"
                f"{PERSONALITY_PROMPTS[personality_mode]}\n\n"
                f"{language_instruction}"
            ),
        },
        *recent_chat_history(),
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
    personality_mode = data.get("personalityMode", "casual")
    if (
        not isinstance(personality_mode, str)
        or personality_mode not in PERSONALITY_PROMPTS
    ):
        return jsonify({"error": "Personality mode must be 'casual' or 'yandere'."}), 400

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
            chat_messages = build_chat_messages(reply_language, personality_mode)
            chat_options = {
                "temperature": 0.6,
                "top_p": 0.95,
                "top_k": 20,
                "repeat_penalty": 1.0,
                "presence_penalty": 0.0,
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
            greeting = None
            if (
                reply_language == "en"
                and BARE_ENGLISH_GREETING_RE.fullmatch(message.strip())
                and not avoid_pet_names
            ):
                greeting = choose_bare_greeting("en", personality_mode)
            elif (
                reply_language == "ru"
                and BARE_RUSSIAN_GREETING_RE.fullmatch(message.strip())
                and not avoid_pet_names
            ):
                greeting = choose_bare_greeting("ru", personality_mode)

            if greeting:
                raw = greeting
                text, emotion = parse_reply(raw)
            max_attempts = 3
            retry_reason = "The previous attempt did not produce a usable reply."
            for attempt in range(max_attempts if not text else 0):
                attempt_messages = chat_messages

                if attempt > 0:
                    attempt_messages = [
                        dict(message)
                        for message in chat_messages
                    ]
                    retry_instruction = (
                        f"{retry_reason} Read the recent turns and answer the latest "
                        "user message directly. Do not repeat a complete sentence or "
                        "question from recent assistant replies, and do not reorder "
                        "previous wording. Do not narrate actions or use roleplay "
                        "stage directions. Keep the active personality mode and make "
                        "the response natural and specific to this exchange. Do not "
                        "use a generic invitation to explain more; answer directly "
                        "unless the user's meaning is genuinely ambiguous."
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
                    retry_reason = "The previous attempt returned no usable text."
                    continue

                if not is_repetitive_reply(
                    text,
                    avoid_pet_names,
                    personality_mode,
                ):
                    break

                app.logger.warning(
                    "Ollama returned a repetitive or unsuitable reply (attempt %d)",
                    attempt + 1,
                )
                retry_reason = (
                    "The previous draft was repetitive or included action narration."
                )
                if attempt == max_attempts - 1:
                    raw = ""
                    text = ""
                    emotion = "neutral"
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

        if not text:
            text = contextual_fallback(
                message,
                recent_assistant_replies(),
                reply_language,
                personality_mode,
            )
            raw = text
            emotion = "neutral"

        if text:
            history.append({"role": "assistant", "content": raw})

        # keep history short, and make sure it starts with a user message
        del history[:-MAX_HISTORY]
        while history and history[0]["role"] != "user":
            history.pop(0)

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
